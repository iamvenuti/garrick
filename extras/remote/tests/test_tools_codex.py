"""A Codex session that Garrick drives (#1018): each refusal of a start, each kind of request, and what is left after a stop. With a stand-in for `codex app-server`;
test_tools_codex_real.py asks the real one."""

from __future__ import annotations

import json
import os
import signal
import subprocess
import unittest
from pathlib import Path
from unittest import mock

from codex_support import CodexCase
from remote_fixture import mod
from tools import session_start as ss, session_state, turn_codex as tc, turn_record as tr, turn_sort as sort, turn_start as begin, turns

ODD = "\x0b\x0c\x1c\x1d\x1e\x85\u2028\u2029\r"          # each can look like the end of a line, or hide that there is none
ADD = {"kind": {"type": "add"}, "diff": "harbour\n"}


class Words(unittest.TestCase):
    """What is read of Codex's own forms, with nothing started."""

    def test_the_oldest_version_and_the_forms_that_are_none(self):
        good = ["0.180.0-alpha.5.1", "0.180.0-alpha.5.2", "0.180.0-alpha.10", "0.180.0-beta", "0.180.0-rc.1", "0.180.0", "0.181.0-alpha.1", "1.0.0"]
        bad = ["0.180.0-alpha.5", "0.180.0-alpha.4.9", "0.179.9", "0.180.0-nightly.9", "0.180", "0.180.0-alpha.5.1+x", "9", "", "0.180.0-alpha.5.1 extra", "v0.181.0"]
        for v in good:
            self.assertGreaterEqual(tc.version("codex-cli %s\n" % v), tc.OLDEST, v)
        for v in bad:
            got = tc.version("codex-cli %s\n" % v)
            self.assertTrue(got is None or got < tc.OLDEST, v)
        self.assertIsNone(tc.version("codex 9.0.0"))
        self.assertIsNone(tc.version(None))

    def test_a_file_of_rules_lets_unless_each_rule_plainly_asks_or_forbids(self):
        for text in ("", "# a note\n", 'prefix_rule(pattern=["git"], decision="prompt")\n', 'prefix_rule(pattern=["rm"], decision="forbidden", justification="no")\n'):
            self.assertFalse(tc.lets(text), text)
        for text in ('prefix_rule(pattern=["git"], decision="allow")', 'prefix_rule(pattern=["git"])', 'prefix_rule(["git"], "prompt")', 'd="allow"\nprefix_rule(pattern=["a"], decision=d)',
                     'prefix_rule(pattern=["a"], decision="prompt", **x)', 'network_rule(host="a.example", decision="allow")', 'load("x")', "prefix_rule(", 'if True:\n  prefix_rule(pattern=["a"], decision="prompt")',
                     'prefix_rule(pattern=["a"], decision="prompt", decision2="allow") if x else y', 'prefix_rule(pattern=["a"], decision="pro" "mpt" + "")'):
            self.assertTrue(tc.lets(text), text)

    def test_a_command_is_one_shell_with_one_text(self):
        self.assertEqual("ls 'a b'; echo \"x\"", tc.script("/bin/zsh -c 'ls '\"'\"'a b'\"'\"'; echo \"x\"'"))
        for c in (None, "", "ls", "/bin/zsh -lc ls", "/bin/zsh -c", "/bin/zsh -c ls x", "/tmp/zsh -c ls", "zsh -c ls", "/bin/zsh -c 'ls", "/bin/zsh -c ' '", "env /bin/zsh -c ls", ["/bin/zsh", "-c", "ls"]):
            self.assertIsNone(tc.script(c), c)

    def test_a_change_fits_line_by_line_or_is_none(self):
        was = "one\ntwo\nthree\nfour\n"
        self.assertEqual("one\n2\nthree\nfour\n", tc.patched(was, "@@ -1,3 +1,3 @@\n one\n-two\n+2\n three\n"))
        self.assertEqual("one\ntwo\nthree\nfour\nfive", tc.patched(was, "@@ -4 +4,2 @@\n four\n+five\n\\ No newline at end of file\n"))
        self.assertEqual("zero\n" + was, tc.patched(was, "@@ -0,0 +1 @@\n+zero\n"))
        for diff in ("@@ -1,2 +1,2 @@\n one\n-TWO\n+2\n", "-two\n+2\n", "@@ -1,3 +1,3 @@\n one\n-two\n+2\n", "@@ -9 +9 @@\n-x\n+y\n", "@@ -1 +1 @@\n?one\n", "junk"):
            self.assertIsNone(tc.patched(was, diff), diff)

    def test_a_line_ends_where_codex_ends_it(self):
        """With one of these above the place, the change goes to the line that Codex counts, and the edit names that one."""
        for c in ODD:
            was = "x%sy\n# Alice\npaid: no\n# Bob\npaid: no\n" % (c * 2)
            then = tc.patched(was, "@@ -4,2 +4,2 @@\n # Bob\n-paid: no\n+paid: yes\n")
            self.assertEqual("x%sy\n# Alice\npaid: no\n# Bob\npaid: yes\n" % (c * 2), then, repr(c))
            self.assertEqual("# Bob\npaid: no", tc.edit("/n.md", was, then)["old_string"], repr(c))

    def test_the_edit_gives_exactly_the_new_text(self):
        for was, then in (("a\nb\nc\n", "a\nB\nc\n"), ("x\nx\nx\n", "x\ny\nx\n"), ("a\nb\n", "a\n"), ("a\nb\n", "a\nn\nb\n"), ("a\n\n\nb\n", "a\n\nb\n"), ("a", "a\nb\n"), ("a\nb\na\nb\n", "a\nb\na\nc\n")):
            got = tc.edit("/n.md", was, then)
            self.assertEqual(1, was.count(got["old_string"]), (was, got))
            self.assertEqual(then, was.replace(got["old_string"], got["new_string"], 1), (was, got))

    def test_the_edit_names_a_place_that_no_other_overlaps(self):
        """`k, k` stands twice in `k, k, k`: a reader could not tell which of the two is meant."""
        for was, then in (("a\nk\nk\nk\nb\n", "a\nk\nk\nb\n"), ("k\nk\nk\n", "k\nn\nk\n"), ("k\nk\nk\n", "k\nk\n"), ("k\nk\nk\n", "n\nk\nk\n")):
            old = tc.edit("/n.md", was, then)["old_string"]
            self.assertEqual(-1, was.find(old, was.find(old) + 1), (was, old))
            self.assertEqual(then, was.replace(old, tc.edit("/n.md", was, then)["new_string"], 1))

    def test_toml(self):
        self.assertEqual('{"a b"="r", "q\\"\\\\"=true, "l"=["x", 1]}', tc.toml({"a b": "r", 'q"\\': True, "l": ["x", 1]}))


