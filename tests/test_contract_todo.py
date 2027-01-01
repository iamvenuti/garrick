"""The Todo tab's reader, held as a contract (`System/tools/view_todo.py`, `tab()`, 0.87.0, D1).

    cd tests && python3 -m unittest test_contract_todo

What is held here:

    fields      each record of the document has exactly the fields written below; one added or removed fails
    agreement   on every fixture and on one frozen clock, the reader's document and the facts `status.todo_list()` hands the tab
                to draw are the same: the groups, each line's day, whether it is late, the counts, the lines ticked today, the
                follow-ups, the chase days. How a row is sorted inside its group stays with the page (it needs guide.py's reader
                of Markdown, which is an extra's), so rows are compared by the line they came from
    walls       a zone that is a link has no list; a note that is a link into another zone gives it none of that zone's lines
    reads only  building the document writes nothing, and it is JSON
"""
from __future__ import annotations

import datetime as dt
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.dont_write_bytecode = True

import contract_fixtures as cf  # noqa: E402
from test_status import REPO, status  # noqa: E402
from test_view_model import snapshot  # noqa: E402

TOOLS = REPO / "template" / "System" / "tools"
sys.path.insert(0, str(TOOLS))
import view  # noqa: E402
import view_todo  # noqa: E402

FROZEN = {
    "tab": ("api", "today", "marks", "zones"),
    "zone": ("zone", "file", "groups", "done", "open", "late", "undated", "follow_ups", "chase_days"),
    "group": ("name", "rows"),
    "row": ("file", "section", "line", "key", "text", "thread", "target", "unsure", "src", "also", "due", "scheduled", "priority",
            "tags", "waiting", "note", "label", "project", "tname", "belongs", "marked", "markable", "when", "field", "late", "done"),
    "follow_up": ("key", "record", "source"),
}
FROZEN["tab"] += ("badge", "unread")          # 0.117.0 (#1085): the Dock icon's number, and the file that takes it away
FROZEN["row"] += ("badge",)
ROW_TYPES = {"file": str, "section": (str, type(None)), "line": str, "key": str, "text": str, "thread": (str, type(None)),
             "target": (str, type(None)), "unsure": bool, "src": (str, type(None)), "also": list, "due": (str, type(None)),
             "scheduled": (str, type(None)), "priority": (str, type(None)), "tags": list, "waiting": bool,
             "note": (str, type(None)), "label": (str, type(None)), "project": str, "tname": str, "belongs": (str, type(None)), "marked": bool, "markable": bool, "when": (str, type(None)),
             "field": str, "late": bool, "done": bool}


ROW_TYPES["badge"] = list


