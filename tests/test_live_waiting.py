"""*Waiting on you now* whole from the read helper (0.96.0, P6a): the `waiting` document's rows are the page's own.

    cd tests && python3 -m unittest test_live_waiting

The helper builds the rows with the page's code (`status.attention`, `needs_you`, `followup_entries`, `question_needs`), draws each with the
page's `need_row` and reads it back as the app reads the page's card. Held here, on a workspace that holds each kind of row the fixture can
give (a failed job, the check's errors from its kept result, late actions, follow-ups, questions and an unattended run's question, the inboxes):

    same        the rows the helper sends, in the zone the page shows first, are the rows of the page's own card built for the same workspace and
                clock: their group, words, zone, how late, level, parts and buttons
    requests    each button that writes carries the request the page's own button sends (an answer, a follow-up's tick or date, a commit), and
                the inboxes' row is one row whose main button is the app's Process the Inbox (the 0.95.0 review's L4)
    nothing left the document leaves nothing to the page (`left` is empty) and its lead counts what it shows
    fault       a page code the helper cannot use gives no `all`: the app then reads the page's card, as in 0.95.0
"""
from __future__ import annotations

import datetime as dt
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.dont_write_bytecode = True

import live_case as lc  # noqa: E402

sys.path.insert(0, str(lc.LIVE.parent))
import live  # noqa: E402

NOW = dt.datetime(2026, 11, 22, 9, 0)


def page_card(html: str):
    """The page's card as the app reads it: (lead, [(group, text, zone, late, level, [labels], [(kind, text, [labels])])]) for the rows shown."""
    root = live.parse_html(html)
    card = next(e for e in root.walk() if e.attrs.get("id") == "waiting-now")
    view = card.attrs.get("data-view")
    rows = []
    for g in (e for e in card.walk() if "wgroup" in e.cls()):
        for r in (e for e in g.walk() if "wneed" in e.cls()):
            if "hidden" in r.attrs and r.attrs.get("data-nz") != view:
                continue
            rows.append((g.attrs.get("data-g"), r))
    h2 = next(e for e in card.walk() if e.tag == "h2")
    return live.said_text(h2), view, rows


def as_line(n: dict):
    return (n["group"], n["text"], n["zone"], n["late"], n["level"], [b["label"] for b in n["buttons"]],
            [(p["kind"], p["text"], [b["label"] for b in p["buttons"]]) for p in n["parts"]])


class Seeded(unittest.TestCase):
    def setUp(self):
        sys.modules.pop("garrick_live_status", None)       # the page's code keeps the readers of the first workspace it read: one per test
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.forget, os.path.realpath(self._tmp.name))
        self.addCleanup(self._tmp.cleanup)
        self.ws, self.home, self.jobs = lc.workspace(Path(self._tmp.name))
        stamp = NOW.strftime("%Y-%m-%d %H:%M:%S")
        (self.jobs / "gr-brief.heartbeat.json").write_text(json.dumps({"job": "gr-brief", "exit": 1, "finished": stamp}), encoding="utf-8")
        gen = self.ws / "System" / "generated"
        gen.mkdir(parents=True, exist_ok=True)
        finding = {"severity": "error", "path": "Zones/Work/Todo.md", "message": "A broken link", "rule": "links"}
        (gen / "status.check.json").write_text(json.dumps({"workspace": str(self.ws), "at": time.mktime(NOW.timetuple()) - 600,
                                                           "result": {"errors": 1, "warnings": 0, "findings": [finding]}}), encoding="utf-8")
        self.builder = live.Builder(self.ws, self.jobs, live.Readers(self.ws), live.Inputs(), live.Clock(NOW.isoformat()))
        self.status = self.builder.sibling("garrick_live_status", lc.LIVE.parent / "status.py")

    @staticmethod
    def forget(tmp: str) -> None:
        """Every module loaded from this test's workspace goes with it, and the page's code with them."""
        sys.modules.pop("garrick_live_status", None)
        for key, mod in list(sys.modules.items()):
            where = getattr(mod, "__file__", None) or ""
            if where and os.path.realpath(where).startswith(tmp):
                sys.modules.pop(key, None)

    def page(self) -> str:
        return self.status.build(self.ws, now=NOW, folder=self.jobs, page_at=self.ws / "System" / "generated" / "status.html", reuse_check=1)

    def test_the_helpers_rows_are_the_pages_own_card(self):
        doc = self.builder._waiting()
        self.assertIn("all", doc)
        lead, view, rows = page_card(self.page())
        self.assertEqual(view, doc["view"])
        page = [as_line(live.read_need(r, "", g, "", ())) for g, r in rows]
        shown = [n for n in doc["all"] if not n["nz"] or n["nz"] == doc["view"]]
        self.assertTrue(page, "the page's card has no row")
        self.assertEqual(page, [as_line(n) for n in shown])
        self.assertEqual(lead, doc["lead"])
        kinds = {n["kind"] for n in doc["all"]}
        for kind in ("job", "errors", "late", "followups", "question", "inbox"):
            self.assertIn(kind, kinds, "the fixture gives no %s row" % kind)
        self.assertEqual([], doc["left"])

    def test_each_button_carries_the_pages_own_request(self):
        doc = self.builder._waiting()
        inbox = [n for n in doc["all"] if n["kind"] == "inbox"]
        self.assertEqual(1, len(inbox), "the inboxes' row is there once (L4)")
        self.assertTrue(inbox[0]["buttons"][0].get("inbox"), inbox[0]["buttons"][0])
        verbs = set()
        for n in doc["all"]:
            for b in n["buttons"] + [b for p in n["parts"] for b in p["buttons"]]:
                if "req" in b:
                    verbs.add(b["req"]["verb"])
                    self.assertTrue(set(b["req"]) >= {"verb", "zone"}, b)
                elif not (b.get("nav") or b.get("inbox") or b.get("settings")):
                    self.fail("a button that does nothing: %r in %r" % (b, n["text"]))
        self.assertTrue({"answer", "later", "intake-answer", "todo-done", "todo-date", "chase"} <= verbs, verbs)
        tick = next(b for n in doc["all"] if n["kind"] == "followups" for p in n["parts"] for b in p["buttons"] if b.get("req", {}).get("verb") == "todo-done")
        self.assertEqual({"verb", "zone", "file", "key"}, set(tick["req"]))

    def test_a_failed_job_and_the_checks_errors_are_broken(self):
        doc = self.builder._waiting()
        broken = [n["kind"] for n in doc["all"] if n["group"] == "broken"]
        self.assertIn("job", broken)
        self.assertIn("errors", broken)

    def test_a_page_code_the_helper_cannot_use_leaves_the_rows_to_the_page(self):
        status = self.status
        saved = status.attention
        try:
            del status.attention
            doc = self.builder._waiting()
        finally:
            status.attention = saved
        self.assertNotIn("all", doc)
        self.assertTrue(doc["left"])



if __name__ == "__main__":
    unittest.main()
