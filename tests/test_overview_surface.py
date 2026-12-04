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


def measures(**more):
    """What a window that is one surface measures: no scroll area, the web view under the tab row, each card shown once, each with its grip."""
    cards = [{"id": i, "shown": True, "grip": True, "move": True, "hide": True} for i in ("waiting-now", "your-work", "threads", "context")]
    m = {"window": [1400, 900], "scrolls": [], "web": (36.0, 864.0), "tabrow": (0.0, 36.0), "gap": 0.0, "lists": 0,
         "page": {"tab": "overview", "cards": cards, "needs": 17, "work": "70 pieces, most recent first"},
         "showings": {c["id"]: 1 for c in cards}, "native": {"waiting-now": False, "your-work": False, "threads": False}, "state": {}}
    m.update(more)
    return m


class TheMeasuresAreHeldAndEachFaultIsNamed(unittest.TestCase):
    def test_a_window_that_is_one_surface_has_no_fault(self):
        self.assertEqual([], CHECK.one_surface_faults(measures()))

    def test_a_second_scroll_area_is_a_fault(self):
        faults = CHECK.one_surface_faults(measures(scrolls=[("NSScrollView", 36, 558)]))
        self.assertEqual(1, len(faults))
        self.assertIn("scroll area", faults[0])

    def test_a_web_view_lower_than_the_tab_row_is_a_fault_and_one_point_is_not(self):
        self.assertEqual([], CHECK.one_surface_faults(measures(gap=1.0)))
        self.assertEqual([], CHECK.one_surface_faults(measures(gap=-1.0)))
        faults = CHECK.one_surface_faults(measures(gap=558.0, web=(594.0, 306.0)))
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
        self.assertTrue(any("web view" in f for f in CHECK.one_surface_faults(measures(web=None, gap=None))))
        self.assertTrue(any("tab row" in f for f in CHECK.one_surface_faults(measures(tabrow=None, gap=None))))
        self.assertTrue(CHECK.one_surface_faults(measures(gap=None)))

    def test_a_missing_named_card_and_a_page_off_the_overview_are_faults(self):
        m = measures()
        m["page"]["cards"] = [c for c in m["page"]["cards"] if c["id"] != "threads"]
        del m["showings"]["threads"]
        self.assertTrue(any("no card threads" in f for f in CHECK.one_surface_faults(m)))
        m = measures()
        m["page"]["tab"] = "todo"
        self.assertTrue(any("not the Overview" in f for f in CHECK.one_surface_faults(m)))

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
