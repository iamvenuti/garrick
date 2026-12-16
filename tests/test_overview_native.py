"""The Overview the app draws whole (0.91.0, N1): what can be held without a window.

The app cases run in a scratch app on a Mac:

    python3 tools/app_check.py --only "the app draws"

Here: that the app hides the page's web view over its own Overview rather than hiding the page's cards one by one, that the page is told nothing to hide,
that each card has its grip, Move to and Hide, and that the lists' switch of 0.90.1 is gone.

    cd tests && python3 -m unittest test_overview_native
"""

import ast
import importlib.util
import inspect
import sys
import unittest
from pathlib import Path

import app_source

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "extras" / "status" / "app"
OVERVIEW = app_source.read(APP, only="AppOverview.swift")
TODO = app_source.read(APP, only="AppTodo.swift")
BRIDGE = app_source.read(APP, only="AppBridge.swift")
WORK = app_source.read(APP, only="AppWork.swift")
SOURCES = (APP / "sources.txt").read_text(encoding="utf-8")
sys.path.insert(0, str(ROOT / "tools"))
spec = importlib.util.spec_from_file_location("app_check", ROOT / "tools" / "app_check.py")
CHECK = importlib.util.module_from_spec(spec)
spec.loader.exec_module(CHECK)
import app_check_retired  # noqa: E402
RETIRED = app_check_retired.RETIRED


class TheAppDrawsTheWholeOverview(unittest.TestCase):
    def test_the_file_is_built_into_the_app(self):
        self.assertIn("AppOverview.swift", SOURCES.split())

    def test_the_web_view_is_hidden_over_the_overview_and_back_without_the_helper(self):
        self.assertNotIn("web.isHidden", TODO)                 # 0.97.0 (P7b): no web view to hide
        self.assertIn('nativeWork.pane.isHidden = !(enabled && nativeWork.enabled && name == "overview")', TODO)

    def test_the_page_is_told_to_hide_no_card_and_the_lists_have_no_switch(self):
        for never in ("GarrickWorkList", "GarrickThreadsList", "GarrickWaitingList"):
            self.assertNotIn(never, BRIDGE)
        self.assertNotIn("--worklists", WORK + TODO + BRIDGE)
        self.assertNotIn("toggle('appwork'", WORK)
        self.assertNotIn("--worklists", (ROOT / "tools" / "app_check.py").read_text(encoding="utf-8"))

    def test_no_tool_starts_the_app_with_an_argument_the_drive_does_not_take(self):
        takes = set(inspect.signature(CHECK.Drive.__init__).parameters)
        for tool in sorted((ROOT / "tools").glob("*.py")):
            for node in ast.walk(ast.parse(tool.read_text(encoding="utf-8"))):
                if isinstance(node, ast.Call) and getattr(node.func, "attr", getattr(node.func, "id", "")) == "Drive":
                    for k in node.keywords:
                        self.assertIn(k.arg, takes, "%s line %d" % (tool.name, node.lineno))

    def test_every_card_has_a_grip_a_move_to_and_a_hide(self):
        for ident in ("overview-grip-", "overview-move-", "overview-hide-", "overview-card-"):
            self.assertIn('"%s" + id' % ident, OVERVIEW)
        self.assertIn("Move to", OVERVIEW)
        self.assertIn("DropDelegate", OVERVIEW)

    def test_the_cards_are_the_three_the_page_has_and_start_here_and_the_graph(self):
        self.assertIn('let overviewCardIds = ["start", "waiting-now", "your-work", "threads", "graph"]', OVERVIEW)

    def test_one_scroll_area_holds_every_card(self):
        self.assertEqual(1, OVERVIEW.count("ScrollView {"))

    def test_a_thought_the_page_still_holds_is_shown_once_with_copy_and_close(self):
        self.assertIn("struct ThoughtLeftView", OVERVIEW)
        self.assertIn("if let t = o.thought { ThoughtLeftView(o: o, text: t) }", OVERVIEW)
        self.assertNotIn("garrick-thought", WORK)             # 0.97.0 (decision 3): the page's storage is never read; the app's own copy is
        self.assertIn('defaults.string(forKey: kThought)', WORK)
        self.assertIn("NSPasteboard.general.setString(t, forType: .string)", WORK)
        self.assertNotIn("setItem('garrick-thought'", WORK)

    def test_every_card_the_page_places_on_the_overview_is_drawn(self):
        status = (ROOT / "extras" / "status" / "status.py").read_text(encoding="utf-8")
        i = status.index('overview = section("overview"')
        block = status[i:i + 700]
        self.assertIn("THOUGHT_LEFT", block)                       # the thought, drawn as ThoughtLeftView
        for card in ("waiting-now", "your-work", "threads", "start", "graph"):
            self.assertIn('"%s"' % card, OVERVIEW)

    def test_n3_the_column_is_at_most_1200_points_and_centred_and_two_columns_need_room_for_both(self):
        self.assertIn("let overviewColumn: CGFloat = 1200", OVERVIEW)
        self.assertIn("g.size.width - 2 * overviewPad >= 2 * overviewColumnLeast + overviewGap", OVERVIEW)      # 0.91.1 (#790): two columns need 560 points each, the cap stays 1200
        self.assertIn(".frame(maxWidth: .infinity)", OVERVIEW)
        self.assertIn('.accessibilityIdentifier("overview-content-" + id).reportFrame("overview-content-" + id)', OVERVIEW)

    def test_the_picture_of_the_window_leaves_out_a_page_that_is_not_on_it(self):
        drive = app_source.read(APP, only="AppDrive.swift")
        self.assertNotIn("self.web", drive)                    # 0.97.0 (P7b): there is no page on the window to leave out

    def test_the_cases_are_listed_and_the_lists_off_cases_are_gone(self):
        names = [n for n, _ in CHECK.CASES]
        for want in ("the app draws the whole Overview and the page's own is back without the helper",
                     "the app draws the whole Overview on 70 pieces of work",
                     "a card moved, hidden or dragged stays so after a rebuild and a restart"):
            self.assertIn(want, names)
        retired = [r[0] for r in RETIRED]          # 0.97.0 (P7e): these two went with the page, each with its reason
        for gone in ("the page's own Park and Wake buttons are still the app's", "a thought left in the page shows once at the top of the Overview"):
            self.assertIn(gone, retired)
        self.assertEqual([], [n for n in names if n.startswith("with the lists off")])
        self.assertFalse(hasattr(CHECK, "lists_are_off"))


if __name__ == "__main__":
    unittest.main()
