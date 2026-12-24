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
        draws = re.search(r'let liveDraws = \[([^\]]*)\]', live).group(1)          # 0.97.0 (P7f): the list is named, and sent less its newer names to an older helper
        self.assertIn('"tabs"', draws)
        self.assertIn('if name == "tabs", let doc = helper.docs["tabs"] {\n\t\t\tnativeTodo?.helperTabsDocument(doc); showMenu(composeMenu())', live)
        self.assertNotIn("liveAskBuild", live)          # no document asks for a page build (0.97.0, P7a)

    def test_the_row_turns_on_from_the_helper_unless_a_page_said_nothing(self):
        todo = read(APP / "AppTodo.swift")
        guard = re.search(r"func maybeEnable\(\) \{\n(.*?)\n\t\}", todo, re.S).group(1)
        self.assertIn("helperTabs", guard)                     # 0.97.0 (P7b): the helper alone says the row; no page is heard
        self.assertNotIn("pageSilent", todo)
        # M1 of the 0.97.0 review: the row stands on the `tabs` document alone; Todo, when it cannot be drawn, says why in its own pane
        self.assertIn("guard !enabled, !forcedOff, helperTabs else { return }", guard)
        self.assertNotIn("haveDocument", guard)
        self.assertNotIn("outboxRead", guard)
        self.assertIn('accessibilityIdentifier("todo-why")', todo)
        self.assertIn("var todoReady: Bool { haveDocument && (!outbox || todo.outboxRead) }", todo)

    def test_a_todo_list_that_could_not_be_read_names_the_log(self):
        # Fault 5 of the 0.97.0 confirmation pass: with `tabs` and no `todo` document, the pane said "not read yet" for good.
        # Once the helper says it could not build the list, or ends without sending it, the pane says so and names the log.
        todo = read(APP / "AppTodo.swift")
        live = read(APP / "AppLive.swift")
        why = re.search(r"func todoWhy\(\) \{\n(.*?)\n\t\}", todo, re.S).group(1)
        self.assertIn('todoUnread ? "The Todo list could not be read. Show the log says why." : "The Todo list has not been read yet."', why)
        self.assertIn("haveDocument = true\n\t\ttodoUnread = false", todo)          # a list that comes later is drawn
        self.assertIn('message["code"] as? String == "build-failed", message["document"] as? String == "todo" { nativeTodo?.todoNotRead() }', live)
        ended = live[live.index("\tfunc liveEnded("):live.index("\tfunc liveSchedule(")]
        self.assertIn('if !helper.fresh.contains("todo") { nativeTodo?.todoNotRead() }', ended)
        self.assertNotIn("sends the app back to the page", live)          # no page to go back to (0.97.0)

    def test_a_driven_app_starts_with_no_page_and_a_plain_check_is_retired(self):
        # 0.97.0 (decision 7): --check was the page's self-test; with no page it says it is retired and exits, and no window reads a page
        app = read(APP / "StatusApp.swift")
        at = app.index("if checking && !driving {")
        block = app[at:app.index("\n\t\t}\n", at)]
        self.assertIn("--check is retired", block)
        self.assertIn("exit(2)", block)
        self.assertNotIn("page.path", app)



