"""The Waiting on you now card's buttons as the app draws them (0.91.1, C3).

    cd tests && python3 -m unittest test_needs_card_buttons
"""

import unittest
from pathlib import Path

import app_source

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "extras" / "status" / "app"
CHECK = (ROOT / "tools" / "app_check.py").read_text(encoding="utf-8")


class TheNeedsCardButtons(unittest.TestCase):
    def test_a_button_is_drawn_as_a_button_not_a_link(self):
        needs = app_source.read(APP, only="AppNeeds.swift")
        self.assertNotIn(".buttonStyle(.link)", needs)
        self.assertIn(".buttonStyle(.bordered)", needs)

    def test_a_click_on_the_row_runs_its_first_button(self):
        needs = app_source.read(APP, only="AppNeeds.swift")
        self.assertIn("onTapGesture { m.tapRow(row) }", needs)
        body = needs[needs.index("func tapRow"):]
        body = body[:body.index("}")]
        self.assertIn("row.buttons.first", body)
        self.assertIn("b.nav", body)           # a first button that is not a link may write: the row click does nothing
        self.assertIn("tap(row, b)", body)

    def test_the_helpers_rows_say_which_buttons_are_links(self):
        # 0.97.0 (P7b): the card's rows come from the helper's document only; the page's extract (nav:e.tagName==='A') went with the page
        needs = app_source.read(APP, only="AppNeeds.swift")
        self.assertNotIn("nav:e.tagName==='A'", needs)
        self.assertIn('nav: b["nav"] as? Bool ?? false', needs)

    def test_the_cases_read_the_cards_buttons_from_the_accessibility_tree(self):
        # 0.97.0 (P7e): the case that held the tree to the page's buttons is retired (tools/app_check_retired.py); its replacement reads the helper
        self.assertIn("Waiting on you now is whole from the helper, with no page", (ROOT / "tools" / "app_check_nopage.py").read_text(encoding="utf-8")
                      + (ROOT / "tools" / "app_check_shell.py").read_text(encoding="utf-8"))
        self.assertIn("case_open_the_list_on_a_late_action_row_lands_on_the_todo_tab", CHECK)
        drive = app_source.read(APP, only="AppDrive.swift")
        self.assertIn('case "axtree":', drive)

    def test_the_page_labels_are_read_from_the_pages_lines(self):
        import sys
        sys.path.insert(0, str(ROOT / "tools"))
        import app_check
        lines = ["waiting: x", "  group: To do | 2", "    need: A | Work | late | Open the list",
                 "      line: one | ", "      followup: f | Chase, Done", "    need: B | Work |  | Not now, Open the threads"]
        self.assertEqual(sorted(app_check.page_card_button_labels(lines)), ["Chase", "Done", "Not now", "Open the list", "Open the threads"])


if __name__ == "__main__":
    unittest.main()
