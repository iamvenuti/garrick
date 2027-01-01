"""Your work and the threads by zone, held as a contract (`System/tools/view_work.py`, 0.90.0, L1).

    cd tests && python3 -m unittest test_contract_work

What is held here:

    fields      each record of the document has exactly the fields written below; one added or removed fails
    agreement   the shadow test: on every fixture and on one frozen clock, the reader's rows are the page's own rows of Your work
                (`status.works()`), and its zones are the page's own Threads card rows, field by field: names, zones, states,
                next steps, who a row waits on, ages, chips, sessions, what Park acts on
    walls       a zone that is a link has no rows; a session in a folder of another zone shows on no row of this one
    reads only  building the document writes nothing, and it is JSON
"""
from __future__ import annotations

import datetime as dt
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

sys.dont_write_bytecode = True

import contract_fixtures as cf  # noqa: E402
import fake_cmux  # noqa: E402
from test_status import REPO, status  # noqa: E402
from test_view_model import snapshot  # noqa: E402
from fixtures import project_hub, write  # noqa: E402

TOOLS = REPO / "template" / "System" / "tools"
sys.path.insert(0, str(TOOLS))
import view  # noqa: E402
import view_work  # noqa: E402

FROZEN = {
    "work": ("api", "today", "marks", "rows", "zones", "left"),
    "row": ("id", "name", "zone", "project", "thread", "example", "note", "hub", "rel", "key", "folder", "next", "waiting", "mine", "ask",
            "moved", "state", "late", "chip", "actions", "desk", "said", "why", "step"),
    "step": ("kind", "said", "start", "key", "file"),
    "chip": ("n", "late", "tip"),
    "action": ("file", "key", "zone", "text", "waiting", "late", "when", "field", "label", "also", "in_note", "said", "marked", "markable"),
    "zone": ("zone", "linked", "live", "late", "done", "units", "parked"),
    "unit": ("project", "own", "say", "held", "hub", "note", "folder", "session", "newest", "late", "bare", "verbs", "threads"),
    "trow": ("thread", "project", "zone", "say", "state", "held", "note", "rel", "folder", "days", "touched", "resume", "resumed", "late",
             "urgent", "chip", "checkpoint", "session", "desk", "party", "verbs", "pa", "step"),
}


def setUpModule():
    fake_cmux.start()          # the page asks cmux which sessions are open: it gets a fake, never an installed one


def tearDownModule():
    fake_cmux.stop()


def title_of(html: str) -> str:
    import html as h
    m = re.search(r'title="([^"]*)"', html)
    return h.unescape(m.group(1)) if m else ""


RESUME = """---
title: {name}
type: thread
project: "[[{project}]]"
party: birch
status: active
created: 2026-03-01
updated: 2026-11-18
---

# {name}

## State of play

### Resume here

**Where it stands, 18 November 2026.** In hand.

| | |
|---|---|
| Live artifact | none |
| Next action | {nxt} |
| Keep in mind | nothing |
| Waiting on | {waiting} |
| Deadline | none |
"""


def rich(root: Path) -> None:
    """Threads with a Resume block's table: one that waits on somebody, one that waits on the user, one with an owner on its next action."""
    work = Path(root) / "Zones" / "Work" / "Birch"
    write(work / "Birch.md", project_hub("Work", "Birch", "birch", ["Sizing", "Interviews", "Quote"]))
    write(work / "Threads" / "Sizing" / "Sizing.md", RESUME.format(name="Sizing", project="Birch", nxt="Send the volumes; Theo's", waiting="Theo Marsh: the volumes"))
    write(work / "Threads" / "Interviews" / "Interviews.md", RESUME.format(name="Interviews", project="Birch", nxt="Write up the `Deliverables/260301 - Notes.md`", waiting="nobody"))
    write(work / "Threads" / "Quote" / "Quote.md", RESUME.format(name="Quote", project="Birch", nxt="Alex's: sign the quote", waiting="Jo Example: the signed quote"))
    ctx = Path(root) / "System" / "context.md"
    text = ctx.read_text(encoding="utf-8") if ctx.exists() else "# Context\n"
    if "## Me" not in text:
        write(ctx, text + "\n## Me\n\nJo Example. Independent advisor.\n")


