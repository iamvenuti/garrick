"""The head the app draws (0.91.0, N4): what can be held without a window.

The app cases run in a scratch app on a Mac:

    python3 tools/app_check.py --only "head"

Here: that the page does not draw its own head beside the app's, that the head's buttons do what the page's did, and that the head words are the page's.

    cd tests && python3 -m unittest test_overview_head
"""

import importlib.util
import sys
import unittest
from pathlib import Path

import app_source

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "extras" / "status" / "app"
HEAD = app_source.read(APP, only="AppHead.swift")
TODO = app_source.read(APP, only="AppTodo.swift")
BRIDGE = app_source.read(APP, only="AppBridge.swift")
MENU = app_source.read(APP, only="AppMainMenu.swift")
STATUS = (ROOT / "extras" / "status" / "status.py").read_text(encoding="utf-8")
sys.path.insert(0, str(ROOT / "tools"))
spec = importlib.util.spec_from_file_location("app_check", ROOT / "tools" / "app_check.py")
CHECK = importlib.util.module_from_spec(spec)
spec.loader.exec_module(CHECK)


class TheHeadIsTheAppsAndTheOnlyOne(unittest.TestCase):
    def test_the_page_draws_no_head_while_the_app_hosts_one(self):
        # no page draws a head of its own any more (0.98.0, P7j): no build writes the page; the app loads none to tell
        self.assertNotIn("header.bar", STATUS)
        self.assertNotIn("window.GarrickHead=true", BRIDGE)          # 0.97.0: the app loads no page to tell

    def test_the_head_sits_between_the_tab_row_and_every_tab(self):
        self.assertIn("head.topAnchor.constraint(equalTo: bar.bottomAnchor)", TODO)
        # a message that stays (0.99.0, #901) sits right under the head, with no height while there is none, and every tab under it
        self.assertIn("notice.topAnchor.constraint(equalTo: head.bottomAnchor)", TODO)
        self.assertIn("notice.heightAnchor.constraint(equalToConstant: noticeModel.sentence.isEmpty ? 0 : noticeHeight)", TODO)
        for tab in ("pane", "list", "ctx", "status"):
            self.assertIn("%s.topAnchor.constraint(equalTo: notice.bottomAnchor)" % tab, TODO)
        self.assertIn('setAccessibilityIdentifier("app-head")', TODO)

    def test_the_buttons_do_what_the_pages_did(self):
        self.assertIn("app?.refresh(asked: true)", TODO)          # Refresh reads again and runs the duties: no page is built (0.97.0, P7a)
        self.assertIn("app?.openExplore(nil)", TODO)
        self.assertIn("self?.openSettings()", TODO)
        self.assertNotIn("'.seg.theme [data-t=", HEAD)                # 0.97.0: the theme is the app's alone, with no page to tell
        self.assertIn("NSApp.appearance", HEAD)

    def test_settings_is_the_pages_dialog_shown_over_a_tab_the_app_draws(self):
        # 0.97.0 (P7b): Settings is the app's own window; no page dialog is shown over a tab
        self.assertNotIn("settingsOver", HEAD + TODO)
        self.assertNotIn("settingsClosed", BRIDGE)
        self.assertNotIn("web.isHidden", TODO)
        self.assertIn("n.openSettings()", MENU)

    def test_built_words_are_the_pages_words(self):
        self.assertIn('"just now"', HEAD)
        self.assertIn("min ago", HEAD)
        self.assertIn("h ago", HEAD)
        self.assertIn("days ago", HEAD)
        self.assertNotIn("document.body.dataset.built", HEAD)        # 0.97.0: the helper's time, never the page's

    def test_the_cases_for_each_part_are_there(self):
        names = [n for n, _ in CHECK.CASES]
        # 0.97.0 (P7e): the built words and the theme buttons are held by one case with no page (tools/app_check_retired.py)
        for want in ("every tab shows the same one head", "the head says the helper's time and role and the theme is the app's, with no page",
                     "the head's buttons refresh, open the graph and settings"):
            self.assertIn(want, names)


if __name__ == "__main__":
    unittest.main()
