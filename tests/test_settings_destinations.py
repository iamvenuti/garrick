"""Every control of Settings, held at its destination (0.93.0, S2).

    cd tests && python3 -m unittest test_settings_destinations

One test for each control. Each sends the control's action verb, as the app's bridge sends it (`page_action.py --via page`, with the check
for the app's own process replaced in this process), and asserts where the save lands. The page is not involved: no markup is read.

    section         control                                 verb, and where it lands
    Opening work    the apps on each card, the default      `settings`: System/garrick-settings.json (launchers, default)
                    the assistant in a new cmux tab         `settings`: System/desk.json, written by the cmux extra's own desk
    Ask             the Ask box on or off                   `settings`: garrick-settings.json (ask)
                    Answers, and how far it may go          `channel-answers`, `settings`: garrick-settings.json (channels), for Ask and for Telegram
    Notifications   each of six switches, the minutes,      `settings`: garrick-settings.json (notifications)
                    quiet hours, the morning summary
    Older pages     each wiki, each kind's months, never,   `settings`: garrick-settings.json (memory)
                    the four links, wake, reach, nightly
    Walls           the read guard's mode                   `read-guard`: each assistant's hook settings in the home folder, and garrick-settings.json
                    cross-wall choice and the two lists     `read-guard`: garrick-settings.json
                    a connected service                     `connected-service`: garrick-settings.json (the two lists)
    Remote access   the seven actions                       `remote`: the extra's state in its own home folder
    Look            a zone's colour and icon, graph colours `settings`: garrick-settings.json (zones, graph, graph-place)
    About           check for updates, how often, the count `settings`: garrick-settings.json; Check for updates and the update go to release.py
                    of cards, this computer's role          `machine-role`: machine.json in the home folder

What the app keeps for itself, in its own defaults and its login item (the menu bar, its style, open at login, the shortcuts, the Ask box's
close keys and dictation), has no verb here, and is held by the app's cases of run 2. Neither is a control the page draws in web storage
(Reset view, whether the graph follows the zone). The walls' *Change…* and Telegram's and the remote extra's *Ask my assistant* buttons
hand a sentence to the assistant and write nothing.

A test here never calls the real `launchctl`, never reads this Mac's settings, and never writes outside its temporary folder: HOME, the jobs
folder and the remote state folder are in it, `cmux_desk` refuses unless a test sets the real desk, and the release tool is a recorder.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "extras" / "remote" / "tests"))

import fixtures  # noqa: E402
import page_source  # noqa: E402
from remote_fixture import EXTRA, mod  # noqa: E402
from test_settings_actions import REPO, SettingsCase, pa  # noqa: E402


class Destination(SettingsCase):
    def setUp(self):
        super().setUp()
        base = Path(self._tmp.name).resolve()
        os.environ["GARRICK_REMOTE_HOME"] = str(base / "remote-state")
        self.addCleanup(os.environ.pop, "GARRICK_REMOTE_HOME", None)
        os.environ["GARRICK_REMOTE_LAUNCHCTL"] = str(base / "no-launchctl-here")         # never this Mac's own launchd
        self.addCleanup(os.environ.pop, "GARRICK_REMOTE_LAUNCHCTL", None)
        if not (self.root / "System" / "tools").exists():
            (self.root / "System" / "tools").symlink_to(REPO / "template" / "System" / "tools")          # the tools a workspace the installer made holds
        gone = mock.patch.object(pa, "cmux_desk", side_effect=pa.Refused("cmux is not installed here"))      # never this Mac's own cmux
        gone.start()
        self.addCleanup(gone.stop)

    def ok(self, req):
        out = self.go(req)
        self.assertTrue(out["ok"], out)
        return out

    def keep(self, key):
        return self.saved()[key]

    def only_this_file_changed(self, before):
        """The workspace's other files are as they were: a setting writes its file and nothing else."""
        names = {p for p in self.root.rglob("*") if p.is_file() and ".git" not in p.parts}
        return names - before


# ---- Opening work ---------------------------------------------------------------------------------------------------------------

