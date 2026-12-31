#!/usr/bin/env python3
"""The check on reads as one switch and one question (#1070).

    cd tests && python3 -m unittest test_known_services

The services Garrick knows by name, which ones wait for an answer, what turning the check on does to the list of tools, what the
weekly check says and when, and what counts as stopped.
"""

from __future__ import annotations

import datetime as dt
import json
import re
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(REPO / "template" / "System" / "tools"))
sys.path.insert(0, str(REPO / "extras" / "status"))

import garrick_lib as lib  # noqa: E402
import known_services as known  # noqa: E402
import settings_guard as sg  # noqa: E402
import test_settings_actions as base  # noqa: E402

NOW = dt.datetime(2026, 12, 30, 12, 0, 0)

# The servers the assistants start themselves, by the name in their tools' names: taken from Claude Code's, Claude Desktop's, Cowork's
# and Codex's own tool names. A new one is asked about until it is on the list: never shown as checked, never left out without a word.
SHIPPED = ("mcp__claude-in-chrome__navigate", "mcp__Claude_Browser__open", "mcp__Claude_Preview__preview_start", "mcp__computer-use__screenshot",
           "mcp__ide__getDiagnostics", "mcp__claude-code-remote__list_events", "mcp__claude-artifacts__read_file", "mcp__claude_ai_Claude_Docs__read",
           "mcp__scheduled-tasks__list_scheduled_tasks", "mcp__mcp-registry__search_mcp_registry", "mcp__remote-devices__list",
           "mcp__visualize__show_widget", "mcp__ccd_session__mark_chapter", "mcp__ccd_session_mgmt__list_sessions", "mcp__ccd_directory__request_directory",
           "mcp__cowork__present_files", "mcp__session_info__list_sessions", "mcp__plugins__search_plugins", "mcp__workspace__bash",
           "mcp__codex_apps__search", "mcp__claude_ai_Garrick__read", "mcp__garrick__read")


class TestTheList(unittest.TestCase):
    def test_no_tool_that_garrick_or_an_assistant_ships_is_asked_about(self):
        for tool in SHIPPED:
            self.assertEqual("leave", known.kind(lib.service_name(tool)), tool)

    def test_every_server_named_in_garricks_own_code_as_its_own_is_left_alone(self):
        names = set()
        for path in (REPO / "extras").rglob("*.py"):
            if "tests" not in path.parts:
                names |= set(re.findall(r"mcp__(?:claude_ai_)?(garrick)__", path.read_text(encoding="utf-8"), re.I))
        for name in names | {json.loads((REPO / "extras/remote/extra.json").read_text())["name"] and "Garrick"}:
            self.assertEqual("leave", known.kind(name))

    def test_mail_calendars_and_chats_are_checked(self):
        for name in ("Gmail", "Google Calendar", "Outlook", "Microsoft Teams", "microsoft-teams", "SLACK", "google_chat"):
            self.assertEqual("check", known.kind(name), name)

    def test_a_name_matches_whole_and_the_rest_is_asked_about(self):
        for name in ("Acme Gmail", "Gmail Acme", "Mail", "Notion", "Google Drive", "Birch Recorder", "", "Chrome", "Weather"):
            self.assertEqual("", known.kind(name), name)

    def test_the_two_lists_share_no_name_and_each_name_has_its_reason(self):
        self.assertFalse({known.plain(n) for n in known.CHECK} & {known.plain(n) for n in known.LEAVE})
        self.assertLessEqual(set(known.CHECK.values()), {known.MAIL, known.CALENDAR, known.CHAT})
        self.assertLessEqual(set(known.LEAVE.values()), {known.OWN, known.HARNESS, known.TOOL})


class GuardOn(base.SettingsCase):
    def seen(self, *tools):
        folder = self.jobs.parent / "garrick-read-guard"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "tools-seen.json").write_text(json.dumps({t: "2026-12-20" for t in tools}))
        return folder

    def state(self, now=None):
        return sg.read_state(self.root, base.pa.prefs().lib(self.root), home=self.home, now=now)

    def turn(self, mode):
        out = self.go({"verb": "read-guard", "mode": mode})
        self.assertTrue(out["ok"], out)
        return out


