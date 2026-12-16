"""The helper's `tabs` document (0.95.0, P1), held against the page's own tab row and its + dialog.

    cd tests && python3 -m unittest test_live_tabs

The app turns its tab row on from this document, so it needs no page: the tabs, their order and words, the places a new Todo line
can go in each zone, and whether this machine keeps an outbox must be what the page would say. The page is built for the same
workspace, and its `.tabs` row and its `#tadd` trees are read back from the markup. Nothing here reads this Mac: the home and the
jobs folder are temporary ones.
"""
from __future__ import annotations

import datetime as dt
import html as htmllib
import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True

import fake_cmux  # noqa: E402
import live_case  # noqa: E402
from test_status import status  # noqa: E402


def setUpModule():
    fake_cmux.start()          # the page asks cmux which sessions are open: it gets a fake, never an installed one


def tearDownModule():
    fake_cmux.stop()


def page_tabs(page: str):
    row = page[page.index('<div class="tabs" role="tablist">'):]
    row = row[:row.index("</div>")]
    out = []
    for m in re.finditer(r'<button type="button" role="tab" data-tab="([a-z]+)">(.*?)</button>', row):
        words = htmllib.unescape(re.sub(r"<span.*?</span>", "", m.group(2))).strip()
        out.append({"t": m.group(1), "l": words})
    return out


def page_add(page: str):
    trees = page[page.index('<div class="ttrees">'):]
    trees = trees[:trees.index('<div class="tlab">')]
    out = {}
    for chunk in trees.split('<div class="ttree" data-zone="')[1:]:
        zone = htmllib.unescape(chunk[:chunk.index('"')])
        values = [htmllib.unescape(v) for v in re.findall(r'<input type="radio" name="[^"]*" value="([^"]*)"', chunk)]
        out[zone] = [v for v in values if v != "-"]
    return out


