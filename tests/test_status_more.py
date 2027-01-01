"""The status page's fuller features, against a fictional workspace: the Todo
tab, resume points, jobs that run or idle, the assistant's spend, a vault's
excluded files and the graph's colours, sessions from the cmux extra, shared launcher settings,
--settle and the folders effort.py is told about.

    python3 -m unittest discover -s tests

The graph's tests read Explore's page (explore.py, explore_page.py), the one page a build still writes. The tests that ran the status
page's own scripts went with it in 0.98.0 (P7j); tests/retired_gates.json names each with what holds its fact now.
"""

from __future__ import annotations

import contextlib
import datetime as dt
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True

from fixtures import thread_note, write  # noqa: E402
from test_status import REPO, StatusCase, graph_data, status  # noqa: E402
import app_source


def _beside_status(name, key):
    spec = importlib.util.spec_from_file_location(key, REPO / "extras" / "status" / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# Explore keeps its page (explore.py writes it, explore_page.py holds its scripts); status.py builds no page since 0.98.0 (P7j).
EXPLORE_SCRIPTS = _beside_status("explore_page", "garrick_explore_page_status_more")
EXPLORE_WRITER = _beside_status("explore", "garrick_explore_status_more")


def explore_html(case, launchers=()):
    """Explore's page for the case's workspace, as explore.py writes it: the graph's data, its legend and its scripts."""
    return EXPLORE_WRITER.page(case.root, now=case.now, launchers=tuple(launchers))


def obsidian(folder, groups=None, ignore=None):
    """A vault's Obsidian settings: colour groups in graph.json, ignore filters in app.json."""
    conf = folder / ".obsidian"
    conf.mkdir(parents=True, exist_ok=True)
    if groups is not None:
        (conf / "graph.json").write_text(json.dumps({"colorGroups": [{"query": q, "color": {"a": 1, "rgb": rgb}} for q, rgb in groups]}))
    if ignore is not None:
        (conf / "app.json").write_text(json.dumps({"userIgnoreFilters": ignore}))


class ExploreCase(StatusCase):
    """A case that reads Explore's page, the one page a build still writes."""

    def page(self, launchers=()):
        return explore_html(self, launchers)


def flags(root, **on):
    write(root / "System" / "garrick-flags.json", json.dumps(on))


import fake_cmux  # noqa: E402


def setUpModule():
    fake_cmux.start()          # the page asks cmux which sessions are open: it gets a fake, never an installed one


def tearDownModule():
    fake_cmux.stop()


class TestResumePoints(StatusCase):
    def note(self):
        return self.root / "Zones" / "Work" / "Acme Review" / "Threads" / "Pricing" / "Pricing.md"

    def test_the_block_and_its_date(self):
        self.assertEqual((True, dt.date(2026, 3, 1)), status.resume_point(self.note()))
        self.note().write_text(thread_note("Acme Review", "Pricing").replace("1 March 2026", "2026-03-04"))
        self.assertEqual((True, dt.date(2026, 3, 4)), status.resume_point(self.note()))
        self.note().write_text(thread_note("Acme Review", "Pricing").replace("1 March 2026", "<D Month YYYY>"))
        self.assertEqual((True, None), status.resume_point(self.note()))
        self.note().write_text(thread_note("Acme Review", "Pricing").replace("### Resume here", "### Notes"))
        self.assertEqual((False, None), status.resume_point(self.note()))


FAKE_CMUXLIB = '''
def installed():
    return True


def sessions_by_folder(ws):
    return {str(ws) + "/Zones/Work/Acme Review/Threads/Pricing": "working",
            str(ws) + "/Zones/Work/Birch Entry": "idle"}
'''


class TestSessions(StatusCase):
    def lib(self, text=FAKE_CMUXLIB):
        path = self.jobs.parent / "cmux" / "cmuxlib.py"
        write(path, text)
        return mock.patch.object(status, "CMUXLIB", path)


    def test_every_cmux_open_in_the_app_goes_through_the_desk_when_it_is_ready(self):
        # One rule, in launch(): rows, Process the Inbox, the fields' words and
        # Ask's opens all pass through it, and none reaches cmux another way.
        swift = app_source.read(Path(status.__file__).parent / "app")
        launch = swift[swift.index("func launch(_ app: String"):swift.index("func deskReady()")]
        rule = launch.index('if app == "cmux" && (desk || deskReady()) {')
        self.assertLess(rule, launch.index("switch app {"))
        self.assertIn('act(["verb": "open", "folder": folder.path, "prompt": phrase].merging(agent.isEmpty ? [:] : ["agent": agent]) { a, _ in a })',
                      launch[rule:])                                    # an Ask open's assistant goes with it (#307)
        self.assertIn('if !agent.isEmpty {', launch[rule:launch.index("switch app {")])    # no desk: refused, never a bare cmux
        self.assertIn('(menuState?["data"] as? [String: Any])?["dk"] as? Int == 1', swift)       # the page's word for it
        self.assertEqual(2, swift.count("openInCmux("))          # itself and launch()'s plain cmux (0.97.0: no page in the window asks)
        self.assertEqual(1, swift.count("withApplicationAt: cmux"))
        for route in ('launch(k, f, phrase: act["w"] ?? "")',                                 # Process the Inbox, menu and panel (#311)
                      'self.launch(app, folder, phrase: item["phrase"] as? String ?? "", desk: item["dk"] != nil, agent: agent)'):   # Ask
            self.assertIn(route, swift)
        self.assertNotIn('desk: body["dk"] != nil)', swift)          # 0.97.0 (P7b): no page in the window asks to open
        self.assertNotIn('launch(app, workspace.path, phrase: text)', swift)   # the fields find, and never open an assistant (#310)
        self.assertNotIn('["verb": "open", "zone"', swift)        # rows open by folder too, through the same rule


class TestBuildsAtOnce(StatusCase):
    """Builds overlap in ordinary use: the app after a button, a hook, a job,
    a build by hand (#214). Each runs here as its own process, with a home
    folder and a PATH of the test's own, so nothing on this machine is read."""

    def builds(self, n=2):
        home = self.root.parent / "home"
        home.mkdir(exist_ok=True)
        env = dict(os.environ, HOME=str(home), PATH="/usr/bin:/bin", PYTHONDONTWRITEBYTECODE="1")
        env.pop("GARRICK_WORKSPACE", None)
        cmd = [sys.executable, str(REPO / "extras" / "status" / "status.py"), "--workspace", str(self.root),
               "--no-cmux", "--no-graph"]
        procs = [subprocess.Popen(cmd, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) for _ in range(n)]
        return [(p.wait(timeout=120), p.stderr.read()) for p in procs]

    def generated(self):
        return sorted(p.name for p in (self.root / "System" / "generated").iterdir())


    def test_the_last_to_finish_wins(self):
        out = self.jobs / "page.html"
        for text in ("<html>first</html>", "<html>second</html>"):
            status.write_page(out, text)
        self.assertEqual("<html>second</html>", out.read_text())
        self.assertEqual(["page.html"], sorted(p.name for p in self.jobs.iterdir()))


class TestZoneColours(StatusCase):
    """Settings › Zones (#67): a colour and an icon per zone, on every label that names it."""

    def save(self, zones):
        write(self.root / "System" / "garrick-settings.json", json.dumps({"zones": zones}))

    def test_read_with_unknown_names_dropped(self):
        self.assertEqual({}, status.zone_styles(self.root))
        self.save({"Work": {"color": "teal", "icon": "briefcase"}, "Personal": {"color": "Mauve", "icon": "house"},
                   "Other": {"color": "Plum", "icon": "unicorn"}, "Odd": "Teal"})
        self.assertEqual({"Work": {"color": "Teal", "icon": "briefcase"}, "Personal": {"icon": "house"}},
                         status.zone_styles(self.root))
        write(self.root / "System" / "garrick-settings.json", "not json")
        self.assertEqual({}, status.zone_styles(self.root))


    def test_each_ink_reads_against_its_ground(self):
        def lum(h):
            c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
            c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
            return .2126 * c[0] + .7152 * c[1] + .0722 * c[2]
        def ratio(a, b):
            hi, lo = sorted((lum(a), lum(b)), reverse=True)
            return (hi + .05) / (lo + .05)
        for name, (light, dark) in status.ZONE_COLOURS.items():
            for ground in ("#f4f3f0", "#fcfcfb"):                     # the page and a card, light
                self.assertGreaterEqual(ratio(light, ground), 4.5, name)
            for ground in ("#0d0d0d", "#1a1a19", "#211f1e"):          # the page, a card and a raised row, dark
                self.assertGreaterEqual(ratio(dark, ground), 4.5, name)


class TestGraphColours(StatusCase):
    """Settings › Graph colours (#291): a colour for each kind of note in Explore, from the zones' palette."""

    def save(self, graph):
        write(self.root / "System" / "garrick-settings.json", json.dumps({"graph": graph}))

    def section(self, html):
        start = html.index('id="graph-colour-settings"')
        return html[start:html.index("</section>", start)]

    def test_read_with_unknown_names_and_ring_colours_dropped(self):
        self.assertEqual({}, status.graph_styles(self.root))
        self.save({"project": "teal", "thread": "Red", "meeting": "Mauve", "person": 3, "domain": "Navy"})
        self.assertEqual({"project": "Teal", "domain": "Navy"}, status.graph_styles(self.root))
        self.save(["project"])
        self.assertEqual({}, status.graph_styles(self.root))


@unittest.skipUnless(shutil.which("node"), "Node is not installed")
class TestGraphColoursDrawn(ExploreCase):
    """#291: a chosen colour is drawn in the theme's own shade, on the canvas and in a card's links."""

    def test_each_theme_its_shade(self):
        write(self.root / "System" / "garrick-settings.json", json.dumps({"graph": {"project": "Teal"}}))
        html = self.page()
        data = graph_data(html)
        project = next(n["n"] for n in data["nodes"] if n["z"] == "Work" and n["h"])
        thread = next(n["n"] for n in data["nodes"] if n["z"] == "Work" and data["keys"][n["k"]] == "thread")
        light, dark = status.ZONE_COLOURS["Teal"]
        for shade in (light, dark):
            out = run_canvas(html, {"garrick-graph-place": "Work"}, css={"--zc-teal": shade})[0]
            fills = dict(out["fills"])
            self.assertEqual(shade, fills[project])
            self.assertEqual(status.KINDS[1][2], fills[thread])               # a kind left on Default keeps its own
        self.assertIn("function fill(n){var c=G.colors[n.k],v=cvar(c);return(v?C[v]:c)||C['--muted']}", EXPLORE_SCRIPTS.GRAPH_JS)
        self.assertIn("function recolor(){colors();draw()}", EXPLORE_SCRIPTS.GRAPH_JS)  # the theme switched: read again, drawn again


if __name__ == "__main__":
    unittest.main()


class TestTheThreadsList(StatusCase):


    def test_the_panels_dot_follows_the_name(self):
        swift = app_source.read(Path(status.__file__).parent / "app")
        line = swift[swift.index("struct PanelLine: View {"):swift.index("struct PanelView: View {")]
        self.assertLess(line.index("Text(row.name)"), line.index("if let live = row.live {"))
        self.assertLess(line.index("if let live = row.live {"), line.index("Spacer(minLength: 8)"))
        menu = swift[swift.index("final class RowView: NSView {"):swift.index("final class MenuField")]
        self.assertIn("draw(at: NSPoint(x: 21 + indent", menu)               # the menu's names start at 21, dot or not


@unittest.skipUnless(shutil.which("node"), "Node is not installed")
class TestParkLandsAtOnce(StatusCase):
    """Park and Wake move the row as soon as the host says the request was
    done, and the rebuild confirms it."""


    BIRCH = {"verb": "park", "zone": "Work", "file": "Birch Entry/Birch Entry.md"}
    PRICING = {"verb": "park", "zone": "Work", "file": "Acme Review/Threads/Pricing/Pricing.md"}
    ACME = {"verb": "park", "zone": "Work", "project": "Acme Review"}
    OK = {"ok": True, "say": "done"}


    def test_the_app_neither_hands_a_page_the_reply_nor_rebuilds(self):
        app = Path(status.__file__).parent / "app"
        swift = app_source.read(app)
        self.assertNotIn("window.GarrickActed", (app / "AppBridge.swift").read_text(encoding="utf-8"))   # Explore keeps its own
        self.assertNotIn("rebuild(queue:", swift)
        self.assertNotIn("self.rebuild(kept:", swift)


class TestAskCloseSwift(unittest.TestCase):
    """How the Ask box closes (#411), read from Garrick.swift's source and type-checked."""

    swift = app_source.read(Path(status.__file__).parent / "app")

    def test_escape_defaults_on_and_a_click_off(self):
        self.assertIn('let kAskClose = "askClose"', self.swift)
        fn = self.swift[self.swift.index("func savedAskClose()"):]
        fn = fn[:fn.index("\n}\n")]
        self.assertIn("default: return (true, false)", fn)

    def test_monitors_are_put_in_once_and_taken_out_with_the_box(self):
        watch = self.swift[self.swift.index("func askWatchClicks()"):self.swift.index("func askClickOutside(")]
        self.assertLess(watch.index("removeMonitor(m)"), watch.index("addGlobalMonitorForEvents"))   # removed first: no double install
        self.assertIn("addLocalMonitorForEvents", watch)
        self.assertIn("askPanel?.isVisible == true", watch)
        hide = self.swift[self.swift.index("func askHide()"):self.swift.index("func askEscape()")]
        self.assertIn("orderOut(nil)", hide)
        self.assertIn("askWatchClicks()", hide)
        self.assertNotIn("askPanel?.orderOut(nil) }", self.swift)   # every hide goes through askHide

    def test_escape_and_a_click_follow_the_choice(self):
        self.assertIn("override func cancelOperation(_ sender: Any?) { escape() }", self.swift)
        self.assertIn("if savedAskClose().escape { askHide() }", self.swift)

    def test_a_click_inside_or_during_dictation_does_not_hide_it(self):
        out = self.swift[self.swift.index("func askClickOutside("):self.swift.index("func askWindowOwner(")]
        self.assertIn("w === p", out)
        self.assertIn("p.frame.insetBy", out)
        self.assertIn("savedDictation() != .off && Date().timeIntervalSince(askOpenedAt)", out)
        self.assertIn('contains("dictation")', out)

    def test_it_type_checks(self):
        if subprocess.run(["xcrun", "--find", "swiftc"], capture_output=True).returncode:
            self.skipTest("no swiftc")
        import tempfile
        app = Path(status.__file__).parent / "app"
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "main.swift").write_text(app_source.read(app, only="Garrick.swift"), encoding="utf-8")     # as make-app.sh builds it
            rest = [str(app / n) for n in app_source.names(app) if n != "Garrick.swift"]
            done = subprocess.run(["xcrun", "swiftc", "-typecheck", "-warnings-as-errors", str(Path(tmp) / "main.swift")] + rest,
                                  capture_output=True, text=True, timeout=600)
        self.assertEqual(0, done.returncode, done.stderr)


