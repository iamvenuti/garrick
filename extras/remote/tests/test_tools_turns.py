"""A session that Garrick drives (#1018), W1: the turn, its rules, its two steps, its limits and its end. See turns_support."""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

import turns_support as support  # noqa: E402  (it puts the extra and the repository's tests on the path)
from remote_fixture import mod  # noqa: E402
from tools import common, session_start as ss, session_state, turn_hold, turn_record as tr, turn_start, turns  # noqa: E402


class Case(support.TurnsCase):
    def refused(self, got, code):
        self.assertTrue(common.is_refusal(got), got)
        self.assertEqual(code, got.get("error"), got)
        self.assertEqual([], self.lines("calls"), "something started")


class TestRefused(Case):
    def test_the_switch_is_off_until_the_mac_turns_it_on_and_is_its_own(self):
        self.switch(False)
        ss.allow(self.s.grant_id, True)
        self.refused(ss.preview(self.s, "Work", driven_by="garrick"), "sessions_off")
        self.refused(ss.start(self.s, "Work", confirmation="x", driven_by="garrick"), "sessions_off")
        self.refused(turns.send(self.s, "0" * 16, "x"), "sessions_off")
        self.switch(True)
        ss.allow(self.s.grant_id, False)
        self.refused(ss.preview(self.s, "Work"), "sessions_off")

    def test_a_driver_that_is_neither(self):
        self.refused(ss.preview(self.s, "Work", driven_by="--model"), "bad_name")

    def test_a_connection_that_only_reads_never_has_the_switch(self):
        self.connect("grant-r", classes=("read",))
        self.assertFalse(mod("switches").put("grant-r", "work", True, self.remote))
        self.assertFalse(turns.allowed("grant-r"))

    def test_a_folder_with_no_trust(self):
        (self.home / ".claude.json").write_text("{}")
        self.refused(ss.preview(self.s, "Work", driven_by="garrick"), "needs_the_mac")

    def test_rules_that_cannot_be_read_stop_the_start_with_a_sentence(self):
        for name, spoil in (("rules.md", lambda p: p.unlink()), ("context.md", lambda p: p.write_bytes(b"\xff\xfe\xff")), ("rules.local.md", lambda p: p.mkdir())):
            path = self.root / "System" / name
            had = path.read_bytes() if path.is_file() else None
            shown = ss.preview(self.s, "Work", driven_by="garrick")
            spoil(path)
            with self.subTest(name=name):
                got = ss.start(self.s, "Work", confirmation=shown["confirmation"], driven_by="garrick")
                self.refused(got, "not_started")
                self.assertIn(name, got["say"])
                self.assertEqual([], turns.running())
            path.rmdir() if path.is_dir() else path.write_bytes(had)
            if had is not None:
                path.write_bytes(had)

    def test_no_read_guard_or_one_that_does_not_refuse_starts_nothing(self):
        (self.home / ".claude" / "settings.json").write_text("{}")
        shown = ss.preview(self.s, "Work", driven_by="garrick")
        self.refused(ss.start(self.s, "Work", confirmation=shown["confirmation"], driven_by="garrick"), "not_started")
        made = {"hooks": {"PreToolUse": [{"hooks": [{"command": "true"}]}]}}
        for command in ("true", "exit 1", "exit 2", "echo no", "/no/such/thing"):
            made["hooks"]["PreToolUse"][0]["hooks"][0]["command"] = command
            with self.subTest(command=command), self.assertRaises(turn_start.Stop):
                turn_start.trial(made, self.root, "Work", {"Personal": True}, self.home, "c", self.jobs.parent / "garrick-read-guard")

    def test_a_prompt_that_is_not_plain_text(self):
        sid = self.open()
        for bad in ("", "  ", None, 7, "x" * 8001, "a\x1b[2J", "a\u202eb", "a\u200bb", "look at @~/.ssh/id_rsa", "@notes.md", "a\rb", "\ud800"):
            with self.subTest(bad=bad):
                self.refused(turns.send(self.s, sid, bad), "bad_prompt")

    def test_another_connection_or_another_zone_does_not_find_it(self):
        sid = self.open()
        self.connect("grant-two")
        self.switch(True, "grant-two")
        other = self.session(writable=("Work",), grant_id="grant-two")
        for call in (lambda s: turns.send(s, sid, "x"), lambda s: turns.read(s, sid), lambda s: turns.cancel(s, sid), lambda s: turns.approve(s, sid, "0" * 12, "yes"),
                     lambda s: ss.end(s, sid), lambda s: session_state.answer(s, sid)):
            self.refused(call(other), "no_session")
            self.refused(call(self.session(readable=("Personal",), writable=("Personal",))), "no_session")
        self.refused(turns.read(self.s, "../" + sid), "no_session")

    def test_the_tools_are_off_the_list_while_the_switch_is_off(self):
        self.assertEqual((), tuple(t for t in ss.unlisted("grant-one", self.remote) if t in ss.TURNS + ss.STARTS))
        self.switch(False)
        self.assertEqual(set(ss.STARTS + ss.ENDS + ss.TURNS), set(ss.unlisted("grant-one", self.remote)))


