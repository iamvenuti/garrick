"""The obsidian:// links already written in a user's notes (#747): check.py warns about each line of a live note that
writes one; nurture rewrites each that leads to exactly one file as a relative Markdown link, on one yes, and leaves
the rest, the record and what was put away as they are.

    python3 -m unittest tests/test_obsidian_links.py
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
import urllib.parse

from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True

from fixtures import GIT_ENV, HAVE_GIT, build_workspace, git, meeting_page, project_hub, write  # noqa: E402

import check  # noqa: E402  (fixtures puts the tools folder on sys.path)
import garrick_lib  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
TOOLS = REPO / "template" / "System" / "tools"


def load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


nurture = load("garrick_nurture_links", TOOLS / "nurture.py")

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
        self.page = self.wikis / "Meetings" / "wiki" / "sources" / "260310-acme-kickoff.md"       # a page of zone Work, linking to itself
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

    def run_tool(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = nurture.main(list(args) + ["--root", str(self.root), "--json", "--today", "2026-10-17"])
        return code, json.loads(out.getvalue())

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
            self.assertRegex(f.message, r"^line \d+ writes an `obsidian://` link")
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


OLD_FORM = "line %d writes an obsidian:// link, which opens Obsidian whatever app you chose; write a link to the file instead"
NEW_FORM = "line %d writes an `obsidian://` link, which opens Obsidian whatever app you chose; write a link to the file instead"


class TestItsOwnMessage(Links):
    """A note that keeps a check's output, such as a saved health report, quotes its findings (#937). A check that searches
    notes for text gives no finding on its own message written into a live note."""

    def report(self, messages, folder="Notes"):
        path = self.acme / folder / "Health report.md"
        write(path, "---\nparent: \"[[Acme Review]]\"\n---\n# Health report\n\n"
              + "".join("- warning links %s: %s\n" % (where, message) for where, message in messages))
        return path

    def on(self, path):
        return [f for f in check.run_checks(self.root) if f.path.split(":")[0] == self.rel(path)]

    def test_the_obsidian_warning_quoted_in_a_live_note_gives_no_finding(self):
        messages = [(f.path, f.message) for f in self.findings()]
        self.assertTrue(messages)
        self.assertEqual([], self.on(self.report(messages)))

    def test_the_same_note_with_the_old_form_gives_one_finding_a_line(self):
        """The control: the note is read, and a message in the form before 0.104.0 is flagged on each line that quotes it."""
        old = [(f.path, f.message.replace("`obsidian://`", "obsidian://")) for f in self.findings()]
        self.assertTrue(old)
        report = self.report(old)
        quoted = [n for n, line in enumerate(report.read_text().splitlines(), 1) if "obsidian://" in line]
        self.assertEqual(len(old), len(quoted))
        found = self.on(report)
        self.assertEqual(sorted("%s:%d" % (self.rel(report), n) for n in quoted), sorted(f.path for f in found))

    def test_the_message_holds_the_link_text_in_a_code_span(self):
        for f in self.findings():
            self.assertIn("`obsidian://`", f.message)
            self.assertNotIn("obsidian://", check.CODE_RE.sub("", f.message))

    def test_each_check_that_searches_notes_for_text_is_quiet_on_its_own_message(self):
        """The findings of the checks that read a note's words for what they write: the obsidian link, an unfilled
        placeholder, a cloud folder's full path, a missing or broken `parent:`. Quoted together in a live note."""
        write(self.root / "System" / "garrick-checks.json", json.dumps({"parent-links": ["Work"]}))
        write(self.acme / "Notes" / "Loose.md", "# Loose\n\n{{ZONE}} and ~/Library/CloudStorage/OneDrive-Acme/Shared/x.md\n")
        write(self.acme / "Notes" / "Stray.md", "---\nparent: \"[[Nowhere Thread]]\"\n---\n# Stray\n")
        messages = [(f.path, f.message) for f in check.run_checks(self.root) if f.check in ("links", "placeholders")]
        kinds = {m.split()[0] if not m.startswith("line ") else "line" for _, m in messages}
        self.assertTrue({"line", "unfilled", "writes", "no", "`parent:"} <= kinds, kinds)
        self.assertEqual([], self.on(self.report(messages)))


class TestNurtureReadsBothForms(Links):
    """A report saved before 0.104.0 says `obsidian://` bare; one after, in a code span. Nurture's rewrite takes either."""

    def test_the_rewrite_runs_on_a_finding_in_the_old_form_and_in_the_new(self):
        number = 1 + self.hub.read_text().splitlines().index(next(l for l in self.hub.read_text().splitlines() if "Kick-off:" in l))
        for form in (OLD_FORM, NEW_FORM):
            with self.subTest(form=form[:40]):
                item = nurture.Item("check", "links", self.rel(self.hub), form % number)
                self.assertTrue(nurture.claim_mechanical(nurture.Ctx(self.root), item))
                self.assertEqual({"op": "obsidian-link", "line": number, "links": 1}, item.fix)
                self.assertEqual(str(number), nurture.OBSIDIAN_LINE.match(item.message).group(1))


