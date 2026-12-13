"""The control list of the Settings window against the page's dialog (0.93.1, T4, #842): what the comparison counts as a difference.

The list itself is read from a scratch app and a headless shell (`python3 tools/settings_controls.py`), which these tests do not start.

    cd tests && python3 -m unittest test_settings_controls
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import settings_controls as C  # noqa: E402


def page(*controls, help=0):
    return {"opening": None, "memory": {"controls": [{"cls": c, "kind": k, "name": n} for c, k, n in controls], "help": help}}


def window(*controls):
    return {"memory": [{"cls": c, "role": "AXButton", "name": n, "ident": "set-" + n.lower().replace(" ", "-")} for c, n in controls]}


class TheComparison(unittest.TestCase):
    def test_a_button_the_page_has_and_the_window_lacks_is_missing(self):
        missing, _ = C.compare({"memory": page(("press", "a", "Full list"), ("press", "button", "Review them"))["memory"]}, window(("press", "Review them")))
        self.assertEqual(["press: Full list"], missing["memory"])

    def test_the_same_controls_are_no_difference_whatever_the_case_or_the_quotes(self):
        missing, extra = C.compare({"memory": page(("press", "input", "Never archive"), ("field", "input", "Dormant after"))["memory"]},
                                   window(("press", "never archive"), ("field", "Dormant after")))
        self.assertEqual([], missing["memory"])
        self.assertEqual([], extra["memory"])

    def test_a_control_matches_once_and_a_menu_is_not_a_press(self):
        missing, _ = C.compare({"memory": page(("press", "input", "Default"), ("press", "input", "Default"))["memory"]}, window(("press", "Default")))
        self.assertEqual(["press: Default"], missing["memory"])
        missing, _ = C.compare({"memory": page(("menu", "select", "Shows as"))["memory"]}, window(("press", "Shows as")))
        self.assertEqual(["menu: Shows as"], missing["memory"])

    def test_the_help_buttons_are_counted_apart(self):
        missing, _ = C.compare({"memory": page(("press", "input", "Never archive"), help=2)["memory"]}, window(("press", "Never archive")))
        self.assertEqual(1, len(missing["memory"]))
        self.assertIn("help", missing["memory"][0])

    def test_the_page_list_reads_a_link_that_is_drawn_as_a_button(self):
        self.assertIn("a.act", C.PAGE_LIST)
        self.assertIn("details", C.PAGE_LIST)


if __name__ == "__main__":
    unittest.main()