class NoPageCodeIsLeft(unittest.TestCase):
    """L5 of the 0.97.0 review: code and words left from the page, which a later change could wire up again or which say what is no longer true."""

    def test_the_dead_page_code_is_gone(self):
        swift = "".join(read(f) for f in sorted(APP.glob("*.swift")))
        for gone in ("func rebuilds(", "func importPage(", "static func from(page", 'case "importtext"', 'let page = generated.appendingPathComponent("status.html")',
                     "This page's actions need", "the page's rows are used", "the page's rows are.", "gives the tab back to the page",
                     "if this page reloads", "This page cannot make changes"):
            self.assertNotIn(gone, swift)
        live = read(REPO / "extras" / "status" / "live.py")
        self.assertNotIn("the Todo tab stays the page's", live)
        self.assertNotIn("whose Todo tab stays the page's", live)
        self.assertNotIn("leaves an outbox machine's Todo to the page", live)

    def test_kept_by_you_draws_its_help_text_and_details_line(self):
        # The design gate of 0.97.0 (pair 2): the page drew a help text and a Details line under each Kept by you; the document carries them
        lower = read(APP / "AppContextLower.swift")
        self.assertIn('if let h = doc["kepthelp"] as? CtxJSON { out.keptHelp = ctxText(h, "text"); out.keptDetails = ctxText(h, "details") }', lower)
        kept = lower[lower.index('DisclosureGroup(isExpanded: m.lowerOpenBinding("kept:" + k.scope))'):]
        self.assertLess(kept.index("ContextKeptHelpView(m: m, l: l, scope: k.scope)"), kept.index('ContextLowerRowView(m: m, r: r, ident: "ctx-kept")'))
        view = lower[lower.index("struct ContextKeptHelpView"):lower.index("struct ContextLowerRowView")]
        self.assertIn('.accessibilityIdentifier("ctx-kept-help")', view)
        self.assertIn('.accessibilityIdentifier("ctx-kept-details")', view)
        self.assertEqual(2, view.count(".fixedSize(horizontal: false, vertical: true)"))     # both wrap at 840 and below

    def test_kept_by_you_help_sets_the_answer_names_in_italics_as_the_page_did(self):
        # Round 2 of the design gate: the page set the two answer names in italics; the document stays plain text, and the app marks them
        lower = read(APP / "AppContextLower.swift")
        panel = read(REPO / "extras" / "status" / "questions_panel.py")
        kept_help = re.search(r"KEPT_HELP = \((.*?)\)\n", panel, re.S).group(1)
        spans = re.findall(r"<i>(.*?)</i>", "".join(re.findall(r"'([^']*)'", kept_help)))
        self.assertEqual(["The words are mine, keep them", "Leave it as it is"], spans)
        self.assertIn("let ctxKeptHelpItalic = %s" % ("[" + ", ".join('"%s"' % x for x in spans) + "]"), lower)
        fn = lower[lower.index("func ctxEmphasised("):lower.index("struct ContextKeptHelpView")]
        self.assertIn("if let r = out.range(of: name) { out[r].inlinePresentationIntent = .emphasized }", fn)   # not found: left plain
        self.assertIn("Text(ctxEmphasised(l.keptHelp)).font(.caption)", lower)
        self.assertNotIn("Text(verbatim: l.keptHelp)", lower)

    def test_the_context_tab_says_the_checks_count_as_the_cards_header_did(self):
        # Round 2 of the design gate: the page's card header said "1 error"; the app says it from the `check` document the helper already sends
        lower = read(APP / "AppContextLower.swift")
        fn = lower[lower.index("func ctxCheckCount("):lower.index("// The overrides' line")]
        self.assertIn('guard let result = (doc["kept"] as? [String: Any])?["result"] as? [String: Any] else { return "" }', fn)   # none kept: nothing said
        self.assertIn('for (key, one) in [("errors", "error"), ("warnings", "warning")] {', fn)
        self.assertIn('let counts = doc["yours"] as? [String: Any] ?? result', fn)                    # without the closed line (#970)
        self.assertIn("if let n = counts[key] as? Int, n > 0", fn)
        self.assertIn('parts.joined(separator: " \\u{00B7} ")', fn)                                     # status.py's `found`
        live = read(APP / "AppLive.swift")
        self.assertIn('m.checkCount = ctxCheckCount(doc); m.redraw()', live)
        places = read(APP / "AppContext.swift")
        places = places[places.index("struct ContextPlaces"):places.index("struct ContextSession")]
        self.assertLess(places.index('accessibilityIdentifier("ctx-check-count")'), places.index("ContextLowerView(m: m)"))
        # the page's own line (status.py's `found`, in the Context card's header) went with the page (0.98.0, P7j); the app's is held above

    def test_kept_by_you_help_lines_up_left_at_every_width(self):
        # Round 2 of the design gate: at 1280 the help text started 160 points right of its heading. Each text fills the width, from the left.
        lower = read(APP / "AppContextLower.swift")
        view = lower[lower.index("struct ContextKeptHelpView"):lower.index("struct ContextLowerRowView")]
        self.assertEqual(3, view.count(".frame(maxWidth: .infinity, alignment: .leading)"))    # the help, the Details text, the Details line
        self.assertEqual(2, view.count(".multilineTextAlignment(.leading)"))

    def test_the_dialogs_say_where_their_data_comes_from(self):
        # Gate finding 5 of the 0.97.0 gates: the comment named the page's GarrickManageRead and appScript, both gone
        head = read(APP / "AppDialogs.swift").split("import AppKit", 1)[0]
        self.assertNotIn("GarrickManageRead", head)
        self.assertNotIn("appScript", head)
        self.assertIn("comes from the read helper's documents (ManageData,", head)


