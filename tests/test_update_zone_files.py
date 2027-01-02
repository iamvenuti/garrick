"""What an update says of the files of a zone before it installs (update_walls.zone_files_step), and what the app shows of it.

    cd tests && python3 -m unittest test_update_zone_files
"""

from __future__ import annotations

import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True

from test_zone_files import PLUMBER, REPO, ROOF, Zone  # noqa: E402
from fixtures import git  # noqa: E402

sys.path[:0] = [str(REPO), str(REPO / "extras" / "status")]
import check  # noqa: E402
import garrick_lib as lib  # noqa: E402
import update  # noqa: E402

# A check.py that gives no finding about a zone's own files: this tree's, with those left out.
WITHOUT = """import json, subprocess, sys
r = subprocess.run([sys.executable, "-B", %r] + sys.argv[1:], capture_output=True, text=True)
d = json.loads(r.stdout)
d["findings"] = [f for f in d["findings"] if not f.pop("zone_file", False)]
print(json.dumps(d))
"""


class Tty(io.StringIO):
    def isatty(self):
        return True


class OwnCheck(Zone):
    """A workspace whose own check gives no finding about a zone's files, with one line that two lists hold."""

    def setUp(self):
        super().setUp()
        self.add(self.home / "Todo.md", PLUMBER)
        self.add(self.work / "Todo.md", PLUMBER)
        self.check = self.root / "System" / "tools" / "check.py"
        self.check.write_text(WITHOUT % str(REPO / "template/System/tools/check.py"), encoding="utf-8")
        git(self.root, "add", "-A")
        git(self.root, "-c", "core.hooksPath=/dev/null", "commit", "-qm", "fixture")
        self.step = update.walls_part()

    def head(self):
        return subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(self.root), capture_output=True, text=True).stdout

    def answer(self, word, **kw):
        asked, out = [], Tty()
        with mock.patch.object(sys, "stdin", Tty()), redirect_stdout(out), mock.patch("builtins.input", lambda q: (asked.append(q), word)[1]):
            return self.step.zone_files_step(self.root, True, **kw) + (asked, out.getvalue())


class TestStep(OwnCheck):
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

    def test_a_check_that_stopped_part_way_is_a_failed_update(self):
        """The findings of a check that stopped hold one with no file."""
        tools = Path(tempfile.mkdtemp()) / "System" / "tools"
        self.addCleanup(shutil.rmtree, str(tools.parent.parent), True)
        shutil.copytree(REPO / "template" / "System" / "tools", tools, ignore=shutil.ignore_patterns("__pycache__"))
        text = (tools / "check.py").read_text(encoding="utf-8")
        start = "def check_walls(ws: Workspace) -> List[Finding]:\n"
        self.assertEqual(1, text.count(start))
        (tools / "check.py").write_text(text.replace(start, start + "    raise RuntimeError('a stand-in')\n"), encoding="utf-8")
        with mock.patch.object(update, "TEMPLATE", tools.parent.parent):
            with self.assertRaises(update.UpdateError) as caught:
                self.step.zone_files_step(self.root, True)
        self.assertIn("did not finish", str(caught.exception))
        self.check.write_text("import json\nprint(json.dumps({'findings': [{'check': 'walls', 'severity': 'error', 'path': '', "
                              "'message': 'the check stopped: x'}]}))\n", encoding="utf-8")
        with self.assertRaises(update.UpdateError):
            self.step.zone_files_step(self.root, True)

    def own_says(self, *rows):
        """The workspace's own check says these and no more: [(path, message)]."""
        found = [{"check": "walls", "severity": "error", "path": p, "message": m} for p, m in rows]
        self.check.write_text("import json\nprint(%r)\n" % json.dumps({"findings": found}), encoding="utf-8")

    def test_a_note_of_a_project_is_listed_whatever_it_uses(self):
        note = self.add(self.work / "Northwind" / "Notes.md", "See [[Zones/Home/Garden/Garden]].")
        self.own_says()
        go, said, data, found = self.step.zone_files_step(self.root, False)
        self.assertFalse(go)
        self.assertIn("  Zones/Work/Northwind/Notes.md, line 3: links to Zones/Home/Garden/Garden.md", said)
        self.assertEqual(3, data["waits"])
        self.step.allow_zone_files(self.root, found)
        entry, = [e for e in lib.allow_committed(self.root) if e["path"] == self.rel(note)]
        self.assertEqual(check.disk_blob(note), entry["blob"])
        self.assertEqual([], self.refused())

    def test_the_same_crossing_in_other_words_is_not_listed(self):
        note = self.rel(self.add(self.work / "Northwind" / "Notes.md", ROOF + "\n\nSee [[Zones/Home/Garden/Garden]]."))
        self.add(self.home / "Garden" / "Roof.md", ROOF)
        for says, waits in (((), 5),
                            (((note, "links [[Zones/Home/Garden/Garden]], a page of Home"),), 4),
                            (((note, "links [[Zones/Home/Garden/Other]], a page of Home"),), 5),
                            ((("Zones/Work/Harbour/Harbour.md", "links [[Zones/Home/Garden/Garden]], a page of Home"),), 5),
                            (((note, "repeats wording from Zones/Home/Garden/x.md and 4 more of its files, in project Garden of Home"),), 4),
                            (((note, "repeats wording from Zones/Home/Attic/x.md, in project Attic of Home"),), 5)):
            with self.subTest(says=says):
                self.own_says(*says)
                self.assertEqual(waits, self.step.zone_files_step(self.root, False)[2]["waits"])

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


