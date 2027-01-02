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


if __name__ == "__main__":
    import unittest
    unittest.main()
