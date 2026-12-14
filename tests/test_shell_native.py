"""The app's data without the page (0.95.0, shell-0950): what the app's sources must hold so that it draws from the helper and
`page_action.py` first, and from the page only where the native source is missing.

    cd tests && python3 -m unittest test_shell_native

The cases that run the app (tools/app_check_shell.py) need a Mac and are run by tools/app_check.py. Held here, from the sources:
the helper's documents the app names in `draws`, the rule that turns the tab row on, the cases' own shape (each named, each with
what it proves, each with no page marked), and that no request goes anywhere but through the one owner of what is in flight.
"""
from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

sys.dont_write_bytecode = True

REPO = Path(__file__).resolve().parent.parent
APP = REPO / "extras" / "status" / "app"
sys.path.insert(0, str(REPO / "tools"))


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


class TheTabRow(unittest.TestCase):
    """P1: the helper's `tabs` document turns the row on; the page's message adds only its badges and its outbox."""

    def test_the_app_names_the_tabs_document_and_applies_it(self):
        live = read(APP / "AppLive.swift")
        draws = re.search(r'"draws": \[([^\]]*)\]', live).group(1)
        self.assertIn('"tabs"', draws)
        self.assertIn('if name == "tabs", let doc = helper.docs["tabs"] { nativeTodo?.helperTabsDocument(doc) }', live)
        self.assertIn('name != "tabs"', live)          # the row's document asks for no page build

    def test_the_row_turns_on_from_the_helper_unless_a_page_said_nothing(self):
        todo = read(APP / "AppTodo.swift")
        guard = re.search(r"func maybeEnable\(\) \{\n(.*?)\n\t\}", todo, re.S).group(1)
        self.assertIn("tabsHeard || (helperTabs && !pageSilent)", guard)
        self.assertIn("!outbox", guard)
        self.assertIn("outbox = helperOutbox || pageOutbox", todo)      # either one saying an outbox keeps the page's Todo tab
        self.assertIn("me.pageSilent = true", todo)

    def test_a_driven_app_starts_with_no_page_and_a_checked_one_still_refuses(self):
        app = read(APP / "StatusApp.swift")
        at = app.index("if checking {")
        block = app[at:app.index("menuState = savedMenu()", at)]
        self.assertLess(block.index("if driving {"), block.index("guard FileManager.default.fileExists(atPath: page.path)"))
        self.assertIn("exit(1)", block)



class AnOverviewRowToACard(unittest.TestCase):
    """L4: a row's link to the Repositories or the Jobs card opens the Status tab the app draws at that card, and the page's link is not pressed for it."""

    def test_the_row_asks_the_app_first_and_status_scrolls_to_the_card(self):
        needs = read(APP / "AppNeeds.swift")
        self.assertIn("href:e.tagName==='A'?(e.getAttribute('href')||''):''", needs)
        self.assertIn('else if b.nav, b.href.hasPrefix("#"), card(String(b.href.dropFirst())) { return }', needs)
        work = read(APP / "AppWork.swift")
        self.assertIn('guard ["repos", "jobs"].contains(card), nativeStatus.enabled, nativeStatus.model.cards.contains(card)', work)
        status = read(APP / "AppStatus.swift")
        self.assertIn('}.id("card-" + card)', status)
        self.assertIn('proxy.scrollTo("card-" + card, anchor: .top)', status)

class TheCases(unittest.TestCase):
    def test_every_case_is_attached_named_and_says_what_it_proves(self):
        import app_check_shell as cases
        names = [n for n, _ in cases.CASES]
        self.assertEqual(len(names), len(set(names)))
        for name, case in cases.CASES:
            self.assertTrue(case.__doc__ and len(case.__doc__) > 60, name)
        self.assertIn("app_check_shell.attach(globals())", read(REPO / "tools" / "app_check.py"))

    def test_the_tab_row_case_runs_with_no_page(self):
        import app_check_shell as cases
        self.assertTrue(getattr(cases.case_the_tab_row_turns_on_with_no_page, "no_page", False))
        src = read(REPO / "tools" / "app_check.py")
        self.assertIn('use_fx.page.unlink()', src)
        self.assertIn('page=not getattr(case, "no_page", False)', src)

    def test_no_case_posts_a_pointer_or_a_key(self):
        src = read(REPO / "tools" / "app_check_shell.py")
        for named in ("CGEvent", "press=", "keydown", "\"click\"", "mouse"):
            self.assertNotIn(named, src)


if __name__ == "__main__":
    unittest.main()
