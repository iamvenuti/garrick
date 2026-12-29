"""A Garrick checkout kept inside a workspace, committing its own files.

The checkout's shipped tree holds the originals of the files every side reads,
so a template or a line of the rules it adds may carry wording the workspace's
own notes already use, and the commit must go through. Everything else it
holds is ordinary project text, and a quotation of real material into one is
refused as before.

Invented parties only: Acme Corp (`acme`), which keeps the checkout, and
Birch & Co (`birch`) on the far side of the wall, as in fixtures.py.
"""

from __future__ import annotations

import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fixtures import HAVE_GIT, build_workspace, commit_all, git, thread_note, write

import check  # noqa: E402  (fixtures puts the tools folder on sys.path)

os.environ.setdefault("GARRICK_INSTALL_APP", "off")   # no run from here builds the app (test_install_app.py)

# The explanation a shipped ledger template carries, written in each project
# before it was shipped: common wording, on both sides of every wall.
LEDGER = ("A row stays here once it is written, so the ledger is the record of what left the building. "
          "Mark a copy that no longer counts rather than striking the row out.")

# New wording for the rules, of the same shape: a shipped line whose words a
# project's notes already use.
RULE = ("Note where the work stands and what the next move is, so a thread can be taken up cold "
        "by whoever opens it next.")

# Wording only Birch's side ever saw. A finding may never repeat it.
BRIEF = ("The partners have agreed to fund the Harlow depot from the spring and to hold the southern "
         "lanes until the freight tender closes")
BRIEF_WORDS = ("harlow", "depot", "tender")

# The checker runs git as the user would; these keep the user's own config out.
NO_USER_GIT = {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}


def build_checkout(top: Path) -> Path:
    """A Garrick checkout: the installer, the VERSION file it stamps into a
    workspace, the tree it copies, and the rest of the source beside them."""
    write(top / "VERSION", "# Which Garrick this is.\ncommit: 0000000\ndate: 2026-03-01\n")
    write(top / "install.py", "# The installer.\n")
    write(top / "update.py", "# The updater.\n")
    write(top / "README.md", "# Garrick\n\nA workspace for an assistant.\n")
    write(top / "CHANGELOG.md", "# Changelog\n\n## [Unreleased]\n")
    write(top / "docs" / "principles.md", "# Principles\n\nWhat the check promises.\n")
    write(top / "tests" / "test_walls.py", "# The suite.\n")
    write(top / "template" / "AGENTS.md", "# Workspace\n")
    write(top / "template" / "System" / "rules.md", "# Rules\n\n## Threads\n\nOne resume point each.\n")
    write(top / "template" / "System" / "templates" / "thread.md", "# A thread\n\n## State of play\n")
    write(top / "template" / "System" / "skills" / "threads" / "SKILL.md", "# Threads\n")
    return top


