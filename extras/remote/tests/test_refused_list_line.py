"""A line of the zone's list that the wall check refuses, from a remote connection: no line of the list is lost, and the person is told the
wall sentence and nothing of the other zone. Against the workspace's real page_action.py, check.py and hook.

Run with the extra's runtime:  python -m unittest discover -s extras/remote/tests -p "test_refused_list_line.py"
"""

from __future__ import annotations

import json
import subprocess
import sys
import unittest

sys.dont_write_bytecode = True

import test_tools_writes as base  # noqa: E402
import tools_support as support  # noqa: E402
from tools import run_op  # noqa: E402

git = base.git
WORDS = "Ask the plumber whether the copper boiler valve leaks again before the autumn inspection visit"


class TestARefusedLine(base.WritesCase):
    def setUp(self):
        super().setUp()
        sys.path.insert(0, str(support.REPO / "template" / "System" / "tools"))
        try:
            from garrick_lib import install_wall_hook
            install_wall_hook(self.work)
        finally:
            sys.path.pop(0)
        far = self.root / "Zones" / "Personal" / "Todo.md"
        far.write_text((far.read_text() if far.exists() else "# Personal\n") + "\n- [ ] %s\n" % WORDS)
        self.todo = self.work / "Todo.md"

    def refused(self, verb, **fields):
        before, commits = self.todo.read_bytes(), self.commits()
        out = self.go(verb, **fields)[1]
        self.assertEqual("refused", out["state"], out)
        self.assertEqual(before, self.todo.read_bytes())
        self.assertEqual(commits, self.commits())
        self.assertEqual("", git(self.work, "diff", "--cached", "--name-only").strip())
        return out

    def told(self, out):
        self.assertEqual(run_op.WALL_SAYS, out["say"])
        for word in ("plumber", "Personal", "Commit refused", "Todo.md"):
            self.assertNotIn(word, json.dumps({k: v for k, v in out.items() if k != "operation_id"}))

    def test_a_new_line_is_not_written_and_the_wall_sentence_is_said(self):
        self.told(self.refused("todo-add", text=WORDS))

    def test_a_line_given_those_words_keeps_its_own(self):
        self.told(self.refused("todo-edit", line="Invoice for September", text=WORDS))
        self.assertIn("Invoice for September", self.todo.read_text())

    def test_a_tick_in_a_list_that_holds_such_a_line_leaves_every_line(self):
        self.todo.write_text(self.todo.read_text() + "\n- [ ] %s\n" % WORDS)
        git(self.work, "add", "Todo.md")
        # the list as its zone already holds it: the commit is made with no hook, in this fixture alone
        subprocess.run(["git", "-C", str(self.work), "-c", "core.hooksPath=/dev/null", "commit", "-q", "-m", "fixture"],
                       check=True, capture_output=True)
        self.told(self.refused("todo-done", line="Invoice for September"))
        self.assertIn(WORDS, self.todo.read_text())

    def test_a_line_typed_at_the_desk_and_not_committed_stays(self):
        self.todo.write_text(self.todo.read_text() + "\n- [ ] %s\n" % WORDS)
        out = self.refused("todo-done", line="Invoice for September")
        self.assertIn("not saved to its history", out["say"])
        self.assertIn(WORDS, self.todo.read_text())


if __name__ == "__main__":
    unittest.main()
