"""Status drawn by the app (0.93.1, T2): the page's side and the app's source, held where no Mac is needed.

    cd tests && python3 -m unittest test_status_native

The cases that run the app (tools/app_check_status.py) need a Mac and are run by tools/app_check.py. Held here:

    the page     an app that draws Status hides the page's own Status tab from the first paint, and the tab is in the page, whole, for an app that does not
    the cases    every case is registered once, and each drive command a case sends is one the app answers
    the app      the helper is asked for the `status` document; *Run now* and *Fix* send through the one owner of what is in flight and never straight to the script, with the
                 request the document gives; the card the app draws has the cut-down calls table; every file is in sources.txt; the page's words are the app's words
    the docs     the page of the status docs says what the app draws
"""
from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

sys.dont_write_bytecode = True

import fake_cmux  # noqa: E402
from test_status import StatusCase, status  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
APP = REPO / "extras" / "status" / "app"
sys.path.insert(0, str(REPO / "tools"))


def setUpModule():
    fake_cmux.start()


def tearDownModule():
    fake_cmux.stop()


def read(path):
    return path.read_text(encoding="utf-8")


class TestThePage(StatusCase):
    def test_the_page_hides_its_own_tab_for_an_app_that_draws_status_and_only_then(self):
        src = read(REPO / "extras" / "status" / "status.py")
        css = status.first_paint_css({"launchers": {}}) if hasattr(status, "first_paint_css") else ""
        self.assertIn("if(window.GarrickStatus)document.documentElement.classList.add('appstatus');", src)
        self.assertIn("window.GarrickStatusNative=function(on)", src)
        rule = 'html.appstatus #tab-status,html.appstatus[data-tab="status"] #tab-status{display:none!important}'
        self.assertIn(rule, css)
        self.assertIn(rule, src)

    def test_the_page_still_draws_its_whole_tab_for_a_browser(self):
        """The class is added only by the app (`window.GarrickStatus`): a page that is not told keeps the tab, with its cards."""
        page = self.page()
        self.assertIn('id="tab-status"', page)
        self.assertNotIn('class="appstatus"', page)
        self.assertIn('id="only"', page)