class Case(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = cf.make(Path(self._tmp.name).resolve() / "w")
        self.tab = view_todo.tab(self.root, cf.TODAY)
        self.zones = {z["zone"]: z for z in self.tab["zones"]}


class TestFields(Case):
    def test_the_module_names_the_fields_this_test_froze(self):
        self.assertEqual(FROZEN, view_todo.FIELDS)

    def test_each_record_has_exactly_its_fields(self):
        self.assertEqual(set(FROZEN["tab"]), set(self.tab))
        self.assertEqual(1, self.tab["api"])
        self.assertEqual("2026-11-22", self.tab["today"])
        rows = follow = 0
        for z in self.tab["zones"]:
            self.assertEqual(set(FROZEN["zone"]), set(z), z["zone"])
            for g in z["groups"]:
                self.assertEqual(set(FROZEN["group"]), set(g))
                for r in g["rows"]:
                    self.assertEqual(set(FROZEN["row"]), set(r))
                    rows += 1
            for r in z["done"]:
                self.assertEqual(set(FROZEN["row"]), set(r))
            for f in z["follow_ups"]:
                self.assertEqual(set(FROZEN["follow_up"]), set(f))
                follow += 1
        self.assertGreater(rows, 10)
        self.assertGreaterEqual(follow, 2)

    def test_each_field_has_its_type(self):
        for z in self.tab["zones"]:
            self.assertIsInstance(z["zone"], str)
            self.assertIsInstance(z["file"], (str, type(None)))
            for n in ("open", "late", "undated", "chase_days"):
                self.assertIsInstance(z[n], int)
            for r in [r for g in z["groups"] for r in g["rows"]] + z["done"]:
                for name, kind in ROW_TYPES.items():
                    self.assertIsInstance(r[name], kind, (name, r["line"]))
                self.assertEqual(r["field"] != "", r["when"] is not None)

    def test_the_groups_are_the_headings_in_order_then_the_two_that_belong_to_no_heading(self):
        names = {z: [g["name"] for g in d["groups"]] for z, d in self.zones.items()}
        self.assertEqual(["Inbox", "Soon", "Someday", "In thread notes"], names["Home"])
        self.assertEqual(["Inbox", "Not a known heading", "Not under a heading"], names["Work"])
        self.assertEqual(["Inbox"], names["Personal"])           # an empty Inbox is said

    def test_a_line_is_late_by_its_due_day_or_its_chase_day(self):
        rows = {r["text"]: r for g in self.zones["Work"]["groups"] for r in g["rows"]}
        self.assertTrue(rows["Pay the invoice"]["late"])                 # due yesterday
        self.assertFalse(rows["Send the plan"]["late"])                  # due today: not yet
        self.assertTrue(rows["Chase Theo for the volumes"]["late"])      # a chase day counts the day it is
        self.assertFalse(rows["Chase Dana for the sheet"]["late"])
        self.assertEqual("2026-11-22", rows["Chase Theo for the volumes"]["field"])     # a waiting line's day is its chase day
        self.assertIsNone(rows["A line with a bad day"]["when"])         # a day that is no day is no day
        self.assertEqual(self.zones["Work"]["late"], sum(r["late"] for g in self.zones["Work"]["groups"] for r in g["rows"]))
        self.assertEqual(["Sent the quote"], [r["text"] for r in self.zones["Work"]["done"]])
        self.assertTrue(all(r["done"] and not r["late"] for r in self.zones["Work"]["done"]))

    def test_the_follow_ups_are_the_waiting_lines_of_todo_md_whose_day_has_come(self):
        home, work = self.zones["Home"]["follow_ups"], self.zones["Work"]["follow_ups"]
        self.assertEqual(["delivered"], [f["record"]["result"] for f in home])
        self.assertEqual("Zones/Home/Cedar/Cedar.md", home[0]["source"])
        self.assertEqual(["no sign"], [f["record"]["result"] for f in work])
        self.assertEqual("", work[0]["source"])               # a source that leaves the zone's folder names no note
        self.assertEqual(3, self.zones["Work"]["chase_days"])
        self.assertEqual(7, self.zones["Home"]["chase_days"])

    def test_the_document_is_json_and_writing_nothing(self):
        before = snapshot(self.root)
        again = view_todo.tab(self.root, cf.TODAY)
        self.assertEqual(self.tab, json.loads(json.dumps(again)))
        self.assertEqual(before, snapshot(self.root))

    def test_a_chase_days_setting_that_is_no_whole_number_is_a_week(self):
        for value in (0, -3, True, "3", 2.5, None, {"Work": 0}, {"Home": 2}):
            self.assertEqual(7, view_todo.chase_days({"todo-chase-days": value}, "Work"), value)
        for value, want in ((4, 4), ({"Work": 5}, 5)):
            self.assertEqual(want, view_todo.chase_days({"todo-chase-days": value}, "Work"))


class TestDockCounts(unittest.TestCase):
    """The Dock icon's number (#1085): made here, from the lines of the tab and nothing else."""

    DAY = dt.date(2026, 11, 22)

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name).resolve() / "w"
        self.todo("Work", "- [ ] Pay the invoice 📅 2026-11-21\n- [ ] Send the plan 📅 2026-11-22\n- [ ] Chase Dana #waiting ⏳ 2026-11-22\n"
                          "- [ ] Book the room 📅 2026-11-23\n- [x] Sent the quote 📅 2026-11-20 ✅ 2026-11-22\n")
        self.todo("Home", "- [ ] Order posts\n- [ ] Chase Jo #waiting\n- [ ] Chase Theo 📅 2026-11-01 #waiting ⏳ 2026-11-29\n")

    def todo(self, zone, lines):
        path = self.root / "Zones" / zone / "Todo.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("# Todo\n\n## Inbox\n\n" + lines, encoding="utf-8")
        return path

    def badge(self, day=DAY):
        got = view_todo.tab(self.root, day)
        self.assertIn("badge", got)
        return got["badge"]

    def test_the_sums_of_the_issue(self):
        self.assertEqual({"today": 3, "every": 3}, self.badge()["Work"])
        self.assertEqual({"today": 0, "every": 1}, self.badge()["Home"])          # a line that waits is in neither until its chase day comes

    def test_the_day_after_the_line_due_tomorrow_is_counted(self):
        self.assertEqual({"today": 4, "every": 3}, self.badge(self.DAY + dt.timedelta(days=1))["Work"])

    def test_a_line_says_the_counts_it_is_in_and_one_ticked_today_the_counts_it_would_be_in(self):
        tab = view_todo.tab(self.root, self.DAY)
        work = [z for z in tab["zones"] if z["zone"] == "Work"][0]
        said = {r["text"]: r["badge"] for g in work["groups"] for r in g["rows"]}
        self.assertEqual({"Pay the invoice": ["today", "every"], "Send the plan": ["today", "every"], "Chase Dana": ["today"], "Book the room": ["every"]}, said)
        self.assertEqual([["today", "every"]], [r["badge"] for r in work["done"]])

    def test_a_checkbox_in_a_thread_note_counts_as_the_tab_shows_it(self):
        note = self.root / "Zones" / "Work" / "Acme" / "Acme.md"
        note.parent.mkdir()
        note.write_text("---\ntype: project\n---\n\n- [ ] Print the badges 📅 2026-11-20\n", encoding="utf-8")
        self.assertEqual({"today": 4, "every": 4}, self.badge()["Work"])

    def test_a_zone_with_no_list_yet_counts_nothing_and_a_link_is_no_zone(self):
        (self.root / "Zones" / "Garden").mkdir()
        (self.root / "Zones" / "Linked").symlink_to(self.root / "Zones" / "Home")
        self.assertEqual({"Garden": {"today": 0, "every": 0}, "Home": {"today": 0, "every": 1}, "Work": {"today": 3, "every": 3}}, self.badge())

    def test_a_zone_that_cannot_be_read_whole_has_no_count(self):
        secret = self.root / "Zones" / "Work" / "Acme" / "Threads" / "Pricing"
        secret.mkdir(parents=True)
        note = secret / "Pricing.md"
        note.write_text("- [ ] Print the badges\n", encoding="utf-8")
        # A folder nobody may enter fails the whole list, as before, and the helper says so. One that may be entered and not listed is passed over in silence.
        for path, shut, mode in ((self.root / "Zones" / "Work" / "Todo.md", 0o200, 0o644), (note, 0o200, 0o644), (secret, 0o111, 0o755)):
            with self.subTest(path.name):
                path.chmod(shut)
                try:
                    got = view_todo.tab(self.root, self.DAY)
                    got, named = got["badge"], got.get("unread")
                finally:
                    path.chmod(mode)
                self.assertIsNone(got["Work"])
                self.assertEqual({"Work": path.relative_to(self.root / "Zones" / "Work").as_posix()}, named)
                self.assertEqual({"today": 0, "every": 1}, got["Home"])

    def unread(self):
        """The count of Work, and the file the document names for it."""
        tab = view_todo.tab(self.root, self.DAY)
        self.assertEqual({"today": 0, "every": 1}, tab["badge"]["Home"])
        self.assertNotIn("Home", tab.get("unread") or {})
        return tab["badge"]["Work"], (tab.get("unread") or {}).get("Work")

    def test_a_list_that_is_there_and_cannot_be_opened_is_no_zero(self):
        path = self.root / "Zones" / "Work" / "Todo.md"
        path.unlink()
        path.symlink_to(self.root / "Not mounted" / "Todo.md")
        self.assertEqual((None, "Todo.md"), self.unread())
        path.unlink()
        path.mkdir()
        self.assertEqual((None, "Todo.md"), self.unread())
        path.rmdir()
        self.assertEqual(({"today": 0, "every": 0}, None), self.unread())            # no list at all is no fault

    def test_a_list_that_is_a_link_to_a_file_of_the_zone_counts_as_before(self):
        path = self.root / "Zones" / "Work" / "Todo.md"
        path.rename(path.with_name("The list.txt"))
        path.symlink_to("The list.txt")
        self.assertEqual(({"today": 3, "every": 3}, None), self.unread())

    def test_a_note_that_is_a_link_with_no_target_is_unread_and_the_first_file_is_named(self):
        folder = self.root / "Zones" / "Work" / "Acme" / "Threads" / "Pricing"
        folder.mkdir(parents=True)
        (folder / "Pricing.md").symlink_to(self.root / "gone.md")
        self.assertEqual((None, "Acme/Threads/Pricing/Pricing.md"), self.unread())
        (self.root / "Zones" / "Work" / "Acme" / "Acme.md").symlink_to(self.root / "gone.md")
        self.assertEqual((None, "Acme/Acme.md"), self.unread())

    def test_an_editors_lock_beside_a_note_is_no_note(self):
        (self.root / "Zones" / "Work" / ".#Todo.md").symlink_to("dana@example.4242")
        self.assertEqual(({"today": 3, "every": 3}, None), self.unread())

    def test_a_line_under_waiting_on_waits_for_both_counts_and_the_tabs_groups_stay(self):
        path = self.root / "Zones" / "Work" / "Todo.md"
        path.write_text("# Todo\n\n## Next\n\n- [ ] Send the plan 📅 2026-11-22\n\n## Waiting on\n\n- [ ] Lee: owes the figures ⏳ 2026-11-20\n- [ ] Jo: owes the plan ⏳ 2026-11-29\n"
                        "- [ ] Dana: owes the sheet 📅 2026-11-20\n- [ ] Kim: owes the list ⏳ 2026-11-29 📅 2026-11-20\n", encoding="utf-8")
        tab = view_todo.tab(self.root, self.DAY)
        work = [z for z in tab["zones"] if z["zone"] == "Work"][0]
        rows = {r["text"]: r for g in work["groups"] for r in g["rows"]}
        self.assertEqual({"Send the plan": ["today", "every"], "Lee: owes the figures": ["today"], "Jo: owes the plan": [], "Dana: owes the sheet": ["today"], "Kim: owes the list": ["today"]}, {t: r["badge"] for t, r in rows.items()})
        self.assertEqual({"today": 4, "every": 1}, tab["badge"]["Work"])        # what the tab shows as late is in the number of today
        self.assertEqual([("Inbox", 0), ("Next", 1), ("Waiting on", 4)], sorted((g["name"], len(g["rows"])) for g in work["groups"] + [{"name": "Inbox", "rows": []}]))
        self.assertEqual({(False, None, False), (False, "2026-11-20", True)}, {(r["waiting"], r["when"], r["late"]) for t, r in rows.items() if t != "Send the plan"})     # the tab reads the tag, as before
        self.assertEqual((5, 2, 2), (work["open"], work["late"], work["undated"]))

    def test_what_the_list_never_reads_takes_no_number_away(self):
        for rel in ("archive/Old.md", "Acme/build/Out.md"):
            path = self.root / "Zones" / "Work" / rel
            path.parent.mkdir(parents=True)
            path.write_text("- [ ] No\n", encoding="utf-8")
            path.chmod(0)
            self.addCleanup(path.chmod, 0o644)
        self.assertEqual({"today": 3, "every": 3}, self.badge()["Work"])

    def test_a_model_of_one_zone_gives_the_count_of_that_zone_alone(self):
        model = view.build(self.root, scope=["Home"], only=("todo",), today=self.DAY)
        self.assertEqual({"Home": {"today": 0, "every": 1}}, view_todo.tab(self.root, self.DAY, model=model)["badge"])