class Profile(CodexCase):
    def made(self, walled=None, held=(), closed=(), zone="Work"):
        return tc.profile(sort.Place(self.root, zone, self.home, "", walled, closed), held)

    def test_there_is_no_profile_that_denies_nothing(self):
        """Codex lets a saved rule of the owner's take a command out of the sandbox where a profile denies nothing: the whole gate rests on this."""
        ws = str(self.root)
        for walled in (None, {}, {"Work": False}, {"Work": True, "Home": False}):
            for held in ((), ("Work", "Home")):
                made = self.made(walled, held)
                for p in ("System/.sessions", "System/generated", ".git"):
                    self.assertEqual("deny", made["%s/%s" % (ws, p)], (walled, held))
        for p in ("System/.sessions", "System/generated"):
            self.assertFalse((self.root / p / "x").exists())                       # denied whether it is there or not

    def test_every_other_zone_is_denied_unless_it_is_open_and_held(self):
        ws = str(self.root)
        (self.root / "Zones" / "Garden").mkdir()
        made = self.made({"Work": True, "Home": True, "Later": True, "Open": False, "Shared": False}, ("Work", "Home", "Shared"))
        for z in ("Home", "Later", "Open", "Garden"):                               # walled and held, walled and not made yet, open and not held, not told of at all
            self.assertEqual("deny", made.get("%s/Zones/%s" % (ws, z)), z)
        self.assertNotIn(ws + "/Zones/Shared", made)                                # open and held: outside the profile, so it asks
        self.assertEqual("read", made[ws + "/Zones/Work"])

    def test_keys_stores_and_second_names_are_denied(self):
        ws = str(self.root)
        (self.zone / "deep").mkdir()
        (self.zone / "deep" / "API_TOKEN").write_text("k")
        (self.zone / "deep" / "star*.pem").write_text("k")
        (self.root / "Zones" / "Home").mkdir(exist_ok=True)
        (self.root / "Zones" / "Home" / "s.md").write_text("s")
        os.link(str(self.root / "Zones" / "Home" / "s.md"), str(self.zone / "second.md"))
        settings = self.zone / ".git" / "config"
        settings.write_text(settings.read_text() + '[remote "o"]\n\turl = https://me:word@example.com/x\n')
        made = self.made({"Work": True}, (), (self.remote, self.jobs))
        for p in (ws + "/Zones/Work/deep/API_TOKEN", ws + "/Zones/Work/deep/star?.pem", ws + "/Zones/Work/second.md", ws + "/Zones/Work/.git/config", ws + "/Zones/Work/.git", ws + "/Zones/Work/**/*.pem", ws + "/Inbox",
                  ws + "/Wikis/Meetings/raw/inbox", os.path.realpath(self.remote), str(self.jobs), str(self.home / ".ssh"), str(self.home / ".codex"), str(self.home / ".claude"), str(self.home / ".config"),
                  "/Library/Keychains"):
            self.assertEqual("deny", made.get(p), p)
        self.assertNotIn(ws + "/Wikis/Meetings", made)

    def test_what_cannot_be_held_starts_nothing(self):
        with mock.patch.object(tc, "MOST_SEEN", 1), self.assertRaises(begin.Stop):
            self.made()
        with self.assertRaises(begin.Stop):
            self.made(closed=(self.zone,))
        odd = self.root / "Zones" / "Od[d]"
        odd.mkdir()
        with self.assertRaises(begin.Stop):
            self.made(zone="Od[d]")

    def test_a_workspace_in_a_temporary_folder_that_codex_opens_starts_nothing(self):
        for ws in ("/private/tmp/acme", "/tmp/acme", "/private/var/tmp/acme", "/var/tmp/a/b", "/private/TMP/acme"):
            with self.assertRaises(begin.Stop) as e:
                tc.profile(sort.Place(ws, "Work", self.home, "", {"Work": True}, ()))
            self.assertEqual(tc.TEMP_SAY, str(e.exception), ws)
        for p in ("/private/tmp", "/private/var/tmp"):
            self.assertEqual("deny", self.made()[p])

    def test_the_command_holds_the_limits_and_none_of_the_words(self):
        got = tc.argv("/x/codex", "garrick_1", {"/a": "deny"}, ["hooks"], ["od d"])
        self.assertEqual(("/x/codex", "app-server"), (got[0], got[-1]))
        said = got[2:-1:2]
        for want in ('permissions.garrick_1.filesystem={"/a"="deny"}', "permissions.garrick_1.network.enabled=false", 'default_permissions="garrick_1"', 'approval_policy="on-request"',
                     'approvals_reviewer="user"', "features.hooks=false", 'mcp_servers={"od d"={"enabled"=false}}', 'web_search="disabled"', "allow_login_shell=false", "notify=[]", "agents.enabled=false"):
            self.assertIn(want, said)


