"""The app's snapshot of its menu and panel (tools/app_snapshot.py, AppSnapshot.swift) and the window's least width.

The snapshot itself needs the scratch app and runs from the command line on a Mac:

    python3 tools/app_snapshot.py WORKSPACE ...
    python3 tools/app_check.py --only "smallest width" --only "say the page"

Here: what the page's rows say for an invented menu message, the comparison and its allow list, that the snapshot reads and
runs nothing, that the words the tool holds as fixed are the words the app draws, and that the least width the window keeps is
the one the case holds it to.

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


def message(**more):
    """A menu message as the page sends it, with invented rows (Acme and Birch, a thread of each)."""
    data = {"trouble": False,
            "zones": [{"z": "Work", "p": [{"n": "Acme", "u": "file:///ws/Acme.md", "f": "/ws/Acme", "w": "Acme",
                                           "t": [{"n": "Pricing", "u": "file:///ws/Pricing.md", "f": "/ws/Pricing", "w": "Pricing", "s": "working"}]},
                                          {"n": "Birch", "u": "file:///ws/Birch.md"}]},
                      {"z": "Home", "p": []}],
            "intake": {"n": "Process the Inbox", "w": "process the inbox", "f": "/ws", "c": 3, "b": [["Work", 2], ["Home", 1]]},
            "questions": {"g": {"Work": [{"h": "Acme", "n": 2}]}, "k": 0}}
    msg = {"data": data, "place": "Work", "def": "claude", "note": True, "launchers": ["finder", "claude"]}
    msg.update(more)
    return msg


class WhatThePageSaysItShows(unittest.TestCase):
    def setUp(self):
        self.mod = load("app_snapshot")

    def test_the_menu_lists_the_zone_in_view_with_its_rows_and_their_actions(self):
        lines = self.mod.page_menu(message())
        self.assertEqual(["menu:", "  field: Find a project or thread", "  item: Process the Inbox · 3 waiting",
                          "  item: Context · 2 open", "  ---", "  header: Work",
                          "  row: Acme", "    actions: Open the note, Reveal in Finder, Open in Claude*",
                          "    ---", "    header: Threads",
                          "    row: Pricing | dot=blue", "      actions: Open the note, Reveal in Finder, Open in Claude*",
                          "  row: Birch", "    actions: Open the note*"], lines[:14])
        self.assertEqual(self.mod.APP_MENU_END, lines[14:])

    def test_the_panel_lists_the_same_rows_with_the_zone_in_capitals(self):
        lines = self.mod.page_panel(message())
        self.assertEqual(["panel:", "  mark: Garrick", "  title: Garrick", "  field: Find a project or thread",
                          "  inbox: Process the Inbox · 3 waiting | Work 2 · Home 1 (button)",
                          "  context: Context · 2 open (button)", "  zone: WORK",
                          "    row: Acme", "      actions: Open the note, Reveal in Finder, Open in Claude*",
                          "      row: Pricing | dot=blue", "        actions: Open the note, Reveal in Finder, Open in Claude*",
                          "    row: Birch", "      actions: Open the note*",
                          "  searches: Work, Home"], lines[:14])
        self.assertEqual(self.mod.APP_PANEL_END, lines[14:])

    def test_trouble_is_said_on_the_mark(self):
        msg = message()
        msg["data"]["trouble"] = True
        self.assertIn("  mark: Garrick: something on the status tab failed", self.mod.page_panel(msg))

    def test_the_default_falls_back_to_the_note_and_then_to_the_first_action(self):
        row = {"n": "Acme", "u": "file:///a.md", "f": "/a"}
        self.assertEqual([("Open the note", True), ("Open in Codex", False)], self.mod.actions(row, {"def": "claude", "launchers": ["codex"]}))
        self.assertEqual([("Reveal in Finder", True)], self.mod.actions({"n": "B", "f": "/b"}, {"def": "claude", "launchers": ["finder"], "note": False}))
        self.assertEqual([], self.mod.actions({"n": "C"}, {"launchers": ["finder"]}))

    def test_a_place_the_page_does_not_know_falls_back_to_work_and_then_to_every_zone(self):
        self.assertEqual(["Work"], [z["z"] for z in self.mod.shown_zones(message(place="Gone"))])
        msg = message(place="Gone")
        msg["data"]["zones"][0]["z"] = "Away"
        self.assertEqual(["Away", "Home"], [z["z"] for z in self.mod.shown_zones(msg)])

    def test_the_inbox_row_by_what_waits_and_what_can_take_it(self):
        empty = message()
        empty["data"]["intake"]["c"] = 0
        self.assertIn("  item: Inbox empty (off)", self.mod.page_menu(empty))
        self.assertIn("  inbox: Inbox empty (status)", self.mod.page_panel(empty))
        alone = message(launchers=["finder"])
        self.assertIn("  item: Process the Inbox · 3 waiting  switch on an assistant in Settings (off)", self.mod.page_menu(alone))
        self.assertIn("(status) | " + self.mod.NO_ASSISTANT, "\n".join(self.mod.page_panel(alone)))
        self.assertFalse([l for l in self.mod.page_menu(message(data={"zones": []})) if "inbox" in l.lower()])

    def test_the_context_row_names_each_group_and_never_adds_two(self):
        msg = message()
        msg["data"]["questions"] = {"g": {"Work": [{"h": "Acme", "n": 2}, {"h": "Birch", "n": 1}, {"h": "Cedar", "n": 0}]}, "k": 4}
        self.assertEqual("Context · Acme 2 · Birch 1 · Knowledge 4", self.mod.questions_title(msg))
        msg["data"]["questions"] = {"g": {}, "k": 0}
        self.assertEqual("Context", self.mod.questions_title(msg))
        msg["data"]["questions"] = {"k": 3}
        self.assertIsNone(self.mod.questions_title(msg))

    def test_a_zone_with_no_projects_says_so_and_a_page_with_no_menu_says_none(self):
        lines = self.mod.page_rows(message(place="Home"))
        self.assertIn("  item: No live projects (off)", lines)
        self.assertIn("    none: No live projects", lines)
        self.assertEqual(["menu: none", "panel: none"], self.mod.page_rows(None))

    def test_a_row_the_page_sends_oddly_is_not_a_crash(self):
        msg = message()
        msg["data"]["zones"][0]["p"] = [{"n": None}, "x", {"n": "A", "t": "nope"}]
        self.assertTrue(self.mod.page_rows(msg))


class EveryDifferenceIsNamed(unittest.TestCase):
    def setUp(self):
        self.mod = load("app_snapshot")

    def test_the_same_lines_have_no_difference(self):
        self.assertEqual([], self.mod.differences(["a", "b"], ["a", "b"]))

    def test_a_differing_line_and_a_missing_one_are_named_with_their_numbers(self):
        self.assertEqual([(2, "x", "b"), (3, "<no line>", "c")], self.mod.differences(["a", "x"], ["a", "b", "c"]))

    def test_an_allowed_pair_passes_only_with_a_reason_and_only_for_its_seed(self):
        allow = [{"app": "x", "page": "b", "reason": "the app words it so", "seed": "full"}]
        self.assertEqual([], self.mod.differences(["a", "x"], ["a", "b"], "full", allow))
        self.assertEqual([(2, "x", "b")], self.mod.differences(["a", "x"], ["a", "b"], "none", allow))
        self.assertEqual([(2, "x", "b")], self.mod.differences(["a", "x"], ["a", "b"], "full", [{"app": "x", "page": "b", "reason": ""}]))
        self.assertEqual([(2, "x", "b")], self.mod.differences(["a", "x"], ["a", "b"], "full", [{"app": "x", "page": "c", "reason": "r"}]))

    def test_the_allow_list_is_empty(self):
        self.assertEqual([], self.mod.ALLOWED)

    def test_the_workspace_folder_is_written_as_a_name_and_nothing_else_is_changed(self):
        self.assertEqual(["row: Acme | <ws>/Acme", "row: B"], self.mod.normalise(["row: Acme | /tmp/w/ws/Acme", "row: B"], "/tmp/w/ws"))


class TheWordsTheToolHoldsAreTheAppsOwn(unittest.TestCase):
    """The page's side knows the rows the app owns only as words, so each of them is held to where the app draws it."""

    def setUp(self):
        self.mod = load("app_snapshot")

    def test_the_fixed_words_are_drawn_by_the_app(self):
        menu = (APP / "AppMenu.swift").read_text(encoding="utf-8")
        panel = (APP / "AppPanel.swift").read_text(encoding="utf-8")
        for word in (self.mod.PLACEHOLDER,):
            self.assertIn('"%s"' % word, menu)
            self.assertIn('"%s"' % word, panel)
        for word in ("Open Garrick", "Settings…", "Quit Garrick"):
            self.assertIn('"%s"' % word, menu)
        for word in ("Open Garrick", "Settings", "Quit Garrick"):
            self.assertIn('.help("%s")' % word, panel)
        keep = (APP / "AppKeepAwake.swift").read_text(encoding="utf-8")
        for word in ("Off", "For 1 Hour", "For 3 Hours", "Until Turned Off", "While an Agent Is Working", "Display Stays On Too"):
            self.assertIn('"%s"' % word, keep)
        self.assertIn('"Keep Awake"', keep)
        self.assertIn('"Keep Awake" + awakeState()', panel)

    def test_the_labels_and_the_trouble_words_are_the_apps(self):
        menu = (APP / "AppMenu.swift").read_text(encoding="utf-8")
        for key, text in self.mod.LABELS.items():
            self.assertRegex(menu, r'case "%s": return "%s"' % (key, re.escape(text)))
        self.assertIn('let troubleSaid = "%s"' % self.mod.TROUBLE, (APP / "Garrick.swift").read_text(encoding="utf-8"))
        self.assertIn(self.mod.NO_ASSISTANT, (APP / "AppInbox.swift").read_text(encoding="utf-8"))

    def test_the_footer_and_the_search_are_what_the_snapshot_prints(self):
        snap = (APP / "AppSnapshot.swift").read_text(encoding="utf-8")
        self.assertIn('"  footer: ' + ", ".join(("Open Garrick", "Settings", "Quit Garrick")) + '"', snap)
        self.assertIn("  footer: Open Garrick, Settings, Quit Garrick", self.mod.APP_PANEL_END)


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

    def test_the_number_in_the_app_is_the_number_the_case_holds_it_to(self):
        m = re.search(r"^let windowWidthLeast: CGFloat = (\d+)$", SWIFT, re.M)
        self.assertIsNotNone(m)
        self.assertEqual(int(m.group(1)), self.CHECK.WIDTH_LEAST)

    def test_the_main_window_takes_it_as_its_least_content_width_and_no_other_file_does_for_it(self):
        status = (APP / "StatusApp.swift").read_text(encoding="utf-8")
        self.assertIn("window.contentMinSize = NSSize(width: windowWidthLeast, height: 0)", status)
        users = [n for n in app_source.names() if "windowWidthLeast" in (APP / n).read_text(encoding="utf-8")]
        self.assertEqual(["StatusApp.swift"], sorted(users))

    def test_the_least_width_is_the_measure_with_the_head_and_it_is_over_the_pages_narrow_layout(self):
        # The page's narrow layout stacks its head in two rows from 820 points down (status.py's media query); the measure with the head
        # finds the head fits on every tab from 838; the least width is the measure, rounded up to ten. The head is part of what the case measures.
        page = (ROOT / "extras" / "status" / "status.py").read_text(encoding="utf-8")
        self.assertIn("@media (max-width:820px){header.bar{flex-wrap:wrap", page)
        self.assertEqual(0, self.CHECK.WIDTH_LEAST % 10)
        self.assertGreater(self.CHECK.WIDTH_LEAST, 820)            # the narrow layout's head overlaps the page: the floor is above it
        self.assertIn("head_all(d)", __import__("inspect").getsource(self.CHECK.todo_layout))      # the head is read with the rows, on every tab
        src = __import__("inspect").getsource(self.CHECK.head_all)
        self.assertLess(src.index('"overview"'), src.index('"status"'))
        self.assertLess(src.index('"status"'), src.index('"todo"'))
        self.assertIn('layout["head"]', __import__("inspect").getsource(self.CHECK.cut_at))

    def test_the_case_says_what_the_drag_proves_and_what_it_does_not(self):
        doc = self.CHECK.case_the_window_has_a_smallest_width.__doc__
        self.assertIn("What the drag step proves", doc)
        self.assertIn("does not prove", doc)
        self.assertIn("AppKit", doc)

    def test_the_measure_counts_a_cut_and_a_sideways_scroll_and_not_wrapped_text(self):
        rows = self.CHECK.TODO_ROWS
        self.assertIn("scrollWidth>W", rows)
        self.assertIn("b.right>W", rows)
        self.assertNotIn("lineHeight", rows)

    def test_the_cases_for_it_are_listed_and_the_old_seventeen_are_still_there(self):
        names = [n for n, _ in self.CHECK.CASES]
        self.assertEqual(230, len(names))     # 63 at the start of 0.90.0, one for the search in the Threads list, eight for the dialogs the app draws, one for the Overview as one surface, four for the lists off and four for the head six for the native Overview less the four with the lists off (0.91.0), three for the columns, the graph card's title and its scrolling, five for Your work and the Threads rows, and four for the buttons of Waiting on you now (0.91.1), the page click, the button and its menu, the page's one-job button, and the three of the Threaded Todo view (0.91.2), and the three of the Threads card's lone project, zone headings and first paint, and the nine of the Context queue the app draws (0.92.0), and seven for the Context queue's fix round (0.92.0: the page's open queue closed, the done screen, looks forgotten, numbers, keys, undo once, the logs), and one for the queue's keys with real key events, and one for a late tab from the page (0.92.0), and one for the queue's keys when the pane is hidden or the day picker has the keyboard, two for the closing request with no assistant and one unreadable document, and one for a look forgotten when the kept check result changes (0.92.1), and four for the held words (0.93.0: a queue that gives way on two unreadable documents, on the wait and when the helper stops shows them, and they are kept through a quit), and seven for the fix round (0.93.0: the update held, remote access with its own address, Settings taken over with the dialog open, saves one at a time, the window read when it opens, the opening work shortcuts, and a helper that stops with words held), and one for the duties' request and nine for status-0931 (0.93.1), and two for its fix round (0.93.1: Show both for a drifted file, and no Checks card beside a Context tab), and four for status-0931's second run (0.93.1: one column of fields in each Settings section, Older pages' Full list, one zone control at twenty zones, and the date at the end of every Todo line), and one for the design fixes (0.93.1: the Status job rows keep one column each and the cards equal margins), and nine for look-0940 (0.94.0: three for the flat Todo list, six for Status as the page draws it), and one for remote-0940 (0.94.0: the remote access text in a region that groups digits), and one for the fix round (0.94.0: a disk without locks is said in the Status tab), and shell-0950's (0.95.0, tools/app_check_shell.py): the tab row with no page, an Overview row to the repositories (L4), five for P2, one for P3, one for P5, one for P4, and four for remote-0950 (0.95.0: Remote access spaced, Release notes and the links, the help buttons, the Ask box's Escape), and two for the 0.95.0 fix round (Reset view stays reset, M2; the graph's following carried over, M4) And shell-0960 (0.96.0): one for P6c (the desk and the sessions from the helper), three for P6e (the tab, Settings, the one-time reads), one for P6a (Waiting on you now whole), one for L4 (the inboxes' row once), one for P6b (the badges), one for P6f (a stale Explore written by its own writer), one for L6 (the head's older time) and one for P6d (an outbox machine's Todo), and one for the fix round (M4: Commit them keeps the page's Undo), and two for the second fix round (N1: Commit them commits its own zone when two zones say the same; L9: the Todo badge is the zone in view's with a page loaded).; three for shell-0970 P7a (0.97.0), two for P7d, five for P7c, two for P7b, one for P7h
        self.assertIn("the window has a smallest width", names)
        self.assertIn("the menu and the panel say the page's rows", names)
        self.assertEqual("a clock set back does not pass over new pages", names[16])

    def test_the_390_check_is_still_there_beside_it(self):
        self.assertIn("for width in (390, 1280)", __import__("inspect").getsource(self.CHECK.take_shots))
        self.assertIn("(WIDTH_LEAST, 1280)", __import__("inspect").getsource(self.CHECK.take_width_shots))


if __name__ == "__main__":
    unittest.main()
