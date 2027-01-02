"""An update stopped before its commit is finished by the next one: the plain files and the version stamp it wrote are committed, and
nothing of yours is (0.120.0, U2). Each case kills the update at one step, runs the next, and looks at `git status`.

    cd tests && python3 -m unittest test_update_stopped
"""

import os
os.environ["GARRICK_NO_OUTSIDE"] = "1"   # no install or update started here reaches this Mac's home
os.environ["GARRICK_INSTALL_APP"] = "off"   # and none builds the app
import shutil
import subprocess
import sys
from unittest import mock

sys.dont_write_bytecode = True

import test_update
from test_update import INSTALL, OLDER, REPO, Case, sha, tearDownModule, update  # noqa: F401  (tearDownModule: shared_install.py says why)
from test_update_parts import STOPPED

TOOL, CONTEXT, IGNORE, NEW = "System/tools/scaffold.py", "Zones/Work/AGENTS.md", "Zones/Work/.gitignore", "System/tools/correct.py"
MERGE = "System/skills/threads/SKILL.md"
REPOS = (".", "Zones/Work", "Zones/Personal", "Wikis")


def setUpModule():
    test_update.setUpModule()


class Stopped(Case):
    def setUp(self):
        super().setUp()
        self.as_if_older(TOOL, "# older\n")
        self.as_if_older(CONTEXT, "# Work, older\n")
        self.as_if_older(MERGE, "older wording\n", "my own wording\n")
        # an ignore file with a line of yours beside an older block of Garrick's
        ignore = self.root / IGNORE
        ignore.write_text(ignore.read_text().replace(".DS_Store\n", "", 1) + "mine.tmp\n")
        self.commit(self.root / "Zones" / "Work", "an older block and a line of mine")
        stamp = self.stamp()                    # a file this Garrick adds
        del stamp["files"][NEW]
        (self.root / NEW).unlink()
        self.set_stamp(stamp)
        self.commit(self.root, "before " + NEW)
        # yours, which no update commits: a note staged, and a shipped file changed and not committed
        (self.root / "Zones" / "Work" / "Mine.md").write_text("mine\n")
        self.git(self.root / "Zones" / "Work", "add", "Mine.md")
        self.before = self.base / "before"
        shutil.copytree(self.root, self.before, symlinks=True)

    def stopped(self, at):
        shutil.rmtree(self.root)
        shutil.copytree(self.before, self.root, symlinks=True)
        r = subprocess.run([sys.executable, "-c", STOPPED, str(REPO), at, str(self.root), "--apply"], capture_output=True, text=True, env=self.env,
                           cwd=str(self.base))
        self.assertIn(r.returncode, (0, 9), r.stdout + r.stderr)
        return r.returncode == 9

    def dirty(self):
        return {repo: self.git(self.root / repo, "status", "--porcelain").splitlines() for repo in REPOS}

    def finish(self, *also):
        r = subprocess.run([sys.executable, str(INSTALL), "--update", str(self.root), "--apply", "--json"], capture_output=True, text=True,
                           env=self.env, stdin=subprocess.DEVNULL)
        self.assertEqual(0, r.returncode, r.stdout + r.stderr)
        left = self.dirty()
        self.assertEqual({".": list(also), "Zones/Work": ["A  Mine.md"], "Zones/Personal": [], "Wikis": []}, left)
        self.assertIn("mine.tmp", (self.root / IGNORE).read_text())
        self.assertEqual("mine\n", (self.root / "Zones" / "Work" / "Mine.md").read_text())

    def test_wherever_it_stops_the_next_one_commits_what_it_wrote(self):
        steps = 0
        for kind in ("write", "commit", "committed"):
            for n in range(1, 30):
                with self.subTest(stop="%s %d" % (kind, n)):
                    if not self.stopped("%s %d" % (kind, n)):
                        break
                    steps += 1
                    self.finish()
            else:
                self.fail("the update never came to its end")
        self.assertGreaterEqual(steps, 10)

    def test_a_file_you_changed_is_not_committed_for_you(self):
        self.assertTrue(self.stopped("commit 1"))
        (self.root / TOOL).write_text("# my own\n")
        r = subprocess.run([sys.executable, str(INSTALL), "--update", str(self.root), "--apply", "--json"], capture_output=True, text=True,
                           env=self.env, stdin=subprocess.DEVNULL)
        self.assertEqual("# my own\n", (self.root / TOOL).read_text())
        self.assertNotIn("# my own", self.git(self.root, "show", "HEAD:" + TOOL), r.stdout)
        self.assertNotIn("# my own", self.git(self.root, "show", ":" + TOOL))

    def test_something_else_staged_for_a_file_stays_staged(self):
        """The file on disk is as Garrick ships it, and the index holds your version: an `add` would write over it."""
        shipped = update.plan(self.root)["files"][TOOL][0]
        (self.root / TOOL).write_text("# staged by me\n")
        self.git(self.root, "add", TOOL)
        (self.root / TOOL).write_bytes(shipped)
        subprocess.run([sys.executable, str(INSTALL), "--update", str(self.root), "--apply"], capture_output=True, env=self.env,
                       stdin=subprocess.DEVNULL)
        self.assertEqual("# staged by me", self.git(self.root, "show", ":" + TOOL))

    def test_git_is_asked_once_for_each_repository(self):
        """0.119.0 asked once more for each file it found."""
        shipped = update.plan(self.root)["files"]
        several = [TOOL, NEW, "System/tools/check.py", "System/tools/garrick_lib.py"]
        for path in several:
            (self.root / path).write_bytes(shipped[path][0])
            self.git(self.root, "rm", "-q", "--cached", "--ignore-unmatch", path)
        self.git(self.root, "commit", "-q", "--no-verify", "-m", "out of git")
        asked = []
        real = update.subprocess.run

        def run(cmd, *args, **kwargs):
            if "status" in cmd:
                asked.append(cmd[2])
            return real(cmd, *args, **kwargs)
        with mock.patch.object(update.subprocess, "run", run):
            found = update.all_half_written(self.root, shipped)
        self.assertTrue(set(several) <= found, found)
        self.assertEqual(len(asked), len(set(asked)), asked)