class TestTheTwoSteps(Case):
    def test_the_first_call_sends_nothing_and_says_to_read_it_back(self):
        self.play({"say": "Done."})
        sid = self.open()
        got = turns.send(self.s, sid, "Delete the old list.")
        self.assertEqual("read_back", got["state"])
        self.assertIn("\u201cDelete the old list.\u201d", got["say"])
        for words in ("word for word", "stop", "10 minutes", "cannot check who said yes"):
            self.assertIn(words, got["say"])
        self.assertEqual([], self.lines("calls"))
        self.assertNotIn("Delete the old list", "".join(p.read_text(errors="replace") for p in self.remote.rglob("*") if p.is_file()))

    def test_the_value_is_for_that_text_that_session_once_and_ten_minutes(self):
        self.play({"say": "Done."})
        one, two = self.open(), self.open()
        value = turns.send(self.s, one, "Count the notes.")["confirmation"]
        self.refused(turns.send(self.s, one, "Count the notes!", value), "not_confirmed")
        self.refused(turns.send(self.s, two, "Count the notes.", value), "not_confirmed")
        self.refused(turns.send(self.s, one, "Count the notes.", "x"), "not_confirmed")
        with mock.patch.object(tr, "CONFIRM_KEEP", 0):
            got = turns.send(self.s, one, "Count the notes.", value)
        self.refused(got, "not_confirmed")
        self.assertIn("older than 10 minutes", got["say"])
        self.assertEqual("done", turns.send(self.s, one, "Count the notes.", value)["state"])
        self.assertEqual("done", turns.send(self.s, one, "Count the notes.", value)["state"])       # a repeat gives the same turn
        self.assertEqual(1, len(self.lines("calls")))
        self.send(one, "Another.")
        self.assertEqual("not_confirmed", turns.send(self.s, one, "Count the notes.", value)["error"])
        self.assertEqual(2, len(self.lines("calls")))

    def test_a_new_first_call_ends_the_one_before(self):
        sid = self.open()
        value = turns.send(self.s, sid, "One.")["confirmation"]
        turns.send(self.s, sid, "Two.")
        self.refused(turns.send(self.s, sid, "One.", value), "not_confirmed")


