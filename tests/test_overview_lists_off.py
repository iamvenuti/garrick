"""The app's lists are off in a normal launch (0.90.1, #780, O1): what can be held without a window.

The app cases run in a scratch app on a Mac:

    python3 tools/app_check.py --only "lists are off"        # the page draws its three cards; Park and Wake; a card kept after a rebuild
    python3 tools/app_check.py --only "apps lists"           # the lists' own cases, under the drive's switch

Here: that the app's lists are off in every launch but a scratch build started with the drive's switch, that no part of the
app asks the page to hide a card or reads the page's needs card while they are off, that Park and Wake stay the app's,
and that every case of the lists' own code runs under the switch.

    cd tests && python3 -m unittest test_overview_lists_off
"""

import importlib.util
import inspect
import re
import sys
import unittest
from pathlib import Path

import app_source

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / "tools"
APP = ROOT / "extras" / "status" / "app"
SWIFT = app_source.read(APP)
WORK = app_source.read(APP, only="AppWork.swift")


def load(name):
    sys.path.insert(0, str(TOOLS))
    try:
        spec = importlib.util.spec_from_file_location(name, TOOLS / (name + ".py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    finally:
        sys.path.remove(str(TOOLS))


CHECK = load("app_check")


def member(source, signature):
    start = source.index(signature)
    return source[start:source.index("\n\t}\n", start) + 4]


class TheListsAreOffInEveryLaunchButADrivenScratchOne(unittest.TestCase):
    def test_the_switch_is_the_scratch_drive_and_one_argument(self):
        self.assertIn('let listsOn = driving && CommandLine.arguments.contains("--worklists")', WORK)
        # nowhere else in the app is it read, and no environment variable, page message or default reaches it
        code = [l for l in SWIFT.splitlines() if "--worklists" in l and not l.strip().startswith("//")]
        self.assertEqual(1, len(code), code)
        for never in ("ProcessInfo", "environment", "UserDefaults", "defaults.bool"):
            self.assertNotIn(never, "\n".join(l for l in WORK.splitlines() if "listsOn" in l))
        self.assertIn("let driving = CommandLine.arguments.contains(\"--drive\")", SWIFT)

    def test_with_the_lists_off_nothing_is_drawn_read_or_told_to_the_page(self):
        tell = member(WORK, "func tell()")
        self.assertIn("guard listsOn else { return }", tell)
        self.assertLess(tell.index("guard listsOn"), tell.index("evaluateJavaScript"))
        refresh = member(WORK, "func refreshNeeds()")
        self.assertIn("guard listsOn, enabled else { return }", refresh)
        doc = member(WORK, "func document(")
        off = doc[:doc.index("work.apply(doc)")]
        self.assertIn("if !listsOn {", off)
        self.assertIn("return\n\t\t}", off)
        self.assertNotIn("enabled = true", off)
        self.assertNotIn("Timer", off)
        # the timer, the only caller of the page's card, starts only after the guard
        self.assertGreater(doc.index("Timer.scheduledTimer"), doc.index("work.apply(doc)"))

    def test_nothing_else_sets_a_class_that_hides_a_page_card_or_injects_a_list_flag_unconditionally(self):
        for name in ("appwork", "appthreads", "appwaiting"):
            files = [n for n in app_source.names() if name in (APP / n).read_text(encoding="utf-8")]
            self.assertEqual(["AppWork.swift"], files, name)
        bridge = app_source.read(APP, only="AppBridge.swift")
        line = [l for l in bridge.splitlines() if "GarrickWorkList" in l][0]
        for flag, cond in (("GarrickWorkList", "nativeWork.enabled == true"), ("GarrickThreadsList", "nativeWork.threadsDrawn == true"),
                           ("GarrickWaitingList", "nativeWork.needsDrawn == true")):
            self.assertIn(cond + ' ? "window.%s=true;"' % flag, line)

    def test_the_lists_flags_all_need_the_lists_to_be_enabled_and_it_never_is_with_the_switch_off(self):
        self.assertIn("var needsDrawn: Bool { enabled && needs.loaded }", WORK)
        self.assertIn("var threadsDrawn: Bool { enabled && threadsEnabled", WORK)
        # `enabled` becomes true in one place only, past the listsOn guard of document()
        self.assertEqual(1, len(re.findall(r"^\t\tenabled = true$", WORK, re.M)))

    def test_park_and_wake_stay_the_apps_with_the_lists_off(self):
        doc = member(WORK, "func document(")
        off = doc[:doc.index("work.apply(doc)")]
        self.assertIn('workActions.nativeZoned += ["park", "wake"]', off)
        self.assertIn("workActions.addNativeVerbs()", off)

    def test_the_state_says_whether_the_switch_is_on(self):
        self.assertIn('"listsOn": listsOn', member(WORK, "func state()"))
        self.assertIn('"needsReads": needs.reads', member(WORK, "func state()"))

    def test_the_native_todo_tab_and_the_tab_row_are_as_they_were(self):
        todo = app_source.read(APP, only="AppTodo.swift")
        self.assertIn("workActions.startNative(zoned: [\"todo-done\"", todo)
        self.assertNotIn("listsOn", todo)


class EveryCaseOfTheListsRunsUnderTheSwitch(unittest.TestCase):
    LIST_OPS = ('"worklistact"', '"worklistfeed"', '"needsact"', "GarrickWorkList", "GarrickThreadsList", "GarrickWaitingList", "'appwork'", "'appthreads'", "'appwaiting'")

    def test_a_case_that_needs_the_lists_has_the_switch_and_one_that_has_it_needs_the_lists(self):
        for name, fn in CHECK.CASES:
            src = inspect.getsource(fn)
            needs = any(op in src for op in self.LIST_OPS) or 'd.ask("worklist"' in src
            if name.startswith("with the lists off") or name == "the Overview is one surface":
                self.assertFalse(getattr(fn, "lists", False), name)
                continue
            if needs:
                self.assertTrue(getattr(fn, "lists", False), "%s needs the lists and does not set the switch" % name)

    def test_the_eight_list_cases_run_under_the_switch(self):
        under = [n for n, f in CHECK.CASES if getattr(f, "lists", False)]
        self.assertEqual(8, len(under), under)

    def test_the_drive_passes_the_switch_only_to_a_case_that_sets_it(self):
        src = inspect.getsource(CHECK.Drive.__init__)
        self.assertIn('(["--worklists"] if lists else [])', src)
        main = inspect.getsource(CHECK.main)
        self.assertEqual(5, main.count('lists=getattr(case, "lists", False)'))      # each way a case starts an app


class TheLastReleasesAppIgnoresTheSwitch(unittest.TestCase):
    def test_a_case_of_the_lists_still_names_no_other_argument(self):
        self.assertEqual(1, len(re.findall(r'"--worklists"', inspect.getsource(CHECK.Drive.__init__))))


class TheCasesWithTheListsOffAreThere(unittest.TestCase):
    NAMES = ("with the lists off the page draws its three cards",
             "with the lists off the page draws its three cards on 70 pieces of work",
             "with the lists off a card dragged, moved or hidden stays so after a rebuild",
             "with the lists off Park and Wake are still the app's")

    def test_the_four_cases_are_listed_and_none_sets_the_switch(self):
        cases = dict(CHECK.CASES)
        for name in self.NAMES:
            self.assertIn(name, cases)
            self.assertFalse(getattr(cases[name], "lists", False), name)
        self.assertEqual("overview", cases[self.NAMES[1]].seed)

    def test_the_cases_read_what_the_app_says_and_what_the_page_draws(self):
        src = inspect.getsource(CHECK.lists_are_off)
        for want in ('st["listsOn"] is False', 'st["enabled"] is False', 'st["shown"] is False', 'st["needsReads"] == 0',
                     "GarrickWorkList", "OVERVIEW_CARDS", 'c["grip"] and c["move"] and c["hide"]', 'd.ask("todo")["enabled"] is True'):
            self.assertIn(want, src)

    def test_the_card_case_drags_moves_hides_and_builds_the_page_again(self):
        src = inspect.getsource(CHECK._layout_kept_case)
        for want in ("dragstart", "drop", ".totab", ".hide", "settle_page", "location.reload", "garrick-status-layout"):
            self.assertIn(want, src)

    def test_a_case_that_changes_the_layout_puts_none_back_and_one_that_reads_it_starts_from_none(self):
        outer = inspect.getsource(CHECK.case_with_the_lists_off_a_card_dragged_moved_or_hidden_stays_so_after_a_rebuild)
        self.assertIn("clear_layout(d)", outer)
        self.assertIn("finally:", outer)
        self.assertIn("removeItem('garrick-status-layout')", outer)
        for fn in (CHECK.case_the_overview_is_one_surface, CHECK.lists_are_off):
            self.assertIn("clear_layout(d)", inspect.getsource(fn))

    def test_the_park_case_hands_the_pages_request_to_the_app_and_expects_it_to_own_it(self):
        src = inspect.getsource(CHECK.case_with_the_lists_off_park_and_wake_are_still_the_apps)
        for want in ("GarrickAct", '"park"', '"wake"', 'before + 1', "busy"):
            self.assertIn(want, src)

    def test_the_snapshot_asks_for_the_lists_only_with_its_work_comparison(self):
        snap = (TOOLS / "app_snapshot.py").read_text(encoding="utf-8")
        self.assertIn('lists=work)', snap)




if __name__ == "__main__":
    unittest.main()
