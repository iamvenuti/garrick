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

    def test_a_window_with_no_page_has_no_tab_to_read(self):
        m = measures()
        del m["page"]["tab"]                 # 0.97.0 (P7e): overview_measures gives the page no tab, as there is no page
        self.assertEqual([], CHECK.one_surface_faults(m))
        m["page"]["tab"] = "todo"
        self.assertTrue(any("not the Overview" in f for f in CHECK.one_surface_faults(m)))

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

    def test_the_case_measures_twice_and_no_page_loads_again(self):
        # 0.97.0 (P7e): the third measure, after the page loaded again, went with the page; the window is still measured twice to settle
        src = inspect.getsource(CHECK.case_the_overview_is_one_surface) + inspect.getsource(CHECK.g2_measure_once)
        self.assertNotIn("location.reload()", src)
        self.assertNotIn("d.js(", src)
        self.assertEqual(src.count("overview_measures(d)"), 2)

    def test_the_case_waits_for_the_helper_and_swallows_nothing(self):
        src = inspect.getsource(CHECK.case_the_overview_is_one_surface) + inspect.getsource(CHECK.g2_measure_once)
        self.assertIn('wait_helper(d, "work")', src)
        self.assertNotIn("except AssertionError", src)
        self.assertNotIn("pass", src.replace("passes", ""))

    def test_the_seed_the_case_names_is_the_seed_it_holds(self):
        self.assertEqual((17, 70), (CHECK.G1_NEEDS, CHECK.G1_WORK))
        seed = load("app_seed_overview")
        self.assertEqual({"work": 70, "needs": 17, "zones": ["Work", "Birch", "Personal"], "late": 3, "questions": 14}, seed.facts())

    def test_the_case_reads_the_window_at_1400_by_900_and_is_registered_with_its_seed(self):
        src = inspect.getsource(CHECK.case_the_overview_is_one_surface) + inspect.getsource(CHECK.g2_measure_once)
        self.assertEqual(((1400, 900), (2560, 1440)), CHECK.G2_SIZES)
        self.assertIn("width=size[0], height=size[1]", src)
        self.assertEqual("overview", CHECK.case_the_overview_is_one_surface.seed)
        self.assertIn("the Overview is one surface", [n for n, _ in CHECK.CASES])

    def test_the_case_compares_no_pixels(self):
        src = (inspect.getsource(CHECK.case_the_overview_is_one_surface) + inspect.getsource(CHECK.overview_measures) + inspect.getsource(CHECK.one_surface_faults)
               + inspect.getsource(CHECK.native_card_faults) + inspect.getsource(CHECK.ax_cards) + inspect.getsource(CHECK.tree_measures))
        for word in ("pixel", "PIL", "hashlib", "filecmp", "read_bytes"):
            self.assertNotIn(word, src)
        self.assertIn('"windowshot"', src)       # the picture is taken to be looked at


def native_tree(*extra, window=(1400.0, 900.0), head=True, scrolls=None, graphs=(), webs=(), web_hidden=True, inside=()):
    """A window whose Overview is the app's own (0.91.0): the tab row, the head under it, one scroll area from the head's bottom to the window's bottom, the main
    web view hidden, the graph card's web view (if any) a card on the scroll area."""
    w, h = window
    top = 72.0 if head else 36.0
    nodes = [node("NSView", 0.0, h, width=w, depth=0),
             node("NSHostingView", 0.0, 36.0, width=w, role="tabrow")]
    if head:
        nodes.append(dict(node("NSHostingView", 36.0, 36.0, width=w), ident="app-head"))
    nodes.append(dict(node("NSScrollView", top, h - top, width=w, scroll=True), ident="overview-scroll"))
    nodes.extend(inside)                                  # views the scroll area holds (depth over its own)
    nodes.append(node("WKWebView", top, h - top, width=w, role="web", hidden=web_hidden))
    for box in graphs:
        nodes.append(dict(node("WKWebView", box[0], box[1] - box[0], left=box[2], width=box[3] - box[2], depth=3), ident="overview-graph"))
    for box in webs:
        nodes.append(node("WKWebView", box[0], box[1] - box[0], left=box[2], width=box[3] - box[2], depth=3))
    return {"width": w, "height": h, "nodes": nodes + list(extra), "ax": []}