class AnOverviewRowToACard(unittest.TestCase):
    """L4: a row's link to the Repositories or the Jobs card opens the Status tab the app draws at that card, and the page's link is not pressed for it."""

    def test_the_row_asks_the_app_first_and_status_scrolls_to_the_card(self):
        needs = read(APP / "AppNeeds.swift")
        self.assertNotIn("href:e.tagName==='A'", needs)          # 0.97.0 (P7b): the rows are the helper's, never read from a page
        self.assertIn('else if b.nav, b.href.hasPrefix("#"), card(String(b.href.dropFirst())) { return }', needs)
        work = read(APP / "AppWork.swift")
        self.assertIn('guard ["repos", "jobs"].contains(card), nativeStatus.enabled, nativeStatus.model.cards.contains(card)', work)
        status = read(APP / "AppStatus.swift")
        self.assertIn('.id("card-" + card)', status)
        self.assertIn('proxy.scrollTo("card-" + card, anchor: .top)', status)

    def test_the_case_reads_the_scroll_position_not_only_the_call(self):
        # The weak case of the review: `scrolledTo` is written right after the call, so the case reads where the tab is scrolled to.
        status = read(APP / "AppStatus.swift")
        self.assertIn('"scroll": scrollPosition()', status)
        self.assertIn(".onPreferenceChange(StCardTopKey.self) { m.cardTops = $0 }", status)
        case = read(REPO / "tools" / "app_check_shell.py")
        body = case[case.index("def case_an_overview_row_to_the_repositories_opens_status_at_that_card("):]
        self.assertIn("y > 2 and abs(y - min(top, most)) <= 2", body[:body.index("\ndef ")])


