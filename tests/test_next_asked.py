"""What a question about actions gives (#1082, N2): to-dos, unless it names next actions; one next step for each thread, and no line twice."""

import sys
import unittest
from pathlib import Path

import test_owners as own
from test_owners import Base, REPO

sys.path.insert(0, str(REPO / "extras" / "jobs"))
sys.path.insert(0, str(REPO / "extras" / "status"))
import ask_scope as sc  # noqa: E402
import next_step as ns  # noqa: E402
import view  # noqa: E402
import whats_open  # noqa: E402

NONE = "No next step chosen"


class Asked(Base):
    NAMES = {"Work": {"Acme": {"status": "active", "threads": {"Pricing": "active", "Fence": "active"}}, "Birch": {"status": "active", "threads": {"Pricing": "active"}}}}

    def got(self, kinds="todos", until=None, waiting=False, **where):
        scope = sc.Scope("actions", where.get("zone"), where.get("project"), where.get("thread"), [], set(), every=True, until=until, waiting=waiting)
        return sc.actions(self.root, scope, self.NAMES, {}, sc.lib(self.root), own.TODAY, kinds)

    def said(self, *a, **k):
        return [(i["project"], i["thread"], i["kind"], i["text"]) for i in self.got(*a, **k)]


class TestWhatIsGiven(Asked):
    def setUp(self):
        super().setUp()
        self.list("[[Fence]]: Send the plan #next 📅 2026-12-01", "[[Fence]]: Book the room", "[[Pricing]]: Which one #next")

    def test_to_dos_alone_unless_next_actions_are_asked_for(self):
        self.assertEqual([("Acme", "Fence", "due", "Send the plan"), ("Acme", "Fence", "open", "Book the room"), (None, None, "open", "Which one")], self.said())

    def test_one_step_for_each_thread_and_the_marked_line_wins(self):
        got = self.got("next_actions")
        self.assertEqual([("Acme", "Fence", "Send the plan", "2026-12-01"), ("Acme", "Pricing", "Ring the depot", ""), ("Birch", "Pricing", "Ring the depot", "")],
                         [(i["project"], i["thread"], i["text"], i["date"]) for i in got])
        self.assertEqual("- [ ] [[Fence]]: Send the plan #next 📅 2026-12-01", got[0]["line"], "it can be ticked by its words")
        self.assertNotIn("line", got[1])

    def test_a_mark_on_one_thread_never_shows_on_another_of_its_name(self):
        self.list("[[Acme/Threads/Pricing/Pricing|Pricing]]: Which one #next")
        self.assertEqual([("Acme", "Pricing", "next", "Which one"), ("Acme", "Fence", "next", "Ring the depot"), ("Birch", "Pricing", "next", "Ring the depot")],
                         sorted(self.said("next_actions"), key=lambda i: i[3], reverse=True))

    def test_both_never_list_a_line_twice(self):
        got = self.got("both")
        self.assertEqual(1, sum("Send the plan" in i["text"] for i in got))
        self.assertTrue(next(i for i in got if i["text"] == "Send the plan")["next"])
        self.assertEqual(5, len(got))

    def test_a_thread_with_no_step_is_not_listed_as_an_action(self):
        self.list("[[Fence]]: Book the room")
        self.thread("Acme", "Fence", step="To-do: Send the plan. Start: open it")
        self.assertNotIn("Fence", [i[1] for i in self.said("next_actions")])
        self.assertEqual([("Acme", "Fence", "open", "Book the room")], self.said())

    def test_a_period_reads_the_marked_lines_own_date(self):
        self.assertEqual([], self.said("next_actions", until="2026-11-30"))
        self.assertEqual(["Send the plan"], [i[3] for i in self.said("next_actions", until="2026-12-01")])

    def test_a_finished_or_parked_thread_has_no_step(self):
        self.NAMES = {"Work": {"Acme": {"status": "active", "threads": {"Fence": "done"}}}}
        self.assertEqual([], self.said("next_actions"))

    def test_what_is_waited_on_keeps_the_threads_rows(self):
        self.list("[[Fence]]: Dana sends it #waiting")
        self.fence.write_text(self.fence.read_text(encoding="utf-8").replace("| nobody |", "| Dana |"), encoding="utf-8")
        self.assertEqual(["waiting", "waits"], [i["kind"] for i in self.got("both", waiting=True)])
        self.assertEqual(["waiting"], [i["kind"] for i in self.got("todos", waiting=True)])

    def test_the_words_that_ask_for_next_actions(self):
        for words, want in (("What are my to-dos?", "todos"), ("what do I owe Dana", "todos"), ("What's due next week?", "todos"), ("What's next?", "todos"),
                            ("What are the next actions?", "next_actions"), ("my next step in Acme", "next_actions"), ("to-dos and next steps", "both")):
            self.assertEqual(want, sc.kinds_asked(words), words)


class TestTheBrief(Asked):
    def step(self, note, row):
        return whats_open.step_reader(self.root)(note, row)

    def test_the_brief_says_the_step_and_not_the_row(self):
        self.list("[[Fence]]: Send the plan #next")
        self.assertEqual("Send the plan. Start: open it", self.step(self.fence, "To-do: Send the plan. Start: open it"))
        self.assertEqual("Send the plan", self.step(self.fence, "Ring the depot"))
        self.assertEqual("Ring the depot", self.step(self.pricing, "Ring the depot"))
        self.list("[[Fence]]: Send the plan")
        self.assertEqual(NONE, self.step(self.fence, "To-do: Send the plan"))
        body = whats_open.rows_of(view, "Acme, Fence", self.fence, "x", lambda n, r: "S")
        self.assertIn("Next action: S", body)


if __name__ == "__main__":
    unittest.main()
