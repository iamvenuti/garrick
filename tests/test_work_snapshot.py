"""What is in flight is the app's (0.89.0, AppActions.swift): WORK_JS, run in Node, draws from the app's snapshot when the host sets
window.GarrickWork, keeps nothing in the window's storage, asks the app to act, and says nothing of a snapshot to a host that does not set it.

    cd tests && python3 -m unittest test_work_snapshot
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import textwrap
import unittest

sys.dont_write_bytecode = True

from test_status import status  # noqa: E402

HARNESS = textwrap.dedent(r"""
    const vm = require("vm");
    let [js, steps, flag, rowsIn, builtAt] = JSON.parse(process.argv[1]);
    const store = {}, posted = [], chained = [], flags = [], toasts = [], painted = [];
    let clock = 1000000, interval = null;
    const rows = rowsIn.map((r) => { const cls = new Set(["trow"]);
      const tick = { label: "Mark done: " + r.text, getAttribute() { return this.label; }, setAttribute(k, v) { this.label = v; } };
      return { dataset: { z: r.z, f: "Todo.md", k: r.k }, classList: { contains: (c) => cls.has(c),
        toggle: (c, on) => { painted.push([r.z, r.k, !!on]); return on; } }, querySelector: (s) => (s === ".tick" ? tick : null) }; });
    const box = { innerHTML: "", hidden: true, offsetHeight: 40, listeners: {}, addEventListener(k, f) { this.listeners[k] = f; },
                  querySelectorAll() { return []; } };
    const toast = { _t: "", set textContent(v) { this._t = v; toasts.push(v); }, get textContent() { return this._t; }, style: { opacity: 1 } };
    let style = null;
    const document = { getElementById: (id) => id === "work" ? box : id === "toast" ? toast : id === "work-hold" ? style : null,
      createElement: () => ({ textContent: "" }), head: { appendChild: (el) => { style = el; } },
      body: { style: { setProperty() {} }, getAttribute: (k) => (k === "data-built" && builtAt ? builtAt : null) },
      querySelectorAll: (sel) => (sel === ".trow" ? rows : []) };
    const ctx = { JSON, String, Math, document, Date: { now: () => clock, parse: (s) => Date_parse(s) },
      sessionStorage: { getItem: (k) => (k in store ? store[k] : null), setItem: (k, v) => { store[k] = String(v); } },
      setInterval: (f) => { interval = f; return 1; }, clearInterval() { interval = null; }, setTimeout: () => 0, clearTimeout() {} };
    function Date_parse(s) { return s === "" ? NaN : Number(s); }
    ctx.window = ctx;
    ctx.webkit = { messageHandlers: { garrick: { postMessage: (m) => posted.push(m) } } };
    ctx.GarrickActed = (q, o) => { chained.push(q.verb); };
    ctx.GarrickReads = true;
    if (flag) ctx.GarrickWork = true;
    vm.createContext(ctx);
    vm.runInContext(js, ctx);
    const out = [];
    const snap = (o) => Object.assign({ gen: 1, w: [], q: [], sent: [], ack: [], backs: [], toast: { n: 0, say: "" } }, o);
    for (const [what, at, a, b, c] of steps) {
      clock = 1000000 + at * 1000;
      let r = null;
      if (what === "snap") ctx.window.GarrickWorkSet(snap(a));
      if (what === "act") r = ctx.window.GarrickAct(a, b);
      if (what === "tick") r = ctx.window.GarrickTick(a);
      if (what === "reply") { ctx.window.GarrickWorkFlags = c || null; ctx.window.GarrickActed(a, b); }
      if (what === "busy") r = ctx.window.GarrickBusy(a);
      if (what === "clock" && interval) interval();
      if (what === "dismiss") box.listeners.click({ target: { closest: () => ({ dataset: { wx: String(a) } }) } });
      out.push({ r, box: box.hidden ? "" : box.innerHTML, hold: style ? style.textContent : "", posted: posted.slice(), chained: chained.slice(),
                 toasts: toasts.slice(), opacity: toast.style.opacity, store: Object.keys(store), painted: painted.slice() });
    }
    process.stdout.write(JSON.stringify(out));
