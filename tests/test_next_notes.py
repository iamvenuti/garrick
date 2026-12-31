"""A note that changes a thread's next step writes a plain one and takes the thread's mark away (#1082, N1)."""

import json
import re
import unittest

from fixtures import write
from test_notes import NOTE, git
from test_notes_process import ProcessCase, answer, ids_in


class TestANoteAndTheMark(ProcessCase):
    LINE = "- [ ] [[Acme Review/Threads/Pricing/Pricing|Pricing]]: Send Dana the sheet #next"

    def setUp(self):
        super().setUp()
        write(self.work / "Todo.md", "# Work: open actions\n\n## Inbox\n\n%s\n- [ ] [[Market]]: x #next\n\n## Done\n" % self.LINE)
        write(self.pricing / "Pricing.md", self.thread().replace("Draft the price sheet", "To-do: Send Dana the sheet"))
        write(self.work / ".gitignore", ".todo-seen.json\n")
        git(self.work, "add", "-A")
        git(self.work, "commit", "-q", "-m", "a marked line")
        self.drop_note()

    def todo(self):
        return (self.work / "Todo.md").read_text(encoding="utf-8")

    def test_the_step_is_plain_the_mark_goes_and_the_line_stays_in_one_commit(self):
        self.run_pass(answer(**{"class": "decision", "changes": [{"kind": "next_action", "text": "To-do: Ring the depot"}], "todo": ["Book the hall #next"]}))
        self.assertIn("| Next action | Ring the depot (", self.thread())
        self.assertIn(self.LINE.replace(" #next", "") + "\n", self.todo())
        self.assertRegex(self.todo(), r"Book the hall ·")
        self.assertEqual(["- [ ] [[Market]]: x #next"], [l for l in self.todo().split("\n") if "#next" in l])
        self.assertIn("Todo.md", git(self.work, "show", "--name-only", "--format=", "HEAD"))
        self.assertEqual("", git(self.work, "status", "--porcelain").strip())

    def test_a_note_that_ticks_the_marked_line_and_names_the_next_does_both(self):
        def assess(prompt, zone):
            key = re.search(r"([0-9a-f]{16})  \[\[[^\n]*Send Dana the sheet", prompt).group(1)
            return 0, json.dumps({"items": [{"id": ids_in(prompt)[0], "class": "decision", "changes": [{"kind": "next_action", "text": "Ring the depot"}], "tick": [key]}]})
        self.run_pass(assess)
        self.assertIn("- [x]" + self.LINE[5:].replace(" #next", "") + " ✅ 2026-11-14", self.todo())
        self.assertIn("| Next action | Ring the depot (", self.thread())

    def test_a_note_that_leaves_the_step_leaves_the_mark(self):
        self.run_pass(answer(**{"class": "decision", "changes": [{"kind": "waiting_on", "text": "nobody"}]}))
        self.assertIn(self.LINE + "\n", self.todo())


if __name__ == "__main__":
    unittest.main()