class Start(CodexCase):
    def refused(self, got, words, code=None):
        self.assertIn(words, got.get("say", ""), got)
        self.assertNotIn(got.get("state"), ("started", "preview"))
        if code:
            self.assertEqual(code, got["error"])
        self.assertEqual([], tr.sessions(self.remote))

    def test_a_call_that_names_no_engine_is_as_before(self):
        a = ss.preview(self.s, "Work", driven_by="garrick")
        self.assertEqual({"state", "zone", "folder", "mac", "name", "driven_by", "confirmation", "say"}, set(a))
        self.assertIn("a session of Claude Code named", a["say"])
        self.assertNotIn("Codex", json.dumps(a))
        b = ss.preview(self.s, "Work", driven_by="garrick", engine="claude")
        self.assertEqual({k: v for k, v in a.items() if k != "confirmation"}, {k: v for k, v in b.items() if k != "confirmation"})
        sid = self.open()
        self.assertNotIn("engine", turns.row(tr.session(self.remote, sid)))
        self.assertNotIn("engine", tr.session(self.remote, sid))

    def test_the_preview_names_codex_and_says_what_it_has_not(self):
        got = self.preview()
        self.assertEqual("codex", got["engine"])
        for words in ("a session of Codex, not of Claude Code", "no connectors, no web search", "what this Mac says of itself: its settings files, name, serial number, network setup, accounts and apps",
                      "Every command that does more", "A command or a script that only reads there does not ask"):
            self.assertIn(words, got["say"])
        said = {k: mod("switches").row(k)["detail"] for k in ("work", "codex")}
        many = {k: len([x for x in v.replace("\n\n", " ").split(". ") if x]) for k, v in said.items()}
        self.assertLessEqual(many["codex"], many["work"] + 1, many)                   # what a switch gives away is read before it is ticked
        for words in ("The switch for Claude Code does not cover Codex", "Without asking, the session may read, also by a command or a script,", "in Telegram or at the Mac", "and Codex's",
                      "the names in your context file, for every zone", "Garrick cannot check who said yes", "its commands reach no network", "what this Mac says of itself", "Every command that does more"):
            self.assertIn(words, said["codex"])

    def test_a_yes_for_claude_code_is_none_for_codex(self):
        self.switch_codex(False)
        self.refused(self.preview(), "a switch of its own", "sessions_off")
        self.assertEqual("preview", ss.preview(self.s, "Work", driven_by="garrick")["state"])
        self.switch_codex(True)
        self.switch(False)
        self.assertEqual("preview", self.preview()["state"])
        self.refused(ss.preview(self.s, "Work", driven_by="garrick"), "is off for this connection", "sessions_off")
        self.assertNotIn("session_send", ss.unlisted("grant-one", self.remote))
        self.switch_codex(False)
        self.assertIn("session_send", ss.unlisted("grant-one", self.remote))

    def test_a_confirmation_of_one_engine_opens_none_of_the_other(self):
        shown = self.preview()
        got = ss.start(self.s, "Work", confirmation=shown["confirmation"], driven_by="garrick")
        self.refused(got, "", "not_confirmed")

    def test_codex_works_from_the_chat_only_and_no_other_engine_is_known(self):
        self.refused(ss.preview(self.s, "Work", engine="codex"), "driven_by garrick", "bad_name")
        self.refused(ss.preview(self.s, "Work", driven_by="garrick", engine="gemini"), "claude or of codex", "bad_name")

    def test_not_there_never_used_too_old_and_mute(self):
        with mock.patch.dict(os.environ, {"GARRICK_CODEX": str(self.home / "none")}):
            self.refused(self.preview(), "Codex is not on this Mac", "no_codex")
        self.codex(version="codex-cli 0.179.0")
        self.refused(self.preview(), "older than 0.180.0-alpha.5.1", "no_codex")
        self.codex(version="codex 1")
        self.refused(self.preview(), "older than", "no_codex")
        self.codex()
        (self.home / ".codex").rmdir()
        self.refused(self.preview(), "never used", "no_codex")

    def test_the_owners_rules_that_let_commands_run_stop_the_start_and_say_where(self):
        for where in (self.home / ".codex" / "rules", self.root / ".codex" / "rules", self.zone / ".codex" / "rules"):
            where.mkdir(parents=True)
            f = where / "default.rules"
            f.write_text('prefix_rule(pattern=["git", "push"], decision="allow")\n')
            self.refused(self.begin(), "default.rules", "not_started")
            f.write_text('prefix_rule(pattern=["git", "push"], decision="prompt")\n')
            ss.end(self.s, self.open_codex())
            f.unlink()
        self.assertEqual(3, len(self.lines("codex-starts")))                         # nothing of Codex ran where a rule lets

    def test_settings_of_the_project_stop_the_start_and_say_where(self):
        for where in (self.root / ".codex", self.root / "Zones" / ".codex", self.zone / ".codex"):
            where.mkdir()
            (where / "config.toml").write_text("")
            self.refused(self.begin(), "config.toml", "not_started")
            (where / "config.toml").unlink()
            (where / "config.toml").symlink_to(self.home / "none")
            self.refused(self.begin(), "config.toml", "not_started")
            (where / "config.toml").unlink()
        self.assertEqual([], self.lines("codex-starts"))
        own = {"name": {"type": "sessionFlags"}, "config": {}}
        for layers in ([own, {"name": {"type": "project", "dotCodexFolder": "/w/.codex"}, "config": {"model": "m"}}], [own, {"name": {"type": "project"}, "config": None}],
                       [{"name": {"type": "project", "dotCodexFolder": "/w/.codex"}, "disabledReason": "not trusted", "config": {"model": "m"}}]):
            self.codex(layers=layers)
            self.refused(self.begin(), "settings of its own for Codex", "not_started")
        for layers in (None, {}, ["x"], [{"name": "project"}]):
            self.codex(layers=layers)
            self.refused(self.begin(), "did not take the limits", "not_started")

    def test_settings_that_a_session_wrote_do_not_count_at_the_next_prompt(self):
        """After a yes a session can write them, with a patch or a command: the prompt after it does not go in."""
        made = "mkdir -p .codex; echo 'model=\"x\"' > .codex/config.toml"
        self.codex({"command": made}, {"say": "Done."})
        sid = self.open_codex()
        self.send(sid)
        a = tr.approvals(self.remote, sid)[0]
        self.assertEqual("outside", a["way"])
        tr.answer(self.remote, sid, a["id"], True, "mac", a["digest"])
        self.over(sid)
        self.assertTrue((self.zone / ".codex" / "config.toml").exists())
        before = len(self.lines("codex-calls"))
        got = self.send(sid)
        self.assertEqual("failed", got["state"], got)
        self.assertIn("settings of its own for Codex", got["say"])
        self.assertEqual(before, len(self.lines("codex-calls")))

    def test_a_network_that_opens_stops_it(self):
        self.codex(knock=True)
        self.refused(self.begin(), "or a network, could be opened", "not_started")
        self.codex(probe="net\n0\nend\n")
        self.refused(self.begin(), "or a network, could be opened", "not_started")

    def test_an_answer_that_is_not_this_start_stops_it(self):
        name = "conf['default_permissions']"
        for change in ("conf['permissions'][%s]['filesystem'].pop(sorted(conf['permissions'][%s]['filesystem'])[1])" % (name, name),
                       "conf['permissions'][%s]['filesystem']['/Users'] = 'read'" % name, "conf['permissions'][%s]['network']['enabled'] = True" % name,
                       "conf['permissions'][%s]['extends'] = ':workspace'" % name, "conf['permissions'] = {}", "conf['default_permissions'] = 'other'", "conf['features']['hooks'] = True",
                       "conf['web_search'] = 'live'", "conf['notify'] = ['/bin/x']", "conf['agents'] = None", "conf['allow_login_shell'] = True", "conf['shell_environment_policy']['include_only'] = None"):
            self.codex(config=change)
            self.refused(self.begin(), "did not take the limits", "not_started")
        self.codex(features=["apps", "plugins"])
        self.refused(self.begin(), "did not take the limits", "not_started")

    def test_a_place_that_opens_stops_it(self):
        for probe in ("0\n3\nend\n", "end\n", "0\n", ""):
            self.codex(probe=probe)
            self.refused(self.begin(), "could be opened", "not_started")

    def test_silence_stops_it_and_leaves_nothing(self):
        for at in ("initialize", "config/read", "command/exec"):
            self.codex(silent=at)
            with mock.patch.object(tc, "ANSWER", 1):
                self.refused(self.begin(), "did not answer in time", "not_started")

    def test_a_connector_of_the_owners_is_turned_off_by_name(self):
        self.codex(servers=["pigeon", "od d"])
        self.open_codex()
        last = self.lines("codex-starts")[-1]["argv"]
        self.assertIn('mcp_servers={"od d"={"enabled"=false}, "pigeon"={"enabled"=false}}', last)
        self.codex(config="conf['mcp_servers'] = {'late%d' % os.getpid(): {'enabled': True}}")
        self.assertIn("its connectors", self.begin()["say"])

    def test_the_answer_to_the_conversation_is_checked_before_the_prompt_goes(self):
        for answer in ({"approvalPolicy": "never"}, {"approvalsReviewer": "auto_review"}, {"activePermissionProfile": None}, {"activePermissionProfile": {"id": ":workspace"}}, {"cwd": "/"},
                       {"sandbox": {"type": "dangerFullAccess"}}, {"sandbox": {"type": "readOnly", "networkAccess": True}}, {"instructionSources": ["/etc/x.md"]}, {"thread": {}}):
            self.codex({"say": "no"}, answer=answer)
            sid = self.open_codex()
            got = self.send(sid)
            self.assertEqual("failed", got["state"], (answer, got))
            self.assertIn("did not take the limits", got["say"])
            self.assertNotIn("turn/start", [c[0] for c in self.lines("codex-calls")])
            ss.end(self.s, sid)

    def test_what_codex_gets(self):
        self.codex({"say": "It is done. All of it."})
        with mock.patch.dict(os.environ, {"OPENAI_API_KEY": "sk-owner", "CODEX_API_KEY": "k"}):
            sid = self.open_codex()
            got = self.send(sid, "Look at the tulips.")
        self.assertEqual(("done", "codex"), (got["state"], got["engine"]), got)
        self.assertIn("It is done.", got["say"])
        for call in self.lines("codex-starts"):
            self.assertFalse(set(call["env"]) - {"HOME", "PATH", "SHELL", "LANG", "TERM", "USER", "LOGNAME", "TMPDIR", "CODEX_HOME", "__CF_USER_TEXT_ENCODING", "LC_CTYPE", "PWD", "SHLVL", "_"}, call["env"])
            self.assertEqual(str(self.home / ".codex"), call["env"]["CODEX_HOME"])
            self.assertNotIn("tulips", json.dumps(call["argv"]))
            self.assertNotIn("Rule marker", json.dumps(call["argv"]))
        calls = dict(self.lines("codex-calls"))
        self.assertIn("Rule marker one", calls["thread/start"]["developerInstructions"])
        self.assertIn("Do not use git to commit", calls["thread/start"]["developerInstructions"])
        self.assertIn("Look at the tulips.", calls["turn/start"]["input"][0]["text"])

    def test_the_second_prompt_goes_on_with_the_same_conversation_and_the_rules_of_now(self):
        self.codex({"say": "One."})
        sid = self.open_codex()
        self.send(sid)
        (self.root / "System" / "rules.md").write_text("# Rules\n\nRule marker two.\n")
        self.assertEqual("done", self.send(sid)["state"])
        resumed = [p for k, p in self.lines("codex-calls") if k == "thread/resume"]
        self.assertEqual("01a2c150-0000-7000-8000-000000000001", resumed[0]["threadId"])
        put = [p for k, p in self.lines("codex-calls") if k == "thread/inject_items"]
        self.assertEqual((1, "developer"), (len(put), put[0]["items"][0]["role"]))
        self.assertIn("Rule marker two", put[0]["items"][0]["content"][0]["text"])
        self.assertEqual("done", self.send(sid)["state"])
        self.assertEqual(1, len([1 for k, _p in self.lines("codex-calls") if k == "thread/inject_items"]))
        self.codex(lost=True)
        self.assertIn("does not find this session's conversation", self.send(sid)["say"])
        self.codex(thread="01a2c150-0000-7000-8000-000000000002")
        self.assertIn("does not find this session's conversation", self.send(sid)["say"])


