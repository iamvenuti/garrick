"""Who else commits a zone's list, when a line in it is refused: what the person is told, and that no line is lost.

    cd tests && python3 -m unittest test_zone_file_commits

The sweep, the backup, the app's tick and its new line, and a wrap that adds to the list, each through the real hook.
"""

from __future__ import annotations

import datetime as dt
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True

import test_wrap_tool as wraps  # noqa: E402
from test_zone_files import PLUMBER, REPO, Zone  # noqa: E402
from fixtures import git  # noqa: E402

sys.path[:0] = [str(REPO / "extras" / "status"), str(REPO / "extras" / "jobs")]
import backup  # noqa: E402
import page_action as pa  # noqa: E402
import todo_lines as tl  # noqa: E402
import todo_sweep  # noqa: E402


class Lists(Zone):
    def setUp(self):
        super().setUp()
        jobs = tempfile.TemporaryDirectory()
        self.addCleanup(jobs.cleanup)
        env = mock.patch.dict(os.environ, {"GARRICK_JOBS_DIR": jobs.name})
        env.start()
        self.addCleanup(env.stop)
        self.jobs = Path(jobs.name)
        shutil.copytree(REPO / "template/System/skills/todo", self.root / "System/skills/todo", ignore=shutil.ignore_patterns("__pycache__"))
        self.todo = self.work / "Todo.md"
        self.todo.write_text("# Work: open actions\n\n## Inbox\n\n- [ ] Call the printer\n- [ ] Order the crates\n\n## Done\n", encoding="utf-8")
        self.assertEqual("", self.commit(self.work))
        self.add(self.home / "Todo.md", "- [ ] " + PLUMBER)
        self.assertEqual("", self.commit(self.home))

    def by_hand(self, line="- [ ] " + PLUMBER):
        """A line somebody typed into the list, not committed."""
        self.todo.write_text(self.todo.read_text(encoding="utf-8").replace("## Done", line + "\n\n## Done"), encoding="utf-8")
        return self.todo.read_text(encoding="utf-8").split("\n").index(line) + 1

    def key(self, text):
        return next(t["key"] for t in tl.tasks(str(self.work)) if text in t["text"])


class TestBackup(Lists):
    def test_the_list_is_held_back_the_rest_is_saved_and_the_line_stays(self):
        self.by_hand()
        self.add(self.work / "Northwind" / "Notes.md", "A note of our own.")
        said = []
        code, held = backup.commit(self.root, self.work, "2027-01-02", said.append)
        self.assertEqual((backup.HELD, ["Zones/Work/Todo.md"]), (code, held))
        self.assertIn(PLUMBER, self.todo.read_text(encoding="utf-8"))
        self.assertIn("held back Todo.md: repeats wording from Zones/Home/Todo.md", "\n".join(said))
        self.assertNotIn("plumber", "\n".join(said))
        self.assertEqual("M Todo.md", git(self.work, "status", "--porcelain").strip())


class TestSweep(Lists):
    def sweep(self):
        return todo_sweep.sweep_zone(self.root, self.work, "haiku", dt.date.today().isoformat())

    def test_a_refused_line_stays_in_the_list_and_the_log_names_it(self):
        self.by_hand()
        code, _, said = self.sweep()
        self.assertEqual(1, code)
        self.assertIn(PLUMBER, self.todo.read_text(encoding="utf-8"))
        where = next(n for n, x in enumerate(self.todo.read_text(encoding="utf-8").split("\n"), 1) if PLUMBER in x)
        self.assertIn("not committed: Commit refused: Zones/Work/Todo.md", said)
        self.assertIn("Line %d. Take it out and commit again." % where, said)
        self.assertNotIn("plumber", said)
        self.assertEqual("M Todo.md", git(self.work, "status", "--porcelain").strip())

    def test_an_allowed_line_is_swept_to_the_archive_when_it_is_done(self):
        self.by_hand()
        self.allow(self.todo)
        self.assertEqual("", self.commit(self.work))
        old = (dt.date.today() - dt.timedelta(days=60)).isoformat()
        text = self.todo.read_text(encoding="utf-8").replace("- [ ] " + PLUMBER + "\n", "")
        self.todo.write_text(text.replace("## Done\n", "## Done\n\n- [x] %s \u2705 %s\n" % (PLUMBER, old)), encoding="utf-8")
        self.assertEqual("", self.commit(self.work))
        code, _, said = self.sweep()
        self.assertEqual(0, code, said)
        self.assertNotIn(PLUMBER, self.todo.read_text(encoding="utf-8"))
        archived = [p for p in (self.work / "archive").glob("*.md") if PLUMBER in p.read_text(encoding="utf-8")]
        self.assertEqual(1, len(archived), said)
        self.assertNotIn(self.rel(archived[0]), self.refused())


class TestApp(Lists):
    def test_a_tick_in_a_list_that_holds_a_refused_line_changes_nothing_and_loses_nothing(self):
        self.by_hand()
        before = self.todo.read_bytes()
        with self.assertRaises(pa.Refused) as caught:
            pa.act(self.root, {"verb": "todo-done", "zone": "Work", "file": "Todo.md", "key": self.key("Call the printer")}, today=dt.date.today())
        self.assertEqual(before, self.todo.read_bytes())
        self.assertNotIn("plumber", str(caught.exception))
        self.assertEqual(pa.wall_refusal(self.root), str(caught.exception))

    def test_a_tick_in_a_list_whose_line_was_let_through(self):
        self.by_hand()
        self.allow(self.todo)
        self.assertEqual("", self.commit(self.work))
        pa.act(self.root, {"verb": "todo-done", "zone": "Work", "file": "Todo.md", "key": self.key("Call the printer")}, today=dt.date.today())
        self.assertRegex(self.todo.read_text(encoding="utf-8"), r"- \[x\] Call the printer")
        self.assertEqual("", git(self.work, "status", "--porcelain").strip())

    def test_a_new_line_that_is_refused_is_not_written_and_the_person_is_told(self):
        before = self.todo.read_bytes()
        with self.assertRaises(pa.Refused) as caught:
            pa.act(self.root, {"verb": "todo-add", "zone": "Work", "text": PLUMBER}, today=dt.date.today())
        self.assertEqual(before, self.todo.read_bytes())
        self.assertEqual(pa.wall_refusal(self.root), str(caught.exception))


class TestWrap(wraps.Base):
    def test_a_wrap_whose_line_for_the_list_is_refused_is_put_back_whole(self):
        before = self.thread.read_text(encoding="utf-8")
        (self.root / "Zones/Home/Todo.md").write_text("# Home\n\n- [ ] %s\n" % PLUMBER, encoding="utf-8")
        got = self.run_wrap(wraps.payload(todo={"add": ["- [ ] " + PLUMBER]}))
        self.assertEqual("refused", got["outcome"], got)
        self.assertIn("Todo.md", got["say"])
        self.assertNotIn("plumber", got["say"])
        self.assertEqual(before, self.thread.read_text(encoding="utf-8"))
        self.assertTrue(self.clean())


if __name__ == "__main__":
    unittest.main()
