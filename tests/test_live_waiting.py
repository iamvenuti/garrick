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
    badges      (P6b) the `tabs` document's badge on each tab is the page's own: its number, its words, critical or not; one the helper cannot
                read is not said, and the app keeps the page's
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
        self.assertEqual(1, live.kept_result(self.status, self.ws, NOW)["errors"])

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

    def test_what_needs_attention_is_built_once_in_a_pass_for_waiting_and_tabs(self):
        # L8 (0.97.0): one build pass builds `waiting` and `tabs`; the page's `attention` runs once for both, and again in the next pass.
        calls = []
        real = self.status.attention
        def counted(*a, **k):
            calls.append(1)
            return real(*a, **k)
        self.status.attention = counted
        self.addCleanup(setattr, self.status, "attention", real)
        self.builder.passes = 1
        first = (self.builder.build("waiting"), self.builder.build("tabs"))
        self.assertEqual(1, len(calls), "attention was built %d times in one pass" % len(calls))
        self.builder.passes = 2
        again = (self.builder.build("waiting"), self.builder.build("tabs"))
        self.assertEqual(2, len(calls), "the next pass did not build it again")
        self.assertEqual(first, again)

    def test_outside_a_pass_what_needs_attention_is_built_at_each_call(self):
        calls = []
        real = self.status.attention
        self.status.attention = lambda *a, **k: (calls.append(1), real(*a, **k))[1]
        self.addCleanup(setattr, self.status, "attention", real)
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
        status = self.status
        saved = status.attention
        try:
            del status.attention
            doc = self.builder._waiting()
        finally:
            status.attention = saved
        self.assertNotIn("all", doc)
        self.assertTrue(doc["left"])



def page_badges(html: str) -> dict:
    """Each tab's badge as the page's tabsTell says it to the app: the number shown, its words, critical or not; "" for none or a hidden one."""
    root = live.parse_html(html)
    row = next(e for e in root.walk() if "tabs" in e.cls() and e.attrs.get("role") == "tablist")
    out = {}
    for b in (e for e in row.walk() if e.tag == "button" and e.attrs.get("data-tab")):
        n = next((e for e in b.walk() if e.tag == "span" and "n" in e.cls()), None)
        shown = n is not None and "hidden" not in n.attrs
        out[b.attrs["data-tab"]] = {"b": live.said_text(n).strip() if shown else "", "w": (n.attrs.get("aria-label") or "") if shown else "",
                                    "c": bool(n is not None and shown and "crit" in n.cls())}
    return out


class Badges(Seeded):
    """P6b: the `tabs` document carries each tab's badge, counted as the page counts it, so the app reads no page for them."""

    test_the_helpers_rows_are_the_pages_own_card = test_each_button_carries_the_pages_own_request = None     # Seeded's own, run once there
    test_a_failed_job_and_the_checks_errors_are_broken = test_a_page_code_the_helper_cannot_use_leaves_the_rows_to_the_page = None

    def test_each_tabs_badge_is_the_pages_own(self):
        doc = self.builder._tabs()
        page = page_badges(self.page())
        self.assertEqual([t["t"] for t in doc["tabs"]], list(page))
        helper = {t["t"]: {k: t[k] for k in ("b", "w", "c")} for t in doc["tabs"]}
        self.assertEqual(page, helper)
        self.assertTrue(helper["status"]["b"] and helper["status"]["c"], helper)      # the failed job is critical, and counted on Status
        self.assertTrue(helper["todo"]["b"], helper)                                    # Work's late actions

    def test_badges_the_helper_cannot_read_are_left_to_the_page(self):
        saved = self.status.attention
        try:
            self.status.attention = None
            doc = self.builder._tabs()
        finally:
            self.status.attention = saved
        self.assertTrue(all("b" not in t for t in doc["tabs"]), doc["tabs"])


if __name__ == "__main__":
    unittest.main()
