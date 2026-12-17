"""Explore's page inside the Overview's card (0.91.1, #791 and #797): in card mode the page draws the graph and its controls and nothing
else, and tells the app when the pointer is over a part of it that scrolls. The app's side is held by tools/app_check.py.

    cd tests && python3 -m unittest test_explore_card
"""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

sys.dont_write_bytecode = True

from test_status import StatusCase, status  # noqa: E402
import fake_cmux  # noqa: E402
import importlib.util  # noqa: E402

# Explore's page and its rules: explore.py and explore_page.py; status.py draws no page since 0.98.0 (P7j).
_spec = importlib.util.spec_from_file_location("garrick_explore_card", str(Path(__file__).resolve().parent.parent / "extras" / "status" / "explore.py"))
EX = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(EX)
XP = EX.status_mod()

TOOLS = Path(__file__).resolve().parent.parent / "tools"


def setUpModule():
    fake_cmux.start()


def tearDownModule():
    fake_cmux.stop()


PROBE = """(function(){var t=[].filter.call(document.querySelectorAll('h1,h2,h3,h4'),function(e){return e.getClientRects().length&&/^\\s*Explore\\s*$/.test(e.textContent)}).length;
var w=document.querySelector('.gwrap').getBoundingClientRect(),x=getComputedStyle(document.querySelector('.exview'));
return JSON.stringify({titles:t,pad:x.paddingTop,wrap:w.height,view:window.innerHeight,frame:getComputedStyle(document.querySelector('.exview>details.card')).borderTopWidth})})()"""


class ExploreCardMode(StatusCase):
    def page(self, **kw):
        return EX.page(self.root, now=self.now, launchers=())

    def test_the_rules_for_the_card_hide_the_title_the_frame_and_the_margin(self):
        css = XP.EXPLORE_CSS
        for rule in ("html.excard .exview{padding:0", "html.excard .exview>details.card>summary{display:none}", "border:0", ".gwrap{flex:1 1 0"):
            self.assertIn(rule, css)

    def test_the_details_panel_in_the_card_sits_at_the_right_and_never_covers_more_than_half(self):
        # #806: the card's panel is its own rule, at the right, 264 points or half the graph's width, as high as the graph less its margins; the narrow-page
        # sheet (`.gpop` at 820 points) no longer decides it, and a graph under about 520 points wide gets a bottom sheet of 45% at most.
        css = XP.EXPLORE_CSS
        self.assertIn("html.excard .exview .gpop{left:auto;right:10px;top:10px;bottom:auto;width:min(264px,50%);max-height:calc(100% - 20px)}", css)
        self.assertIn("@media (max-width:520px){html.excard .exview .gpop{left:10px;right:10px;top:auto;bottom:10px;width:auto;max-height:45%}}", css)
        self.assertNotIn("calc(100vh - 140px)", css)                 # the height that lifted the narrow rule's cap
        self.assertIn(".exview .gpop{max-height:calc(100% - 20px)}", css)           # Explore's own window is as it was
        self.assertLess(css.index("html.excard .exview .gpop{left:auto"), css.index("@media (max-width:520px)"))

    def test_the_window_has_no_card_rules_applied_without_the_class(self):
        page = self.page()
        self.assertNotIn('class="excard"', page)                      # the app sets it, before the first paint, as a user script
        self.assertIn(".exview>details.card>summary{pointer-events:none", page)

    def test_the_page_tells_the_app_when_the_pointer_is_over_a_part_that_scrolls(self):
        js = XP.EXPLORE_JS
        self.assertIn("window.GarrickExploreCard", js)
        for part in ("explore:{scroll:s}", "scrollHeight>e.clientHeight", "'mousemove'", "top:p.scrollTop<=0"):
            self.assertIn(part, js)

    def test_in_a_headless_shell_the_card_draws_one_graph_and_no_title(self):
        sys.path.insert(0, str(TOOLS))
        import render
        try:
            render.find_browser()
        except render.NoBrowser:
            self.skipTest("no headless shell")
        import first_paint
        page = Path(self._tmp.name) / "explore.html"
        page.write_text(self.page(), encoding="utf-8")
        with first_paint.Browser() as b:
            b.before("document.documentElement.classList.add('excard');window.GarrickExploreCard=true")
            b.load(page.as_uri(), 900, 640)
            card = json.loads(b.eval(PROBE))
        with first_paint.Browser() as b:
            b.load(page.as_uri(), 900, 640)
            window = json.loads(b.eval(PROBE))
        self.assertEqual(0, card["titles"], card)
        self.assertEqual("0px", card["pad"])
        self.assertEqual("0px", card["frame"])
        self.assertGreater(card["wrap"], card["view"] - 100, "the graph does not fill the card: %s" % card)
        self.assertEqual(1, window["titles"], "the Explore window keeps its title: %s" % window)


if __name__ == "__main__":
    unittest.main()