class TestNurture(Links):
    def test_links_says_what_it_found_and_changes_nothing(self):
        code, out = self.run_tool("links")
        self.assertEqual(0, code)
        self.assertEqual(8, out["found"])
        self.assertEqual(7, out["rewritable"])          # Across.md leads across a wall; `gone` shares a line with one that leads to a file
        self.assertEqual("", git(self.work, "status", "--porcelain").strip())
        self.assertEqual("", git(self.wikis, "status", "--porcelain").strip())

    def test_one_yes_rewrites_each_link_that_leads_to_a_file(self):
        code, out = self.run_tool("fix", "--yes")
        self.assertEqual(0, code)
        sources = "../../../Wikis/Meetings/wiki/sources/260310-acme-kickoff.md"
        self.assertIn("Kick-off: [the call](%s) and again." % sources, self.hub.read_text())
        self.assertNotIn("obsidian://", self.hub.read_text())
        self.assertIn("Back to [the hub](../../Acme%20Review.md).", self.thread.read_text())
        self.assertNotIn("obsidian://", self.thread.read_text())
        self.assertIn("· [Acme kick-off](../../Wikis/Meetings/wiki/sources/260310-acme-kickoff.md)", self.todo.read_text())
        self.assertNotIn("obsidian://", self.todo.read_text())
        self.assertIn("[first](260310-acme-kickoff.md)", self.page.read_text())
        self.assertHeldUntouched()
        # one commit per repository, of the files it changed
        self.assertEqual({"Zones/Work", "Wikis"}, {c["repo"] for c in out["commits"] if "obsidian" not in c["repo"]})
        self.assertEqual("", git(self.work, "status", "--porcelain").strip())

    def test_a_link_to_a_file_that_is_not_there_and_one_across_a_wall_stay_and_are_named(self):
        _, out = self.run_tool("fix", "--yes")
        text = self.notes.read_text()
        self.assertIn(GONE, text)
        self.assertIn("[a](../../../Wikis/Meetings/wiki/sources/260310-acme-kickoff.md)", text)     # beside the one that stays
        self.assertIn(BIRCH, self.across.read_text())
        left = {self.rel(self.notes) + ":1", self.rel(self.across) + ":1"}
        named = {i["path"] + ":" + i["message"].split()[1] for i in out["items"] if i["kind"] != "mechanical" and "obsidian://" in i["message"]}
        self.assertEqual({self.rel(self.across) + ":1"}, named)         # asked: no file leads there; the other line was fixed in part
        _, again = self.run_tool("links")
        self.assertEqual(2, again["found"])
        self.assertEqual(sorted(left), sorted(again["left"]))
        self.assertEqual(0, again["rewritable"])

    def test_an_address_that_also_holds_a_path_stays_and_its_wall_finding_too(self):
        """Obsidian opens `path`, whatever `file` says: a rewrite by `file` alone would hide where the link leads."""
        secret = self.root / "Zones" / "Personal" / "House" / "House.md"
        write(secret, "---\ntitle: House\ntype: project\n---\n\n# House\n")
        there = str(secret).replace(" ", "%20")
        both = ["%s&path=%s" % (KICKOFF, there), KICKOFF.replace("?", "?path=%s&" % there), "%s&Path=%s" % (KICKOFF, there), "%s&%%70ath=%s" % (KICKOFF, there),
                "%s&path=%s" % (KICKOFF, str(self.page))]
        two = self.acme / "Two.md"
        write(two, "".join("See [it](%s).\n" % u for u in both))
        git(self.work, "add", "-A")
        git(self.work, "-c", "core.hooksPath=" + os.devnull, "commit", "-q", "-m", "two")
        before = two.read_bytes()
        walls = lambda: sorted((f.path, f.message) for f in check.run_checks(self.root) if f.check == "walls" and "Two.md" in f.path)
        had = walls()
        self.assertTrue(had)
        _, out = self.run_tool("links", "--yes")
        self.assertEqual(before, two.read_bytes())
        self.assertEqual(had, walls())
        self.assertTrue({self.rel(two) + ":%d" % n for n in range(1, 6)} <= set(out["left"]), out["left"])

    def test_a_path_written_as_html_writes_it_or_after_the_heading_stays_too(self):
        secret = self.root / "Zones" / "Personal" / "House" / "House.md"
        write(secret, "---\ntitle: House\ntype: project\n---\n\n# House\n")
        there = str(secret).replace(" ", "%20")
        forms = ("&amp;path=", "&#38;path=", "#path=", "#a&amp;path=", "&amp;amp;path=")          # the last one no key names: the wall check reports it
        notes = [write(self.acme / ("Form %d.md" % n), "See [it](%s%s%s).\n" % (KICKOFF, form, there)) for n, form in enumerate(forms)]
        plain = write(self.acme / "Form plain.md", "See [it](%s).\n" % KICKOFF)
        git(self.work, "add", "-A")
        git(self.work, "-c", "core.hooksPath=" + os.devnull, "commit", "-q", "-m", "forms")
        walls = lambda: sorted((f.path, f.message) for f in check.run_checks(self.root) if f.check == "walls" and "Form " in f.path)
        had = walls()
        self.assertEqual(len(forms), len({p for p, _ in had}))
        self.run_tool("links", "--yes")
        for form, note in zip(forms, notes):
            with self.subTest(form=form):
                self.assertIn("obsidian://", note.read_text())
        self.assertEqual(had, walls())
        self.assertNotIn("obsidian://", plain.read_text())

    def test_the_bare_forms_and_a_heading_are_written_as_links_and_code_is_left(self):
        self.run_tool("fix", "--yes")
        lines = self.notes.read_text().splitlines()
        self.assertEqual("Bare: [260310-acme-kickoff](../../../Wikis/Meetings/wiki/sources/260310-acme-kickoff.md)", lines[1])
        self.assertEqual("Heading: [h](../../../Wikis/Meetings/wiki/sources/260310-acme-kickoff.md#Decisions)", lines[2])
        self.assertEqual("Code: `%s` and" % KICKOFF, lines[3])
        self.assertEqual(KICKOFF, lines[5])

    def test_the_record_and_what_was_put_away_are_byte_for_byte_the_same(self):
        self.run_tool("fix", "--yes")
        self.assertHeldUntouched()
        self.run_tool("links", "--yes")
        self.assertHeldUntouched()

    def test_the_nightly_run_with_nobody_watching_leaves_them(self):
        _, out = self.run_tool("nightly")
        self.assertIn("obsidian://", self.hub.read_text())
        self.assertIn("obsidian://", self.todo.read_text())
        self.assertFalse([i for i in out.get("fixed", []) if (i.get("fix") or {}).get("op") == "obsidian-link"])

    def test_with_nobody_watching_a_finding_is_reported_and_has_no_fix_to_offer(self):
        """The page's Fix button asks the tool as the nightly run does: a rewrite waits for a yes, so none is offered."""
        ctx = nurture.Ctx(self.root, headless=True)
        item = nurture.Item("check", "links", self.rel(self.hub), "line %d writes an obsidian:// link, which opens Obsidian"
                            % (1 + self.hub.read_text().splitlines().index(next(l for l in self.hub.read_text().splitlines() if "Kick-off:" in l))))
        self.assertFalse(nurture.claim_mechanical(ctx, item))
        self.assertIsNone(item.fix)
        code, out = self.run_tool("links", "--yes")                 # attended: the same item is a fix
        self.assertEqual(0, code)

    def test_links_with_a_yes_rewrites_the_same_and_only_these(self):
        self.thread.write_text(self.thread.read_text().replace("status: active", "status: paused"))     # another mechanical fix, not asked for
        git(self.work, "add", "-A")
        git(self.work, "-c", "core.hooksPath=" + os.devnull, "commit", "-q", "-m", "a status word")
        code, out = self.run_tool("links", "--yes")
        self.assertEqual(0, code)
        self.assertEqual(7, out["fixed"])
        self.assertNotIn("obsidian://", self.hub.read_text() + self.thread.read_text() + self.todo.read_text())
        self.assertIn("status: paused", self.thread.read_text())
        self.assertEqual(2, len(out["left"]))

    def test_a_file_with_changes_not_committed_is_held(self):
        self.hub.write_text(self.hub.read_text() + "\nHalf a sentence\n")
        _, out = self.run_tool("fix", "--yes")
        self.assertIn("obsidian://", self.hub.read_text())
        self.assertTrue([h for h in out["held"] if h["path"].endswith("Acme Review.md")])


