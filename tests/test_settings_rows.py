#!/usr/bin/env python3
"""Settings saves the row that changed and nothing beside it, and says which value differs from Garrick's default (#1072).

    cd tests && python3 -m unittest test_settings_rows

`OWN` gives each value Settings keeps one that is not Garrick's default. Each is set, and is still there after an update and after a
save of every other row; a row nobody touched is never written.
"""

from __future__ import annotations

import copy
import json
import shutil
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(REPO / "template" / "System" / "tools"))
sys.path.insert(0, str(REPO / "extras" / "status"))
sys.path.insert(0, str(REPO))

import fade  # noqa: E402
import notifications  # noqa: E402
import test_settings_actions as base  # noqa: E402
import view_settings  # noqa: E402

pa = base.pa
EXTRAS = REPO / "extras" / "status"

OWN = {"ask": False, "usage-counts": False, "tidy": "ask", "graph-place": "window", "release-notice": True, "release-notice-every": 7,
       "launchers.note": False, "launchers.preview": False, "launchers.finder": False, "launchers.cmux": False, "launchers.codex": False,
       "launchers.claude": True, "default": "claude", "open-with": "note",
       "zones.Work.color": "Teal", "zones.Work.icon": "rocket", "graph.thread": "Indigo",
       "notifications.tell.needs-you": False, "notifications.tell.finished": False, "notifications.tell.todo-summary": False,
       "notifications.tell.context-summary": False, "notifications.tell.job-failed": False, "notifications.tell.release": False,
       "notifications.after": 7, "notifications.quiet.on": False, "notifications.quiet.from": "21:30", "notifications.quiet.to": "06:45",
       "notifications.morning": "each",
       "channels.ask.autonomy": "read", "channels.telegram.autonomy": "read",
       "memory.wikis.Meetings": False, "memory.wikis.Knowledge": False, "memory.pins.thread": False, "memory.pins.project": False,
       "memory.pins.todo": False, "memory.pins.pinned": False, "memory.wake": False, "memory.reach": "working", "memory.related": False,
       "memory.nightly.on": False, "memory.nightly.min": 25,
       "memory.kinds.meetings.dormant": 5, "memory.kinds.meetings.archived": 14, "memory.kinds.newsletters.dormant": 4,
       "memory.kinds.newsletters.archived": 10, "memory.kinds.reports.dormant": 20, "memory.kinds.reports.archived": 30}


def change_of(path, value):
    out = value
    for key in reversed(path.split(".")):
        out = {key: out}
    return out


def at(data, path):
    for key in path.split("."):
        data = data[key]
    return data


class RowCase(base.SettingsCase):
    def setUp(self):
        super().setUp()
        for wiki in ("Meetings", "Knowledge"):
            (self.root / "Wikis" / wiki / "wiki").mkdir(parents=True, exist_ok=True)
        tools = self.root / "System" / "tools"
        tools.mkdir(parents=True, exist_ok=True)
        for f in (REPO / "template" / "System" / "tools").glob("*.py"):
            shutil.copy(f, tools / f.name)

    def row(self, path, value):
        out = self.go({"verb": "settings", "change": change_of(path, value)})
        self.assertTrue(out["ok"], (path, out))
        return out

    def refused(self, change, *words):
        before = self.settings_file.read_bytes() if self.settings_file.is_file() else None
        out = self.go({"verb": "settings", "change": change})
        self.assertFalse(out["ok"], (change, out))
        for w in words:
            self.assertIn(w, out["say"])
        self.assertEqual(before, self.settings_file.read_bytes() if self.settings_file.is_file() else None)

    def values(self):
        return view_settings.values(self.root, EXTRAS)["of"]