class TestATurn(Case):
    def test_the_command_the_rules_and_the_prompt(self):
        self.play({"say": "It is done. Two notes. All fine. And more."})
        (self.zone / "AGENTS.local.md").write_text("Zone marker two.\n")
        sid = self.open()
        got = self.send(sid, "Which notes are there?")
        self.assertEqual(("done", "It is done. Two notes. All fine.", True), (got["state"], got["say"], got["more"]))
        call, = self.lines("calls")
        self.assertNotIn("Which notes", json.dumps([call["argv"], call["env"]]))
        self.assertEqual("The owner's message:\n\nWhich notes are there?", call["stdin"][1]["message"]["content"])
        v = lambda o: call["argv"][call["argv"].index(o) + 1]
        self.assertEqual(("manual", "Bash,Read,Edit,Write,Skill,ToolSearch,WebSearch", "Skill,ToolSearch", "off", "host"),
                         (v("--permission-mode"), v("--tools"), v("--allowedTools"), v("--system-prompt-snapshot"), v("--permission-prompts")))
        self.assertEqual(["0o600", "0o600"], call["modes"])
        for words in ("Rule marker one.", "Zone marker two.", "Acme Corp", "make the call"):
            self.assertIn(words, call["rules"])
        self.assertEqual(str(self.zone), call["cwd"])
        for secret in ("secret-token", str(self.remote), str(self.jobs), "GARRICK_REMOTE", "GARRICK_TELEGRAM"):
            self.assertNotIn(secret, json.dumps(call["env"]))
        self.assertEqual([], [p.name for p in tr.of(self.remote, sid).iterdir() if p.name in ("rules.md", "settings.json", "began")])

    def test_the_next_turn_goes_on_and_has_the_rules_of_now(self):
        self.play({"say": "One."})
        sid = self.open()
        self.send(sid)
        (self.root / "System" / "rules.md").write_text("Rule marker three.\n")
        self.send(sid, "Again.")
        one, two = self.lines("calls")
        self.assertIn("--session-id", one["argv"])
        self.assertIn("--resume", two["argv"])
        self.assertEqual(one["argv"][-1], two["argv"][-1])
        self.assertIn("Rule marker three.", two["rules"])
        (self.root / "System" / "rules.md").unlink()
        got = self.send(sid, "Third.")
        self.assertEqual("failed", got["state"])
        self.assertIn("System/rules.md cannot be read", got["say"])
        self.assertEqual(2, len(self.lines("calls")))

    def test_it_still_runs_one_at_a_time_and_a_new_service_finds_it(self):
        self.play({"until": "go"}, {"say": "At last."})
        sid = self.open()
        with mock.patch.object(turns, "WAIT", 1):
            got = self.send(sid)
        self.assertEqual(("running", turns.RUNS_SAY), (got["state"], got["say"]))
        self.assertEqual("still_running", turns.send(self.s, sid, "More.")["error"])
        self.until(lambda: tr.turn(self.remote, sid)["state"] == "working")
        code = ("import sys; sys.path[:0] = [%r, %r]\nfrom tools import turn_record as tr\nr, = tr.sessions(%r)\nprint(tr.held(%r, r['id']), tr.turn(%r, r['id'])['state'])"
                % (str(support.support.REPO / "extras" / "remote"), str(support.support.REPO / "tests"), str(self.remote), str(self.remote), str(self.remote)))
        self.assertEqual("True working", subprocess.run([sys.executable, "-c", code], capture_output=True, text=True).stdout.strip())
        (self.home / "go").touch()
        self.assertEqual("At last.", turns.read(self.s, sid)["say"])

    def test_the_whole_answer_in_parts(self):
        text = "First. Second. Third. " + "word " * 3000
        self.play({"say": text})
        sid = self.open()
        self.send(sid)
        one = turns.read(self.s, sid, whole=True)
        parts = [turns.read(self.s, sid, True, n + 1)["text"] for n in range(one["parts"])]
        self.assertEqual(text, "".join(parts))
        self.assertGreater(len(parts), 1)

    def test_three_at_once_both_kinds_together(self):
        ss.allow(self.s.grant_id, True)
        (self.home / ".claude.json").write_text(json.dumps({"remoteDialogSeen": True, "projects": {str(self.root): {"hasTrustDialogAccepted": True}}}))
        for _ in range(3):
            self.open()
        for how in ("app", "garrick"):
            self.refused(ss.preview(self.s, "Work", driven_by=how), "too_many")

    def test_an_end_stops_the_turn_and_removes_the_record(self):
        self.play({"until": "never"})
        sid = self.open()
        with mock.patch.object(turns, "WAIT", 1):
            self.send(sid)
        self.assertEqual("ended", ss.end(self.s, sid)["state"])
        self.assertEqual([], list((self.remote / "turns").glob(sid + "*")))
        self.assertEqual("no_session", turns.read(self.s, sid)["error"])

    def test_the_list_and_the_status_know_it(self):
        self.play({"until": "go"}, {"say": "Yes."})
        sid = self.open()
        self.assertEqual([(sid, "garrick", "ready")], [(r["session"], r["driven_by"], r["state"]) for r in ss.listing(self.s)["sessions"]])
        for name in ("transcript", "read", "sees_prompts", "state_of_process"):              # none of what a session in the Claude app needs is asked
            seen = mock.patch.object(session_state, name, side_effect=AssertionError(name))
            seen.start()
            self.addCleanup(seen.stop)
        self.assertEqual("ready", session_state.answer(self.s)["state"])
        with mock.patch.object(turns, "WAIT", 1):
            self.send(sid, "A secret question.")
        got = session_state.answer(self.s, sid)
        self.assertEqual("running", got["state"])
        self.assertNotIn("secret", json.dumps(got))
        (self.home / "go").touch()
        self.over(sid)
        self.assertEqual("done", session_state.answer(self.s, sid)["state"])