class TestNothingIsWrittenThroughALink(Links):
    """X1 (0.88.0's review): a note that is a symbolic link, or sits in a folder that is one, is never rewritten, so no
    write reaches a file outside the workspace, in an archive, a record, or another zone."""

    def setUp(self):
        super().setUp()
        self.outside = self.root.parent / "Outside"
        self.outside.mkdir()
        self.line = "Out: [the call](%s)\n" % KICKOFF
        self.diary = self.root / "Zones" / "Personal" / "Diary"
        self.diary.mkdir(parents=True)
        self.targets = {
            "outside": self.outside / "Elsewhere.md",
            "archive": self.acme / "archive" / "Old note.md",
            "record": self.wikis / "Meetings" / "raw" / "260310-old-notes.md",
            "zone": self.diary / "Diary.md",
        }
        for name in ("outside", "zone"):
            write(self.targets[name], "# Kept\n\n" + self.line)
        self.snapshot = {f: f.read_bytes() for f in self.targets.values()}

    def commit(self):
        for repo in (self.work, self.wikis):
            git(repo, "add", "-A")
            if git(repo, "status", "--porcelain").strip():
                git(repo, "-c", "core.hooksPath=" + os.devnull, "commit", "-q", "-m", "links")

    def assertNothingElseChanged(self):
        self.assertEqual(self.snapshot, {f: f.read_bytes() for f in self.targets.values()})
        self.assertHeldUntouched()

    def test_a_note_that_is_a_link_to_a_file_outside_the_workspace_a_record_an_archive_or_another_zone_is_left(self):
        for name, target in self.targets.items():
            os.symlink(str(target), str(self.acme / ("Linked-%s.md" % name)))
        self.commit()
        _, out = self.run_tool("links", "--yes")
        self.assertNothingElseChanged()
        for name in self.targets:
            self.assertIn("Linked-%s.md:3" % name, " ".join(out["left"]))     # named, not hidden

    def test_a_note_in_a_folder_that_is_a_link_is_left(self):
        for name, target in self.targets.items():
            os.symlink(str(target.parent), str(self.acme / ("Dir-%s" % name)))
        self.commit()
        _, out = self.run_tool("links", "--yes")
        self.assertNothingElseChanged()

    def test_a_folder_that_is_a_link_in_the_zone_on_the_way_to_the_note_is_left(self):
        os.symlink(str(self.diary), str(self.work / "Elsewhere"))
        self.commit()
        _, out = self.run_tool("fix", "--yes")
        self.assertNothingElseChanged()

    def test_a_note_swapped_for_a_link_after_the_check_is_not_followed(self):
        """The write opens the file without following a link, and the folders on the way too."""
        outside = self.targets["outside"]
        real_rewrite = nurture.rewrite_obsidian
        calls = []

        def swap_then_rewrite(line, to):
            if "Kick-off:" in line and calls.append(1) is None and len(calls) == 2:      # the claim reads it once; the write is the second
                self.hub.unlink()
                os.symlink(str(outside), str(self.hub))
            return real_rewrite(line, to)
        with mock.patch.object(nurture, "rewrite_obsidian", swap_then_rewrite):
            _, out = self.run_tool("links", "--yes")
        self.assertEqual(self.snapshot[outside], outside.read_bytes())
        self.assertTrue(self.hub.is_symlink())
        self.assertTrue([h for h in out["held"] if h["path"].endswith("Acme Review.md")])

    def hard_link_case(self, name):
        """X1 of the 0.89.0 review: a hard link shares the file, so a write would change the other name too. Alone in
        its run, so no refused commit can roll the change back and hide it; and the write is never reached."""
        link = self.acme / ("Hard-%s.md" % name)
        os.link(str(self.targets[name]), str(link))
        self.commit()
        written = []
        real = nurture.write_nofollow
        with mock.patch.object(nurture, "write_nofollow", lambda root, path, expect, text: written.append(path) or real(root, path, expect, text)):
            _, out = self.run_tool("links", "--yes", "--scope", self.rel(link))
        self.assertNotIn(link, written)
        self.assertNothingElseChanged()
        for repo in (self.work, self.wikis):
            self.assertEqual("", git(repo, "status", "--porcelain").strip())
        self.assertIn("Hard-%s.md:3" % name, " ".join(out["left"]))

    def test_a_note_that_is_a_hard_link_to_a_file_outside_the_workspace_is_left(self):
        self.hard_link_case("outside")

    def test_a_note_that_is_a_hard_link_to_an_archive_copy_is_left(self):
        self.hard_link_case("archive")

    def test_a_note_that_is_a_hard_link_to_a_record_is_left(self):
        self.hard_link_case("record")

    def test_a_note_that_is_a_hard_link_to_a_note_of_another_zone_is_left(self):
        self.hard_link_case("zone")

    def test_a_note_that_is_a_hard_link_is_not_read_for_a_fix_either(self):
        os.link(str(self.targets["outside"]), str(self.acme / "Hard-read.md"))
        with self.assertRaises(nurture.Held):
            nurture.read_nofollow(self.root, self.acme / "Hard-read.md")
        with self.assertRaises(nurture.Held):
            nurture.write_nofollow(self.root, self.acme / "Hard-read.md", None, "x")
        self.assertEqual(self.snapshot[self.targets["outside"]], self.targets["outside"].read_bytes())

    def test_a_rollback_that_is_refused_is_named_and_never_called_nothing_half_done(self):
        """A hard link made to the note during the run, then a refused commit: the note cannot be put back through it."""
        other = self.acme / "Hard-after.md"

        def refuse(ctx, repo, paths):
            os.link(str(self.hub), str(other))
            return "the walls say no"
        with mock.patch.object(nurture, "walls_refusal", refuse):
            code, out = self.run_tool("links", "--yes", "--scope", self.rel(self.hub))
        self.assertNotIn("obsidian://", self.hub.read_text())                       # the rewrite stays: it was not put back
        self.assertTrue(out["refused"])
        self.assertEqual([self.rel(self.hub)], out["refused"][0]["stuck"])
        self.assertIn("could not be put back", out["refused"][0]["why"])
        self.assertEqual([self.rel(self.hub)], out["stuck"])
        self.assertIn("could not be put back", out["held"][0]["why"])
        said = nurture.digest_head(nurture.Ctx(self.root), {"fixed": [], "held": [], "commits": [], "refused": out["refused"]}, [])
        self.assertIn("could not be put back", said)
        self.assertNotIn("were put back", said)
        self.assertNotEqual(0, code)

    def test_a_note_that_is_a_plain_file_is_still_rewritten(self):
        _, out = self.run_tool("links", "--yes")
        self.assertNotIn("obsidian://", self.hub.read_text())
        self.assertGreaterEqual(out["fixed"], 1)