class Requests(CodexCase):
    def note(self, name="tulip.md", **more):
        return {"change": [dict(ADD, path=str(self.zone / name))], **more}

    def told(self):
        return self.lines("codex-told")

    def waits(self, sid):
        got = turns.read(self.s, sid)
        self.assertEqual("waiting", got["state"], got)
        return next(a for a in tr.approvals(self.remote, sid) if a["id"] == got["waiting"][0]["approval"]), got

    def test_a_new_note_waits_in_the_chat_and_a_command_outside(self):
        self.codex(self.note(), {"command": "echo made > made.txt"}, {"command": "echo made >> made.txt"}, {"say": "Done."})
        sid = self.open_codex()
        self.send(sid)
        a, got = self.waits(sid)
        self.assertEqual(("chat", "Write", True), (a["way"], a["tool"], got["waiting"][0]["yes_in_this_chat"]))
        self.assertFalse((self.zone / "tulip.md").exists())
        turns.approve(self.s, sid, a["id"], "yes")
        self.assertEqual("harbour\n", (self.zone / "tulip.md").read_text())
        a, got = self.waits(sid)
        self.assertEqual(("outside", "Bash", "echo made > made.txt"), (a["way"], a["tool"], a["exact"]))
        self.assertEqual("needs_the_owner", turns.approve(self.s, sid, a["id"], "yes")["error"])
        self.assertEqual("Work (Codex)", tr.open_now(self.remote, self.root)[0]["name"])
        self.assertTrue(tr.answer(self.remote, sid, a["id"], True, "mac", a["digest"])[0])
        self.until(lambda: (self.zone / "made.txt").exists())
        b, _ = self.until(lambda: self.waits(sid))                                   # a yes was for that one: the next asks by itself
        self.assertNotEqual(a["id"], b["id"])
        self.assertEqual("codex", session_state.answer(self.s, sid).get("engine"))
        turns.approve(self.s, sid, b["id"], "no")
        self.over(sid)
        self.assertEqual("made\n", (self.zone / "made.txt").read_text())
        self.assertEqual(["accept", "accept", "decline"], [t[1]["decision"] for t in self.told()])

    def test_the_same_command_twice_asks_twice(self):
        self.codex({"command": "echo a >> n.txt"}, {"command": "echo a >> n.txt"}, {"say": "Done."})
        sid = self.open_codex()
        self.send(sid)
        seen = set()
        for _ in range(2):
            a, _got = self.until(lambda: next(((a, 1) for a in tr.approvals(self.remote, sid) if a["state"] == "waiting" and a["id"] not in seen), None))
            seen.add(a["id"])
            tr.answer(self.remote, sid, a["id"], True, "mac", a["digest"])
            self.until(lambda: tr.approval(self.remote, sid, a["id"]).get("taken"))
        self.over(sid)
        self.assertEqual(2, len(seen))

    def test_a_plain_look_out_of_the_sandbox_waits_too(self):
        self.codex({"command": "ls ."})
        sid = self.open_codex()
        self.send(sid)
        self.assertEqual("outside", self.waits(sid)[0]["way"])

    def test_what_is_declined_with_no_question(self):
        (self.root / "Zones" / "Home").mkdir(exist_ok=True)
        (self.zone / "old.md").write_text("one\n")
        there = str(self.zone / "old.md")
        steps = [{"command": "ls x", "with": {"kind": "writeStdin"}}, {"command": "ls x", "with": {"kind": None}}, {"command": "ls x", "with": {"cwd": "/"}}, {"command": "ls x", "with": {"cwd": None}},
                 {"command": "ls x", "with": {"networkApprovalContext": {"host": "a.example"}}}, {"command": "ls x", "with": {"additionalPermissions": {"network": {"enabled": True}}}},
                 {"command": "ls x", "with": {"approvalId": "sub"}}, {"command": "ls x", "with": {"environmentId": "far"}}, {"command": "ls x", "with": {"threadId": "other"}},
                 {"command": "ls x", "with": {"command": "/bin/zsh -lc 'ls x'"}}, {"command": "ls x", "with": {"command": "rm -rf x"}},
                 {"command": "cat %s/System/.sessions/x" % self.root}, {"command": "cat ../Home/x.md"},
                 self.note(**{"with": {"grantRoot": str(self.zone)}}), {"change": [dict(ADD, path=str(self.zone / "a.md")), dict(ADD, path=str(self.zone / "b.md"))]}, {"change": []},
                 {"change": [dict(ADD, path="a.md")]}, {"change": [dict(ADD, path=there)]}, {"change": [{"path": there, "kind": {"type": "delete"}, "diff": "one\n"}]},
                 {"change": [{"path": there, "kind": {"type": "update", "move_path": "/x.md"}, "diff": "@@ -1 +1 @@\n-one\n+two\n"}]},
                 {"change": [{"path": there, "kind": {"type": "update", "move_path": None}, "diff": "@@ -1 +1 @@\n-ONE\n+two\n"}]},
                 {"change": [dict(ADD, path=str(self.root / "Zones" / "Home" / "n.md"))]}, {"change": [dict(ADD, path=str(self.root / "System" / "generated" / "n.md"))]}]
        self.codex(*steps, {"say": "Done."})
        sid = self.open_codex()
        got = self.send(sid)
        self.assertEqual("done", got["state"], got)
        self.assertEqual([], tr.approvals(self.remote, sid))
        self.assertEqual(["decline"] * len(steps), [t[1].get("decision") for t in self.told()])
        self.assertEqual("one\n", (self.zone / "old.md").read_text())

    def test_the_other_kinds_of_request(self):
        self.codex({"ask": "item/permissions/requestApproval", "with": {"permissions": {"network": {"enabled": True}}}}, {"ask": "mcpServer/elicitation/request", "with": {"serverName": "p"}},
                   {"ask": "item/tool/requestUserInput", "with": {"questions": []}}, {"ask": "item/tool/call"}, {"ask": "execCommandApproval", "with": {"command": ["ls"]}}, {"ask": "applyPatchApproval"},
                   {"ask": "account/chatgptAuthTokens/refresh"}, {"ask": "something/new"}, {"say": "Done."})
        sid = self.open_codex()
        self.assertEqual("done", self.send(sid)["state"])
        got = [t[1] for t in self.told()]
        self.assertEqual([{"permissions": {}, "scope": "turn"}, {"action": "decline", "content": None}, {"answers": {}}], got[:3])
        self.assertTrue(all(g["error"]["code"] == -32601 for g in got[3:]), got)
        self.assertEqual([], tr.approvals(self.remote, sid))

    def test_a_change_of_a_note_is_told_as_the_change_it_is(self):
        (self.zone / "plan.md").write_text("one\ntwo\nthree\n")
        self.codex({"change": [{"path": str(self.zone / "plan.md"), "kind": {"type": "update", "move_path": None}, "diff": "@@ -1,3 +1,3 @@\n one\n-two\n+2\n three\n"}], "then": "one\n2\nthree\n"}, {"say": "Done."})
        sid = self.open_codex()
        self.send(sid)
        a, got = self.waits(sid)
        self.assertEqual("%s\n\nTaken out:\ntwo\n\nIn its place:\n2" % (self.zone / "plan.md"), a["exact"])
        (self.zone / "plan.md").write_text("one\ntwo\nthree\nfour\n")
        turns.approve(self.s, sid, a["id"], "yes")
        self.over(sid)
        self.assertEqual("changed", tr.approval(self.remote, sid, a["id"])["state"])
        self.assertEqual("one\ntwo\nthree\nfour\n", (self.zone / "plan.md").read_text())

    def test_a_text_with_a_hidden_line_end_is_never_asked_in_the_chat(self):
        """In the note, in the change and in a new note, one row for each character: declined, and the note stays. A Windows line end is none of them."""
        steps, path = [], lambda n: str(self.zone / ("n%d.md" % n))
        for n, c in enumerate(ODD):
            (self.zone / ("n%d.md" % n)).write_text("a%sb\none\n" % c, encoding="utf-8")
            (self.zone / ("n%d.md" % (n + 20))).write_text("one\n")
            change = {"type": "update", "move_path": None}
            steps += [{"change": [{"path": path(n), "kind": change, "diff": "@@ -2 +2 @@\n-one\n+two\n"}]}, {"change": [{"path": path(n + 20), "kind": change, "diff": "@@ -1 +1 @@\n-one\n+t%swo\n" % c}]},
                      {"change": [{"path": path(n + 40), "kind": {"type": "add"}, "diff": "a%sb\n" % c}]}]
        self.codex(*steps, {"say": "Done."})
        sid = self.open_codex()
        self.assertEqual("done", self.send(sid)["state"])
        self.assertEqual([], tr.approvals(self.remote, sid))
        self.assertEqual(["decline"] * 27, [t[1]["decision"] for t in self.told()])
        self.assertEqual(18, len(list(self.zone.glob("n*.md"))))
        self.assertIsNone(tc.BREAKS.search("a\r\nb\r\n"))

    def test_a_file_that_is_not_what_was_agreed_stops_the_turn(self):
        """Somebody else writes in it after the yes, or Codex writes another text, or says that it did what it did not: the owner is told, and the copy stays."""
        note = self.zone / "plan.md"
        edit = {"change": [{"path": str(note), "kind": {"type": "update", "move_path": None}, "diff": "@@ -1,2 +1,2 @@\n one\n-two\n+2\n"}], "then": "one\n2\n"}
        for step, name in ((dict(edit, meddle="one\n2\nthree\n"), "plan.md"), (dict(edit, then="1\ntwo\n"), "plan.md"), (dict(edit, unwritten=1), "plan.md"), (dict(edit, meddle="x", status="failed"), "plan.md"),
                           (dict(edit, meddle="x", unsaid=1), "plan.md"), (self.note(meddle="other\n"), "tulip.md"), (self.note(unwritten=1), "tulip.md")):
            note.write_text("one\ntwo\n")
            if (self.zone / "tulip.md").exists():
                (self.zone / "tulip.md").unlink()
            self.codex(step, {"say": "Done."})
            sid = self.open_codex()
            self.send(sid)
            a, _ = self.waits(sid)
            turns.approve(self.s, sid, a["id"], "yes")
            self.over(sid)
            got = turns.read(self.s, sid)
            self.assertEqual("stopped", got["state"], (step, got))
            self.assertIn("The file %s is not what the yes was for" % name, got["say"])
            if name == "plan.md" and note.read_text() != "one\ntwo\n":
                self.assertIn("one\ntwo\n", [p.read_text() for p in (self.remote).rglob("plan.md")], "the copy went")
            ss.end(self.s, sid)
        for step in (dict(edit, unwritten=1, status="failed"), dict(edit, unsaid=1), edit):       # not done and as it was, done and not told of, and done
            note.write_text("one\ntwo\n")
            self.codex(step, {"say": "Done."})
            sid = self.open_codex()
            self.send(sid)
            turns.approve(self.s, sid, self.waits(sid)[0]["id"], "yes")
            self.over(sid)
            self.assertEqual("done", turns.read(self.s, sid)["state"], step)
            ss.end(self.s, sid)

    def test_the_change_is_held_to_the_text_it_was_worked_out_from(self):
        """Between the reading for the question and the fingerprint of the question a file can change too: the yes goes to the text that was read."""
        e = tc.Engine(mock.Mock(place=mock.Mock(folder=self.zone)))
        note = self.zone / "plan.md"
        note.write_text("one\ntwo\n")
        e.talk, e.thread = None, "T"
        e.items["i"] = {"changes": [{"path": str(note), "kind": {"type": "update"}, "diff": "@@ -2 +2 @@\n-two\n+2\n"}]}
        ask = {"threadId": "T", "itemId": "i"}
        tool, given = e.told("item/fileChange/requestApproval", ask)
        r = {"tool_name": tool, "input": given, "item": "i"}
        self.assertTrue(e.still(r))
        note.write_text("three\ntwo\n")
        self.assertFalse(e.still(r))
        self.assertIsNone(e.told("item/fileChange/requestApproval", ask))             # one question for one change
        e.items["n"] = {"changes": [dict(ADD, path=str(self.zone / "new.md"))]}
        tool, given = e.told("item/fileChange/requestApproval", dict(ask, itemId="n"))
        self.assertTrue(e.still({"tool_name": tool, "input": given, "item": "n"}))
        (self.zone / "new.md").write_text("")
        self.assertFalse(e.still({"tool_name": tool, "input": given, "item": "n"}))

    def test_what_stops_the_turn(self):
        thread = "01a2c150-0000-7000-8000-000000000001"
        item = lambda kind: {"note": {"method": "item/started", "params": {"threadId": thread, "item": {"type": kind, "id": "z"}}}}
        for step, words in ((self.note("sneak.md", sneak=True), "Codex did not work with the rules"), (item("mcpToolCall"), "Codex did not work with"), (item("collabAgentToolCall"), "Codex did not work with"),
                            (item("webSearch"), "Codex did not work with"), ({"raw": "not json"}, "Codex gave more than"), ({"raw": "[1]"}, "Codex gave more than"), ({"exit": 3}, "Codex ended without")):
            self.codex(step, {"sleep": 30})
            sid = self.open_codex()
            got = self.send(sid)
            self.assertEqual("stopped", got["state"], (step, got))
            self.assertIn(words, got["say"])
            self.assertNotIn("Claude", got["say"])
            ss.end(self.s, sid)
        self.assertEqual([], [p for p in (self.zone / "a.md", self.zone / "b.md", self.zone / "x.txt") if p.exists()])
        self.codex({"say": "x"}, end={"status": "failed", "error": {"message": "m"}})
        self.assertEqual("failed", self.send(self.open_codex())["state"])

    def test_a_stream_that_is_huge_or_uses_a_name_twice_stops_the_turn(self):
        """A line longer than Garrick reads, one that never ends, a request with the name of one that waits, a request with no name of a kind that is known, and two changes under one name."""
        thread = "01a2c150-0000-7000-8000-000000000001"
        ask = lambda rid, cmd: {"note": {"id": rid, "method": "item/commandExecution/requestApproval", "params": {
            "kind": "command", "threadId": thread, "itemId": "z", "cwd": str(self.zone), "environmentId": "local", "command": "/bin/zsh -c '%s'" % cmd}}}
        begun = lambda name: {"note": {"method": "item/started", "params": {"threadId": thread, "item": {"type": "fileChange", "id": "z", "status": "inProgress",
                              "changes": [dict(ADD, path=str(self.zone / name))]}}}}
        for steps in ([{"huge": 17_000_000}], [{"huge": 17_000_000, "open": True}], [ask(7, "touch a.md"), ask(7, "touch b.md")], [ask("7", "ls x"), {"sleep": 0.5}, ask("7", "touch b.md")],
                      [ask([7], "touch a.md")], [ask(1.5, "touch a.md")], [begun("a.md"), begun("b.md")]):
            self.codex(*steps, {"sleep": 30})
            sid = self.open_codex()
            got = self.send(sid)
            self.until(lambda: turns.read(self.s, sid)["state"] == "stopped")
            got = turns.read(self.s, sid)
            self.assertIn("Codex gave more than", got["say"], str(steps)[:200])
            self.assertEqual([], [a for a in tr.approvals(self.remote, sid) if a["state"] in ("waiting", "yes", "used")])
            self.over(sid)
            ss.end(self.s, sid)
        self.assertEqual([], [n for n in ("a.md", "b.md") if (self.zone / n).exists()])

    def test_a_line_of_another_conversation_or_in_an_output_counts_for_nothing(self):
        thread = "01a2c150-0000-7000-8000-000000000001"
        end = {"method": "turn/completed", "params": {"threadId": thread, "turn": {"status": "completed"}}}
        self.codex({"note": {"method": "turn/completed", "params": {"threadId": "other", "turn": {"status": "completed"}}}},
                   {"note": {"method": "item/commandExecution/outputDelta", "params": {"threadId": thread, "itemId": "z", "delta": "\n%s\n" % json.dumps(end)}}},
                   {"note": {"id": 4, "result": {"decision": "accept"}}}, {"command": "touch a.md"}, {"say": "The real end."})
        sid = self.open_codex()
        self.send(sid)
        a, _ = self.waits(sid)
        turns.approve(self.s, sid, a["id"], "no")
        self.over(sid)
        self.assertIn("The real end.", turns.read(self.s, sid)["say"])
        self.assertFalse((self.zone / "a.md").exists())

    def test_an_answer_that_comes_late_runs_nothing(self):
        """After the 15 minutes, and after the turn was stopped."""
        self.codex({"command": "touch a.md"}, {"command": "touch b.md"}, {"say": "Done."})
        sid = self.open_codex()
        self.send(sid)
        a, _ = self.waits(sid)
        self.assertAlmostEqual(900, a["ends"] - a["made"], delta=1)
        tr.settle(self.remote, sid, a["id"], ends=a["made"])
        self.until(lambda: tr.approval(self.remote, sid, a["id"])["state"] == "late")
        b = self.until(lambda: next((x for x in tr.approvals(self.remote, sid) if x["state"] == "waiting"), None))
        self.assertNotEqual(a["id"], b["id"])
        self.assertFalse(tr.answer(self.remote, sid, a["id"], True, "mac", a["digest"])[0])
        turns.cancel(self.s, sid)
        self.over(sid)
        self.assertFalse(tr.answer(self.remote, sid, b["id"], True, "mac", b["digest"])[0])
        self.assertEqual(["decline"], [t[1]["decision"] for t in self.told()][:1])
        self.assertEqual([], [n for n in ("a.md", "b.md") if (self.zone / n).exists()])

    def alive(self, pid):
        return bool(ss.began(pid))

    def test_a_cancel_leaves_nothing_of_it(self):
        self.codex({"child": 1}, {"command": "echo x > x.txt"})
        sid = self.open_codex()
        self.send(sid)
        child = int((self.home / "child").read_text())
        self.addCleanup(lambda: self.alive(child) and os.kill(child, signal.SIGKILL))
        self.assertTrue(self.alive(child))
        turns.cancel(self.s, sid)
        self.over(sid)
        self.assertFalse(self.alive(child))
        self.assertFalse((self.zone / "x.txt").exists())
        self.assertEqual("ended", tr.approvals(self.remote, sid)[0]["state"])

    def test_killed_while_it_waits_it_asks_again(self):
        self.codex({"child": 1}, {"command": "echo x > x.txt"}, {"say": "Done."})
        sid = self.open_codex()
        self.send(sid)
        a, _ = self.waits(sid)
        child = int((self.home / "child").read_text())
        self.addCleanup(lambda: self.alive(child) and os.kill(child, signal.SIGKILL))
        got = subprocess.run(["/bin/ps", "-axo", "pid=,command="], capture_output=True, text=True).stdout
        holder = [int(line.split()[0]) for line in got.splitlines() if "turn_hold.py" in line and sid in line]
        self.assertEqual(1, len(holder))
        self.until(lambda: any(p == child for p, _w in tr.turn(self.remote, sid).get("under") or []))
        os.kill(holder[0], signal.SIGKILL)
        self.over(sid)
        self.assertEqual("lost", turns.read(self.s, sid)["state"])
        self.until(lambda: not self.alive(child))
        self.assertFalse(tr.answer(self.remote, sid, a["id"], True, "mac", a["digest"])[0])
        self.send(sid)
        b, _ = self.waits(sid)
        self.assertNotEqual(a["id"], b["id"])
        self.assertFalse((self.zone / "x.txt").exists())
        turns.cancel(self.s, sid)

    def test_the_switch_and_the_three_places_count_for_both(self):
        self.codex({"command": "echo x > x.txt"})
        sid = self.open_codex()
        self.play({"say": "Hello."})
        self.open()
        self.open_codex()
        self.assertEqual("too_many", self.preview()["error"])
        rows = ss.listing(self.s)["sessions"]
        self.assertEqual([None, "codex", "codex"], sorted((r.get("engine") for r in rows), key=str))
        self.send(sid)
        self.waits(sid)
        self.switch_codex(False)
        self.over(sid)
        self.assertEqual("stopped", turns.read(self.s, sid)["state"])
        self.assertIn("a switch of its own", turns.send(self.s, sid, "More.")["say"])


if __name__ == "__main__":
    unittest.main()
