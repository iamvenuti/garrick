"""The wrap's `next` (#1082, N1): the line is found and checked first, then the list and the note are written, and one failure puts both back."""

import json
import unittest
from unittest import mock

import test_wrap_tool as base
from test_wrap_tool import HAVE_GIT, commit_all, payload, write

import next_step as ns
import wrap

LINES = ["- [ ] [[Pricing]]: Send Dana the price sheet 📅 2026-12-09", "- [ ] [[Pricing]]: Book the room", "- [ ] [[Pricing]]: Dana sends the volumes #waiting",
         "- [ ] Dana: ring her", "- [ ] [[Other]]: Paint it #next"]


@unittest.skipUnless(HAVE_GIT, "git is not installed")
class NextCase(base.Base):
    def setUp(self):
        super().setUp()
        self.list(*LINES)

    def list(self, *lines):
        write(self.work / "Todo.md", "# Work: open actions\n\n## Inbox\n\n%s\n\n## Waiting on\n\n## Done\n" % "\n".join(lines))
        commit_all(self.work, "list")

    def go(self, row="", next=None, **over):
        data = payload(**over)
        if row is None:
            del data["resume"]["rows"]["Next action"]
        else:
            data["resume"]["rows"]["Next action"] = row
        if next is not None:
            data["next"] = next
        self.held = {p: p.read_bytes() for p in (self.work / "Todo.md", self.thread)}
        return self.run_wrap(data)

    def lines(self):
        return [l for l in (self.work / "Todo.md").read_text(encoding="utf-8").split("\n") if l.startswith("- [")]

    def row(self):
        return ns.row_of(self.thread.read_text(encoding="utf-8"))

    def untouched(self, got, *words):
        self.assertEqual("failed", got["outcome"], got)
        for w in words:
            self.assertIn(w, got["say"])
        self.assertEqual(self.held, {p: p.read_bytes() for p in self.held})
        self.assertTrue(self.clean())
        self.assertFalse((self.work / ns.LEDGER).exists())