class TestNoRewriteAcrossAZone(Links):
    """L1 (0.88.0's review): a rewrite writes no path into one zone's project in a page or note of another zone, a
    Knowledge page or a page that names no zone, whether the zone is walled or open."""

    def setUp(self):
        super().setUp()
        ctx = self.root / "System" / "context.md"
        ctx.write_text(ctx.read_text().replace(
            "| Zone | Holds | Party | New parties |\n|---|---|---|---|\n| Work | Client work | | walled |\n| Personal | Everything else | | walled |",
            "| Zone | Holds | Walled |\n|---|---|---|\n| Work | Client work | yes |\n| Personal | Everything else | yes |\n| Projects | Own ventures | no |\n| Lab | Experiments | no |"))
        projects = self.root / "Zones" / "Projects"
        (projects / ".git").mkdir(parents=True)
        write(projects / "AGENTS.md", "# Projects zone\n")
        write(projects / "Todo.md", "# Projects: open actions\n\n## Inbox\n\n## Done\n")
        write(projects / "Cedar" / "Cedar.md", project_hub("Projects", "Cedar", ""))
        lab = self.root / "Zones" / "Lab"
        (lab / ".git").mkdir(parents=True)
        write(lab / "AGENTS.md", "# Lab zone\n")
        write(lab / "Todo.md", "# Lab: open actions\n\n## Inbox\n\n## Done\n")
        write(lab / "Maple" / "Maple.md", project_hub("Lab", "Maple", ""))
        self.lab_hub = "obsidian://open?vault=Lab&file=Maple%2FMaple"
        write(self.root / "Zones" / "Personal" / "Diary" / "Diary.md", project_hub("Personal", "Diary", ""))
        self.work_hub = HUB
        self.open_hub = "obsidian://open?vault=Projects&file=Cedar%2FCedar"
        self.walled_hub = "obsidian://open?vault=Personal&file=Diary%2FDiary"
        self.kn = "obsidian://open?vault=Wikis&file=Knowledge%2Fwiki%2Fconcepts%2Fresilience"
        sources = self.wikis / "Meetings" / "wiki" / "sources"
        self.pages = {}
        for name, zone in (("work", "Work"), ("personal", "Personal"), ("projects", "Projects"), ("none", None)):
            page = sources / ("261101-%s-call.md" % name)
            text = meeting_page(zone, None, "A call")
            write(page, text + "\nLinks: [work](%s) [open](%s) [walled](%s) [know](%s)\n" % (self.work_hub, self.open_hub, self.walled_hub, self.kn))
            self.pages[name] = page
        self.concept = self.wikis / "Knowledge" / "wiki" / "concepts" / "thing.md"
        write(self.concept, "# Thing\n\nLinks: [work](%s) [open](%s) [walled](%s) [know](%s)\n" % (self.work_hub, self.open_hub, self.walled_hub, self.kn))
        self.work_note = self.acme / "Cross.md"
        write(self.work_note, "Links: [work](%s) [know](%s)\n" % (self.work_hub, self.kn))
        self.open_note = self.root / "Zones" / "Projects" / "Cedar" / "Cross.md"
        write(self.open_note, "Links: [other open](%s) [open](%s)\n" % (self.lab_hub, self.open_hub))
        subprocess.run(["rm", "-r", str(projects / ".git")], check=True)
        git(projects, "init", "-q")
        for repo in (self.work, self.wikis, projects):
            git(repo, "add", "-A")
            git(repo, "-c", "core.hooksPath=" + os.devnull, "commit", "-q", "-m", "pages")

    def rewritten(self, page):
        text = page.read_text()
        return [name for name, uri in (("work", self.work_hub), ("open", self.open_hub), ("walled", self.walled_hub), ("know", self.kn)) if uri not in text]

    def run_fix(self):
        return self.run_tool("links", "--yes")

    def test_a_knowledge_page_keeps_every_link_into_a_zone(self):
        self.run_fix()
        self.assertEqual(["know"], self.rewritten(self.concept))

    def test_a_meetings_page_keeps_every_link_into_another_zone_walled_or_open(self):
        self.run_fix()
        self.assertEqual(["work", "know"], self.rewritten(self.pages["work"]))           # its own zone, and Knowledge
        self.assertEqual(["walled", "know"], self.rewritten(self.pages["personal"]))
        self.assertEqual(["open", "know"], self.rewritten(self.pages["projects"]))

    def test_a_meetings_page_with_no_zone_is_unfinished_and_keeps_every_link(self):
        self.run_fix()
        self.assertEqual([], self.rewritten(self.pages["none"]))

    def test_a_note_in_one_zone_keeps_every_link_into_another_whether_walled_or_open(self):
        self.run_fix()
        self.assertNotIn("obsidian://", self.work_note.read_text())          # its own zone's and Knowledge's: rewritten
        text = self.open_note.read_text()
        self.assertIn(self.lab_hub, text)                                   # another open zone: no wall, still another zone
        self.assertNotIn(self.open_hub, text)                               # its own zone's: rewritten

    def test_what_stays_is_named(self):
        _, out = self.run_fix()
        left = " ".join(out["left"])
        for page in (self.concept, self.pages["none"], self.open_note):
            self.assertIn(self.rel(page) + ":", left)


