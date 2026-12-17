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


class TestThePage(StatusCase):
    def test_the_first_paint_hides_the_queues_lines_and_dialog_and_nothing_else(self):
        html = self.page()
        head = html[:html.index("<main>")]
        self.assertIn("if(window.GarrickContext)document.documentElement.classList.add('appcontext')", head)
        self.assertIn("html.appcontext #checks .nhead,html.appcontext #checks .need[data-scope],html.appcontext dialog#queue{display:none!important}", head)
        rule = re.search(r"html\.appcontext[^{]*\{[^}]*\}", head).group(0)
        for kept in ("#kept-by-you", "#cx", ".dnew", ".kept", "#tidied", ".nonee"):
            self.assertNotIn(kept, rule, "the rule hides more of the Context card than the queue: %s" % kept)

    def test_the_pages_own_queue_stays_in_the_page(self):
        self.assertIn("window.GarrickContextNative=function(on){document.documentElement.classList.toggle('appcontext',!!on);", self.page())
        for needle in ('data-qopen="Zones/Work"', 'id="queue"', 'data-fa='):
            if needle not in self.page():
                self.skipTest("the fixture has no queue to look at (%s)" % needle)

    def test_the_wall_requests_are_read_only_by_the_app_while_it_draws_the_queue(self):
        js = status.CONTEXT_JS
        self.assertIn("document.documentElement.classList.contains('appcontext')&&q&&(q.verb==='walls-look'||q.verb==='walls-allow')", js)
        self.assertIn("h.postMessage({context:{open:go}})", status.CHECKS_JS)

    def test_the_apps_queue_closes_the_pages_and_the_zone_menu_filters_nothing_while_it_is_hidden(self):
        # the page's queue, open when the app takes over, is closed and its place forgotten; a zone kept from before is not read while the menu is hidden
        js = status.CONTEXT_JS
        page = status.FIRST_PAINT_JS + js
        self.assertIn("if(d&&d.open){try{d.close()}catch(e){}}try{sessionStorage.removeItem('garrick-queue')}catch(e){}", self.page())
        self.assertIn("var z=sel&&!appq()?sel.value:'*';", js)
        self.assertIn("GarrickContextNative(true)", js)
        self.assertTrue(page)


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
        self.assertIn("let raw = walls * 2 + (questions.count - walls)", swift)
        self.assertIn("return max(5, ((raw + 4) / 5) * 5)", swift)
        self.assertEqual((2, 1, 5), (status.MINUTES_WALL, status.MINUTES_CALL, status.MINUTES_STEP))
        for walls in range(0, 7):
            for calls in range(0, 9):
                if walls + calls:
                    raw = walls * 2 + calls
                    self.assertEqual(status.minutes_for(walls, calls), max(5, ((raw + 4) // 5) * 5))

    def test_the_cases_are_registered(self):
        import app_check_context as cases
        self.assertEqual(25, len(cases.CASES))       # 27, less the two of the page's own queue that went with the page (0.97.0, P7e)
        self.assertEqual(len({n for n, _ in cases.CASES}), len(cases.CASES))


class TestTheApp(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.swift = app_source.read(APP)
        cls.context = (APP / "AppContext.swift").read_text(encoding="utf-8")

    def test_the_files_are_in_the_build_and_the_queue_is_named_in_what_the_app_draws(self):
        names = (APP / "sources.txt").read_text(encoding="utf-8").split()
        for n in ("AppContext.swift", "AppDriveContext.swift"):
            self.assertIn(n, names)
        self.assertRegex(self.swift, r'let liveDraws = \[[^\]]*"context"')
        self.assertIn('if name == "context", let doc = helper.docs["context"] { nativeTodo?.context.document(doc) }', self.swift)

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


class TestTheDocs(unittest.TestCase):
    def test_the_status_page_says_what_the_app_draws_of_the_queue(self):
        text = (REPO / "docs" / "extras" / "status-page.md").read_text(encoding="utf-8")
        self.assertIn("Context queue", text)
        self.assertIn("The words are mine", text)


if __name__ == "__main__":
    unittest.main()