class TestOpeningWork(Destination):
    def test_the_apps_on_each_card_and_the_default(self):
        self.ok({"verb": "settings", "launchers": ["note", "cmux", "claude"], "default": "cmux"})
        saved = self.saved()
        self.assertEqual("cmux", saved["default"])
        self.assertTrue(saved["launchers"]["cmux"] and saved["launchers"]["claude"] and saved["launchers"]["note"])
        self.assertFalse(saved["launchers"]["codex"])                                    # every known way is written, on or off
        self.assertEqual(set(pa.LAUNCHERS), set(saved["launchers"]))

    def test_resume_in_and_open_with(self):
        self.ok({"verb": "settings", "launchers": ["note", "finder", "cmux"], "default": "cmux", "open-with": "finder"})
        self.assertEqual(("cmux", "finder"), (self.keep("default"), self.keep("open-with")))

    def test_the_assistant_in_a_new_cmux_tab_is_written_by_the_desk_into_desk_json(self):
        desk = REPO / "extras" / "cmux" / "desk.py"
        with mock.patch.object(pa, "cmux_desk", return_value=desk):
            self.ok({"verb": "settings", "desk-agent": "codex"})
        self.assertEqual({"agent": "codex"}, json.loads((self.root / "System" / "desk.json").read_text(encoding="utf-8")))
        self.assertEqual({}, self.saved())                                               # not the page's own file


# ---- Ask ------------------------------------------------------------------------------------------------------------------------

class TestAsk(Destination):
    def test_the_ask_box_on_or_off(self):
        self.ok({"verb": "settings", "ask": False})
        self.assertIs(False, self.keep("ask"))
        self.ok({"verb": "settings", "ask": True})
        self.assertIs(True, self.keep("ask"))

    def test_asks_answers(self):
        self.ok({"verb": "channel-answers", "channel": "ask", "answers": "faster"})
        self.assertEqual({"tier": "haiku", "effort": "low"}, {k: self.keep("channels")["ask"][k] for k in ("tier", "effort")})

    def test_asks_how_far_it_may_go(self):
        self.ok({"verb": "settings", "channels": {"ask": {"autonomy": "full"}}})
        self.assertEqual("full", self.keep("channels")["ask"]["autonomy"])

    def test_telegrams_answers(self):
        self.ok({"verb": "channel-answers", "channel": "telegram", "answers": "fuller"})
        self.assertEqual({"tier": "opus", "effort": "high"}, {k: self.keep("channels")["telegram"][k] for k in ("tier", "effort")})

    def test_telegrams_how_far_it_may_go_and_never_full(self):
        self.ok({"verb": "settings", "channels": {"telegram": {"autonomy": "read"}}})
        self.assertEqual("read", self.keep("channels")["telegram"]["autonomy"])
        out = self.go({"verb": "settings", "channels": {"telegram": {"autonomy": "full"}}})
        self.assertFalse(out["ok"], out)
        self.assertEqual("read", self.keep("channels")["telegram"]["autonomy"])           # a refused choice leaves the kept one


# ---- Notifications --------------------------------------------------------------------------------------------------------------

class TestNotifications(Destination):
    def set(self, **kw):
        self.ok({"verb": "settings", "notifications": kw})
        return self.keep("notifications")

    def test_a_session_needs_me(self):
        self.assertFalse(self.set(tell={"needs-you": False})["tell"]["needs-you"])

    def test_a_long_task_finishes(self):
        self.assertFalse(self.set(tell={"finished": False})["tell"]["finished"])

    def test_the_morning_todo_summary(self):
        self.assertFalse(self.set(tell={"todo-summary": False})["tell"]["todo-summary"])

    def test_the_morning_context_summary(self):
        self.assertFalse(self.set(tell={"context-summary": False})["tell"]["context-summary"])

    def test_a_job_fails_or_recovers(self):
        self.assertFalse(self.set(tell={"job-failed": False})["tell"]["job-failed"])

    def test_a_newer_garrick_is_out(self):
        self.assertFalse(self.set(tell={"release": False})["tell"]["release"])

    def test_the_minutes_a_long_task_takes(self):
        self.assertEqual(9, self.set(after=9)["after"])

    def test_quiet_hours_on_or_off(self):
        self.assertFalse(self.set(quiet={"on": False, "from": "22:00", "to": "07:00"})["quiet"]["on"])

    def test_quiet_hours_from_and_until(self):
        quiet = self.set(quiet={"on": True, "from": "21:15", "to": "06:40"})["quiet"]
        self.assertEqual(("21:15", "06:40"), (quiet["from"], quiet["to"]))

    def test_the_morning_summary_for_all_zones_or_each(self):
        self.assertEqual("all", self.set(morning="all")["morning"])
        self.assertEqual("each", self.set(morning="each")["morning"])


