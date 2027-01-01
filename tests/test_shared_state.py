"""What the app's surfaces share (S1): Explore's page.

The app's own side (the owner in AppShared.swift, the Explore view's window, its thread search) is held by the app cases
(tools/app_check.py); here is what Explore's page holds: the graph and nothing that changes a thread. The page's Find, which told the
app what was typed, went with the page in 0.98.0 (P7j; tests/retired_gates.json).

    cd tests && python3 -m unittest test_shared_state
"""

from __future__ import annotations

import json
import re
import sys
import unittest

sys.dont_write_bytecode = True

from test_status import REPO, StatusCase, status  # noqa: E402
import fake_cmux  # noqa: E402
import importlib.util  # noqa: E402

# Explore's page and its scripts: explore.py and explore_page.py, beside status.py, which draws no page since 0.98.0 (P7j).
_spec = importlib.util.spec_from_file_location("garrick_explore_shared_state", str(REPO / "extras" / "status" / "explore.py"))
EX = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(EX)
XP = EX.status_mod()


def setUpModule():
    fake_cmux.start()          # the page asks cmux which sessions are open: it gets a fake, never an installed one


def tearDownModule():
    fake_cmux.stop()


def graph_data(html):
    return json.loads(re.search(r'id="graph-data">(.*?)</script>', html, re.S).group(1))


class ExploresOwnPage(StatusCase):
    def test_the_build_makes_a_second_page_with_the_graph_and_the_card_of_the_overview(self):
        page = EX.page(self.root, now=self.now, launchers=())
        self.assertTrue(graph_data(page)["nodes"])
        for part in ('id="gcv"', 'id="gfind"', 'class="gzsel"', 'id="gsum"', "window.GarrickGraph=", "window.GarrickNote=", "Panel=(function"):
            self.assertIn(part, page)
        self.assertNotIn("window.GarrickExplore=", page)
        for gone in ('id="tfind"', 'id="tfound"'):
            self.assertNotIn(gone, page)

    def test_it_carries_no_request_that_changes_a_thread(self):
        page = EX.page(self.root, now=self.now, launchers=())
        self.assertTrue(graph_data(page)["nodes"])
        for n in graph_data(page)["nodes"]:
            self.assertFalse({"pa", "pp", "dk"} & set(n), n)

    def test_the_view_sends_only_what_it_may(self):
        body = XP.EXPLORE_JS + XP.NOTE_JS
        for allowed in ("{open:a.href", "{launch:c.dataset.launch", "{copy:b.dataset.copy}", "verb:'note-read'", "verb:'note-open'"):
            self.assertIn(allowed, body)
        for write in ("'park'", "'wake'", "'rename'", "'todo-", "'delete'", "'move'"):
            self.assertNotIn(write, XP.EXPLORE_JS)

    def test_another_out_leaves_a_file_named_explore_alone(self):
        # X2: the second page is written and removed only beside status.html, the page the app loads
        elsewhere = self.root / "elsewhere"
        elsewhere.mkdir()
        mine = elsewhere / "explore.html"
        mine.write_text("MY OWN FILE\n", encoding="utf-8")
        for flags in ([], ["--no-graph"]):
            status.main(["--workspace", str(self.root), "--out", str(elsewhere / "report.html"), *flags])
            self.assertEqual("MY OWN FILE\n", mine.read_text(encoding="utf-8"), flags)

    def test_the_view_may_send_a_new_session_and_the_app_takes_no_find_from_it(self):
        # X1, X3 and the new-session buttons: the sources say what the view goes to and what it sends
        swift = (REPO / "extras" / "status" / "app" / "AppExplore.swift").read_text(encoding="utf-8")
        self.assertIn('let exploreVerbs = ["note-read", "note-open", "session-url"]', swift)
        self.assertIn("url.standardizedFileURL.path == explorePage.standardizedFileURL.path", swift)
        self.assertNotIn(".linkActivated ? .cancel : .allow", swift)
        shared = (REPO / "extras" / "status" / "app" / "AppShared.swift").read_text(encoding="utf-8")
        self.assertNotIn('m["findData"]', shared)          # 0.97.0 (P7b): no page in the window sends Find's data or a find
        self.assertNotIn('let f = m["find"]', shared)
        self.assertIn("r.verb!=='session-url'", XP.EXPLORE_JS)         # the one request the view's buttons send, and no other

    def test_the_view_gives_the_dock_icon_back_and_takes_a_held_page_when_the_preview_closes(self):
        # C2 and C3
        swift = (REPO / "extras" / "status" / "app" / "AppExplore.swift").read_text(encoding="utf-8")
        self.assertIn("func windowWillClose", swift)
        self.assertIn("guard app.resident, !app.window.isVisible else { return }\n\t\tapp.leaveDock()", swift)        # the icon goes, unless it was asked to stay (#1085)
        self.assertIn('if m["idle"] as? Bool == true, again { refresh() }', swift)
        self.assertIn("{explore:{idle:true}}", XP.EXPLORE_JS)


    def test_the_main_run_puts_it_beside_the_page_and_takes_it_away_with_the_graph(self):
        out = self.root / "System" / "generated" / "status.html"
        out.parent.mkdir(parents=True, exist_ok=True)
        status.main(["--workspace", str(self.root), "--out", str(out)])
        explore = out.with_name("explore.html")
        self.assertTrue(explore.is_file())
        self.assertIn('id="gcv"', explore.read_text(encoding="utf-8"))
        status.main(["--workspace", str(self.root), "--out", str(out), "--no-graph"])
        self.assertFalse(explore.exists(), "a page with no graph leaves no old Explore page behind")


class TheLaunchChoicesAreTheOwnersInAViewWithNoSettings(StatusCase):
    def test_a_view_can_take_the_apps_choices_whole(self):
        self.assertIn("adopt:adopt", XP.PANEL_JS)
        self.assertIn("GarrickPrefs.adopt(S.launch)", XP.EXPLORE_JS)


if __name__ == "__main__":
    unittest.main()
