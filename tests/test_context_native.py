"""The Context queue the app draws (0.92.0, C2, #811): the page's side and the app's source, held where no Mac is needed.

    cd tests && python3 -m unittest test_context_native

The cases that run the app (tools/app_check_context.py) need a Mac and are run by tools/app_check.py. Held here:

    the page     an app that draws the queue hides the page's lines for each place and its dialog from the first paint, and nothing else of the Context card;
                 the page's own queue is in the page, whole, for an app that does not
    the cases    the app cases read each answer's request from the page's own markup, and that reading finds every answer the page draws, in its order
    the app      the queue is named in what the app draws; a request leaves through the one owner of what is in flight and never straight to the script; an
                 answer behind a gate is refused without it; the pane is the page's own tab, never a second source of the questions
    the docs     the page of the status docs says what the app draws and which answers stay on the page's side
"""
from __future__ import annotations

import importlib.util
import re
import sys
import unittest
from pathlib import Path

sys.dont_write_bytecode = True

import app_source  # noqa: E402
import context_seeds as seeds  # noqa: E402
import fake_cmux  # noqa: E402
from test_status import StatusCase, status  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
APP = REPO / "extras" / "status" / "app"
sys.path.insert(0, str(REPO / "tools"))


def setUpModule():
    fake_cmux.start()


def tearDownModule():
    fake_cmux.stop()


def queue_module():
    spec = importlib.util.spec_from_file_location("garrick_finding_queue_native", str(REPO / "extras" / "status" / "finding_queue.py"))
    mod = importlib.util.module_from_spec(spec)
    sys.modules["garrick_finding_queue_native"] = mod
    spec.loader.exec_module(mod)
    return mod