class TestEveryPageOfBothWikis(Links):
    """#944: an old link is read against the files on disk, for every page of both wikis, in the grade the page is in."""

    def setUp(self):
        super().setUp()
        (self.work / ".obsidian").mkdir(exist_ok=True)              # the zone and the wikis are vaults of their own, as #944 saw them
        (self.wikis / ".obsidian").mkdir(exist_ok=True)
        k, m = self.wikis / "Knowledge" / "wiki", self.wikis / "Meetings" / "wiki"
        fm = "---\ntitle: %s\ntype: %s\n---\n\n# %s\n\nText.\n"
        write(k / "concepts" / "wallets.md", fm % ("Wallets", "concept", "Wallets"))
        write(k / "sources" / "260101 - Freight report, 2nd.md", fm % ("Freight report", "report", "Freight report"))
        write(m / "entities" / "acme-corp.md", fm % ("Acme Corp", "entity", "Acme Corp"))
        write(m / "domains" / "customer.md", fm % ("Customers", "domain", "Customers"))
        write(m / "people" / "dana-whitlock.md", "---\ntitle: Dana Whitlock\ntype: person\nparty: acme\n---\n\n# Dana Whitlock\n")
        self.six = {
            "Meetings/wiki/sources/260310-acme-kickoff": m / "sources" / "260310-acme-kickoff.md",
            "Knowledge/wiki/concepts/wallets": k / "concepts" / "wallets.md",
            "Knowledge/wiki/sources/260101 - Freight report, 2nd.md": k / "sources" / "260101 - Freight report, 2nd.md",
            "Meetings/wiki/entities/acme-corp": m / "entities" / "acme-corp.md",
            "Meetings/wiki/domains/customer.md": m / "domains" / "customer.md",
            "Meetings/wiki/people/dana-whitlock": m / "people" / "dana-whitlock.md",
        }
        self.old = self.acme / "Old links.md"

    def put(self, *addresses):
        write(self.old, "".join("- [link %d](%s)\n" % (n, a) for n, a in enumerate(addresses)))
        for repo in (self.work, self.wikis):
            git(repo, "add", "-A")
            git(repo, "-c", "core.hooksPath=" + os.devnull, "commit", "-q", "--allow-empty", "-m", "links")

    def uri(self, file, vault="Wikis", quote=True):
        return "obsidian://open?vault=%s&file=%s" % (vault, urllib.parse.quote(file, safe="") if quote else file)

    def leads_to(self):
        """{line number: the file its link opens, or the old address}"""
        out = {}
        for n, line in enumerate(self.old.read_text(encoding="utf-8").splitlines()):
            dest = line.split("](", 1)[1][:-1]
            out[n] = dest if dest.startswith("obsidian:") else (self.old.parent / urllib.parse.unquote(dest.split("#")[0])).resolve()
        return out

    def test_six_kinds_of_page_get_a_link_that_opens_after_one_yes(self):
        self.put(*[self.uri(f) for f in self.six])
        code, out = self.run_tool("links", "--yes")
        self.assertEqual(0, code)
        self.assertEqual({n: f.resolve() for n, f in enumerate(self.six.values())}, self.leads_to())
        self.assertFalse([x for x in out["left"] if x.startswith(self.rel(self.old))])
        self.assertFalse([f for f in check.run_checks(self.root) if f.severity == "error" and self.rel(self.old) in f.path])

    def test_with_or_without_the_ending_encoded_or_not_and_from_a_wikis_own_vault(self):
        page = self.six["Knowledge/wiki/concepts/wallets"].resolve()
        forms = [self.uri("Knowledge/wiki/concepts/wallets", quote=False), self.uri("Knowledge/wiki/concepts/wallets.md", quote=False),
                 self.uri("Knowledge/wiki/concepts/wallets.md"), self.uri("wiki/concepts/wallets", vault="Knowledge"),
                 self.uri("Wikis/Knowledge/wiki/concepts/wallets", vault=self.root.name), self.uri("wallets"),
                 self.uri("Knowledge/wiki/concepts/wallets#Why"), "<%s>" % self.uri("Knowledge/wiki/concepts/wallets"), self.uri("knowledge/wiki/Concepts/Wallets")]
        self.put(*forms)
        self.run_tool("links", "--yes")
        self.assertEqual({n: page for n in range(len(forms))}, self.leads_to())
        self.assertIn("wallets.md#Why)", self.old.read_text())

    def test_a_name_with_spaces_in_angle_brackets(self):
        write(self.wikis / "Knowledge" / "wiki" / "concepts" / "data wallets.md", "# Data wallets\n")
        self.put("<%s>" % self.uri("Knowledge/wiki/concepts/data wallets", quote=False))
        self.run_tool("links", "--yes")
        self.assertIn("(../../../Wikis/Knowledge/wiki/concepts/data%20wallets.md)", self.old.read_text())

    def test_the_link_leads_to_the_grade_the_page_stands_in_now(self):
        for file in ("Knowledge/wiki/concepts/wallets", "Meetings/wiki/sources/260310-acme-kickoff"):
            here = self.six[file]
            wiki = here.parents[2]
            there = wiki / "dormant" / here.relative_to(wiki)
            there.parent.mkdir(parents=True, exist_ok=True)
            here.rename(there)
            self.six[file] = there
        self.put(self.uri("Knowledge/wiki/concepts/wallets"), self.uri("Meetings/wiki/sources/260310-acme-kickoff"),
                 self.uri("Knowledge/archive/wiki/concepts/wallets"))
        self.run_tool("links", "--yes")
        wallets, call = self.six["Knowledge/wiki/concepts/wallets"], self.six["Meetings/wiki/sources/260310-acme-kickoff"]
        self.assertEqual({0: wallets.resolve(), 1: call.resolve(), 2: wallets.resolve()}, self.leads_to())

    def test_what_stays_no_file_two_files_another_zone_no_zone_and_a_folder(self):
        m = self.wikis / "Meetings" / "wiki"
        write(m / "sources" / "260401-no-zone.md", meeting_page(None, None))
        write(m / "entities" / "birch.md", "---\ntitle: Birch\ntype: entity\nzone: Personal\n---\n\n# Birch\n")
        write(m / "entities" / "nowhere.md", "---\ntitle: N\ntype: entity\nzone: Nowhere\n---\n\n# N\n")
        write(m / "entities" / "a-call.md", meeting_page(None, None))
        write(self.wikis / "Knowledge" / "wiki" / "entities" / "acme-corp.md", "---\ntitle: A\ntype: entity\n---\n\n# A\n")
        write(self.wikis / "Knowledge" / "archive" / "wiki" / "concepts" / "wallets.md", "# An older one\n")
        stay = [self.uri(f) for f in ("Knowledge/wiki/concepts/gone", "acme-corp", "Knowledge/wiki/concepts/wallets",
                                      "Meetings/wiki/sources/260312-birch-kickoff", "Meetings/wiki/entities/birch",
                                      "Meetings/wiki/entities/nowhere", "Meetings/wiki/sources/260401-no-zone",
                                      "Meetings/wiki/entities/a-call", "Knowledge/wiki/concepts", "Knowledge/../Knowledge/wiki/concepts/gone")]
        self.put(*stay)
        before = self.old.read_bytes()
        _, out = self.run_tool("links", "--yes")
        self.assertEqual(before, self.old.read_bytes())
        left = [x for x in out["left"] if x.startswith(self.rel(self.old))]
        self.assertEqual(["%s:%d" % (self.rel(self.old), n + 1) for n in range(len(stay))], sorted(left, key=lambda x: int(x.rsplit(":", 1)[1])))
        self.assertNotIn("birch", json.dumps(out).lower())                 # the report names the note and the line, never the far page

    def test_a_knowledge_page_still_writes_no_path_into_a_meetings_page(self):
        k = self.six["Knowledge/wiki/concepts/wallets"]
        k.write_text(k.read_text() + "\n[who](%s)\n" % self.uri("Meetings/wiki/people/dana-whitlock"))
        self.put()
        self.run_tool("links", "--yes")
        self.assertIn("obsidian://open", k.read_text())


