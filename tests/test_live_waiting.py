"""*Waiting on you now* whole from the read helper (0.96.0, P6a): the `waiting` document's rows are the page's own.

    cd tests && python3 -m unittest test_live_waiting

The helper builds the rows with the page's code, in `status_rows.py` since 0.98.0 (`attention`, `needs_you`, `followup_entries`, `question_needs`),
and sends each as its data reads (`row_said`, P7i): it draws no HTML and reads none. The page's card is read here as the app of 0.96.0 read it
(v0.97.0's `live.read_need`, kept below for this comparison until the page goes). Held here, on a workspace that holds each kind of row the fixture can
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
import re
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from typing import List, Optional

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


# ---- the page's card, read as v0.97.0's helper read it (live.py:791-976 of v0.97.0), for the comparison with the page --------
class _El:
    __slots__ = ("tag", "attrs", "kids", "up")

    def __init__(self, tag, attrs, up):
        self.tag, self.attrs, self.kids, self.up = tag, dict(attrs), [], up

    def cls(self) -> List[str]:
        return (self.attrs.get("class") or "").split()

    def walk(self):
        for k in self.kids:
            if isinstance(k, _El):
                yield k
                yield from k.walk()

    def texts(self):
        for k in self.kids:
            if isinstance(k, _El):
                yield from k.texts()
            else:
                yield k

    def closest(self, test, stop=None):
        e = self
        while e is not None and e is not stop:
            if test(e):
                return e
            e = e.up
        return None


VOID = {"br", "hr", "img", "input", "meta", "link", "wbr", "source", "area", "col", "embed", "param", "track", "base"}


def parse_html(text: str) -> _El:
    """A small tree of an HTML fragment the page drew: enough to read it as the app's script reads the page's card."""
    from html.parser import HTMLParser
    root = _El("root", {}, None)

    class P(HTMLParser):
        cur = root

        def handle_starttag(self, tag, attrs):
            e = _El(tag, [(k, v if v is not None else "") for k, v in attrs], self.cur)
            self.cur.kids.append(e)
            if tag not in VOID:
                self.cur = e

        def handle_startendtag(self, tag, attrs):
            self.cur.kids.append(_El(tag, [(k, v if v is not None else "") for k, v in attrs], self.cur))

        def handle_endtag(self, tag):
            e = self.cur
            while e is not None and e.tag != tag:
                e = e.up
            if e is not None and e.up is not None:
                self.cur = e.up

        def handle_data(self, data):
            self.cur.kids.append(data)
    p = P(convert_charrefs=True)
    p.feed(text)
    p.close()
    return root


def said_text(e: Optional[_El]) -> str:
    """An element's words, as the app's reading of the page's card (`NeedsModel.extract`'s `t`) gives them."""
    if e is None:
        return ""
    s = " ".join(u for u in e.texts() if u.strip())
    s = re.sub(r"\s+", " ", s)
    s = re.sub(r" ([,.;:!?)\u201d]|['\u2019]s\b)", r"\1", s)
    s = re.sub(r"([(\u201c\u2018]) ", r"\1", s)
    return s.strip()


def _is_part(e: _El) -> bool:
    c = e.cls()
    return "wfu" in c or "wnote" in c or ("trow" in c and e.up is not None and e.up.closest(lambda x: "wlate" in x.cls()) is not None)


def _request(e: _El, row_kind: str) -> dict:
    """What a button of the card does, as the page's own script does it: a request for page_action.py, the app's Process the Inbox, a link,
    or the update's Try again (which has no verb of its own: Settings' update section)."""
    a = e.attrs
    if e.tag == "a":
        return dict({"nav": True, "href": a.get("href", "")}, **({"tz": a["data-tz-go"]} if a.get("data-tz-go") else {}))
    if row_kind == "inbox":
        return {"inbox": True}
    if "data-act" in a:
        try:
            req = json.loads(a["data-act"])
        except ValueError:
            return {}
        return {"req": req, "say": a.get("data-say", "")} if isinstance(req, dict) else {}
    if "data-commit" in a:
        try:
            files = json.loads(a.get("data-files") or "[]")
        except ValueError:
            files = []
        return {"req": {"verb": "commit-files", "zone": a["data-commit"], "files": files}, "say": "Committing\u2026"} if files else {}
    if "data-fu" in a:
        fu = e.closest(lambda x: "wfu" in x.cls())
        if fu is None:
            return {}
        verb = a["data-fu"]
        req = {"verb": verb, "zone": fu.attrs.get("data-z", ""), "file": fu.attrs.get("data-f", ""), "key": fu.attrs.get("data-k", "")}
        if verb == "todo-date":
            req["date"] = a.get("data-date", "")
        return {"req": req, "say": "Preparing the follow-up\u2026" if verb == "chase" else "Ticking it\u2026" if verb == "todo-done" else "Moving the day on\u2026"}
    if "data-try-update" in a:
        return {"settings": "about"}
    return {}


def read_need(r: _El, kind: str, group: str, zone: str, zones) -> dict:
    """One row of the card (a `.wneed`), as the app's reading of the page's card gives it (`NeedsModel.extract`), with what each button does."""
    def first(c):
        return next((e for e in r.walk() if c in e.cls()), None)

    def btns(scope):
        got = []
        for e in scope.walk():
            c = e.cls()
            if not ("act" in c or "alt" in c):
                continue
            if e.closest(lambda x: "webonly" in x.cls(), r.up) or e.closest(lambda x: "hidden" in x.attrs, r):
                continue
            own = e.closest(_is_part, r.up)
            if (scope is r and own is not None) or (scope is not r and own is not scope):
                continue
            got.append(dict({"label": said_text(e), "alt": "alt" in c}, **_request(e, kind)))
        return got

    def bare(p):
        words = []

        def keep(e):
            for k in e.kids:
                if isinstance(k, _El):
                    if k.tag == "button" or "act" in k.cls() or "alt" in k.cls():
                        continue
                    keep(k)
                elif k.strip():
                    words.append(k)
        keep(p)
        holder = _El("x", {}, None)
        holder.kids = words
        return said_text(holder)
    parts = [{"kind": "followup" if "wfu" in p.cls() else "note" if "wnote" in p.cls() else "line", "text": bare(p), "buttons": btns(p)}
             for p in r.walk() if _is_part(p)]
    ico = first("wico")
    return {"kind": kind, "group": group, "level": " ".join(x for x in (ico.cls() if ico else []) if x != "wico"),
            "text": said_text(first("wname")), "zone": said_text(first("wwhat")), "late": said_text(first("wfor")),
            "nz": zone if zone in zones else "", "parts": parts, "buttons": btns(r)}



def page_card(html: str):
    """The page's card as the app reads it: (lead, [(group, text, zone, late, level, [labels], [(kind, text, [labels])])]) for the rows shown."""
    root = parse_html(html)
    card = next(e for e in root.walk() if e.attrs.get("id") == "waiting-now")
    view = card.attrs.get("data-view")
    rows = []
    for g in (e for e in card.walk() if "wgroup" in e.cls()):
        for r in (e for e in g.walk() if "wneed" in e.cls()):
            if "hidden" in r.attrs and r.attrs.get("data-nz") != view:
                continue
            rows.append((g.attrs.get("data-g"), r))
    h2 = next(e for e in card.walk() if e.tag == "h2")
    return said_text(h2), view, rows


