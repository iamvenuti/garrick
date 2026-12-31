"""A thread's next step as a mark on its line (#1082, N1): the tag's one form, the row, and what each event of a line's life does to its mark,
its key and the day it was first seen."""

import datetime as dt
import re
import unittest

import test_owners as own
from test_owners import Base, todo

import garrick_lib as gl
import next_step as ns
import todo_lines as tl
import view_todo
import view_work

TODAY = own.TODAY
DAY = dt.timedelta(days=1)


class TestTheTag(unittest.TestCase):
    LINES = ("- [ ] [[Pricing]]: Send it", "- [ ] [[Pricing]]: Send it 📅 2026-12-01", "- [ ] [[Pricing]]: Send it · [Call](../a.md) (also in [B](b.md)) ⏫ 📅 2026-12-01",
             "- [x] [[Pricing]]: Send it ✅ 2026-11-20", "- [ ] Dana: Send it #home 🔼")

    def test_only_the_exact_tag_marks_a_line(self):
        for said, is_mark in (("a #next", True), ("a #next 📅 2026-12-01", True), ("#next a", True), ("a #Next", False), ("a #NEXT", False), ("a #nextweek", False),
                              ("a #next/x", False), ("a #next, b", False), ("a x#next", False), ("a ##next", False), ("a [[b#next]]", False), ("a (#next)", False)):
            self.assertEqual(is_mark, ns.tagged("- [ ] " + said), said)
            self.assertEqual(is_mark, bool(tl.NEXT.search("- [ ] " + said)), said)
        self.assertFalse(ns.tagged("  - [ ] a #next"))

    def test_the_copies_of_the_expression_are_one(self):
        self.assertEqual([ns.NEXT.pattern] * 2, [gl._NEXT_TAG_RE.pattern, tl.NEXT.pattern])
        self.assertEqual(ns.MOVED, tl.MOVED)
        self.assertEqual(ns.LEDGER, tl.LEDGER)

    def test_on_and_off_gives_the_line_back_to_the_letter(self):
        for line in self.LINES:
            on = ns.tag_on(line)
            self.assertTrue(ns.tagged(on))
            self.assertEqual(on, ns.tag_on(on))
            self.assertEqual(line, ns.tag_off(on))
            self.assertEqual(on, tl.fields_last(on), "the dates stay last")

    def test_the_tag_is_no_part_of_a_lines_words(self):
        for line in self.LINES:
            for same in (gl.same_action, tl.same_action, todo.words):
                self.assertEqual(same(line), same(ns.tag_on(line)))
        self.assertNotEqual(gl.same_action("- [ ] a"), gl.same_action("- [ ] a #nextweek"))
        self.assertNotEqual(gl.same_action("- [ ] a"), gl.same_action("- [ ] a #waiting"))

    def test_the_key_stays_the_hash_of_the_whole_line(self):
        line = self.LINES[1]
        self.assertEqual({ns.key(line)}, {tl.key(line), todo.key(line), view_todo.view_key(line) if hasattr(view_todo, "view_key") else ns.key(line)})
        self.assertNotEqual(ns.key(line), ns.key(ns.tag_on(line)))