class TestTheFormsOfALink(unittest.TestCase):
    """C2, C3, X3, X4 (0.88.0's review): the text of a link is rewritten only where it stands as a plain link; a form
    that would turn into broken Markdown, or a line the name would split, stays as the user wrote it."""

    URI = "obsidian://open?vault=v&file=f"

    def rewrite(self, line, dest="X.md", ok=lambda uri: True):
        return nurture.rewrite_obsidian(line, lambda uri: dest if ok(uri) else None)

    def test_a_link_with_a_title_keeps_its_title(self):
        self.assertEqual(('[a](X.md "title")', 1), self.rewrite('[a](%s "title")' % self.URI))

    def test_a_link_in_angle_brackets_is_written_plain(self):
        self.assertEqual(("[a](X.md)", 1), self.rewrite("[a](<%s>)" % self.URI))

    def test_a_reference_definition_gets_the_destination_alone(self):
        self.assertEqual(("[1]: X.md", 1), self.rewrite("[1]: %s" % self.URI))
        self.assertEqual(('[1]: X.md "t"', 1), self.rewrite('[1]: <%s> "t"' % self.URI))

    def test_a_bare_address_keeps_the_punctuation_after_it(self):
        line = "Type %s, then go; or %s." % (self.URI, self.URI)
        self.assertEqual(("Type [X](X.md), then go; or [X](X.md).", 2), self.rewrite(line))
        only_the_bare = lambda uri: not uri[-1] in ",.;:!?"
        self.assertEqual(("Type [X](X.md), then", 1), self.rewrite("Type %s, then" % self.URI, ok=only_the_bare))

    def test_a_name_with_a_line_feed_or_another_control_character_is_never_written_into_a_label(self):
        for dest in ("Evil%0A-%20injected.md", "Tab%09x.md", "Bell%07.md", "Esc%1Bx.md"):
            self.assertEqual(("Open %s now" % self.URI, 0), self.rewrite("Open %s now" % self.URI, dest))

    def test_an_address_inside_other_markup_stays(self):
        for line in ('<a href="%s">call</a>' % self.URI, "<a href='%s'>call</a>" % self.URI, "[a](%s extra)" % self.URI):
            new, count = self.rewrite(line)
            self.assertEqual((line, 0), (new, count))

    def test_a_name_with_a_tag_or_an_entity_in_it_is_never_written_into_a_label(self):
        for dest in ("%3Cimg%20src%3Dx%3E.md", "a%3Eb.md", "Tom%20%26%20Jo.md"):
            self.assertEqual(("Open %s now" % self.URI, 0), self.rewrite("Open %s now" % self.URI, dest))
            self.assertEqual(("Open <%s> now" % self.URI, 0), self.rewrite("Open <%s> now" % self.URI, dest))

    def test_a_space_after_the_bracket_still_leaves_a_destination_alone(self):
        for line in ("[a]( %s extra)" % self.URI, "[a](  <%s" % self.URI):
            self.assertEqual((line, 0), self.rewrite(line))

    def test_an_address_after_an_unclosed_tag_on_its_line_stays(self):
        line = "<div data-x=1 %s>" % self.URI
        self.assertEqual((line, 0), self.rewrite(line))
        self.assertEqual(("<b>bold</b> [X](X.md)", 1), self.rewrite("<b>bold</b> %s" % self.URI))      # a closed tag is no tag
        self.assertEqual(("See [X](X.md)", 1), self.rewrite("See <%s>" % self.URI))

    def test_a_reference_definition_keeps_its_line_ending_and_trailing_spaces(self):
        self.assertEqual(("[1]: X.md   \r", 1), self.rewrite("[1]: %s   \r" % self.URI))
        self.assertEqual(('[1]: X.md "t" \r', 1), self.rewrite('[1]: %s "t" \r' % self.URI))
        self.assertEqual(("[1]: X.md\r", 1), self.rewrite("[1]: %s\r" % self.URI))

    def test_a_line_in_the_frontmatter_is_left(self):
        text = "---\nsource: %s\nzone: Work\n---\n\nBody %s\n" % (self.URI, self.URI)
        for n in (1, 2, 3, 4):
            self.assertIsNone(nurture.obsidian_line(text, n), n)
        self.assertEqual("Body %s" % self.URI, nurture.obsidian_line(text, 6))
        self.assertEqual("A %s" % self.URI, nurture.obsidian_line("---\nA %s\n" % self.URI, 2))      # a rule, not a block: no closing line

    def test_a_line_in_the_frontmatter_is_left_as_the_wall_reads_it(self):
        U = self.URI
        bom = "\ufeff---\nsource: %s\nzone: Work\n---\n\nBody %s\n" % (U, U)       # a leading byte order mark
        for n in (2, 3):
            self.assertIsNone(nurture.obsidian_line(bom, n), n)
        self.assertEqual("Body %s" % U, nurture.obsidian_line(bom, 6))
        dots = "---\nsource: %s\nzone: Work\n...\n\nBody %s\n" % (U, U)             # closed with ...
        for n in (2, 3, 4):
            self.assertIsNone(nurture.obsidian_line(dots, n), n)
        self.assertEqual("Body %s" % U, nurture.obsidian_line(dots, 6))
        scalar = "---\nnote: |\n  a %s\n  ---\n  b %s\nzone: Work\n---\n\nBody %s\n" % (U, U, U)   # an indented --- is no end
        for n in (2, 3, 4, 5, 6, 7):
            self.assertIsNone(nurture.obsidian_line(scalar, n), n)
        self.assertEqual("Body %s" % U, nurture.obsidian_line(scalar, 9))

    def test_a_lone_carriage_return_in_the_frontmatter_hides_nothing_from_the_rewrite(self):
        U = self.URI
        forms = {
            "after the opening": "---\rrecording: %s\nzone: Work\n---\n\nBody %s\n" % (U, U),
            "after the closing": "---\nrecording: %s\nzone: Work\n---\rBody %s\n" % (U, U),
            "before the closing": "---\nrecording: %s\nzone: Work\r---\n\nBody %s\n" % (U, U),
            "control": "---\nrecording: %s\nzone: Work\n---\n\nBody %s\n" % (U, U),
        }
        for name, text in forms.items():
            self.assertIsNotNone(garrick_lib._frontmatter_body(text), name)
            for n, line in enumerate(text.split("\n"), 1):
                if line.startswith("recording:") or line.startswith("---\rrecording:"):
                    self.assertIsNone(nurture.obsidian_line(text, n), (name, n))
        self.assertEqual("Body %s" % U, nurture.obsidian_line(forms["control"], 6))

    def test_a_line_in_a_code_block_made_by_indent_is_not_a_line_to_rewrite(self):
        text = "Para\n\n    code %s\n\n- item\n    - [a](%s)\n" % (self.URI, self.URI)
        self.assertIsNone(nurture.obsidian_line(text, 3))
        self.assertIsNone(nurture.obsidian_line("Para\n\n\tcode %s\n" % self.URI, 3))
        self.assertEqual("    - [a](%s)" % self.URI, nurture.obsidian_line(text, 6))     # a nested list item is a link


