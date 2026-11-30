"""The obsidian:// links already written in a user's notes (#747): check.py warns about each line of a live note that
writes one, and reads none of the record, what was put away, or what a project received and finished.

    python3 -m unittest tests/test_obsidian_links.py
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True

from fixtures import GIT_ENV, HAVE_GIT, build_workspace, git, meeting_page, write  # noqa: E402

import check  # noqa: E402  (fixtures puts the tools folder on sys.path)



KICKOFF = "obsidian://open?vault=Wikis&file=Meetings%2Fwiki%2Fsources%2F260310-acme-kickoff"
BIRCH = "obsidian://open?vault=Wikis&file=Meetings%2Fwiki%2Fsources%2F260312-birch-kickoff"       # a Personal page: across a wall
GONE = "obsidian://open?vault=Wikis&file=Meetings%2Fwiki%2Fsources%2F991231-nothing-here"
HUB = "obsidian://open?vault=Work&file=Acme%20Review%2FAcme%20Review"


class Links(unittest.TestCase):
    def setUp(self):
        if not HAVE_GIT:
            self.skipTest("git is not installed")
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        env = {k: v for k, v in GIT_ENV.items() if k.startswith("GIT_")}
        env.pop("GIT_DIR", None)
        patch = mock.patch.dict(os.environ, env)
        patch.start()
        self.addCleanup(patch.stop)
        os.environ.pop("GARRICK_HEADLESS", None)
        self.root = Path(self._tmp.name).resolve() / "Workspace"
        build_workspace(self.root)
        self.work = self.root / "Zones" / "Work"
        self.wikis = self.root / "Wikis"
        self.acme = self.work / "Acme Review"
        far = self.wikis / "Meetings" / "wiki" / "sources" / "260312-birch-kickoff.md"
        far.write_text(far.read_text().replace("zone: Work", "zone: Personal"))
        # A link in a hub, a thread note, a working note and a Todo list; one that leads nowhere; one across a wall.
        self.hub = self.acme / "Acme Review.md"
        self.hub.write_text(self.hub.read_text() + "\nKick-off: [the call](%s) and again.\n" % KICKOFF)
        self.thread = self.acme / "Threads" / "Pricing" / "Pricing.md"
        self.thread.write_text(self.thread.read_text() + "\nBack to [the hub](%s).\n" % HUB)
        self.todo = self.work / "Todo.md"
        self.todo.write_text(self.todo.read_text().replace("## Inbox\n", "## Inbox\n\n- [ ] Chase Dana · [Acme kick-off](%s)\n" % KICKOFF))
        self.notes = self.acme / "Notes.md"
        write(self.notes, "Two on one line: [a](%s) [gone](%s)\nBare: <%s>\nHeading: [h](%s%%23Decisions)\n"
              "Code: `%s` and\n```\n%s\n```\n" % (KICKOFF, GONE, KICKOFF, KICKOFF, KICKOFF, KICKOFF))
        self.across = self.acme / "Across.md"                 # a page of another walled zone: nothing writes a link to it
        write(self.across, "Across: [birch](%s)\n" % BIRCH)
        self.page = self.wikis / "Meetings" / "wiki" / "index.md"
        self.page.write_text(self.page.read_text() + "\n[first](%s)\n" % KICKOFF)
        # What is never rewritten: the record, what was put away, what a project received and finished.
        self.held = [
            self.wikis / "Meetings" / "raw" / "260310-old-notes.md",
            self.acme / "archive" / "Old note.md",
            self.acme / "Sources" / "Mail.md",
            self.acme / "Deliverables" / "260301 - Pricing memo.md",
        ]
        for f in self.held:
            write(f, "# Kept\n\nOpen [it](%s) or <%s>.\n" % (KICKOFF, KICKOFF))
        for repo in (self.work, self.wikis):
            if (repo / ".git").is_dir() and not (repo / ".git" / "HEAD").exists():
                subprocess.run(["rm", "-r", str(repo / ".git")], check=True)
            git(repo, "init", "-q")
            git(repo, "add", "-A")
            git(repo, "-c", "core.hooksPath=" + os.devnull, "commit", "-q", "-m", "start")
        self.before = {f: f.read_bytes() for f in self.held}

    def findings(self):
        return [f for f in check.run_checks(self.root) if f.check == "links" and "obsidian://" in f.message]

    def rel(self, path):
        return path.relative_to(self.root).as_posix()

    def assertHeldUntouched(self):
        self.assertEqual(self.before, {f: f.read_bytes() for f in self.held})


class TestWarning(Links):
    def test_check_names_each_line_of_a_live_note(self):
        found = {f.path for f in self.findings()}
        want = {
            self.rel(self.hub) + ":" + str(self.hub.read_text().splitlines().index(next(l for l in self.hub.read_text().splitlines() if "Kick-off:" in l)) + 1),
            self.rel(self.thread) + ":" + str(len(self.thread.read_text().splitlines())),
            self.rel(self.todo) + ":" + str(1 + [l for l in self.todo.read_text().splitlines()].index(next(l for l in self.todo.read_text().splitlines() if "Chase Dana" in l))),
            self.rel(self.notes) + ":1", self.rel(self.notes) + ":2", self.rel(self.notes) + ":3", self.rel(self.across) + ":1",
            self.rel(self.page) + ":" + str(len(self.page.read_text().splitlines())),
        }
        self.assertEqual(want, found)

    def test_a_warning_never_an_error_and_it_says_the_line(self):
        for f in self.findings():
            self.assertEqual("warning", f.severity)
            self.assertRegex(f.message, r"^line \d+ writes an obsidian:// link")
            self.assertTrue(f.path.endswith(":" + f.message.split()[1]), f.path)

    def test_the_record_what_was_put_away_and_received_files_are_not_read(self):
        found = {f.path.split(":")[0] for f in self.findings()}
        for held in self.held:
            self.assertNotIn(self.rel(held), found)

    def test_a_code_span_and_a_code_block_are_text(self):
        lines = {int(f.path.rsplit(":", 1)[1]) for f in self.findings() if f.path.startswith(self.rel(self.notes))}
        self.assertNotIn(4, lines)
        self.assertNotIn(6, lines)

    def test_no_link_no_finding(self):
        for f in (self.hub, self.thread, self.todo, self.notes, self.page, self.across):
            f.write_text(f.read_text().replace("obsidian://", "https://acme.example/"))
        self.assertEqual([], self.findings())


class TestWallsStandWhereTheyDid(unittest.TestCase):
    def test_check_py_is_a_new_check_and_no_wall_rule(self):
        names = [f.__name__ for f in check.ALL_CHECKS]
        self.assertIn("check_obsidian_links", names)
        self.assertLess(names.index("check_links"), names.index("check_obsidian_links"))


if __name__ == "__main__":
    unittest.main()