class TestAppNotifies(unittest.TestCase):
    def test_an_answer_with_the_window_out_of_sight_comes_as_a_notification(self):
        swift = app_source.read(Path(status.__file__).parent / "app")
        toast = swift[swift.index("func toast("):swift.index("func notify(")]
        self.assertIn("!window.isVisible || !NSApp.isActive { notify(text) }", toast)
        said = swift[swift.index("func notify("):]
        self.assertIn("askMacOS { granted in if granted { notices.send(text) } }", said[:said.index("\n\t}\n")])

    def test_one_place_asks_macos_and_no_test_app_reaches_it(self):
        """#1090: the notification centre is behind one private type, made only where the app is neither a scratch build nor under --check or --drive, and one
        function says what is asked for: badges too while the number is on, alerts alone while it is off."""
        folder = Path(status.__file__).parent / "app"
        texts = {n: app_source.read(folder, only=n) for n in app_source.names(folder)}
        code = {n: "\n".join(line.split("//")[0] for line in t.splitlines()) for n, t in texts.items()}
        for word in ("UNUserNotificationCenter", "requestAuthorization(", "getNotificationSettings", "UNNotificationRequest("):
            self.assertEqual(["AppPermission.swift"], [n for n, t in code.items() if word in t], word)
        mine = code["AppPermission.swift"]
        real = mine[mine.index("private final class MacNotices"):mine.index("final class StandInNotices")]
        self.assertEqual(mine.count("UNUserNotificationCenter"), real.count("UNUserNotificationCenter"))
        self.assertEqual(["let notices: Notices = checking || scratchApp ? StandInNotices(driveLeave()) : MacNotices()"], [line.strip() for line in mine.splitlines() if "MacNotices()" in line])
        self.assertIn('private let scratchApp = (Bundle.main.bundleIdentifier ?? "").hasSuffix(".scratch")', mine)
        self.assertIn('let checking = CommandLine.arguments.contains("--check") || driving', code["Garrick.swift"])
        everywhere = "\n".join(code.values())
        self.assertEqual(1, everywhere.count("notices.ask("))
        self.assertIn("notices.ask(dockBadge.on ? [.alert, .badge] : [.alert], done)", mine)
        self.assertEqual(2, everywhere.count("askMacOS {"))          # a notice, and the number as it goes on


