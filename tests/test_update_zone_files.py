"""What an update says of the files of a zone before it installs (update_walls.zone_files_step), and what the app shows of it.

    cd tests && python3 -m unittest test_update_zone_files
"""

from __future__ import annotations

import io
import json
import subprocess
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True

from test_zone_files import PLUMBER, REPO, Zone  # noqa: E402
from fixtures import git, write  # noqa: E402

sys.path[:0] = [str(REPO), str(REPO / "extras" / "status")]
import check  # noqa: E402
import garrick_lib as lib  # noqa: E402
import update  # noqa: E402

# A check.py that does not read a zone's own files: this tree's, its findings about them left out.
WITHOUT = """import json, subprocess, sys
r = subprocess.run([sys.executable, "-B", %r] + sys.argv[1:], capture_output=True, text=True)
d = json.loads(r.stdout)
d["findings"] = [f for f in d["findings"] if not f.pop("zone_file", False)]
print(json.dumps(d))
"""


class Tty(io.StringIO):
    def isatty(self):
        return True


class TestStep(Zone):
    def setUp(self):
        super().setUp()
        self.add(self.home / "Todo.md", PLUMBER)
        self.add(self.work / "Todo.md", PLUMBER)
        self.check = self.root / "System" / "tools" / "check.py"
        self.check.write_text(WITHOUT % str(REPO / "template/System/tools/check.py"), encoding="utf-8")
        git(self.root, "add", "-A")
        git(self.root, "-c", "core.hooksPath=/dev/null", "commit", "-qm", "an older check")
        self.step = update.walls_part()

    def head(self):
        return subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(self.root), capture_output=True, text=True).stdout

    def answer(self, word, **kw):
        asked, out = [], Tty()
        with mock.patch.object(sys, "stdin", Tty()), redirect_stdout(out), mock.patch("builtins.input", lambda q: (asked.append(q), word)[1]):
            return self.step.zone_files_step(self.root, True, **kw) + (asked, out.getvalue())

    def test_it_names_file_line_and_source_and_never_the_words(self):
        before = self.head()
        go, said, data, _ = self.step.zone_files_step(self.root, False)
        self.assertFalse(go)
        self.assertEqual(2, data["waits"])
        self.assertIn("  Zones/Work/Todo.md, line %d: repeats words of Zones/Home/Todo.md\n" % (
            (self.work / "Todo.md").read_text(encoding="utf-8").split("\n").index(PLUMBER) + 1), said)
        self.assertNotIn("plumber", said + json.dumps(data))
        self.assertIn("update --apply in a terminal, and answer yes", said)
        self.assertEqual(before, self.head())

    def test_nobody_there_to_answer_installs_nothing(self):
        for kw in ({}, {"as_json": True}):
            with self.subTest(kw=kw):
                go, said, _, _ = self.step.zone_files_step(self.root, True, **kw)
                self.assertFalse(go)
                self.assertIn("Nothing was installed and nothing was written.", said)
        self.assertEqual([], lib.allow_committed(self.root))

    def test_only_installs_nothing_while_the_list_stands(self):
        go, said, _, _, asked, _ = self.answer("y", only=True)
        self.assertEqual((False, []), (go, asked))
        self.assertIn("--only installs nothing either", said)

    def test_a_no_changes_nothing(self):
        go, said, _, _, asked, shown = self.answer("")
        self.assertFalse(go)
        self.assertEqual(1, len(asked))
        self.assertIn("refuses 2 places", shown)

    def test_a_yes_lets_the_places_through_and_the_list_goes_on_working(self):
        go, _, data, found, _, _ = self.answer("yes")
        self.assertTrue(go)
        self.assertEqual(2, data["allowed"])
        self.step.allow_zone_files(self.root, found)
        self.assertEqual(2, len(lib.allow_committed(self.root)))
        self.check.write_bytes((REPO / "template/System/tools/check.py").read_bytes())
        self.add(self.work / "Todo.md", "- [ ] Call the printer.")
        self.assertEqual("", self.commit(self.work))
        self.assertEqual([], self.refused())
        self.assertEqual(2, len([f for f in self.full() if f.allowed]))

    def test_a_project_note_that_uses_a_list_is_in_the_list_too(self):
        self.add(self.work / "Northwind" / "Notes.md", "See [[Zones/Home/Todo]].")
        _, said, _, found = self.step.zone_files_step(self.root, False)
        self.assertIn("  Zones/Work/Northwind/Notes.md, line 3: links to Zones/Home/Todo.md", said)
        self.assertEqual(40, len(next(f for f in found if "Northwind" in f["path"])["bound"]))

    def test_what_the_workspaces_check_says_already_is_not_new(self):
        self.add(self.work / "Northwind" / "Notes.md", "See [[Zones/Home/Garden/Garden]].")
        self.assertEqual(2, self.step.zone_files_step(self.root, False)[2]["waits"])

    def test_a_check_that_reads_them_already_is_asked_nothing(self):
        self.check.write_bytes((REPO / "template/System/tools/check.py").read_bytes())
        with mock.patch.object(self.step.subprocess, "run", side_effect=AssertionError("no check runs")):
            self.assertEqual((True, "", None, []), self.step.zone_files_step(self.root, True))

    def test_a_workspace_with_nothing_to_say_hears_nothing(self):
        (self.home / "Todo.md").write_text("# Home\n", encoding="utf-8")
        self.assertEqual((True, "", None, []), self.step.zone_files_step(self.root, True))

    def test_a_check_that_stopped_is_a_failed_update(self):
        for what in (subprocess.TimeoutExpired("check", 1), OSError("gone")):
            with self.subTest(what=what), mock.patch.object(self.step.subprocess, "run", side_effect=what):
                with self.assertRaises(update.UpdateError) as caught:
                    self.step.zone_files_step(self.root, False)
                self.assertIn("did not finish", str(caught.exception))
        self.check.write_text("raise SystemExit(3)\n", encoding="utf-8")
        with self.assertRaises(update.UpdateError):
            self.step.zone_files_step(self.root, False)

    def test_a_long_list_is_cut_only_where_the_whole_is_a_command_away(self):
        for n in range(20):
            self.add(self.work / ("Rota %d.md" % n), PLUMBER)
        _, said, data, _ = self.step.zone_files_step(self.root, False, as_json=True)
        self.assertLess(len(said), 6000)
        self.assertIn("... and %d more. The whole list: python3 System/tools/release.py update" % (data["waits"] - 12), said)
        _, whole, _, _ = self.step.zone_files_step(self.root, False)
        self.assertEqual(data["waits"], whole.count("repeats words of"))

    def test_an_allowance_that_cannot_be_recorded_installs_nothing(self):
        _, _, _, found, _, _ = self.answer("y")
        with mock.patch.object(update.install.lib(), "allow_commit", lambda *a: "refused"):
            with self.assertRaises(update.UpdateError):
                self.step.allow_zone_files(self.root, found)


class TestTheApp(unittest.TestCase):
    """page_updates, given the plan of an update that waits."""

    def setUp(self):
        import page_action
        self.action = page_action
        self.part = page_action.load_part("page_updates") if hasattr(page_action, "load_part") else sys.modules.get("page_updates")

    def test_it_says_how_many_the_first_and_the_command(self):
        import page_updates
        told = {"waits": 30, "lines": ["Zones/Work/Todo.md, line 4: repeats words of Zones/Home/Todo.md"], "list": "python3 System/tools/release.py update"}
        state = {"latest": "0.120.0", "running": "0.119.0", "tag": "v0.120.0"}
        with mock.patch.object(page_updates, "release_notes_url", lambda s: ""):
            got = page_updates.zone_files_wait(state, told, [])["release"]
        self.assertEqual("waits", got["state"])
        self.assertIn("refuses 30 places", got["line"])
        self.assertIn("Zones/Work/Todo.md, line 4", got["text"])
        self.assertIn("... and 29 more.", got["text"])
        self.assertIn("python3 System/tools/release.py update", got["text"])
        self.assertTrue(any("answer yes" in n["say"] for n in got["needs"]))


if __name__ == "__main__":
    unittest.main()
