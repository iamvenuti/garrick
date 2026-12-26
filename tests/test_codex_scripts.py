"""Recall keeps what Codex ran in its scripts (#1007): a `custom_tool_call` named `exec` that calls `tools.exec_command`."""

from __future__ import annotations

import json
import shutil
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import fixtures  # noqa: E402,F401  (puts the tools folder on sys.path)
import recall  # noqa: E402
import recall_sessions  # noqa: E402
from recover_fixture import Codex  # noqa: E402
from test_recall import ACME, BIRCH, Base  # noqa: E402

AT = 1788256800.0
KEY = "sk-live1234567890abcdef"


def q(text):
    return json.dumps(text)


def result(exit_code, output="", **more):
    d = {"chunk_id": "a1b2c3", "wall_time_seconds": 0.01, "exit_code": exit_code, "output": output}
    d.update(more)
    return json.dumps(d)


class Case(Base):
    def setUp(self):
        super().setUp()
        self.home = self.tmp / "home"
        self.work = self.root / ACME

    def session(self, cwd=None):
        return Codex(cwd or self.work, AT).user("narwhalword, run the export")

    def script(self, s, text, *outputs, **more):
        """One script and its output: the header block, then one block for each output."""
        s.n += 1
        call = "x%d" % s.n
        s.add("response_item", {"type": "custom_tool_call", "call_id": call, "name": more.get("name", "exec"), "input": text})
        if outputs:
            blocks = [{"type": "input_text", "text": "Script completed\nWall time 0.1 seconds\nOutput:\n"}]
            blocks += [{"type": "input_text", "text": o} for o in outputs]
            s.add("response_item", {"type": "custom_tool_call_output", "call_id": call, "output": blocks})
        return s

    def extract(self):
        return recall_sessions.extract_run(self.root, str(self.home / "none"), str(self.home / ".codex" / "sessions"))

    def copies(self, zone="Work"):
        folder = self.root / "Zones" / zone / ".sessions"
        return sorted(folder.glob("*.md")) if folder.is_dir() else []

    def copy_of(self, s):
        s.save(self.home)
        self.extract()
        found = self.copies()
        self.assertEqual(1, len(found), self.extract())
        return found[0].read_text(encoding="utf-8")