class TestWhatALinkLeadsTo(Links):
    """X2, X5 (0.88.0's review): only the address itself leads a link to a file, and the file is a note."""

    def put(self, name, text):
        note = write(self.acme / name, text)
        for repo in (self.work,):
            git(repo, "add", "-A")
            git(repo, "-c", "core.hooksPath=" + os.devnull, "commit", "-q", "-m", "more")
        return note

    def test_a_wikilink_inside_an_address_does_not_lead_the_link_anywhere(self):
        line = "A: [x](obsidian://open?file=Nope[[Pricing]])\n"
        note = self.put("Wiki.md", line)
        _, out = self.run_tool("links", "--yes")
        self.assertEqual(line, note.read_text())
        self.assertIn(self.rel(note) + ":1", out["left"])

    def test_a_file_that_is_not_a_note_is_never_the_destination(self):
        run = write(self.acme / "Threads" / "Pricing" / "run.command", "echo hi\n")
        write(self.acme / "Threads" / "Pricing" / "sheet.pdf", "%PDF\n")
        base = "obsidian://open?vault=Work&file=Acme%20Review%2FThreads%2FPricing%2F"
        line = "E: [run](%srun.command) [sheet](%ssheet.pdf) [hub](%s)\n" % (base, base, HUB)
        note = self.put("Run.md", line)
        ws = check.discover(self.root)
        ws.meeting_links = check.meeting_index(ws)
        self.assertTrue(check.link_references(ws, note, base + "run.command", ws.meeting_links))     # the resolver does find it
        _, out = self.run_tool("links", "--yes")
        text = note.read_text()
        self.assertIn(base + "run.command", text)
        self.assertIn(base + "sheet.pdf", text)
        self.assertIn("[hub](Acme%20Review.md)", text)                  # a note beside them is still written
        self.assertIn(self.rel(note) + ":1", out["left"])


class TestWallsStandWhereTheyDid(unittest.TestCase):
    def test_check_py_is_a_new_check_and_no_wall_rule(self):
        names = [f.__name__ for f in check.ALL_CHECKS]
        self.assertIn("check_obsidian_links", names)
        self.assertLess(names.index("check_links"), names.index("check_obsidian_links"))


if __name__ == "__main__":
    unittest.main()