class TestOneRow(RowCase):
    def test_a_row_is_saved_alone(self):
        for path, value in OWN.items():
            with self.subTest(row=path):
                if self.settings_file.is_file():
                    self.settings_file.unlink()
                self.row(path, value)
                want = change_of(path, value)
                if path == "notifications.tell.todo-summary":                        # the row that would follow it keeps what it was
                    want["notifications"]["tell"]["context-summary"] = True
                self.assertEqual(want, self.saved())                                 # no other value was written, not even a default

    def test_each_value_is_kept_after_a_save_of_every_other_row(self):
        for path, value in OWN.items():
            self.row(path, value)
        full = self.saved()
        for path, value in OWN.items():
            self.assertEqual(value, at(full, path), path)
        for other in OWN:                                                             # each row again: the file does not move
            self.row(other, OWN[other])
            self.assertEqual(full, self.saved(), other)

    def test_a_row_put_back_on_the_default_leaves_the_file_and_the_others_stay(self):
        for path, value in OWN.items():
            self.row(path, value)
        for path in ("memory.pins.todo", "notifications.after", "ask", "graph-place", "tidy", "zones.Work.color", "memory.kinds.meetings.archived"):
            want = copy.deepcopy(self.saved())
            parent = at(want, path.rsplit(".", 1)[0]) if "." in path else want
            parent.pop(path.rsplit(".", 1)[-1])
            self.row(path, None)
            self.assertEqual(want, self.saved(), path)

    def test_the_default_put_back_never_touches_the_lists_of_a_kind(self):
        kinds = {"meetings": {"wiki": "Meetings", "types": ["meeting", "acme call"], "domains": ["acme"], "dormant": 5, "archived": 14},
                 "minutes": {"wiki": "Meetings", "types": ["minutes"], "domains": [], "dormant": 2, "archived": None}}
        self.settings_file.write_text(json.dumps({"memory": {"kinds": kinds}}))
        self.row("memory.kinds.meetings.dormant", None)
        self.row("memory.kinds.meetings.archived", None)
        want = copy.deepcopy(kinds)
        del want["meetings"]["dormant"], want["meetings"]["archived"]
        self.assertEqual(want, self.saved()["memory"]["kinds"])
        self.assertEqual((6, 18), tuple(fade.settings(self.root)["kinds"]["meetings"][k] for k in ("dormant", "archived")))
        self.assertEqual(["meeting", "acme call"], fade.settings(self.root)["kinds"]["meetings"]["types"])

    def test_a_value_that_needs_another_is_checked_with_the_one_in_the_file(self):
        self.row("memory.kinds.meetings.archived", 8)
        self.refused({"memory": {"kinds": {"meetings": {"dormant": 9}}}}, "archived before it goes dormant")
        self.go({"verb": "settings", "change": {"memory": {"kinds": {"meetings": {"dormant": 9, "archived": 9}}}}})
        self.assertEqual({"dormant": 9, "archived": 9}, self.saved()["memory"]["kinds"]["meetings"])
        self.go({"verb": "settings", "change": {"memory": {"kinds": {"meetings": {"never": True}}}}})
        self.assertEqual({"dormant": 9, "archived": None}, self.saved()["memory"]["kinds"]["meetings"])
        self.row("launchers.finder", False)
        self.refused({"open-with": "finder"}, "switched on")
        self.refused({"default": "finder"}, "switched on")
        self.row("launchers.cmux", True)                                            # a box is ticked whatever another row says

    def test_a_form_of_an_older_garrick_is_read_whole_and_loses_nothing(self):
        self.settings_file.write_text(json.dumps({"notifications": {"events": {"finished": {"to": [], "after": 9}, "todo-summary": {"to": []}},
                                                                    "channels": {"mac": True}},
                                                  "launchers": ["note", "claude-new"], "default": "claude-new"}))
        before = notifications.settings(self.root)
        self.row("notifications.quiet.on", False)
        after = notifications.settings(self.root)
        self.assertEqual(dict(before, quiet=dict(before["quiet"], on=False)), after)
        self.row("launchers.finder", True)
        self.assertEqual({"note": True, "claude": True, "finder": True, "preview": False, "cmux": False, "codex": False}, self.saved()["launchers"])
        self.assertEqual("claude", self.saved()["default"])

    def test_one_default_that_held_both_choices_keeps_the_other(self):
        self.settings_file.write_text(json.dumps({"default": "finder"}))
        self.row("default", "claude")
        self.assertEqual({"default": "claude", "open-with": "finder"}, self.saved())

    def test_a_row_that_followed_another_keeps_what_it_was(self):
        self.row("notifications.tell.todo-summary", False)                           # context-summary, never saved, read as this one
        self.assertTrue(notifications.settings(self.root)["tell"]["context-summary"])
        self.settings_file.write_text(json.dumps({"notifications": {"tell": {"waiting": True}}}))
        self.row("notifications.tell.needs-you", False)
        self.assertFalse(notifications.settings(self.root)["tell"]["needs-you"])

    def test_the_answers_of_a_channel_leave_how_far_it_may_go_alone(self):
        self.go({"verb": "channel-answers", "channel": "ask", "answers": "fuller"})
        self.assertEqual({"ask": {"tier": "opus", "effort": "high"}}, self.saved()["channels"])
        self.row("channels.ask.autonomy", "read")
        self.go({"verb": "channel-answers", "channel": "ask", "answers": "faster"})
        self.assertEqual({"ask": {"tier": "haiku", "effort": "low", "autonomy": "read"}}, self.saved()["channels"])

    def test_what_is_no_setting_is_refused_and_nothing_is_written(self):
        self.row("ask", False)
        for change in ({}, [], {"home": "x"}, {"ask": "yes"}, {"notifications": {"phone": True}}, {"notifications": {"phone": None}},
                       {"notifications": {"tell": {"x": True}}}, {"notifications": {"tell": None}}, {"notifications": {"quiet": {"from": "9"}}},
                       {"memory": {"pins": {"x": False}}}, {"memory": {"kinds": {"meetings": {"types": []}}}}, {"memory": {"kinds": {"x": {"dormant": 3}}}},
                       {"memory": {"kinds": {"meetings": {"dormant": -2}}}}, {"memory": None and {} or {"nightly": {"min": 0}}},
                       {"launchers": ["note"]}, {"launchers": {"vim": True}}, {"default": "preview"}, {"graph": {"thread": "Red"}},
                       {"zones": {"Work": {"color": "Mauve"}}}, {"channels": {"telegram": {"autonomy": "full"}}}, {"release-notice-every": 3},
                       {"tidy": "maybe"}, {"graph-place": "wall"}, {"desk-agent": "vim"}, {"read-guard": "enforce"}):
            with self.subTest(change=change):
                self.refused(change)
        out = self.go({"verb": "settings", "change": {"ask": True}, "memory": {"wake": False}})
        self.assertFalse(out["ok"], out)
        self.assertEqual({"ask": False}, self.saved())

    def test_a_settings_file_that_cannot_be_read_is_left_as_it_is(self):
        self.settings_file.write_text("{not json")
        self.refused({"ask": False}, "cannot be read")
        self.assertEqual({"row": True, "of": {}}, view_settings.values(self.root, EXTRAS), "the app would ask for a whole section")

    def test_no_older_form_writes_over_a_settings_file_that_cannot_be_read(self):
        tell = {k: True for k in ("needs-you", "finished", "todo-summary", "context-summary", "job-failed", "release")}
        for req in ({"verb": "settings", "ask": False}, {"verb": "settings", "graph-place": "window"}, {"verb": "settings", "tidy": "ask"}, {"verb": "settings", "zones": {}},
                    {"verb": "settings", "launchers": ["note"], "default": "note", "open-with": "note"},
                    {"verb": "settings", "notifications": {"tell": tell, "after": 2, "quiet": {"on": True, "from": "22:00", "to": "07:00"}, "morning": "all"}},
                    {"verb": "settings", "channels": {"ask": {"autonomy": "read"}}}, {"verb": "channel-answers", "channel": "ask", "answers": "faster"},
                    {"verb": "channel-answers", "channel": "telegram", "away": False}, {"verb": "read-guard", "cross": "ask"},
                    {"verb": "connected-service", "service": "Birch Recorder", "choice": "check"}):
            for kept in ("{not json", '["read-guard"]'):
                self.settings_file.write_text(kept)
                out = self.go(req)
                self.assertFalse(out["ok"], (req, out))
                self.assertIn("your settings file cannot be read, so nothing was changed", out["say"])
                self.assertEqual(kept, self.settings_file.read_text(), req)

    def test_what_holds_after_put_back_is_the_default_the_page_shows(self):
        """With a file of this Garrick, and with the older keys a value once stood under."""
        for older in ({}, {"default": "finder"}, {"default": "note"}, {"notifications": {"events": {"finished": {"on": True, "after": 9}}}}):
            for path in OWN:
                self.settings_file.write_text(json.dumps(older))
                if path == "default" or path.startswith(("zones.", "graph.")):
                    continue
                value = "finder" if path == "open-with" else OWN[path]
                self.row(path, value)
                shown = self.values()[path]["default"]
                self.row(path, None)
                now = self.values()[path]
                self.assertEqual((shown, False), (now["value"], now["differs"]), (path, older))

    def test_open_with_that_an_older_key_holds_goes_back_too(self):
        self.settings_file.write_text(json.dumps({"default": "finder"}))
        self.assertTrue(self.values()["open-with"]["differs"])
        self.row("open-with", None)
        self.assertEqual(("note", False), (self.values()["open-with"]["value"], self.values()["open-with"]["differs"]))

    def test_the_minutes_go_back_and_a_notice_that_is_off_stays_off(self):
        self.row("notifications.tell.finished", False)
        self.row("notifications.after", 0)
        self.row("notifications.after", None)
        self.assertFalse(self.values()["notifications.tell.finished"]["value"])
        self.assertEqual(2, self.values()["notifications.after"]["value"])

    def test_an_older_app_still_saves_a_whole_section(self):
        self.row("memory.related", False)
        memory = fade.settings(self.root)
        memory.pop("related")
        out = self.go({"verb": "settings", "memory": memory})
        self.assertTrue(out["ok"], out)
        self.assertFalse(fade.settings(self.root)["related"])