class CommandTest(Case):
    def test_each_command_is_kept_with_the_status_its_result_gives(self):
        s = self.session()
        self.script(s, "const a=await tools.exec_command({cmd:%s});text(a);const b=await tools.exec_command({cmd:'make check',workdir:'sub'});"
                       "text(JSON.stringify(b));" % q("export-tool --retry \"narwhal\""), result(2, "boom"), result(0))
        self.script(s, "text(await tools.exec_command({cmd:%s}))\n" % q("ls -la narwhaldir"), result(127))
        text = self.copy_of(s)
        for words in ('export-tool --retry "narwhal"\n```\nexit 2', "make check\n```\nexit 0", "ls -la narwhaldir\n```\nexit 127"):
            self.assertIn(words, text)
        self.assertNotIn("tools.exec_command", text)
        self.assertNotIn("boom", text)
        self.assertTrue(recall.search("export-tool narwhaldir", project=ACME, root=self.root, sessions=True))

    def test_no_status_is_taken_from_what_a_command_printed(self):
        printed = result(7)
        s = self.session()
        self.script(s, "const r=await tools.exec_command({cmd:'cat result.json'});text(r.output)", printed)
        self.script(s, "const r=await tools.exec_command({cmd:'cat r2.json'});text(r.output)", "Process exited with code 9")
        self.script(s, "const r=await tools.exec_command({cmd:'echo exit'});text(r)", json.dumps({"output": "exit code 3"}))
        self.script(s, "const r=await tools.exec_command({cmd:'two blocks'});text(r.output);text(r)", printed, result(4))
        self.script(s, "const r=await tools.exec_command({cmd:'never answered'});text(r)")
        text = self.copy_of(s)
        self.assertNotIn("exit 7", text)
        self.assertNotIn("exit 9", text)
        self.assertNotIn("exit 3", text)
        self.assertIn("two blocks\n```\nexit 4", text)
        self.assertIn("never answered", text)

    def test_the_output_as_one_string(self):
        s = self.session()
        s.add("response_item", {"type": "custom_tool_call", "call_id": "z", "name": "exec", "input": "text(await tools.exec_command({cmd:'one'}))"})
        s.add("response_item", {"type": "custom_tool_call_output", "call_id": "z",
                                "output": "Script completed\nWall time 0.2 seconds\nOutput:\n" + result(5)})
        self.assertIn("one\n```\nexit 5", self.copy_of(s))

    def test_a_patch_is_a_file_written_and_no_command(self):
        patch = "*** Begin Patch\n*** Add File: notes.md\n+patchbodyword\n*** End Patch"
        s = self.session()
        self.script(s, "text(await tools.apply_patch(%s))" % q(patch), "{}")
        self.script(s, patch, name="apply_patch")
        self.script(s, "const p=%s;await tools.apply_patch(p);text(await tools.exec_command({cmd:'wc -l notes.md'}))" % q(patch), result(0))
        text = self.copy_of(s)
        self.assertNotIn("patchbodyword", text)
        self.assertIn("wc -l notes.md", text)
        self.assertEqual(1, text.count("### Command"))
        parsed = recall_sessions.parse_codex(next(self.home.rglob("*.jsonl")))
        self.assertTrue(any(p.endswith("notes.md") for _, p in parsed.writes))

    def test_a_script_that_cannot_be_read_is_kept_whole_and_a_broken_one_too(self):
        s = self.session()
        self.script(s, "for (const n of [1,2]) { const cmd = 'loopword ' + n; text(await tools.exec_command({cmd})) }")
        self.script(s, "const r = await tools.exec_command({cmd: 'brokenword'  ")
        self.script(s, "text(await tools.web_search({q:'searchword'}))")
        self.script(s, "await tools.exec_command({cmd:`p ${x}`});await tools.write_stdin({session_id:1,chars:\"typedword\\n\"})")
        text = self.copy_of(s)
        self.assertIn("tools.exec_command({cmd})", text)
        self.assertNotIn("loopword", text)                   # a command built in a variable is not there to find
        self.assertIn("brokenword", text)
        self.assertNotIn("searchword", text)
        self.assertNotIn("typedword", text)

    def test_a_long_script_is_cut_after_it_is_masked(self):
        s = self.session()
        self.script(s, "const a=1;" + "x " * 700 + "await tools.exec_command({cmd:v, note:'password=\"cutsecretword" + "y" * 9000 + "\"'})")
        text = self.copy_of(s)
        self.assertNotIn("cutsecretword", text)
        self.assertLess(len(text), 6000)


