"""What waits on the user now, held as a contract (`System/tools/view_waiting.py`, 0.90.0, L1).

    cd tests && python3 -m unittest test_contract_waiting

    fields      each record has exactly the fields written below; one added or removed fails
    agreement   for every mix of waiting sessions, the reader's rows are the page's own rows (`status.waiting_row()`): the name, what
                it waits for, how long, and whether the row can be brought forward; the lead sentence is `status.lead_said()`
    left        what the page still reads for itself is named, so a caller knows the list is not whole
    reads only  building the document reads nothing and writes nothing, and it is JSON
"""
from __future__ import annotations

import datetime as dt
import html as htmllib
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

sys.dont_write_bytecode = True

import fake_cmux  # noqa: E402
from test_status import REPO, status  # noqa: E402

TOOLS = REPO / "template" / "System" / "tools"
sys.path.insert(0, str(TOOLS))
import view  # noqa: E402
import view_waiting  # noqa: E402

FROZEN = {
    "waiting": ("api", "rows", "needs", "left", "lead", "count"),
    "row": ("id", "name", "what", "since", "waited", "where", "go", "place"),
    "need": ("kind", "level", "group", "zone", "text", "late", "act", "button"),
}
NOW = dt.datetime(2026, 11, 22, 9, 0, 0, tzinfo=dt.timezone.utc)


def setUpModule():
    fake_cmux.start()


def tearDownModule():
    fake_cmux.stop()


def sessions():
    """Waiting sessions of every shape the app's watch gives: a cmux tab, the desktop app, a terminal, a Codex session, no thread, no
    folder, no question, a start that does not read, and one that is not waiting."""
    return [
        {"id": "s1", "state": "waiting", "thread": "Pricing", "folder": "/w/Zones/Work/Acme/Threads/Pricing", "where": "cmux", "agent": "claude",
         "since": "2026-11-22T08:57:00Z", "waiting_for": "an approval"},
        {"id": "s2", "state": "waiting", "thread": "", "folder": "/w/Zones/Home/Cedar", "where": "desktop", "agent": "claude",
         "since": "2026-11-22T07:00:00Z", "waiting_for": "an answer"},
        {"id": "s3", "state": "waiting", "thread": "Fence", "folder": "/w/Zones/Home/Cedar/Threads/Fence", "where": "terminal", "agent": "codex",
         "since": "2026-11-20T09:00:00Z"},
        {"id": "s4", "state": "waiting", "folder": "", "where": "cmux", "since": "not a day"},
        {"id": "s5", "state": "working", "thread": "Busy", "folder": "/w/x", "where": "cmux", "since": "2026-11-22T08:00:00Z"},
        {"id": "s6", "state": "waiting", "thread": "Old", "folder": "/w/y", "where": "desktop", "agent": "claude", "since": "2026-11-01T08:00:00Z",
         "waiting_for": "a choice"},
    ]


class TestFields(unittest.TestCase):
    def test_the_module_names_the_fields_this_test_froze(self):
        self.assertEqual(FROZEN, view_waiting.FIELDS)

    def test_each_record_has_exactly_its_fields(self):
        inbox = {"count": 3, "zones": "Work, Meetings", "text": "3 items waiting in the inboxes", "said": "Work: 2 filed", "act": "start",
                 "button": "Process the Inbox"}
        doc = view_waiting.document(sessions(), NOW, inbox)
        self.assertEqual(set(FROZEN["waiting"]), set(doc))
        self.assertEqual(1, doc["api"])
        self.assertEqual(5, len(doc["rows"]))
        for r in doc["rows"]:
            self.assertEqual(set(FROZEN["row"]), set(r))
        self.assertEqual(1, len(doc["needs"]))
        self.assertEqual(set(FROZEN["need"]), set(doc["needs"][0]))
        self.assertEqual(6, doc["count"])
        self.assertEqual("Six things need you.", doc["lead"])

    def test_nothing_waiting_is_said_so_and_with_no_inbox_there_is_no_need(self):
        doc = view_waiting.document([], NOW, None)
        self.assertEqual(("Nothing needs you right now.", 0, [], []), (doc["lead"], doc["count"], doc["rows"], doc["needs"]))
        self.assertEqual(doc, view_waiting.document(None, NOW, {"count": 0}))

    def test_the_document_is_json_and_what_the_page_still_reads_is_named(self):
        doc = view_waiting.document(sessions(), NOW, None)
        self.assertEqual(doc, json.loads(json.dumps(doc)))
        self.assertEqual(["jobs", "check", "late actions", "follow-ups", "questions", "repositories", "release", "drift"], doc["left"])


