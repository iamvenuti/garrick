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
DOC = (ROOT / "docs" / "extras" / "status-page.md").read_text(encoding="utf-8")


def src(name):
    return app_source.read(APP, only=name)


class TheAppsFixes(unittest.TestCase):
    def test_every_scroll_area_of_the_overview_is_tagged_so_a_second_is_counted(self):
        work = src("AppWork.swift")
        self.assertNotIn("if !found", work)
        self.assertIn('if let s = v as? NSScrollView { s.setAccessibilityIdentifier("overview-scroll") }', work)

    def test_settings_left_open_by_a_page_that_loads_again_or_a_helper_that_goes_is_reset(self):
        self.assertIn("func settingsGone()", src("AppHead.swift"))
        self.assertIn("if webView === web { nativeTodo?.settingsGone() }", src("AppPage.swift"))
        disable = src("AppTodo.swift")
        disable = disable[disable.index("func disable()"):]
        self.assertIn("settingsOver = false", disable[:200])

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
        self.assertIn('body["resetOverview"] as? Bool == true', src("AppBridge.swift"))
        self.assertIn("postMessage({resetOverview:true})", STATUS)

    def test_l2_a_space_joined_between_text_nodes_is_taken_out_before_punctuation_and_an_apostrophe_s_and_inside_brackets_and_quotes(self):
        import json
        import shutil
        import subprocess
        needs = src("AppNeeds.swift")
        start = needs.index(".replace(/\\\\s+/g,' ')")
        chain = needs[start:needs.index(".trim()}", start)].replace("\\\\", "\\")
        if not shutil.which("node"):
            self.skipTest("Node is not installed")
        script = "const f=s=>s" + chain + ".trim();console.log(JSON.stringify(%s.map(f)))"
        cases = ["Acme 's plan", "see ( the plan ) now", "he said “ yes ” , then", "Birch & Co ."]
        out = subprocess.run(["node", "-e", script % json.dumps(cases)], capture_output=True, text=True, timeout=60)
        self.assertEqual(0, out.returncode, out.stderr)
        self.assertEqual(["Acme's plan", "see (the plan) now", "he said “yes”, then", "Birch & Co."], json.loads(out.stdout))

    def test_the_docs_say_what_the_app_does_about_moving_hiding_and_resetting(self):
        self.assertIn("a card of the Overview cannot go to another tab", DOC)
        self.assertIn("a hidden card is listed at the foot of the Overview", DOC)
        self.assertIn("the app has its Todo tab", DOC)
        self.assertIn("scrolls to the graph card", DOC)
        self.assertNotIn("idempotent", DOC)


if __name__ == "__main__":
    unittest.main()