@unittest.skipUnless(HAVE_GIT, "git is not installed")
class CheckoutCase(unittest.TestCase):
    """Acme keeps a Garrick checkout in its project; Birch's own files, on the
    far side of the wall, already hold the wording the checkout ships."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name).resolve() / "Workspace"
        build_workspace(self.root)
        self.work = self.root / "Zones" / "Work"
        self.acme = self.work / "Acme Review"
        self.birch = self.work / "Birch Entry"
        self.meetings = self.root / "Wikis" / "Meetings"
        # Birch's ledger and its notes: the wording the shipped files repeat,
        # and wording that is Birch's alone.
        write(self.birch / "Deliverables" / "published.md", "# Published\n\n" + LEDGER + "\n")
        write(self.birch / "Threads" / "Market Sizing" / "Market Sizing.md",
              thread_note("Birch Entry", "Market Sizing", "birch", RULE + "\n\n" + BRIEF + "."))
        self.checkout = build_checkout(self.acme / "Repo")
        env = mock.patch.dict(os.environ, NO_USER_GIT)
        env.start()
        self.addCleanup(env.stop)
        git(self.checkout, "init", "-q")
        commit_all(self.checkout, "Garrick")

    def tearDown(self):
        check._committing(None)
        self._tmp.cleanup()

    def staged(self):
        """What the commit hook would say about what the checkout has staged."""
        git(self.checkout, "add", "-A")
        return check.run_checks(self.root, staged=self.checkout)

    def refused(self):
        found = self.staged()
        for f in found:
            for word in BRIEF_WORDS:
                self.assertNotIn(word, f.message.lower(), f.message)
                self.assertNotIn(word, f.ear.lower(), f.ear)
        return [(f.severity, f.path) for f in found]

    def allowed(self):
        return [(f.severity, f.path, f.message) for f in self.staged()]


class TestShippedFilesCommit(CheckoutCase):
    """The false positive: a shipped file may carry wording already in use."""

    def test_a_new_template_whose_wording_is_already_used(self):
        write(self.checkout / "template" / "System" / "templates" / "published.md", "# Published\n\n" + LEDGER + "\n")
        self.assertEqual([], self.allowed())

    def test_a_line_added_to_the_shipped_rules(self):
        rules = self.checkout / "template" / "System" / "rules.md"
        rules.write_text(rules.read_text(encoding="utf-8") + "\n" + RULE + "\n", encoding="utf-8")
        self.assertEqual([], self.allowed())

    def test_the_shipped_changelog(self):
        log = self.checkout / "CHANGELOG.md"
        log.write_text(log.read_text(encoding="utf-8") + "\n### Fixed\n\n- " + RULE + "\n", encoding="utf-8")
        self.assertEqual([], self.allowed())

    def test_a_shipped_skill(self):
        write(self.checkout / "template" / "System" / "skills" / "threads" / "SKILL.md", "# Threads\n\n" + RULE + "\n")
        self.assertEqual([], self.allowed())


class TestTheRestOfTheCheckoutIsChecked(CheckoutCase):
    """The true positive: only what a checkout ships is shared wording."""

class TestWhatCountsAsACheckout(CheckoutCase):
    """What is found, and what of it is shared."""

    def shared(self):
        ws = check.discover(self.root)
        return {p.relative_to(self.checkout).as_posix() for p in check.shared_files(ws)
                if self.checkout in p.parents}

    def test_a_checkout_is_found_at_its_top(self):
        ws = check.discover(self.root)
        self.assertEqual([self.checkout], check.checkouts(ws))

    def test_a_worktree_of_one_is_a_checkout_too(self):
        other = build_checkout(self.acme / ".worktrees" / "a-branch")
        ws = check.discover(self.root)
        self.assertEqual(sorted([self.checkout, other]), sorted(check.checkouts(ws)))

class TestAnUnpackedCheckoutIsNotAnUnfinishedInstall(unittest.TestCase):
    """A checkout unpacked from a release ZIP has no `.git`, and is left out
    of the check as a clone is. The templates it ships hold placeholders by
    design and are no sign of an install left unfinished; an ordinary file of
    the project holding one still is."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name).resolve() / "Workspace"
        build_workspace(self.root)
        self.acme = self.root / "Zones" / "Work" / "Acme Review"
        self.checkout = build_checkout(self.acme / "garrick")
        templates = self.checkout / "template" / "System" / "templates"
        write(templates / "zone" / "AGENTS.md", "# {{ZONE}} zone\n")
        write(templates / "zone" / "Todo.md", "# {{ZONE}}: open actions\n")
        write(templates / "project" / "{{PROJECT}}.md", "---\nparty: {{PARTY}}\ncreated: {{DATE}}\n---\n")
        write(templates / "thread" / "{{THREAD}}.md", "# {{THREAD}}\n\nPart of [[{{PROJECT}}]].\n")
        write(self.checkout / "release-hashes.json",
              '{"v0.1.0": {"files": {"System/templates/project/{{PROJECT}}.md": "0"}}}\n')
        self.assertFalse((self.checkout / ".git").exists())

    def unfinished(self):
        return sorted(f.path for f in check.run_checks(self.root) if f.check == "placeholders")

    def test_the_templates_it_ships_are_templates(self):
        self.assertEqual([], self.unfinished())

    def test_an_ordinary_project_file_is_still_unfinished(self):
        write(self.acme / "Sources" / "brief.md", "# Brief for {{PARTY}}\n")
        self.assertEqual(["Zones/Work/Acme Review/Sources/brief.md"], self.unfinished())

    def test_nothing_else_in_the_checkout_is_read_either(self):
        """A mark in its docs, or in its tree outside `System/templates/`, is
        Garrick's to fix, not the install's (#148)."""
        write(self.checkout / "docs" / "zones.md", "# Zones\n\nThe {{ZONE}} zone.\n")
        write(self.checkout / "template" / "System" / "rules.md", "# Rules for {{ZONE}}\n")
        self.assertEqual([], self.unfinished())

    def test_a_folder_that_is_not_a_checkout_is_not_excused_by_its_name(self):
        """The same tree with no installer beside it is somebody's folder
        called `template`, and what it holds is checked as theirs."""
        (self.checkout / "install.py").unlink()
        self.assertEqual(["Zones/Work/Acme Review/garrick/release-hashes.json",
                          "Zones/Work/Acme Review/garrick/template/System/templates/project/{{PROJECT}}.md",
                          "Zones/Work/Acme Review/garrick/template/System/templates/thread/{{THREAD}}.md",
                          "Zones/Work/Acme Review/garrick/template/System/templates/zone/AGENTS.md",
                          "Zones/Work/Acme Review/garrick/template/System/templates/zone/Todo.md"],
                         self.unfinished())