class TestWhatIsOptional(unittest.TestCase):
    """After an update, what a person may leave is not listed as to do (decision 15); the copied report keeps it."""

    def test_each_mark_is_in_a_line_the_update_says(self):
        said = (REPO / "update.py").read_text(encoding="utf-8")
        for mark in pa.OPTIONAL_NEEDS:
            self.assertIn(mark.strip(), said, "the update says no such line now")

    def test_a_line_with_a_button_and_any_other_line_stay(self):
        mark = pa.OPTIONAL_NEEDS[0]
        self.assertTrue(pa.optional_need({"say": mark + "20 turns.", "act": ""}))
        self.assertFalse(pa.optional_need({"say": mark + "20 turns.", "act": "hooks-refresh"}))
        self.assertFalse(pa.optional_need({"say": "Say \u201cmerge the update\u201d to your assistant.", "act": ""}))


class TestWhatDiffers(RowCase):
    def test_a_new_workspace_differs_in_nothing_and_every_row_has_its_default(self):
        got = self.values()
        self.assertEqual([], [k for k, v in got.items() if v["differs"] or v["stored"]])
        rows = {("resume-in" if k == "default" else k) for k in OWN if not k.startswith(("zones.", "graph."))}
        self.assertLessEqual(rows, set(got))

    def test_a_value_of_its_own_differs_and_the_default_stored_does_not(self):
        for path, value in OWN.items():
            self.row(path, value)
        got = self.values()
        for path, value in OWN.items():
            if path in ("default", "launchers.claude", "open-with"):                 # at the default, or with none that is fixed
                continue
            self.assertTrue(got[path]["differs"], path)
            self.assertEqual(value, got[path]["value"], path)
        self.settings_file.write_text(json.dumps({"memory": fade.merged({}), "ask": True}))      # a whole section, as an older app saved it
        got = self.values()
        self.assertTrue(got["memory.pins.todo"]["stored"])
        self.assertEqual([], [k for k, v in got.items() if v["differs"]])

    def test_the_document_carries_it(self):
        doc = view_settings.read(self.root, EXTRAS, {})
        self.assertTrue(doc["values"]["row"])
        json.dumps(doc["values"])


class TestAfterAnUpdate(RowCase):
    def test_no_step_of_an_update_that_touches_the_settings_file_moves_a_value(self):
        """The two steps that write the file at an update, the move of an older Garrick's choices and the parts the installer records, over a
        file with every value its own. The whole update from v0.115.0 is held by the mixed app cases."""
        import garrick_lib
        import install
        for path, value in OWN.items():
            self.row(path, value)
        want = self.saved()
        garrick_lib.migrate_shared_settings(self.root)
        self.assertEqual(want, self.saved())
        self.assertTrue(install.set_markers(self.root, ["band"]))
        got = {k: v for k, v in self.saved().items() if k in want}
        self.assertEqual(want, got)


if __name__ == "__main__":
    sys.path.insert(0, str(REPO))
    unittest.main()
