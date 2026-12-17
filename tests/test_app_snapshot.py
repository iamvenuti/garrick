"""The app's snapshot of its menu and panel (tools/app_snapshot.py, AppSnapshot.swift) and the window's least width.

The snapshot itself needs the scratch app and runs from the command line on a Mac:

    python3 tools/app_snapshot.py WORKSPACE ...
    python3 tools/app_check.py --only "smallest width" --only "say the page"

Here: the comparison with the last release's app and its allow list, that the snapshot reads and runs nothing, and that the least
width the window keeps is the one the case holds it to. Until 0.97.0 the snapshot was held to the page's rows, made from its menu
message; the app holds no page now (P7b), so it is held to the last release's app (decision 7) and the page's model of the rows went.

    cd tests && python3 -m unittest test_app_snapshot
"""

import importlib.util
import re
import sys
import unittest
from pathlib import Path

import app_source

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / "tools"
APP = ROOT / "extras" / "status" / "app"
SWIFT = app_source.read(APP)


def load(name):
    sys.path.insert(0, str(TOOLS))
    try:
        spec = importlib.util.spec_from_file_location(name, TOOLS / (name + ".py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    finally:
        sys.path.remove(str(TOOLS))


class EveryDifferenceIsNamed(unittest.TestCase):
    def setUp(self):
        self.mod = load("app_snapshot")

    def test_the_same_lines_have_no_difference(self):
        self.assertEqual([], self.mod.differences(["a", "b"], ["a", "b"]))

    def test_a_differing_line_and_a_missing_one_are_named_with_their_numbers(self):
        self.assertEqual([(2, "x", "b"), (3, "<no line>", "c")], self.mod.differences(["a", "x"], ["a", "b", "c"]))

    def test_an_allowed_pair_passes_only_with_a_reason_and_only_for_its_seed(self):
        allow = [{"app": "x", "old": "b", "reason": "the app words it so", "seed": "full"}]
        self.assertEqual([], self.mod.differences(["a", "x"], ["a", "b"], "full", allow))
        self.assertEqual([(2, "x", "b")], self.mod.differences(["a", "x"], ["a", "b"], "none", allow))
        self.assertEqual([(2, "x", "b")], self.mod.differences(["a", "x"], ["a", "b"], "full", [{"app": "x", "old": "b", "reason": ""}]))
        self.assertEqual([(2, "x", "b")], self.mod.differences(["a", "x"], ["a", "b"], "full", [{"app": "x", "old": "c", "reason": "r"}]))

    def test_the_allow_list_is_empty(self):
        self.assertEqual([], self.mod.ALLOWED)

    def test_the_workspace_folder_is_written_as_a_name_and_nothing_else_is_changed(self):
        self.assertEqual(["row: Acme | <ws>/Acme", "row: B"], self.mod.normalise(["row: Acme | /tmp/w/ws/Acme", "row: B"], "/tmp/w/ws"))


class ItComparesWithTheLastReleasesApp(unittest.TestCase):
    """0.97.0 (P7e, decision 7): the rows, and with --todo and --work the lists, of this tree's app against the app of --app-from, the last
    tag when it is not named. Nothing reads the page's menu message or its HTML."""
    TOOL = (TOOLS / "app_snapshot.py").read_text(encoding="utf-8")

    def test_two_apps_are_built_and_the_older_one_is_the_last_tag_unless_named(self):
        self.assertIn("args.app_from or app_compare.last_tag()", self.TOOL)
        self.assertEqual(2, self.TOOL.count("app_compare.build("))
        self.assertIn("differences(rows, then, seed)", self.TOOL)

    def test_nothing_reads_the_page(self):
        for word in ("bridge()", "page_rows", "status.html", "d.js(", "page_menu", "page_panel"):
            self.assertNotIn(word, self.TOOL)


class TheSnapshotOnlyReads(unittest.TestCase):
    SNAP = (APP / "AppSnapshot.swift").read_text(encoding="utf-8")
    CODE = "\n".join(l.split("//")[0] for l in SNAP.splitlines())

    def test_it_runs_nothing_and_writes_nothing(self):
        for word in ("act(", "run(", "launch(", "toast(", "notify(", ".write(", "FileManager", "Process(", "UserDefaults", "defaults.set",
                     "evaluateJavaScript", "NSWorkspace", "activate", "orderFront", "cancelTracking", "popUp"):
            self.assertNotIn(word, self.CODE)

    def test_it_is_in_the_apps_list_and_only_the_drive_asks_for_it(self):
        self.assertIn("AppSnapshot.swift", app_source.names())
        users = [n for n in app_source.names() if "snapshotRows()" in (APP / n).read_text(encoding="utf-8") and n != "AppSnapshot.swift"]
        self.assertEqual(["AppDrive.swift"], users)
        drive = (APP / "AppDrive.swift").read_text(encoding="utf-8")
        self.assertIn('case "rows":', drive)

    def test_it_reads_what_the_app_builds_and_not_the_pages_html(self):
        self.assertIn("fill(menu)", self.CODE)
        self.assertIn("fillPanel(model)", self.CODE)
        self.assertNotIn("web.", self.CODE)

    def test_it_holds_nothing_a_run_changes(self):
        for word in ("Date()", "ProcessInfo", "path", "URL", "generation", "UUID"):
            self.assertNotIn(word, self.CODE)


class TheToolStartsOnlyAScratchApp(unittest.TestCase):
    TOOL = (TOOLS / "app_snapshot.py").read_text(encoding="utf-8")

    def test_it_never_names_the_installed_app_a_port_or_a_browser(self):
        for named in ("~/Applications", "/Applications", "Library/Application Support", "Library/Preferences", 'local.garrick.status"',
                      "open -a", "osascript", "launchctl", "lsregister", "NSWorkspace", "socket", "http.server", "tccutil", "screencapture",
                      "Chrome", "Safari", "http://", "https://"):
            self.assertNotIn(named, self.TOOL)

    def test_it_starts_the_app_through_the_cases_own_drive_and_builds_it_scratch(self):
        self.assertIn("app_check.Drive(", self.TOOL)
        self.assertIn("app_compare.build(", self.TOOL)
        self.assertIn("app_compare.retarget(", self.TOOL)

    def test_it_runs_only_on_a_mac(self):
        self.assertIn('sys.platform != "darwin"', self.TOOL)


class TheWindowHasASmallestWidth(unittest.TestCase):
    CHECK = load("app_check")
    RETIRED = load("app_check_retired").RETIRED

    def test_the_number_in_the_app_is_the_number_the_case_holds_it_to(self):
        m = re.search(r"^let windowWidthLeast: CGFloat = (\d+)$", SWIFT, re.M)
        self.assertIsNotNone(m)
        self.assertEqual(int(m.group(1)), self.CHECK.WIDTH_LEAST)

    def test_the_main_window_takes_it_as_its_least_content_width_and_no_other_file_does_for_it(self):
        status = (APP / "StatusApp.swift").read_text(encoding="utf-8")
        self.assertIn("window.contentMinSize = NSSize(width: windowWidthLeast, height: 0)", status)
        users = [n for n in app_source.names() if "windowWidthLeast" in (APP / n).read_text(encoding="utf-8")]
        self.assertEqual(["StatusApp.swift"], sorted(users))

    def test_the_page_measure_retired_with_the_page(self):
        # The least width was measured on the page's Todo tab and head; with no page in the window (0.97.0, P7b) the case retired, and the
        # app's own tab row and head are held at the least width by the P7b case named as its replacement.
        row = next(r for r in self.RETIRED if r[0] == "the window has a smallest width")
        self.assertEqual("P7b: at its least width the tab row and the head cut nothing", row[1])
        self.assertIn(row[1], [n for n, _ in self.CHECK.CASES])
        for gone in ("TODO_ROWS", "HEAD_FIT", "head_all", "cut_at", "measure_todo_width"):
            self.assertFalse(hasattr(self.CHECK, gone), gone)

    def test_the_cases_for_it_are_listed_and_the_old_seventeen_are_still_there(self):
        names = [n for n, _ in self.CHECK.CASES]
        self.assertEqual(230 - len([r for r in self.RETIRED if r[1] != r[0]]) + len(load("app_check_retired").ADDED), len(names))     # 63 at the start of 0.90.0, one for the search in the Threads list, eight for the dialogs the app draws, one for the Overview as one surface, four for the lists off and four for the head six for the native Overview less the four with the lists off (0.91.0), three for the columns, the graph card's title and its scrolling, five for Your work and the Threads rows, and four for the buttons of Waiting on you now (0.91.1), the page click, the button and its menu, the page's one-job button, and the three of the Threaded Todo view (0.91.2), and the three of the Threads card's lone project, zone headings and first paint, and the nine of the Context queue the app draws (0.92.0), and seven for the Context queue's fix round (0.92.0: the page's open queue closed, the done screen, looks forgotten, numbers, keys, undo once, the logs), and one for the queue's keys with real key events, and one for a late tab from the page (0.92.0), and one for the queue's keys when the pane is hidden or the day picker has the keyboard, two for the closing request with no assistant and one unreadable document, and one for a look forgotten when the kept check result changes (0.92.1), and four for the held words (0.93.0: a queue that gives way on two unreadable documents, on the wait and when the helper stops shows them, and they are kept through a quit), and seven for the fix round (0.93.0: the update held, remote access with its own address, Settings taken over with the dialog open, saves one at a time, the window read when it opens, the opening work shortcuts, and a helper that stops with words held), and one for the duties' request and nine for status-0931 (0.93.1), and two for its fix round (0.93.1: Show both for a drifted file, and no Checks card beside a Context tab), and four for status-0931's second run (0.93.1: one column of fields in each Settings section, Older pages' Full list, one zone control at twenty zones, and the date at the end of every Todo line), and one for the design fixes (0.93.1: the Status job rows keep one column each and the cards equal margins), and nine for look-0940 (0.94.0: three for the flat Todo list, six for Status as the page draws it), and one for remote-0940 (0.94.0: the remote access text in a region that groups digits), and one for the fix round (0.94.0: a disk without locks is said in the Status tab), and shell-0950's (0.95.0, tools/app_check_shell.py): the tab row with no page, an Overview row to the repositories (L4), five for P2, one for P3, one for P5, one for P4, and four for remote-0950 (0.95.0: Remote access spaced, Release notes and the links, the help buttons, the Ask box's Escape), and two for the 0.95.0 fix round (Reset view stays reset, M2; the graph's following carried over, M4) And shell-0960 (0.96.0): one for P6c (the desk and the sessions from the helper), three for P6e (the tab, Settings, the one-time reads), one for P6a (Waiting on you now whole), one for L4 (the inboxes' row once), one for P6b (the badges), one for P6f (a stale Explore written by its own writer), one for L6 (the head's older time) and one for P6d (an outbox machine's Todo), and one for the fix round (M4: Commit them keeps the page's Undo), and two for the second fix round (N1: Commit them commits its own zone when two zones say the same; L9: the Todo badge is the zone in view's with a page loaded).; three for shell-0970 P7a (0.97.0), two for P7d, five for P7c, two for P7b, one for P7h
        self.assertNotIn("the window has a smallest width", names)

    def test_the_width_shots_are_still_there(self):
        # the 390-point shots of the waiting subtitle went with --shots (0.97.0, P7e): the window holds no page to hold
        self.assertIn("(WIDTH_LEAST, 1280)", __import__("inspect").getsource(self.CHECK.take_width_shots))


if __name__ == "__main__":
    unittest.main()