# ---- Older pages ----------------------------------------------------------------------------------------------------------------

class TestOlderPages(Destination):
    def setUp(self):
        super().setUp()
        fixtures.write_fade(self.root)                  # the real fade.py, in the workspace: what Settings checks a choice against

    def set(self, **kw):
        self.ok({"verb": "settings", "memory": kw})
        return self.keep("memory")

    def test_a_wiki_may_go_dormant(self):
        self.assertEqual({"Knowledge": False}, self.set(wikis={"Knowledge": False})["wikis"])

    def test_a_kinds_months_to_dormant_and_to_archived(self):
        kind = self.set(kinds={"meetings": {"wiki": "Meetings", "types": ["meeting"], "domains": [], "dormant": 9, "archived": 30}})["kinds"]["meetings"]
        self.assertEqual((9, 30), (kind["dormant"], kind["archived"]))

    def test_a_kind_that_is_never_archived(self):
        kind = self.set(kinds={"reports": {"wiki": "Knowledge", "types": ["report"], "domains": [], "dormant": 24, "archived": None}})["kinds"]["reports"]
        self.assertIsNone(kind["archived"])

    def test_the_four_links_that_keep_a_page_working(self):
        pins = self.set(pins={"thread": False, "project": True, "todo": False, "pinned": True})["pins"]
        self.assertEqual({"thread": False, "project": True, "todo": False, "pinned": True}, pins)

    def test_bringing_a_page_back_when_new_work_links_to_it(self):
        self.assertFalse(self.set(wake=False)["wake"])

    def test_a_search_also_reads_dormant_pages(self):
        self.assertEqual("working", self.set(reach="working")["reach"])

    def test_the_morning_summary_of_pages_that_are_due_and_how_many(self):
        nightly = self.set(nightly={"on": False, "min": 25})["nightly"]
        self.assertEqual((False, 25), (nightly["on"], nightly["min"]))

    def test_the_preview_of_what_would_fade_reads_and_writes_nothing(self):
        before = {p for p in self.root.rglob("*") if p.is_file() and ".git" not in p.parts}
        self.go({"verb": "memory-preview", "memory": {"wikis": {"Meetings": True}}})
        self.assertEqual(set(), self.only_this_file_changed(before))
        self.assertEqual({}, self.saved())


# ---- Walls ----------------------------------------------------------------------------------------------------------------------

class TestWalls(Destination):
    def hooked(self, where):
        table = json.loads(where.read_text(encoding="utf-8"))
        return sorted(e for e, entries in table.get("hooks", {}).items()
                      if any("read_guard.py" in h.get("command", "") for entry in entries for h in entry.get("hooks", [])))

    def test_the_read_guards_mode_lands_in_each_assistants_hook_settings_and_the_workspace(self):
        self.assistants()
        self.ok({"verb": "read-guard", "mode": "enforce"})
        self.assertEqual(["PostToolUse", "PreToolUse", "SessionStart"], self.hooked(self.home / ".claude" / "settings.json"))
        self.assertEqual(["PreToolUse", "SessionStart"], self.hooked(self.home / ".codex" / "hooks.json"))
        self.assertEqual("enforce", self.keep("read-guard"))
        self.ok({"verb": "read-guard", "mode": "off"})
        self.assertEqual([], self.hooked(self.home / ".claude" / "settings.json"))
        self.assertEqual("warn", self.keep("read-guard"))

    def test_the_cross_wall_choice(self):
        self.assistants()
        self.ok({"verb": "read-guard", "cross": "ask"})
        self.assertEqual("ask", self.keep("read-guard-cross-zone"))

    def test_the_mail_and_calendar_tools_list(self):
        self.assistants()
        self.ok({"verb": "read-guard", "tools": ["mcp__*Mail*"]})
        self.assertEqual(["mcp__*Mail*"], self.keep("connector-tools"))

    def test_the_tools_left_alone_list(self):
        self.assistants()
        self.ok({"verb": "read-guard", "skip": ["mcp__weather__*"]})
        self.assertEqual(["mcp__weather__*"], self.keep("connector-tools-skip"))

    def test_a_connected_service_is_checked_or_left_alone(self):
        self.assistants()
        self.ok({"verb": "connected-service", "service": "Outlook", "choice": "check", "add": True})
        self.assertIn("mcp__Outlook__*", self.keep("connector-tools"))
        self.ok({"verb": "connected-service", "service": "Weather", "choice": "leave", "add": True})
        self.assertIn("mcp__Weather__*", self.keep("connector-tools-skip"))
        self.assertNotIn("mcp__Weather__*", self.keep("connector-tools"))


