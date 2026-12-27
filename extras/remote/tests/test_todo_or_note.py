"""A to-do is saved as a to-do (#1021): what `save` says of the two, what its answer calls each, and that a to-do just added is the one removed.

Run with the extra's runtime:  python -m unittest test_todo_or_note       (from extras/remote/tests)

Whether an assistant then chooses right is not proven here: that took a real one, with ten spoken requests, and its result is in the pull request.
"""
from __future__ import annotations

import asyncio
import sys
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_several_zones import Zones  # noqa: E402


class ToDoOrNote(Zones):
    def setUp(self):
        super().setUp()
        self.srv = self.server(self.grant(held=("Work",)))
        self.h = self.chat(self.srv, "Work")
        self.n = 0

    def save(self, *changes):
        self.n += 1
        out = self.call(self.srv, "save", {"zone": "Work", "operation_id": "a-save-%04d" % self.n, "changes": list(changes)}, self.h)
        return self.finished(self.srv, out["operation_id"], self.h) if out.get("state") == "running" else out

    def open_lines(self):
        return [ln for ln in (self.root / "Zones" / "Work" / "Todo.md").read_text().splitlines() if ln.startswith("- [ ]")]

    def test_the_words_of_save_open_with_when_a_to_do_and_when_a_note(self):
        words = next(t for t in asyncio.run(self.srv.list_tools()) if t.name == "save").description
        first, second = words.split(". ")[:2]
        self.assertTrue(first.startswith("A to-do") and first.endswith("is a todo-add"), first)
        self.assertTrue(second.startswith("A note-add is only for"), second)
        self.assertIn("To remove a to-do, use todo-retire", words)

    def test_the_answer_names_the_kind_and_the_place(self):
        out = self.save({"verb": "todo-add", "text": "Count the boxes", "target": "Acme Review/Pricing"})
        self.assertTrue(out["say"].startswith("Saved as a to-do in Work, Acme Review/Pricing. Added to "), out["say"])
        out = self.save({"verb": "todo-add", "text": "Water the plants"})
        self.assertTrue(out["say"].startswith("Saved as a to-do in Work, the Todo list. "), out["say"])
        out = self.save({"verb": "note-add", "project": "Acme Review", "thread": "Pricing", "text": "They asked for boxes."})
        self.assertTrue(out["say"].startswith("Saved as a note, not a to-do, in Work, Acme Review/Pricing. "), out["say"])
        self.assertEqual(out["say"], self.call(self.srv, "status", {"operation_id": out["receipts"][0]["operation_id"]}, self.h)["say"])

    def test_a_to_do_just_added_is_removed_by_the_words_that_added_it(self):
        before = self.open_lines()
        for change in ({"text": "Count the boxes"}, {"text": "count the new boxes", "target": "Acme Review/Pricing", "date": "2027-01-15"}):
            self.assertTrue(self.save(dict(change, verb="todo-add"))["saved"])
            self.assertEqual(len(before) + 1, len(self.open_lines()))
            out = self.save({"verb": "todo-retire", "line": change["text"], "reason": "The owner asked to remove it"})
            self.assertTrue(out["saved"], out)
            self.assertEqual(before, self.open_lines())


if __name__ == "__main__":
    unittest.main()