def ax(ident, top, left, width, height):
    return {"ident": ident, "label": "", "role": "", "top": top, "left": left, "width": width, "height": height}


def native_ax(ids=("waiting-now", "your-work", "threads"), lacking=None):
    out = []
    for i, cid in enumerate(ids):
        top = 80.0 + i * 220.0
        out.append(ax("overview-card-" + cid, top, 100.0, 1200.0, 200.0))
        for part, x in (("grip", 110.0), ("move", 1000.0), ("hide", 1100.0)):
            if lacking != (cid, part):
                out.append(ax("overview-%s-%s" % (part, cid), top + 5.0, x, 40.0, 24.0))
    return out


def with_content(items, inset=14.0, width=1200.0):
    out = list(items)
    for e in items:
        if e["ident"].startswith("overview-card-"):
            out.append(ax("overview-content-" + e["ident"][len("overview-card-"):], e["top"] + 40.0, e["left"] + inset, width - 2 * inset, e["height"] - 50.0))
    return out


def native_measures(t=None, graph=None, **kw):
    t = t or native_tree()
    t = dict(t, ax=kw.pop("ax_list", native_ax()))
    m = CHECK.tree_measures(t)
    m["page"] = {"tab": "overview", "cards": [], "needs": 0, "work": ""}
    m["axcards"] = CHECK.ax_cards(m)
    m["showings"] = {cid: 1 for cid in m["axcards"]}
    m["native"] = {}
    m["graph"] = graph
    m["visible"] = [cid for cid in m["axcards"] if cid != "graph"]
    m["hosts"] = [c["box"] for c in m["axcards"].values()]
    m["page"]["bar"] = False
    m.update(kw)
    return m