class TestBadInput(unittest.TestCase):
    def test_a_row_with_a_field_that_is_not_text_is_dropped_and_the_rest_is_built(self):
        now = dt.datetime(2026, 11, 22, 10)
        rows = [{"id": 1, "state": "waiting", "folder": 7}, {"id": 2, "state": "waiting", "thread": ["x"]},
                {"id": 3, "state": "waiting", "since": "2026-11-22T08:00:00Z"}]
        doc = view_waiting.document(rows, now)
        self.assertEqual(["3"], [r["id"] for r in doc["rows"]])
        self.assertEqual(1, doc["count"])

    def test_the_clock_given_is_used_with_or_without_a_zone(self):
        row = {"id": 1, "state": "waiting", "since": "2026-11-22T08:00:00Z"}
        local = dt.datetime(2026, 11, 22, 8, 30, tzinfo=dt.timezone.utc).astimezone().replace(tzinfo=None)
        self.assertEqual("30 min", view_waiting.document([row], local)["rows"][0]["waited"])
        self.assertEqual("30 min", view_waiting.document([row], dt.datetime(2026, 11, 22, 8, 30, tzinfo=dt.timezone.utc))["rows"][0]["waited"])


class TestAgreement(unittest.TestCase):
    def test_each_row_is_the_pages_row(self):
        doc = view_waiting.document(sessions(), NOW, None)
        waiting = [r for r in sessions() if r["state"] == "waiting"]
        self.assertEqual(sorted(r["id"] for r in waiting), sorted(r["id"] for r in doc["rows"]))
        by = {r["id"]: r for r in doc["rows"]}
        for raw in waiting:
            html = status.waiting_row(raw, NOW)
            text = htmllib.unescape(re.sub(r"<[^>]+>", "\u0001", html))
            r = by[raw["id"]]
            self.assertIn('data-id="%s"' % raw["id"], html)
            self.assertEqual(r["name"], re.search(r'class="wname">([^<]*)<', htmllib.unescape(html)).group(1))
            self.assertEqual(r["what"], re.search(r'class="wwhat">([^<]*)<', htmllib.unescape(html)).group(1))
            self.assertEqual(r["waited"], re.search(r'class="wfor"[^>]*>([^<]*)<', htmllib.unescape(html)).group(1))
            self.assertEqual("data-wgo=" in html, r["go"], raw["id"])
            if not r["go"]:
                self.assertEqual(r["place"], re.search(r'class="wwhere">([^<]*)<', htmllib.unescape(html)).group(1))
            self.assertTrue(text)

    def test_the_order_is_oldest_first_and_the_lead_is_the_pages_sentence(self):
        doc = view_waiting.document(sessions(), NOW, None)
        self.assertEqual(["s6", "s3", "s2", "s1", "s4"], [r["id"] for r in doc["rows"]])      # a start that does not read sorts as the page sorts it
        for n in range(0, 14):
            self.assertEqual(status.lead_said(n), view_waiting.lead_said(n), n)

    def test_how_long_is_the_pages_how_long(self):
        for since in ("2026-11-22T08:59:30Z", "2026-11-22T08:30:00Z", "2026-11-22T07:00:00Z", "2026-11-20T09:00:00Z", "2026-11-01T08:00:00Z", "no", None):
            self.assertEqual(status.waited(since, NOW), view_waiting.waited(since, NOW), since)

    def test_a_row_never_carries_the_questions_text(self):
        raw = dict(sessions()[0], question="Delete everything?")
        self.assertNotIn("Delete", json.dumps(view_waiting.document([raw], NOW, None)))


class TestLoading(unittest.TestCase):
    def test_view_reaches_the_reader_and_it_is_standard_library(self):
        self.assertEqual(FROZEN, view.waiting_reader().FIELDS)
        text = (TOOLS / "view_waiting.py").read_text(encoding="utf-8")
        import ast
        imports = {a.name.split(".")[0] for n in ast.walk(ast.parse(text)) if isinstance(n, ast.Import) for a in n.names} | \
                  {(n.module or "").split(".")[0] for n in ast.walk(ast.parse(text)) if isinstance(n, ast.ImportFrom)}
        self.assertEqual({"__future__", "datetime", "sys", "pathlib", "typing"}, imports)
        for bad in (".write_text(", "open(", "subprocess", "os.system", "socket"):
            self.assertNotIn(bad, text, bad)


if __name__ == "__main__":
    unittest.main()