class TestKindsFromPages(StatusCase):
    """#250: a type Garrick's model does not know, shared by enough pages of one wiki, is a kind of its own."""

    def meetings(self, domains=("Freight", "Customs", "Ports"), more=()):
        m = self.root / "Wikis" / "Meetings" / "wiki"
        for name in domains:
            write(m / "domains" / (name.lower() + ".md"), "---\ntitle: %s\ntype: domain\n---\n" % name)
        for t, names in more:
            for name in names:
                write(m / "notes" / (name.lower() + ".md"), "---\ntitle: %s\ntype: %s\n---\n" % (name, t))
        write(m / "entities" / "fictus.md", "---\ntitle: Fictus Cloud\ntype: entity\n---\n\nSee [[freight]].\n")
        write(m / "entities" / "brightline.md", "---\ntitle: Brightline\ntype: entity\n---\n")
        write(m / "notes" / "memo-1.md", "---\ntitle: Memo one\ntype: memo\n---\n")
        write(m / "notes" / "memo-2.md", "---\ntitle: Memo two\ntype: memo\n---\n")
        write(m / "notes" / "loose.md", "# Loose\n")
        html = self.page()
        data = graph_data(html)
        return html, data, {n.get("N", n["n"]): n for n in data["nodes"]}


    def test_the_legend_says_a_kind_as_a_filter_does(self):
        for word, said in (("domain", "Domains"), ("case study", "Case studies"), ("process", "Processes"),
                           ("person", "People"), ("note", "Other notes"), ("mail", "Mail")):
            self.assertEqual(said, status.plural(word))


