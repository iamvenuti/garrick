"""The Overview's Waiting on you now card (#474): rows, what they name, and never a question's text.

    cd tests && python3 -m unittest test_waiting_card

No real transcript, cmux or Mac notification is read: the rows are handed to the page.
"""
import datetime as dt
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True

from fixtures import build_workspace  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "extras" / "status"))


def _load():
    spec = importlib.util.spec_from_file_location("garrick_status_waiting", REPO / "extras" / "status" / "status.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


status = _load()
SECRET = "Should we tell Birch & Co about the forty percent discount?"
NOW = dt.datetime(2026, 11, 10, 10, 0, tzinfo=dt.timezone.utc)


def row(sid, since, where="cmux", thread="Acme Review, Pricing", waits="a question", agent="claude", folder="/work/Pricing"):
    return {"id": sid, "agent": agent, "folder": folder, "thread": thread, "state": "waiting", "waiting_for": waits,
            "since": since, "where": where}


def need(zone, text):
    return status.attn_need("warning", text, "#todolist", zone=zone, group="todo", tz=zone)


import fake_cmux  # noqa: E402


def setUpModule():
    fake_cmux.start()          # the page asks cmux which sessions are open: it gets a fake, never an installed one


def tearDownModule():
    fake_cmux.stop()


HARNESS = r"""
const vm = require("vm");
const [js, data] = JSON.parse(process.argv[1]);
class El {
  constructor(tag) { this.tag = tag; this.children = []; this.dataset = {}; this.className = ""; this._text = ""; this.listeners = {}; }
  set textContent(v) { this._text = String(v); this.children = []; }
  get textContent() { return this._text + this.children.map((c) => c.textContent).join(""); }
  appendChild(c) { this.children.push(c); return c; }
  addEventListener(k, f) { this.listeners[k] = f; }
  querySelector() { return null; }
  querySelectorAll() { return []; }
}
const box = new El("div");
const h2 = new El("h2");
const card = { dataset: { n: "0" }, querySelector: (q) => (q === "h2" ? h2 : null), classList: { on: null, toggle(c, on) { card.classList.on = on; } } };
const sent = [];
const ctx = { window: { webkit: { messageHandlers: { garrick: { postMessage: (m) => sent.push(m) } } } }, setInterval: () => 0, Date,
  document: { getElementById: (id) => (id === "wrows" ? box : id === "waiting-now" ? card : null), createElement: (t) => new El(t), querySelector: () => null } };
vm.createContext(ctx);
vm.runInContext(js, ctx);
ctx.window.GarrickWaiting(data);
const rows = box.children.map((r) => ({ id: r.dataset.id, text: r.textContent, go: r.children.filter((c) => c.dataset && c.dataset.wgo).map((c) => c.dataset.wgo) }));
const target = { closest: () => ({ dataset: { wgo: "c" } }) };
box.listeners.click({ target });
process.stdout.write(JSON.stringify({ rows, sent, calm: card.classList.on, lead: h2.textContent }));
"""


@unittest.skipUnless(shutil.which("node"), "Node is not installed")
class CardScript(unittest.TestCase):
    def run_js(self, data):
        done = subprocess.run(["node", "-e", HARNESS, json.dumps([status.WAITING_JS, data])], capture_output=True, text=True, timeout=60)
        self.assertEqual(0, done.returncode, done.stderr)
        return json.loads(done.stdout)

    def test_the_app_hands_a_minute_and_the_card_shows_only_the_waiting_oldest_first(self):
        rows = [row("b", "2026-11-10T09:30:00Z", thread="Birch Entry"), row("a", "2026-11-10T09:00:00Z"),
                dict(row("w", "2026-11-10T09:10:00Z"), state="working")]
        out = self.run_js({"ok": True, "sessions": rows})
        self.assertEqual(["a", "b"], [r["id"] for r in out["rows"]])
        self.assertIn("Go to it", out["rows"][0]["text"])
        self.assertEqual([{"waitingGo": "c"}], out["sent"])                  # the button's id goes to the app, nothing else

    def test_a_name_is_text_and_an_empty_minute_says_so(self):
        out = self.run_js([row("a", "2026-11-10T09:00:00Z", thread="<b>x</b>", where="terminal")])
        self.assertIn("<b>x</b>", out["rows"][0]["text"])                    # shown as text, never read as markup
        empty = self.run_js([])
        self.assertEqual([], empty["rows"])                                  # no line for an empty minute
        self.assertTrue(empty["calm"])                                       # the card goes calm with the last row
        self.assertEqual("Nothing needs you right now.", empty["lead"])
        one = self.run_js([row("a", "2026-11-10T09:00:00Z")])
        self.assertFalse(one["calm"])                                        # and leads with the first
        self.assertEqual("One thing needs you.", one["lead"])


class Live(HTMLParser):
    """Every aria-live element of a page, with the classes of the elements around it."""

    VOID = {"br", "img", "input", "hr", "meta", "link"}

    def __init__(self):
        super().__init__()
        self.stack, self.found = [], []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if "aria-live" in a:
            self.found.append((a.get("id"), list(self.stack) + [(tag, a)]))
        if tag not in self.VOID:
            self.stack.append((tag, a))

    def handle_endtag(self, tag):
        while self.stack and self.stack[-1][0] != tag:
            self.stack.pop()
        if self.stack:
            self.stack.pop()


class TheLiveRegion(unittest.TestCase):
    """The region a screen reader listens to is not inside the calm card's hidden body (#600): it says the lead
    sentence whether the card is calm or not."""

    def regions(self, html):
        p = Live()
        p.feed(html)
        return p.found


    def test_the_script_writes_to_it_when_the_count_changes_and_not_when_it_does_not(self):
        harness = """
const vm = require("vm");
const [js, steps] = JSON.parse(process.argv[1]);
class El { constructor() { this.children = []; this.dataset = {}; this.className = ""; this._t = ""; this.writes = []; }
  set textContent(v) { this._t = String(v); this.children = []; this.writes.push(String(v)); } get textContent() { return this._t; }
  appendChild(c) { this.children.push(c); return c; } addEventListener() {} querySelector() { return null; } querySelectorAll() { return []; } }
const box = new El(), h2 = new El(), live = new El();
live._t = "Nothing needs you right now."; live.writes = [];
const card = { dataset: { n: "0" }, querySelector: (q) => (q === "h2" ? h2 : null), classList: { toggle() {} } };
const ctx = { window: { webkit: { messageHandlers: { garrick: { postMessage() {} } } } }, setInterval: () => 0, Date,
  document: { getElementById: (id) => (id === "wrows" ? box : id === "waiting-now" ? card : id === "wlive" ? live : null),
              createElement: () => new El(), querySelector: () => null } };
vm.createContext(ctx); vm.runInContext(js, ctx);
const out = [];
for (const n of steps) { ctx.window.GarrickWaiting(Array.from({ length: n }, (_, i) => ({ id: "s" + i, state: "waiting", since: "2026-11-10T09:00:00Z", where: "cmux", thread: "T" + i }))); out.push([live.writes.slice(), live.textContent]); }
process.stdout.write(JSON.stringify(out));
"""
        if not shutil.which("node"):
            self.skipTest("Node is not installed")
        done = subprocess.run(["node", "-e", harness, json.dumps([status.WAITING_JS, [0, 0, 1, 1, 2, 0]])], capture_output=True, text=True, timeout=60)
        self.assertEqual(0, done.returncode, done.stderr)
        out = json.loads(done.stdout)
        self.assertEqual([], out[0][0])                                      # the build's own sentence stands: nothing announced
        self.assertEqual([], out[1][0])                                      # still none waiting: not said again
        self.assertEqual(["One thing needs you."], out[2][0])                # the first row arrives: said
        self.assertEqual(["One thing needs you."], out[3][0])                # the same count: not said again
        self.assertEqual("Two things need you.", out[4][1])
        self.assertEqual("Nothing needs you right now.", out[5][1])          # and the last row going is said too


if __name__ == "__main__":
    unittest.main()
