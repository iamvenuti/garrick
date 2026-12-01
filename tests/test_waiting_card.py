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


class TestTheLeadCountsOneZone(unittest.TestCase):
    """W7: the lead sentence counts the rows of the zone in view and the rows that belong to no zone, never two zones added."""

    NEEDS = [need("Work", "2 late actions"), need("Work", "A question"), need("Personal", "1 late action"),
             need("Personal", "Another"), need("Personal", "A third"), need("", "A job failed")]

    def card(self, view, zones=("Work", "Personal"), needs=None):
        return status.waiting_card([], NOW, self.NEEDS if needs is None else needs, view, zones)

    def test_two_zones_are_never_one_figure(self):
        work = self.card("Work")
        self.assertIn("<h2>Three things need you.</h2>", work)                      # Work's two and the job, not six
        personal = self.card("Personal")
        self.assertIn("<h2>Four things need you.</h2>", personal)                   # Personal's three and the job
        self.assertNotIn("Six things", work + personal)

    def test_the_rows_of_the_other_zone_wait_hidden_and_name_their_zone(self):
        html = self.card("Work")
        rows = re.findall(r'<div class="wrow wneed"([^>]*)>', html)
        self.assertEqual(["", "", 'data-nz="Personal" hidden', 'data-nz="Personal" hidden', 'data-nz="Personal" hidden', ""],
                         [r.strip() for r in rows])                                  # the rows in view are built as they always were
        self.assertIn('data-view="Work"', html)
        self.assertIn('data-zones="[&quot;Work&quot;, &quot;Personal&quot;]"', html)
        self.assertIn('data-n="3"', html)

    def test_the_group_counts_are_of_the_zone_in_view(self):
        html = self.card("Personal")
        self.assertIn('To do <span class="wgn">4</span>', html)

    def test_a_card_with_no_zone_in_view_counts_as_it_always_did(self):
        html = status.waiting_card([], NOW, self.NEEDS)
        self.assertIn("<h2>Six things need you.</h2>", html)
        self.assertNotIn("data-nz", html)
        self.assertNotRegex(html, r'wneed"[^>]*\bhidden\b')

    def test_a_row_of_a_zone_the_picker_cannot_show_is_never_hidden(self):
        html = self.card("Work", zones=("Work",))
        self.assertIn("<h2>Six things need you.</h2>", html)                        # no zone in view to hide Personal's rows for: as today
        self.assertNotRegex(html, r'wneed"[^>]*\bhidden\b')

    def test_the_script_hides_and_counts_what_the_zone_in_view_shows(self):
        js = status.WAITING_JS
        for word in ("function zoneView(z)", "r.hidden=!!w&&zs.indexOf(w)>=0&&w!==z", ".wneed:not([hidden])", "window.GarrickWaitingZone=zoneView",
                     "garrick-graph-place"):
            self.assertIn(word, js)
        self.assertIn("if(window.GarrickWaitingZone)GarrickWaitingZone(z)", status.GRAPH_JS)

    def test_the_page_picks_the_zone_the_graph_opens_on(self):
        src = (REPO / "extras" / "status" / "status.py").read_text(encoding="utf-8")
        self.assertIn('view_zone = ("Work" if "Work" in zones_here else zones_here[0]) if zones_here else None', src)