class TestTheStart(Case):
    def test_no_folder_of_the_workspace_stays_on_the_module_path(self):
        held = {k: sys.modules.pop(k) for k in list(sys.modules) if k.startswith("garrick_turn_")}
        self.addCleanup(sys.modules.update, held)
        was = list(sys.path)
        self.addCleanup(lambda: sys.path.__setitem__(slice(None), was))
        bad = {os.path.realpath(str(self.root / "System" / n)) for n in ("status", "tools", "jobs")}
        sys.path[:] = [p for p in sys.path if os.path.realpath(p or ".") not in bad]
        before = list(sys.path)
        self.play({"say": "The end."})
        sid = self.open()
        self.assertEqual("done", self.send(sid)["state"])
        turns.turn_tell.notice(self.root, "Work", "finished", "x")
        self.assertIn("garrick_turn_settings_guard", sys.modules)
        self.assertIn("garrick_turn_notifications", sys.modules)
        self.assertEqual(before, sys.path)

    def test_a_whole_turn_never_loads_the_page_action(self):
        """turn_start and turn_tell load files of the status page by their path, in the service's own process: none of them brings page_action.py in."""
        held = {k: m for k, m in sys.modules.items() if "page_action" in k or k.startswith("garrick_turn_") or str(getattr(m, "__file__", "")).endswith("page_action.py")}
        for k in held:
            del sys.modules[k]
        self.addCleanup(sys.modules.update, held)
        self.play({"tool": "Bash", "input": {"command": "rm notes/a.md"}}, {"say": "The end."})
        sid = self.open()
        self.assertEqual("waiting", self.send(sid)["state"])
        turns.session_read(self.s, sid) if hasattr(turns, "session_read") else turns.read(self.s, sid)
        turns.cancel(self.s, sid)
        turn_tell_ = turns.turn_tell
        turn_tell_._status(self.root, "hold"), turn_tell_._status(self.root, "telegram_delivery")
        self.assertIn("garrick_turn_settings_guard", sys.modules)
        self.assertEqual([], [k for k, m in sys.modules.items() if "page_action" in k or str(getattr(m, "__file__", "")).endswith("page_action.py")])


    def test_a_claude_code_that_lacks_something_is_told_by_name(self):
        text = (self.home / "help").read_text()
        (self.home / "help").write_text(text.replace("--system-prompt-snapshot", "--other"))
        got = self.preview() if hasattr(self, "preview") else ss.preview(self.s, "Work", driven_by="garrick")
        self.assertEqual("no_claude", got["error"])
        self.assertIn("--system-prompt-snapshot", got["say"])
        self.assertNotIn("--tools", got["say"])

    def test_a_turn_in_its_first_moment_is_not_lost(self):
        sid = self.open()
        rec = tr.session(self.remote, sid)
        now = {"n": 1, "state": "starting", "prompt": "", "value": "", "started": time.time(), "ended": 0, "pid": 0, "began": "", "tool": "", "why": "", "say": "", "changes": ""}
        tr.put_turn(self.remote, sid, now)
        self.assertEqual("starting", turns.reap(self.remote, rec)["state"])
        tr.put_turn(self.remote, sid, dict(now, started=time.time() - turns.GIVE_UP - 1))
        self.assertEqual("lost", turns.reap(self.remote, rec)["state"])

    def test_forty_seconds_are_for_the_whole_call(self):
        self.play({"until": "go"}, {"say": "Yes."})
        sid = self.open()
        value = turns.send(self.s, sid, "Do it.")["confirmation"]
        real = turn_start.can
        with mock.patch.object(turns, "WAIT", 4), mock.patch.object(turns.turn_start, "can", side_effect=lambda exe, *a: (time.sleep(3), real(exe))[1]):
            began = time.time()
            got = turns.send(self.s, sid, "Do it.", value)
        self.assertEqual("running", got["state"], got)
        self.assertLess(time.time() - began, 6.5)
        (self.home / "go").touch()
        self.over(sid)