class SecretTest(Case):
    def test_a_secret_wherever_a_script_can_hold_it_is_masked(self):
        cmd = lambda c: "text(await tools.exec_command({cmd:%s}))" % q(c)
        raw = lambda c: "const h = %s; await tools.exec_command({cmd: h})" % c
        secrets = {
            "second line": cmd("cd /x\nexport API_TOKEN=secondlinesecret1"),
            "here-document": cmd("cat <<EOF > .env\nPASSWORD=heredocsecret2\nEOF"),
            "assignment": cmd("DB_PASSWORD='assignsecret3' run"),
            "header": cmd("curl -H 'Authorization: Bearer headersecret4abc' https://x.example"),
            "JSON argument": cmd('curl -d "{\\"password\\": \\"jsonsecret5\\"}" https://x.example'),
            "JSON in JSON": cmd("curl -d '%s' x" % json.dumps({"data": json.dumps({"api_key": "nestedsecret6"})})),
            "split by quotes": cmd("run --key " + KEY[:7] + "''" + KEY[7:]),
            "split by a backslash": cmd("echo " + KEY[:7] + "\\" + KEY[7:]),
            "split in the script": raw("'%s' + '%s'" % (KEY[:9], KEY[9:])),
            "escaped in the script": "await tools.exec_command({cmd:'echo \\x73k-live1234567890abcdef'})",
            "unicode escape": "const k='\\u0073k-live1234567890abcdef';await tools.exec_command({cmd:k})",
            "unreadable script": "const password = \"plainsecret7\"; await tools.exec_command({cmd: password})",
            "typed": "await tools.exec_command({cmd:v});await tools.write_stdin({chars:'typedsecret8\\n'})",
        }
        for name, text in secrets.items():
            with self.subTest(name):
                s = self.session()
                self.script(s, text)
                shutil.rmtree(str(self.home), ignore_errors=True)
                shutil.rmtree(str(self.root / "Zones" / "Work" / ".sessions"), ignore_errors=True)
                copy = self.copy_of(s)
                self.assertIn("### Command", copy)
                for secret in ("secondlinesecret1", "heredocsecret2", "assignsecret3", "headersecret4abc", "jsonsecret5",
                               "nestedsecret6", "1234567890abcdef", "plainsecret7", "typedsecret8"):
                    self.assertNotIn(secret, copy)


class UnwoundTest(Case):
    """The unwound form of a command is tested for secrets and never shown (release review, M1)."""

    HASH = "0123456789abcdef0123456789abcdef01234567"

    def shown(self, command):
        shutil.rmtree(str(self.home), ignore_errors=True)
        shutil.rmtree(str(self.root / "Zones" / "Work" / ".sessions"), ignore_errors=True)
        return self.copy_of(self.script(self.session(), "text(await tools.exec_command({cmd:%s}))" % q(command)))

    def test_a_quoted_value_split_by_an_escape_beside_a_hash_is_not_shown(self):
        for command, secret in (('export PASSWORD="hunter\\nxyz2" && git checkout %s' % self.HASH, "xyz2"),
                                ("export API_KEY=abc\\tdef9 && git checkout %s" % self.HASH, "def9"),
                                ("curl -d '{\"password\": \"hun\\nter2\"}' x && git checkout %s" % self.HASH, "ter2")):
            with self.subTest(command):
                copy = self.shown(command)
                self.assertIn("### Command", copy)
                self.assertNotIn(secret, copy)

    def test_a_command_with_escapes_and_no_secret_stays_as_written(self):
        command = "printf 'a\\nb\\\\c' && grep -E '\\bfoo\\w+' x.txt && echo \"it's\" + \"x\""
        for beside in ("", " && git checkout %s" % self.HASH):
            with self.subTest(beside):
                copy = self.shown(command + beside)
                self.assertIn(command, copy)

    def test_a_secret_only_the_unwound_form_shows_drops_the_command(self):
        copy = self.shown("echo sk-live12''34567890abcdef && echo keepword")
        self.assertIn(recall_sessions.HIDDEN, copy)
        self.assertNotIn("34567890abcdef", copy)
        self.assertNotIn("keepword", copy)


