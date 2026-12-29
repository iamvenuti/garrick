"""The request file (#1041): the wrap and the checkpoint take their words from a file, and the tool removes it.

    cd tests && python3 -m unittest test_request_file

The assistant writes `.wrap-<random>.json` beside the note and runs one command with `<`. Each command here runs in a shell of
its own, as an assistant runs it. The workspaces are the ones of the wrap's, the recovery's and the read guard's own tests.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
import unittest
from pathlib import Path

sys.dont_write_bytecode = True

import read_guard_case  # noqa: E402
import test_recover  # noqa: E402
import test_wrap_tool  # noqa: E402
from fixtures import HAVE_GIT, commit_all, git, write  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
TOOLS = REPO / "template" / "System" / "tools"
sys.path.insert(0, str(TOOLS))
import wrap_lock as wl  # noqa: E402

payload = test_wrap_tool.payload
NAME = ".wrap-7f3a.json"


class Files(test_wrap_tool.Base):
    def setUp(self):
        super().setUp()
        for name in ("scaffold.py", "operations.py"):
            shutil.copy2(TOOLS / name, self.root / "System" / "tools" / name)
        (self.root / "System" / "templates").mkdir(parents=True, exist_ok=True)
        self.folder = self.thread.parent

    def put(self, data, folder=None, name=NAME, age=0):
        path = (folder or self.folder) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")
        if age:
            os.utime(path, (time.time() - age, time.time() - age))
        return path

    def shell(self, path, tool="wrap.py --today 2026-11-22", cwd=None):
        """The command as the skill gives it: `../` before both paths, from the folder the session is in."""
        up = "../" * len(Path(cwd or self.root).relative_to(self.root).parts)
        given = os.path.relpath(path, self.root) if self.root in path.parents else str(path)
        line = "%s %sSystem/tools/%s < %s" % (shlex.quote(sys.executable), up, tool, shlex.quote(up + given if not os.path.isabs(given) else given))
        return subprocess.run(["/bin/bash", "-c", line], cwd=str(cwd or self.root), capture_output=True, text=True, env=dict(os.environ))

    def changed(self):
        return git(self.work, "status", "--porcelain", "--untracked-files=all").strip()


@unittest.skipUnless(HAVE_GIT, "git is not installed")
class Wrap(Files):
    def test_it_saves_from_each_folder_a_session_opens_in_and_leaves_no_file(self):
        for n, cwd in enumerate((self.root, self.work, self.work / "Northwind", self.folder)):
            with self.subTest(str(cwd)):
                path = self.put(payload(entry="Call number %d." % n), name=".wrap-a%03d.json" % n)
                done = self.shell(path, cwd=cwd)
                self.assertEqual((0, "Saved: Northwind, Pricing is wrapped."), (done.returncode, done.stdout.splitlines()[0]), done.stderr)
                self.assertFalse(path.exists())
                self.assertIn("Call number %d." % n, self.thread.read_text(encoding="utf-8"))
                self.assertEqual("", self.changed())

    def test_a_here_document_gives_the_same_note_and_the_same_answer(self):
        start = self.head()
        got = {}
        for how in ("file", "pipe"):
            if how == "file":
                done = self.shell(self.put(payload()))
            else:
                line = "%s System/tools/wrap.py --today 2026-11-22 <<'EOF'\n%s\nEOF" % (shlex.quote(sys.executable), json.dumps(payload()))
                done = subprocess.run(["/bin/bash", "-c", line], cwd=str(self.root), capture_output=True, text=True, env=dict(os.environ))
            got[how] = (done.returncode, done.stdout, git(self.work, "rev-parse", "HEAD^{tree}"))
            git(self.work, "reset", "-q", "--hard", start)
        self.assertEqual(got["pipe"], got["file"])

    def test_the_file_goes_whatever_the_outcome(self):
        rows = {"refused": payload(entry="See [[260311-home-call]]."), "a missing key": {"zone": "Work"}, "not JSON": "{", "not an object": "[]",
                "not text": None}
        for what, data in rows.items():
            with self.subTest(what):
                path = self.put(data if data is not None else "")
                if data is None:
                    path.write_bytes(b"\xff\xfe{")
                before = self.thread.read_bytes()
                done = self.shell(path)
                self.assertEqual(1, done.returncode)
                self.assertRegex(done.stdout, r"\A(Refused|Failed): ")
                self.assertFalse(path.exists())
                self.assertEqual((before, ""), (self.thread.read_bytes(), self.changed()))

    def test_an_old_file_is_never_saved_and_lets_the_bands_lock_go(self):
        rel = self.thread.relative_to(self.root).as_posix()
        for age in (wl.MAX_AGE + 5, -wl.MAX_AGE - 5):
            with self.subTest(age):
                self.assertTrue(wl.start(self.root, rel))
                path = self.put(payload(lock="held"), age=age)
                done = self.shell(path)
                self.assertEqual(1, done.returncode)
                self.assertIn("more than ten minutes old", done.stdout)
                self.assertFalse(path.exists())
                self.assertEqual((1, []), (self.count(), self.generated(".lock")))

    def test_a_file_in_the_folder_of_other_work_is_refused(self):
        """A session that takes up another's file, or writes its own in the wrong place, saves nothing."""
        write(self.work / "Northwind" / "Threads" / "Freight" / "Freight.md", test_wrap_tool.note_text("Northwind", "Freight", "acme"))
        commit_all(self.work, "freight")
        rows = ((self.work / "Northwind" / "Threads" / "Freight", payload()), (self.root / "Zones" / "Home" / "Garden" / "Threads" / "Beds", payload()),
                (self.folder, payload(thread="")))
        for folder, data in rows:
            with self.subTest(str(folder.relative_to(self.root))):
                path = self.put(data, folder)
                done = self.shell(path)
                self.assertEqual(1, done.returncode)
                self.assertIn("in the folder of other work", done.stdout)
                self.assertFalse(path.exists())
                self.assertEqual((2, ""), (self.count(), self.changed()))

    def test_a_projects_folder_holds_the_request_for_its_hub(self):
        hub = self.work / "Northwind" / "Northwind.md"
        write(hub, test_wrap_tool.note_text("Northwind", "Northwind", "acme").replace("type: thread", "type: project"))
        shutil.rmtree(self.folder.parent)
        commit_all(self.work, "one job")
        data = payload()
        del data["thread"]
        path = self.put(data, hub.parent)
        done = self.shell(path)
        self.assertEqual(0, done.returncode, done.stdout)
        self.assertFalse(path.exists())

    def test_two_sessions_at_once_each_save_their_own_words(self):
        write(self.work / "Northwind" / "Threads" / "Freight" / "Freight.md", test_wrap_tool.note_text("Northwind", "Freight", "acme"))
        commit_all(self.work, "freight")
        one = self.put(payload(entry="Words of the first."), name=".wrap-one1.json")
        two = self.put(payload(thread="Freight", entry="Words of the second."), self.folder.parent / "Freight", ".wrap-two2.json")
        same = self.put(payload(entry="Words of a third, on the same thread."), name=".wrap-thr3.json")
        self.assertEqual(0, self.shell(one).returncode)
        self.assertTrue(two.exists() and same.exists())                 # a newer file of a live session stays
        self.assertEqual(0, self.shell(two).returncode)
        text, other = self.thread.read_text(encoding="utf-8"), (two.parent / "Freight.md").read_text(encoding="utf-8")
        self.assertIn("Words of the first.", text)
        self.assertNotIn("the second", text)
        self.assertIn("Words of the second.", other)
        self.assertNotIn("the first", other)

    def test_a_second_try_needs_a_new_file(self):
        path = self.put(payload(entry="See [[260311-home-call]]."))
        self.assertEqual(1, self.shell(path).returncode)
        again = self.shell(path)
        self.assertEqual((1, ""), (again.returncode, again.stdout))     # the shell finds no file: the tool never starts
        self.assertEqual(0, self.shell(self.put(payload(), name=".wrap-9k2d.json")).returncode)

    def test_a_wrap_takes_away_an_old_leftover_and_nothing_else(self):
        old = self.put(payload(), name=".wrap-old1.json", age=wl.MAX_AGE + 5)
        keep = [self.put("{}", name=n, age=wl.MAX_AGE + 5) for n in (".wrap-.json", ".wrap-a b.json", "wrap-old1.json", ".wrap-old1.txt")]
        self.assertEqual(0, self.shell(self.put(payload())).returncode)
        self.assertFalse(old.exists())
        self.assertTrue(all(p.exists() for p in keep))

    def test_any_other_file_is_read_as_before_and_never_removed(self):
        outside = self.base / "elsewhere"
        rows = [self.put(payload(), self.root / "System" / "generated", "wrap-next.json"), self.put(payload(), self.root / "System" / "generated"),
                self.put(payload(), self.folder, "wrap.json"), self.put(payload(), self.folder / "Deliverables"), self.put(payload(), self.work),
                self.put(payload(), outside / "Zones" / "Work" / "Northwind" / "Threads" / "Pricing")]
        write(rows[-1].parent / "Pricing.md", "# another workspace\n")
        linked = self.put(payload(), self.folder, ".wrap-hard.json")
        os.link(linked, self.folder / "second name.json")
        target = self.put(payload(), self.folder, "words.json")
        link = self.folder / ".wrap-soft.json"
        link.symlink_to(target)
        for n, path in enumerate(rows + [linked, link]):
            with self.subTest(str(path)):
                done = self.shell(path)
                self.assertEqual(0, done.returncode, done.stdout + done.stderr)
                self.assertTrue(path.exists())
        self.assertTrue(target.exists())

    def test_the_input_option_is_as_before(self):
        path = self.put(payload())
        done = subprocess.run([sys.executable, "-B", str(self.root / "System" / "tools" / "wrap.py"), "--input", str(path)], capture_output=True, text=True, env=dict(os.environ))
        self.assertEqual(0, done.returncode, done.stdout)
        self.assertTrue(path.exists())