# GRAPH_JS with its legend's buttons, the find box and the count beside it
# real enough to press: each step clicks a kind, types, presses a key, clicks
# the count or picks a place, and says which notes the graph draws, which
# kinds are pressed, what the count says, the card open and what is stored.
FILTER_HARNESS = r"""
const vm = require("vm");
const [js, data, chips, saved, steps] = JSON.parse(process.argv[1]);
const any = new Proxy(function () {}, { get: (t, k) => k === Symbol.toPrimitive ? () => 0 : k === "length" ? 0 : any,
                                        apply: () => any, construct: () => any });
const store = Object.assign({}, saved || {});
const attr = function (k, v) { this.attrs[k] = String(v); };
const kinds = chips.map(([k, said]) => ({ dataset: { k: String(k) }, textContent: said, hidden: false, attrs: {}, setAttribute: attr,
                                          classList: { toggle: () => {} }, onclick: null }));
const on = {};
const box = { value: "", addEventListener: (t, fn) => { on[t] = fn; } };
const more = { hidden: true, textContent: "", onclick: null };
const pop = { hidden: true, innerHTML: "", addEventListener: () => {} };
const sel = { value: "", onchange: null, options: [], selectedIndex: 0, className: "",
              parentNode: { querySelectorAll: () => [], classList: { toggle: () => {} } } };
const byId = { "graph-data": { textContent: data }, gfind: box, gfmore: more, gpop: pop };
const ctx = { JSON, String, Array, Object, Math, Date, performance: { now: () => 0 },
              localStorage: { getItem: (k) => (k in store ? store[k] : null), setItem: (k, v) => { store[k] = String(v); } },
              document: new Proxy({}, { get: (t, k) => k === "getElementById" ? (id) => byId[id] || any
                                                       : k === "querySelectorAll" ? (s) => s === ".glegend [data-k]" ? kinds : []
                                                       : k === "querySelector" ? (s) => s === ".gzsel" ? sel
                                                         : (s.match(/^\.glegend \[data-k="(\d+)"\]$/) || [])[1] ? kinds.filter((c) => s.indexOf('"' + c.dataset.k + '"') > 0)[0] : any
                                                       : any }),
              Panel: { esc: (s) => String(s), head: (o) => "<h4>" + o.n + "</h4>", acts: () => "", card: (o) => "<h4>" + o.n + "</h4>" },
              requestAnimationFrame: () => 0, setTimeout: () => 0, addEventListener: () => {},
              matchMedia: () => ({ matches: true }), IntersectionObserver: any, ResizeObserver: any, MutationObserver: any,
              getComputedStyle: () => any, location: any, navigator: any, innerWidth: 800, innerHeight: 600, devicePixelRatio: 1 };
ctx.window = ctx;
vm.createContext(ctx);
vm.runInContext(js, ctx);
const G = ctx.window.GarrickGraph, nodes = JSON.parse(data).nodes;
const look = () => {
  const drawn = nodes.filter((n) => G.focus(n.u)).map((n) => n.N || n.n); G.focus(null);
  const h4 = !pop.hidden && (pop.innerHTML.match(/<h4>(.*?)<\/h4>/) || [])[1];
  return { place: G.place(), drawn: drawn.sort(), pressed: kinds.filter((c) => !c.hidden && c.attrs["aria-pressed"] === "true").map((c) => c.textContent),
           offered: kinds.filter((c) => !c.hidden).map((c) => c.textContent), more: more.hidden ? "" : more.textContent, card: h4 || null,
           box: box.value, store: Object.fromEntries(Object.entries(store).filter(([k]) => k.indexOf("garrick-graph-kinds-") === 0)) };
};
const out = [look()];
for (const [op, arg] of steps) {
  if (op === "click") kinds.filter((c) => c.textContent === arg)[0].onclick();
  else if (op === "type") { box.value = arg; on.input(); }
  else if (op === "key") on.keydown({ key: arg, preventDefault: () => {}, stopPropagation: () => {} });
  else if (op === "more") more.onclick();
  else if (op === "pick") { sel.value = arg; sel.onchange(); }
  out.push(look());
}
process.stdout.write(JSON.stringify(out));
"""


@unittest.skipUnless(shutil.which("node"), "Node is not installed")
class TestTheLegendFiltersAndTheBoxFinds(ExploreCase):
    """#250: each kind in the legend shows or hides it, kept per place; the box finds a note by its name."""

    def setUp(self):
        super().setUp()
        k = self.root / "Wikis" / "Knowledge" / "wiki"
        write(k / "entities" / "fictus-cloud.md", "---\ntitle: Fictus Cloud\ntype: entity\n---\n")
        write(k / "entities" / "orvieto.md", "---\ntitle: Örviéto Labs\ntype: entity\n---\n")
        m = self.root / "Wikis" / "Meetings" / "wiki"
        for name in ("Freight", "Customs", "Ports"):
            write(m / "domains" / (name.lower() + ".md"), "---\ntitle: %s domain\ntype: domain\n---\n" % name)
        write(m / "people" / "jose-perez.md", "---\ntitle: José Pérez\ntype: person\n---\n")

    def run_js(self, *steps, saved=None):
        html = self.page()
        data = re.search(r'<script type="application/json" id="graph-data">(.*?)</script>', html, re.S).group(1)
        legend = html[html.index('class="legend glegend"'):]
        chips = [[int(k), said] for k, said in re.findall(r'data-k="(\d+)" aria-pressed="true"><i[^>]*></i>([^<]+)</button>', legend)]
        done = subprocess.run(["node", "-e", FILTER_HARNESS, json.dumps([EXPLORE_SCRIPTS.GRAPH_JS, data, chips, saved or {}, [list(s) for s in steps]])],
                              capture_output=True, text=True, timeout=60)
        self.assertEqual(0, done.returncode, done.stderr)
        return json.loads(done.stdout)

    def test_a_kind_is_shown_or_hidden_and_kept_for_its_place(self):
        out = self.run_js(("pick", "Knowledge"), ("click", "Concepts"), ("pick", "Work"), ("pick", "Knowledge"),
                          saved={"garrick-graph-kinds-Knowledge": '["concept","entity"]'})
        self.assertEqual(["Concepts", "Entities"], out[1]["pressed"])
        self.assertEqual(["Concepts", "Entities", "Sources"], sorted(out[1]["offered"]))   # every kind the place has
        self.assertEqual(["Fictus Cloud", "resilience", "Örviéto Labs"], out[1]["drawn"])
        self.assertEqual(["Entities"], out[2]["pressed"])                        # entities without concepts
        self.assertEqual(["Fictus Cloud", "Örviéto Labs"], out[2]["drawn"])
        self.assertEqual({"garrick-graph-kinds-Knowledge": '["entity"]'}, out[2]["store"])
        self.assertEqual(["Entities"], out[4]["pressed"])                        # back on the place, as it was left
        out = self.run_js(("pick", "Knowledge"), ("click", "Sources"), saved={"garrick-graph-kinds-Knowledge": '["concept"]'})
        self.assertEqual(["Supply chains", "resilience"], out[2]["drawn"])     # concepts with their sources

    def test_a_place_opens_as_its_old_view_left_it(self):
        core = self.run_js(("pick", "Meetings"), saved={"garrick-graph-mode-Meetings": "core"})[1]
        self.assertEqual(["People"], core["pressed"])                           # its hubs
        self.assertEqual(["Dana Whitlock", "José Pérez"], core["drawn"])
        every = self.run_js(("pick", "Meetings"), saved={"garrick-graph-mode-Meetings": "all"})[1]
        self.assertIn("Domains", every["pressed"])                              # Everything: every kind, those from the pages too
        small = self.run_js(("pick", "Meetings"))[1]
        self.assertEqual(["Meetings", "People"], sorted(small["pressed"]))     # a small place: the model's kinds
        self.assertNotIn("Domains", small["pressed"])                           # a kind from the pages starts hidden
        self.assertIn("Domains", small["offered"])

    def test_the_box_finds_by_name_whatever_the_accents(self):
        out = self.run_js(("pick", "Meetings"), ("type", "j"), ("type", "jose"), ("key", "Enter"), ("type", "ports"),
                          ("more",), ("key", "Escape"), ("pick", "Knowledge"))
        self.assertEqual("", out[2]["more"])                                    # one letter finds nothing
        self.assertEqual("José Pérez", out[4]["card"])                          # Enter opens the first match
        self.assertEqual("1 more in Domains", out[5]["more"])                   # a match in a kind not shown
        self.assertIn("Domains", out[6]["pressed"])                             # and the count shows it
        self.assertIn("Ports domain", out[6]["drawn"])
        self.assertEqual("", out[6]["more"])
        self.assertEqual("", out[7]["box"])                                     # Escape clears
        out = self.run_js(("pick", "Knowledge"), ("type", "orvi"), ("key", "Enter"), ("type", "ORVIETO"), ("pick", "Work"))
        self.assertEqual("Örviéto Labs", out[3]["card"])
        self.assertEqual("", out[5]["box"])                                     # a change of place clears it

    def test_a_linked_note_not_drawn_brings_its_kind(self):
        self.assertIn("if(!ks[m.k]){ks[m.k]=1;keep()}", EXPLORE_SCRIPTS.GRAPH_JS)
        self.assertIn("if(m.z!==zsel){if(!cardZone(m.z))held=true;show(m.z)}", EXPLORE_SCRIPTS.GRAPH_JS)