class TestAgreement(Case):
    """The reader against the page's own `todo_list()`, which the tab draws from."""

    def setUp(self):
        super().setUp()
        self.link = status.Links(self.root)
        self.old = {z["zone"]: z for z in status.todo_list(self.root, self.link, cf.TODAY)}

    def ident(self, r):
        return (r["file"], r["line"])

    def test_the_same_zones_have_a_list(self):
        self.assertEqual(sorted(self.old), sorted(self.zones))

    def test_the_same_groups_with_the_same_lines(self):
        for name, z in self.old.items():
            new = self.zones[name]
            self.assertEqual([g for g, _ in z["groups"]], [g["name"] for g in new["groups"]], name)
            for (g, rows), mine in zip(z["groups"], new["groups"]):
                self.assertEqual(sorted(self.ident(r) for r in rows), sorted(self.ident(r) for r in mine["rows"]), (name, g))
            self.assertEqual(sorted(self.ident(r) for r in z["done"]), sorted(self.ident(r) for r in new["done"]), name)

    def test_each_line_has_the_same_facts(self):
        seen = 0
        for name, z in self.old.items():
            mine = {self.ident(r): r for g in self.zones[name]["groups"] for r in g["rows"]}
            mine.update({self.ident(r): r for r in self.zones[name]["done"]})
            for r in [r for _, rows in z["groups"] for r in rows] + z["done"]:
                got = mine[self.ident(r)]
                for f in ("section", "key", "text", "thread", "target", "unsure", "src", "due", "scheduled", "priority", "tags",
                          "waiting", "label", "project", "tname", "late", "done", "field"):
                    self.assertEqual(r[f], got[f], (name, r["line"], f))
                self.assertEqual([list(a) for a in r["also"]], got["also"])
                self.assertEqual(r["when"].isoformat() if r["when"] else None, got["when"], (name, r["line"]))
                note = (self.root / got["note"]) if got["note"] else None
                self.assertEqual(self.link.attrs(note) if note else "", r["link"], (name, r["line"]))
                seen += 1
        self.assertGreater(seen, 15)

    def test_the_same_counts_and_the_same_file(self):
        for name, z in self.old.items():
            new = self.zones[name]
            self.assertEqual((z["open"], z["late"], z["undated"]), (new["open"], new["late"], new["undated"]), name)
            self.assertEqual(z["file"], (self.root / new["file"]) if new["file"] else None, name)

    def test_the_same_follow_ups_and_chase_days(self):
        entries = status.followup_entries(self.root, list(self.old.values()), self.link, cf.TODAY)
        for name, z in self.old.items():
            new = self.zones[name]
            mine = {f["key"]: f for f in new["follow_ups"]}
            theirs = {e["r"]["key"]: e for e in entries.get(name, [])}
            self.assertEqual(sorted(theirs), sorted(mine), name)
            for key, e in theirs.items():
                self.assertEqual(e["rec"], mine[key]["record"], (name, key))
                self.assertEqual(e["days"], new["chase_days"], (name, key))
                self.assertEqual(bool(e["href"]), bool(mine[key]["source"]), (name, key))
            self.assertEqual(sorted(r["key"] for r in status.due_followups(z)), sorted(mine), name)
            self.assertEqual(status.chase_days_of(self.root, name), new["chase_days"], name)

    def test_the_same_late_counts_as_the_tabs_badge(self):
        for name, z in self.old.items():
            self.assertEqual(z["late"], self.zones[name]["late"])
            self.assertEqual(len(status.late_actions(z)) + len(status.due_followups(z)), z["late"])

    def test_a_day_later_the_two_still_agree(self):
        for day in (dt.date(2026, 11, 20), dt.date(2026, 11, 21), dt.date(2026, 11, 23), dt.date(2026, 12, 1)):
            old = {z["zone"]: z for z in status.todo_list(self.root, self.link, day)}
            new = {z["zone"]: z for z in view_todo.tab(self.root, day)["zones"]}
            self.assertEqual(sorted(old), sorted(new))
            for name, z in old.items():
                self.assertEqual((z["open"], z["late"], z["undated"], len(z["done"])),
                                 (new[name]["open"], new[name]["late"], new[name]["undated"], len(new[name]["done"])), (name, day))


