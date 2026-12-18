"""The inbox rows, held as a contract (`System/tools/view_inbox.py`, 0.90.0, L1).

    cd tests && python3 -m unittest test_contract_inbox

    fields      each record has exactly the fields written below; one added or removed fails
    agreement   on every fixture and for every state of the last run, the reader's count, places, sentence and button are the page's own
                (`status.inboxes()`, `inbox_state()`, `inbox_act()`), and so is the row the page puts in Waiting on you now
    walls       a zone's Inbox that leads out of its zone, and a zone that is a link, have no place; each place's count is its own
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
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "extras" / "status"))       # the page imports inbox_run from beside it

import contract_fixtures as cf  # noqa: E402
import fake_cmux  # noqa: E402
from fixtures import write  # noqa: E402
from test_status import REPO, status  # noqa: E402
from test_view_model import snapshot  # noqa: E402

TOOLS = REPO / "template" / "System" / "tools"
sys.path.insert(0, str(TOOLS))
import view  # noqa: E402
import view_inbox  # noqa: E402

FROZEN = {
    "inbox": ("api", "count", "places", "text", "zones", "act", "button", "phrase", "said", "run"),
    "place": ("place", "kind", "folder", "count"),
    "run": ("state", "at"),
}
NOW = dt.datetime(2026, 11, 22, 9, 0, 0)
RUNS = (
    None,
    {"state": "done", "at": "2026-11-22T08:55:00", "say": "Nothing was filed."},
    {"state": "done", "at": "2026-11-22T08:55:00", "lines": {"Work": "2 filed", "Home": "1 needs you"}, "places": {"Home": {"needs": 1}}},
    {"state": "done", "at": "2026-11-22T08:55:00", "lines": {"Work": "2 filed"}, "tail": "All of it is filed.", "kept": ["Home"]},
    {"state": "failed", "at": "2026-11-22T08:55:00", "say": "The inbox could not be processed in the background."},
    {"state": "running", "at": "2026-11-22T08:58:00"},
    {"state": "done", "at": "2026-11-20T08:55:00", "say": "Too old."},
    {"state": "other", "at": "2026-11-22T08:55:00"},
)


def setUpModule():
    fake_cmux.start()


def tearDownModule():
    fake_cmux.stop()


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
        self.jobs = Path(self._tmp.name).resolve() / "jobs"
        self.jobs.mkdir()

    def run_is(self, data):
        path = self.root / "System" / "generated" / "status-inbox.json"
        if data is None:
            if path.exists():
                path.unlink()
        else:
            write(path, json.dumps(data))


class TestFields(Case):
    def test_the_module_names_the_fields_this_test_froze(self):
        self.assertEqual(FROZEN, view_inbox.FIELDS)

    def test_each_record_has_exactly_its_fields(self):
        self.run_is(RUNS[2])
        doc = view_inbox.document(self.root, NOW, self.jobs, running=True)
        self.assertEqual(set(FROZEN["inbox"]), set(doc))
        self.assertEqual(1, doc["api"])
        self.assertGreater(len(doc["places"]), 1)
        for p in doc["places"]:
            self.assertEqual(set(FROZEN["place"]), set(p))
        self.assertEqual(set(FROZEN["run"]), set(doc["run"]))
        self.assertEqual("process the inbox", doc["phrase"])
        self.assertEqual(sum(p["count"] for p in doc["places"]), doc["count"])

    def test_a_workspace_with_nothing_waiting_has_an_empty_row(self):
        for _, folder, _ in status.inboxes(self.root):
            for f in folder.glob("*"):
                f.unlink()
        doc = view_inbox.document(self.root, NOW, self.jobs)
        self.assertEqual((0, "", "none", "", ""), (doc["count"], doc["text"], doc["act"], doc["button"], doc["said"]))
        self.assertIsNone(doc["run"])

    def test_the_document_is_json_and_writing_nothing(self):
        self.run_is(RUNS[5])
        before = snapshot(self.root)
        doc = view_inbox.document(self.root, NOW, self.jobs, running=True)
        self.assertEqual(doc, json.loads(json.dumps(doc)))
        self.assertEqual(before, snapshot(self.root))


class TestAgreement(Case):
    def test_the_places_are_the_pages_places(self):
        old = status.inboxes(self.root)
        doc = view_inbox.document(self.root, NOW, self.jobs)
        self.assertEqual([(name, folder.relative_to(self.root).as_posix(), n) for name, folder, n in old],
                         [(p["place"], p["folder"], p["count"]) for p in doc["places"]])
        self.assertEqual(sum(n for _, _, n in old), doc["count"])

    def test_for_every_state_of_the_run_the_row_is_the_pages_row(self):
        n = 0
        for data in RUNS:
            for held in (True, False):
                self.run_is(data)
                old_state = None
                # the page's own reading, with the lock of the run given as the helper gives it
                from unittest import mock
                with mock.patch.object(status, "jobs_dir", lambda a=None: self.jobs):
                    if data and data.get("state") == "running":
                        with mock.patch.object(view_inbox, "lock_held", lambda f, held=held: held):
                            doc = view_inbox.document(self.root, NOW, self.jobs)
                        old_state = status.inbox_state(self.root, NOW, self.jobs) if held is None else None
                    else:
                        doc = view_inbox.document(self.root, NOW, self.jobs)
                        old_state = status.inbox_state(self.root, NOW, self.jobs)
                full = [name for name, _, c in status.inboxes(self.root) if c]
                if not (data and data.get("state") == "running"):
                    buttons, said = status.inbox_act(old_state, self.root, full)        # the row's buttons, as data (0.98.0, P7i)
                    self.assertEqual(said, doc["said"], data)
                    dos = [b["do"] for b in buttons]
                    kind = "wait" if "disabled" in dos else "start" if "act" in dos else "visible"
                    self.assertEqual(kind, doc["act"], data)
                    self.assertEqual(old_state["state"] if old_state else None, (doc["run"] or {}).get("state"), data)
                    self.assertIn({"start": "Process the Inbox", "wait": "Processing…", "visible": "Process it with my assistant"}[kind], [b["label"] for b in buttons])
                n += 1
        self.assertEqual(len(RUNS) * 2, n)

    def test_a_run_that_says_running_but_holds_no_lock_is_a_run_that_died(self):
        self.run_is(RUNS[5])
        doc = view_inbox.document(self.root, NOW, self.jobs, running=False)
        self.assertIsNone(doc["run"])
        self.assertEqual("start", doc["act"])
        doc = view_inbox.document(self.root, NOW, self.jobs, running=True)
        self.assertEqual(("wait", "Processing the inbox…"), (doc["act"], doc["said"]))

    def test_a_run_over_a_day_old_is_not_shown(self):
        self.run_is(RUNS[6])
        self.assertIsNone(view_inbox.document(self.root, NOW, self.jobs)["run"])

    def test_the_sentence_names_the_places_that_hold_files_and_no_other(self):
        self.run_is({"state": "done", "at": "2026-11-22T08:55:00", "lines": {"Work": "2 filed", "Elsewhere": "9 filed"}})
        doc = view_inbox.document(self.root, NOW, self.jobs)
        self.assertIn("Work: 2 filed", doc["said"])
        self.assertNotIn("Elsewhere", doc["said"])

    def test_the_sentence_and_the_page_say_the_same_for_the_inbox_runs_own_text(self):
        import inbox_run
        for data in RUNS[1:5]:
            self.assertEqual(inbox_run.sentence(data, {"Work"}), view_inbox.sentence(data, {"Work"}), data)
            self.assertEqual(inbox_run.sentence(data, None), view_inbox.sentence(data, None), data)

    def test_the_waiting_rows_text_is_the_pages(self):
        doc = view_inbox.document(self.root, NOW, self.jobs)
        waiting = sum(n for _, _, n in status.inboxes(self.root))
        self.assertEqual("%d item%s waiting in the inboxes" % (waiting, "" if waiting == 1 else "s"), doc["text"])
        self.assertEqual(", ".join(name for name, _, n in status.inboxes(self.root) if n), doc["zones"])


class TestWalls(Case):
    def test_an_inbox_that_leads_out_of_its_zone_and_a_zone_that_is_a_link_have_no_place(self):
        names = [p["place"] for p in view_inbox.document(self.root, NOW, self.jobs)["places"]]
        self.assertNotIn("Garden", names)          # its Inbox is a link to Home's
        self.assertNotIn("Linked", names)          # the zone is a link
        self.assertEqual(1, names.count("Home"))

    def test_each_places_count_is_its_own(self):
        doc = view_inbox.document(self.root, NOW, self.jobs)
        home = next(p for p in doc["places"] if p["place"] == "Home")
        self.assertEqual(2, home["count"])         # a.txt and b.eml: never .hidden, never another place's files


class TestLoading(unittest.TestCase):
    def test_view_reaches_the_reader_and_it_is_standard_library(self):
        self.assertEqual(FROZEN, view.inbox_reader().FIELDS)
        text = (TOOLS / "view_inbox.py").read_text(encoding="utf-8")
        imports = imports_of(text)
        self.assertEqual({"__future__", "datetime", "importlib", "os", "sys", "pathlib", "typing", "fcntl"}, imports)
        for bad in (".write_text(", ".write_bytes(", "subprocess", "os.system", "socket"):
            self.assertNotIn(bad, text, bad)


if __name__ == "__main__":
    unittest.main()