class TestWhatEndsATurn(Case):
    def working(self, *steps, **more):
        self.play(*(steps or ({"until": "never"},)), **more)
        sid = self.open()
        with mock.patch.object(turns, "WAIT", 1):
            self.send(sid)
        return sid

    def why(self, sid):
        self.over(sid)
        return tr.turn(self.remote, sid)["why"] if tr.turn(self.remote, sid) else None

    def test_cancel(self):
        sid = self.working()
        got = turns.cancel(self.s, sid)
        self.assertEqual("cancelled", got["state"], got)
        self.assertEqual("ready", turns.cancel(self.s, sid)["state"])

    def test_the_switch_the_zone_and_the_connection(self):
        def zone_off():
            with mod("store").txn() as db:
                db["grants"]["grant-one"]["zones"]["Work"]["write"] = False

        def revoke():
            with mod("store").txn() as db:
                db["grants"]["grant-one"]["revoked"] = True
        for turn_off in (lambda: self.switch(False), zone_off, revoke):
            sid = self.working()
            turn_off()
            self.assertEqual("off", self.why(sid))
            tr.forget(self.remote, sid)
            self.connect("grant-one")
            self.switch(True)

    def test_a_stream_that_is_not_what_it_should_be(self):
        for steps, more, why in ((({"raw": "not json"},), {}, "stream"), (({"raw": "[1, 2]"},), {}, "stream"), (({"huge": 17},), {}, "stream"), (({"exit": 1},), {}, "died"),
                                 (({"say": "x"},), {"tools": ["Bash", "Agent"]}, "loose"), (({"say": "x"},), {"mode": "bypassPermissions"}, "loose"),
                                 (({"say": "x"},), {"sid": "another"}, "loose"), (({"say": "x"},), {"skips_settings": True}, "loose"),
                                 (({"tool": "Bash", "input": {"command": "true"}, "sneak": True}, {"until": "never"}), {}, "loose"),
                                 (({"say": "x"},), {"result": {"subtype": "error_during_execution", "is_error": True}}, "error")):
            with self.subTest(steps=str(steps)[:60], more=more):
                sid = self.working(*steps, **more)
                self.assertEqual(why, self.why(sid))
                self.assertIn(turn_hold.WHY[why], turns.read(self.s, sid)["say"])
                ss.end(self.s, sid)

    def test_one_that_does_not_leave_is_stopped(self):
        with mock.patch.object(turns, "WAIT", 30):
            self.play({"say": "Done."}, stays=True)
            self.assertEqual("done", self.send(self.open())["state"])

    def test_a_holder_that_dies_leaves_nothing_running(self):
        sid = self.working()
        pid = tr.turn(self.remote, sid)["pid"]
        out = subprocess.run(["/bin/ps", "-axo", "pid=,command="], capture_output=True, text=True).stdout
        holder, = [int(row.split()[0]) for row in out.splitlines() if "turn_hold.py hold" in row and sid in row]
        os.kill(holder, signal.SIGKILL)
        self.over(sid)
        self.assertEqual(("lost", turns.LOST_SAY), (turns.read(self.s, sid)["state"], turns.read(self.s, sid)["say"]))
        self.until(lambda: not ss.began(pid))
        self.play({"say": "Back."})
        self.assertEqual("done", self.send(sid, "Go on.")["state"])

    def test_a_record_that_another_hand_changed_is_no_session(self):
        sid = self.open()
        path = self.remote / "turns" / (sid + ".json")
        path.write_text(path.read_text().replace('"Work"', '"Personal"'))
        self.assertEqual("no_session", turns.read(self.s, sid)["error"])

    def test_an_idle_one_ends_after_a_day(self):
        sid = self.open()
        with mock.patch.object(tr, "IDLE_KEEP", -1):
            self.assertEqual([], turns.running())
        self.assertFalse((self.remote / "turns" / sid).exists())


if __name__ == "__main__":
    unittest.main()