@unittest.skipUnless(HAVE_GIT, "git is not installed")
class Checkpoint(Files):
    def ask(self, **more):
        return dict({"verb": "checkpoint", "zone": "Work", "project": "Northwind", "thread": "Pricing"}, **more)

    def send(self, data, **kw):
        path = self.put(data, **kw)
        done = self.shell(path, "scaffold.py checkpoint")
        self.assertFalse(path.exists(), done.stdout + done.stderr)
        return done.returncode, json.loads(done.stdout)

    def test_it_writes_from_the_file_and_removes_it(self):
        code, now = self.send(self.ask(read=True))
        self.assertEqual(0, code)
        code, got = self.send(self.ask(base=now["base"], items=[{"kind": "next", "text": "fill in row 14", "by": "user"}]))
        self.assertEqual((0, True), (code, got["wrote"]), got)
        self.assertIn("fill in row 14", self.thread.read_text(encoding="utf-8"))

    def test_an_old_file_and_one_of_other_work_are_refused(self):
        before = self.thread.read_bytes()
        code, got = self.send(self.ask(items=[]), age=wl.MAX_AGE + 5)
        self.assertEqual((1, "request"), (code, got["refused"]))
        self.assertIn("more than ten minutes old", got["say"])
        code, got = self.send(self.ask(), folder=self.root / "Zones" / "Home" / "Garden" / "Threads" / "Beds")
        self.assertEqual((1, "request"), (code, got["refused"]))
        self.assertIn("in the folder of other work", got["say"])
        self.assertEqual(before, self.thread.read_bytes())

    def test_opening_a_thread_takes_away_an_old_leftover(self):
        old, new = self.put("{}", age=wl.MAX_AGE + 5), self.put("{}", name=".wrap-live.json")
        done = subprocess.run([sys.executable, "-B", "System/tools/scaffold.py", "checkpoint"], input=json.dumps(self.ask(read=True)), cwd=str(self.root),
                              capture_output=True, text=True, env=dict(os.environ))
        self.assertEqual(0, done.returncode, done.stdout + done.stderr)
        self.assertEqual((False, True), (old.exists(), new.exists()))


