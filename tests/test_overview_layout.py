"""Where the Overview's cards sit, as the app keeps it (0.91.0, N2): what can be held without a window.

The app cases run in a scratch app on a Mac:

    python3 tools/app_check.py --only "the layout"

Here: that the app reads the page's `garrick-status-layout` once and never writes it, that only a v 2 layout is read, and that the app's own settings hold the result.

    cd tests && python3 -m unittest test_overview_layout
"""

import importlib.util
import inspect
import sys
import unittest
from pathlib import Path

import app_source

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "extras" / "status" / "app"
OVERVIEW = app_source.read(APP, only="AppOverview.swift")
WORK = app_source.read(APP, only="AppWork.swift")
PAGE = app_source.read(APP, only="AppPage.swift")
sys.path.insert(0, str(ROOT / "tools"))
spec = importlib.util.spec_from_file_location("app_check", ROOT / "tools" / "app_check.py")
CHECK = importlib.util.module_from_spec(spec)
spec.loader.exec_module(CHECK)


class TheLayoutIsTheAppsAndTheFirstReadIsTheLast(unittest.TestCase):
    def test_only_a_layout_of_version_two_is_read_from_the_page(self):
        self.assertIn('top["v"] as? Int == 2 else { return out }', OVERVIEW)

    def test_the_page_is_read_never_written(self):
        reading = [l for l in (OVERVIEW + WORK).splitlines() if "garrick-status-layout" in l and not l.lstrip().startswith("//")]
        self.assertTrue(reading)
        for line in reading:
            self.assertIn("getItem", line)
            self.assertNotIn("setItem", line)
            self.assertNotIn("removeItem", line)

    def test_what_is_read_is_kept_in_the_apps_own_settings(self):
        for key in ("overview.layout", "overview.imported", "overview.folded"):
            self.assertIn('"%s"' % key, OVERVIEW)
        self.assertIn("guard !imported", OVERVIEW)

    def test_a_page_with_nothing_kept_is_asked_again_and_an_unreadable_one_gives_the_default(self):
        self.assertIn("guard !imported, let text, !text.isEmpty else { return }", OVERVIEW)
        self.assertIn("return out }", OVERVIEW)

    def test_the_read_happens_when_a_page_loads(self):
        self.assertIn("nativeTodo?.nativeWork.importLayout()", PAGE)

    def test_every_card_is_in_exactly_one_place(self):
        self.assertIn("mutating func normalise()", OVERVIEW)
        self.assertIn("seen.insert($0).inserted", OVERVIEW)

    def test_the_cases_are_listed(self):
        names = [n for n, _ in CHECK.CASES]
        for want in ("a card moved, hidden or dragged stays so after a rebuild and a restart",
                     "the layout the page kept is read once, and a layout that cannot be read gives the default order",
                     "a layout made by the last release survives the update"):
            self.assertIn(want, names)

    def test_a_case_that_puts_a_layout_in_the_pages_storage_leaves_none(self):
        # Every launch of the scratch app shares the page's storage: a layout left there hides a card in the next case's window and stops the next --check.
        for case in (CHECK.case_the_layout_the_page_kept_is_read_once, CHECK.case_a_layout_made_by_the_last_release_survives_the_update):
            last = inspect.getsource(case).rsplit("finally:", 1)[-1]
            self.assertIn("localStorage.removeItem('garrick-status-layout')", last, case.__name__)


if __name__ == "__main__":
    unittest.main()