# GRAPH_JS drawn on a canvas that records its names: a card of a given size,
# a place and the kinds a window stored. The graph settles and fits as it
# would on screen, and the last frame says each name drawn, where, in which
# font and how wide; and, for each step, what the legend and each node's
# colour look like, and what the window keeps. `css` is what the page's
# variables hold, as the theme in use sets them; any other reads #000.
CANVAS_HARNESS = r"""
const vm = require("vm");
const [js, data, saved, W, H, legend, steps, css] = JSON.parse(process.argv[1]);
const any = new Proxy(function () {}, { get: (t, k) => k === Symbol.toPrimitive ? () => 0 : k === "length" ? 0 : any,
                                        apply: () => any, construct: () => any });
const store = Object.assign({}, saved || {});
let names = [], fills = [];
const g = { font: "", measureText: (t) => ({ width: t.length * (/12px/.test(g.font) ? 7 : 6) }),
            fillText: (t, x, y) => names.push([t, x, y, g.font, g.measureText(t).width]),
            clearRect: () => { names = []; fills = []; }, fill: () => fills.push(g.fillStyle) };
["setTransform", "beginPath", "moveTo", "lineTo", "stroke", "arc", "strokeText"].forEach((k) => { g[k] = () => {}; });
const rect = () => ({ left: 0, top: 0, width: W, height: H });
const wrap = { getBoundingClientRect: rect, querySelector: () => null };
const cv = { getContext: () => g, parentNode: wrap, getBoundingClientRect: rect, addEventListener: () => {}, dataset: {},
             classList: { add: () => {}, remove: () => {}, toggle: () => {} }, setPointerCapture: () => {} };
const sel = { value: "", onchange: null, options: [], selectedIndex: 0, className: "",
              parentNode: { querySelectorAll: () => [], classList: { toggle: () => {} } } };
const chip = (c) => Object.assign(c, { hidden: !!c.hidden, attrs: {}, cls: {}, dataset: c.dataset || {},
  setAttribute(k, v) { this.attrs[k] = String(v); }, classList: { toggle: (k, on) => { c.cls[k] = !!on; } } });
const kinds = (legend.kinds || []).map(([k, said]) => chip({ dataset: { k: String(k) }, textContent: said }));
const byId = { "graph-data": { textContent: data }, gcv: cv, gpop: { hidden: true, innerHTML: "", addEventListener: () => {} } };
let queue = [];
const ctx = { JSON, String, Array, Object, Math, Date, performance: { now: () => 0 },
              localStorage: { getItem: (k) => (k in store ? store[k] : null), setItem: (k, v) => { store[k] = String(v); },
                              removeItem: (k) => { delete store[k]; } },
              document: new Proxy({}, { get: (t, k) => k === "getElementById" ? (id) => id in byId ? byId[id] : any
                                                       : k === "querySelectorAll" ? (s) => s === ".glegend [data-k]" ? kinds : []
                                                       : k === "querySelector" ? (s) => s === ".gzsel" ? sel : any : any }),
              Panel: any, requestAnimationFrame: (fn) => queue.push(fn), setTimeout: () => 0, addEventListener: () => {},
              matchMedia: () => ({ matches: true }), ResizeObserver: any, MutationObserver: any,
              IntersectionObserver: function (cb) { this.observe = () => cb([{ isIntersecting: true }]); },
              getComputedStyle: () => ({ getPropertyValue: (k) => (css && k in css ? css[k] : "#000") }),
              location: any, navigator: any, devicePixelRatio: 1 };
ctx.window = ctx;
vm.createContext(ctx);
vm.runInContext(js, ctx);
let t = 0;
const settle = () => { for (let i = 0; i < 4000 && queue.length; i++) { const q = queue; queue = []; q.forEach((fn) => fn(t += 16)); } };
const nodes = JSON.parse(data).nodes, G = ctx.window.GarrickGraph;
const look = () => { const drawn = nodes.filter((n) => G.focus(n.u)); G.focus(null); settle();
  return { names, fills: drawn.map((n, i) => [n.N || n.n, fills[i]]),
           kinds: kinds.filter((c) => !c.hidden).map((c) => c.textContent), store: Object.assign({}, store) }; };
settle();
const out = [look()];
for (const [op, arg] of steps || []) {
  if (op === "pick") { sel.value = arg; sel.onchange(); }
  out.push(look());
}
process.stdout.write(JSON.stringify(out));
"""