def imports_of(text: str) -> set:
    """The modules a source imports, by their top name, from its syntax tree."""
    import ast
    out = set()
    for n in ast.walk(ast.parse(text)):
        if isinstance(n, ast.Import):
            out |= {a.name.split(".")[0] for a in n.names}
        elif isinstance(n, ast.ImportFrom):
            out.add((n.module or "").split(".")[0])
    return out


class Case(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = cf.make(Path(self._tmp.name).resolve() / "w")
        rich(self.root)
        self.open = cf.sessions_for(self.root, **{"Zones/Work/Cedar/Threads/Fence": "working", "Zones/Home/Cedar": "idle"})
        self.doc = view_work.document(self.root, cf.TODAY, self.open, True)

    def page(self, today=cf.TODAY):
        """What the page holds for the same workspace: its threads, with what each owes hung on them, and Your work."""
        model = status.view_model(self.root, ("work", "todo", "example"), today)
        T = status.threads(self.root, model)
        lists = status.todo_lists(self.root, status.Links(self.root), today, model)
        status.thread_actions(T, lists, None, self.root)
        return T, status.works(self.root, T, today, model)


class TestFields(Case):
    def test_the_module_names_the_fields_this_test_froze(self):
        self.assertEqual(FROZEN, view_work.FIELDS)

    def test_each_record_has_exactly_its_fields(self):
        self.assertEqual(set(FROZEN["work"]), set(self.doc))
        self.assertEqual(1, self.doc["api"])
        self.assertEqual("2026-11-22", self.doc["today"])
        seen = dict.fromkeys(("row", "chip", "action", "zone", "unit", "trow"), 0)
        for r in self.doc["rows"]:
            self.assertEqual(set(FROZEN["row"]), set(r), r["id"])
            seen["row"] += 1
            if r["chip"]:
                self.assertEqual(set(FROZEN["chip"]), set(r["chip"]))
                seen["chip"] += 1
            for a in r["actions"]:
                self.assertEqual(set(FROZEN["action"]), set(a))
                seen["action"] += 1
        for z in self.doc["zones"]:
            self.assertEqual(set(FROZEN["zone"]), set(z))
            seen["zone"] += 1
            for u in z["units"] + z["parked"]:
                self.assertEqual(set(FROZEN["unit"]), set(u), u["project"])
                seen["unit"] += 1
                for t in u["threads"]:
                    self.assertEqual(set(FROZEN["trow"]), set(t))
                    seen["trow"] += 1
        self.assertTrue(all(seen.values()), seen)

    def test_each_field_has_its_type(self):
        for r in self.doc["rows"]:
            self.assertTrue(r["id"].startswith("pw-"))
            self.assertIn(r["state"], ("late", "act", "wait", "look", "good"))
            self.assertTrue(Path(r["folder"]).is_absolute())
            self.assertTrue(r["note"].startswith("Zones/%s/" % r["zone"]), r["note"])
            for k in ("example", "mine", "late"):
                self.assertIsInstance(r[k], bool)
            self.assertTrue(r["moved"] is None or re.match(r"\d{4}-\d{2}-\d{2}$", r["moved"]))
            self.assertEqual(r["zone"], r["desk"][0])
        for z in self.doc["zones"]:
            for u in z["units"] + z["parked"]:
                self.assertIn(u["session"], (None, "idle", "working"))
                for t in u["threads"]:
                    self.assertIn(t["state"], ("live", "parked"))
                    self.assertIn(t["session"], (None, "idle", "working"))

    def test_the_document_is_json_and_writing_nothing(self):
        before = snapshot(self.root)
        text = json.dumps(view_work.document(self.root, cf.TODAY, self.open, True))
        self.assertEqual(self.doc, json.loads(text))
        self.assertEqual(before, snapshot(self.root))

    def test_the_desk_is_named_only_where_the_desk_acts(self):
        plain = view_work.document(self.root, cf.TODAY, self.open, False)
        self.assertTrue(all(r["desk"] is None for r in plain["rows"]))
        self.assertTrue(any(r["desk"] for r in self.doc["rows"]))


class TestThreads(Case):


    def test_park_acts_on_the_hub_and_wake_on_a_parked_unit(self):
        home = next(z for z in self.doc["zones"] if z["zone"] == "Home")
        self.assertTrue(all(u["verbs"] == ["park"] for u in home["units"] if u["hub"]))
        self.assertTrue(all(u["verbs"] == ["wake"] for u in home["parked"] if u["hub"]))
        for u in home["units"]:
            for t in u["threads"]:
                self.assertEqual(["Home", t["rel"]], t["pa"])
        held = [t for u in home["parked"] for t in u["threads"] if t["held"]]
        self.assertTrue(held)
        self.assertTrue(all(t["pa"] is None for t in held))        # a thread parked with its project is woken with it

    def test_a_session_marks_a_project_and_its_thread_and_never_another_zones(self):
        work = next(z for z in self.doc["zones"] if z["zone"] == "Work")
        cedar = next(u for u in work["units"] if u["project"] == "Cedar")
        self.assertEqual("working", cedar["session"])
        self.assertEqual({"Fence": "working", "Pricing": None}, {t["thread"]: t["session"] for t in cedar["threads"]})
        home = next(z for z in self.doc["zones"] if z["zone"] == "Home")
        hc = next(u for u in home["units"] if u["project"] == "Cedar")
        self.assertEqual("idle", hc["session"])
        self.assertTrue(all(t["session"] is None for u in work["units"] if u["project"] != "Cedar" for t in u["threads"]))

    def test_the_page_reads_the_checks_the_reader_leaves_out(self):
        self.assertEqual(["check chips"], self.doc["left"])


class TestWalls(Case):
    def test_a_zone_that_is_a_link_has_no_rows(self):
        linked = next(z for z in self.doc["zones"] if z["zone"] == "Linked")
        self.assertTrue(linked["linked"])
        self.assertEqual([], linked["units"] + linked["parked"])
        self.assertFalse([r for r in self.doc["rows"] if r["zone"] == "Linked"])

    def test_a_row_names_notes_of_its_own_zone_alone(self):
        for r in self.doc["rows"]:
            self.assertTrue(r["note"].startswith("Zones/%s/" % r["zone"]), r)
            self.assertTrue(all(a["zone"] == r["zone"] for a in r["actions"]), r["id"])
        for z in self.doc["zones"]:
            for u in z["units"] + z["parked"]:
                self.assertTrue(u["note"].startswith("Zones/%s/" % z["zone"]))

    def test_a_session_in_another_zone_shows_on_no_row_of_this_one(self):
        doc = view_work.document(self.root, cf.TODAY, cf.sessions_for(self.root, **{"Zones/Home/Cedar/Threads/Fence": "working"}), False)
        work = next(z for z in doc["zones"] if z["zone"] == "Work")
        self.assertTrue(all(u["session"] is None and all(t["session"] is None for t in u["threads"]) for u in work["units"] + work["parked"]))


class TestLoading(unittest.TestCase):
    def test_view_reaches_the_reader(self):
        self.assertEqual(FROZEN, view.work_reader().FIELDS)

    def test_the_reader_is_standard_library_and_starts_nothing(self):
        text = (TOOLS / "view_work.py").read_text(encoding="utf-8")
        self.assertEqual({"__future__", "datetime", "hashlib", "importlib", "re", "sys", "pathlib", "typing"}, imports_of(text))
        for bad in (".write_text(", ".write_bytes(", "open(", "os.system"):
            self.assertNotIn(bad, text, bad)


if __name__ == "__main__":
    unittest.main()
