"""The Overview is one surface (0.90.1, #780, G1): what can be held without a window.

The app cases run in a scratch app on a Mac:

    python3 tools/app_check.py --only "Overview is one surface"      # G1: 1400 by 900 points, 70 pieces of work, 17 needs

Here: the seed workspace (70 pieces of work, 17 needs, threads in three zones, invented names), the measures the case
holds and the faults it names, that it compares no pixels, and that the drive's `viewtree` command only reads.

    cd tests && python3 -m unittest test_overview_surface
"""

import importlib.util
import inspect
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import app_source

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / "tools"
APP = ROOT / "extras" / "status" / "app"
SWIFT = app_source.read(APP)
WORK = app_source.read(APP, only="AppWork.swift")
DRIVE = app_source.read(APP, only="AppDrive.swift")


def load(name):
    sys.path.insert(0, str(TOOLS))
    try:
        spec = importlib.util.spec_from_file_location(name, TOOLS / (name + ".py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    finally:
        sys.path.remove(str(TOOLS))


CHECK = load("app_check")


def member(source, signature):
    start = source.index(signature)
    return source[start:source.index("\n\t}\n", start) + 4]


def node(cls, top, height, left=0.0, width=1400.0, role="", depth=1, hidden=False, scroll=False):
    return {"class": cls, "role": role, "depth": depth, "top": top, "left": left, "width": width, "height": height, "hidden": hidden, "scroll": scroll}


def tree(*extra, window=(1400.0, 900.0), web=None, tabrow=None, lists=None):
    """A window of one surface as the drive's viewtree would say it: the content view, the tab row, a hidden lists box, a hidden Todo tab, the web view
    from the tab row's bottom to the window's bottom. `extra` nodes are added; `web`, `tabrow` and `lists` replace those nodes (None for the default)."""
    w, h = window
    nodes = [node("NSView", 0.0, h, width=w, depth=0),
             tabrow or node("NSHostingView", 0.0, 36.0, width=w, role="tabrow"),
             lists or node("NSHostingView", 36.0, 0.0, width=w, role="lists", hidden=True),
             node("NSHostingView", 36.0, h - 36.0, width=w, role="todo", hidden=True),
             web or node("WKWebView", 36.0, h - 36.0, width=w, role="web")]
    return {"width": w, "height": h, "nodes": nodes + list(extra)}


def measures(t=None, showings=None, **more):
    """What a window that is one surface measures: no scroll area, the web view under the tab row and down to the window's bottom, each card shown once, each with its grip."""
    m = CHECK.tree_measures(t or tree())
    cards = [{"id": i, "shown": True, "grip": True, "move": True, "hide": True} for i in ("waiting-now", "your-work", "threads", "context")]
    m["page"] = {"tab": "overview", "cards": cards, "needs": 17, "work": "70 pieces, most recent first"}
    m["showings"] = showings or {c["id"]: 1 for c in cards}
    m["native"] = {"waiting-now": False, "your-work": False, "threads": False}
    m["state"] = {}
    m.update(more)
    return m


class TheMeasuresAreHeldAndEachFaultIsNamed(unittest.TestCase):
    def test_a_window_that_is_one_surface_has_no_fault(self):
        self.assertEqual([], CHECK.one_surface_faults(measures()))

    def test_a_second_scroll_area_is_a_fault(self):
        faults = CHECK.one_surface_faults(measures(tree(node("HostingScrollView", 36.0, 558.0, scroll=True))))
        self.assertTrue(any("scroll area" in f for f in faults), faults)

    def test_a_web_view_lower_than_the_tab_row_is_a_fault_and_one_point_is_not(self):
        self.assertEqual([], CHECK.one_surface_faults(measures(tree(web=node("WKWebView", 37.0, 863.0, role="web")))))
        self.assertEqual([], CHECK.one_surface_faults(measures(tree(web=node("WKWebView", 35.0, 865.0, role="web")))))
        lower = tree(web=node("WKWebView", 594.0, 306.0, role="web"))
        faults = CHECK.one_surface_faults(measures(lower))
        self.assertTrue(any("558" in f and "tab row" in f for f in faults), faults)

    def test_a_card_shown_twice_or_not_at_all_is_a_fault(self):
        m = measures()
        m["showings"]["waiting-now"] = 2
        self.assertTrue(any("waiting-now" in f and "2 times" in f for f in CHECK.one_surface_faults(m)))
        m["showings"]["waiting-now"] = 0
        self.assertTrue(any("waiting-now" in f and "0 times" in f for f in CHECK.one_surface_faults(m)))

    def test_a_card_without_its_grip_move_or_hide_is_a_fault(self):
        for lacking in ("grip", "move", "hide"):
            m = measures()
            m["page"]["cards"][1][lacking] = False
            self.assertTrue(any("your-work" in f and "lacks" in f for f in CHECK.one_surface_faults(m)), lacking)

    def test_a_measure_that_cannot_be_read_fails_the_case(self):
        gone = tree()
        gone["nodes"] = [n for n in gone["nodes"] if n["role"] != "web"]
        self.assertTrue(any("web view" in f for f in CHECK.one_surface_faults(measures(gone))))
        gone = tree()
        gone["nodes"] = [n for n in gone["nodes"] if n["role"] != "tabrow"]
        self.assertTrue(any("tab row" in f for f in CHECK.one_surface_faults(measures(gone))))
        hidden = tree(web=node("WKWebView", 36.0, 864.0, role="web", hidden=True))
        self.assertTrue(any("web view" in f for f in CHECK.one_surface_faults(measures(hidden))))

    def test_a_missing_named_card_and_a_page_off_the_overview_are_faults(self):
        m = measures()
        m["page"]["cards"] = [c for c in m["page"]["cards"] if c["id"] != "threads"]
        del m["showings"]["threads"]
        self.assertTrue(any("no card threads" in f for f in CHECK.one_surface_faults(m)))
        m = measures()
        m["page"]["tab"] = "todo"
        self.assertTrue(any("not the Overview" in f for f in CHECK.one_surface_faults(m)))

    def test_a_window_that_is_not_1400_by_900_is_a_fault(self):
        for size in ((1200.0, 800.0), (1400.0, 760.0), (1402.5, 900.0)):
            faults = CHECK.one_surface_faults(measures(tree(window=size)))
            self.assertTrue(any("not 1400 by 900" in f for f in faults), (size, faults))
        self.assertEqual([], CHECK.one_surface_faults(measures(tree(window=(1400.5, 899.5)))))

    def test_a_web_view_that_stops_short_of_the_window_bottom_is_a_fault(self):
        short = tree(web=node("WKWebView", 36.0, 700.0, role="web"))
        faults = CHECK.one_surface_faults(measures(short))
        self.assertTrue(any("bottom" in f for f in faults), faults)

    def test_a_web_view_that_does_not_fill_the_width_is_a_fault(self):
        for web in (node("WKWebView", 36.0, 864.0, left=0.0, width=1000.0, role="web"), node("WKWebView", 36.0, 864.0, left=120.0, width=1280.0, role="web")):
            faults = CHECK.one_surface_faults(measures(tree(web=web)))
            self.assertTrue(any("width" in f for f in faults), faults)

    def test_a_view_over_the_web_view_is_a_fault_whatever_it_is(self):
        for cover in (node("NSView", 400.0, 200.0, left=100.0, width=300.0), node("NSHostingView", 36.0, 120.0), node("NSVisualEffectView", 800.0, 100.0, width=400.0)):
            faults = CHECK.one_surface_faults(measures(tree(cover)))
            self.assertTrue(any("over the web view" in f for f in faults), (cover["class"], faults))

    def test_a_hidden_or_empty_view_or_one_beside_the_web_view_is_no_fault(self):
        quiet = (node("NSView", 400.0, 200.0, hidden=True), node("NSView", 400.0, 0.0), node("NSView", 0.0, 36.0, width=300.0))
        self.assertEqual([], CHECK.one_surface_faults(measures(tree(*quiet))))

    def test_a_lists_box_over_the_web_view_is_both_a_scroll_area_and_an_overlap(self):
        box = node("NSHostingView", 36.0, 558.0, role="lists")
        faults = CHECK.one_surface_faults(measures(tree(node("HostingScrollView", 36.0, 558.0, depth=2, scroll=True), lists=box)))
        self.assertTrue(any("scroll area" in f for f in faults), faults)
        self.assertTrue(any("over the web view" in f for f in faults), faults)

    def test_a_visible_page_card_with_a_drawn_native_list_is_two_showings(self):
        page = {"cards": [{"id": "waiting-now", "shown": True}, {"id": "your-work", "shown": False}, {"id": "threads", "shown": True}]}
        state = {"enabled": True, "needsDrawn": True, "rows": 70, "threadsDrawn": False}
        said, native = CHECK.card_showings(page, state, 558.0)
        self.assertEqual({"waiting-now": 2, "your-work": 1, "threads": 1}, said)
        self.assertTrue(native["waiting-now"] and native["your-work"] and not native["threads"])
        # a model that says it draws, with no box on the window, is no showing; and an app with the lists off draws none
        self.assertEqual({"waiting-now": 1, "your-work": 0, "threads": 1}, CHECK.card_showings(page, state, 0)[0])
        self.assertEqual({"waiting-now": 1, "your-work": 0, "threads": 1}, CHECK.card_showings(page, {"enabled": False, "needsDrawn": True, "rows": 70}, 558.0)[0])
        m = measures(showings=said)
        self.assertTrue(any("waiting-now" in f and "2 times" in f for f in CHECK.one_surface_faults(m)))

    def test_a_long_list_of_overlaps_is_named_by_its_count_and_three_of_them(self):
        many = [node("NSView", 100.0 + i, 20.0) for i in range(40)]
        faults = [f for f in CHECK.one_surface_faults(measures(tree(*many))) if "over the web view" in f]
        self.assertEqual(1, len(faults))
        self.assertIn("40 other views", faults[0])
        self.assertLess(len(faults[0]), 600)

    def test_the_case_measures_again_after_the_page_loads_again(self):
        src = inspect.getsource(CHECK.case_the_overview_is_one_surface)
        self.assertIn("location.reload()", src)
        self.assertIn("after the page loaded again", src)
        self.assertGreaterEqual(src.count("overview_measures(d)"), 3)       # twice before, once after

    def test_the_case_waits_for_the_helper_and_swallows_nothing(self):
        src = inspect.getsource(CHECK.case_the_overview_is_one_surface)
        self.assertIn('wait_helper(d, "work")', src)
        self.assertNotIn("except AssertionError", src)
        self.assertNotIn("pass", src.replace("passes", ""))

    def test_the_seed_the_case_names_is_the_seed_it_holds(self):
        self.assertEqual((17, 70), (CHECK.G1_NEEDS, CHECK.G1_WORK))
        seed = load("app_seed_overview")
        self.assertEqual({"work": 70, "needs": 17, "zones": ["Work", "Birch", "Personal"], "late": 3, "questions": 14}, seed.facts())

    def test_the_case_reads_the_window_at_1400_by_900_and_is_registered_with_its_seed(self):
        src = inspect.getsource(CHECK.case_the_overview_is_one_surface)
        self.assertIn("width=1400, height=900", src)
        self.assertEqual("overview", CHECK.case_the_overview_is_one_surface.seed)
        self.assertIn("the Overview is one surface", [n for n, _ in CHECK.CASES])

    def test_the_case_compares_no_pixels(self):
        src = inspect.getsource(CHECK.case_the_overview_is_one_surface) + inspect.getsource(CHECK.overview_measures) + inspect.getsource(CHECK.one_surface_faults)
        for word in ("pixel", "PIL", "hashlib", "filecmp", "read_bytes"):
            self.assertNotIn(word, src)
        self.assertIn('"windowshot"', src)       # the picture is taken to be looked at


class TheDriveReadsTheWindowsViews(unittest.TestCase):
    def test_the_windowshot_command_draws_the_window_and_the_web_view_and_writes_one_file(self):
        body = DRIVE[DRIVE.index('case "windowshot":'):DRIVE.index('case "rows":')]
        for want in ("takeSnapshot", "cacheDisplay", ".png", "path"):
            self.assertIn(want, body)
        for never in ("screencapture", "CGWindowListCreateImage", "makeKey", "orderFront"):
            self.assertNotIn(never, body)

    def test_the_viewtree_command_walks_the_content_view_and_changes_nothing(self):
        body = DRIVE[DRIVE.index('case "viewtree":'):DRIVE.index('case "windowshot":')]
        for want in ("window.contentView", '"scroll": v is NSScrollView', "isHidden", '"web"', '"tabrow"', '"lists"', "WKWebView"):
            self.assertIn(want, body)
        for never in ("evaluateJavaScript", "setFrame", "isHidden =", "makeKey", "layout()"):
            self.assertNotIn(never, body)


class TheSeedIsMadeOfInventedNamesAndHoldsItsNumbers(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        seed = load("app_seed_overview")
        cls.ws = Path(cls.tmp.name) / "ws"
        env = seed.seed_env(Path(cls.tmp.name) / "home")
        cls.said = seed.make(cls.ws, env)
        cls.page = (cls.ws / "System" / "generated" / "status.html").read_text(encoding="utf-8")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_it_has_70_pieces_of_work_and_17_needs_and_three_zones(self):
        self.assertIn("70 pieces, most recent first", self.page)
        self.assertEqual(17, self.page.count('class="wrow wneed"'))
        zones = sorted(p.name for p in (self.ws / "Zones").iterdir() if p.is_dir())
        self.assertEqual(["Birch", "Personal", "Work"], zones)
        for zone in zones:
            threads = list((self.ws / "Zones" / zone).glob("*/Threads/*/*.md"))
            self.assertGreater(len(threads), 10, zone)

    def test_the_page_draws_each_overview_card_with_its_grip(self):
        for card in ("waiting-now", "your-work", "threads"):
            m = re.search(r'<details class="card[^"]*" id="%s".*?</summary>' % card, self.page, re.S)
            self.assertIsNotNone(m, card)
            for part in ('class="grip"', 'class="totab"', 'class="hide"'):
                self.assertIn(part, m.group(0), card)

    def test_it_names_only_invented_projects(self):
        seed = load("app_seed_overview")
        hubs = [p.name for p in self.ws.glob("Zones/*/*") if p.is_dir() and (p / (p.name + ".md")).is_file()]
        self.assertEqual(50, len(hubs))
        for name in hubs:
            self.assertTrue(any(name.startswith(stem + " ") for stem in seed.STEMS), name)

    def test_the_seed_refuses_a_folder_that_exists(self):
        done = subprocess.run([sys.executable, str(TOOLS / "app_seed_overview.py"), "--target", str(self.ws)], capture_output=True, text=True)
        self.assertEqual(2, done.returncode)


if __name__ == "__main__":
    unittest.main()