class VariableTest(Case):
    """A script kept whole shows no string but the command written in place (release review, M2)."""

    def test_a_string_that_reaches_a_command_through_a_name_is_masked(self):
        cases = {
            "template": ('const k = "abc123def456"; await tools.exec_command({cmd: `curl -u admin:${k} https://acme.example/api`})',
                         ("abc123def456",), "curl -u admin:"),
            "plus": ('const p = "correcthorse9"; await tools.exec_command({cmd: "mysql -u root -p" + p + " acme"})', ("correcthorse9",), " acme"),
            "join": ("await tools.exec_command({cmd: 'run ' + ['sk-live','1234567890abcdef'].join('')})", ("sk-live", "1234567890abcdef"), "run "),
            "name": ('let s = "plainword77"; await tools.exec_command({cmd: s})', ("plainword77",), "cmd: s"),
            "object": ('const o = {pin: "objword88"}; await tools.exec_command({cmd: o.pin})', ("objword88",), "cmd: o.pin"),
            "inside a template": ('await tools.exec_command({cmd: `echo ${"inner" + "word99"}`})', ("inner", "word99"), "echo "),
            "a comment": ('// hidecomment55\nawait tools.exec_command({cmd: v})', ("hidecomment55",), "cmd: v"),
        }
        for name, (script, secrets, kept) in cases.items():
            with self.subTest(name):
                shutil.rmtree(str(self.home), ignore_errors=True)
                shutil.rmtree(str(self.root / "Zones" / "Work" / ".sessions"), ignore_errors=True)
                copy = self.copy_of(self.script(self.session(), script))
                self.assertIn(kept, copy)
                for secret in secrets:
                    self.assertNotIn(secret, copy)

    def test_a_script_that_cannot_be_read_surely_keeps_one_line(self):
        copy = self.copy_of(self.script(self.session(), "const q = v.replace(/'/g, ''); const s = 'regexword44'; await tools.exec_command({cmd: s + q})"))
        self.assertIn(recall_sessions.UNREAD, copy)
        self.assertNotIn("regexword44", copy)


class WallTest(Case):
    def refused(self, text, cwd=None, **more):
        shutil.rmtree(str(self.home), ignore_errors=True)
        for zone in ("Work", "Personal"):
            shutil.rmtree(str(self.root / "Zones" / zone / ".sessions"), ignore_errors=True)
        s = self.session(cwd)
        self.script(s, text, result(0))
        s.save(self.home)
        self.extract()
        return not self.copies("Work")

    def test_a_script_that_names_another_walled_zone_is_never_copied_in(self):
        other = self.root / BIRCH
        cases = {
            "the path": "text(await tools.exec_command({cmd:%s}))" % q("cat 'Zones/Personal/Birch Entry/x.md'"),
            "an absolute path": "text(await tools.exec_command({cmd:%s}))" % q("cat '%s/x.md'" % other),
            "a way up": "text(await tools.exec_command({cmd:'cat ../../Personal/x.md'}))",
            "a workdir": "text(await tools.exec_command({cmd:'ls',workdir:%s}))" % q(str(other)),
            "a workdir in an unreadable script": "const d=1; await tools.exec_command({cmd:v,workdir:%s})" % q(str(other)),
            "escaped": "text(await tools.exec_command({cmd:'cat Zones\\x2fPersonal/x.md'}))",
            "joined": "const c='cat Zones/' + 'Personal/x.md'; await tools.exec_command({cmd:c})",
        }
        for name, text in cases.items():
            with self.subTest(name):
                self.assertTrue(self.refused(text), name)
        self.assertFalse(self.refused("text(await tools.exec_command({cmd:'cat Threads/Pricing/Pricing.md'}))"))
        self.set_flags(personal=False)
        self.assertFalse(self.refused(cases["the path"]))

    def test_a_script_is_dropped_where_a_command_would_be(self):
        nowhere = "cat Zones/Work/NoSuchProject/x.md"
        self.assertTrue(self.refused("text(await tools.exec_command({cmd:%s}))" % q(nowhere)))
        self.assertTrue(self.refused("const c=%s; await tools.exec_command({cmd:c})" % q(nowhere)))


class ProjectNameTest(Case):
    def test_a_folder_that_shares_a_walled_project_s_name_drops_nothing(self):
        (self.root / "Zones" / "Personal" / "Docs").mkdir()
        cases = (("ls docs/ && cat ./docs/readme.md", False), ("cd Zones && cat Personal/Docs/x.md", True),
                 ("cat ../../Docs/x.md", True), ("cat ../Docs/x.md", True))
        for command, out in cases:
            with self.subTest(command):
                shutil.rmtree(str(self.home), ignore_errors=True)
                shutil.rmtree(str(self.root / "Zones" / "Work" / ".sessions"), ignore_errors=True)
                self.script(self.session(), "text(await tools.exec_command({cmd:%s}))" % q(command), result(0)).save(self.home)
                self.extract()
                self.assertEqual(out, not self.copies())