class TestTheCases(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import app_check_status as cases
        cls.cases = cases

    def test_the_cases_are_registered(self):
        self.assertEqual(16, len(self.cases.CASES))
        self.assertEqual(len({n for n, _ in self.cases.CASES}), len(self.cases.CASES))
        names = " ".join(n for n, _ in self.cases.CASES)
        for word in ("failed job", "old check result", "Fix", "calls card", "page's own tab is hidden", "Show both", "Context tab"):
            self.assertIn(word, names)

    def test_each_drive_command_a_case_sends_is_answered_by_the_app(self):
        src = read(REPO / "tools" / "app_check_status.py")
        drive = read(APP / "AppDriveStatus.swift")
        for op in set(re.findall(r'd\.ask\("(status[a-z]*)"', src)):
            self.assertIn('case "%s"' % op, drive, op)
        for do in set(re.findall(r'do="([a-z]+)"', src)):
            self.assertIn('case "%s"' % do, drive, do)

    def test_a_case_that_presses_sends_the_pages_request_and_reads_the_bridge(self):
        src = read(REPO / "tools" / "app_check_status.py")
        self.assertIn('{"verb": "run", "job": "acme-export"}', src)
        self.assertIn('"verb": "fix", "zone": "Work"', src)
        self.assertIn('m["act"]', src)

    def test_the_buttons_and_the_switch_are_pressed_through_the_control_not_the_model(self):          # M8
        src = read(REPO / "tools" / "app_check_status.py")
        for ident in ("status-run-acme-export", "status-fix-0", "status-job-acme-export", "status-only", "status-showboth-0"):
            self.assertIn('press(d, "%s")' % ident, src, ident)
        self.assertNotIn('do="open"', src)
        self.assertNotIn('do="only"', src)
        drive = read(APP / "AppDriveStatus.swift")
        self.assertIn("AXUIElementPerformAction(hit, kAXPressAction", drive)
        self.assertIn('"no Run now"', drive, "the drive refuses to run a job whose row has no Run now")

    def test_a_case_leaves_nothing_of_its_own_in_the_scratch_app(self):
        src = read(REPO / "tools" / "app_check_status.py")
        self.assertEqual(src.count("    finally:\n        clean(d)"), len(self.cases.CASES), "each case cleans up in its finally")
        self.assertNotIn("defaults write", src)


class TestTheApp(unittest.TestCase):
    def test_the_files_are_in_sources(self):
        sources = read(APP / "sources.txt").split()
        for name in ("AppStatus.swift", "AppDriveStatus.swift"):
            self.assertIn(name, sources)

    def test_the_helper_is_asked_for_the_status_document_and_the_app_draws_from_it(self):
        live = read(APP / "AppLive.swift")
        self.assertRegex(live, r'"draws": \[[^\]]*"context", "settings", "status"')
        self.assertIn("nativeStatus.document(doc)", live)
        self.assertIn('name != "status"', live, "a Status document that changes never asks for a page build: its own ages would loop")

    def test_run_now_and_fix_send_through_the_one_owner_of_what_is_in_flight(self):
        model = read(APP / "AppStatus.swift")
        self.assertIn("workActions.act(request", model)
        code = re.sub(r"//.*", "", model)
        self.assertNotIn("page_action", code)
        self.assertNotIn("Process(", code)
        self.assertNotIn("NSTask", code)
        # the request is the one the document gives: Run now sends the row's `run`, Fix the finding's `request`
        self.assertIn('if let run = job["run"] as? StJSON', model)
        self.assertIn('if let request = f["request"] as? StJSON', model)
        self.assertIn("m.press(run)", model)
        self.assertIn("m.press(request)", model)

    def test_show_both_is_drawn_for_each_drifted_file_and_asks_for_the_pages_reveal(self):          # M5
        model = read(APP / "AppStatus.swift")
        self.assertIn('doc["drift"] as? [StJSON]', model)
        self.assertIn('Button("Show both") { m.showBoth(reveal) }', model)
        self.assertIn("self?.app?.revealBoth(row)", model, "the one owner of the Finder windows, which the page's own button reaches through the bridge")
        self.assertIn("if driving { return }", model, "a case opens no Finder window")
        bridge = read(APP / "AppBridge.swift")
        self.assertIn('body["reveal"] as? [String: Any] { return revealBoth(row) }', bridge)

    def test_a_request_the_owner_turns_away_leaves_the_button_pressable_and_the_working_line_is_the_pages(self):          # L5
        model = read(APP / "AppStatus.swift")
        self.assertIn("if !(send?(request) ?? false) { busy.remove(k) }", model)
        self.assertLess(model.index("sent.append(request)"), model.index("busy.insert(k)"))
        self.assertLess(model.index("busy.insert(k)"), model.index("if !(send?(request)"), "the key goes in first: a reply given during the send takes it out")
        self.assertIn('"Starting \\(request["job"] as? String ?? "")', model)
        self.assertIn('"Fixing \\(file)', model)
        actions = read(APP / "AppActions.swift")
        self.assertIn("func act(_ given: WorkJSON, say: String, lines: [String]?) -> Bool", actions)
        busy = actions.split("if let busy = running(zone) {", 1)[1].split("var q = given", 1)[0]
        self.assertEqual(2, busy.count("return false"), "a busy zone and a full list both say that nothing was sent")

    def test_the_helper_is_never_used_to_write(self):
        drive = re.sub(r"//.*", "", read(APP / "AppDriveStatus.swift"))
        # the drive saves the pane as a picture where a case says (`statusshot`, the cases read an icon's colour from it): the one write the drive file has, and never a note
        self.assertEqual(1, drive.count("write(to: URL(fileURLWithPath: path))"))
        code = re.sub(r"//.*", "", read(APP / "AppStatus.swift") + drive.replace("write(to: URL(fileURLWithPath: path))", ""))
        for word in ("FileManager", "write(to", "createFile", "UserDefaults"):
            self.assertNotIn(word, code)
        # The one thing kept is the switch "Only what needs attention", in the app's own settings under one key, as the page keeps it in its own storage (0.94.0, L8): never a note.
        uses = re.findall(r"defaults\.\w+\([^)]*\)", code)
        self.assertTrue(uses and all('"status.only"' in u for u in uses), uses)
        self.assertIn('defaults.removeObject(forKey: "status.only")', code, "the key is there only while the switch is on")

    def test_every_job_rows_strip_lines_up_whatever_its_pill_and_run_now(self):
        """The pill and *Run now* each keep a column of one width, and a job with no *Run now* keeps its empty column, so the strips and ages of all rows line up."""
        code = re.sub(r"//.*", "", read(APP / "AppStatus.swift"))
        # the page's `.jobs .row` grid: 160 (least), 180, 86 and the status column, each of the last four one width
        for pin in (".frame(width: StatusMeasure.strip, alignment: .leading)", ".frame(width: StatusMeasure.age, alignment: .leading)", ".frame(width: StatusMeasure.pill, alignment: .leading)",
                    ".frame(width: StatusMeasure.run, alignment: .trailing)", ".frame(minWidth: StatusMeasure.nameLeast, maxWidth: .infinity, alignment: .leading)"):
            self.assertIn(pin, code)
        for pin in ("nameLeast: CGFloat = 160", "strip: CGFloat = 180", "age: CGFloat = 86", "margin: CGFloat = 30"):
            self.assertIn(pin, read(APP / "AppStatus.swift"))
        self.assertRegex(code, r'Button\("Run now"\)[\s\S]{0,300}\} else \{\s*Color\.clear')

    def test_the_calls_table_is_the_cut_down_one(self):
        """#755: one line for each job with its calls, cost and failed runs; no Refused tools, Turns or Capped; a zero as an en dash; a name never wraps."""
        model = read(APP / "AppStatus.swift")
        for word in ("Refused tools", "Turns", "Capped"):
            self.assertNotIn(word, model)
        for head in ('Text("Job")', 'Text("Calls")', 'Text("Cost")', 'Text("Failed")'):
            self.assertIn(head, model)
        self.assertIn('Text(stText(r, "job")).lineLimit(1).fixedSize()', model)

    def test_the_words_are_the_pages(self):
        """The card titles, the toggle and the empty lines are the page's own, character for character."""
        model = read(APP / "AppStatus.swift")
        page = read(REPO / "extras" / "status" / "status.py")
        for words in ("Scheduled jobs", "Assistant calls", "Repositories", "Wikis", "Only what needs attention", "No git repositories found.", "No wiki logs found.", "No calls yet.",
                      "Run now", "Steps, last run", "Last runs", "Log"):
            self.assertIn(words, model, words)
            self.assertIn(words, page, words)
        self.assertIn("with changes", model)
        self.assertIn("with changes", page)

    def test_the_helper_does_not_watch_what_status_reads_so_the_app_asks_again(self):
        model = read(APP / "AppStatus.swift")
        live = read(APP / "AppLive.swift")
        self.assertIn('"documents": ["status"]', model)
        self.assertIn("nativeStatus.reread()", live)
        self.assertIn("Date().timeIntervalSince(rereadAt)", model)
        self.assertIn("since > 2 || force", model)

    def test_a_document_arriving_does_not_restart_the_minute_and_a_reread_asked_too_soon_is_put_off(self):          # M6
        model = read(APP / "AppStatus.swift")
        show = model.split("func show(_ name: String)", 1)[1].split("\n\t}\n", 1)[0]
        self.assertIn("if on != was {", show)
        timer = show.split("if on != was {", 1)[1].split("\n\t\t}\n", 1)[0]
        self.assertIn("Timer.scheduledTimer(withTimeInterval: 60", timer, "the minute is started only when the tab comes")
        before = show.split("if on != was {", 1)[0]
        self.assertNotIn("timer?.invalidate()", before, "a call that changes nothing leaves the minute alone")
        reread = model.split("func reread(", 1)[1].split("\n\t}\n", 1)[0]
        self.assertIn("later = Timer.scheduledTimer", reread, "a reread asked inside the two seconds is scheduled, not dropped")
        self.assertIn("later == nil", reread)

    def test_the_tab_is_drawn_only_while_the_app_draws_the_tab_row_and_the_document_reads(self):
        model = read(APP / "AppStatus.swift")
        self.assertIn("model.readable && !forcedOff && app?.nativeTodo?.enabled == true", model)
        todo = read(APP / "AppTodo.swift")
        self.assertIn("nativeStatus.gone()", todo)
        self.assertIn("nativeStatus.show(name)", todo)
        bridge = read(APP / "AppBridge.swift")
        self.assertIn('nativeStatus.enabled ? "window.GarrickStatus=true;"', bridge)
        self.assertIn("nativeStatus.replied(request, said)", bridge)


class TestTheDocs(unittest.TestCase):
    def test_the_page_of_the_status_docs_says_what_the_app_draws(self):
        text = read(REPO / "docs" / "extras" / "status-page.md")
        self.assertIn("Status tab", text)
        self.assertIn("the Status tab is drawn by the app too", text)


if __name__ == "__main__":
    unittest.main()