class G2TheNativeOverviewIsMeasured(unittest.TestCase):
    def test_a_native_overview_of_one_scroll_area_under_the_head_has_no_fault(self):
        self.assertEqual([], CHECK.one_surface_faults(native_measures()))
        self.assertEqual([], CHECK.one_surface_faults(native_measures(native_tree(window=(2560.0, 1440.0)), ax_list=[dict(e, left=e["left"] + 580.0) for e in native_ax()]), (2560, 1440)))

    def test_without_a_head_the_native_overview_is_a_fault(self):
        faults = CHECK.one_surface_faults(native_measures(native_tree(head=False)))
        self.assertTrue(any("no app head" in f for f in faults), faults)

    def test_m4_a_second_head_or_the_pages_own_head_beside_the_apps_is_a_fault(self):
        faults = CHECK.one_surface_faults(native_measures(heads=2))
        self.assertTrue(any("2 app heads" in f for f in faults), faults)
        m = native_measures()
        m["page"]["bar"] = True
        self.assertTrue(any("page's own head is shown" in f for f in CHECK.one_surface_faults(m)))

    def test_h1_a_native_window_with_no_card_or_one_card_is_a_fault_with_the_graph_off_or_on(self):
        for graph in ("off", "on"):
            ids = () if graph == "off" else ("graph",)
            m = native_measures(graph=graph, ax_list=native_ax(ids), visible=[])
            faults = CHECK.one_surface_faults(m)
            for need in CHECK.NAMED_CARDS:
                self.assertTrue(any("no card %s" % need in f for f in faults), (graph, need, faults))
                self.assertTrue(any("card %s is shown 0 times" % need in f for f in faults), (graph, need, faults))
            one = native_measures(graph=graph, ax_list=native_ax(("waiting-now",) + ids), visible=["waiting-now"])
            faults = CHECK.one_surface_faults(one)
            self.assertTrue(any("no card your-work" in f for f in faults) and any("no card threads" in f for f in faults), faults)
        # the page's hidden cards never stand for the window's own: a page that lists all three, none on the window
        m = native_measures(ax_list=[], visible=[])
        m["page"]["cards"] = [{"id": c, "shown": False, "grip": True, "move": True, "hide": True} for c in CHECK.NAMED_CARDS]
        self.assertTrue(any("no card threads" in f for f in CHECK.one_surface_faults(m)))

    def test_h1_a_card_the_app_lists_and_the_window_lacks_or_the_reverse_is_a_fault_and_an_unread_list_too(self):
        m = native_measures(visible=["waiting-now", "your-work", "threads", "start"])
        self.assertTrue(any("card start is shown 0 times" in f for f in CHECK.one_surface_faults(m)))
        m = native_measures(visible=["waiting-now", "your-work"])
        self.assertTrue(any("does not list it as shown" in f for f in CHECK.one_surface_faults(m)))
        m = native_measures(visible=None)
        self.assertTrue(any("did not say which cards" in f for f in CHECK.one_surface_faults(m)))

    def test_h2_a_card_reported_where_no_view_of_the_window_is_a_fault(self):
        m = native_measures(hosts=[h for h in native_measures()["hosts"][:2]])
        faults = CHECK.one_surface_faults(m)
        self.assertTrue(any("no view of the window is there" in f for f in faults), faults)
        shifted = native_measures(hosts=[(a + 30.0, b + 30.0, c, d) for a, b, c, d in native_measures()["hosts"]])
        self.assertTrue(any("no view of the window is there" in f for f in CHECK.one_surface_faults(shifted)))
        self.assertEqual([], CHECK.one_surface_faults(native_measures(hosts=[(a + 1.0, b + 1.0, c, d) for a, b, c, d in native_measures()["hosts"]])))

    def test_m1_a_card_drawn_twice_native_is_a_fault(self):
        m = native_measures()
        m["hosts"] = m["hosts"] + [(5000.0, 5200.0, 100.0, 1300.0)]
        faults = CHECK.one_surface_faults(m)
        self.assertTrue(any("a card drawn twice" in f for f in faults), faults)
        stack = native_measures()
        stack["hosts"] = stack["hosts"] + [(80.0, 700.0, 100.0, 1300.0)]          # a stack's drop target holds the cards it stacks: no fault
        self.assertEqual([], CHECK.one_surface_faults(stack))
        placed = native_measures(places={"top": ["waiting-now"], "left": ["your-work", "threads"], "right": ["threads"]})
        self.assertTrue(any("threads in 2 places" in f for f in CHECK.one_surface_faults(placed)))
        self.assertEqual([], CHECK.one_surface_faults(native_measures(places={"top": ["waiting-now"], "left": ["your-work", "threads"], "right": []})))

    def test_m1_the_tree_reads_the_views_around_each_card(self):
        inside = [node("_PlatformDraggingDestinationView", 100.0, 200.0, left=100.0, width=1200.0, depth=5),
                  node("_PlatformDraggingDestinationView", 100.0, 200.0, left=100.0, width=1200.0, depth=5)]
        m = CHECK.tree_measures(native_tree(inside=inside))
        self.assertEqual([(100.0, 300.0, 100.0, 1300.0)] * 2, m["hosts"])

    def test_m2_a_view_over_the_native_overview_is_a_fault_and_its_own_parts_and_the_head_are_none(self):
        stray = native_tree(node("NSView", 200.0, 300.0, left=300.0, width=400.0, depth=1))
        m = CHECK.tree_measures(stray)
        self.assertEqual(1, len(m["strays"]), m["strays"])
        faults = CHECK.one_surface_faults(native_measures(stray))
        self.assertTrue(any("over the native Overview" in f for f in faults), faults)
        own = native_tree(inside=[node("NSView", 200.0, 300.0, left=300.0, width=400.0, depth=4)])
        self.assertEqual([], CHECK.tree_measures(own)["strays"])
        self.assertEqual([], CHECK.tree_measures(native_tree())["strays"])

    def test_m2_a_second_scroll_area_with_the_overviews_own_box_is_a_fault_and_two_tagged_ones_are_two(self):
        twin = native_tree(node("NSScrollView", 70.0, 830.0, scroll=True, depth=3))
        faults = CHECK.one_surface_faults(native_measures(twin))
        self.assertTrue(any("besides the Overview's own" in f for f in faults), faults)
        tagged = native_tree(dict(node("NSScrollView", 70.0, 830.0, scroll=True, depth=3), ident="overview-scroll"))
        faults = CHECK.one_surface_faults(native_measures(tagged))
        self.assertTrue(any("2 native Overview scroll areas" in f for f in faults), faults)

    def test_m3_the_graph_card_web_view_lies_inside_the_graph_card(self):
        ids = ("waiting-now", "your-work", "threads", "graph")
        card = [e for e in native_ax(ids) if e["ident"] == "overview-card-graph"][0]
        top, left = card["top"], card["left"]
        inside = native_tree(graphs=[(top + 30.0, top + 190.0, left + 10.0, left + 1190.0)])
        self.assertEqual([], CHECK.one_surface_faults(native_measures(inside, graph="on", ax_list=native_ax(ids))))
        for box in ((top + 30.0, top + 400.0, left + 10.0, left + 1190.0), (top + 30.0, top + 190.0, left - 80.0, left + 1190.0), (top + 30.0, top + 90.0, left + 10.0, left + 1190.0)):
            faults = CHECK.one_surface_faults(native_measures(native_tree(graphs=[box]), graph="on", ax_list=native_ax(ids)))
            self.assertTrue(any("not inside the graph card" in f or "only" in f for f in faults), (box, faults))

    def test_a_0910_build_that_draws_the_pages_overview_fails_where_the_older_pages_pass(self):
        page = measures()
        self.assertEqual([], CHECK.one_surface_faults(page))
        self.assertTrue(any("no native Overview" in f for f in CHECK.one_surface_faults(page, require_native=True)))

    def test_a_second_scroll_area_is_a_fault(self):
        faults = CHECK.one_surface_faults(native_measures(native_tree(node("NSScrollView", 200.0, 300.0, scroll=True, depth=3))))
        self.assertTrue(any("scroll area" in f and "besides" in f for f in faults), faults)

    def test_a_web_view_under_the_native_overview_is_a_fault_and_a_graph_card_is_not(self):
        faults = CHECK.one_surface_faults(native_measures(native_tree(web_hidden=False)))
        self.assertTrue(any("page's web view" in f for f in faults), faults)
        faults = CHECK.one_surface_faults(native_measures(native_tree(webs=[(300.0, 600.0, 100.0, 700.0)])))
        self.assertTrue(any("web view" in f and "other than the graph card" in f for f in faults), faults)
        ok = native_tree(graphs=[(750.0, 930.0, 110.0, 1290.0)])
        self.assertEqual([], CHECK.one_surface_faults(native_measures(ok, graph="on", ax_list=native_ax(("waiting-now", "your-work", "threads", "graph")))))

    def test_n3_a_centred_column_of_1200_whose_cards_content_reaches_the_edge_has_no_fault(self):
        self.assertEqual([], CHECK.one_surface_faults(native_measures(ax_list=with_content(native_ax()))))

    def test_n3_a_card_wider_than_a_column_a_short_content_and_an_off_centre_column_are_faults(self):
        wide = [dict(e, width=1300.0, left=50.0) if e["ident"] == "overview-card-threads" else e for e in native_ax()]
        self.assertTrue(any("more than a column" in f for f in CHECK.one_surface_faults(native_measures(ax_list=wide))))
        short = CHECK.one_surface_faults(native_measures(ax_list=with_content(native_ax(), inset=60.0)))
        self.assertTrue(any("does not reach its card's edge" in f for f in short), short)
        off = [dict(e, left=e["left"] + 40.0) for e in native_ax()]
        self.assertTrue(any("not centred" in f for f in CHECK.one_surface_faults(native_measures(ax_list=off))))

    def test_the_graph_card_is_there_when_on_and_gone_when_off(self):
        ok = native_tree(graphs=[(300.0, 600.0, 100.0, 700.0)])
        faults = CHECK.one_surface_faults(native_measures(native_tree(), graph="on"))
        self.assertTrue(any("graph card is on" in f for f in faults), faults)
        faults = CHECK.one_surface_faults(native_measures(ok, graph="off", ax_list=native_ax(("waiting-now", "your-work", "threads", "graph"))))
        self.assertTrue(any("graph card is off" in f for f in faults), faults)
        self.assertEqual([], CHECK.one_surface_faults(native_measures(native_tree(), graph="off")))

    def test_the_content_top_is_the_heads_bottom_within_one_point(self):
        t = native_tree()
        for n in t["nodes"]:
            if n.get("ident") == "overview-scroll":
                n["top"] = 74.5
                n["height"] = 900.0 - 74.5
        faults = CHECK.one_surface_faults(native_measures(t))
        self.assertTrue(any("head" in f and "bottom" in f for f in faults), faults)
        for n in t["nodes"]:
            if n.get("ident") == "overview-scroll":
                n["top"] = 72.8
                n["height"] = 900.0 - 72.8
        self.assertEqual([], CHECK.one_surface_faults(native_measures(t)))

    def test_a_head_not_under_the_tab_row_is_a_fault(self):
        t = native_tree()
        for n in t["nodes"]:
            if n.get("ident") == "app-head":
                n["top"] = 50.0
        self.assertTrue(any("head's top" in f for f in CHECK.one_surface_faults(native_measures(t))))

    def test_a_native_overview_short_of_the_window_is_a_fault(self):
        t = native_tree()
        for n in t["nodes"]:
            if n.get("ident") == "overview-scroll":
                n["height"] = 700.0
        self.assertTrue(any("bottom" in f for f in CHECK.one_surface_faults(native_measures(t))))

    def test_a_card_without_its_grip_move_or_hide_is_a_fault_and_one_outside_its_card_is_none(self):
        for part in ("grip", "move", "hide"):
            m = native_measures(ax_list=native_ax(lacking=("threads", part)))
            self.assertTrue(any("threads" in f and "lacks" in f for f in CHECK.one_surface_faults(m)), part)
        outside = native_ax()
        outside[1]["top"] = 5000.0                       # the grip of the first card, far from its card
        self.assertTrue(any("waiting-now" in f and "lacks" in f for f in CHECK.one_surface_faults(native_measures(ax_list=outside))))

    def test_a_card_shown_twice_native_and_page_or_not_at_all_is_a_fault(self):
        m = native_measures()
        m["page"]["cards"] = [{"id": "waiting-now", "shown": True, "grip": True, "move": True, "hide": True}]
        m["showings"]["waiting-now"] = 2
        self.assertTrue(any("waiting-now" in f and "2 times" in f for f in CHECK.one_surface_faults(m)))
        m = native_measures(ax_list=native_ax(("waiting-now", "your-work")))
        self.assertTrue(any("no card threads" in f for f in CHECK.one_surface_faults(m)))

    def test_an_unreadable_native_measure_fails(self):
        t = native_tree()
        t["nodes"] = [n for n in t["nodes"] if n["role"] != "tabrow"]
        self.assertTrue(any("tab row" in f for f in CHECK.one_surface_faults(native_measures(t))))
        m = native_measures(ax_list=[])
        self.assertTrue(any("no card waiting-now" in f for f in CHECK.one_surface_faults(m)))

    def test_a_window_of_another_size_is_a_fault(self):
        faults = CHECK.one_surface_faults(native_measures(), (2560, 1440))
        self.assertTrue(any("not 2560 by 1440" in f for f in faults), faults)

    def test_the_picture_goes_by_size_and_card_setting(self):
        base = Path("/tmp/x")
        fx = type("F", (), {"base": base})()
        old = CHECK.G1_SHOT["path"]
        try:
            CHECK.G1_SHOT["path"] = None
            self.assertEqual(base / "g2-1400x900.png", CHECK.g2_shot(base, fx, (1400, 900), None))
            self.assertEqual(base / "g2-2560x1440-graph-on-reloaded.png", CHECK.g2_shot(base, fx, (2560, 1440), "on", "-reloaded"))
            CHECK.G1_SHOT["path"] = "/tmp/out/shots"
            self.assertEqual(Path("/tmp/out/shots/g2-1400x900-graph-off.png"), CHECK.g2_shot(base, fx, (1400, 900), "off"))
            CHECK.G1_SHOT["path"] = "/tmp/out/g2.png"
            self.assertEqual(Path("/tmp/out/g2-1400x900.png"), CHECK.g2_shot(base, fx, (1400, 900), None))
        finally:
            CHECK.G1_SHOT["path"] = old

    def test_only_an_app_that_does_not_know_the_overview_command_is_read_as_older(self):
        self.assertTrue(CHECK.app_is_older({"id": 3, "error": "unknown command overview"}))
        for said in ({"id": 3, "error": "no tab"}, {"id": 3, "places": {}, "visible": []}, {"id": 3, "error": None}, {}, None):
            self.assertFalse(CHECK.app_is_older(said), said)

    def test_this_releases_app_always_knows_the_overview_command(self):
        # So no window of this release's app, whatever it draws, is read as an older app's: the command is compiled in and reached before the dialogs' own.
        self.assertIn("AppDriveOverview.swift", app_source.names(APP))
        self.assertIn("if driveOverview(op, command, id) { return true }", app_source.read(APP, only="AppDialogs.swift"))
        self.assertIn('guard op == "overview" ||', app_source.read(APP, only="AppDriveOverview.swift"))

    def test_the_case_holds_every_app_but_an_older_one_to_the_native_overview_and_the_graph_states(self):
        src = inspect.getsource(CHECK.case_the_overview_is_one_surface)
        self.assertIn('older = app_is_older(d.ask("overview"))', src)
        self.assertIn("require_native=not older", src)
        self.assertIn("(None,) if older else G2_GRAPH", src)
        self.assertNotIn("require_native=False", src)

    def test_an_older_apps_window_is_read_for_0900s_three_faults_and_0901s_page_has_none(self):
        # What 0.90.0's app showed on the 70-piece seed: the lists' own scroll area over the page, the web view 558 points under the tab row, and, once the
        # page had loaded again, Waiting on you now twice. 0.90.1's page under the same reading has no fault.
        box = node("NSHostingView", 36.0, 558.0, role="lists")
        old = tree(node("HostingScrollView", 36.0, 558.0, depth=2, scroll=True), lists=box, web=node("WKWebView", 594.0, 306.0, role="web"))
        twice = dict(measures(old)["showings"], **{"waiting-now": 2})
        faults = CHECK.one_surface_faults(measures(old, showings=twice, native={"waiting-now": True}), require_native=False)
        for reason in ("scroll area besides the web view", "558.0 points from the tab row's bottom", "the card waiting-now is shown 2 times"):
            self.assertTrue(any(reason in f for f in faults), (reason, faults))
        self.assertFalse(any("native Overview" in f for f in faults), faults)
        self.assertEqual([], CHECK.one_surface_faults(measures(), require_native=False))

    def test_the_case_runs_both_sizes_by_default_and_takes_one_by_argument(self):
        src = inspect.getsource(CHECK.case_the_overview_is_one_surface)
        self.assertIn("G2_SIZES", src)
        self.assertIn("G2_ONLY", src)
        self.assertIn("--g2-size", inspect.getsource(CHECK.main))