class Recovery(test_recover.Case):
    """A session that wrote its words to the request file is offered after a crash, and says nothing once it is wrapped."""

    def test_it_is_offered_until_it_is_wrapped(self):
        for host in test_recover.HOSTS:
            for tool in ("wrap.py", "scaffold.py checkpoint"):
                for cwd, line in ((self.root, 'python3 System/tools/%s < "Zones/Work/Acme Review/Threads/Pricing/%s"'),
                                  (self.project, 'python3 ../../../System/tools/%s < "../../../Zones/Work/Acme Review/Threads/Pricing/%s"'),
                                  (self.thread, "python3 ../../../../../System/tools/%s < %s")):
                    with self.subTest(host.host, tool=tool, cwd=cwd.name):
                        self.clear()
                        s = self.session(host, cwd=cwd).user("Tier two at 40").write(self.thread / NAME, "{}").run(line % (tool, NAME))
                        s.write(self.thread / "sheet.md").save(self.home)
                        self.assertOffers(s, line)
                        rel = self.note.relative_to(self.root).as_posix()
                        test_recover.wrap_lock.end(self.root, rel, now=self.now - test_recover.HOUR)
                        self.assertSilent(line)
                        test_recover.wrap_lock.done_path(self.root, rel).unlink()


class Walls(read_guard_case.GuardCase):
    def test_no_session_of_another_zone_reads_the_file(self):
        self.settings(**{"read-guard": "enforce"})
        path = read_guard_case.put(self.root / "Zones/Work/Acme/Threads/Kickoff" / NAME, "{}")
        for home, want in ((self.birch, "deny"), (self.cedar, "deny"), (self.acme, None)):
            for reply in (self.read(path, home), self.call("Bash", {"command": "cat '%s'" % path}, home)):
                with self.subTest(home.name):
                    self.assertEqual(want, self.decision(reply)[0] if reply else None)


class Words(unittest.TestCase):
    """No page teaches a command on the installer's allow list with its text inside the command, over several lines."""

    def test_no_here_document_for_a_command_on_the_allow_list(self):
        pages = [p for top in ("template", "extras", "docs") for p in (REPO / top).rglob("*.md")]
        self.assertGreater(len(pages), 100)
        for page in pages:
            found = re.findall(r"python3 [^\n]*System/(?:tools|skills)/[^\n]*<<", page.read_text(encoding="utf-8"))
            self.assertEqual([], found, str(page.relative_to(REPO)))

    def test_the_skill_gives_the_form_and_the_place(self):
        texts = [p.read_text(encoding="utf-8") for p in sorted((REPO / "template/System/skills/threads").rglob("*.md"))]
        text = " ".join(" ".join(texts).split())
        for needle in ("python3 System/tools/wrap.py < Zones/Work/Acme/Threads/Pricing/.wrap-7f3a.json",
                       "python3 System/tools/scaffold.py checkpoint < Zones/Work/Acme/Threads/Pricing/.wrap-7f3a.json",
                       "in the folder of the note it is about", "Put nothing before `python3`: no `cd`, no variable",
                       "a second call needs a new file with a new name", "never read, use, commit or remove it"):
            self.assertIn(needle, text)


if __name__ == "__main__":
    unittest.main()