class TheHeadTheMenuAndTheDialogsWithNoPage(unittest.TestCase):
    """P2: what the head, the menu's Context row and the six dialogs show comes from the helper; the theme, the graph's following and Reset view
    are the app's own; Ask's layout and the Context row open the app's own dialog and tab. No page is pressed for any of them."""

    def test_the_head_says_updated_not_built(self):
        # 0.97.0, the maintainer's call: the app builds nothing, so its head says when Garrick last read the workspace, "Updated 1 min ago"
        head = read(APP / "AppHead.swift")
        self.assertIn('Text("Updated \\(m.age)" + (m.old ? " \u00b7 may be old" : "")', head)
        self.assertNotIn('"Built \\(', head)
        self.assertIn('.accessibilityIdentifier("head-built")', head)          # the identifier the cases read stays
        doc = (REPO / "docs" / "extras" / "status-page.md").read_text(encoding="utf-8")
        self.assertIn("and *Updated* with how long ago Garrick last read the workspace", doc)
        self.assertNotIn("*Built* says how long ago", doc)

    def test_the_theme_is_the_apps_own_setting(self):
        head = read(APP / "AppHead.swift")
        body = head[head.index("func chooseTheme("):]
        body = body[:body.index("\n\t}\n")]
        self.assertIn("defaults.set(t, forKey: kTheme)", body)
        self.assertNotIn("web", body)                           # 0.97.0 (P7b): no page to tell          # a page underneath is told only where one is loaded

    def test_the_graph_controls_press_no_page(self):
        settings = read(APP / "AppSettings.swift") + read(APP / "AppSettingsViews.swift")
        self.assertNotIn("pageClick", settings)
        self.assertNotIn(".click()", settings)                     # M4 sets the page's box to the app's value; nothing presses it
        self.assertNotIn("getElementById('reset-view')", settings)
        self.assertIn("forKey: kGraphFollows", settings)

    def test_reset_view_keeps_the_layout_read_and_clears_what_the_page_keeps(self):
        # M2: the page's old layout is not read in again at the next load, and the page's and Explore's storage go as the page's button cleared them.
        settings = read(APP / "AppSettings.swift")
        body = settings[settings.index("func resetView() {"):]
        body = body[:body.index("\n\t}\n")]
        # 0.97.0 (P7b, decision 3): no page's layout is read in, so there is none to mark read; Explore's own storage still goes
        self.assertIn("overview.reset()", body)
        self.assertNotIn("markImported", body)
        self.assertIn("resetStorageJS", body)
        self.assertIn("app.exploreViews", body)

    def test_reset_view_keeps_a_thought_and_its_undo(self):
        # N1 of the confirmation: the thought at the top of the Overview and the 60-second Undo live only in the page's storage; a reset
        # of the view is no reason to lose either.
        settings = read(APP / "AppSettings.swift")
        line = settings[settings.index("let resetStorageJS"):]
        line = line[:line.index("\n")]
        self.assertIn("k!=='garrick-thought'", line)
        self.assertIn("k!=='garrick-undo'", line)

    def test_the_graphs_following_is_read_from_the_page_once_and_told_to_it(self):
        # M4: as the theme, the page's own setting is read once while the app has none; the app's box then sets the page's.
        # 0.97.0 (decision 3): the page's storage is never read, and there is no page to tell
        settings = read(APP / "AppSettings.swift")
        self.assertNotIn("garrick-graph-follow", settings)
        self.assertNotIn("tellPageFollows", settings)
        self.assertNotIn("func syncPage()", settings)

    def test_asks_layout_and_the_context_row_reach_no_page_function(self):
        self.assertNotIn("GarrickLayout", read(APP / "AppAsk.swift"))
        self.assertIn('dialogCenter.open(.layout, zone: zone, project: project, thread: "", layout: heading ? "split" : "join")', read(APP / "AppAsk.swift"))
        inbox = read(APP / "AppInbox.swift")
        at = inbox.index("@objc func openQuestions(")
        body = inbox[at:inbox.index("\n\t}\n", at)]
        self.assertIn('t.choose("questions")', body)
        self.assertNotIn("GarrickQuestions", body)            # 0.97.0 (P7b): no page to fall back to

    def test_the_dialogs_ask_the_helpers_data_first(self):
        dialogs = read(APP / "AppDialogs.swift")
        self.assertIn("if let said = ManageData.answer(function, args) {", dialogs)
        self.assertIn("let fromHelper = ManageData.read(zone, project, thread)", dialogs)
        self.assertIn("AppManage.swift", read(APP / "sources.txt"))

    def test_new_project_and_new_thread_open_on_the_zone_in_view(self):
        # M3: the zone asked about, else the zone the app keeps as the one in view (kPlace, as the page's zoneOf() read its storage), else the first.
        manage = read(APP / "AppManage.swift")
        body = manage[manage.index("static func read("):]
        body = body[:body.index("\n\t}\n")]
        self.assertIn("let kept = defaults.string(forKey: kPlace)", body)
        self.assertIn('let place = zones[zone] != nil ? zone : (kept.flatMap { zones[$0] != nil ? $0 : nil } ?? order.first ?? "")', body)

    def test_the_menus_context_counts_are_the_helpers_first(self):
        live = read(APP / "AppLive.swift")
        self.assertIn('let counts = (helper.docs["tabs"]?["questions"]).flatMap { $0 is NSNull ? nil : $0 } ?? (base?["data"] as? [String: Any])?["questions"]', live)