def overlaps(names):
    """The pairs of drawn names whose boxes cover each other, the box as names() measures it."""
    boxes = [(t, x, y, x + w, y + (14 if f.startswith("600") else 13)) for t, x, y, f, w in names]
    return [(a[0], b[0]) for i, a in enumerate(boxes) for b in boxes[i + 1:]
            if a[1] < b[3] and b[1] < a[3] and a[2] < b[4] and b[2] < a[4]]


def run_canvas(html, saved=None, size=(900, 520), steps=(), css=None):
    data = graph_data_text(html)
    legend = {"kinds": [[int(k), said] for k, said in re.findall(r'data-k="(\d+)" aria-pressed="true"><i[^>]*></i>([^<]+)</button>', html)]}
    done = subprocess.run(["node", "-e", CANVAS_HARNESS, json.dumps([EXPLORE_SCRIPTS.GRAPH_JS, data, saved or {}, size[0], size[1], legend,
                                                                    [list(s) for s in steps], css or {}])],
                          capture_output=True, text=True, timeout=120)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def graph_data_text(html):
    return re.search(r'<script type="application/json" id="graph-data">(.*?)</script>', html, re.S).group(1)


@unittest.skipUnless(shutil.which("node"), "Node is not installed")
class TestEveryKindDrawnIsNamed(ExploreCase):
    """#252: a kind turned on in the legend is named at any zoom, after projects and hubs, the most linked first."""

    def setUp(self):
        super().setUp()
        m = self.root / "Wikis" / "Meetings" / "wiki"
        self.entities = ["Entity %02d" % i for i in range(40)]
        for i, name in enumerate(self.entities):
            links = " ".join("[[e%02d]]" % j for j in range(i + 1, min(40, i + 1 + (6 if i < 5 else 1))))
            write(m / "entities" / ("e%02d.md" % i), "---\ntitle: %s\ntype: entity\n---\n\n%s\n" % (name, links))
        for i, name in enumerate(("Ada Moss", "Bo Lind", "Cy Hart")):
            write(m / "people" / ("p%d.md" % i), "---\ntitle: %s\ntype: person\n---\n\nKnows [[e%02d]] and [[e%02d]].\n" % (name, i, i + 10))

    def test_a_kind_turned_on_is_named_without_zooming_in(self):
        out = run_canvas(self.page(), {"garrick-graph-place": "Meetings", "garrick-graph-kinds-Meetings": '["entity"]'})[0]
        said = [n[0] for n in out["names"]]
        self.assertGreater(len(set(said) & set(self.entities)), 10, said)     # where there is room, at the scale that fits them all
        self.assertEqual([], overlaps(out["names"]))

    def test_hubs_first_then_the_most_linked(self):
        html = self.page()
        out = run_canvas(html, {"garrick-graph-place": "Meetings", "garrick-graph-kinds-Meetings": '["person","entity"]'},
                         size=(640, 360))[0]
        said = [n[0] for n in reversed(out["names"])]                          # drawn least wanted first
        people = [n for n in said if n not in self.entities]
        self.assertTrue({"Ada Moss", "Bo Lind", "Cy Hart"} <= set(people), said)  # people keep their priority
        self.assertEqual(people, said[:len(people)])
        ents = [n for n in said if n in self.entities]
        self.assertTrue(ents, said)                                              # entities fill the room left
        data = graph_data(html)
        on = {i for i, n in enumerate(data["nodes"]) if n["z"] == "Meetings" and n["n"] in self.entities + people}
        deg = {}
        # people and entities are both hubs of Meetings (#320), so with only them shown the joins are drawn too
        for a, b in [e[:2] for e in data["edges"] + data["ce"]]:
            if a in on and b in on:
                for i in (a, b):
                    deg[data["nodes"][i]["n"]] = deg.get(data["nodes"][i]["n"], 0) + 1
        self.assertEqual("Entity 04", max(self.entities, key=lambda n: (deg.get(n, 0), -self.entities.index(n))))
        self.assertEqual(sorted(ents, key=lambda n: (-deg.get(n, 0), self.entities.index(n))), ents)   # the most linked placed first
        self.assertEqual([], overlaps(out["names"]))

    def test_a_note_in_a_project_is_named_and_its_card_keeps_what_it_resumes(self):
        write(self.root / "Zones" / "Work" / "Acme Review" / "Threads" / "Pricing" / "Call notes.md", "# Call notes\n")
        html = self.page(launchers=("finder", "claude"))
        self.assertEqual("Pricing", next(n for n in graph_data(html)["nodes"] if n["n"] == "Call notes")["lw"])
        out = run_canvas(html, {"garrick-graph-place": "Work", "garrick-graph-kinds-Work": '["project","thread","note"]'})[0]
        self.assertIn("Call notes", [n[0] for n in out["names"]])
        self.assertTrue(all(isinstance(n[1], (int, float)) and isinstance(n[4], (int, float)) for n in out["names"]), out["names"])
        self.assertNotIn("n.lw||(n.lw={})", EXPLORE_SCRIPTS.GRAPH_JS)                   # a name's widths kept apart from it (tw)
        self.assertIn("lw=n.tw||(n.tw={})", EXPLORE_SCRIPTS.GRAPH_JS)

    def test_names_stay_cheap_on_a_crowded_graph(self):
        # Measured in Node on 2,000 notes drawn: 6.6 ms a frame trying every name, 2.3 ms trying BIG of the rest.
        self.assertNotIn("scale>1.4", EXPLORE_SCRIPTS.GRAPH_JS)
        self.assertIn("||e[0]===4&&++tried>BIG){n.lp=-1;return}", EXPLORE_SCRIPTS.GRAPH_JS)     # a note off the card is not counted