class TestTheRow(unittest.TestCase):
    LINE = "- [ ] [[Pricing]]: Send Dana the [sheet](a.md) · [Call](b.md) #next 📅 2026-12-01"

    def kind(self, row, *lines):
        got = ns.step(row, list(lines))
        return got["kind"], got["said"], got["start"]

    def test_the_marked_line_wins_over_the_row(self):
        self.assertEqual(("todo", "Send Dana the sheet", ""), self.kind("Ring the depot", self.LINE))
        self.assertEqual(("todo", "Send Dana the sheet", ""), self.kind("", self.LINE))

    def test_start_is_said_only_while_the_row_still_says_the_line(self):
        row = ns.row_for("Send Dana the sheet", "open the draft")
        self.assertEqual("To-do: Send Dana the sheet. Start: open the draft", row)
        self.assertEqual(("start", "Send Dana the sheet", "open the draft"), self.kind(row, self.LINE))
        self.assertEqual(("todo", "Send Jo the sheet", ""), self.kind(row, self.LINE.replace("Dana", "Jo")))

    def test_a_line_whose_own_words_hold_start_is_read_right(self):
        line = "- [ ] [[Pricing]]: Fix the timer. Start: button first #next"
        self.assertEqual(("todo", "Fix the timer. Start: button first", ""), self.kind(ns.row_for(ns.words(line)), line))
        self.assertEqual(("start", "Fix the timer. Start: button first", "open it"), self.kind(ns.row_for(ns.words(line), "open it"), line))

    def test_a_to_do_row_with_no_marked_line_is_no_step(self):
        self.assertEqual(("none", "No next step chosen", ""), self.kind("To-do: Send Dana the sheet"))

    def test_a_plain_row_is_the_step_and_an_empty_one_is_none(self):
        self.assertEqual(("plain", "Ring the depot", ""), self.kind("Ring the depot"))
        for row in (None, "", "none", "None.", "Nothing", "not given", "Not yet", "<the small first step>", "—"):
            self.assertEqual(("none", "No next step chosen", ""), self.kind(row), row)

    def test_two_marked_lines_are_no_step(self):
        self.assertEqual("none", self.kind("Ring the depot", self.LINE, "- [ ] [[Pricing]]: b #next")[0])

    def test_a_row_is_written_in_its_place_and_nothing_else_moves(self):
        note = own.note("Pricing")
        got = ns.with_row(note, "To-do: a | b")
        self.assertEqual("To-do: a | b", ns.row_of(got))
        self.assertEqual(note.replace("Ring the depot", "To-do: a \\| b"), got)
        self.assertIsNone(ns.with_row("# x\n\n| Next action | y |\n", "z"))