class TestTheQuestion(GuardOn):
    TOOLS = ("mcp__claude_ai_Birch_Recorder__find", "mcp__claude-in-chrome__navigate", "mcp__claude_ai_Gmail__search_threads", "mcp__claude_ai_Garrick__read")

    def test_only_an_unknown_service_waits_and_only_under_on(self):
        self.assistants(codex=False)
        self.seen(*self.TOOLS)
        self.assertEqual([], self.state()["waiting"])                                # off
        self.turn("warn")
        self.assertEqual([], self.state()["waiting"])                                # on trial
        self.turn("enforce")
        self.assertEqual([{"name": "Birch Recorder", "known": False}], self.state()["waiting"])

    def test_a_service_whose_name_takes_no_answer_comes_last_and_says_so(self):
        """`db` stands before Notion in the log: it was asked about first, both answers were refused, and Notion's question never came."""
        self.assistants(codex=False)
        self.seen("mcp__db__query", "mcp__Notion__search")
        self.turn("enforce")
        self.assertEqual([{"name": "Notion", "known": False}, {"name": "db", "known": False, "short": True}], self.state()["waiting"])
        self.assertFalse(self.go({"verb": "connected-service", "service": "db", "choice": "check"})["ok"])
        self.assertTrue(self.go({"verb": "connected-service", "service": "Notion", "choice": "leave"})["ok"])
        self.assertEqual(["db"], [w["name"] for w in self.state()["waiting"]])

    def test_an_answer_ends_the_question_and_can_be_changed(self):
        self.assistants(codex=False)
        self.seen(*self.TOOLS)
        self.turn("enforce")
        for choice, checked in (("leave", False), ("check", True)):
            self.assertTrue(self.go({"verb": "connected-service", "service": "Birch Recorder", "choice": choice})["ok"])
            st = self.state()
            self.assertEqual([], st["waiting"])
            self.assertIn({"name": "Birch Recorder", "checked": checked}, st["answered"])
            self.assertNotIn("claude-in-chrome", [a["name"] for a in st["answered"]])

    def test_turning_it_on_checks_the_mail_calendars_and_chats_garrick_knows_and_keeps_every_choice(self):
        self.assistants(codex=False)
        self.settings_file.write_text(json.dumps({"connector-tools": ["mcp__*Gmail*", "mcp__acme_mail__*"], "connector-tools-skip": ["mcp__Slack__*"]}))
        self.turn("warn")
        self.assertEqual(["mcp__*Gmail*", "mcp__acme_mail__*"], self.saved()["connector-tools"])      # a trial writes no list
        self.turn("enforce")
        saved = self.saved()
        self.assertEqual(["mcp__Slack__*"], saved["connector-tools-skip"])
        self.assertEqual(["mcp__*Gmail*", "mcp__acme_mail__*"], saved["connector-tools"][:2])
        self.assertIn("mcp__claude_ai_Outlook__*", saved["connector-tools"])
        self.assertFalse([p for p in saved["connector-tools"] if "slack" in p.lower()])
        self.turn("enforce")
        self.assertEqual(saved, self.saved())                                        # a second time adds nothing

    def test_a_workspace_that_was_on_already_is_told_of_a_chat_that_is_not_checked(self):
        self.assistants(codex=False)
        self.turn("enforce")
        self.settings_file.write_text(json.dumps({"read-guard": "enforce"}))         # as v0.115.0 left it: Gmail and Calendar alone
        self.seen("mcp__claude_ai_Slack__read")
        self.assertEqual([{"name": "Slack", "known": True}], self.state()["waiting"])

    def test_without_the_list_every_service_is_unknown(self):
        self.assistants(codex=False)
        self.seen("mcp__claude-in-chrome__navigate")
        self.turn("enforce")
        with mock.patch.object(sg, "known_services", return_value=None):
            self.assertEqual(["claude-in-chrome"], [w["name"] for w in self.state()["waiting"]])


class TestTheFaults(GuardOn):
    def test_on_with_no_hook_is_a_fault_and_never_a_plain_off(self):
        self.assistants(codex=False)
        self.assertEqual("", self.state()["fault"])
        self.settings_file.write_text(json.dumps({"read-guard": "enforce"}))
        self.assertEqual(("off", "unregistered"), (self.state()["mode"], self.state()["fault"]))

    def test_a_hook_of_another_version_is_a_fault(self):
        self.assistants(codex=False)
        kept = self.home / "kept"
        kept.mkdir()
        for name in ("zone_guard.py", "read_guard.py"):
            (kept / name).write_text("# another version\n")
        (self.home / ".claude" / "settings.json").write_text(json.dumps({"hooks": {"PreToolUse": [{"matcher": "Read", "hooks": [
            {"type": "command", "command": "python3 %s" % (kept / "read_guard.py")}]}]}}))
        with mock.patch.object(sg, "clone_hooks", return_value=None):
            self.assertEqual("version", self.state()["fault"])


