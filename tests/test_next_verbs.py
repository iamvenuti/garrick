"""Mark as next and Not next any more (#1082, N1): `todo-next` and `todo-not-next` through the page's own executor, the undo of a tick, a
question's answer and a retired line, each in one commit that puts everything back when it is refused."""

import datetime as dt
import json
import unittest
from unittest import mock

import test_page_action as base
from test_page_action import REPO, TODAY, git, pa, question, thread_note, tl, write

import next_step as ns
import view_work

NOTE = """---
title: %s
type: thread
status: %s
updated: 2026-10-01
---

# %s

### Resume here

**Where it stands, 1 October 2026.** Fine.

| | |
|---|---|
| Next action | Ring the depot |
| Waiting on | nobody |

---

**1 March 2026.** Started.
"""


class Marks(base.ActionCase):
    def setUp(self):
        super().setUp()
        skill = self.root / "System" / "skills" / "todo"
        skill.mkdir(parents=True, exist_ok=True)
        (skill / "todo.py").write_bytes((REPO / "template" / "System" / "skills" / "todo" / "todo.py").read_bytes())
        write(self.thread, NOTE % ("Pricing", "active", "Pricing"))
        self.list("- [ ] [[Pricing]]: Send the revised terms 📅 2026-10-09", "- [ ] [[Pricing]]: Book the room", "- [ ] Acme Corp: Invoice for September",
                  "- [ ] [[Pricing]]: Dana sends the volumes #waiting", "- [ ] [[Gone]]: x")

    def list(self, *lines):
        write(self.work / ".gitignore", ".todo-seen.json\n")                  # as every zone's is
        write(self.work / "Todo.md", "# Work: open actions\n\n## Inbox\n\n%s\n\n## Waiting on\n\n## Done\n" % "\n".join(lines))
        git(self.work, "add", "-A")
        git(self.work, "commit", "-qm", "list")

    def lines(self):
        return [l for l in (self.work / "Todo.md").read_text(encoding="utf-8").split("\n") if l.startswith("- [")]

    def row(self, note=None):
        return ns.row_of((note or self.thread).read_text(encoding="utf-8"))

    def go(self, verb, line, key=None, **more):
        return self.act(verb=verb, zone="Work", file="Todo.md", key=key or self.key(line), **more)

    def step(self):
        return next(r["step"] for r in view_work.document(self.root, today=TODAY)["rows"] if (r["thread"] or r["project"]) == "Pricing")

    def refused(self, words, verb, text, key=None):
        before = [p.read_bytes() for p in (self.work / "Todo.md", self.thread)], git(self.work, "rev-parse", "HEAD"), ns.read_ledger(self.work)
        with self.assertRaises(pa.Refused) as got:
            self.go(verb, text, key)
        self.assertEqual(words, str(got.exception))
        self.assertEqual(before, ([p.read_bytes() for p in (self.work / "Todo.md", self.thread)], git(self.work, "rev-parse", "HEAD"), ns.read_ledger(self.work)))