class OlderRecallSessionsTest(Case):
    def test_recover_works_beside_an_older_recall_sessions(self):
        import recover
        path = self.script(self.session(), "text(await tools.exec_command({cmd:'ls'}))", result(0)).save(self.home)
        real = recall_sessions.parse_codex
        with mock.patch.dict(recall_sessions.__dict__, parse_codex=lambda path, rows=None: real(path, rows)):
            del recall_sessions.__dict__["SCRIPT_MARK"]
            found = recover.load_one("codex", str(path), path.read_bytes())
        self.assertTrue(found.s.turns)


class RereadTest(Case):
    def old_copy(self, s):
        """The copy 0.108.0 wrote of this session, and its index row."""
        path = s.save(self.home)
        parsed = recall_sessions.parse_codex(path, scripts=False)
        folder = self.root / "Zones" / "Work" / ".sessions"
        folder.mkdir(exist_ok=True)
        st = path.stat()
        target = folder / ("260901 - %s.md" % parsed.id)
        target.write_text(recall_sessions.render(parsed, [], st.st_size, st.st_mtime_ns), encoding="utf-8")
        recall_sessions.note_index(folder, path, st, target.name)
        return path, target

    def with_command(self):
        s = self.session()
        return self.script(s, "text(await tools.exec_command({cmd:'rereadword'}))", result(0))

    def test_a_copy_from_before_is_read_once_more_and_the_search_follows(self):
        path, target = self.old_copy(self.with_command())
        self.assertNotIn("rereadword", target.read_text())
        self.assertFalse(recall.search("rereadword", project=ACME, root=self.root, sessions=True))
        self.assertEqual("sessions written: 1; placed nowhere: 0", self.extract()[0])
        self.assertIn("rereadword", target.read_text())
        self.assertTrue(recall.search("rereadword", project=ACME, root=self.root, sessions=True))
        before = target.stat().st_mtime_ns
        self.assertEqual("sessions written: 0; placed nowhere: 0", self.extract()[0])
        self.assertEqual(before, target.stat().st_mtime_ns)

    def test_a_copy_with_nothing_to_add_is_left_as_it_is_and_marked(self):
        path, target = self.old_copy(self.session().says("no script here"))
        before = target.stat().st_mtime_ns
        self.assertEqual("sessions written: 0; placed nowhere: 0", self.extract()[0])
        self.assertEqual(before, target.stat().st_mtime_ns)
        self.assertFalse(recall_sessions.reread(target.parent, path))

    def test_a_gone_transcript_keeps_its_copy(self):
        path, target = self.old_copy(self.with_command())
        kept = target.read_bytes()
        path.unlink()
        self.extract()
        self.assertEqual(kept, target.read_bytes())

    def test_a_run_stopped_on_its_limit_goes_on_the_next_time(self):
        old = [self.old_copy(self.with_command()) for _ in range(3)]
        said, code = recall_sessions.extract_run(self.root, str(self.home / "none"), str(self.home / ".codex" / "sessions"), 0)
        self.assertEqual(recall_sessions.EXIT_LIMIT, code, said)
        self.extract()
        self.assertTrue(all("rereadword" in t.read_text() for _, t in old))

    def test_many_old_copies_without_a_script_are_marked_quickly(self):
        old = [self.old_copy(self.session().says("plain %d" % i)) for i in range(200)]
        started = time.monotonic()
        self.extract()
        self.assertLess(time.monotonic() - started, 30)
        self.assertFalse(any(recall_sessions.reread(t.parent, p) for p, t in old))


if __name__ == "__main__":
    unittest.main()