# ---- Remote access --------------------------------------------------------------------------------------------------------------

class TestRemoteAccess(Destination):
    """The extra is the repository's own, in a fixture workspace; its state is in the remote state folder in the temporary folder."""

    def setUp(self):
        super().setUp()
        for name in list(sys.modules):
            if name.startswith("garrick_remote_"):
                del sys.modules[name]
        (self.root / "System" / "remote").symlink_to(EXTRA)
        (self.root / "System" / "context.md").write_text(
            "# Context\n\n## Zones\n\n| Zone | Holds | Walled |\n|---|---|---|\n| Work | Client work | yes |\n| Personal | Home | no |\n", encoding="utf-8")
        self.state, self.store, self.actions = mod("state"), mod("store"), mod("settings_actions")
        self.spawned = []
        real = pa.remote_module

        def loaded(ws):
            found = real(ws)
            if found is not None:
                found.spawn = lambda *a, **k: self.spawned.append(a) or mock.Mock()                # the background set-up never runs
            return found
        spawn = mock.patch.object(pa, "remote_module", side_effect=loaded)
        spawn.start()
        self.addCleanup(spawn.stop)
        fake = Path(self._tmp.name).resolve() / "launchctl"                                         # the service's launchd, answered and kept
        fake.write_text("#!/bin/sh\nexit 0\n")
        fake.chmod(0o755)
        os.environ["GARRICK_REMOTE_LAUNCHCTL"] = str(fake)
        tools = self.root / "System" / "tools"
        if not (tools / "machine.py").exists():
            (tools / "machine.py").symlink_to(REPO / "template" / "System" / "tools" / "machine.py")      # how this computer's role is read
        role = self.home / ".config" / "garrick" / "machine.json"
        role.parent.mkdir(parents=True, exist_ok=True)
        role.write_text(json.dumps({"role": "server", "name": "mini"}))

    def remote(self, **req):
        return self.ok(dict({"verb": "remote"}, **req))

    def on(self):
        self.state.set_address("https://home.example.test", "own")
        self.state.set_status("on")

    def test_turn_on(self):
        out = self.remote(action="enable", adapter="own", address="https://home.example.test")
        self.assertEqual("on", self.state.settings()["status"])
        self.assertEqual("https://home.example.test", self.state.address()["url"])
        self.assertEqual("on", out["remote_view"]["status"])
        self.assertEqual(1, len(self.spawned))                                           # the service software's set-up was asked for, and not run

    def test_pause(self):
        self.on()
        self.remote(action="pause")
        self.assertEqual("paused", self.state.settings()["status"])

    def test_resume(self):
        self.on()
        self.state.set_status("paused")
        self.remote(action="resume")
        self.assertEqual("on", self.state.settings()["status"])

    def test_turn_off(self):
        self.on()
        self.remote(action="off")
        self.assertEqual("off", self.state.settings()["status"])

    def test_show_a_code(self):
        self.on()
        self.store.put_pending({"client": "c1", "name": "Maple phone"})
        waiting = self.remote(action="waiting")["remote_view"]["requests"]
        out = self.remote(action="pair", request=waiting[0]["id"])
        self.assertTrue(out["code"])
        self.assertEqual(waiting[0]["id"], out["remote_view"]["pairing"]["request"])

    def test_a_zones_reach_for_a_connection(self):
        grant = self.make_grant()
        self.remote(action="zone", grant=grant, zone="Work", read=True, write=False, acknowledged=True)
        self.assertTrue(self.store.get_grant(grant)["zones"]["Work"]["read"])

    def test_revoke_a_connection(self):
        grant = self.make_grant()
        self.remote(action="revoke", grant=grant)
        self.assertIsNone(self.store.get_grant(grant))                                    # the grant is closed in the extra's own store

    def make_grant(self):
        self.on()
        return self.store.create_grant("c1", "Maple phone", ["read"], kind="reader")