class TestWalls(Case):
    def test_a_zone_that_is_a_link_has_no_list(self):
        self.assertNotIn("Linked", self.zones)

    def test_a_note_that_is_a_link_into_another_zone_gives_it_none_of_those_lines(self):
        self.assertNotIn("Garden", self.zones)
        self.assertNotIn("Leak.md", json.dumps(self.tab))

    def test_a_scoped_model_holds_one_zones_lines_alone(self):
        scoped = view.build(self.root, scope=["Work"], only=("todo",), today=cf.TODAY)
        tab = view_todo.tab(self.root, cf.TODAY, model=scoped)
        self.assertEqual(["Work"], [z["zone"] for z in tab["zones"]])
        self.assertNotIn("Order posts", json.dumps(tab))

    def test_a_follow_up_record_is_read_from_its_own_zone_alone(self):
        work = json.dumps(self.zones["Work"]["follow_ups"])
        self.assertNotIn("Jo Birch", work)
        self.assertNotIn("Theo Marsh", json.dumps(self.zones["Home"]["follow_ups"]))


class TestLoading(unittest.TestCase):
    def test_the_reader_starts_nothing_and_writes_nothing(self):
        import ast
        tree = ast.parse((TOOLS / "view_todo.py").read_text(encoding="utf-8"))
        calls = {getattr(n.func, "attr", getattr(n.func, "id", "")) for n in ast.walk(tree) if isinstance(n, ast.Call)}
        for banned in ("write_text", "write_bytes", "system", "popen", "Popen", "run", "mkdir", "unlink", "rename", "write"):
            self.assertNotIn(banned, calls, banned)


if __name__ == "__main__":
    unittest.main()