class TestTheCasesReadThePage(unittest.TestCase):
    def test_every_answer_the_page_draws_is_found_in_its_order(self):
        import app_check_context as cases
        fq = queue_module()
        found = 0
        for name, q in seeds.seeds(fq):
            fq.settle({q.get("scope") or "Zones/Work": [q]})
            sends, order, gated, page = cases.markup_of(fq, q)
            doc = [a["id"] for a in fq.question_document(q)["answers"]]
            want = [a for a in doc if a not in gated]
            self.assertEqual(want, order, name)
            for a in fq.question_document(q)["answers"]:
                self.assertIn(a["id"], sends, "%s: the page's button for %s is not found" % (name, a["id"]))
                self.assertEqual(a["send"], sends[a["id"]], "%s / %s" % (name, a["id"]))
                found += 1
        self.assertGreater(found, 100)

    def test_the_minutes_the_app_says_are_the_pages(self):
        swift = (APP / "AppContext.swift").read_text(encoding="utf-8")
        self.assertIn("let raw = walls * 2 + (cards - walls)", swift)          # a group is one card (0.99.0); with none, cards is the count of questions
        self.assertIn("var cards: Int { questions.count - groups.reduce(0) { $0 + $1.members.count - 1 } }", swift)
        self.assertIn("return max(5, ((raw + 4) / 5) * 5)", swift)
        self.assertEqual((2, 1, 5), (status.MINUTES_WALL, status.MINUTES_CALL, status.MINUTES_STEP))
        for walls in range(0, 7):
            for calls in range(0, 9):
                if walls + calls:
                    raw = walls * 2 + calls
                    self.assertEqual(status.minutes_for(walls, calls), max(5, ((raw + 4) // 5) * 5))

    def test_the_cases_are_registered(self):
        import app_check_context as cases
        self.assertEqual(57, len(cases.CASES))       # 0.120.0 (C1): one; revise-01090 (#994): six; faults-01080 (#947): four; context-01070 (#970): three; todo-01060 (#969): eleven for N1; C1, C2, L9, K1 and three of C3 (0.99.0); 25 before them: 27, less the two of the page's own queue that went with the page (0.97.0, P7e)
        self.assertEqual(len({n for n, _ in cases.CASES}), len(cases.CASES))


class TestTheWindowKeepsItsHeight(unittest.TestCase):
    def test_what_the_tab_holds_never_outweighs_the_windows_own_size(self):
        """The app case "#994: a long change scrolls…" shows it; this holds the priority where no app can be built."""
        todo = (APP / "AppTodo.swift").read_text(encoding="utf-8")
        self.assertIn("context.heightConstraint.priority = NSLayoutConstraint.Priority(rawValue: NSLayoutConstraint.Priority.windowSizeStayPut.rawValue - 20)", todo)


class TestTheApp(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.swift = app_source.read(APP)
        cls.context = (APP / "AppContext.swift").read_text(encoding="utf-8")

    def test_the_files_are_in_the_build_and_the_queue_is_named_in_what_the_app_draws(self):
        names = (APP / "sources.txt").read_text(encoding="utf-8").split()
        for n in ("AppContext.swift", "AppContextGroups.swift", "AppDriveContext.swift"):
            self.assertIn(n, names)
        self.assertRegex(self.swift, r'let liveDraws = \[[^\]]*"context"')
        self.assertIn('if name == "context", let doc = helper.docs["context"] { nativeTodo?.context.document(doc) }', self.swift)

    def test_the_sentence_of_a_pane_with_no_list_is_in_the_lede_s_ink(self):
        view = self.context.split("struct ContextWhyView: View {")[1].split("struct ContextSession")[0]
        self.assertIn(".foregroundColor(PageMeasure.soft)", view)
        self.assertNotIn(".secondary", view)

    def test_a_request_leaves_through_the_one_owner_of_what_is_in_flight(self):
        self.assertIn("workActions.act(request, say: \"\", lines: nil)", self.context)
        for forbidden in ("app?.act(", "app.act(", "Process()", "page_action"):
            self.assertNotIn(forbidden, self.context, "the queue sends a request some way but the owner of what is in flight: %s" % forbidden)

    def test_an_answer_behind_its_gate_is_refused_without_it(self):
        self.assertIn('if gate == "look" && !looked.contains(q.gk) { return }', self.context)
        self.assertIn('if gate == "seen" && seen[q.gk] == nil { return }', self.context)
        self.assertIn('if a.gate == "look" && q.kind == "wall" && !looked.contains(q.gk) { visible = false }', self.context)
        self.assertIn('if a.gate == "seen" && seen[q.gk] == nil { visible = false }', self.context)

    def test_the_page_only_answers_are_the_users_own_press_and_the_page_is_told_the_app_draws(self):
        self.assertNotIn('window.GarrickContext=true;', self.swift)          # 0.97.0 (P7b): no page to tell
        self.assertNotIn("GarrickContextNative(", self.context)
        # an unreadable document, or none, draws nothing: the page's queue stays
        self.assertIn("model.readable && (!model.scopes.isEmpty || model.current != nil)", self.context)
        self.assertIn("let has = todo.enabled && !forcedOff &&", self.context)

    def test_the_words_of_a_wall_are_held_in_memory_only(self):
        # The one thing the queue keeps is the closing request no assistant took ("work in the answers in <place>"), under one key of the app's own settings (0.93.0).
        kept = [l for l in self.context.splitlines() if "defaults.set" in l or "UserDefaults" in l or "defaults.removeObject" in l or "defaults.stringArray" in l]
        self.assertEqual(3, len(kept), kept)          # and since 0.97.0 (P7c) when the wall overrides' line was last seen: a time, no word of a wall
        for l in kept:
            self.assertTrue('kContextHeld + "." + liveScope' in l or 'kContextOverSeen + "." + liveScope' in l, l)          # one key for each workspace
        rest = "\n".join(l for l in self.context.splitlines() if l not in kept)
        for forbidden in ("defaults.set", "UserDefaults", "write(to", "FileManager", "NSPasteboard"):
            self.assertNotIn(forbidden, rest, forbidden)

    def test_the_words_no_assistant_took_are_kept_with_the_apps_settings(self):
        self.assertIn('defaults.stringArray(forKey: kContextHeld + "." + liveScope) ?? []).filter { $0.hasPrefix(heldPrefix) }', self.context)

    def test_only_the_closing_request_is_ever_held_and_never_a_finding_s_words(self):
        """M5: `hold(` has one caller, and it passes the closing request the document names (`t.work`); a text that does not start with "work in the answers in " is
        refused when held and dropped when read back, so no finding's words reach the app's settings."""
        callers = [l.strip() for l in self.context.splitlines() if "model.hold(" in l]
        self.assertEqual(["model.hold(phrase)"], callers)
        self.assertEqual(1, self.context.count("(handoffWork ?? handoffPhrase)("))
        self.assertIn("(handoffWork ?? handoffPhrase)(t.work)", self.context)
        self.assertIn('guard phrase.hasPrefix(heldPrefix) else { return }', self.context)
        self.assertIn('let heldPrefix = "work in the answers in "', self.context)
        # the words the document names are that closing request
        self.assertIn('"work in the answers in %s" % phrase', (REPO / "extras" / "status" / "finding_queue.py").read_text(encoding="utf-8"))

    def test_held_words_go_when_handed_over_dismissed_copied_or_no_longer_waiting(self):
        self.assertIn("if model.held.contains(phrase) { model.held.removeAll { $0 == phrase }; model.heldChanged?(model.held) }", self.context)
        self.assertIn("model.earlier.subtract(model.scopes.map { $0.work })", self.context)
        self.assertIn("Kept from an earlier run.", self.context)

    def test_a_close_is_worked_out_before_the_pane_is_drawn(self):
        body = self.context.split("func refresh() {", 1)[1].split("func show(", 1)[0]
        self.assertLess(body.index("model.close()"), body.index("let has ="), "the pane is decided before the queue is closed, so the words it holds do not count")


class TestTheQueuesRules(unittest.TestCase):
    """What the page's own queue script held until 0.99.0 (C4) and the app still does, read in the app's source. The cases of tools/app_check_context.py run the same rules."""

    @classmethod
    def setUpClass(cls):
        cls.context = (APP / "AppContext.swift").read_text(encoding="utf-8")

    def body(self, name):
        return self.context.split("func %s(" % name, 1)[1].split("\n	}\n", 1)[0]

    def test_the_two_page_scripts_are_gone(self):
        for name, words in (("finding_queue.py", ("QUEUE_JS", "garrick-queue-handed")), ("questions_panel.py", ("CX_JS", "addEventListener"))):
            text = (REPO / "extras" / "status" / name).read_text(encoding="utf-8")
            for w in words:
                self.assertNotIn(w, text, name)

    def test_the_keys_pick_by_number_return_takes_the_recommended_and_escape_closes(self):
        key = self.body("key")
        self.assertIn("guard current != nil, !typing() else { return false }", key)
        self.assertIn('if k == "escape" { close(); return true }', key)
        self.assertIn('if k == "return" { row = list.first { $0.recommended } }', key)
        self.assertIn("(1...9).contains(n) { row = list.first { $0.n == n } }", key)
        self.assertIn('send["a"] as? String != "day"', key)

    def test_a_second_press_while_an_answer_is_out_sends_nothing(self):
        press = self.body("press")
        guard = 'if let p = pend, p.key == q.gk, act != "reveal", !(act == "handoff" && !(req != nil && boundedOK())) { return }'
        self.assertIn(guard, press)
        self.assertLess(press.index(guard), press.index("switch act {"))

    def test_a_bounded_answer_runs_one_at_a_time_and_goes_to_the_assistant_when_it_cannot(self):
        self.assertIn("if let req, boundedOK() {", self.body("press"))
        self.assertIn("guard var c = chain[scope], c.on == nil, !c.list.isEmpty else { return }", self.body("pump"))
        replied = self.body("replied")
        self.assertIn('res["unavailable"] as? Bool == true {\n					handoffPhrase(job.phrase)\n					finish(je, "handed")', replied)
        self.assertIn('setLast(res["say"] as? String ?? "", undo: res["undo"] as? CtxJSON, show: q["path"] as? String)', replied)
        self.assertLess(replied.index("refusalShown(je)"), replied.index("pump(jobScope)"))
        self.assertIn("working in the background", self.body("summary"))

    def test_a_handed_question_is_remembered_by_its_files_hash_for_a_day(self):
        self.assertIn('if !q.fh.isEmpty { handed[q.gk + "|" + q.fh] = Date() }', self.body("finish"))
        self.assertIn('guard !q.fh.isEmpty, let t = handed[q.gk + "|" + q.fh] else { return false }', self.context)
        self.assertIn("timeIntervalSince(t) < ctxHanded", self.body("isHanded"))
        self.assertIn("let ctxHanded = 86400.0", self.context)
        self.assertIn("!isHanded($0)", self.body("pending"))
        self.assertNotIn("handed", self.body("close"))

    def test_the_users_own_words_leave_as_a_hand_over_and_never_as_solved(self):
        """One of the ways a wall finding leaves the queue (#900): it needs words, they go to the assistant, and it is counted as handed."""
        free = self.body("answerFree")
        self.assertIn("guard let prefix = q.freePrefix, !w.isEmpty else { return }", free)
        self.assertIn("handoffPhrase(prefix + w)", free)
        self.assertIn('finish(q, "handed")', free)
        self.assertNotIn('"done"', free)

    def test_a_finding_that_stands_offers_the_places_hand_over_and_leaves_by_nothing_else(self):
        """The whole check still finds it and the look cannot name it: only a reply that worked and holds its key says so, and the offer is the one that names no file."""
        nothing = self.body("nothing")
        self.assertIn('res?["ok"] as? Bool == true, (res?["standing"] as? [String] ?? []).contains(q.key)', nothing)
        self.assertNotIn("gone.insert", nothing)
        self.assertIn('stands.contains(q.gk) && cache[q.gk]?.unlisted == true && a.gate == "look" && a.action == "handoff" && a.send["req"] == nil', self.body("placeHandOver"))
        self.assertNotIn("stands", self.body("clear"))
        for name in ("forgetLook", "forgetUnanswered", "checkAgain", "nameIt"):
            self.assertIn("stands", self.body(name), name)

    def test_words_for_a_question_still_to_be_answered_keep_the_queue_from_the_keyboard(self):
        """K1: else the next digit typed would pick an answer of the question that came up. The window becoming key takes the keyboard only from nowhere."""
        self.assertIn("func redraw() { noteUp(); tick += 1; onChange?() }", self.context)                # before it is drawn, so before any focus moves
        self.assertIn("else if midWords(up) { holdBack = true }", self.body("noteUp"))
        key = self.body("key")
        self.assertLess(key.index('if k == "escape" { close(); return true }'), key.index("if holdBack { return false }"))
        self.assertLess(key.index("if holdBack { return false }"), key.index("press(q0"))
        for line in self.context.splitlines():                      # nothing asks for the keyboard while the keys wait
            if "onPane = true" in line and "focusTick" not in line and "mayAsk()" not in line:
                self.assertIn("!m.holdBack", line)
        self.assertIn("guard current != nil, !holdBack, asked < 3, nowhere() else { return false }", self.body("mayAsk"))
        back = self.context.split("func userBack() {", 1)[1].split("\n\t}", 1)[0]                        # coming back to the window is no choice of the question
        self.assertIn("focusTick += 1", back)
        self.assertNotIn("holdBack", back)
        words = self.body("midWords")
        self.assertIn("pending(current).contains(where: { $0.gk == gk })", words)
        self.assertIn('!(free[gk] ?? "").isEmpty || !(field[gk] ?? "").isEmpty || day[gk] != nil', words)
        self.assertIn("note.object as? NSWindow === w, w.firstResponder === w else { return }", self.context)

    def test_skip_for_now_writes_nothing_and_is_counted_apart(self):
        skip = self.body("skipIt")
        self.assertNotIn("send(", skip)
        self.assertNotIn('"later"', skip)
        self.assertIn('tally["skipped", default: 0] += 1', skip)
        for pair in ('("later", "put off to next week")', '("kept", "left as it is")', '("skipped", "skipped")'):
            self.assertIn(pair, self.context)

    def test_a_refusal_disables_the_answer_offers_skip_and_the_one_that_stands_in(self):
        self.assertIn("skipShown.insert(q.gk)", self.body("refusalShown"))
        self.assertIn("enabled: !refusedThis", self.body("rows"))
        self.assertIn("visible: cant, enabled: true, recommended: cant", self.body("rows"))
        self.assertIn('"^nothing (can move|is old enough)"', self.body("replied"))

    def test_the_answers_taken_are_worked_in_at_the_close_once(self):
        self.assertIn('verb == "question-answer" || verb == "question-decide"', self.body("replied"))
        work = self.body("workIn")
        self.assertLess(work.index("taken = [:]"), work.index("(handoffWork ?? handoffPhrase)(t.work)"))
        self.assertIn("where t.n > 0 && !t.work.isEmpty", work)

    def test_the_users_words_and_day_go_with_the_request(self):
        press = self.body("press")
        for line in ('r["words"] = w', 'r["until"] = v', '"Pick a day after today."', 'r["blob"] = sn.blob', "guard let sn = seen[q.gk], !sn.blob.isEmpty else { return }"):
            self.assertIn(line, press)
        self.assertIn("clearTexts()", self.body("close"))

    def test_a_failed_look_allowance_and_undo_each_have_their_own_sentence(self):
        self.assertIn('"That could not be shown."', self.body("looked"))
        self.assertIn('"That did not work."', self.body("allowed"))
        self.assertIn('"The change was not undone."', self.body("replied"))
        self.assertIn('answer == "undo-bounded" || answer.hasPrefix("unkeep")', self.body("replied"))


class TestTheCardsWords(unittest.TestCase):
    """The design round of 0.99.0: what a person reads before the choices, and a list that is seen to go on."""

    def test_the_queue_distinguishes_the_failed_choice_and_the_keyboard_button(self):
        text = (APP / "AppContext.swift").read_text(encoding="utf-8")
        self.assertTrue('This answer did not work. Choose another answer or try with your assistant.' in text)
        self.assertTrue('press “Use the keys”' in text)
        self.assertTrue('Button("Use the keys")' in text)

    def test_why_a_wall_finding_stays_is_said_above_its_choices(self):
        text = (APP / "AppContext.swift").read_text(encoding="utf-8")
        view = text.split("struct ContextQuestionView: View {", 1)[1].split("var body: some View {", 1)[1]
        rows = view.index("ForEach(m.rows(q))")
        self.assertLess(view.index("if m.saidFirst(q) { said }"), rows)
        self.assertGreater(view.index("if !m.saidFirst(q) { said }"), rows)
        self.assertIn('{ q.kind == "wall" && cant.contains(q.gk) }', text)                 # could not check, and still finds it: both are in `cant`

    def test_a_list_that_goes_on_is_cut_through_a_row_and_one_that_fits_is_whole(self):
        import re
        text = (APP / "AppContextGroups.swift").read_text(encoding="utf-8")
        row, gap, edge, whole = (int(re.search(r"%s(?:: CGFloat)? = (\d+)" % n, text).group(1)) for n in ("ctxListRow", "ctxListGap", "ctxListEdge", "ctxListWhole"))
        self.assertIn("n <= ctxListWhole ? CGFloat(n) * step - ctxListGap + 2 * ctxListEdge : ctxListEdge + CGFloat(ctxListWhole) * step + ctxListRow / 2", text)
        self.assertIn(".frame(height: ctxListRow)", text)
        self.assertIn(".frame(height: ctxListHeight(left.count))", text)
        self.assertGreaterEqual(whole, 12)
        into = (edge + whole * (row + gap) + row // 2 - edge) % (row + gap)         # where the edge falls in the row it cuts
        self.assertTrue(row * 0.3 <= into <= row * 0.7, into)
        self.assertIn('"1 finding" : "\\(left.count) findings"', text)


class TestTheGroups(unittest.TestCase):
    """#900: what a group's three choices may do, read in the source; the cases run them."""

    @classmethod
    def setUpClass(cls):
        cls.groups = (APP / "AppContextGroups.swift").read_text(encoding="utf-8")

    def test_a_group_sends_nothing_itself_but_each_members_own_not_now(self):
        for forbidden in ("send(", "Process()", "FileManager", "UserDefaults", "defaults.", "NSPasteboard", "boundedOK", '"verb":', "page_action"):
            self.assertNotIn(forbidden, self.groups, forbidden)
        self.assertEqual(1, self.groups.count("handoffPhrase("))
        self.assertIn('q.answers.first(where: { $0.action == "later" })?.send["req"]', self.groups)

    def test_a_wall_is_never_in_a_group_and_comes_first(self):
        self.assertIn('let rest = left.filter { $0.kind != "wall" }', self.groups)
        self.assertIn("var out: [CtxCard] = walls.map { .one($0) }", self.groups)

    def test_the_hand_over_fits_the_desks_prompt_and_the_least_is_the_contracts(self):
        import re
        import view_context
        most = int(re.search(r"let ctxAskMost = (\d+)", self.groups).group(1))
        prompt = int(re.search(r"^PROMPT_MAX = (\d+)", (REPO / "extras" / "status" / "page_action.py").read_text(encoding="utf-8"), re.M).group(1))
        self.assertLess(most, prompt)
        self.assertEqual(view_context.GROUP_MIN, int(re.search(r"let ctxGroupMin = (\d+)", self.groups).group(1)))


class TestTheDocs(unittest.TestCase):
    def test_the_status_page_says_what_the_app_draws_of_the_queue(self):
        text = (REPO / "docs" / "app" / "context.md").read_text(encoding="utf-8")
        self.assertIn("Context queue", text)
        self.assertIn("The words are mine", text)


if __name__ == "__main__":
    unittest.main()