class WaitingOnYouNowFromTheHelper(unittest.TestCase):
    """P3: the app names the `waiting` document and applies it to the list; the helper's rows ask the app, never the page's card."""

    def test_the_app_names_and_applies_the_waiting_document(self):
        live = read(APP / "AppLive.swift")
        self.assertRegex(live, r'let liveDraws = \[[^\]]*"tabs", "waiting"')
        self.assertIn('if name == "waiting", let doc = helper.docs["waiting"], let w = nativeTodo?.nativeWork { w.needs.document(doc); w.layout() }', live)
        self.assertNotIn("liveAskBuild", live)          # a session that starts waiting builds no page: no document asks for one (0.97.0, P7a)

    def test_a_new_zone_in_view_draws_the_rows_again_from_the_document_held(self):
        # 0.97.0: the rows follow the zone in view (W7) when it changes, not when the next document comes; a case that set the zone after
        # the document had come saw only the rows of every view.
        shared = read(APP / "AppShared.swift")
        place = shared[shared.index("func setPlace(_ zone: String, from surface: String) {"):]
        place = place[:place.index("\n\t}\n")]
        self.assertIn("if let needs = nativeTodo?.nativeWork.needs, needs.helper != nil { needs.compose(); needs.redraw() }", place)
        self.assertNotIn("liveSend", place)                 # read only: nothing is asked of the helper

    def test_the_helpers_rows_go_through_the_app(self):
        needs = read(APP / "AppNeeds.swift")
        tap = needs[needs.index("func tap("):]
        tap = tap[:tap.index("\n\t}\n")]
        self.assertIn('b.id == "inbox"', tap)
        self.assertNotIn("press(b.id)", tap)                     # 0.97.0 (P7b): no page's button is pressed
        self.assertIn('needs.inbox = { [weak app] in if let app { if let act = app.inbox()?.act { app.runInbox(act) } else { app.act(["verb": "inbox-run"]) } } }',
                      read(APP / "AppWork.swift"))

    def test_what_a_case_reads_as_acted_is_written_once_the_request_is_handed_on(self):
        # The weak case of the review: `acted` was written at the press, before the app's request was called.
        self.assertNotIn("acted.append", read(APP / "AppNeeds.swift"))
        bridge = read(APP / "AppBridge.swift")
        self.assertLess(bridge.index("try p.run()\n\t\t\tinput.fileHandleForWriting.write(data)"), bridge.index('if driving { driveSent.append(request["verb"] as? String ?? "") }'))
        waiting = read(APP / "AppWaiting.swift")
        self.assertIn('if driving { driveSent.append("go " + id); return }', waiting)
        self.assertLess(waiting.index('guard waitingRows.contains(where: { $0["id"] as? String == id && $0["where"] as? String == "cmux" })'),
                        waiting.index('driveSent.append("go " + id)'))


class ExploreFollowsTheHelper(unittest.TestCase):
    """P5: Explore's window and the graph card take a newer page when the helper's `explore` document says so; the status page's load refreshes
    them only while no helper has said it."""

    def test_the_app_names_the_explore_document_and_follows_it(self):
        live = read(APP / "AppLive.swift")
        self.assertRegex(live, r'let liveDraws = \[[^\]]*"waiting", "explore", "outbox"\]')
        self.assertIn('if name == "explore" { exploreFromHelper() }', live)
        self.assertNotIn("liveAskBuild", live)
        explore = read(APP / "AppExplore.swift")
        body = explore[explore.index("func exploreFromHelper()"):]
        body = body[:body.index("\n\t}\n")]
        for line in ("helper.explores = true", "exploreView?.refresh()", "exploreCard?.refresh()", "syncGraphCard()"):
            self.assertIn(line, body)

    def test_a_stale_page_is_written_only_while_explore_can_be_seen(self):
        # #938: the helper's word is kept, and explore.py runs from one place, which asks first whether Explore is on screen
        explore = read(APP / "AppExplore.swift")
        self.assertEqual(1, explore.count("if let notes = exploreStale, exploreOnScreen() { writeExplore(for: notes) }"))
        body = explore[explore.index("func exploreFromHelper()"):]
        self.assertNotIn("writeExplore(", body[:body.index("\n\t}\n")])
        opening = explore[explore.index("@objc func openExplore("):]
        self.assertIn("exploreShown()", opening)
        for name in ("didChangeOcclusionStateNotification", "didDeminiaturizeNotification", "didBecomeKeyNotification"):
            self.assertIn("NSWindow." + name, explore)
        self.assertIn("override func viewDidUnhide() { super.viewDidUnhide(); onShown() }", explore)
        self.assertIn("watchExplore()", read(APP / "StatusApp.swift"))

    def test_the_pages_load_refreshes_explore_only_with_no_helper_saying_it(self):
        # 0.97.0 (P7b): no page loads, so only the helper's explore document refreshes Explore
        self.assertFalse((APP / "AppPage.swift").exists())
        explore = read(APP / "AppExplore.swift")
        body = explore[explore.index("func exploreFromHelper()"):]
        self.assertIn("exploreView?.refresh()", body[:300])