class TestMarking(Marks):
    def test_mark_writes_the_line_and_the_row_in_one_commit(self):
        n = int(git(self.work, "rev-list", "--count", "HEAD"))
        self.assertEqual("Next for Acme Review, Pricing: Send the revised terms", self.go("todo-next", "Send the revised"))
        self.assertEqual("- [ ] [[Pricing]]: Send the revised terms #next 📅 2026-10-09", self.lines()[0])
        self.assertEqual("To-do: Send the revised terms", self.row())
        self.assertIn("updated: 2026-10-01", self.thread.read_text(encoding="utf-8"))
        self.assertEqual((n + 1, ""), (int(git(self.work, "rev-list", "--count", "HEAD")), self.last_commit()[1]))
        self.assertEqual(["Acme Review/Threads/Pricing/Pricing.md", "Todo.md"], git(self.work, "show", "--name-only", "--format=").split("\n")[:-1])
        self.assertEqual("Already next: Send the revised terms", self.go("todo-next", "Send the revised"))
        self.assertEqual("Next for Acme Review, Pricing: Book the room", self.go("todo-next", "Book the room"))
        self.assertEqual([False, True], ["#next" in l for l in self.lines()[:2]])

    def test_the_key_a_page_drew_before_the_mark_still_finds_the_line(self):
        first, second = self.key("Send the revised"), self.key("Book the room")
        self.go("todo-next", "", first)
        self.assertEqual("Already next: Send the revised terms", self.go("todo-next", "", first))
        self.go("todo-next", "", second)
        self.assertEqual("Done: Send the revised terms", self.go("todo-done", "", first))
        self.assertEqual("Reopened: Send the revised terms", self.go("todo-undo", "", first))
        self.assertEqual("Done: Book the room", self.go("todo-done", "", second))

    def test_not_next_changes_the_list_alone_and_the_step_is_none(self):
        self.go("todo-next", "Send the revised")
        note, marked = self.thread.read_bytes(), self.key("Send the revised")
        self.assertEqual("Not next any more: Send the revised terms", self.go("todo-not-next", "", marked))
        self.assertEqual("- [ ] [[Pricing]]: Send the revised terms 📅 2026-10-09", self.lines()[0])
        self.assertEqual(note, self.thread.read_bytes())
        self.assertEqual(("none", "No next step chosen"), (self.step()["kind"], self.step()["said"]))
        self.assertEqual("Already not next: Send the revised terms", self.go("todo-not-next", "", marked))
        # a later tick and undo of that line, with the key it had while it was marked
        self.assertEqual("Done: Send the revised terms", self.go("todo-done", "", marked))
        self.assertEqual("none", self.step()["kind"])
        self.assertEqual("Reopened: Send the revised terms", self.go("todo-undo", "", marked))
        self.assertEqual("- [ ] [[Pricing]]: Send the revised terms 📅 2026-10-09", self.lines()[0])
        self.assertEqual("none", self.step()["kind"])

    def test_a_tick_leaves_the_note_and_the_undo_brings_the_step_back(self):
        self.go("todo-next", "Send the revised")
        key, note = self.key("Send the revised"), self.thread.read_bytes()
        self.go("todo-done", "", key)
        self.assertEqual((note, "none"), (self.thread.read_bytes(), self.step()["kind"]))
        self.go("todo-undo", "", key)
        self.assertEqual(("todo", "Send the revised terms"), (self.step()["kind"], self.step()["said"]))

    def test_an_undo_after_another_line_took_the_mark_comes_back_without_it(self):
        self.go("todo-next", "Send the revised")
        key = self.key("Send the revised")
        self.go("todo-done", "", key)
        self.go("todo-next", "Book the room")
        self.go("todo-undo", "", key)
        self.assertEqual([False, True], ["#next" in l for l in self.lines()[:2]])
        self.assertEqual("Book the room", self.step()["said"])

    def test_an_undo_after_a_mark_by_hand_or_a_finish_comes_back_without_it(self):
        self.go("todo-next", "Send the revised")
        key = self.key("Send the revised")
        self.go("todo-done", "", key)
        write(self.work / "Todo.md", (self.work / "Todo.md").read_text(encoding="utf-8").replace("Book the room", "Book the room #next"))
        self.go("todo-undo", "", key)
        self.assertEqual([False, True], ["#next" in l for l in self.lines()[:2]])
        self.list("- [x] [[Pricing]]: Send the revised terms #next ✅ %s" % dt.date.today())
        write(self.thread, NOTE % ("Pricing", "done", "Pricing"))
        self.go("todo-undo", "", ns.key("- [ ] [[Pricing]]: Send the revised terms #next"))
        self.assertEqual(["- [ ] [[Pricing]]: Send the revised terms"], self.lines())

    def test_each_refusal_says_why_and_writes_nothing(self):
        self.refused("a line you are waiting on is never the next step", "todo-next", "Dana sends")
        self.refused("that line opens with no thread's link, so it cannot be a next step", "todo-next", "Invoice")
        self.refused("that line's link leads to no thread or project here", "todo-next", "x")
        write(self.work / "Birch" / "Threads" / "Pricing" / "Pricing.md", NOTE % ("Pricing", "active", "Pricing"))
        self.refused("Garrick cannot tell which thread that line is for: its name fits two notes. Write the link in full in Todo.md", "todo-next", "Book the room")

    def test_a_finished_thread_and_one_with_no_block_are_refused(self):
        write(self.thread, NOTE % ("Pricing", "done", "Pricing"))
        self.refused("Acme Review, Pricing is finished, so it has no next step", "todo-next", "Book the room")
        write(self.thread, "---\nstatus: active\n---\n\n# Pricing\n")
        self.refused("Acme Review, Pricing has no Resume here block to write the next step in", "todo-next", "Book the room")

    def test_a_line_in_a_note_and_a_batch_are_refused(self):
        write(self.thread, (NOTE % ("Pricing", "active", "Pricing")) + "\n- [ ] In the note\n")
        with self.assertRaises(pa.Refused) as got:
            self.act(verb="todo-next", zone="Work", file="Acme Review/Threads/Pricing/Pricing.md", key=self.key("In the note"))
        self.assertEqual("only a line of the zone's Todo.md can be marked as next", str(got.exception))
        with self.assertRaises(pa.Refused):
            self.act(verb="todo-next", zone="Work", file="Todo.md", keys=[self.key("Book the room")])

    def test_a_commit_the_check_refuses_puts_the_list_the_note_and_the_ledger_back(self):
        self.go("todo-next", "Send the revised")
        hook = self.work / ".git" / "hooks" / "pre-commit"
        good = hook.read_text()
        hook.write_text("#!/bin/sh\n# Garrick wall check (a stand-in)\necho no >&2\nexit 1\n")
        held = (self.work / "Todo.md").read_bytes(), self.thread.read_bytes(), ns.read_ledger(self.work)
        for verb, text in (("todo-next", "Book the room"), ("todo-not-next", "Send the revised")):
            with self.assertRaises(pa.Refused):
                self.go(verb, text)
            self.assertEqual(held, ((self.work / "Todo.md").read_bytes(), self.thread.read_bytes(), ns.read_ledger(self.work)), verb)
        hook.write_text(good)
        self.go("todo-next", "Book the room")

    def test_a_hub_that_keeps_its_own_resume_point_takes_a_mark(self):
        hub = self.work / "Birch" / "Birch.md"
        write(hub, (NOTE % ("Birch", "active", "Birch")).replace("type: thread", "type: project"))
        self.list("- [ ] [[Birch]]: Order posts")
        self.assertEqual("Next for Birch: Order posts", self.go("todo-next", "Order posts"))
        self.assertEqual("To-do: Order posts", self.row(hub))

    def test_an_edit_keeps_the_mark_and_a_retire_drops_it(self):
        self.go("todo-next", "Send the revised")
        self.go("todo-edit", "Send the revised", text="Send the final terms")
        self.assertEqual("- [ ] [[Pricing]]: Send the final terms #next 📅 2026-10-09", self.lines()[0])
        self.go("todo-retire", "Send the final", reason="[a](b)")
        self.assertNotIn("#next", (self.work / "archive" / "Todo-expired-2026.md").read_text(encoding="utf-8"))

    def test_the_whole_way_in_keeps_a_record_and_gives_the_new_key(self):
        ops = pa.ops_lib(self.root)
        old = self.key("Book the room")
        out, _, _ = pa.perform(self.root, {"verb": "todo-next", "zone": "Work", "file": "Todo.md", "key": old, "op": "0123456789abcdef"}, ops, via="page")
        self.assertTrue(out["ok"], out)
        self.assertEqual(self.key("Book the room"), out["new_key"])
        self.assertIn("todo-next", ops.RECORDED)
        self.assertIsNone(ops.via_refusal("outbox", "todo-not-next"))

    def test_a_question_that_is_answered_writes_a_plain_step_and_takes_the_mark_away(self):
        self.go("todo-next", "Send the revised")
        q = self.thread.parent / "Needs you" / "261003 - floor.md"
        write(q, question())
        git(self.work, "add", "-A")
        git(self.work, "commit", "-qm", "q")
        self.act(verb="answer", zone="Work", file=q.relative_to(self.work).as_posix(), label="400 pallets")
        self.assertEqual("Send Dana the price sheet at a 400-pallet floor", self.row())
        self.assertFalse(any("#next" in l for l in self.lines()))
        self.assertEqual("plain", self.step()["kind"])
        self.assertIn("Todo.md", git(self.work, "show", "--name-only", "--format="))
        self.assertEqual("", self.last_commit()[1])


if __name__ == "__main__":
    unittest.main()