class TheDriveReadsTheWindowsViews(unittest.TestCase):
    def test_the_windowshot_command_draws_the_window_and_the_web_view_and_writes_one_file(self):
        body = DRIVE[DRIVE.index('case "windowshot":'):DRIVE.index('case "rows":')]
        for want in ("takeSnapshot", "cacheDisplay", ".png", "path"):
            self.assertIn(want, body)
        for never in ("screencapture", "CGWindowListCreateImage", "makeKey", "orderFront"):
            self.assertNotIn(never, body)

    def test_the_viewtree_command_walks_the_content_view_and_changes_nothing(self):
        body = DRIVE[DRIVE.index('case "viewtree":'):DRIVE.index('case "windowshot":')]
        for want in ("window.contentView", '"scroll": v is NSScrollView', "isHidden", '"tabrow"', '"lists"', "accessibilityIdentifier", "accessibilityChildren"):
            self.assertIn(want, body)
        self.assertNotIn('"web"', body)                  # 0.97.0 (P7b): the window holds no web view to name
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
        # what the app draws the Overview from: the helper's documents (no build writes a page since 0.98.0, P7j)
        sys.path.insert(0, str(ROOT / "extras" / "status"))
        try:
            import live
        finally:
            sys.path.remove(str(ROOT / "extras" / "status"))
        import datetime as dt
        b = live.Builder(cls.ws, cls.ws / "System" / "jobs", live.Readers(cls.ws), live.Inputs(),
                         live.Clock(dt.datetime.now().isoformat(timespec="seconds")))
        cls.work, cls.waiting = b.build("work"), b.build("waiting")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_it_has_70_pieces_of_work_and_17_needs_and_three_zones(self):
        self.assertEqual(70, len(self.work["rows"]))
        self.assertEqual(17, len(self.waiting["all"]))
        zones = sorted(p.name for p in (self.ws / "Zones").iterdir() if p.is_dir())
        self.assertEqual(["Birch", "Personal", "Work"], zones)
        for zone in zones:
            threads = list((self.ws / "Zones" / zone).glob("*/Threads/*/*.md"))
            self.assertGreater(len(threads), 10, zone)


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