class TestNext(NextCase):
    def test_an_open_line_is_marked_and_the_tool_writes_the_row(self):
        for row in (None, ""):
            got = self.go(row, "Send Dana the price sheet")
            self.assertEqual("saved", got["outcome"], got)
            self.assertEqual("- [ ] [[Pricing]]: Send Dana the price sheet #next 📅 2026-12-09", self.lines()[0])
            self.assertEqual("To-do: Send Dana the price sheet", self.row())
        self.assertIn("Todo.md", self.run_wrap(payload(next="Book the room", resume=self.with_start("Start: ring the hotel")))["files"])
        self.assertEqual("To-do: Book the room. Start: ring the hotel", self.row())
        self.assertEqual(["#next" in l for l in self.lines()], [False, True, False, False, True], "the other thread keeps its own")

    def with_start(self, row):
        resume = payload()["resume"]
        resume["rows"]["Next action"] = row
        return resume

    def test_the_start_of_the_one_line_is_enough_and_a_part_of_it_is_not(self):
        self.untouched(self.go(None, "price sheet"), "only a part of an open line", "Send Dana the price sheet")
        self.assertEqual("saved", self.go("To-do: Send Dana the price. Start: open the draft", "Send Dana the price")["outcome"])
        self.assertEqual("To-do: Send Dana the price sheet. Start: open the draft", self.row())

    def test_a_line_this_wrap_adds(self):
        got = self.go("Start: find the file", "Send the lane map", todo={"add": ["[[Pricing]]: Send the lane map 📅 2026-12-10"], "tick": ["Book the room"]})
        self.assertEqual("saved", got["outcome"], got)
        self.assertIn("- [ ] [[Pricing]]: Send the lane map #next 📅 2026-12-10", self.lines())
        self.assertEqual("To-do: Send the lane map. Start: find the file", self.row())

    def test_an_added_line_that_is_open_already_is_the_one_marked(self):
        got = self.go(None, "Book the room", todo={"add": ["[[Pricing]]: Book the room"]})
        self.assertEqual("saved", got["outcome"], got)
        self.assertEqual(1, sum("Book the room" in l for l in self.lines()))
        self.assertIn("- [ ] [[Pricing]]: Book the room #next", self.lines())

    def test_no_line_two_lines_or_another_threads_line_write_nothing(self):
        self.untouched(self.go(None, "Ring the depot"), "no open line of Northwind, Pricing")
        self.untouched(self.go(None, "Paint it"), "no open line")
        self.untouched(self.go(None, "ring her"), "no open line")
        self.list("- [ ] [[Pricing]]: Send Dana the sheet", "- [ ] [[Pricing]]: Send Dana the map")
        self.untouched(self.go(None, "Send Dana the"), "2 open lines")

    def test_a_line_waited_on_and_a_line_ticked_are_refused_with_what_to_do(self):
        self.untouched(self.go(None, "Dana sends the volumes"), "waiting on", "leave next out")
        self.untouched(self.go(None, "Dana sends more", todo={"add": ["[[Pricing]]: Dana sends more #waiting"]}), "waiting on")
        self.untouched(self.go(None, "Book the room", todo={"tick": ["Book the room"]}), "ticks", "leave next out")

    def test_a_row_that_says_something_else_is_refused(self):
        self.untouched(self.go("Ring the depot", "Book the room"), "something other than next")
        self.untouched(self.go("To-do: Send Dana the price sheet", "Book the room"), "something other than next")

    def test_a_next_that_is_no_text_is_refused(self):
        for bad in ("", "  ", 3, ["a"], "a\nb"):
            self.untouched(self.go(None, bad), "next")

    def test_without_next_the_row_is_a_plain_step_and_the_threads_marks_go(self):
        self.go(None, "Book the room")
        ticked = "- [x] [[Pricing]]: Old one #next ✅ 2026-11-20"
        write(self.work / "Todo.md", (self.work / "Todo.md").read_text(encoding="utf-8").replace("## Done\n", "## Done\n\n" + ticked + "\n"))
        old = ns.key("- [ ] [[Pricing]]: Book the room #next")
        got = self.go("Ring the depot")
        self.assertEqual("saved", got["outcome"], got)
        self.assertEqual("Ring the depot", self.row())
        self.assertEqual(LINES[4], self.lines()[4], "another thread's mark is not this wrap's")
        self.assertEqual(["- [ ] [[Pricing]]: Book the room"], [l for l in self.lines() if "Book" in l])
        self.assertIn("still on the list: Book the room", " ".join(got["notes"]))
        self.assertEqual(ns.key("- [ ] [[Pricing]]: Book the room"), ns.moved_in(ns.read_ledger(self.work))[old])

    def test_an_older_chats_wrap_still_works(self):
        got = self.run_wrap(payload())
        self.assertEqual("saved", got["outcome"], got)
        self.assertEqual("open the sheet and fill in the tier-two volume", self.row())
        self.assertEqual(LINES, self.lines())

    def test_an_older_chat_that_copies_the_to_do_row_keeps_the_mark_and_never_gives_one(self):
        self.go("Start: ring the hotel", "Book the room")
        got = self.go("To-do: Book the room. Start: ring the hotel")
        self.assertEqual("saved", got["outcome"], got)
        self.assertIn("- [ ] [[Pricing]]: Book the room #next", self.lines())
        self.assertEqual("To-do: Book the room. Start: ring the hotel", self.row())
        got = self.go("To-do: Ring the depot")
        self.assertEqual("To-do: Ring the depot", self.row(), "a row no marked line says changes no mark, and its words are kept")
        self.assertIn("Book the room is still the next step", " ".join(got["notes"]))
        self.assertEqual([False, True, False, False], ["#next" in l for l in self.lines()[:4]])

    def test_a_failure_after_the_list_is_written_puts_both_back(self):
        with mock.patch.object(wrap.gl, "write_if_unchanged", return_value=False):
            got = self.go(None, "Book the room", todo={"add": ["[[Pricing]]: one more"]})
        self.assertEqual("conflict", got["outcome"])
        self.assertEqual(self.held, {p: p.read_bytes() for p in self.held})
        self.assertFalse((self.work / ns.LEDGER).exists())
        hook = self.work / ".git" / "hooks" / "pre-commit"
        hook.write_text("#!/bin/sh\n# Garrick wall check (a stand-in)\necho refused here >&2\nexit 1\n", encoding="utf-8")
        got = self.go(None, "Book the room")
        self.assertEqual("refused", got["outcome"], got)
        self.assertEqual(self.held, {p: p.read_bytes() for p in self.held})
        self.assertFalse((self.work / ns.LEDGER).exists())

    def test_a_line_that_was_done_lately_and_is_not_added_is_said(self):
        self.list(*LINES[1:] + ["- [x] [[Pricing]]: Send the map ✅ 2026-11-20"])
        got = self.go(None, "Send the map", todo={"add": ["[[Pricing]]: Send the map"]})
        self.untouched(got)
        self.assertNotIn("older than this wrap", got["say"])

    def test_an_added_line_whose_name_fits_two_threads_gets_the_whole_path(self):
        write(self.work / "Birch" / "Threads" / "Pricing" / "Pricing.md", base.note_text("Birch", "Pricing", "acme"))
        commit_all(self.work, "a second Pricing")
        got = self.go(None, "Send the lane map", todo={"add": ["[[Pricing]]: Send the lane map"]})
        self.assertEqual("saved", got["outcome"], got)
        self.assertIn("- [ ] [[Northwind/Threads/Pricing/Pricing|Pricing]]: Send the lane map #next", self.lines())
        self.untouched_list = self.lines()
        self.assertIn("no open line", self.go(None, "Book the room")["say"], "a short line that fits two threads is no thread's")


if __name__ == "__main__":
    unittest.main()