class TestStates(Base):
    """The states table: a line of [[Fence]], in the Inbox, first seen long ago."""

    A, B = "- [ ] [[Fence]]: Send the plan", "- [ ] [[Fence]]: Book the room"

    def setUp(self):
        super().setUp()
        self.put(ns.tag_on(self.A), self.B)

    def put(self, *lines):
        own.write(self.zone / "Todo.md", "# Work\n\n## Inbox\n\n%s\n\n## Waiting on\n\n## Done\n" % "\n".join(lines))
        ns.write_ledger(self.zone, {ns.key(ns.reopened(l)): "2026-01-02" for l in lines})

    def text(self):
        return (self.zone / "Todo.md").read_text(encoding="utf-8")

    def lines(self):
        return [l for l in self.text().split("\n") if l.startswith("- [")]

    def step(self):
        return next(r["step"] for r in view_work.document(self.root, today=TODAY)["rows"] if r["thread"] == "Fence")

    def follow(self, line):
        """The line a waiting undo or tick with the key of `line` finds now."""
        have = {ns.key(ns.reopened(l)): l for l in self.lines()}
        return have.get(ns.follow(ns.moved_in(ns.read_ledger(self.zone)), ns.key(line), have.__contains__))

    def off(self, today=TODAY):
        lines = self.text().split("\n")
        changed = ns.take_off(lines, self.owners(), self.fence)
        own.write(self.zone / "Todo.md", "\n".join(lines))
        ns.record(self.zone, changed, today)

    def test_marking_one_takes_the_mark_off_the_other_and_both_old_keys_are_followed(self):
        lines = self.text().split("\n")
        changed = ns.choose(lines, self.owners(), self.fence, lines.index(self.B))
        own.write(self.zone / "Todo.md", "\n".join(lines))
        ns.record(self.zone, changed, TODAY)
        self.assertEqual([self.A, ns.tag_on(self.B)], self.lines())
        self.assertEqual(self.A, self.follow(ns.tag_on(self.A)))
        self.assertEqual(ns.tag_on(self.B), self.follow(self.B))
        seen = ns.read_ledger(self.zone)
        self.assertEqual("2026-11-22", seen[ns.key(self.A)], "a line that lost the mark starts its days again")
        self.assertEqual("2026-01-02", seen[ns.key(ns.tag_on(self.B))], "a line that took it keeps its day")

    def test_on_off_on_never_goes_round(self):
        for _ in range(3):
            self.off()
            self.assertEqual(self.A, self.follow(ns.tag_on(self.A)))
            lines = self.text().split("\n")
            ns.record(self.zone, ns.choose(lines, self.owners(), self.fence, lines.index(self.A)), TODAY)
            own.write(self.zone / "Todo.md", "\n".join(lines))
            self.assertEqual(ns.tag_on(self.A), self.follow(self.A))
        self.assertLessEqual(len(ns.moved_in(ns.read_ledger(self.zone))), 2)

    def test_expiry_leaves_the_marked_line_and_takes_the_other(self):
        self.assertEqual(1, todo.expire(self.root, self.zone, TODAY, 14))
        self.assertEqual([ns.tag_on(self.A)], self.lines())

    def test_a_line_that_lost_the_mark_has_all_its_days_again(self):
        self.off()
        self.assertEqual(1, todo.expire(self.root, self.zone, TODAY + 13 * DAY, 14))
        self.assertEqual([self.A], self.lines())
        self.assertEqual(self.A, self.follow(ns.tag_on(self.A)), "expiry keeps the record of a line that is there")
        self.assertEqual(1, todo.expire(self.root, self.zone, TODAY + 14 * DAY, 14))
        self.assertEqual({}, ns.read_ledger(self.zone))

    def test_the_archive_drops_the_tag_and_the_record(self):
        ticked = "- [x]" + ns.tag_on(self.A)[5:] + " ✅ 2026-11-21"
        self.put(ticked, self.B)
        self.assertIsNotNone(self.follow(ns.tag_on(self.A)))
        self.off()
        self.assertIsNotNone(self.follow(ns.tag_on(self.A)), "a ticked line is found by its old key until it is archived")
        self.put(ticked, self.B)
        self.assertEqual(1, todo.archive(self.zone, TODAY))
        kept = (self.zone / "archive" / "Todo-2026.md").read_text(encoding="utf-8")
        self.assertIn("- [x] [[Fence]]: Send the plan ✅ 2026-11-21", kept)
        self.assertNotIn("#next", kept)
        self.assertEqual({}, ns.moved_in(ns.read_ledger(self.zone)))

    def test_a_date_keeps_the_mark_and_the_way_from_the_first_key_and_new_words_keep_the_mark_alone(self):
        self.off()
        lines = self.text().split("\n")
        ns.record(self.zone, ns.choose(lines, self.owners(), self.fence, lines.index(self.A)), TODAY)
        own.write(self.zone / "Todo.md", "\n".join(lines))
        _, _, k = tl.set_date(str(self.zone), "Todo.md", ns.key(ns.tag_on(self.A)), dt.date(2026, 12, 1))
        self.assertEqual(k, ns.key(self.follow(self.A)))
        tl.reword(str(self.zone), "Todo.md", k, "Send the new plan")
        self.assertIn("- [ ] [[Fence]]: Send the new plan #next 📅 2026-12-01", self.lines())
        self.assertIsNone(self.follow(self.A), "a tick of the old words is never a tick of the new ones")

    def test_new_words_cannot_bring_the_mark_and_a_waiting_line_loses_it(self):
        with self.assertRaises(ValueError):
            tl.reword(str(self.zone), "Todo.md", ns.key(self.B), "Book it #next")
        with self.assertRaises(ValueError):
            tl.add(str(self.zone), "Book it #next", "Fence", None)
        tl.reword(str(self.zone), "Todo.md", ns.key(ns.tag_on(self.A)), "Dana sends the plan #waiting")
        self.assertIn("- [ ] [[Fence]]: Dana sends the plan #waiting", self.lines())

    def test_a_users_own_longer_tag_does_not_eat_the_mark(self):
        tl.reword(str(self.zone), "Todo.md", ns.key(ns.tag_on(self.A)), "Send the plan #nextweek")
        self.assertIn("- [ ] [[Fence]]: Send the plan #nextweek #next", self.lines())

    def test_distil_keeps_the_mark_and_never_writes_one(self):
        out = todo.distil(self.root, self.zone, {"thread": "Fence", "changed": [{"line": "Send the plan", "text": "Send the new plan"}],
                                                 "new": [{"text": "Ring Dana #next"}, {"line": "[[Fence]]: Ring Jo #next 📅 2026-12-02"}]}, TODAY)
        self.assertEqual(2, out["counts"]["added"], out)
        self.assertEqual(["- [ ] [[Fence]]: Send the new plan #next", self.B, "- [ ] [[Fence]]: Ring Dana", "- [ ] [[Fence]]: Ring Jo 📅 2026-12-02"], self.lines())

    def test_a_retired_line_goes_without_the_mark(self):
        todo.distil(self.root, self.zone, {"thread": "Fence", "retired": [{"line": "Send the plan", "reason": "[x](y)"}]}, TODAY)
        self.assertNotIn("#next", (self.zone / "archive" / "Todo-expired-2026.md").read_text(encoding="utf-8"))

    def test_tidy_keeps_the_way_to_a_line_it_puts_in_order(self):
        own.write(self.zone / "Todo.md", self.text().replace("Send the plan #next", "Send 📅 2026-12-01 the plan #next"))
        old = "- [ ] [[Fence]]: Send 📅 2026-12-01 the plan"
        ns.write_ledger(self.zone, {"moved": {ns.key(old): ns.key("- [ ] [[Fence]]: Send 📅 2026-12-01 the plan #next")}})
        todo.tidy(self.zone)
        self.assertEqual("- [ ] [[Fence]]: Send the plan #next 📅 2026-12-01", self.follow(old))

    def test_parking_changes_nothing(self):
        before = self.text()
        self.fence.write_text(self.fence.read_text(encoding="utf-8").replace("status: active", "status: parked"), encoding="utf-8")
        self.assertEqual(before, self.text())
        self.assertEqual([1], [len(ns.marked_lines(before.split("\n"), self.owners(), self.fence))])

    # ---- by hand

    def test_the_step_is_the_marked_line_and_its_row_is_in_the_list_once(self):
        step = self.step()
        self.assertEqual(("todo", "Send the plan", "Todo.md", ns.key(ns.tag_on(self.A))), (step["kind"], step["said"], step["file"], step["key"]))

    def test_two_by_hand_are_no_step_and_both_stay_on_the_list(self):
        self.put(ns.tag_on(self.A), ns.tag_on(self.B))
        self.assertEqual(("none", "No next step chosen"), (self.step()["kind"], self.step()["said"]))
        self.assertEqual([True, True], [r["marked"] for r in self.rows().values()])

    def test_a_mark_that_cannot_count_is_no_mark(self):
        self.put("- [ ] [[Fence]]: Dana sends it #waiting #next", "- [ ] Dana: ring #next", "- [ ] [[Pricing]]: which #next", "- [ ] [[Gone]]: x #next")
        self.assertEqual([(False, False)] * 4, [(r["marked"], r["markable"]) for r in self.rows().values()])
        self.assertEqual("plain", self.step()["kind"])

    def test_a_line_under_waiting_on_is_waiting(self):
        own.write(self.zone / "Todo.md", "# Work\n\n## Inbox\n\n## Waiting on\n\n- [ ] [[Fence]]: Dana sends it #next\n\n## Done\n")
        self.assertEqual([(False, False)], [(r["marked"], r["markable"]) for r in self.rows().values()])

    def test_an_empty_row_reads_no_next_step_and_no_commitment_leaves(self):
        """v0.116.0 showed the first open line there. The line stays on the list and in the thread's chip."""
        self.put(self.A, self.B)
        self.thread("Acme", "Fence", step="none")
        row = next(r for r in view_work.document(self.root, today=TODAY)["rows"] if r["thread"] == "Fence")
        self.assertEqual((None, "No next step chosen", 2), (row["next"], row["said"], row["chip"]["n"]))
        self.assertEqual(["Send the plan", "Book the room"], sorted(self.rows(), reverse=True))

    def test_a_marked_line_of_a_finished_thread_can_be_marked_no_more(self):
        self.thread("Acme", "Fence", status="done")
        self.assertEqual([False, False], [r["markable"] for r in self.rows().values()])


if __name__ == "__main__":
    unittest.main()