class TabsDocument(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.ws, self.home, self.jobs = live_case.workspace(Path(self.tmp.name))

    def tabs(self, helper_env=None):
        h = live_case.Helper(self.ws, self.home, self.jobs, **(helper_env or {}))
        self.addCleanup(h.stop)
        h.get(pred=lambda m: m["type"] == "hello")
        h.send({"type": "inputs", "draws": ["menu", "todo", "tabs"]})
        return h.doc("tabs", timeout=60)["body"]

    def page(self):
        now = dt.datetime.fromisoformat(live_case.NOW)
        status._NURTURE.pop(self.ws, None)
        with mock.patch.dict(os.environ, {"HOME": str(self.home)}):         # this machine's role is read from the fake home, never this Mac's
            return status.build(self.ws, now=now, folder=self.jobs, page_at=self.ws / "System" / "generated" / "status.html",
                                reuse_check=float("inf"), launchers=("finder",))

    def test_the_tabs_document_is_the_pages_own_row_and_add_places(self):
        body = self.tabs()
        page = self.page()
        self.assertEqual(body["api"], 1)
        self.assertEqual([{k: t[k] for k in ("t", "l")} for t in body["tabs"]], page_tabs(page))      # each tab's badge is held in test_live_waiting (P6b)
        self.assertTrue(all({"b", "w", "c"} <= set(t) for t in body["tabs"]), body["tabs"])
        self.assertIn("todo", [t["t"] for t in body["tabs"]])
        add = page_add(page)
        self.assertTrue(add, "the page drew no + dialog to compare with")
        self.assertEqual(body["add"], add)
        self.assertTrue(any("/" in v for vs in body["add"].values() for v in vs), body["add"])     # a thread under its project, as the dialog has it
        self.assertIs(body["outbox"], False)
        self.assertNotIn('data-outbox-role="1"', page)
        self.assertEqual("", body["role"])                    # solo: the head says no role
        menu = json.loads(htmllib.unescape(re.search(r'<script type="application/json" id="menu-data">(.*?)</script>', page, re.S).group(1)))
        self.assertEqual(menu.get("questions"), body["questions"])          # P2: the menu's Context counts, as the page gives them

    def test_a_machine_with_an_outbox_says_so(self):
        cfg = self.home / ".config" / "garrick"
        cfg.mkdir(parents=True)
        (cfg / "machine.json").write_text(json.dumps({"role": "roaming", "name": "Birch laptop", "server": "birch-server"}), encoding="utf-8")
        body = self.tabs()
        self.assertIs(body["outbox"], True)
        page = self.page()
        self.assertIn('data-outbox-role="1"', page)
        self.assertEqual("Roaming · Birch laptop", body["role"])
        self.assertIn(">Roaming · Birch laptop<", page)          # the page's header says the same words

    def test_an_app_that_does_not_name_it_never_gets_it(self):
        h = live_case.Helper(self.ws, self.home, self.jobs)
        self.addCleanup(h.stop)
        h.first_docs()
        h.send({"type": "reread"})
        h.doc("todo", timeout=30)
        h.send({"type": "inputs", "draws": ["menu", "todo"]})
        h.send({"type": "reread", "documents": ["menu"]})
        h.doc("menu", timeout=30)
        self.assertNotIn("tabs", [m.get("name") for m in h.messages if m.get("type") == "doc"])


class AnOutboxMachinesTodo(unittest.TestCase):
    """P6d: on a machine that keeps an outbox the `todo` document carries what the page's Todo tab adds: each line's tick waiting for the
    server and the requests the server held, as the page's own reads give them, and says it read them (`outboxRead`)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.ws, self.home, self.jobs = live_case.workspace(Path(self.tmp.name))
        cfg = self.home / ".config" / "garrick"
        cfg.mkdir(parents=True)
        (cfg / "machine.json").write_text(json.dumps({"role": "roaming", "name": "Birch laptop", "server": "birch-server"}), encoding="utf-8")

    def todo(self):
        h = live_case.Helper(self.ws, self.home, self.jobs)
        self.addCleanup(h.stop)
        h.get(pred=lambda m: m["type"] == "hello")
        h.send({"type": "inputs", "draws": ["menu", "todo"]})
        return h.doc("todo", timeout=60)["body"]

    def test_the_held_and_waiting_requests_are_the_pages_own(self):
        first = self.todo()
        self.assertIs(first["outboxRead"], True)
        zone = first["zones"][0]
        row = next(r for g in zone["groups"] for r in g["rows"])
        box = self.ws / "Zones" / zone["zone"] / "Inbox" / ".outbox"
        box.mkdir(parents=True, exist_ok=True)
        (box / "0a1b2c3d4e5f6a7b.json").write_text(json.dumps({"id": "0a1b2c3d4e5f6a7b", "made": "2026-11-22T08:00:00",
                                                               "request": {"verb": "todo-done", "zone": zone["zone"], "key": row["key"]}}), encoding="utf-8")
        (box / "1a1b2c3d4e5f6a7b.held.json").write_text(json.dumps({"id": "1a1b2c3d4e5f6a7b", "made": "2026-11-22T08:01:00", "machine": "Birch laptop",
                                                                    "line": "- [ ] Send the Birch & Co quote", "held": "the line is not as it was",
                                                                    "request": {"verb": "todo-done", "zone": zone["zone"], "key": "gone"}}), encoding="utf-8")
        doc = self.todo()
        z = next(x for x in doc["zones"] if x["zone"] == zone["zone"])
        mine = {r["key"]: r["waits"] for g in z["groups"] for r in g["rows"]}
        self.assertEqual("todo-done", mine[row["key"]])
        with mock.patch.dict(os.environ, {"HOME": str(self.home)}):
            today = dt.date.fromisoformat(live_case.NOW[:10])
            lists = status.todo_lists(self.ws, status.Links(self.ws), today)
        page = next(x for x in lists if x["zone"] == zone["zone"])
        self.assertEqual({r["key"]: r["waits"] for _, rows in page["groups"] for r in rows}, mine)
        self.assertEqual(page["held"], z["held"])
        self.assertEqual("1a1b2c3d4e5f6a7b", z["held"][0]["id"])

    def test_a_solo_machine_holds_none(self):
        (self.home / ".config" / "garrick" / "machine.json").unlink()
        doc = self.todo()
        self.assertIs(doc["outboxRead"], True)
        self.assertFalse(any("held" in z for z in doc["zones"]))


class TheDialogsData(unittest.TestCase):
    """P2: what the six dialogs ask for is in the document, as the page's own data holds it: its manage data, the `mg` of each card that
    carries one (the first card for a name, as GarrickManageRead takes it), and every name Find looks through, in its order."""

    setUp, tabs, page = TabsDocument.setUp, TabsDocument.tabs, TabsDocument.page

    def test_the_dialogs_data_is_the_pages_own(self):
        body = self.tabs()["manage"]
        page = self.page()
        data = json.loads(htmllib.unescape(re.search(r'<script type="application/json" id="manage-data">(.*?)</script>', page, re.S).group(1)))
        self.assertEqual(body["zones"], data["zones"])
        self.assertEqual(body["order"], list(data["zones"]))
        cards = {}
        for raw in re.findall(r'data-card="(\{[^"]*)"', page):
            c = json.loads(htmllib.unescape(raw))
            if c.get("mg") and not c.get("held"):
                cards.setdefault("\t".join([c["mg"][0], c["mg"][1], c["mg"][2] or ""]), c["mg"])
        self.assertTrue(any(k.endswith("\t") for k in cards) and any(not k.endswith("\t") for k in cards), cards)     # a project and a thread
        self.assertEqual(body["cards"], cards)
        find = json.loads(htmllib.unescape(re.search(r'<script type="application/json" id="find-data">(.*?)</script>', page, re.S).group(1)))
        said = sorted(json.dumps(h, sort_keys=True) for h in body["names"])
        want = sorted(json.dumps({k: it[k] for k in ("n", "k", "p", "z", "s", "sp", "psp") if k in it}, sort_keys=True) for it in find["items"])      # psp: Find matches a project's spoken name (0.97.0)
        self.assertEqual(said, want)
        order = [(h["s"], h["n"]) for h in body["names"]]
        self.assertEqual(order, sorted(order, key=lambda x: ({"live": 0, "parked": 1, "done": 2}[x[0]], x[1].casefold())) if all(
            "&" not in n for _, n in order) else order)


class TheExploreDocument(unittest.TestCase):
    """P5: the helper says when Explore's own page was written, and says it again when a build writes it, so the app's Explore window and graph
    card follow it with no status page loading. The page is watched by name, though the rest of System/generated is not."""

    setUp = TabsDocument.setUp

    def test_a_new_explore_page_is_sent(self):
        page = self.ws / "System" / "generated" / "explore.html"
        page.parent.mkdir(parents=True, exist_ok=True)
        page.write_text("<!doctype html><title>Explore</title>", encoding="utf-8")
        h = live_case.Helper(self.ws, self.home, self.jobs)
        self.addCleanup(h.stop)
        h.get(pred=lambda m: m["type"] == "hello")
        h.send({"type": "inputs", "draws": ["menu", "explore"]})
        first = h.doc("explore", timeout=30)["body"]
        self.assertEqual({"api": 1, "page": True, "modified": page.stat().st_mtime_ns, "notes": None, "stale": False}, first)     # no note changed yet (P6f)
        later = page.stat().st_mtime_ns + 5_000_000_000
        page.write_text("<!doctype html><title>Explore, again</title>", encoding="utf-8")
        os.utime(page, ns=(later, later))
        self.assertEqual(later, h.doc("explore", timeout=30, pred=lambda b: b["modified"] != first["modified"])["body"]["modified"])

    def test_an_app_that_does_not_name_it_gets_none(self):
        h = live_case.Helper(self.ws, self.home, self.jobs)
        self.addCleanup(h.stop)
        h.get(pred=lambda m: m["type"] == "hello")
        h.send({"type": "inputs", "draws": ["menu"]})
        h.doc("menu", timeout=30)
        with self.assertRaises(AssertionError):
            h.doc("explore", timeout=3)


if __name__ == "__main__":
    unittest.main()
