"""The nightly sweep's assistant neither gives nor takes the mark of a thread's next step (#1082)."""

import unittest

import test_owners as own
from test_owners import Base, REPO, load, todo, write

import next_step as ns

load(REPO / "extras" / "jobs" / "agent.py", "agent")
sweep = load(REPO / "extras" / "jobs" / "todo_sweep.py", "garrick_todo_sweep_next")


class TestTheMarkIsTheUsers(Base):
    A, B = "[[Fence]]: Send the plan", "[[Fence]]: Book the room"

    def after(self, *now, meanwhile=()):
        before = self.list(self.A + " #next", self.B).read_bytes()
        self.list(*now)
        if meanwhile:
            ns.record(self.zone, [("- [ ] " + a, "- [ ] " + b) for a, b in meanwhile], own.TODAY)
        sweep.keep_marks(todo, self.zone, before)
        return [l[6:] for l in (self.zone / "Todo.md").read_text(encoding="utf-8").split("\n") if l.startswith("- [ ]")]

    def test_a_line_that_the_call_marked_loses_it(self):
        self.assertEqual([self.A + " #next", self.B, "[[Fence]]: new"], self.after(self.A + " #next", self.B, "[[Fence]]: new #next"))
        self.assertEqual([self.A + " #next", self.B], self.after(self.A + " #next", self.B + " #next"))

    def test_a_line_that_the_call_folded_a_source_onto_gets_it_back(self):
        self.assertEqual([self.A + " (also in [Call](a.md)) #next 📅 2026-12-01", self.B], self.after(self.A + " (also in [Call](a.md)) 📅 2026-12-01", self.B))

    def test_a_press_in_the_app_meanwhile_stays(self):
        self.assertEqual([self.A, self.B + " #next"], self.after(self.A, self.B + " #next", meanwhile=[(self.A + " #next", self.A), (self.B, self.B + " #next")]))
        self.assertEqual([self.A, self.B], self.after(self.A, self.B, meanwhile=[(self.A + " #next", self.A)]))

    def test_a_mark_that_was_moved_by_hand_meanwhile_stays_where_it_is(self):
        self.assertEqual([self.A, self.B + " #next"], self.after(self.A, self.B + " #next"))

    def test_a_mark_the_call_dropped_is_not_given_back_to_a_line_that_was_ticked(self):
        self.list(self.A + " #next", self.B)
        before = (self.zone / "Todo.md").read_bytes()
        own.write(self.zone / "Todo.md", before.decode("utf-8").replace("- [ ] " + self.A + " #next", "- [x] " + self.A + " ✅ 2026-11-22"))
        sweep.keep_marks(todo, self.zone, before)
        self.assertNotIn("#next", (self.zone / "Todo.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