class Open(Stopped):
    """A repository with a merge or the like in progress is left alone, and what you did to a shipped file without changing it is too
    (0.120.0, U2). The state of an update that stopped before its commit is made by taking the last commit back, staged."""

    test_wherever_it_stops_the_next_one_commits_what_it_wrote = test_a_file_you_changed_is_not_committed_for_you = None
    test_something_else_staged_for_a_file_stays_staged = test_git_is_asked_once_for_each_repository = None

    MARKS = (("MERGE_HEAD", "a merge"), ("CHERRY_PICK_HEAD", "a cherry-pick"), ("REVERT_HEAD", "a revert"),
             ("rebase-merge/", "a rebase"), ("rebase-apply/", "a rebase"))

    def run_update(self, *args):
        return subprocess.run([sys.executable, str(INSTALL), "--update", str(self.root), *args], capture_output=True, text=True,
                              env=self.env, stdin=subprocess.DEVNULL)

    def mark(self, name, repo="."):
        at = self.root / repo / self.git(self.root / repo, "rev-parse", "--git-path", name.rstrip("/")).strip()
        if name.endswith("/"):
            at.mkdir()
        else:
            at.write_text(self.git(self.root / repo, "rev-parse", "HEAD"))
        return at

    def index(self):
        return {repo: self.git(self.root / repo, "ls-files", "-s") for repo in REPOS}

    def updated(self):
        r = self.run_update("--apply")
        self.assertEqual(0, r.returncode, r.stdout + r.stderr)

    def test_an_open_merge_keeps_its_index(self):
        self.updated()
        for repo in (".", "Zones/Work"):
            self.git(self.root / repo, "reset", "-q", "--soft", "HEAD~1")
        shutil.copytree(self.root, self.base / "merged", symlinks=True)
        for name, said in self.MARKS:
            with self.subTest(name):
                shutil.rmtree(self.root)
                shutil.copytree(self.base / "merged", self.root, symlinks=True)
                for repo in (".", "Zones/Work"):
                    self.mark(name, repo)
                was = self.index(), self.dirty()
                r = self.run_update("--apply")
                self.assertEqual(0, r.returncode, r.stdout + r.stderr)
                self.assertEqual(was, (self.index(), self.dirty()))

    def test_files_to_write_where_a_merge_is_open_are_left_and_said(self):
        for name, said in self.MARKS:
            with self.subTest(name):
                shutil.rmtree(self.root)
                shutil.copytree(self.before, self.root, symlinks=True)
                self.mark(name)
                was = self.index()["."], self.dirty()["."], (self.root / TOOL).read_bytes()
                r = self.run_update("--apply")
                self.assertEqual(1, r.returncode, r.stdout + r.stderr)
                self.assertIn("The update did not finish.", r.stdout)
                self.assertIn("%s is open there and must be finished first" % said, r.stdout)
                self.assertNotIn("the change was refused", r.stdout)
                self.assertEqual(was, (self.index()["."], self.dirty()["."], (self.root / TOOL).read_bytes()))

    def test_a_mode_you_changed_and_a_file_you_took_out_of_git_are_left(self):
        self.updated()
        stamp = "System/garrick-version.json"
        for what in ("chmod", "rm --cached", "chmod of the stamp"):
            with self.subTest(what):
                path = self.root / (stamp if "stamp" in what else TOOL)
                mode = path.stat().st_mode
                if what == "rm --cached":
                    self.git(self.root, "rm", "-q", "--cached", TOOL)
                else:
                    path.chmod(mode ^ 0o111)
                was = self.dirty(), self.index(), path.stat().st_mode
                for _ in range(2):
                    r = self.run_update("--apply")
                    self.assertEqual(0, r.returncode, r.stdout + r.stderr)
                    self.assertNotIn("did not finish", r.stdout)
                    self.assertEqual(was, (self.dirty(), self.index(), path.stat().st_mode))
                path.chmod(mode)
                self.git(self.root, "add", "--", stamp, TOOL)

    def test_a_commit_refused_after_a_stop_says_the_files_are_not_saved(self):
        self.assertTrue(self.stopped("commit 1"))
        dry = self.run_update()
        self.assertIn("Written by an update that stopped", dry.stdout)
        hook = self.root / ".git" / "hooks" / "pre-commit"
        hook.write_text("#!/bin/sh\nexit 1\n")
        hook.chmod(0o755)
        r = self.run_update("--apply")
        self.assertEqual(1, r.returncode, r.stdout + r.stderr)
        self.assertIn("the new release but", r.stdout)
        self.assertIn("not saved in git", r.stdout)
        self.assertEqual([], [line for line in r.stdout.splitlines() if line.startswith("Skipped") and "put back" in line])
        self.assertNotIn("were not updated", r.stdout)


if __name__ == "__main__":
    import unittest
    unittest.main()
