"""A reload opens on the tab that was open, from its first paint (#762): a small script in <head> puts the saved tab on <html>,
and the page's rules show that tab's section and hide the Overview before the body is parsed.

    cd tests && python3 -m unittest test_first_paint
"""

from __future__ import annotations

import re
import sys
import subprocess
import unittest
from pathlib import Path

sys.dont_write_bytecode = True

from test_status import StatusCase, status  # noqa: E402


import fake_cmux  # noqa: E402


def setUpModule():
    fake_cmux.start()          # the page asks cmux which sessions are open: it gets a fake, never an installed one


def tearDownModule():
    fake_cmux.stop()

TOOLS = Path(__file__).resolve().parent.parent / "tools"


class TestFirstPaint(StatusCase):
    def test_an_app_that_draws_your_work_hides_the_pages_card_from_the_first_paint(self):
        html = self.page()
        head = html[:html.index("<main>")]
        self.assertIn("if(window.GarrickWorkList)document.documentElement.classList.add('appwork')", head)
        self.assertIn("html.appwork #your-work{display:none!important}", head)
        self.assertIn("if(window.GarrickWaitingList)document.documentElement.classList.add('appwaiting')", head)
        self.assertIn("html.appwaiting #waiting-now{display:none!important}", head)
        self.assertIn('id="your-work"', html)                 # the card stays in the page, for an app that does not say it draws the list

    def test_the_head_script_and_its_rules_come_ahead_of_main(self):
        html = self.page()
        main = html.index("<main>")
        script = html.index("garrick-tab")                       # the first reading of the saved tab
        self.assertLess(script, html.index("</head>"))
        self.assertLess(html.index("</head>"), main)
        self.assertIn('document.documentElement.setAttribute(\'data-tab\'', html[:main])
        css = html[html.index("<style>"):html.index("</style>")]
        self.assertLess(html.index("</style>"), main)
        for tab in ("status", "guide"):
            self.assertIn('html[data-tab="%s"] #tab-overview{display:none}' % tab, css)
            self.assertIn('html[data-tab="%s"] #tab-%s{display:block!important}' % (tab, tab), css)

    def test_each_tab_the_page_has_has_its_rules_and_no_other_does(self):
        html = self.page()
        css = html[html.index("<style>"):html.index("</style>")]
        sections = re.findall(r'<section class="tab" id="tab-([a-z]+)"', html)
        ruled = set(re.findall(r'html\[data-tab="([a-z]+)"\] #tab-overview\{display:none\}', css))
        self.assertEqual(set(sections) - {"overview"}, ruled)
        self.assertNotIn("overview", ruled)

    def test_the_page_with_no_todo_has_no_rules_for_it(self):
        self.assertEqual(('overview', 'status', 'guide'), tuple(t for t in ("overview", "status", "guide")))
        css = status.first_paint_css(("overview", "status", "guide"))
        self.assertNotIn('"todo"', css)
        self.assertIn('html[data-tab="status"]', css)

    def test_the_saved_tab_is_read_in_the_head_only_as_a_word(self):
        html = self.page()
        head = html[:html.index("</head>")]
        self.assertRegex(head, r"localStorage\.getItem\('garrick-tab'\)")
        self.assertIn("/^[a-z]{1,20}$/.test(t)", head)            # anything else is not set: the Overview opens
        self.assertIn("if(t==='parties')t='questions'", head)

    def test_a_tab_switch_keeps_the_rules_in_step(self):
        html = self.page()
        self.assertIn("document.documentElement.setAttribute('data-tab',chosen)", html)


    def test_the_first_paint_in_a_headless_shell_shows_the_saved_tab_alone(self):
        """The gate's command: python3 tools/first_paint.py PAGE. Skipped where there is no headless shell."""
        sys.path.insert(0, str(TOOLS))
        import render
        try:
            render.find_browser()
        except render.NoBrowser:
            self.skipTest("no headless shell")
        page = Path(self._tmp.name) / "page.html"
        page.write_text(self.page(), encoding="utf-8")
        done = subprocess.run([sys.executable, "-I", str(TOOLS / "first_paint.py"), str(page)], capture_output=True, text=True, timeout=120)
        self.assertEqual(0, done.returncode, done.stdout + done.stderr)
        self.assertIn("ok   guide      shows guide", done.stdout)


if __name__ == "__main__":
    unittest.main()
