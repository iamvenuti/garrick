"""*Waiting on you now* whole from the read helper (0.96.0, P6a): the `waiting` document's rows, built with no page.

    cd tests && python3 -m unittest test_live_waiting

The helper builds the rows with the readers in `status_rows.py` since 0.98.0 (`attention`, `needs_you`, `followup_entries`, `question_needs`),
and sends each as its data reads (`row_said`, P7i): it draws no HTML and reads none. No page is built since 0.98.0, so nothing here compares
with one: the rules of the rows are held on the readers (test_status_readers' KeptFacts, test_needs_you_rows). Held here, on a workspace that
holds each kind of row the fixture can give (a failed job, the check's errors from its kept result, late actions, follow-ups, questions and an
unattended run's question, the inboxes):

    requests    each button that writes carries a request with its verb and zone (an answer, a follow-up's tick or date, a commit), and
                the inboxes' row is one row whose main button is the app's Process the Inbox (the 0.95.0 review's L4)
    broken      a failed job and the check's errors are rows of the Broken group; a kept result named by another path to the folder is read
    one pass    what needs attention is built once in a pass for `waiting` and `tabs`, and again at each call outside one
    fault       readers the helper cannot use give no `all` and no badges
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

import fake_cmux  # noqa: E402
import live_case as lc  # noqa: E402

sys.path.insert(0, str(lc.LIVE.parent))
import live  # noqa: E402


def setUpModule():
    fake_cmux.start()          # the page asks cmux which sessions are open: it gets a fake, never an installed one


def tearDownModule():
    fake_cmux.stop()

NOW = dt.datetime(2026, 11, 22, 9, 0)


class Seeded(unittest.TestCase):
    def setUp(self):
        self.drop_readers()      # the readers keep the core's readers of the first workspace they read: one per test
        for key in [k for k in sys.modules if k.startswith("garrick_view")]:
            sys.modules.pop(key, None)                      # and the core's readers, which another module's workspace, gone now, may have left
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
        self.reads = self.builder.reads()                                                              # what the helper builds the rows with

    @staticmethod
    def drop_readers() -> None:
        sys.modules.pop("garrick_live_status", None)
        for key in [k for k in sys.modules if k.startswith("garrick_beside_")]:
            sys.modules.pop(key, None)

    @staticmethod
    def forget(tmp: str) -> None:
        """Every module loaded from this test's workspace goes with it, and the page's code and the readers with them."""
        Seeded.drop_readers()
        for key, mod in list(sys.modules.items()):
            where = getattr(mod, "__file__", None) or ""
            if where and os.path.realpath(where).startswith(tmp):
                sys.modules.pop(key, None)

    def test_a_kept_result_named_by_another_path_to_the_same_folder_is_read(self):
        # The page names the workspace as its build was given it (here by a link to it); the helper given the folder itself reads the result,
        # and never says there is no check result yet.
        link = Path(self._tmp.name) / "by-a-link"
        link.symlink_to(self.ws, target_is_directory=True)
        store = self.ws / "System" / "generated" / "status.check.json"
        data = json.loads(store.read_text(encoding="utf-8"))
        store.write_text(json.dumps(dict(data, workspace=str(link))), encoding="utf-8")
        texts = [n["text"] for n in self.builder._waiting()["all"]]
        self.assertNotIn("No check result yet", texts)
        self.assertTrue(any(t.startswith("The check found 1 error") for t in texts), texts)
        self.assertEqual(1, live.kept_result(self.reads, self.ws, NOW)["errors"])


    def test_what_needs_attention_is_built_once_in_a_pass_for_waiting_and_tabs(self):
        # L8 (0.97.0): one build pass builds `waiting` and `tabs`; the page's `attention` runs once for both, and again in the next pass.
        calls = []
        real = self.reads.attention
        def counted(*a, **k):
            calls.append(1)
            return real(*a, **k)
        self.reads.attention = counted
        self.addCleanup(setattr, self.reads, "attention", real)
        self.builder.passes = 1
        first = (self.builder.build("waiting"), self.builder.build("tabs"))
        self.assertEqual(1, len(calls), "attention was built %d times in one pass" % len(calls))
        self.builder.passes = 2
        again = (self.builder.build("waiting"), self.builder.build("tabs"))
        self.assertEqual(2, len(calls), "the next pass did not build it again")
        self.assertEqual(first, again)

    def test_outside_a_pass_what_needs_attention_is_built_at_each_call(self):
        calls = []
        real = self.reads.attention
        self.reads.attention = lambda *a, **k: (calls.append(1), real(*a, **k))[1]
        self.addCleanup(setattr, self.reads, "attention", real)
        self.builder.build("waiting")
        self.builder.build("waiting")
        self.assertEqual(2, len(calls))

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
        status = self.reads
        saved = status.attention
        try:
            del status.attention
            doc = self.builder._waiting()
        finally:
            status.attention = saved
        self.assertNotIn("all", doc)
        self.assertTrue(doc["left"])


class Badges(Seeded):
    """P6b: the `tabs` document carries each tab's badge, counted as the page counts it, so the app reads no page for them."""

    test_each_button_carries_the_pages_own_request = None     # Seeded's own, run once there
    test_a_failed_job_and_the_checks_errors_are_broken = test_a_page_code_the_helper_cannot_use_leaves_the_rows_to_the_page = None
    test_a_kept_result_named_by_another_path_to_the_same_folder_is_read = None
    test_what_needs_attention_is_built_once_in_a_pass_for_waiting_and_tabs = test_outside_a_pass_what_needs_attention_is_built_at_each_call = None


    def test_badges_the_helper_cannot_read_are_left_to_the_page(self):
        saved = self.reads.attention
        try:
            self.reads.attention = None
            doc = self.builder._tabs()
        finally:
            self.reads.attention = saved
        self.assertTrue(all("b" not in t for t in doc["tabs"]), doc["tabs"])

    def test_the_home_servers_row_marks_no_other_tab(self):
        """D1 (#931): the row stands on the Overview with its own words. With no question in Context the Status tab counts the Checks card's
        troubles, and that card shows none for it: a badge there would lead to nothing."""
        words = "No sign of the home server since Fri 20 Nov at 09:00"
        status = self.reads
        had = status.attention.__globals__["server_said"]
        self.addCleanup(status.attention.__globals__.__setitem__, "server_said", had)
        status.attention.__globals__["server_said"] = lambda ws, now: words
        attn, detail = status.attention(self.ws, NOW, None, [], None, [], [], status.Links(self.ws))
        self.assertIn(words, [t for _, t, _ in attn])
        self.builder.trouble = lambda *a: (attn, detail, [], None)
        self.assertNotIn("status", self.builder.badges(status, NOW, None, None, None, [], False))


if __name__ == "__main__":
    unittest.main()
