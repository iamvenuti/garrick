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

    def test_the_chevron_alone_folds_and_the_name_opens_the_card(self):
        body = THREADS[THREADS.index("struct ThreadUnitView"):]
        button = body[body.index("Button(action: { m.fold(unit, held: held) })"):body.index(".buttonStyle(.plain)")]
        self.assertIn("chevron.right", button)
        self.assertNotIn("Text(unit.project)", button)             # a click on the name is a click on the row, which opens the card
        self.assertNotIn("RowOpenButton", button)


class AZoneAndALoneProjectLookTheirPart(unittest.TestCase):
    def test_a_project_that_is_its_own_thread_lines_up_with_the_projects(self):
        body = THREADS[THREADS.index("struct ThreadUnitView"):]
        self.assertIn('ThreadLineView(m: m, row: r, under: "", project: true)', body)
        line = THREADS[THREADS.index("struct ThreadLineView"):THREADS.index("struct ThreadUnitView")]
        self.assertIn(".foregroundColor(.secondary.opacity(0.35)).frame(width: 16, height: 18)", line)   # the fold's chevron, greyed, in the fold's width

    def test_a_zone_heading_has_its_icon_in_its_colour_from_settings(self):
        self.assertIn('saved?["zones"]', THREADS)
        self.assertIn("askZoneColour($0)", THREADS)
        self.assertIn("Text(z.name).font(.title3.weight(.semibold))", THREADS)
        for icon in ("briefcase", "house", "flask", "rocket", "book", "globe", "heart", "star", "leaf", "wrench", "chart", "shield"):
            self.assertIn('"%s": [' % icon, THREADS)                                   # every icon the page offers (status.py ZONE_ICONS)


class TheCardAsksAgainWhenThePageHasLoaded(unittest.TestCase):
    def test_the_app_asks_for_every_shown_projects_layout_when_the_page_finishes_loading(self):
        self.assertIn("web.observe(\\.isLoading", THREADS)                                  # the web view says so itself: no other file is touched
        self.assertIn("change.newValue == false", THREADS)
        body = THREADS[THREADS.index("func pageLoaded()"):]
        body = body[:body.index("\n\t}\n")]
        self.assertNotIn("refreshOffers()", body)                                          # one ask for each project, not two (L9)
        self.assertIn("loadOffers(u.zone, u.project)", body)                               # every project shown, asked of or not
        self.assertIn("readZoneLooks()", body)                                             # a saved setting loads the page: the zones' looks are read again (L8)
        self.assertIn("watchPage()", THREADS[THREADS.index("func apply(_ doc"):])           # watched from the first document, once

    def test_the_cases_for_the_card_are_in_the_module_of_their_own(self):
        cases = (ROOT / "tools" / "app_check_threads.py").read_text(encoding="utf-8")
        for name in ("lines up with the other projects", "zone heading shows the icon and colour", "button is right on the first paint"):
            self.assertIn(name, cases)
        self.assertIn("app_check_threads.attach(globals())", (ROOT / "tools" / "app_check.py").read_text(encoding="utf-8"))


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
    def test_no_timer_opens_or_closes_a_card(self):
        for gone in ("cardOpenDelay", "cardCloseDelay", "cardSwapDelay", "DispatchWorkItem", "asyncAfter", "cardShow", "cardHide"):
            self.assertNotIn(gone, THREADS)
        self.assertNotIn("m.rowHover(id, on) }\n\t\t\t.background(ThreadCardAnchor", THREADS)

    def test_a_row_opens_its_card_on_a_click_and_on_a_key_and_hover_only_lights_it(self):
        card = THREADS[THREADS.index("struct ThreadCardOpens"):THREADS.index("extension View {\n\tfunc threadCard")]
        self.assertIn("Button(action: { prepare(); m.rowClick(id) }) { content.contentShape(Rectangle())", card)          # one plain button: a synthetic or real click reaches it, and the controls inside take their own presses first
        self.assertNotIn(".onTapGesture", card)
        self.assertIn(".onHover { on in hover = on; m.rowHover(id, on) }", card)
        self.assertNotIn("openCard", card[:card.index(".onKeyPress")].replace("m.rowClick", ""))        # hover reaches no opener
        self.assertRegex(THREADS, r"func rowHover\(_ id: String, _ on: Bool\) \{ if on \{ lit = id \} else if lit == id \{ lit = nil \} \}")
        self.assertIn(".onKeyPress(keys: [.space, .return])", THREADS)          # the keyboard opens it on a key press, never on focus
        self.assertNotIn(".focusable()", THREADS)
        self.assertIn(".onKeyPress(.escape)", THREADS)

    def test_a_press_outside_the_card_and_its_row_and_escape_close_it(self):
        anchor = THREADS[THREADS.index("struct ThreadCardAnchor"):]
        self.assertIn("addLocalMonitorForEvents(matching: [.leftMouseDown, .rightMouseDown, .keyDown, .scrollWheel])", anchor)
        self.assertIn("e.keyCode == 53", anchor)
        self.assertIn("e.window === pop.contentViewController?.view.window", anchor)           # on the card
        self.assertIn("view.bounds.contains(view.convert(e.locationInWindow, from: nil))", anchor)       # on its row
        self.assertIn("NSEvent.removeMonitor(monitor)", anchor)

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
        card = THREADS[THREADS.index("struct ThreadCardView"):THREADS.index("struct ThreadCardOpens")]
        order = [card.index(w) for w in ("info.name", "info.kind", "info.tags", "info.stateLine", "info.session", "info.entries")]
        self.assertEqual(sorted(order), order)

    def test_no_row_draws_a_park_button_and_park_leads_what_can_be_done(self):
        self.assertNotRegex(THREADS, r'Button\([^)]*"(Park|Wake)"')
        self.assertRegex(DIALOGS, r'if let park \{ out\.append\(DialogItem\(id: "park"')

    def test_a_folded_project_says_what_is_late_in_it(self):
        self.assertIn("without a resume block", THREADS)

    def test_the_resume_menu_draws_the_apps_icon(self):
        self.assertIn("NSWorkspace.shared.icon(forFile: path)", WORK)
        self.assertIn("case .way(let w): WayLabel(way: w)", THREADS)