@unittest.skipUnless(shutil.which("node"), "Node is not installed")
class TestExploreNeedsNoObsidian(ExploreCase):
    """#292: every place is coloured by its kinds, with or without Obsidian; Settings › Explore has no colour switch."""

    def setUp(self):
        super().setUp()
        obsidian(self.root / "Zones" / "Work", groups=[("[type:project]", 0xFF0000), ("path:Birch Entry", 0x00FF00)])
        self.html = self.page()
        self.data = graph_data(self.html)

    def test_a_zone_in_a_vault_takes_its_kinds_colours(self):
        kind = {n["n"]: self.data["colors"][n["k"]] for n in self.data["nodes"] if n["z"] == "Work"}
        for saved in ({}, {"garrick-graph-obsidian": "1"}):                     # what the old switch saved is ignored
            out = run_canvas(self.html, dict(saved, **{"garrick-graph-place": "Work"}))[0]
            self.assertTrue(out["fills"])
            self.assertEqual({n: kind[n] for n, _ in out["fills"]}, dict(out["fills"]))
            self.assertTrue(out["kinds"])
            self.assertNotIn("garrick-graph-obsidian", out["store"])           # and dropped from the window
        legend = self.html[self.html.index('class="legend glegend"'):self.html.index('id="gsum"')]
        self.assertNotIn("data-g", legend)
        first = legend[:legend.index("</div>")]                                # one row: kinds, then the two states
        self.assertLess(first.index("</button>"), first.index("Next action late"))
        self.assertLess(first.index("Next action late"), first.index("Parked"))

    def test_a_wiki_looks_as_it_did(self):
        obsidian(self.root, groups=[("[type:meeting]", 0x123456)])
        out = run_canvas(self.page(), {"garrick-graph-place": "Meetings"})[0]
        kind = {n.get("N", n["n"]): self.data["colors"][n["k"]] for n in self.data["nodes"] if n["z"] == "Meetings"}
        self.assertTrue(out["fills"])
        self.assertEqual({n: kind[n] for n, _ in out["fills"]}, dict(out["fills"]))


class TestSettingsFromTheMenu(unittest.TestCase):
    """#34: Settings… in the menu bar menu and a cog in the panel's footer, between Open Garrick and Quit."""

    swift = app_source.read(Path(status.__file__).parent / "app")

    def test_the_menu_and_the_panel_match(self):
        s = self.swift
        menu = s[s.index('let open = NSMenuItem(title: "Open Garrick"'):s.index('menu.addItem(quit)')]
        self.assertLess(menu.index('"Open Garrick"'), menu.index('"Settings…", action: #selector(showSettings(_:))'))
        self.assertLess(menu.index('"Settings…"'), menu.index('"Quit Garrick"'))
        self.assertIn('show(settings, symbol("gearshape"))', menu)
        foot = s[s.index('.help("Open Garrick")'):s.index('.help("Quit Garrick")')]
        self.assertIn('Button { model.perform(model.openSettings) } label: { Image(systemName: "gearshape") }', foot)
        self.assertIn('.help("Settings")', foot)
        self.assertIn("m.openSettings = { [weak self] in self?.showSettings() }", s)

    def test_the_click_is_never_lost(self):
        s = self.swift
        show = s[s.index("@objc func showSettings("):s.index("// Coming forward builds nothing")]
        self.assertLess(show.index("showWindow()"), show.index("openSettings(nil)"))           # the window first, as Open Garrick
        self.assertNotIn("pageLoaded", show)          # 0.96.0, P6e: Settings is the app's, so no page load is waited for
        menu = s[s.index("@objc func openSettings(_ sender: Any?)"):]
        menu = menu[:menu.index("\n\t}")]
        self.assertIn('liveSend(["type": "reread", "documents": ["settings"]])', menu)       # with no document yet, the helper is asked again
        self.assertNotIn("StatusSettings", s)                                                  # never the page's dialog


class TestThePanelSearchesEveryZone(StatusCase):
    """#338: with words in the panel's field it looks through every zone, the
    zone in view first; with the field empty it lists the zone in view alone."""

    swift = app_source.read(Path(status.__file__).parent / "app")


    def test_a_search_lists_every_zone_with_a_match_and_an_empty_field_one(self):
        s = self.swift
        fill = s[s.index("func fillPanel("):s.index("m.inbox = inbox()")]
        self.assertIn("m.zones = shownZones().map(panelZone)", fill)                  # the zone in view, as before
        self.assertIn("m.everywhere = m.zones + every.filter", fill)                  # every other zone after it
        self.assertIn("@Published var everywhere: [PanelZone] = []", s)
        listed = s[s.index("func listed() -> [PanelZone]"):s.index("// Return opens the first thread")]
        self.assertIn("guard !query.isEmpty else { return model.zones }", listed)
        self.assertIn("model.everywhere.filter { !shown($0.rows, zone: $0.name).isEmpty }", listed)    # only zones with a match
        self.assertIn("ForEach(listed()) { zone in", s)
        self.assertNotIn("ForEach(model.zones)", s)
        self.assertIn('if !query.isEmpty && listed().isEmpty {', s)
        self.assertIn('Text("Nothing matches")', s)                                    # only when no zone matches
        first = s[s.index("func first() -> (() -> Void)?"):s.index("func awake(")]
        self.assertIn("let rows = zones.flatMap { shown($0.rows, zone: $0.name) }", first)         # Return opens a match in any zone
        self.assertIn("m.zones.reduce(0)", s)                                         # the height is the zone in view's


class TestWhereTheChoicesLive(StatusCase):
    """Each zone's colour and icon, and Opening a thread, are committed with
    the workspace in System/garrick-settings.json, and every reader reads them
    through garrick_lib's accessor (#81)."""

    SETTINGS = Path("System") / "garrick-settings.json"

    def build_main(self):
        out = self.jobs / "page.html"
        with contextlib.redirect_stdout(io.StringIO()):
            status.main(["--workspace", str(self.root), "--out", str(out)])
        return out.read_text(encoding="utf-8")


    def test_every_reader_reads_the_same_file(self):
        """The page, the settings request, the Mac app and the cmux desk: the
        generated file is nobody's path any more."""
        pa = REPO / "extras" / "status" / "page_action.py"
        swift = app_source.read(REPO / "extras" / "status" / "app")
        self.assertIn('appendingPathComponent("System/garrick-settings.json")', swift)
        for path in (REPO / "extras" / "status" / "status.py", pa, REPO / "extras" / "status" / "ask.py",
                     REPO / "extras" / "cmux" / "desk.py"):
            with self.subTest(file=path.name):
                text = path.read_text(encoding="utf-8")
                self.assertNotIn("status-settings.json", text)
                self.assertNotIn("System/generated/status-settings", text)
        self.assertNotIn("status-settings.json", swift)


