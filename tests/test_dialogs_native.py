"""The dialogs the app draws (0.90.0, D1): the way the app's code is built.

    cd tests && python3 -m unittest test_dialogs_native

The page side, MANAGE_JS run in Node, went with the page in 0.98.0 (P7j; tests/retired_gates.json). The app side is held by what the source says: the one call that hands a request to
the owner of what is in flight is in the one function that takes a plan, and a plan is made only on the way to the plan stage.
What the app does with a click is held by tools/app_check.py (the dialogs' cases), and the request bytes by test_dialogs_identity.py.
"""

from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

sys.dont_write_bytecode = True

APP = Path(__file__).resolve().parent.parent / "extras" / "status" / "app"
SOURCE = (APP / "AppDialogs.swift").read_text(encoding="utf-8")


class TestTheAppsCodeIsBuiltToShowItsPlanFirst(unittest.TestCase):
    def test_the_dialogs_are_in_the_apps_sources(self):
        self.assertIn("AppDialogs.swift", (APP / "sources.txt").read_text(encoding="utf-8").split())

    def test_one_call_hands_a_request_to_the_owner_of_what_is_in_flight(self):
        self.assertEqual(1, len(re.findall(r"workActions\.act\(", SOURCE)), "a second way to send a request")
        body = SOURCE[SOURCE.index("private func hand("):]
        self.assertLess(body.index("workActions.act("), body.index("func replied("))      # and it is inside hand
        # a verb the owner does not hold as its own is refused before anything is given to it
        self.assertLess(body.index("workActions.isZoned(q)"), body.index("workActions.act("))

    def test_the_two_hand_overs_take_a_plan_or_a_token_and_no_other_file_can_call_them(self):
        self.assertIn("fileprivate func transmit(_ plan: ShownPlan) -> String?", SOURCE)
        self.assertIn("fileprivate func transmit(undo token: UndoToken) -> String?", SOURCE)
        self.assertIn("fileprivate func look(zone: String, project: String, heading: Bool, op: String)", SOURCE)
        look = SOURCE[SOURCE.index("fileprivate func look(zone:"):]
        look = look[:look.index("\n\t}")]
        self.assertIn('"check": true, "plan": true', look)           # a look is always a look
        for name in (APP / "sources.txt").read_text(encoding="utf-8").split():
            if not name.endswith(".swift") or name == "AppDialogs.swift":
                continue
            text = (APP / name).read_text(encoding="utf-8")
            self.assertNotIn("transmit(", text, name)
            self.assertNotIn("dialogCenter.look(", text, name)
            self.assertNotIn("dialogCenter.hand(", text, name)
        self.assertEqual(1, len(re.findall(r"app\?\.act\(", SOURCE)), "the look is the one request that does not go through the owner")

    def test_only_confirm_and_undo_call_a_hand_over_and_each_takes_what_it_needs(self):
        confirm = SOURCE[SOURCE.index("func confirm()"):SOURCE.index("func cancel()")]
        self.assertIn("guard case .plan(let plan) = stage, canConfirm else { return }", confirm)
        self.assertIn("center?.transmit(plan)", confirm)
        undo = SOURCE[SOURCE.index("func undo()"):SOURCE.index("// MARK: as text")]
        self.assertIn("guard case .done(let r) = stage, let token = r.undo", undo)
        self.assertIn("center?.transmit(undo: token)", undo)
        self.assertEqual(2, len(re.findall(r"center\?\.transmit\(", SOURCE)), "a third caller of a hand-over")

    def test_a_held_return_confirms_nothing(self):
        view = SOURCE[SOURCE.index("@ViewBuilder var buttons"):]
        view = view[:view.index("// MARK: the list's entry point")]
        self.assertNotIn("Button(p.draft.action) { m.confirm() }.keyboardShortcut", view)       # the confirm button has no key of its own
        self.assertIn('if m.defaultButton == "Cancel"', view)
        self.assertIn('case .plan: return kind == .delete && !parking ? "Cancel" : ""', SOURCE)

    def test_a_page_message_does_not_replace_a_dialog_on_show(self):
        self.assertIn("dialogCenter.current == nil", SOURCE[SOURCE.index("func dialogMessage"):])

    def test_back_from_park_instead_asks_for_the_name_again(self):
        back = SOURCE[SOURCE.index("func back()"):SOURCE.index("// MARK: what the form asks the page")]
        self.assertIn('f["confirm"] = ""', back)

    def test_layout_undo_reads_the_commit_as_the_page_does(self):
        self.assertIn('"Changed in commit [0-9a-f]{7,40}"', SOURCE)

    def test_a_plan_is_made_only_by_the_engine(self):
        self.assertIn("fileprivate init(_ draft: PlanDraft)", SOURCE)
        self.assertIn("fileprivate init(request: WorkJSON", SOURCE)
        for m in re.finditer(r"ShownPlan\(", SOURCE):
            line = SOURCE[:m.start()].count("\n")
            context = SOURCE.splitlines()[line]
            self.assertTrue("stage = .plan(ShownPlan(" in context or "final class ShownPlan" in context or "fileprivate init" in context or "func " in context, context)

    def test_closing_a_dialog_sends_nothing(self):
        close = SOURCE[SOURCE.index("func close("):SOURCE.index("let dialogCenter")]
        self.assertNotIn("transmit", close)
        self.assertNotIn("act(", close)

    def test_the_app_tells_the_page_which_dialogs_it_draws(self):
        bridge = (APP / "AppBridge.swift").read_text(encoding="utf-8")
        self.assertNotIn("window.GarrickDialogs=", bridge)              # 0.97.0 (P7b): no page to tell, and no page asks for a dialog
        self.assertNotIn('body["dialog"]', bridge)
        self.assertIn("dialogCenter.replied(request, said)", bridge)


if __name__ == "__main__":
    unittest.main()
