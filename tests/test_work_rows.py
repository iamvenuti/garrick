"""The Overview's rows of Your work and the Threads card in the Mac app (0.91.1): what can be held without a window.

The app cases run in a scratch app on a Mac (`python3 tools/app_check.py --only "todo chip"` and the three beside it, in tools/app_check_work.py).
Here: that what the page's rows have, and the 0.91.0 app dropped, is in the source, and that the pure words are the page's.

    cd tests && python3 -m unittest test_work_rows
"""

import re
import sys
import unittest
from pathlib import Path

import app_source

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "extras" / "status" / "app"
THREADS = app_source.read(APP, only="AppThreads.swift")
WORK = app_source.read(APP, only="AppWork.swift")
DIALOGS = app_source.read(APP, only="AppDialogs.swift")
sys.path.insert(0, str(ROOT / "tools"))


class AProjectsThreadsFold(unittest.TestCase):
    def test_the_fold_is_kept_as_the_page_keeps_it(self):
        self.assertIn('"garrick-fold-"', THREADS)
        self.assertIn('"sub-"', THREADS)
        self.assertIn('"-parked"', THREADS)

    def test_a_project_that_is_its_own_thread_has_no_fold(self):
        self.assertRegex(THREADS, r"func isOpen\(_ u: ThreadUnit, held: Bool\) -> Bool \{ u\.own \|\|")
        self.assertRegex(THREADS, r"func fold\(_ u: ThreadUnit, held: Bool\) \{\s*guard !u\.own")

    def test_the_name_and_the_chevron_are_one_button_and_resume_and_more_are_not_in_it(self):
        body = THREADS[THREADS.index("struct ThreadUnitView"):]
        button = body[body.index("Button(action: { m.fold(unit, held: held) })"):body.index(".buttonStyle(.plain)")]
        self.assertIn("chevron.right", button)
        self.assertIn("Text(unit.project)", button)
        self.assertNotIn("DialogMenu", button)


class TheTodoChipIsAControl(unittest.TestCase):
    def test_the_chip_is_a_button_that_opens_a_list_and_the_row_no_longer_joins_it_to_the_why(self):
        self.assertIn("struct TodoChip: View", WORK)
        self.assertIn(".popover(isPresented: $shown", WORK)
        self.assertNotIn('"todo \\(row.chipN)"', WORK)
        self.assertIn("TodoChip(m: m, n: row.chipN", WORK)

    def test_a_tick_goes_the_todo_tabs_way(self):
        self.assertIn("app?.nativeTodo?.todo.tick(line(a))", WORK)

    def test_the_threads_rows_use_the_same_chip(self):
        self.assertIn("TodoChip(m: w, n: row.chipN", THREADS)
        self.assertNotIn('Text("todo \\(row.chipN)")', THREADS)


class TheHoverCardAndThePark(unittest.TestCase):
    def test_the_delays_are_the_pages(self):
        self.assertRegex(THREADS, r"cardOpenDelay = 0\.15, cardCloseDelay = 0\.22, cardSwapDelay = 0\.35")

    def test_a_row_opens_its_card_on_hover_and_on_focus(self):
        self.assertIn(".onHover { on in if on { prepare() }; m.rowHover(id, on) }", THREADS)
        self.assertIn(".onKeyPress(keys: [.space, .return])", THREADS)          # the keyboard opens it on a key press, never on focus
        self.assertNotIn(".focusable()", THREADS)
        self.assertIn(".onKeyPress(.escape)", THREADS)

    def test_the_card_is_never_a_transient_popover_and_the_row_does_not_close_it_on_a_press(self):
        # A transient popover (SwiftUI's .popover) is closed by the first press outside it, and the press that closes it is lost: the first click on a
        # row's Resume chevron, chip or More only closed the card. The app shows and closes the card itself.
        card = THREADS[THREADS.index("struct ThreadCardOpens"):THREADS.index("extension View {\n\tfunc threadCard")]
        self.assertNotIn(".popover(", card)
        self.assertNotIn("simultaneousGesture", card)
        self.assertIn("popover.behavior = .applicationDefined", card)
        self.assertIn("ThreadCardAnchor(open: m.cardOpen == id", card)
        self.assertNotIn("makeKey", card)

    def test_the_card_keeps_the_pages_order(self):
        card = THREADS[THREADS.index("struct ThreadCardView"):THREADS.index("// A row opens its card")]
        order = [card.index(w) for w in ("info.name", "info.kind", "info.tags", "info.stateLine", "info.session", "info.ways", "info.items")]
        self.assertEqual(sorted(order), order)

    def test_no_row_draws_a_park_button_and_park_leads_more(self):
        self.assertNotRegex(THREADS, r'Button\([^)]*"(Park|Wake)"')
        self.assertRegex(DIALOGS, r'if let park \{ out\.append\(DialogItem\(id: "park"')

    def test_a_folded_project_says_what_is_late_in_it(self):
        self.assertIn("without a resume block", THREADS)

    def test_the_resume_menu_draws_the_apps_icon(self):
        self.assertIn("NSWorkspace.shared.icon(forFile: path)", WORK)
        self.assertIn("Button(action: w.run) { WayLabel(way: w) }", WORK)


if __name__ == "__main__":
    unittest.main()