class TestWhatWasStopped(GuardOn):
    def line(self, minutes, **over):
        when = NOW - dt.timedelta(minutes=minutes)
        return dict({"t": when.strftime("%Y-%m-%dT%H:%M:%S"), "tool": "Read", "decision": "deny", "zone": "Work", "id": "a" * 12, "kind": "wall",
                     "session": "s1"}, **over)

    def put(self, *lines):
        folder = self.seen()
        (folder / "read-guard.log").write_text("".join(json.dumps(l) + "\n" for l in lines))
        return folder

    def test_it_counts_files_and_mail_and_not_a_search_over_several_zones(self):
        self.assistants(codex=False)
        self.turn("enforce")
        folder = self.put(self.line(9, file="Zones/Personal/Birch/secret.md", file_zone="Personal"), self.line(8, file="Zones/Personal/Birch/secret.md"),
                          self.line(7, id="b" * 12), self.line(6, tool="Grep", kind="span", id="c" * 12), self.line(5, tool="Bash", kind="unparsed"),
                          self.line(4, tool="mcp__claude_ai_Gmail__search_threads", kind="", held_zone="Personal"),
                          self.line(3, decision="confirm", id="d" * 12), self.line(2, decision="allow"))
        (folder / "on-since").unlink()
        got = self.state(now=NOW)["stopped"]
        self.assertEqual((2, 1, 1), (got["files"], got["messages"], got["asked"]))
        self.assertEqual(["asked you first", "held back from Gmail", "a file", "a file"], [r["what"] for r in got["rows"]])
        for word in ("secret", "Birch", "Personal"):
            self.assertNotIn(word, json.dumps(got))                                  # what sits behind the wall is not named

    def test_what_a_trial_let_through_is_not_stopped(self):
        self.assistants(codex=False)
        self.turn("warn")
        folder = self.put(self.line(60), self.line(5, id="b" * 12))
        self.assertEqual(0, self.state(now=NOW)["stopped"]["files"])                 # on trial: nothing was stopped
        self.turn("enforce")
        self.assertTrue((folder / "on-since").is_file())
        (folder / "on-since").write_text((NOW - dt.timedelta(minutes=30)).strftime("%Y-%m-%dT%H:%M:%S"))
        self.assertEqual(1, self.state(now=NOW)["stopped"]["files"])
        self.turn("off")
        self.assertFalse((folder / "on-since").exists())


class TestTheWeeklyCheck(GuardOn):
    def said(self, settings):
        self.settings_file.write_text(settings if isinstance(settings, str) else json.dumps(settings))
        import importlib.util
        spec = importlib.util.spec_from_file_location("garrick_check_known_test", str(REPO / "template/System/tools/check.py"))
        check = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = check
        spec.loader.exec_module(check)
        return [f.message for f in check.check_connector_tools(types.SimpleNamespace(root=self.root))]

    def test_it_speaks_only_under_on_and_only_of_a_service_that_waits(self):
        self.seen("mcp__claude_ai_Birch_Recorder__find", "mcp__claude-in-chrome__navigate", "mcp__claude_ai_Garrick__read", "mcp__claude_ai_Gmail__get")
        self.assertEqual([], self.said({}))
        self.assertEqual([], self.said({"read-guard": "warn"}))
        self.assertEqual([base.WAITS % "Birch Recorder"], self.said({"read-guard": "enforce"}))
        self.assertEqual([], self.said({"read-guard": "enforce", "connector-tools-skip": ["mcp__claude_ai_Birch_Recorder__*"]}))
        self.assertEqual([base.WAITS % "Birch Recorder"], self.said("{not json"))    # not readable: the guard counts it as On


class TestTheWords(unittest.TestCase):
    OLD = re.compile(r"read guard|connected service|not decided", re.I)

    def test_the_old_words_are_on_no_page_and_in_no_failure(self):
        walls = (REPO / "extras/status/app/AppSettingsViews.swift").read_text(encoding="utf-8")
        walls = walls[walls.index("struct WallsSettingsView"):walls.index("// MARK: Remote access")]
        strings = [s for l in walls.splitlines() if not l.strip().startswith("//") for s in re.findall(r'"((?:[^"\\]|\\.)*)"', l)]
        self.assertFalse([s for s in strings if self.OLD.search(s) and s != "Every connected service"])       # that one is a key the page never shows
        self.assertFalse([r for r in base.pa.FAILURES if self.OLD.search(r[1] + " " + (r[4] or ""))])

    def test_the_sentence_before_a_yes_is_the_one_decided(self):
        walls = (REPO / "extras/status/app/AppSettingsViews.swift").read_text(encoding="utf-8")
        self.assertIn('"Garrick checks by email address. If this service shows none, your assistant will get nothing from it in a project."', walls)


if __name__ == "__main__":
    unittest.main()