class OneButtonAndOneMenu(unittest.TestCase):
    """0.91.2, T2 (#807): the row's button is named after the default way, and the card and the chevron menu draw one list."""

    def test_the_card_and_the_menu_draw_the_same_entries_and_nothing_else(self):
        card = THREADS[THREADS.index("struct ThreadCardView"):THREADS.index("struct ThreadCardOpens")]
        menu = THREADS[THREADS.index("struct RowOpenButton"):THREADS.index("struct ThreadLineView")]
        self.assertIn("ForEach(info.entries)", card)
        self.assertIn("let entries = info.entries", menu)
        self.assertIn("ForEach(entries)", menu)
        for part in (card, menu):
            self.assertNotIn("info.ways", part)
            self.assertNotIn("info.items", part)
            self.assertNotIn("moreItems", part)
        # the one list is built once, from the way list and the item list, with a divider before what is set apart
        self.assertRegex(THREADS, r"var entries: \[ThreadEntry\] \{\s*var out: \[ThreadEntry\] = ways\.map \{ \.way\(\$0\) \}")
        self.assertIn("(i.dividerBefore || afterWays)", THREADS)

    def test_the_button_is_named_from_the_default_way(self):
        self.assertIn("var buttonLabel: String { threadButtonLabel(defaultWay) }", THREADS)
        body = THREADS[THREADS.index("func threadButtonLabel"):THREADS.index("// The tooltip names the app")]
        self.assertIn('case "finder": return "Reveal"', body)
        self.assertIn('case "cmux", "claude", "codex", nil: return "Resume"', body)
        self.assertIn('default: return "Open"', body)
        self.assertIn('case "finder": return "Reveal in Finder"', THREADS)

    def test_no_row_has_more_and_the_card_has_no_checks_button(self):
        for name, text in (("threads", THREADS), ("work", WORK), ("dialogs", DIALOGS)):
            self.assertNotIn('Menu("More")', text, name)
            self.assertNotIn("DialogMenu", text, name)
            self.assertNotIn('Button("Checks")', text, name)
        self.assertNotIn("threads-more-", THREADS)

    def test_a_one_job_project_has_the_button_and_a_separate_jobs_project_has_none(self):
        self.assertIn('func showsButton(_ u: ThreadUnit) -> Bool { !u.own && u.hub != nil && dialogLayoutChip(offered(u.zone, u.project)) == "One job" }', THREADS)
        self.assertIn("main: button ? { m.resume(unit) } : nil", THREADS)          # the hub's resume point
        self.assertIn("let button = m.showsButton(unit)", THREADS)

    def test_a_zone_folds_from_its_heading_and_the_fold_is_kept_and_reset(self):
        self.assertIn('"garrick-fold-" + id', THREADS)
        self.assertIn('hasPrefix("garrick-fold-zone-") && "\\($0.value)" == "0"', THREADS)        # folded is "0"; no key is open
        self.assertIn("Button(action: { m.foldZone(z.name) })", THREADS)
        self.assertIn("if !folded {", THREADS)                                       # the zone's units and its Parked fold go together
        self.assertIn("m.zoneSaid(z)", THREADS)                                       # a folded zone keeps its live and late counts
        reset = THREADS[THREADS.index("func resetFolds()"):][:400]
        self.assertIn("zonesFolded = []", reset)
        self.assertIn('hasPrefix("garrick-fold-sub-")', THREADS)                      # a zone's key is never read as a project's fold

    def test_the_open_card_closes_on_a_scroll_a_hidden_pane_a_gone_row_and_a_chosen_entry(self):
        self.assertIn(".keyDown, .scrollWheel]", THREADS)                             # the monitor hears a scroll
        self.assertIn("func readFind() { if query != sharedState.query { closeCard();", THREADS)        # a new Find query takes the card with the rows
        self.assertIn("Button(role: e.isDelete ? .destructive : nil, action: { closeCard(); e.run() })", THREADS)
        self.assertIn("closeCard: { m.closeCard() }", THREADS)
        work = WORK
        self.assertIn("if pane.isHidden { threads.closeCard() }", work)
        self.assertIn("threads.refreshOffers()", work)                                  # a split or a join the page made reaches the row's button

    def test_a_found_project_has_the_button_only_as_a_one_job_project_does(self):
        self.assertIn('main: h.kind == "p" && !m.showsButton(u) ? nil : { m.resume(u) }', THREADS)

    def test_a_one_job_project_row_on_the_page_has_the_button(self):
        page = (ROOT / "extras/status/status.py").read_text()
        self.assertIn('one_job = bool(items[0]["hub"]) and any(x in kept_layout for x in ("split", "mend"))', page)
        self.assertIn("function oneWord(){", page)

    def test_delete_stays_behind_its_own_dialog(self):
        self.assertRegex(DIALOGS, r'DialogItem\(id: "delete", label: "Delete\\u\{2026\}", dividerBefore: true\) \{ dialogCenter\.open\(\.delete')


if __name__ == "__main__":
    unittest.main()