class TestWhatALaunchSays(StatusCase):
    """Every launcher reports what it achieved, and no launcher replaces the
    clipboard without saying so in the same breath. The page says only that it
    is opening; the host, which alone knows how it went, says what opened.
    Issue #104."""

    SWIFT = REPO / "extras" / "status" / "app" / "Garrick.swift"

    def swift(self):
        return app_source.read(self.SWIFT.parent)


    def test_the_apps_menu_and_panel_open_claude_as_the_page_does(self):
        swift = self.swift()
        acts = swift[swift.index("func acts(_ r: [String: Any])"):swift.index("// The menu: a field")]
        self.assertNotIn('["cli"]', acts)
        self.assertNotIn('["oc"]', acts)
        run = swift[swift.index("func run(_ a: [String: Any])"):swift.index("// A row's icon, kept visible")]
        self.assertNotIn('"verb": "continue"', run)
        self.assertIn("return launch(k, f, phrase:", run)

    def test_the_app_says_what_a_launcher_did_in_these_words(self):
        swift = self.swift()
        for sentence in ('” typed in. Press Enter to send it.',                 # Claude: the phrase is in the session, not sent
                         '. The clipboard now holds “',                          # Codex and cmux: replaced, and said
                         '; paste it to resume.',
                         ' in Finder. Nothing was copied; the phrase that resumes it is “',
                         '. The phrase that resumes it is “',                    # a failure still names the phrase
                         'Starting Claude, then opening ',                       # while a cold Claude loads
                         '. This takes a few seconds.',
                         'Claude did not say its window was ready within forty seconds. Opened ',
                         'if the session came up empty, the phrase that resumes it is “'):
            self.assertIn(sentence, swift, sentence)
        self.assertIn('let claudeReadyMark = "boot: done"', swift)
        self.assertIn("let claudeReadyCeiling: TimeInterval = 40", swift)
        self.assertIn("let claudeReadyFallback: TimeInterval = 15", swift)

    def test_a_cold_claude_is_started_and_waited_for(self):
        swift = self.swift()
        claude = swift[swift.index('case "claude", "codex":'):swift.index('case "cmux":\n\t\t\treturn openInCmux')]
        self.assertIn('if app == "claude" && NSRunningApplication.runningApplications(withBundleIdentifier: claudeBundle).isEmpty {', claude)
        self.assertIn("startClaude(url, name: name, phrase: phrase)", claude)
        self.assertIn('if app == "claude" { return sendToClaude(url, name: name, phrase: phrase, window: nil) }', claude)   # running: at once
        self.assertNotIn("return NSWorkspace.shared.open(url)", claude)                       # never the bare link again
        start = swift[swift.index("func startClaude("):swift.index("// Whether the page says the desk")]
        self.assertLess(start.index("let from = claudeLogSize()"), start.index("openApplication(at: app"))
        self.assertIn("toast(startingClaude(name))", start)                                   # said before the wait
        self.assertIn("let window = awaitClaudeWindow(from: from)", start)
        wait = swift[swift.index("func awaitClaudeWindow("):swift.index("\n}\n", swift.index("func awaitClaudeWindow("))]
        self.assertIn("sleep(claudeReadyFallback)", wait)                                      # no log: the fixed delay
        self.assertIn("while waited < claudeReadyCeiling {", wait)
        self.assertIn("contains(claudeReadyMark)", wait)
        self.assertIn("return .late", wait)                                                    # and it always ends

    def test_the_clipboard_is_replaced_in_one_place_and_said(self):
        swift = self.swift()
        launch = swift[swift.index("func launch(_ app: String"):swift.index("func sendToClaude(")]
        # Codex copies only when its link was refused, through GarrickSession.open(), and the toast says so (#652, #682).
        codex = launch[launch.index('case "claude", "codex":'):launch.index('case "cmux":')]
        self.assertIn("let took = GarrickSession.open(url, prompt: phrase", codex)
        self.assertIn("copy: { self.copyText($0) })", codex)
        self.assertIn("the clipboard now holds “\\(phrase)”. Paste it into a new session.", codex)
        self.assertEqual(1, launch.count("copyText("))               # cmux copies in openInCmux(), after its open
        cmux = app_source.member(swift, "func openInCmux(")
        self.assertLess(cmux.index("guard error == nil"), cmux.index("self.copyText(phrase)"))
        self.assertIn('self.toast(self.opened("cmux", folder.lastPathComponent, phrase), alsoNotify: false)', cmux)
        # Finder takes neither, so nothing is copied and the phrase is named instead.
        self.assertNotIn("copyText", launch[launch.index('case "finder":'):])
        self.assertIn("Nothing was copied; the phrase that resumes it is", swift)
        # A launch's own phrase is never copied twice: the handler leaves it to the launcher.
        self.assertIn('if let text = body["copy"] as? String, !text.isEmpty, body["launch"] == nil {', swift)

    def test_no_launcher_route_passes_without_saying_what_it_did(self):
        # Every arm of the switch reports, and so does every failure in it.
        swift = self.swift()
        launch = swift[swift.index("func launch(_ app: String"):swift.index("func sendToClaude(")]
        for arm, says in (('case "claude", "codex":', ('opened("Codex"', "GarrickSession.make(key: app")),
                          ('case "cmux":', ("openInCmux(folder.path, phrase: phrase)",)),
                          ('case "finder":', ("showedInFinder(folder.lastPathComponent, phrase)",))):
            body = launch[launch.index(arm):]
            for said in says:
                self.assertIn(said, body[:body.index("\n\t\tcase ") if "\n\t\tcase " in body else len(body)], arm)
        self.assertIn('toast(notOpened("Claude", name, phrase))', swift)
        self.assertIn('toast(window == .late ? claudeWasLate(name, phrase) : opened("Claude", name, phrase)', swift)

    def test_the_docs_hold_a_scenario_for_every_launcher_and_host_state(self):
        # What cannot be driven from this suite is written down instead, one row
        # per launcher and host state, in docs/reference/app-launchers.md.
        page = (REPO / "docs" / "reference" / "app-launchers.md").read_text(encoding="utf-8")
        table = page[page.index("### What each launcher does"):]
        table = table[:table.index("\n\n", table.index("|"))]
        rows = [r.strip("| ").split(" | ") for r in table.splitlines() if r.startswith("| *") or r.startswith("| ")]
        states = {(r[0].strip(), r[1].strip()) for r in rows if len(r) >= 3}
        for launcher in ("*Claude*", "*Codex*", "*Open in cmux*", "*Reveal in Finder*"):
            self.assertTrue([s for s in states if launcher in s[0]], launcher)
        # one row for each app since 0.80.0 (#682): a new session through its link, never the command-line route
        for state in ("Installed, running, and its version takes the `claude` link", "Not running"):
            self.assertIn(("*Claude*", state), states, state)
        for state in ("The app does not take the link", "Installed, but too old to take the link", "Not installed"):
            self.assertIn(("*Claude* or *Codex*", state), states, state)
        self.assertNotIn("*Open in Claude*", table)
        self.assertNotIn("*New session in", table)
        self.assertIn("boot: done", page)                      # the mark the wait watches for
        self.assertIn("forty seconds", page)                   # and the ceiling, in words