class TestTheYesIsNotRecorded(OwnCheck):
    """A yes that cannot be committed leaves the ledger as it was: on disk, and in what git has staged."""

    LEDGER = "System/walls-allowed.json"

    def state(self):
        ledger = self.root / self.LEDGER
        return (self.head(), git(self.root, "status", "--porcelain", "--untracked-files=all"),
                ledger.read_bytes() if ledger.exists() else None)

    def test_with_a_merge_open_the_question_is_not_asked(self):
        (self.root / ".git" / "MERGE_HEAD").write_text(self.head(), encoding="utf-8")
        before = self.state()
        go, said, _, _, asked, _ = self.answer("yes")
        self.assertEqual((False, []), (go, asked))
        self.assertIn("a merge is open in your workspace and must be finished first", said)
        self.assertEqual(before, self.state())

    def test_a_refused_commit_puts_the_ledger_back(self):
        found = self.step.zone_files_step(self.root, False)[3]
        hook = self.root / ".git" / "hooks" / "pre-commit"
        hook.parent.mkdir(exist_ok=True)
        hook.write_text("#!/bin/sh\necho no >&2\nexit 1\n", encoding="utf-8")
        hook.chmod(0o755)
        for there in (False, True):
            with self.subTest(ledger_there=there):
                if there:
                    lib.allow_write(self.root, [{"path": "Zones/Work/Old.md", "id": "abc123", "blob": "0" * 40, "rule": "link",
                                                 "date": "2026-12-01", "by": "terminal"}])
                    git(self.root, "add", self.LEDGER)
                    git(self.root, "-c", "core.hooksPath=/dev/null", "commit", "-qm", "ledger")
                before = self.state()
                with self.assertRaises(update.UpdateError):
                    self.step.allow_zone_files(self.root, found)
                self.assertEqual(before, self.state())