class Card(unittest.TestCase):
    def test_one_row_per_waiting_session_oldest_first(self):
        html = status.waiting_card([row("b", "2026-11-10T09:50:00Z", thread="Birch Entry"),
                                    row("a", "2026-11-10T09:00:00Z", waits="an approval for Bash")], NOW)
        self.assertEqual(["a", "b"], re.findall(r'class="wrow" data-id="([^"]*)"', html))
        self.assertIn("<h2>Two things need you.</h2>", html)                   # the heading is the lead sentence (#595)
        self.assertIn("an approval for Bash", html)
        self.assertIn("1 h", html)
        self.assertIn("10 min", html)

    def test_go_to_it_only_for_a_cmux_tab_and_the_others_name_the_app_and_the_folder(self):
        html = status.waiting_card([row("c", "2026-11-10T09:00:00Z", where="cmux"),
                                    row("d", "2026-11-10T09:01:00Z", where="desktop", folder="/work/Pricing"),
                                    row("t", "2026-11-10T09:02:00Z", where="terminal", agent="codex", folder="/work/Freight")], NOW)
        self.assertEqual(['data-wgo="c"'], re.findall(r'data-wgo="[^"]*"', html))
        self.assertIn("Claude&#x27;s desktop app, in Pricing", html)
        self.assertIn("Codex, in Freight", html)

    def test_with_no_session_waiting_the_card_is_built_calm_and_says_so_in_its_heading(self):
        html = status.waiting_card([], NOW)
        self.assertIn('class="card calm" id="waiting-now"', html)
        self.assertIn("<h2>Nothing needs you right now.</h2>", html)             # the heading says it; the body is folded away
        self.assertNotIn("No session is waiting on you.", html)
        self.assertIn('aria-live="polite"', html)                              # the region stays, so a new row is announced
        self.assertNotIn("calm", status.waiting_card([row("a", "2026-11-10T09:00:00Z")], NOW))
        self.assertIn("#waiting-now.calm>.body{display:none}", status.WAITING_CSS)

    def test_a_name_from_a_transcript_cannot_break_the_markup(self):
        html = status.waiting_card([row("a", "2026-11-10T09:00:00Z", thread='<img src=x onerror="1">')], NOW)
        self.assertNotIn("<img", html)

    def test_the_page_holds_the_card_and_its_script_and_hands_nothing_without_rows(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve() / "Workspace"
            build_workspace(root)
            jobs = Path(tmp) / "jobs"
            jobs.mkdir()
            with mock.patch.object(status, "launch_agents", lambda: Path(tmp) / "LA"), \
                    mock.patch.dict(os.environ, {"HOME": str(Path(tmp) / "home")}):
                bare = status.build(root, now=dt.datetime(2026, 11, 10, 10, 0), folder=jobs)
                full = status.build(root, now=dt.datetime(2026, 11, 10, 10, 0), folder=jobs,
                                    waiting_now=[row("a", "2026-11-10T09:00:00Z")])
        self.assertIn('id="waiting-now"', bare)
        self.assertNotIn("No session is waiting on you.", bare)
        self.assertIn("window.GarrickWaiting=", bare)
        self.assertIn('data-wgo="a"', full)
        self.assertLess(full.index('id="waiting-now"'), full.index('id="threads"'))      # first on the Overview

    def test_the_question_text_never_reaches_the_card_from_a_transcript(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            d = home / ".claude" / "projects" / "-x"
            d.mkdir(parents=True)
            rec = {"type": "assistant", "timestamp": "2026-11-10T09:00:00Z", "cwd": "/work/Pricing", "message": {"content": [
                {"type": "tool_use", "id": "t1", "name": "AskUserQuestion", "input": {"question": SECRET}}]}}
            (d / "a.jsonl").write_text(json.dumps({"type": "user", "message": {"content": "go"}}) + "\n" + json.dumps(rec) + "\n")
            with mock.patch.dict(os.environ, {"GARRICK_HOME": str(home)}):
                rows = status.waiting_rows(Path(tmp) / "ws")
        self.assertEqual(["a"], [r["id"] for r in rows])
        html = status.waiting_card(rows, NOW)
        self.assertNotIn("Birch", html)
        self.assertNotIn("discount", html)
        self.assertNotIn("discount", json.dumps(rows))

    def test_a_machine_with_no_transcripts_has_no_rows(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"GARRICK_HOME": tmp}):
            self.assertEqual([], status.waiting_rows(Path(tmp)))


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

    def test_no_live_region_sits_inside_the_body_the_calm_rule_hides(self):
        for rows in ([], [row("a", "2026-11-10T09:00:00Z")]):
            html = status.waiting_card(rows, NOW)
            found = self.regions(html)
            self.assertTrue(found)
            for ident, chain in found:
                for tag, a in chain:
                    self.assertNotIn("body", (a.get("class") or "").split(), ident)
                    self.assertIsNone(a.get("hidden"), ident)
            self.assertIn("wlive", [i for i, _ in found])
        self.assertIn("#waiting-now.calm>.body{display:none}", status.WAITING_CSS)
        css = re.search(r"\.srsay\{[^}]*\}", status.WAITING_CSS).group(0)
        self.assertNotIn("display:none", css)                                # visually hidden, not removed from the tree
        self.assertIn("clip", css)

    def test_the_region_says_the_lead_sentence_and_the_ids_stay(self):
        html = status.waiting_card([], NOW)
        self.assertRegex(html, r'<div class="srsay" id="wlive" role="status" aria-live="polite" aria-atomic="true">Nothing needs you right now\.</div>')
        for kept in ('id="waiting-now"', 'id="wneeds"', 'id="wrows"', 'data-n="0"'):
            self.assertIn(kept, html)
        self.assertNotRegex(html, r'id="wrows"[^>]*aria-live')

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