def as_line(n: dict):
    return (n["group"], n["text"], n["zone"], n["late"], n["level"], [b["label"] for b in n["buttons"]],
            [(p["kind"], p["text"], [b["label"] for b in p["buttons"]]) for p in n["parts"]])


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
        self.status = self.builder.sibling("garrick_live_status", lc.LIVE.parent / "status.py")       # the page, built here to compare with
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
        self.assertEqual(1, live.kept_result(self.reads, self.ws, NOW)["errors"])

    def test_the_helpers_rows_are_the_pages_own_card(self):
        doc = self.builder._waiting()
        self.assertIn("all", doc)
        lead, view, rows = page_card(self.page())
        self.assertEqual(view, doc["view"])
        page = [as_line(read_need(r, "", g, "", ())) for g, r in rows]
        shown = [n for n in doc["all"] if not n["nz"] or n["nz"] == doc["view"]]
        self.assertTrue(page, "the page's card has no row")
        self.assertEqual(page, [as_line(n) for n in shown])
        self.assertEqual(lead, doc["lead"])
        kinds = {n["kind"] for n in doc["all"]}
        for kind in ("job", "errors", "late", "followups", "question", "inbox"):
            self.assertIn(kind, kinds, "the fixture gives no %s row" % kind)
        self.assertEqual([], doc["left"])

    def test_each_row_is_what_the_helper_read_back_from_the_pages_own_row(self):
        # 0.98.0, P7i: the rows are sent as their data reads (status_rows.row_said). Each equals, whole (words, parts, buttons and each button's
        # request), what v0.97.0's helper read back from the page's own need_row for the same row: the data path changes nothing the app gets.
        st, ws, today = self.status, self.ws, NOW.date()
        link, model = st.Links(ws), st.view_model(ws, today=today)
        attn, detail, _, _ = self.builder.trouble(st, NOW, live.kept_result(st, ws, NOW), model, link)
        lists = st.todo_lists(ws, link, today, model)
        needs = st.needs_you(attn, lists, today, detail, True, st.followup_entries(ws, lists, link, today)) + st.question_needs(ws, today, model)
        zones = tuple(st.threads(ws, model))
        old = []
        for n in needs:
            r = next(e for e in parse_html(st.need_row(n)).walk() if "wneed" in e.cls())
            old.append(read_need(r, n.get("kind", ""), "broken" if n.get("group") == "broken" else "todo", n.get("zone") or "", zones))
        self.assertTrue(len(old) >= 6, old)
        self.assertEqual(old, self.builder._waiting()["all"])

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



def page_badges(html: str) -> dict:
    """Each tab's badge as the page's tabsTell says it to the app: the number shown, its words, critical or not; "" for none or a hidden one."""
    root = parse_html(html)
    row = next(e for e in root.walk() if "tabs" in e.cls() and e.attrs.get("role") == "tablist")
    out = {}
    for b in (e for e in row.walk() if e.tag == "button" and e.attrs.get("data-tab")):
        n = next((e for e in b.walk() if e.tag == "span" and "n" in e.cls()), None)
        shown = n is not None and "hidden" not in n.attrs
        out[b.attrs["data-tab"]] = {"b": said_text(n).strip() if shown else "", "w": (n.attrs.get("aria-label") or "") if shown else "",
                                    "c": bool(n is not None and shown and "crit" in n.cls())}
    return out


class Badges(Seeded):
    """P6b: the `tabs` document carries each tab's badge, counted as the page counts it, so the app reads no page for them."""

    test_the_helpers_rows_are_the_pages_own_card = test_each_button_carries_the_pages_own_request = None     # Seeded's own, run once there
    test_each_row_is_what_the_helper_read_back_from_the_pages_own_row = None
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
        saved = self.reads.attention
        try:
            self.reads.attention = None
            doc = self.builder._tabs()
        finally:
            self.reads.attention = saved
        self.assertTrue(all("b" not in t for t in doc["tabs"]), doc["tabs"])


if __name__ == "__main__":
    unittest.main()
