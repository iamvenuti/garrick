"""The Guide's own page (0.95.0, P4): guide.py writes System/generated/guide.html, which the Mac app shows in a window of its own.

    cd tests && python3 -m unittest test_guide_page

The page holds what the status page's Guide tab holds, and nothing more: the same pages, the same contents and the same script. It has no
bridge to the app, so nothing in it can ask for a change. It is written whole or not at all.
"""
from __future__ import annotations

import importlib.util
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.dont_write_bytecode = True

REPO = Path(__file__).resolve().parent.parent
GUIDE = REPO / "extras" / "status" / "guide.py"


def load():
    spec = importlib.util.spec_from_file_location("guide_under_test", str(GUIDE))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class TheGuidesOwnPage(unittest.TestCase):
    def setUp(self):
        self.gd = load()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.ws = Path(self.tmp.name)
        shutil.copytree(REPO / "docs", self.ws.joinpath(*self.gd.DOCS))
        (self.ws / "System" / "garrick-changelog.md").write_text("# Changelog\n\n## [0.95.0] - 2026-12-20\n\n- A change.\n", encoding="utf-8")

    def test_it_holds_what_the_tab_holds_and_nothing_more(self):
        body, held = self.gd.guide(self.ws.joinpath(*self.gd.DOCS), self.gd._ref(self.ws))
        page = self.gd.page(self.ws)
        self.assertIn(body, page)
        self.assertIn(held, page)
        self.assertIn(self.gd.GUIDE_JS, page)
        self.assertIn('<body data-tab="guide">', page)          # GUIDE_JS puts the pages in at once
        rest = page.replace(held, "").replace(self.gd.GUIDE_JS, "").replace(self.gd.GUIDE_CSS, "").replace(self.gd.PAGE_CSS, "")
        self.assertNotIn("gd-page", rest)                         # no page but the tab's

    def test_it_has_no_way_to_ask_the_app_for_anything(self):
        page = self.gd.page(self.ws)
        for word in ("messageHandlers", "postMessage", "GarrickAct", "page_action"):
            self.assertNotIn(word, page.replace(self.gd.guide(self.ws.joinpath(*self.gd.DOCS), self.gd._ref(self.ws))[1], ""))

    def test_its_links_into_garrick_name_the_release_the_workspace_runs(self):
        self.assertEqual("v0.95.0", self.gd._ref(self.ws))
        self.assertIn("/blob/v0.95.0/", self.gd.page(self.ws))

    def test_the_command_writes_it_whole_where_the_app_reads_it(self):
        out = subprocess.run([sys.executable, str(GUIDE), "--workspace", str(self.ws)], capture_output=True, text=True, timeout=120)
        self.assertEqual(0, out.returncode, out.stderr)
        written = self.ws / "System" / "generated" / "guide.html"
        self.assertEqual(self.gd.page(self.ws), written.read_text(encoding="utf-8"))
        self.assertEqual(["guide.html"], sorted(p.name for p in written.parent.iterdir()))       # nothing left beside it

    def test_with_no_docs_it_says_how_to_get_them(self):
        shutil.rmtree(self.ws.joinpath(*self.gd.DOCS))
        self.assertIn("has no copy of Garrick&#x27;s docs yet", self.gd.page(self.ws))


if __name__ == "__main__":
    unittest.main()
