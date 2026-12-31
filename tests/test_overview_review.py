"""The fixes of the 0.91.0 release review that the app's source holds (the live ones are app cases).

    cd tests && python3 -m unittest test_overview_review
"""

import re
import sys
import unittest
from pathlib import Path

import app_source

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "extras" / "status" / "app"
STATUS = (ROOT / "extras" / "status" / "status.py").read_text(encoding="utf-8")
DOC = (ROOT / "docs" / "reference" / "app-window.md").read_text(encoding="utf-8")


def src(name):
    return app_source.read(APP, only=name)


class TheAppsFixes(unittest.TestCase):
    def test_every_scroll_area_of_the_overview_is_tagged_so_a_second_is_counted(self):
        work = src("AppWork.swift")
        self.assertNotIn("if !found", work)
        self.assertIn('if let s = v as? NSScrollView { s.setAccessibilityIdentifier("overview-scroll") }', work)

    def test_no_page_dialog_is_left_open_over_a_tab(self):
        # 0.97.0 (P7b): Settings is the app's own window; there is no page dialog over a tab to reset
        self.assertNotIn("func settingsGone()", src("AppHead.swift"))
        self.assertNotIn("settingsOver", src("AppTodo.swift"))

    def test_built_ago_is_read_from_the_clock_and_moves_every_minute(self):
        self.assertIn("self.headModel.now = Date()", src("AppHead.swift"))
        todo = src("AppTodo.swift")
        self.assertIn("Timer.scheduledTimer(withTimeInterval: 60", todo)
        self.assertIn("headTimer?.invalidate()", todo)

    def test_the_graph_button_goes_to_the_card_when_it_is_drawn_else_opens_the_window(self):
        todo = src("AppTodo.swift")
        body = todo[todo.index("func graphButton()"):]
        body = body[:body.index("\n\t}\n")]
        self.assertIn("graphPlaceIsOverview()", body)
        self.assertIn('o.scrollTarget = "graph"', body)
        self.assertIn("app?.openExplore(nil)", body)
        self.assertIn("headModel.graph = { [weak self] in self?.graphButton() }", todo)

    def test_reset_view_clears_the_apps_layout_the_import_note_and_the_folds(self):
        overview = src("AppOverview.swift")
        reset = overview[overview.index("func reset()"):]
        reset = reset[:reset.index("\n\t}\n")]
        for key in ("overview.layout", "overview.imported", "overview.folded"):
            self.assertIn(key, reset)
        self.assertIn("nativeWork.overview.reset()", src("AppSettings.swift"))          # 0.97.0: Reset view is the app's own button; no page sends it

    def test_l2_no_card_is_read_from_a_page_any_more(self):
        # 0.97.0 (P7b): the card's text was joined from the page's text nodes; the app now draws only the helper's rows (its words are
        # joined by live.py's `said_text`, tested in test_live_waiting), so the page's reader is gone.
        self.assertNotIn(".replace(/\\s+/g,' ')", src("AppNeeds.swift"))

    def test_the_docs_say_what_the_app_does_about_moving_hiding_and_resetting(self):
        self.assertIn("a card of the Overview cannot go to another tab", DOC)
        self.assertIn("a hidden card is listed at the foot of the Overview", DOC)
        self.assertIn("the app has its Todo tab", DOC)
        self.assertIn("scrolls to the graph card", DOC)
        self.assertNotIn("idempotent", DOC)


if __name__ == "__main__":
    unittest.main()