# ---- Look -----------------------------------------------------------------------------------------------------------------------

class TestLook(Destination):
    def test_a_zones_colour_and_icon(self):
        (self.root / "Zones" / "Personal").mkdir(parents=True, exist_ok=True)
        self.ok({"verb": "settings", "zones": {"Work": {"color": "Teal", "icon": "briefcase"}}})
        self.assertEqual({"Work": {"color": "Teal", "icon": "briefcase"}}, self.keep("zones"))

    def test_a_graph_colour_for_a_kind_of_note(self):
        self.ok({"verb": "settings", "graph": {"project": "Indigo", "thread": ""}})
        self.assertEqual({"project": "Indigo"}, self.keep("graph"))

    def test_where_the_graph_is_drawn(self):
        self.ok({"verb": "settings", "graph-place": "window"})
        self.assertEqual("window", self.keep("graph-place"))


# ---- About ----------------------------------------------------------------------------------------------------------------------

class TestAbout(Destination):
    def release_tool(self, *replies):
        """A recorder in place of release.py, which asks GitHub: it answers each call in turn and keeps the arguments."""
        calls = []
        answers = list(replies)

        def run(ws, *args, timeout):
            calls.append(args)
            return subprocess.CompletedProcess(list(args), 0, stdout=json.dumps(answers.pop(0) if answers else {}), stderr="")
        patch = page_source.replace(pa, "release_run", side_effect=run)
        patch.start()
        self.addCleanup(patch.stop)
        return calls

    def test_check_for_updates_on_or_off(self):
        self.ok({"verb": "settings", "release-notice": True})
        self.assertIs(True, self.keep("release-notice"))

    def test_how_often_to_check(self):
        self.ok({"verb": "settings", "release-notice-every": 7})
        self.assertEqual(7, self.keep("release-notice-every"))

    def test_the_count_of_which_cards_are_opened(self):
        self.ok({"verb": "settings", "usage-counts": False})
        self.assertIs(False, self.keep("usage-counts"))

    def test_check_for_updates_now_asks_the_release_tool_and_writes_no_setting(self):
        calls = self.release_tool({"running": "0.92.3", "latest": "0.93.0", "newer": True, "tag": "v0.93.0"})
        out = self.ok({"verb": "release-check"})
        self.assertEqual([("latest", "--now", "--json")], calls)
        self.assertEqual("newer", out["release"]["state"])
        self.assertEqual({}, self.saved())

    def test_the_update_asks_the_release_tool_to_apply_the_tag_it_planned(self):
        latest = {"running": "0.92.3", "latest": "0.93.0", "newer": True, "update": True, "tag": "v0.93.0"}
        calls = self.release_tool(latest, {"actions": {}, "uncommitted": []}, {"installed": True, "done": {}, "problems": []})
        out = self.ok({"verb": "release-update"})
        self.assertEqual([("latest", "--json"), ("update", "--tag", "v0.93.0", "--json"), ("update", "--tag", "v0.93.0", "--apply", "--json")], calls)
        self.assertEqual("updated", out["release"]["state"])

    def test_this_computers_role_lands_in_machine_json_in_the_home_folder(self):
        self.ok({"verb": "machine-role", "role": "roaming", "name": "laptop", "server": "mini"})
        kept = json.loads((self.home / ".config" / "garrick" / "machine.json").read_text(encoding="utf-8"))
        self.assertEqual(("roaming", "laptop", "mini"), (kept["role"], kept["name"], kept["server"]))
        self.assertEqual({}, self.saved())                                               # the workspace's own settings are not touched


class TestNothingReachesThisMac(Destination):
    def test_no_test_here_has_the_real_launchctl_or_cmux_in_reach(self):
        self.assertTrue(os.environ["GARRICK_REMOTE_LAUNCHCTL"].startswith(str(Path(self._tmp.name).resolve())))
        with self.assertRaises(pa.Refused):
            pa.cmux_desk()
        self.assertTrue(str(self.home).startswith(str(Path(self._tmp.name).resolve())))


if __name__ == "__main__":
    unittest.main()