""")

PARK = {"verb": "park", "zone": "Work", "file": "Birch Entry/Birch Entry.md"}
ENTRY = {"q": {"verb": "park", "zone": "Work", "op": "aaaaaaaaaaaaaaaa"}, "op": "aaaaaaaaaaaaaaaa", "say": "Parking Birch Entry…", "t0": 1000000}
ROW = [{"z": "Work", "k": "0000000000000001", "text": "Line 1 for Acme Corp"}]


def run(steps, flag=True, rows=ROW, built=""):
    done = subprocess.run(["node", "-e", HARNESS, json.dumps([status.WORK_JS, [list(s) for s in steps], flag, rows, built])],
                          capture_output=True, text=True, timeout=30)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


@unittest.skipUnless(shutil.which("node"), "Node is not installed")
class TestTheSnapshotPage(unittest.TestCase):
    def test_the_page_says_hello_with_its_numbers_and_keeps_nothing_in_storage(self):
        out = run([("busy", 0, "Work")])
        hello = [m for m in out[0]["posted"] if "work" in m]
        self.assertEqual(1, len(hello))
        h = hello[0]["work"]["hello"]
        self.assertEqual([status.ACTION_TOAST, status.ACTION_WHY, status.ACTION_LOST, status.ACTION_POLL, status.ACTION_UNKNOWN, status.ACTION_BATCH],
                         [h["toast"], h["why"], h["lost"], h["poll"], h["unknown"], h["batch"]])
        self.assertIn("todo-done", h["zoned"])
        self.assertEqual(["todo-done", "todo-undo"], h["ticks"])
        self.assertEqual([], out[0]["store"])
        self.assertEqual("", out[0]["r"])

    def test_an_action_is_asked_of_the_app_and_shown_at_once_and_a_second_is_held(self):
        out = run([("act", 0, PARK, "Parking Birch Entry…"), ("act", 1, PARK, "Parking Birch Entry…")])
        first, second = out
        sent = [m["work"] for m in first["posted"] if "act" in m.get("work", {})]
        self.assertEqual(1, len(sent))
        self.assertEqual("park", sent[0]["act"]["verb"])
        self.assertRegex(sent[0]["act"]["op"], r"^[0-9a-f]{16}$")
        self.assertEqual("Parking Birch Entry…", sent[0]["say"])
        self.assertTrue(first["r"])
        self.assertIn("Parking Birch Entry…", first["box"])
        self.assertEqual(1, len([m for m in second["posted"] if "act" in m.get("work", {})]))     # held: nothing more asked
        self.assertEqual(["Work is still busy: Parking Birch Entry…"], second["toasts"])
        self.assertEqual([], second["store"])
        self.assertFalse(run([("act", 0, {"verb": "settings"}, "Saving…")])[0]["r"])           # not a zone's: the button sends it as before

    def test_the_busy_zone_is_the_snapshots_and_a_later_snapshot_replaces_it(self):
        out = run([("snap", 0, {"gen": 1, "w": [ENTRY]}), ("busy", 0, "Work"), ("snap", 1, {"gen": 3, "w": []}),
                   ("snap", 2, {"gen": 2, "w": [ENTRY]}), ("busy", 2, "Work")])
        shown, busy, freed, older, after = out
        self.assertIn("Parking Birch Entry…", shown["box"])
        self.assertIn('.tadd-open[data-zone="Work"]', shown["hold"])
        self.assertEqual("Parking Birch Entry…", busy["r"])
        self.assertEqual("", freed["box"])
        self.assertEqual("", after["r"])                                    # a snapshot of an older generation is ignored

    def test_what_the_page_asked_stands_until_the_app_acknowledges_it(self):
        op = "bbbbbbbbbbbbbbbb"
        out = run([("act", 0, dict(PARK, op=op), "Parking Birch Entry…"), ("snap", 1, {"gen": 1, "w": []}), ("busy", 1, "Work"),
                   ("snap", 2, {"gen": 2, "w": [], "ack": [op]}), ("busy", 2, "Work")])
        self.assertEqual("Parking Birch Entry…", out[2]["r"])               # the app has not heard of it yet: still running
        self.assertEqual("", out[4]["r"])                                   # acknowledged and settled: gone

    def test_a_request_the_app_refused_is_dropped_by_the_clock_with_no_snapshot(self):
        """C2: the app never acknowledged it, and no later snapshot comes: the card does not stay as Working."""
        out = run([("act", 0, PARK, "Parking Birch Entry…"), ("clock", 2), ("busy", 2, "Work"), ("clock", 6), ("busy", 6, "Work")])
        self.assertIn("Parking Birch Entry…", out[1]["box"])
        self.assertEqual("Parking Birch Entry…", out[2]["r"])
        self.assertEqual("", out[3]["box"])
        self.assertEqual("", out[4]["r"])

    def test_a_tick_goes_to_the_app_with_its_words_and_nothing_is_stored(self):
        out = run([("tick", 0, {"verb": "todo-done", "zone": "Work", "file": "Todo.md", "key": "0000000000000001"})])
        self.assertTrue(out[0]["r"])
        tick = [m["work"] for m in out[0]["posted"] if "tick" in m.get("work", {})][0]
        self.assertEqual({"v": "todo-done", "z": "Work", "f": "Todo.md", "k": "0000000000000001"}, tick["tick"])
        self.assertEqual("Line 1 for Acme Corp", tick["w"])
        self.assertEqual([], out[0]["store"])
        self.assertFalse(run([("tick", 0, {"verb": "park", "zone": "Work", "key": "x"})])[0]["r"])

    def test_the_reply_is_settled_by_the_app_and_the_page_only_hands_it_on(self):
        out = run([("reply", 0, PARK, {"ok": True, "say": "Parked"}, {"swallow": False, "hide": True}),
                   ("reply", 1, PARK, {"ok": True, "say": "Working"}, {"swallow": True, "hide": False}),
                   ("reply", 2, {"verb": "operations"}, {"ok": True, "ops": []}, None)])
        self.assertEqual(["park"], out[2]["chained"])                      # the swallowed one and the record's read are not handed on
        self.assertEqual(0, out[0]["opacity"])                             # the toast of the host steps aside when the app says so

    def test_a_page_just_loaded_draws_the_ticks_the_app_holds(self):
        sent = [{"v": "todo-done", "z": "Work", "k": "0000000000000001", "t": 2000000}]
        out = run([("snap", 0, {"gen": 1, "sent": sent, "q": [{"v": "todo-undo", "z": "Work", "k": "0000000000000002"}]})],
                  rows=ROW + [{"z": "Work", "k": "0000000000000002", "text": "Line 2"}], built="1500000")
        self.assertEqual([["Work", "0000000000000001", True], ["Work", "0000000000000002", False]], out[0]["painted"])
        # a snapshot with a tick sent before the page was built is left as the note has it
        out = run([("snap", 0, {"gen": 1, "sent": [dict(sent[0], t=1000)]})], built="1500000")
        self.assertEqual([], out[0]["painted"])

    def test_a_refused_batch_puts_its_boxes_back_once(self):
        back = {"n": 1, "z": "Work", "keys": ["0000000000000001"], "d": False}
        out = run([("snap", 0, {"gen": 1}), ("snap", 1, {"gen": 2, "backs": [back]}), ("snap", 2, {"gen": 3, "backs": [back]})])
        self.assertEqual([], out[0]["painted"])
        self.assertEqual([["Work", "0000000000000001", False]], out[2]["painted"])

    def test_a_snapshots_toast_is_said_once_and_not_on_the_first(self):
        out = run([("snap", 0, {"gen": 1, "toast": {"n": 4, "say": "old"}}), ("snap", 1, {"gen": 2, "toast": {"n": 5, "say": "Saved"}}),
                   ("snap", 2, {"gen": 3, "toast": {"n": 5, "say": "Saved"}})])
        self.assertEqual(["Saved"], out[2]["toasts"])

    def test_a_host_without_the_flag_is_served_as_before(self):
        out = run([("act", 0, PARK, "Parking Birch Entry…")], flag=False)
        self.assertEqual([], [m for m in out[0]["posted"] if "work" in m])
        self.assertTrue(any("act" in m for m in out[0]["posted"]))
        self.assertNotEqual([], out[0]["store"])                           # today's page keeps its own copy for a host that does not own it

    def test_no_host_no_state(self):
        done = subprocess.run(["node", "-e", "const vm=require('vm');const c={window:{}};vm.createContext(c);vm.runInContext(process.argv[1],c);"
                               "process.stdout.write(String(typeof c.window.GarrickWorkSet))", status.WORK_JS], capture_output=True, text=True, timeout=30)
        self.assertEqual("undefined", done.stdout, done.stderr)


if __name__ == "__main__":
    unittest.main()