class TestTheTerminal(OwnCheck):
    """The yes is given where the user types the command: release.py hands its terminal on to the update it downloads."""

    # What the download holds here: an install.py that asks this tree's question of the workspace, and an update.py, which release.py looks for.
    INSTALL = ("import sys; sys.path.insert(0, %r); import update; from pathlib import Path\n"
               "root = Path(sys.argv[2]); step = update.walls_part()\n"
               "go, said, data, found = step.zone_files_step(root, '--apply' in sys.argv)\n"
               "step.allow_zone_files(root, found) if go else None\n"
               "print('WENT ON' if go else said)\n")
    RELEASE = ("import sys; sys.path.insert(0, sys.argv[1]); import release; from pathlib import Path\n"
               "data = Path(sys.argv[3]).read_bytes(); release.fetch = lambda *a, **k: data\n"
               "sys.exit(release.update(Path(sys.argv[2]), tag='v9.9.9', apply=True))\n")

    def through_release(self, typed):
        import os
        import pty
        import zipfile
        made = self.root.parent / "garrick.zip"
        with zipfile.ZipFile(made, "w") as z:
            z.writestr("garrick/install.py", self.INSTALL % str(REPO))
            z.writestr("garrick/update.py", "")
        env = dict(os.environ, GARRICK_INSTALL_NO_PAGE="1")          # the stand-in builds nothing, and nor may a real one
        cmd = [sys.executable, "-B", "-c", self.RELEASE, str(REPO / "template/System/tools"), str(self.root), str(made)]
        if typed is None:
            return subprocess.run(cmd, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120).stdout
        ours, theirs = pty.openpty()
        proc = subprocess.Popen(cmd, env=env, stdin=theirs, stdout=theirs, stderr=theirs, close_fds=True)
        os.close(theirs)
        said, answered = b"", False
        while True:
            try:
                part = os.read(ours, 4096)
            except OSError:            # Linux: the other end is closed
                break
            if not part:
                break
            said += part
            if not answered and b"[y/N]" in said:
                os.write(ours, typed.encode() + b"\n")
                answered = True
        os.close(ours)
        self.assertEqual(0, proc.wait(timeout=60), said)
        return said.decode("utf-8", "replace")

    def test_a_yes_typed_to_release_reaches_the_question(self):
        said = self.through_release("yes")
        self.assertIn("refuses 2 places", said)
        self.assertIn("WENT ON", said)
        self.assertEqual(2, len(lib.allow_committed(self.root)))

    def test_a_no_typed_to_release_leaves_the_workspace(self):
        said = self.through_release("")
        self.assertIn("Nothing was installed and nothing was written.", said)
        self.assertEqual([], lib.allow_committed(self.root))

    def test_with_no_terminal_it_asks_nothing(self):
        said = self.through_release(None)
        self.assertNotIn("[y/N]", said)
        self.assertIn("Nothing was installed and nothing was written.", said)


class TestStoppedAfterTheYes(OwnCheck):
    """The yes is recorded, and the update stops before its first file."""

    def setUp(self):
        super().setUp()
        go, _, _, found, _, _ = self.answer("yes")
        self.assertTrue(go)
        self.step.allow_zone_files(self.root, found)

    def test_what_is_left_is_the_record_alone_and_the_check_in_force_says_what_it_said(self):
        self.assertEqual(["System/walls-allowed.json"], git(self.root, "show", "--name-only", "--format=", "HEAD").split())
        self.assertEqual("", git(self.root, "status", "--porcelain").strip())
        self.assertEqual([], self.step.run_wall_check(self.check, self.root))

    def test_the_next_run_goes_on_for_the_same_places_and_asks_nothing(self):
        self.assertEqual((True, "", None, []), self.step.zone_files_step(self.root, True))

    def test_the_next_run_asks_about_what_was_added_since_and_only_that(self):
        self.add(self.home / "Garden" / "Roof.md", ROOF)
        self.add(self.work / "Todo.md", ROOF)
        go, _, _, found = self.step.zone_files_step(self.root, True)
        self.assertFalse(go)
        self.assertEqual([("Zones/Home/Garden/Roof.md", ["Zones/Work/Todo.md"]), ("Zones/Work/Todo.md", ["Zones/Home/Garden/Roof.md"])],
                         sorted((f["path"], f["files"]) for f in found), "the new line, from each side")


class TestTheApp(unittest.TestCase):
    """page_updates, given the plan of an update that waits."""

    def setUp(self):
        import page_action
        self.assertTrue(page_action)            # which loads its parts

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