if __name__ == "__main__":
    unittest.main()


# A sentence of Garrick's own docs: the checkout holds it, and a note on the
# far side of the wall may well repeat it.
DOCS = ("Every thread keeps one resume point, which is read before anything else "
        "in the thread is opened.")


class UnpackedCase(unittest.TestCase):
    """Acme keeps a checkout unpacked from a release ZIP, with no `.git`;
    Birch & Co, walled from Acme, is named in its docs."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name).resolve() / "Workspace"
        build_workspace(self.root)
        self.work = self.root / "Zones" / "Work"
        self.acme = self.work / "Acme Review"
        self.birch = self.work / "Birch Entry"
        self.checkout = build_checkout(self.acme / "garrick")
        # A name across the wall, a cloud folder's full path, a placeholder and
        # a sentence of the docs, each in the places Garrick's own source has them.
        write(self.checkout / "docs" / "walls.md", "# Walls\n\nAcme Corp and Birch & Co are walled apart.\n")
        write(self.checkout / "docs" / "threads.md", "# Threads\n\n" + DOCS + "\n")
        write(self.checkout / "examples" / "demo" / "content" / "birch.md", "# Birch\n\nA call with Theo Marsh.\n")
        write(self.checkout / "template" / "System" / "rules.md",
              "# Rules\n\nNever write ~/Library/CloudStorage/OneDrive-Acme/Shared into a note.\n")
        write(self.checkout / "template" / "System" / "templates" / "thread" / "{{THREAD}}.md", "# {{THREAD}}\n")
        write(self.checkout / "docs" / "zones.md", "# Zones\n\nThe {{ZONE}} zone.\n")
        self.assertFalse((self.checkout / ".git").exists())
        self.inside = "Zones/Work/Acme Review/garrick/"

    def tearDown(self):
        check._committing(None)

    def found(self):
        return sorted((f.check, f.path.split(":")[0]) for f in check.run_checks(self.root)
                      if f.check in ("links", "walls", "placeholders"))



class TestAnUnpackedCheckoutIsNotProjectNotes(UnpackedCase):
    """#148: a checkout unpacked from a release ZIP was read file by file as
    the notes of the project that keeps it. Its docs name parties and quote
    the paths they warn against, so the checks that read a project's notes
    reported Garrick's own pages. It is left out as a clone is, and a file of
    the project beside it is checked as before."""

    def test_it_is_found_as_a_checkout(self):
        self.assertEqual([self.checkout], check.checkouts(check.discover(self.root)))

    def test_its_own_files_raise_no_finding(self):
        self.assertEqual([], [f for f in self.found() if f[1].startswith(self.inside)])

    @unittest.skipUnless(HAVE_GIT, "git is not installed")
    def test_a_clone_reads_the_same(self):
        unpacked = self.found()
        env = mock.patch.dict(os.environ, NO_USER_GIT)
        env.start()
        self.addCleanup(env.stop)
        git(self.checkout, "init", "-q")
        commit_all(self.checkout, "Garrick")
        self.assertEqual(unpacked, self.found())


@unittest.skipUnless(HAVE_GIT, "git is not installed")
class TestAnUnpackedCheckoutAndTheCommitHook(UnpackedCase):
    """The commit hook reads every project's files for the wording a staged
    note might repeat. An unpacked checkout's docs were among them, filed
    under the party of the project that keeps it, so a note across the wall
    repeating a sentence of Garrick's docs was refused as a quotation."""

    def setUp(self):
        super().setUp()
        env = mock.patch.dict(os.environ, NO_USER_GIT)
        env.start()
        self.addCleanup(env.stop)
        shutil.rmtree(self.work / ".git")
        git(self.work, "init", "-q")
        git(self.work, "add", "-A")
        git(self.work, "reset", "-q", "--", "Acme Review/garrick")  # unpacked, never committed
        git(self.work, "-c", "commit.gpgsign=false", "-c", "core.hooksPath=" + os.devnull,
            "commit", "-q", "-m", "start")

    def staged(self, *names):
        git(self.work, "add", "--", *names)
        return [(f.severity, f.path) for f in check.run_checks(self.root, staged=self.work)]

    def test_a_note_across_the_wall_may_repeat_its_docs(self):
        write(self.birch / "Threads" / "Market Sizing" / "Method.md", "# Method\n\n" + DOCS + "\n")
        self.assertEqual([], self.staged("Birch Entry/Threads/Market Sizing/Method.md"))