class TheGuideInAWindow(unittest.TestCase):
    """P4: the Guide tab and View › Guide open the Guide's own window, from the page guide.py writes; the window has no bridge to the app."""

    def test_the_tab_and_the_menu_open_the_window(self):
        todo = read(APP / "AppTodo.swift")
        self.assertIn('if name == "guide" && enabled && helperTabs { app?.openGuide(nil); return }', todo)
        self.assertIn('item("Guide", #selector(openGuide(_:)), "")', read(APP / "AppMainMenu.swift"))
        self.assertIn("AppGuide.swift", read(APP / "sources.txt"))

    def test_the_window_reads_and_never_asks(self):
        guide = read(APP / "AppGuide.swift")
        self.assertNotIn("userContentController.add(", guide)       # no message handler: nothing in the page can ask the app
        self.assertNotIn("act(", guide)
        self.assertIn('p.arguments = [guideScript.path, "--workspace", workspace.path]', guide)
        self.assertIn("if url.isFileURL && url.standardizedFileURL.path == guidePage.standardizedFileURL.path { return decisionHandler(.allow) }", guide)

    def test_the_write_has_a_time_limit_and_the_toast_names_the_true_cure(self):
        # L7: a guide.py that hangs is stopped, and the toast does not send the person to a page build, which does not write the Guide.
        guide = read(APP / "AppGuide.swift")
        self.assertIn("DispatchQueue.main.asyncAfter(deadline: .now() + guideTimeLimit) { if p.isRunning { p.terminate() } }", guide)
        self.assertIn("let guideTimeLimit: TimeInterval = 30", guide)
        self.assertNotIn("Rebuild the page and try again", guide)
        self.assertIn('let guideNotWritten = "The Guide could not be written. Choose Guide once more, and if it fails again, update Garrick."', guide)

class TheCases(unittest.TestCase):
    def test_each_case_with_no_page_fails_when_a_page_was_built_during_it(self):
        # L10: the rule is the marker's, so every case with no page holds it, not the first alone.
        import types
        import app_check_shell as cases
        fx = types.SimpleNamespace(page=REPO / "tests" / "no-such-folder" / "status.html")

        @cases.no_page
        def quiet(d, fx, base):
            """A case that passes."""
        quiet(None, fx, "")
        fx.page = Path(__file__)                                       # a page that is there at the end of the case
        with self.assertRaises(AssertionError):
            quiet(None, fx, "")
        marked = [c for _, c in cases.CASES if getattr(c, "no_page", False)]
        self.assertGreaterEqual(len(marked), 8)
        for case in marked:
            self.assertTrue(getattr(case, "checks_no_page", False), case.__name__)

    def test_the_live_tabs_module_runs_every_class_as_a_script(self):
        # L10: unittest.main() stands at the end of test_live_tabs.py, so a run as a script runs TheExploreDocument too.
        text = (REPO / "tests" / "test_live_tabs.py").read_text()
        self.assertTrue(text.rstrip().endswith('if __name__ == "__main__":\n    unittest.main()'), text[-200:])
        self.assertEqual(1, text.count("unittest.main()"))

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
        self.assertIn('use_fx.page.unlink(missing_ok=True)', src)      # 0.97.0 (P7e): every case starts with no page

    def test_no_case_posts_a_pointer_or_a_key(self):
        src = read(REPO / "tools" / "app_check_shell.py")
        for named in ("CGEvent", "press=", "keydown", "\"click\"", "mouse"):
            self.assertNotIn(named, src)


if __name__ == "__main__":
    unittest.main()
