"""The checker, run against a fictional workspace: each check passes on the
clean fixture and fails on a broken one."""

from __future__ import annotations

import io
import json
import os
import shutil
import subprocess
import tempfile
import unicodedata
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from fixtures import (
    HAVE_GIT,
    build_workspace,
    commit_all,
    git,
    git_init,
    meeting_page,
    project_hub,
    thread_note,
    write,
)

import check  # noqa: E402  (fixtures puts the tools folder on sys.path)


class CheckCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name).resolve() / "Workspace"
        build_workspace(self.root)
        self.work = self.root / "Zones" / "Work"
        self.acme = self.work / "Acme Review"
        self.meetings = self.root / "Wikis" / "Meetings"
        # The far side of the wall is another walled zone: Birch's call is a page of the Personal zone.
        far = self.meetings / "wiki" / "sources" / "260312-birch-kickoff.md"
        far.write_text(far.read_text().replace("zone: Work", "zone: Personal"))

    def tearDown(self):
        self._tmp.cleanup()

    def findings(self, name=None, severity=None):
        found = check.run_checks(self.root)
        return [f for f in found
                if (name is None or f.check == name) and (severity is None or f.severity == severity)]

    def assertClean(self, name):
        self.assertEqual([], [(f.severity, f.path, f.message) for f in self.findings(name)])

    def assertFinds(self, name, severity, fragment=None, path=None):
        hits = self.findings(name, severity)
        if fragment is not None:
            hits = [f for f in hits if fragment in f.message]
        if path is not None:
            hits = [f for f in hits if f.path == path]
        self.assertTrue(hits, "no %s %s finding matching %r / %r in %s"
                        % (severity, name, fragment, path, self.findings()))
        return hits


class TestCleanWorkspace(CheckCase):
    def test_no_findings(self):
        self.assertEqual([], [(f.check, f.path, f.message) for f in self.findings()])

    def test_exit_code_and_outputs(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = check.main(["--root", str(self.root)])
        self.assertEqual(0, code)
        self.assertIn("No problems found.", buf.getvalue())
        buf = io.StringIO()
        with redirect_stdout(buf):
            check.main(["--root", str(self.root), "--ear"])
        self.assertEqual("All clear.", buf.getvalue().strip())

    def test_root_found_from_subfolder(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = check.main(["--root", str(self.acme), "--json"])
        self.assertEqual(0, code)
        self.assertEqual(str(self.root), json.loads(buf.getvalue())["root"])


class TestClaudeMd(CheckCase):
    def test_pass(self):
        self.assertClean("claude-md")

    def test_claude_md_in_zone(self):
        write(self.work / "CLAUDE.md", "# nope\n")
        self.assertFinds("claude-md", "error", path="Zones/Work/CLAUDE.md")

    def test_dot_claude_and_local(self):
        write(self.root / ".claude" / "CLAUDE.md", "x")
        write(self.acme / "CLAUDE.local.md", "x")
        paths = {f.path for f in self.findings("claude-md", "error")}
        self.assertEqual({".claude/CLAUDE.md", "Zones/Work/Acme Review/CLAUDE.local.md"}, paths)


class TestNoteNamedAsInstructions(CheckCase):
    """#982: the note of a project or a thread called Claude is an error, and of one called Agents a warning. The names are
    refused when one is made."""

    def test_a_folder_that_has_the_name_is_reported(self):
        threads = self.acme / "Threads"
        for folder, note in ((threads / "Claude", "Claude.md"), (threads / "agents", "agents.md"), (self.work / "CLAUDE", "CLAUDE.md"),
                             (threads / "Claude.local", "Claude.local.md"), (threads / "Agents.local", "Agents.local.md")):
            write(folder / note, "---\ntype: thread\n---\n")
        found = self.findings("claude-md")
        self.assertEqual({"Zones/Work/Acme Review/Threads/Claude/Claude.md": "error", "Zones/Work/CLAUDE/CLAUDE.md": "error",
                          "Zones/Work/Acme Review/Threads/Claude.local/Claude.local.md": "error",
                          "Zones/Work/Acme Review/Threads/agents/agents.md": "warning",
                          "Zones/Work/Acme Review/Threads/Agents.local/Agents.local.md": "warning"}, {f.path: f.severity for f in found})
        for f in found:
            self.assertIn("rename the folder and its note", f.message)

    def test_an_instruction_file_where_it_belongs_is_no_finding(self):
        write(self.root / "AGENTS.md", "# Workspace\n")
        write(self.work / "AGENTS.md", "# Work\n")
        write(self.work / "AGENTS.local.md", "# Work\n")
        self.assertClean("claude-md")

    def test_a_claude_file_in_any_other_folder_is_still_an_error(self):
        write(self.acme / "Sources" / "Claude" / "CLAUDE.md", "x")
        self.assertFinds("claude-md", "error", path="Zones/Work/Acme Review/Sources/Claude/CLAUDE.md")


class TestInstructions(CheckCase):
    def test_pass(self):
        self.assertClean("instructions")

    def test_root_agents_over_budget(self):
        write(self.root / "AGENTS.md", "# Workspace\n\n" + "word " * 900)
        self.assertFinds("instructions", "warning", "over its 800", path="AGENTS.md")

    def test_rules_over_its_character_budget_warns(self):
        """System/rules.md is loaded into every session (#366): past 8,000
        characters it says to move a procedure into the skill that runs it."""
        self.assertEqual(8000, check.RULES_CHAR_BUDGET)
        write(self.root / "System" / "rules.md", "# Rules\n\n" + "x" * (check.RULES_CHAR_BUDGET - 10) + "\n")
        self.assertClean("instructions")                           # exactly at the budget: silent
        write(self.root / "System" / "rules.md", "# Rules\n\n" + "x" * (check.RULES_CHAR_BUDGET - 9) + "\n")
        hit = self.assertFinds("instructions", "warning", "above the 8000 it is allowed", path="System/rules.md")
        self.assertIn("skill that runs it", hit[0].message)

    def test_rules_under_its_character_budget_is_silent(self):
        write(self.root / "System" / "rules.md", "# Rules\n\nShort.\n")
        self.assertEqual([], [f for f in self.findings("instructions") if f.path == "System/rules.md"])

    def test_copied_sentence(self):
        sentence = "Every meeting page carries its zone and its parties, because those are what the walls read."
        write(self.root / "System" / "rules.md", "# Rules\n\n- %s\n" % sentence)
        write(self.work / "AGENTS.md", "# Work zone\n\n%s\n" % sentence)
        self.assertFinds("instructions", "warning", "the same text")

    def test_sibling_boilerplate_is_allowed(self):
        sentence = "Before anything else, read the root AGENTS.md, the rules and the context file in this workspace."
        write(self.work / "AGENTS.md", "# Work zone\n\n%s\n" % sentence)
        write(self.root / "Zones" / "Personal" / "AGENTS.md", "# Personal zone\n\n%s\n" % sentence)
        self.assertClean("instructions")

    def test_stale_skill_list(self):
        for name in ("threads", "meetings", "knowledge", "extra"):
            write(self.root / "System" / "skills" / name / "SKILL.md", "---\nname: %s\n---\n" % name)
        write(self.root / "AGENTS.md", "# Workspace\n\nSkills: `threads`, `meetings`, `knowledge`.\n")
        self.assertFinds("instructions", "warning", "not extra", path="AGENTS.md")

    def test_skills_named_in_separate_sentences_are_pointers(self):
        for name in ("intake", "threads", "setup-sync", "extra"):
            write(self.root / "System" / "skills" / name / "SKILL.md", "---\nname: %s\n---\n" % name)
        write(self.root / "System" / "rules.md", "# Rules\n\nThe `intake` skill is the procedure.\n")
        write(self.root / "System" / "rules.local.md",
              "# Your rules\n\n## Threads\n\n- Run the `threads` skill to do all of this.\n\n"
              "## Files\n\n- After any change, run the `setup-sync` skill.\n")
        hits = [f for f in self.findings("instructions") if "lists skills" in f.message]
        self.assertEqual([], hits)

    def test_one_bullet_list_of_three_skills_is_a_list(self):
        for name in ("intake", "threads", "setup-sync", "extra"):
            write(self.root / "System" / "skills" / name / "SKILL.md", "---\nname: %s\n---\n" % name)
        write(self.root / "System" / "rules.local.md",
              "# Your rules\n\n- `intake` for mail\n- `threads` for threads\n- `setup-sync` after a change\n")
        self.assertFinds("instructions", "warning", "not extra")


class TestLocalInstructions(CheckCase):
    """The local file beside each of Garrick's instruction files: the
    workspace's own rules and routing, checked like the rest."""

    def point(self):
        write(self.root / "AGENTS.md", "# Workspace\n\nRead `AGENTS.local.md` and `System/rules.local.md` next.\n")
        write(self.root / "System" / "rules.md", "# Rules\n\nRead `System/rules.local.md` next.\n")

    def test_a_local_file_needs_a_pointer(self):
        write(self.root / "System" / "rules.local.md", "# Your rules\n\n- Mine.\n")
        write(self.root / "AGENTS.local.md", "# Mine\n")
        hits = self.assertFinds("instructions", "warning", "does not point to it")
        self.assertEqual({"System/rules.local.md", "AGENTS.local.md"}, {h.path for h in hits})
        self.point()
        self.assertClean("instructions")

    def test_local_files_have_the_budget_of_the_file_beside_them(self):
        self.point()
        write(self.root / "AGENTS.local.md", "# Mine\n\n" + "word " * 900)
        self.assertFinds("instructions", "warning", "over its 800", path="AGENTS.local.md")
        write(self.work / "AGENTS.md", "# Work\n\nRead `AGENTS.local.md` here.\n")
        write(self.work / "AGENTS.local.md", "# Work, mine\n\n" + "word " * 1100)
        self.assertFinds("instructions", "warning", "over its 1000", path="Zones/Work/AGENTS.local.md")

    def test_a_sentence_copied_from_garricks_rules(self):
        self.point()
        sentence = "Every meeting page carries its zone and its parties, because those are what the walls read."
        write(self.root / "System" / "rules.md", "# Rules\n\nRead `System/rules.local.md` next.\n\n- %s\n" % sentence)
        write(self.root / "System" / "rules.local.md", "# Your rules\n\n- %s\n" % sentence)
        self.assertFinds("instructions", "warning", "the same text", path="System/rules.local.md and System/rules.md")

    def test_the_line_the_split_opens_each_local_file_with_is_not_a_copy(self):
        self.point()
        write(self.meetings / "AGENTS.md", "# Meetings\n\nRead `AGENTS.local.md` beside it next.\n")
        write(self.root / "AGENTS.local.md", "# Workspace, this workspace's own\n\n%s\n" % check.LOCAL_HEADER)
        write(self.meetings / "AGENTS.local.md", "# Meetings, this workspace's own\n\n%s\n" % check.LOCAL_HEADER)
        self.assertEqual([], [f.message for f in self.findings("instructions") if "the same text" in f.message])
        sentence = "Every meeting page carries its zone and its parties, because those are what the walls read."
        write(self.meetings / "AGENTS.local.md", "# Meetings, this workspace's own\n\n%s\n\n%s\n"
              % (check.LOCAL_HEADER, sentence))
        write(self.root / "AGENTS.local.md", "# Workspace, this workspace's own\n\n%s\n\n%s\n"
              % (check.LOCAL_HEADER, sentence))
        [hit] = self.assertFinds("instructions", "warning", "the same text")      # a sentence of the user's still is
        self.assertIn(sentence[:40].lower(), hit.message)

    def test_skills_named_across_a_file_and_its_local_file(self):
        self.point()
        for name in ("threads", "meetings", "knowledge", "extra"):
            write(self.root / "System" / "skills" / name / "SKILL.md", "---\nname: %s\n---\n" % name)
        write(self.root / "AGENTS.md", "# Workspace\n\nRead `AGENTS.local.md` next.\n")
        write(self.root / "AGENTS.local.md", "# Mine\n\nSkills: `threads`, `meetings` and `knowledge`.\n")
        self.assertFinds("instructions", "warning", "not extra", path="AGENTS.local.md")
        write(self.root / "AGENTS.md", "# Workspace\n\nRead `AGENTS.local.md` next. The `extra` skill does the rest.\n")
        self.assertClean("instructions")

    def test_a_zone_project_list_in_the_local_file(self):
        write(self.work / "AGENTS.md", "# Work\n\nRead `AGENTS.local.md` here.\n")
        write(self.work / "AGENTS.local.md", "# Work, mine\n\n- `Acme Review/Acme Review.md`\n- `Acme Review/Gone.md`\n")
        self.assertFinds("instructions", "warning", "not Birch Entry/Birch Entry.md", path="Zones/Work/AGENTS.local.md")
        self.assertFinds("instructions", "warning", "lists Acme Review/Gone.md", path="Zones/Work/AGENTS.local.md")

    def test_garricks_file_changed_here(self):
        from garrick_lib import fingerprint
        self.point()
        rules = self.root / "System" / "rules.md"
        write(self.root / "System" / "garrick-version.json",
              json.dumps({"commit": "abc1234", "files": {"System/rules.md": fingerprint(rules)}}))
        self.assertClean("instructions")
        rules.write_text(rules.read_text() + "- A rule of my own.\n")
        self.assertFinds("instructions", "warning", "differs from what Garrick shipped", path="System/rules.md")

    def test_passages_left_to_settle(self):
        self.point()
        write(self.root / "System" / "rules.local.md",
              "# Your rules\n\n## From your earlier rules.md, to review\n\nIntro.\n\n### 1. Changed, at the top\n\n"
              "Mine.\n\n### 2. Removed, under Files\n\nGone.\n")
        self.assertFinds("instructions", "warning", "still holds 2 passages", path="System/rules.local.md")


class TestVersionReport(CheckCase):
    """`check.py --version` and the band kept outside the workspace."""

    def say(self, home):
        out = io.StringIO()
        with mock.patch.dict(os.environ, {"HOME": str(home)}), redirect_stdout(out):
            code = check.main(["--root", str(self.root), "--version"])
        self.assertEqual(0, code)
        return out.getvalue()

    def settings(self, band, version):
        home = self.root.parent / "home"
        write(home / ".claude" / "settings.json", json.dumps({"env": {"CLAUDE_CODE_PLUGIN_DIRS": str(band)}}))
        garrick = band.parent.parent.parent
        if version is not None:
            write(garrick / "VERSION", version)
        write(self.root / "System" / "garrick-version.json", json.dumps({"commit": "c16b738a", "date": "2026-11-10"}))
        return home

    def test_the_report_says_when_the_band_runs_an_older_garrick(self):
        band = self.root.parent / "older" / "extras" / "mods" / "garrick-band"
        band.mkdir(parents=True)
        home = self.settings(band, "commit: 3b61b83\ndate: 2026-10-01\n")
        said = self.say(home)
        self.assertIn("Garrick c16b738a of 10 November 2026", said)
        self.assertIn("is from 3b61b83 of 2026-10-01; the workspace runs c16b738a of 2026-11-10.", said)

    def test_the_report_says_nothing_of_a_band_it_cannot_read_or_that_matches(self):
        for version in (None, "commit: $Format:%h$\n", "commit: c16b738a\n"):
            band = self.root.parent / ("band-%s" % abs(hash(version))) / "extras" / "mods" / "garrick-band"
            band.mkdir(parents=True)
            self.assertNotIn("garrick band", self.say(self.settings(band, version)).lower())


class TestPlaceholders(CheckCase):
    def test_pass_and_templates_ignored(self):
        write(self.root / "System" / "templates" / "_project" / "{{PROJECT}}.md", "zone: {{ZONE}}\n")
        write(self.work / "_project" / "{{PROJECT}}.md", "zone: {{ZONE}}\n")
        self.assertClean("placeholders")

    def test_placeholder_in_text(self):
        write(self.work / "AGENTS.md", "# {{ZONE}} zone\n")
        self.assertFinds("placeholders", "error", "{{ZONE}}", "Zones/Work/AGENTS.md")

    def test_placeholder_in_file_name(self):
        write(self.acme / "Sources" / "{{DATE}} notes.md", "fine\n")
        self.assertFinds("placeholders", "error", "{{DATE}}")

    def test_angle_brackets_are_not_placeholders(self):
        write(self.acme / "Sources" / "draft.md", "<your name here>\n")
        self.assertClean("placeholders")

    def test_a_placeholder_quoted_as_code_is_not_unfilled(self):
        write(self.acme / "Notes" / "templates.md", "The installer fills `{{ZONE}}`.\n\n```\nzone: {{ZONE}}\n```\n")
        self.assertClean("placeholders")

    def test_a_nested_repository_is_not_the_zones(self):
        code = self.acme / "Code"
        write(code / "README.md", "# {{PROJECT}}\n")
        (code / ".git").mkdir()
        self.assertClean("placeholders")
        (code / ".git").rmdir()
        self.assertFinds("placeholders", "error", "{{PROJECT}}")


class TestPlaceholdersInNotes(CheckCase):
    """K1 (#875): the check's own message names each placeholder in a code span, and in a finished install a note the person
    wrote that holds one is a warning, not an error saying the install did not finish. A file the installer writes keeps the
    error, and so does every file of a workspace with no version stamp."""

    QUOTED = "Last week's check: Zones/Work/Acme Review/x.md unfilled {{THREAD}}; the install did not finish\n"

    def stamp(self, files=None):
        files = {"Zones/Work/AGENTS.md": "0" * 64} if files is None else files
        write(self.root / "System" / "garrick-version.json", json.dumps({"commit": "abc1234", "date": "2026-12-01", "files": files}))

    def test_the_message_puts_each_name_in_a_code_span(self):
        write(self.work / "AGENTS.md", "# {{ZONE}} zone {{DATE}}\n")
        hit = self.assertFinds("placeholders", "error", "`{{DATE}}`, `{{ZONE}}`", "Zones/Work/AGENTS.md")[0]
        self.assertNotRegex(check.CODE_RE.sub("", hit.message), r"\{\{")      # a note that keeps the message is not read as unfinished

    def test_a_note_quoting_the_old_message_is_a_warning_in_a_finished_install(self):
        self.stamp()
        write(self.acme / "Notes" / "health review.md", self.QUOTED)
        self.assertEqual([], [f for f in self.findings("placeholders", "error") if f.path.endswith("health review.md")])
        hit = self.assertFinds("placeholders", "warning", "`{{THREAD}}`", "Zones/Work/Acme Review/Notes/health review.md")[0]
        self.assertIn("backticks", hit.message)
        self.assertNotIn("did not finish", hit.message)

    def test_a_note_keeping_the_new_message_has_no_finding(self):
        self.stamp()
        write(self.work / "AGENTS.md", "# {{ZONE}} zone\n")
        said = self.assertFinds("placeholders", "error", None, "Zones/Work/AGENTS.md")[0]
        write(self.acme / "Notes" / "health review.md", "- %s %s\n" % (said.path, said.message))
        self.assertEqual([], [f for f in self.findings("placeholders") if f.path.endswith("health review.md")])

    def test_a_file_the_installer_writes_keeps_the_error(self):
        self.stamp()
        write(self.work / "AGENTS.md", "# {{ZONE}} zone\n")                       # listed in the stamp
        self.assertFinds("placeholders", "error", "the install did not finish", "Zones/Work/AGENTS.md")
        write(self.root / "System" / "context.md", (self.root / "System" / "context.md").read_text() + "\n{{OWNER}}\n")
        self.assertFinds("placeholders", "error", "`{{OWNER}}`", "System/context.md")      # the installer's, never listed

    def test_an_instruction_file_or_a_system_file_not_listed_keeps_the_error(self):
        self.stamp(files={"AGENTS.md": "0" * 64})
        write(self.work / "AGENTS.md", "# {{ZONE}} zone\n")
        self.assertFinds("placeholders", "error", "did not finish", "Zones/Work/AGENTS.md")
        write(self.root / "System" / "interviews" / "first.md", "{{ZONE}}\n")
        self.assertFinds("placeholders", "error", "did not finish", "System/interviews/first.md")

    def test_a_placeholder_in_a_file_name_or_in_a_file_that_is_no_note_keeps_the_error(self):
        self.stamp()
        write(self.acme / "Sources" / "{{DATE}} notes.md", "fine\n")
        self.assertFinds("placeholders", "error", "{{DATE}}", "Zones/Work/Acme Review/Sources/{{DATE}} notes.md")
        write(self.acme / "Sources" / "rates.json", '{"zone": "{{ZONE}}"}\n')
        self.assertFinds("placeholders", "error", "{{ZONE}}", "Zones/Work/Acme Review/Sources/rates.json")

    def test_with_no_stamp_or_a_stamp_with_no_files_a_note_keeps_the_error(self):
        write(self.acme / "Notes" / "health review.md", self.QUOTED)
        self.assertFinds("placeholders", "error", "did not finish", "Zones/Work/Acme Review/Notes/health review.md")
        write(self.root / "System" / "garrick-version.json", json.dumps({"commit": "abc1234"}))
        self.assertFinds("placeholders", "error", "did not finish", "Zones/Work/Acme Review/Notes/health review.md")
        write(self.root / "System" / "garrick-version.json", "{not json")
        self.assertFinds("placeholders", "error", "did not finish", "Zones/Work/Acme Review/Notes/health review.md")

    def test_the_warning_reads_as_one_sentence_with_one_name_or_several(self):
        """L2 of 0.97.0's review: with two names it read "holds `A`, `B`, an installer placeholder"."""
        self.stamp()
        write(self.acme / "Notes" / "one.md", "See {{THREAD}} here.\n")
        write(self.acme / "Notes" / "two.md", "See {{PROJECT}} and {{THREAD}} here.\n")
        one = self.assertFinds("placeholders", "warning", None, "Zones/Work/Acme Review/Notes/one.md")[0].message
        two = self.assertFinds("placeholders", "warning", None, "Zones/Work/Acme Review/Notes/two.md")[0].message
        self.assertEqual("holds an installer placeholder (`{{THREAD}}`) in a note of yours; if it is quoted, put it in backticks", one)
        self.assertEqual("holds installer placeholders (`{{PROJECT}}`, `{{THREAD}}`) in a note of yours; if they are quoted, "
                         "put them in backticks", two)

    def test_a_placeholder_in_a_notes_frontmatter_keeps_the_error(self):
        """M4 of 0.97.0's review: nobody quotes a check message in frontmatter, where tools read each value. A hub or thread
        note scaffold.py left unfilled stays an error in a finished install; its body keeps K1's warning."""
        self.stamp()
        write(self.acme / "Threads" / "Rates" / "Rates.md", "---\ntype: thread\nparty: {{PARTY}}\nstatus: active\n---\n\n# Rates\n")
        self.assertFinds("placeholders", "error", "the install did not finish", "Zones/Work/Acme Review/Threads/Rates/Rates.md")
        self.assertEqual([], [f for f in self.findings("placeholders", "warning") if f.path.endswith("Rates.md")])
        write(self.acme / "Threads" / "Rates" / "Rates.md", "---\ntype: thread\nstatus: active\n---\n\n" + self.QUOTED)
        self.assertFinds("placeholders", "warning", "`{{THREAD}}`", "Zones/Work/Acme Review/Threads/Rates/Rates.md")

    def test_a_crlf_notes_frontmatter_ends_at_its_closing_line(self):
        """Confirmation pass, fault 2: with CRLF line ends the closing `---` was not found, so the whole note was read as
        frontmatter and a placeholder quoted in its body kept the error."""
        self.stamp()
        note = self.acme / "Notes" / "crlf review.md"
        note.parent.mkdir(parents=True, exist_ok=True)
        note.write_bytes(("---\r\ntype: note\r\n---\r\n\r\n" + self.QUOTED.replace("\n", "\r\n")).encode("utf-8"))
        self.assertEqual([], [f for f in self.findings("placeholders", "error") if f.path.endswith("crlf review.md")])
        self.assertFinds("placeholders", "warning", "`{{THREAD}}`", "Zones/Work/Acme Review/Notes/crlf review.md")
        note.write_bytes("---\r\nparty: {{PARTY}}\r\n---\r\n\r\n# Rates\r\n".encode("utf-8"))
        self.assertFinds("placeholders", "error", "did not finish", "Zones/Work/Acme Review/Notes/crlf review.md")

    def test_the_commit_hooks_files_get_the_same_answer(self):
        self.stamp()
        note = self.acme / "Notes" / "health review.md"
        write(note, self.QUOTED)
        found = check.check_placeholders(check.discover(self.root), [note])
        self.assertEqual(["warning"], [f.severity for f in found])


class TestContext(CheckCase):
    def test_pass(self):
        self.assertClean("context")

    def test_a_zone_with_no_flag_warns(self):
        ctx = self.root / "System" / "context.md"
        ctx.write_text(ctx.read_text().replace(
            "| Zone | Holds | Party | New parties |\n|---|---|---|---|\n| Work | Client work | | walled |\n"
            "| Personal | Everything else | | walled |",
            "| Zone | Holds | Walled |\n|---|---|---|\n| Work | Client work | yes |\n| Personal | Everything else | |"))
        self.assertFinds("context", "warning", "Walled")

    def test_a_context_with_no_walled_column_is_read_by_its_old_flags_and_says_nothing_in_the_findings(self):
        self.assertTrue(check.load_context(self.root)["pending"])
        self.assertClean("context")

    def test_missing_context(self):
        (self.root / "System" / "context.md").unlink()
        self.assertFinds("context", "error", "missing")

    def _people_as(self, text):
        import re as _re
        ctx = self.root / "System" / "context.md"
        body = ctx.read_text()
        body = _re.sub(r"(?s)## People\n.*?(?=\n## |\Z)", "## People\n\n" + text + "\n", body)
        ctx.write_text(body)

    def test_people_written_as_prose_is_an_error(self):
        self._people_as("Dana Whitlock runs procurement at Acme, and Theo Marsh is Birch's managing partner.")
        [hit] = [f for f in self.findings("context", "error") if "People" in f.message]
        self.assertIn("Make it a table: Name, Party, Role", hit.message)
        self.assertIn("sees no one's name", hit.message)

    def test_a_list_is_not_a_table_either(self):
        self._people_as("- Dana Whitlock, `acme`\n- Theo Marsh, `birch`")
        self.assertFinds("context", "error", "People is written as prose or a list")

    def test_a_table_without_a_needed_column_is_a_warning(self):
        self._people_as("| Who | Role |\n|---|---|\n| Dana Whitlock | Procurement |")
        self.assertFinds("context", "warning", "the People table has no Name or Party column")

    def test_a_one_word_name_is_fine(self):
        """A People row is names only (#486, #497): no wall reads a name, so a name of one word has nothing to
        say, and no finding in the context file speaks of a name that a note refuses."""
        self._people_as("| Name | Party | Role |\n|---|---|---|\n| Dana Whitlock | `acme` | Head of procurement |\n"
                        "| Kit | `acme` | Buyer |\n| Wren | `birch` | Planner |")
        self.assertEqual([], [f.message for f in self.findings("context") if "Kit" in f.message or "Wren" in f.message])
        self.assertEqual([], [f.message for f in self.findings() if "refuses" in f.message and "name" in f.message])

    def test_an_empty_section_says_nothing(self):
        self._people_as("")
        self.assertEqual([], [f for f in self.findings("context") if "People" in f.message])


class TestLearnedEntries(CheckCase):
    """Every learned entry says where it came from (#153): a memory entry in the
    folder the check settings name, and a row with a Learned cell in context.md."""

    def remember(self, name, text):
        memory = Path(self._tmp.name).resolve() / "memory"
        write(memory / name, text)
        write(self.root / "System" / "garrick-checks.json", json.dumps({"memory": str(memory)}))
        return memory

    def test_no_setting_reads_no_memory(self):
        write(Path(self._tmp.name).resolve() / "memory" / "x.md", "No origin at all.\n")
        self.assertClean("memory")

    def test_an_entry_with_its_origin_passes_and_the_index_is_not_an_entry(self):
        self.remember("pricing.md", "---\nsource: file:Zones/Work/Acme Review/Threads/Pricing/Pricing.md\n"
                                    "created: 2026-10-16\n---\nResume from the Pricing note.\n")
        self.remember("MEMORY.md", "- [Pricing](pricing.md)\n")
        self.assertClean("memory")
        self.assertClean("settings")

    def test_an_entry_with_no_origin_is_reported(self):
        self.remember("domain.md", "---\nname: Acme's domain\n---\nAcme writes from acmecorp.example.\n")
        hit = self.assertFinds("memory", check.WARNING, "a learned entry with no origin")[0]
        self.assertIn("no `source:`", hit.message)
        self.assertIn("no `created:`", hit.message)
        self.assertTrue(hit.path.endswith("domain.md"), hit.path)

    def test_a_source_or_a_date_that_does_not_read_is_reported(self):
        self.remember("a.md", "---\nsource: a mail\ncreated: 2026-10-16\n---\nx\n")
        self.remember("b.md", "---\nsource: user\ncreated: 16 October\n---\nx\n")
        self.assertFinds("memory", check.WARNING, "is not `user`, `file:<path>` or `inbound:<raw path>`")
        self.assertFinds("memory", check.WARNING, "not written YYYY-MM-DD")

    def test_an_entry_whose_only_source_is_inbound_is_reported(self):
        self.remember("reports.md", "---\nsource: inbound:Wikis/Meetings/raw/261014-forecast.eml\n"
                                    "created: 2026-10-16\n---\nReports go elsewhere.\n")
        self.assertFinds("memory", check.WARNING, "only source is inbound")
        self.remember("reports.md", "---\nsource: [inbound:Wikis/Meetings/raw/261014-forecast.eml, user]\n"
                                    "created: 2026-10-16\n---\nConfirmed.\n")
        self.assertClean("memory")

    NESTED = ("---\nname: acme-review-pricing-thread\n"
              "description: \"Where the resume point for the Acme Review, Pricing thread lives\"\n"
              "metadata:\n  node_type: memory\n%s  type: project\n---\nResume from the Pricing note.\n")

    def test_an_origin_kept_under_metadata_is_read(self):
        self.remember("pricing.md", self.NESTED % (
            "  source: file:Zones/Work/Acme Review/Threads/Pricing/Pricing.md\n  created: 2026-10-17\n"))
        self.assertClean("memory")

    def test_a_nested_origin_from_inbound_only_is_still_reported(self):
        self.remember("reports.md", self.NESTED % (
            "  source: inbound:Wikis/Meetings/raw/261014-forecast.eml\n  created: 2026-10-17\n"))
        self.assertFinds("memory", check.WARNING, "only source is inbound")
        self.remember("reports.md", self.NESTED % (
            "  source:\n    - inbound:Wikis/Meetings/raw/261014-forecast.eml\n    - user\n  created: 2026-10-17\n"))
        self.assertClean("memory")

    def test_a_metadata_block_with_no_origin_is_still_reported(self):
        self.remember("domain.md", self.NESTED % "")
        hit = self.assertFinds("memory", check.WARNING, "a learned entry with no origin")[0]
        self.assertIn("no `source:`", hit.message)
        self.assertIn("no `created:`", hit.message)
        # The two keys under some other mapping are not an origin.
        self.remember("domain.md", "---\nname: x\nother:\n  source: user\n  created: 2026-10-17\n---\nx\n")
        self.assertFinds("memory", check.WARNING, "a learned entry with no origin")

    def test_a_memory_folder_that_is_not_there(self):
        write(self.root / "System" / "garrick-checks.json", json.dumps({"memory": "~/no-such-memory-folder-153"}))
        self.assertFinds("settings", check.WARNING, "which is not a folder")
        write(self.root / "System" / "garrick-checks.json", json.dumps({"memory": 3}))
        self.assertFinds("settings", check.ERROR, "a folder, or a list of folders")

    def context_with(self, cell):
        ctx = self.root / "System" / "context.md"
        text = ctx.read_text(encoding="utf-8")
        text = text.replace("| Heard | Means |\n|---|---|\n", "| Heard | Means | Learned |\n|---|---|---|\n")
        ctx.write_text(text.rstrip("\n") + "\n| acme corps | Acme Corp | %s |\n" % cell, encoding="utf-8")

    def test_a_learned_row_passes_and_rows_typed_by_hand_say_nothing(self):
        self.context_with("2026-10-16, user")
        self.assertClean("memory")
        self.assertClean("context")

    def test_a_learned_cell_that_does_not_read(self):
        self.context_with("last week")
        hit = self.assertFinds("memory", check.WARNING, "does not read as `YYYY-MM-DD, source`")[0]
        self.assertEqual("System/context.md", hit.path)
        self.assertIn("Aliases row acme corps", hit.message)

    def test_a_row_learned_only_from_a_mail(self):
        self.context_with("2026-10-16, inbound:Wikis/Meetings/raw/261014-forecast.eml")
        self.assertFinds("memory", check.WARNING, "only source is inbound")


class TestZones(CheckCase):
    def test_pass(self):
        self.assertClean("zones")

    def test_not_a_repo(self):
        shutil.rmtree(self.work / ".git")
        self.assertFinds("zones", "error", "git repository", "Zones/Work")

    def test_missing_agents_and_todo(self):
        (self.work / "AGENTS.md").unlink()
        (self.work / "Todo.md").unlink()
        self.assertFinds("zones", "error", "AGENTS.md")
        self.assertFinds("zones", "error", "Todo.md")

    def test_underscore_folders_are_not_zones(self):
        write(self.root / "Zones" / "_zone" / "AGENTS.md", "template\n")
        self.assertClean("zones")


class TestNames(CheckCase):
    def test_pass(self):
        self.assertClean("names")

    def said(self, note: Path, spoken: str) -> None:
        """Give a note a `spoken` form, under its title."""
        note.write_text(note.read_text().replace("type:", "spoken: %s\ntype:" % spoken, 1))

    def test_a_business_name_with_a_spoken_form_is_clean(self):
        t = self.acme / "Threads" / "Q4 Planning"
        write(t / "Q4 Planning.md", thread_note("Acme Review", "Q4 Planning"))
        self.said(t / "Q4 Planning.md", "fourth quarter planning")
        self.assertClean("names")

    def test_a_business_name_without_one_is_asked_for(self):
        p = self.work / "Acme Q3"
        write(p / "Acme Q3.md", project_hub("Work", "Acme Q3", "acme"))
        self.assertFinds("names", "warning", "`spoken:`", "Zones/Work/Acme Q3/Acme Q3.md")
        self.assertEqual([], self.findings("names", "error"))

    def test_a_spoken_form_that_does_not_say_how_it_is_said_either(self):
        t = self.acme / "Threads" / "ISO 27001"
        write(t / "ISO 27001.md", thread_note("Acme Review", "ISO 27001"))
        self.said(t / "ISO 27001.md", "ISO 27001 readiness")
        self.assertFinds("names", "warning", "does not say how it is said either",
                         "Zones/Work/Acme Review/Threads/ISO 27001/ISO 27001.md")

    def test_a_name_that_will_not_work(self):
        t = self.acme / "Threads" / "pricing_v2"
        write(t / "pricing_v2.md", thread_note("Acme Review", "pricing_v2"))
        self.assertFinds("names", "error", "will not work: it contains an underscore")

    def test_a_zone_name_has_to_say_how_it_is_said(self):
        z = self.root / "Zones" / "Clients 2"
        write(z / "AGENTS.md", "# Clients 2 zone\n")
        self.assertFinds("names", "error", "a zone has no note to carry a `spoken` form", "Zones/Clients 2")

    def test_siblings_sound_alike(self):
        t = self.acme / "Threads" / "Prizing"
        write(t / "Prizing.md", thread_note("Acme Review", "Prizing"))
        self.assertFinds("names", "warning", "sound alike", "Zones/Work/Acme Review/Threads")

    def test_siblings_whose_spoken_forms_sound_alike(self):
        t = self.acme / "Threads" / "Q4 Planning"
        write(t / "Q4 Planning.md", thread_note("Acme Review", "Q4 Planning"))
        self.said(t / "Q4 Planning.md", "pricing")
        self.assertFinds("names", "warning", 'said "Pricing" and "pricing"', "Zones/Work/Acme Review/Threads")


class TestProjects(CheckCase):
    def test_pass(self):
        self.assertClean("projects")

    def test_missing_hub(self):
        (self.acme / "Acme Review.md").unlink()
        self.assertFinds("projects", "error", "no hub note")

    def test_wrong_type_and_zone(self):
        hub = self.acme / "Acme Review.md"
        hub.write_text(hub.read_text().replace("type: project", "type: note")
                       .replace("zone: Work", "zone: Personal"))
        self.assertFinds("projects", "error", "`type`")
        self.assertFinds("projects", "error", "`zone`")

    def test_a_project_needs_no_party(self):
        write(self.acme / "Acme Review.md", project_hub("Work", "Acme Review", party="", threads=["Pricing"]))
        self.assertClean("projects")

    def test_no_threads(self):
        shutil.rmtree(self.acme / "Threads")
        self.assertFinds("projects", "warning", "no threads")

    def test_a_project_takes_a_threads_three_statuses(self):
        hub = self.acme / "Acme Review.md"
        text = hub.read_text()
        for status in ("parked", "done"):
            hub.write_text(text.replace("status: active", "status: " + status))
            self.assertClean("projects")
        hub.write_text(text.replace("status: active", "status: paused"))
        self.assertFinds("projects", "error", "should be active, parked or done")


class TestThreads(CheckCase):
    def test_pass(self):
        self.assertClean("threads")

    def test_missing_note(self):
        (self.acme / "Threads" / "Logistics").mkdir()
        self.assertFinds("threads", "error", "no thread note")

    def test_missing_resume_here(self):
        note = self.acme / "Threads" / "Pricing" / "Pricing.md"
        note.write_text(note.read_text().replace("### Resume here", "### Notes"))
        self.assertFinds("threads", "error", "Resume here")

    def test_missing_state_of_play_and_type(self):
        note = self.acme / "Threads" / "Pricing" / "Pricing.md"
        note.write_text(note.read_text().replace("## State of play", "## Progress").replace("type: thread", "type: note"))
        self.assertFinds("threads", "error", "State of play")
        self.assertFinds("threads", "error", "`type`")

    def test_resume_outside_state_of_play(self):
        note = self.acme / "Threads" / "Pricing" / "Pricing.md"
        text = note.read_text()
        head, tail = text.split("## State of play", 1)
        note.write_text(head + "### Resume here\n\nx\n\n## State of play\n\nnothing\n")
        self.assertFinds("threads", "error", "outside")

    def test_done_thread_needs_outcome_not_resume(self):
        note = self.acme / "Threads" / "Pricing" / "Pricing.md"
        note.write_text(thread_note("Acme Review", "Pricing", status="done"))
        self.assertClean("threads")
        note.write_text(note.read_text().replace("### Outcome", "### Summary"))
        self.assertFinds("threads", "error", "Outcome")

    def test_a_thread_may_name_another_party_than_its_project(self):
        note = self.acme / "Threads" / "Pricing" / "Pricing.md"
        note.write_text(note.read_text().replace("party: acme", "party: birch"))
        self.assertClean("threads")


class TestResume(CheckCase):
    def resume(self, row):
        note = self.acme / "Threads" / "Pricing" / "Pricing.md"
        note.write_text(note.read_text() + "\n| | |\n|---|---|\n| Live artifact | %s |\n" % row)

    def test_pass(self):
        self.resume("`Deliverables/260301 - Pricing memo.md` and [[Pricing]]")
        self.assertClean("resume")

    def test_moved_file(self):
        self.resume("`Deliverables/260301 - Pricing memo-v2.md`")
        self.assertFinds("resume", "warning", "is not there")

    def test_dangling_link(self):
        self.resume("[[Pricing deck]]")
        self.assertFinds("resume", "warning", "leads nowhere")

    def test_not_paths(self):
        self.resume("`<path, and what it is>`, `python3 tools/build.py`, `/tmp/scratch/x.md`, `https://example.com/a.md`")
        self.assertClean("resume")

    def test_done_thread_is_not_checked(self):
        note = self.acme / "Threads" / "Pricing" / "Pricing.md"
        note.write_text(thread_note("Acme Review", "Pricing", status="done").replace(
            "### Outcome", "### Resume here\n\n`Deliverables/gone.md`\n\n### Outcome"))
        self.assertClean("resume")

    def test_parked_thread_is_not_checked(self):
        note = self.acme / "Threads" / "Pricing" / "Pricing.md"
        note.write_text(thread_note("Acme Review", "Pricing", status="parked") + "\n`Deliverables/gone.md`\n")
        self.assertClean("resume")
        self.assertClean("threads")

    def test_a_parked_projects_threads_are_not_checked(self):
        # Parked as a whole from the status page, the hub says parked and its
        # threads, whatever their own status, are parked with it.
        hub = self.acme / "Acme Review.md"
        self.resume("`Deliverables/gone.md`")
        self.assertFinds("resume", "warning", "is not there")
        hub.write_text(hub.read_text().replace("status: active", "status: parked"))
        self.assertClean("resume")
        self.assertClean("projects")

    def test_a_file_in_a_nested_repository_is_found(self):
        # Code checked out inside the project is somebody else's files to
        # every check that reads notes, but a path into it still exists (#168).
        code = self.acme / "Repo"
        write(code / "docs" / "extras" / "status-page.md", "# Status page\n")
        (code / ".git").mkdir()
        self.resume("`extras/status-page.md`")
        self.assertClean("resume")

    def test_a_nested_repository_still_skips_installed_packages(self):
        code = self.acme / "Repo"
        write(code / "node_modules" / "left-pad" / "index.js", "module.exports = 1;\n")
        (code / ".git").mkdir()
        self.resume("`left-pad/index.js`")
        self.assertFinds("resume", "warning", "`left-pad/index.js`, which is not there")

    def test_a_generated_file_is_not_checked(self):
        # Nothing under System/generated/ is committed, so a path into it need not exist.
        self.resume("`System/generated/wrap-x.lock` and `%s/System/generated/status.html`" % self.root)
        self.assertClean("resume")

    def test_a_path_that_exists_nowhere_is_still_reported(self):
        (self.acme / "Repo" / ".git").mkdir(parents=True)
        self.resume("`extras/gone.md`")
        self.assertFinds("resume", "warning", "`extras/gone.md`, which is not there")

    def test_only_the_resume_block(self):
        note = self.acme / "Threads" / "Pricing" / "Pricing.md"
        note.write_text(note.read_text() + "\n---\n\n**2 March 2026.** Drafted `Deliverables/old draft.md`, since replaced.\n")
        self.assertClean("resume")


class TestGenerated(CheckCase):
    def page(self):
        write(self.root / "System" / "generated" / "status.html", "<p>Workspace status</p>\n")

    def repo(self, ignore):
        git_init(self.root)
        write(self.root / ".gitignore", "Zones/\nWikis/\n" + ignore)

    def test_no_repository_no_findings(self):
        self.page()
        self.assertClean("generated")

    @unittest.skipUnless(HAVE_GIT, "git is not installed")
    def test_ignored_folder_is_clean(self):
        self.repo("System/generated/\n")
        self.page()
        self.assertClean("generated")

    @unittest.skipUnless(HAVE_GIT, "git is not installed")
    def test_folder_not_ignored_warns(self):
        self.repo("")
        self.page()
        self.assertFinds("generated", "warning", "does not ignore")

    @unittest.skipUnless(HAVE_GIT, "git is not installed")
    def test_committed_page_is_an_error(self):
        self.repo("")
        self.page()
        commit_all(self.root)
        self.assertFinds("generated", "error", "committed")

    def test_placeholders_in_generated_output_are_not_an_unfinished_install(self):
        write(self.root / "System" / "generated" / "brief.md", "Fill {{ZONE}} later\n")
        self.assertClean("placeholders")


class TestKeptChoices(CheckCase):
    """The choices a user keeps -- each zone's colour and icon, how a thread
    opens -- are committed with the workspace, so a restore brings them back (#81)."""

    def kept(self):
        write(self.root / "System" / "garrick-settings.json",
              json.dumps({"zones": {"Work": {"color": "Teal"}}}) + "\n")

    def test_no_file_and_no_repository_are_clean(self):
        self.assertClean("preferences")
        self.kept()
        self.assertClean("preferences")

    @unittest.skipUnless(HAVE_GIT, "git is not installed")
    def test_untracked_warns_and_committed_is_clean(self):
        git_init(self.root)
        write(self.root / ".gitignore", "Zones/\nWikis/\nSystem/generated/\n")
        self.kept()
        self.assertFinds("preferences", "warning", "not in the workspace's history")
        commit_all(self.root)
        self.assertClean("preferences")


class TestReviewRecord(CheckCase):
    """#258: the review record sits in the root repository, which no wall hook
    checks, so it holds keys and fixed words only."""

    HEAD = ("---\ntype: nurture-review\nstatus: open\nstarted: 2026-03-14\nlast_completed:\nlimit: 15 minutes\n---\n"
            "# Context review\n\n| Id | Source | Decision | Reason | Date |\n|---|---|---|---|---|\n")

    def record(self, *rows):
        write(self.root / "System" / "nurture-review.md", self.HEAD + "".join("| %s |\n" % r for r in rows))

    def test_no_record_and_a_record_in_its_form_are_clean(self):
        self.assertClean("review")
        self.record("3f2a9c1d0b4e | check.py | answered |  | 2026-03-14",
                    "9b07e4a2c6d1 | wiki_lint.py, audit | fixed 1a2b3c4 |  | 2026-03-14",
                    "c4d8e0f1a2b3 | check.py | deferred to 2026-03-21 | another session holds the file | 2026-03-14",
                    "77aa01bc9e3f | check.py | skipped | not now | 2026-03-14",
                    "drift.py | drift.py | source failed | source did not run | 2026-03-14")
        self.assertClean("review")

    def test_a_path_a_value_or_words_of_its_own_warn_without_being_repeated(self):
        self.record("check:meetings:Wikis/Meetings/wiki/sources/260402-cedar-call.md | check.py | answered: Work, acme "
                    "| the renewal floor is private | 2026-03-14",
                    "3f2a9c1d0b4e | the Cedar folder | skipped |  | 14 March")
        found = self.findings("review")
        said = " ".join(f.message + f.ear for f in found)
        for problem in ("row 1 has an Id", "row 1 has a Decision", "row 1 has a Reason", "row 2 has a Source",
                        "row 2 has a Date"):
            self.assertIn(problem, said)
        self.assertEqual(5, len(found), said)
        for word in ("cedar", "Cedar", "renewal", "acme", "March"):
            self.assertNotIn(word, said)

    def test_the_counts_in_the_frontmatter_are_whole_numbers(self):
        self.HEAD = self.HEAD.replace("limit:", "fixed: 6\nanswered: 0\ndeferred:\nlimit:")
        self.record("3f2a9c1d0b4e | check.py | answered |  | 2026-03-14")
        self.assertClean("review")
        self.HEAD = self.HEAD.replace("answered: 0", "answered: the Cedar floor")
        self.record("3f2a9c1d0b4e | check.py | answered |  | 2026-03-14")
        found = self.assertFinds("review", "warning", "`answered` in the frontmatter is not a whole number")
        self.assertNotIn("Cedar", " ".join(f.message + f.ear for f in found))

    def test_a_tool_name_is_an_id_only_for_a_source_that_did_not_run(self):
        self.record("drift.py | drift.py | skipped |  | 2026-03-14")
        self.assertFinds("review", "warning", "row 1 has an Id")


class TestDeliverables(CheckCase):
    def test_pass(self):
        self.assertClean("deliverables")

    def test_undated(self):
        write(self.acme / "Deliverables" / "Pricing memo final.md", "x")
        write(self.acme / "Deliverables" / "261345 - Bad date.md", "x")
        self.assertEqual(2, len(self.assertFinds("deliverables", "warning", "creation date")))


class TestParentLinks(CheckCase):
    """The ledger of what a project published is a table for drift.py, and
    its folder already says whose it is: it is not asked for `parent:` (#169)."""

    LEDGER = "| Date | File | Destination | Copy |\n|---|---|---|---|\n"

    def setUp(self):
        super().setUp()
        write(self.root / "System" / "garrick-checks.json", json.dumps({"parent-links": ["Work"]}))

    def missing(self):
        return sorted(f.path for f in self.findings("links") if "no `parent:`" in f.message)

    def test_a_ledger_needs_no_parent(self):
        write(self.acme / "Deliverables" / "published.md", self.LEDGER)
        write(self.acme / "Threads" / "Pricing" / "Deliverables" / "published.md", self.LEDGER)
        self.assertEqual([], [p for p in self.missing() if p.endswith("published.md")])

    def test_a_note_beside_the_ledger_is_still_asked(self):
        write(self.acme / "Deliverables" / "published.md", self.LEDGER)
        write(self.acme / "Deliverables" / "260301 - Pricing memo.md", "# Pricing memo\n")
        write(self.acme / "Threads" / "Pricing" / "published.md", self.LEDGER)
        missing = self.missing()
        self.assertIn("Zones/Work/Acme Review/Deliverables/260301 - Pricing memo.md", missing)
        self.assertIn("Zones/Work/Acme Review/Threads/Pricing/published.md", missing)
        self.assertNotIn("Zones/Work/Acme Review/Deliverables/published.md", missing)


class TestMeetings(CheckCase):
    def test_pass(self):
        self.assertClean("meetings")

    def test_unfinished_is_a_warning(self):
        write(self.meetings / "wiki" / "sources" / "260315-call.md", meeting_page(zone=None, parties="[]"))
        hits = self.assertFinds("meetings", "warning", "unfinished")
        self.assertIn("no zone", hits[0].message)
        self.assertFalse(self.findings("meetings", "error"))

    def test_a_page_needs_no_parties(self):
        write(self.meetings / "wiki" / "sources" / "260315-call.md", meeting_page(parties=None))
        self.assertClean("meetings")

    def test_block_list_parties(self):
        page = meeting_page(parties=None).replace("---\n\n#", "parties:\n  - acme\n---\n\n#", 1)
        write(self.meetings / "wiki" / "sources" / "260315-call.md", page)
        self.assertClean("meetings")


class TestWalls(CheckCase):
    """The walls read a zone: Birch's call is a page of the Personal zone, a walled zone beside Work."""

    def test_pass_same_zone(self):
        self.assertClean("walls")

    def test_a_meeting_of_the_same_zone_is_used_whoever_the_party(self):
        write(self.acme / "Threads" / "Pricing" / "Benchmarks.md", "See [[260312-birch-kickoff]] and [[260312-birch-kickoff-copy]].\n")
        write(self.meetings / "wiki" / "sources" / "260312-birch-kickoff-copy.md", meeting_page("Work", "[birch]", "Birch copy"))
        far = self.meetings / "wiki" / "sources" / "260312-birch-kickoff.md"
        far.write_text(far.read_text().replace("zone: Personal", "zone: Work"))
        self.assertClean("walls")

    def test_wikilink_across_wall(self):
        write(self.acme / "Threads" / "Pricing" / "Benchmarks.md",
              "Their pricing: see [[260312-birch-kickoff|the Birch call]].\n")
        hit = self.assertFinds("walls", "error", "that zone is walled and this file is in the Work zone")[0]
        self.assertEqual("Zones/Work/Acme Review/Threads/Pricing/Benchmarks.md", hit.path)
        self.assertIn("[[260312-birch-kickoff|the Birch call]]", hit.message)
        self.assertIn("the Personal zone", hit.message)

    def test_obsidian_uri_across_wall(self):
        uri = "obsidian://open?vault=Wikis&file=Meetings%2Fwiki%2Fsources%2F260312-birch-kickoff"
        write(self.acme / "Deliverables" / "260302 - Board note.md", "Source: [call](%s)\n" % uri)
        self.assertFinds("walls", "error", "the Personal zone", "Zones/Work/Acme Review/Deliverables/260302 - Board note.md")

    def test_relative_markdown_link_across_wall(self):
        write(self.acme / "Acme Review.md", project_hub("Work", "Acme Review", "acme")
              + "\n[call](../../../Wikis/Meetings/wiki/sources/260312-birch-kickoff.md)\n")
        self.assertFinds("walls", "error", "the Personal zone", "Zones/Work/Acme Review/Acme Review.md")

    def test_unfinished_meeting_used(self):
        write(self.meetings / "wiki" / "sources" / "260315-call.md", meeting_page(zone=None))
        write(self.acme / "Threads" / "Pricing" / "Notes.md", "[[260315-call]]\n")
        self.assertFinds("walls", "error", "names no zone")

    def test_a_project_with_no_party_uses_its_zones_meeting(self):
        write(self.acme / "Acme Review.md", project_hub("Work", "Acme Review", party=""))
        note = self.acme / "Threads" / "Pricing" / "Pricing.md"
        note.write_text(note.read_text().replace("party: acme\n", ""))
        self.assertClean("walls")

    def test_a_meeting_of_another_walled_zone_is_an_error_from_either_side(self):
        home = self.root / "Zones" / "Personal" / "Home Move"
        write(home / "Home Move.md", project_hub("Personal", "Home Move", "acme"))
        write(home / "Threads" / "Boxes" / "Boxes.md", thread_note("Home Move", "Boxes", "acme", "[[260310-acme-kickoff]]"))
        self.assertFinds("walls", "error", "the Work zone")

    def test_ear_report_names_the_wall(self):
        write(self.acme / "Threads" / "Pricing" / "Benchmarks.md", "[[260312-birch-kickoff]]\n")
        write(self.meetings / "wiki" / "sources" / "260315-call.md", meeting_page(zone=None))
        text = check.report_ear(check.run_checks(self.root))
        self.assertEqual(
            "One problem and one warning. A note in the Work zone uses a meeting of the Personal zone. "
            "One meeting page has no zone.", text)
        self.assertLessEqual(text.count(". "), 2)

    def test_exit_code_on_error(self):
        write(self.acme / "Threads" / "Pricing" / "Benchmarks.md", "[[260312-birch-kickoff]]\n")
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = check.main(["--root", str(self.root)])
        self.assertEqual(1, code)
        self.assertIn("1 error, 0 warnings.", buf.getvalue())


class TestFadedPages(CheckCase):
    """A page that faded lives under its wiki's dormant/ or archive/, its raw
    file beside it. The walls read it as they read a working page; nothing
    else reports on it, and a link into it still lands."""

    def fade(self, grade, wiki="Meetings", page="wiki/sources/260312-birch-kickoff.md"):
        wiki = self.root / "Wikis" / wiki
        moved = wiki / grade / page
        moved.parent.mkdir(parents=True, exist_ok=True)
        (wiki / page).rename(moved)
        return moved

    def test_a_link_across_a_wall_is_refused_whatever_the_grade(self):
        for grade in ("dormant", "archive"):
            with self.subTest(grade=grade):
                moved = self.fade(grade)
                for link in ("[[260312-birch-kickoff]]", "[[%s/wiki/sources/260312-birch-kickoff]]" % grade,
                             "[[Wikis/Meetings/%s/wiki/sources/260312-birch-kickoff|the call]]" % grade):
                    write(self.acme / "Threads" / "Pricing" / "Benchmarks.md", "Their pricing: %s.\n" % link)
                    self.assertFinds("walls", "error", "links %s, a meeting of the Personal zone" % link,
                                     "Zones/Work/Acme Review/Threads/Pricing/Benchmarks.md")
                moved.rename(self.meetings / "wiki" / "sources" / moved.name)

    def test_nothing_else_reports_on_a_faded_page(self):
        write(self.meetings / "dormant" / "wiki" / "sources" / "old call.md", meeting_page(zone=None, parties="[cedar]"))
        write(self.meetings / "archive" / "wiki" / "sources" / "260101-old.md",
              meeting_page(parties="[acme, birch]").replace("date: 2026-03-10", "date: 2026-03-10\ncreated: 1 March"))
        knowledge = self.root / "Wikis" / "Knowledge"
        write(knowledge / "archive" / "wiki" / "concepts" / "old.md", "---\ntitle: Old\ncreated: 1 March\n---\n\n# Old\n")
        write(knowledge / "dormant" / "raw" / "notes.md", "---\nzone: Work\n---\n\nFrozen notes.\n")
        self.assertClean("meetings")
        self.assertClean("knowledge")
        self.assertClean("links")

    def test_a_path_written_where_the_page_stood_in_another_grade_is_refused(self):
        """Fade leaves a link in code as it was written (#256), and a link it
        does not rewrite, such as a Markdown one, too: whichever grade's
        place it names, the page still stands behind it (#297)."""
        for before, after in (("", "dormant"), ("", "archive"), ("dormant", "archive"), ("dormant", ""),
                              ("archive", "")):
            with self.subTest(before=before, after=after):
                place = "/".join(p for p in (before, "wiki/sources/260312-birch-kickoff") if p)
                moved = self.meetings / "wiki" / "sources" / "260312-birch-kickoff.md"
                if after:
                    moved = self.fade(after)
                try:
                    for link in ("`[[Meetings/%s]]`" % place, "`Wikis/Meetings/%s.md`" % place,
                                 "\n```\n[[Meetings/%s]]\n```\n" % place,
                                 "[the call](../../../../../Wikis/Meetings/%s.md)" % place,
                                 "[the call](Meetings/%s.md)" % place):
                        write(self.acme / "Threads" / "Pricing" / "Benchmarks.md", "Their pricing: %s\n" % link)
                        self.assertFinds("walls", "error", "a meeting of the Personal zone",
                                         "Zones/Work/Acme Review/Threads/Pricing/Benchmarks.md")
                finally:
                    moved.rename(self.meetings / "wiki" / "sources" / moved.name)

    def test_a_knowledge_link_to_where_a_meeting_stood_is_refused(self):
        self.fade("dormant", page="wiki/sources/260310-acme-kickoff.md")
        for link in ("[the call](../../../Meetings/wiki/sources/260310-acme-kickoff.md)",
                     "[the call](Meetings/wiki/sources/260310-acme-kickoff.md)"):
            write(self.root / "Wikis" / "Knowledge" / "wiki" / "concepts" / "pricing.md", "As in %s.\n" % link)
            self.assertFinds("knowledge", "error", "Meetings page")

    def test_a_link_into_a_faded_page_still_lands(self):
        self.fade("dormant", page="wiki/sources/260310-acme-kickoff.md")
        note = self.acme / "Threads" / "Pricing" / "Pricing.md"
        note.write_text(note.read_text() + "\n| | |\n|---|---|\n| Live artifact | [[260310-acme-kickoff]] |\n")
        self.assertClean("resume")
        self.assertClean("walls")


class TestKnowledge(CheckCase):
    def test_pass(self):
        self.assertClean("knowledge")

    def test_link_into_meetings(self):
        write(self.root / "Wikis" / "Knowledge" / "wiki" / "concepts" / "pricing.md",
              "As discussed in [[Meetings/wiki/sources/260310-acme-kickoff]].\n")
        self.assertFinds("knowledge", "error", "Meetings page")

    def test_bare_link_resolving_into_meetings(self):
        write(self.root / "Wikis" / "Knowledge" / "wiki" / "concepts" / "people.md", "[[dana-whitlock]]\n")
        self.assertFinds("knowledge", "error")

    def knowledge_page(self, frontmatter):
        write(self.root / "Wikis" / "Knowledge" / "wiki" / "concepts" / "terms.md",
              "---\ntype: concept\n%s---\n\nPublished text.\n" % frontmatter)

    def test_a_party_key_in_any_case_or_depth_is_refused_as_the_plain_one_is(self):
        """#388: the frontmatter's own lines are scanned, not only the parsed fields. Fail closed: a quoted key,
        a list item's key and a block-style value count too."""
        cases = [("Parties: [birch]\n", "`parties`"), ("PARTY: birch\n", "`party`"), ("Zone: Work\n", "`zone`"),
                 ("source:\n  parties: [birch]\n", "`parties`"), ("source:\n  - parties: birch\n", "`parties`"),
                 ("Parties:\n  - birch\n", "`parties`"), ("parties: [birch]\nPARTY: birch\n", "`party` and `parties`")]
        for frontmatter, named in cases:
            with self.subTest(frontmatter=frontmatter):
                self.knowledge_page(frontmatter)
                self.assertFinds("knowledge", "error", "carries %s; Knowledge holds published material" % named)

    def test_flow_mappings_and_keys_written_in_other_ways_are_refused(self):
        """#388, the wall reviews: an allowlist of lines. A key the allowlist reads is named; any other line is
        refused as frontmatter the check cannot read plainly."""
        forms = [
            "{type: concept, parties: [birch]}\n", "meta: {parties: x}\n", "items:\n  - {zone: Work}\n",
            'type: concept\n"par\\x74ies": [birch]\n', "? parties\n: [birch]\n", "!!str parties: [birch]\n",
            "&k parties: [birch]\n", "x: &a {parties: [birch]}\n<<: *a\n", "<<: *a\n",
            "m: [party: x]\n", "tags: [a, zone: Work]\n", "- [party: x]\n", 'm: ["party": x]\n',
            "tags: [a, parties: [Acme]]\n", '"Parties": [birch]\n', "'zone': Work\n",
            'm: {"\\x70arty": x}\n', 'm: ["\\x70arty": x]\n', 'm: [{"party": x}]\n', 'm: ["\\u0070arty": x]\n',
            "m: {&a party: x}\n", "m: {!!str party: x}\n", "m: {? party : x}\n",
            "x: {a: 1,\n  b: [1,\n  2], party: x}\n", "tags: [a, [b]]\n", "tags: [a, b\n", "tags: [&a b]\n",
            "tags: [*a]\n", "tags: [a\\b]\n", "k: *alias\n", "k: !!str v\n", "k: &anchor v\n", "k: ? v\n",
            "a plain line with no key\n", "t: a\u2028party: b\n", "t: a\u0085party: b\n", "t: a\u2029party: b\n",
            "t: a\x0cparty: b\n", "t: a\x0bparty: b\n", "summary: |\n  text\u2028party: b\n"]
        for frontmatter in forms:
            with self.subTest(frontmatter=frontmatter):
                self.knowledge_page(frontmatter)
                self.assertTrue(self.findings("knowledge", "error"), frontmatter)
        for frontmatter in ("{a: 1}\n", 'k: {"\\x70arty": x}\n', "x: {a: 1,\n  b: 2, party: x}\n", "k: *a\n"):
            with self.subTest(unreadable=frontmatter):
                self.knowledge_page(frontmatter)
                self.assertFinds("knowledge", "error", "frontmatter the check cannot read plainly")

    def test_what_the_allowlist_reads_stays_silent(self):
        for frontmatter in ("title: Parties to the agreement\n", 'title: "Q&A: {x}"\n', "title: 'It''s {x} & *y*'\n",
                            "tags: [party planning]\n", "tags: [zone-a, b]\n", 'tags: ["a b", c]\n', "tags: []\n", 'sources: ["[[wiki/a]]", "b: c, d"]\n',
                            "# a comment\n\nnote: see *this* and !that\n",
                            "summary: |\n  Text with {party: x} and\n  parties: y and & ! * ?\n\n  more\n",
                            "summary: >-\n  folded {zone: Work}\nnext: value\n",
                            "meta:\n  author: Jo\n  year: 2026\n  list:\n    - one\n    - two words\n",
                            "date: 2026-11-05T10:00:00\nurl: https://example.com/a?b=1#c\n"):
            with self.subTest(frontmatter=frontmatter):
                self.knowledge_page(frontmatter)
                self.assertClean("knowledge")

    def test_a_value_that_holds_the_word_stays_silent(self):
        for frontmatter in ("title: Parties to the agreement\n", "summary: the zone and party fields\n",
                            "tags: [parties, zone]\n", "Party:\n", "source:\n  author: Jo\n"):
            with self.subTest(frontmatter=frontmatter):
                self.knowledge_page(frontmatter)
                self.assertClean("knowledge")


def wiki_question(fields="zone: Work\nparties: [acme]\n", status="open", bold=True,
                  pages='["[[wiki/sources/260310-acme-kickoff]]"]', body="The Acme pages give both figures."):
    """A wiki question (#224), in the Needs you form, with what a wiki adds."""
    ask = "Acme: which volume floor holds, 400 pallets or 500?"
    return ("---\ntype: question\nasked: 2026-03-12\nstatus: %s\n%sorigin: \"[[raw/260310-acme-kickoff]]\"\n"
            "pages: %s\n---\n\n%s\n\n%s\n\n- [400 pallets] The floor is 400\n- [500 pallets] The floor moved to 500\n"
            % (status, fields, pages, "**%s**" % ask if bold else ask, body))


def answer_record(parties="[acme]", words="It is 500 pallets.", question="260312 - volume-floor"):
    """A raw answer (#224): the user's words, filed beside the question's zone and parties."""
    return ("---\ntype: answer\nanswered: 2026-03-13\nzone: Work\nparties: %s\n"
            "question: \"[[questions/%s]]\"\n---\n\nQuestion: Acme: which floor holds?\n\n"
            "Answered on 2026-03-13, in the user's own words:\n\n```\n%s\n```\n" % (parties, question, words))


class TestWikiQuestions(CheckCase):
    """A question an ingest or a lint finds only the user can answer is a file
    in the wiki's questions/ (#224), held to the Needs you rules; a Meetings
    question carries a zone and parties, and the walls read it as a page."""

    def setUp(self):
        super().setUp()
        self.asked = self.meetings / "questions"
        self.kasked = self.root / "Wikis" / "Knowledge" / "questions"

    def messages(self, path):
        return sorted(f.message for f in self.findings("questions") if f.path == path)

    def wiki_messages(self, path):
        """A wiki question's findings, with the two statuses only a wiki adds left out of the list."""
        return [m.replace(", closed, done", "") for m in self.messages(path)]

    def test_a_meetings_question_as_written_passes(self):
        write(self.asked / "260312 - volume-floor.md", wiki_question())
        for name in ("questions", "meetings", "walls", "links", "knowledge", "raw"):
            self.assertClean(name)

    def test_one_with_no_zone_or_no_parties_warns(self):
        write(self.asked / "260312 - no-zone.md", wiki_question("parties: [acme]\n"))
        write(self.asked / "260312 - no-parties.md", wiki_question("zone: Work\n"))
        self.assertEqual(["unfinished: no zone; nothing on it may be used in a project"],
                         self.messages("Wikis/Meetings/questions/260312 - no-zone.md"))
        self.assertEqual([], self.messages("Wikis/Meetings/questions/260312 - no-parties.md"))      # parties index, they are not asked for
        self.assertFalse(self.findings("questions", "error"))
        self.assertClean("meetings")       # a question is not a meeting page: no name or type to fix
        self.assertEqual("No problems, one warning. One Meetings question has no zone.",
                         check.report_ear(check.run_checks(self.root, quick=True)))

    def test_every_check_can_be_said_aloud_in_a_group(self):
        self.assertEqual([], [c for c, _ in check.CHECKS if c not in check.EAR_GROUP])

    def test_a_knowledge_question_with_no_parties_passes(self):
        write(self.kasked / "260312 - failover-figure.md",
              wiki_question("", pages='["[[wiki/sources/supply-chain-report]]"]'))
        self.assertClean("questions")
        self.assertClean("knowledge")

    def test_a_knowledge_question_with_a_zone_or_parties_is_refused_as_any_knowledge_file(self):
        write(self.kasked / "260312 - failover-figure.md",
              wiki_question(pages='["[[wiki/sources/supply-chain-report]]"]'))
        self.assertFinds("knowledge", "error", "carries `parties` and `zone`")
        self.assertClean("questions")      # no zone or parties is asked of a Knowledge question

    def test_a_malformed_one_fails_as_a_needs_you_file_would(self):
        broken = [("a", "pending", True), ("b", "later", True), ("c", "open", False)]
        box = self.acme / "Threads" / "Pricing" / "Needs you"
        for name, status, bold in broken:
            write(self.asked / ("%s.md" % name), wiki_question(status=status, bold=bold))
            write(self.kasked / ("%s.md" % name), wiki_question("", status=status, bold=bold, pages="[]"))
            write(box / ("%s.md" % name), wiki_question(status=status, bold=bold))
        write(self.asked / "d.md", wiki_question().replace("type: question", "type: meeting"))
        write(box / "d.md", wiki_question().replace("type: question", "type: meeting"))
        for name in "abcd":
            home = [m.replace("the home", "Garrick") for m in
                    self.messages("Zones/Work/Acme Review/Threads/Pricing/Needs you/%s.md" % name)]
            self.assertTrue(home)
            self.assertEqual(home, self.wiki_messages("Wikis/Meetings/questions/%s.md" % name))
            if name != "d":
                self.assertEqual(home, self.wiki_messages("Wikis/Knowledge/questions/%s.md" % name))
        self.assertIn("`status` is 'pending'; Garrick reads open, answered, later, closed, done",
                      self.messages("Wikis/Meetings/questions/a.md"))
        self.assertIn("no bold line to ask, so Garrick leaves it out", self.messages("Wikis/Meetings/questions/c.md"))

    def test_every_status_a_wiki_question_has_is_accepted(self):
        record = '"[[raw/answers/260313 - volume-floor]]"'
        for status, extra in (("open", ""), ("answered", "answer: %s\n" % record), ("later", "later: 2026-11-01\n"),
                              ("closed", ""), ("done", "answer: %s\n" % record)):
            if "answer:" in extra:
                write(self.meetings / "raw" / "answers" / "260313 - volume-floor.md", answer_record(question="260312 - %s" % status))
            write(self.asked / ("260312 - %s.md" % status), wiki_question("zone: Work\nparties: [acme]\n" + extra, status=status))
            self.assertEqual([], self.messages("Wikis/Meetings/questions/260312 - %s.md" % status), status)
        write(self.kasked / "260312 - closed.md", wiki_question("", status="closed", pages="[]"))
        self.assertEqual([], self.messages("Wikis/Knowledge/questions/260312 - closed.md"))
        write(self.asked / "260312 - pending.md", wiki_question(status="pending"))
        self.assertEqual(["`status` is 'pending'; Garrick reads open, answered, later, closed, done"],
                         self.messages("Wikis/Meetings/questions/260312 - pending.md"))

    def test_closed_and_done_are_not_statuses_the_home_reads(self):
        box = self.acme / "Threads" / "Pricing" / "Needs you"
        write(box / "a.md", wiki_question(status="closed"))
        self.assertEqual(["`status` is 'closed'; Garrick reads open, answered, later"],
                         self.messages("Zones/Work/Acme Review/Threads/Pricing/Needs you/a.md"))

    def test_an_answered_question_with_no_raw_answer_warns(self):
        for name, answer in (("a", ""), ("b", 'answer: "[[raw/answers/260313 - missing]]"\n'),
                             ("c", 'answer: "[[raw/260310-acme-kickoff]]"\n'), ("d", "answer: 500\n")):
            write(self.asked / ("%s.md" % name), wiki_question("zone: Work\nparties: [acme]\n" + answer, status="answered"))
        write(self.asked / "e.md", wiki_question("zone: Work\nparties: [acme]\nanswer: \"[[raw/answers/260313 - missing]]\"\n",
                                                 status="done"))
        self.assertEqual(["answered, with no `answer:`"], self.messages("Wikis/Meetings/questions/a.md"))
        point = "its `answer:` points at no raw answer in raw/answers/, so the page it changes has nothing to cite"
        for name in "bcd":
            self.assertEqual(["answered, but " + point], self.messages("Wikis/Meetings/questions/%s.md" % name))
        self.assertEqual(["done, but " + point], self.messages("Wikis/Meetings/questions/e.md"))

    def test_an_answer_that_is_another_questions_or_another_partys_warns_without_naming_it(self):
        point = "answered, but its `answer:` is not a record of this question, with its zone and parties, so the page it changes may not cite it"
        record = 'answer: "[[raw/answers/260313 - lease]]"\n'
        cases = {"a": answer_record("[birch]", question="260312 - a"),       # another party's
                 "b": answer_record("[acme]", question="260312 - other"),   # another question's
                 "c": answer_record("[acme]", question="260312 - c").replace("zone: Work", "zone: Personal"),
                 "d": answer_record("[acme]", question="260312 - d").replace("type: answer", "type: note")}
        for name, text in cases.items():
            write(self.meetings / "raw" / "answers" / "260313 - lease.md", text)
            write(self.asked / ("260312 - %s.md" % name), wiki_question("zone: Work\nparties: [acme]\n" + record, status="answered"))
            found = self.messages("Wikis/Meetings/questions/260312 - %s.md" % name)
            self.assertIn(point, found, name)
            self.assertNotIn("birch", point)      # the wording names nothing; the cites-across-a-wall finding is the existing one
            if name != "a":
                self.assertEqual([point], found, name)
        write(self.meetings / "raw" / "answers" / "260313 - lease.md", answer_record("[acme]", question="260312 - e"))
        write(self.asked / "260312 - e.md", wiki_question("zone: Work\nparties: [acme]\n" + record, status="answered"))
        self.assertEqual([], self.messages("Wikis/Meetings/questions/260312 - e.md"))

    def test_a_question_in_a_subfolder_owns_a_record_that_links_its_path(self):
        write(self.meetings / "raw" / "answers" / "260313 - lease.md", answer_record("[acme]", question="sub/260312 - s").replace(
            "[[questions/sub/260312 - s]]", "[[questions/sub/260312 - s]]"))
        write(self.asked / "sub" / "260312 - s.md", wiki_question("zone: Work\nparties: [acme]\nanswer: \"[[raw/answers/260313 - lease]]\"\n",
                                                                  status="answered"))
        self.assertEqual([], self.messages("Wikis/Meetings/questions/sub/260312 - s.md"))

    def test_a_project_may_not_link_a_raw_answer_across_a_wall(self):
        write(self.meetings / "raw" / "answers" / "260313 - birch-lease.md", answer_record("[birch]").replace("zone: Work", "zone: Personal"))
        write(self.acme / "Threads" / "Pricing" / "Notes.md", "See [[260313 - birch-lease]].\n")
        self.assertFinds("walls", "error", "links [[260313 - birch-lease]], a reply of the Personal zone; that zone is walled and this file is in the Work zone", "Zones/Work/Acme Review/Threads/Pricing/Notes.md")

    def test_an_unfinished_raw_answer_is_unusable_and_warned_about(self):
        write(self.meetings / "raw" / "answers" / "260313 - floor.md", answer_record("[acme]").replace("zone: Work\n", ""))
        self.assertFinds("questions", "warning", None, "Wikis/Meetings/raw/answers/260313 - floor.md")
        write(self.acme / "Threads" / "Pricing" / "Notes.md", "See [[260313 - floor]].\n")
        self.assertFinds("walls", "error", "links [[260313 - floor]], a reply that names no zone, so nothing says whose it is")

    def test_a_raw_answer_with_a_frontmatter_read_two_ways_is_unfinished(self):
        text = answer_record("[acme]").replace("parties: [acme]\n", "parties: [acme]\nparties: [birch]\n")
        write(self.meetings / "raw" / "answers" / "260313 - floor.md", text)
        self.assertFinds("walls", "error", "frontmatter must be plain key: value lines")

    def test_a_project_may_not_link_a_question_across_a_wall(self):
        write(self.asked / "260312 - birch-lease.md", wiki_question("zone: Personal\nparties: [birch]\n",
                                                                     pages='["[[wiki/sources/260312-birch-kickoff]]"]'))
        write(self.acme / "Threads" / "Pricing" / "Notes.md", "See [[260312 - birch-lease]].\n")
        self.assertFinds("walls", "error", "links [[260312 - birch-lease]], a question of the Personal zone; that zone is walled and this file is in the Work zone", "Zones/Work/Acme Review/Threads/Pricing/Notes.md")

    def test_a_question_in_a_subfolder_or_named_apart_is_read_too(self):
        for name in ("answered/260312 - birch-lease.md", "_260312 - birch-lease.md"):
            with self.subTest(name=name):
                q = write(self.asked / name, wiki_question("zone: Personal\nparties: [birch]\n",
                                                          pages='["[[wiki/sources/260312-birch-kickoff]]"]'))
                link = Path(name).stem
                write(self.acme / "Threads" / "Pricing" / "Notes.md", "See [[%s]].\n" % link)
                self.assertFinds("walls", "error", "links [[%s]], a question of the Personal zone" % link,
                                 "Zones/Work/Acme Review/Threads/Pricing/Notes.md")
                q.unlink()

    def test_nor_an_unfinished_one(self):
        write(self.asked / "260312 - floor.md", wiki_question("parties: [acme]\n"))
        write(self.acme / "Threads" / "Pricing" / "Notes.md", "See [[260312 - floor]].\n")
        hit = self.assertFinds("walls", "error", "links [[260312 - floor]], a question that names no zone")
        self.assertEqual("A note in the Work zone uses a question with no zone", hit[0].ear)

    def test_the_wiki_lint_counts_no_question_as_a_page(self):
        import wiki_lint  # noqa: E402
        before = wiki_lint.lint(self.meetings)
        write(self.asked / "260312 - floor.md", wiki_question())
        self.assertEqual(before, wiki_lint.lint(self.meetings))

@unittest.skipUnless(HAVE_GIT, "git is not installed")
class TestRaw(CheckCase):
    def setUp(self):
        super().setUp()
        git_init(self.meetings)
        commit_all(self.meetings, "first ingest")
        self.record = self.meetings / "raw" / "260310-acme-kickoff.txt"

    def test_pass(self):
        write(self.meetings / "raw" / "inbox" / "260320-new.txt", "fresh\n")
        commit_all(self.meetings, "drop in inbox")
        (self.meetings / "raw" / "inbox" / "260320-new.txt").write_text("edited in the inbox\n")
        commit_all(self.meetings, "inbox edit")
        self.assertClean("raw")

    def test_committed_edit(self):
        self.record.write_text("Dana: we start Tuesday.\n")
        commit_all(self.meetings, "tidy")
        self.assertFinds("raw", "error", "edited", "Wikis/Meetings/raw/260310-acme-kickoff.txt")

    def test_uncommitted_edit(self):
        self.record.write_text("Dana: we start Tuesday.\n")
        self.assertFinds("raw", "error", "edited")

    def test_an_edit_in_a_subfolder(self):
        nested = self.meetings / "raw" / "2026" / "03" / "260311-acme-follow-up.txt"
        write(nested, "Dana: Tuesday.\n")
        commit_all(self.meetings, "file")
        nested.write_text("Dana: Wednesday.\n")
        self.assertFinds("raw", "error", "edited", "Wikis/Meetings/raw/2026/03/260311-acme-follow-up.txt")

    def test_deleted(self):
        self.record.unlink()
        commit_all(self.meetings, "remove")
        self.assertFinds("raw", "error", "deleted")

    def test_a_rename_alone_is_not_a_change(self):
        git(self.meetings, "mv", "raw/260310-acme-kickoff.txt", "raw/260310-acme-kick-off.txt")
        self.assertClean("raw")                                 # staged, not yet committed
        commit_all(self.meetings, "name corrected")
        self.assertClean("raw")

    def test_a_rename_with_an_edit_is_reported_under_the_new_name(self):
        self.record.write_text("".join("Dana: line %d of the call.\n" % n for n in range(1, 11)))
        commit_all(self.meetings, "full transcript")
        git(self.meetings, "mv", "raw/260310-acme-kickoff.txt", "raw/260310-acme-kick-off.txt")
        renamed = self.meetings / "raw" / "260310-acme-kick-off.txt"
        renamed.write_text(renamed.read_text().replace("line 5", "line five"))
        commit_all(self.meetings, "name corrected, and a line")
        hits = self.assertFinds("raw", "error", "edited")
        self.assertEqual(["Wikis/Meetings/raw/260310-acme-kick-off.txt"], [f.path for f in hits])

    def test_an_earlier_edit_follows_the_record_when_it_moves(self):
        self.record.write_text("Dana: we start Tuesday.\n")
        commit_all(self.meetings, "tidy")
        git(self.meetings, "mv", "raw/260310-acme-kickoff.txt", "raw/260310-acme-kick-off.txt")
        commit_all(self.meetings, "name corrected")
        hits = self.assertFinds("raw", "error", "edited")
        self.assertEqual(["Wikis/Meetings/raw/260310-acme-kick-off.txt"], [f.path for f in hits])

    def test_filed_out_of_the_inbox_is_not_a_change(self):
        write(self.meetings / "raw" / "inbox" / "call.txt", "".join("line %d\n" % n for n in range(10)))
        commit_all(self.meetings, "dropped in")
        git(self.meetings, "mv", "raw/inbox/call.txt", "raw/260320-acme-call.txt")
        filed = self.meetings / "raw" / "260320-acme-call.txt"
        filed.write_text(filed.read_text().replace("line 5", "line five"))
        commit_all(self.meetings, "filed")
        self.assertClean("raw")

    def test_a_record_fades_and_wakes_with_its_page(self):
        for grade in ("dormant", "archive"):
            (self.meetings / grade / "raw").mkdir(parents=True, exist_ok=True)
            moved = "%s/raw/260310-acme-kickoff.txt" % grade
            git(self.meetings, "mv", "raw/260310-acme-kickoff.txt", moved)
            self.assertClean("raw")                             # staged across the folders
            commit_all(self.meetings, "faded to " + grade)
            self.assertClean("raw")
            git(self.meetings, "mv", moved, "raw/260310-acme-kickoff.txt")
            commit_all(self.meetings, "woken")
            self.assertClean("raw")

    def test_a_faded_record_stays_protected(self):
        (self.meetings / "dormant" / "raw").mkdir(parents=True)
        (self.meetings / "archive" / "raw").mkdir(parents=True)
        nested = write(self.meetings / "raw" / "2026" / "03" / "260311-acme-follow-up.txt", "Dana: Tuesday.\n")
        commit_all(self.meetings, "file")
        git(self.meetings, "mv", "raw/260310-acme-kickoff.txt", "dormant/raw/260310-acme-kickoff.txt")
        (self.meetings / "archive" / "raw" / "2026" / "03").mkdir(parents=True)
        git(self.meetings, "mv", "raw/2026/03/260311-acme-follow-up.txt", "archive/raw/2026/03/260311-acme-follow-up.txt")
        commit_all(self.meetings, "faded")
        self.assertFalse(nested.exists())
        (self.meetings / "dormant" / "raw" / "260310-acme-kickoff.txt").write_text("Dana: we start Tuesday.\n")
        (self.meetings / "archive" / "raw" / "2026" / "03" / "260311-acme-follow-up.txt").unlink()
        self.assertFinds("raw", "error", "edited", "Wikis/Meetings/dormant/raw/260310-acme-kickoff.txt")
        self.assertFinds("raw", "error", "deleted", "Wikis/Meetings/archive/raw/2026/03/260311-acme-follow-up.txt")
        commit_all(self.meetings, "tidied")
        self.assertFinds("raw", "error", "edited", "Wikis/Meetings/dormant/raw/260310-acme-kickoff.txt")
        self.assertFinds("raw", "error", "deleted", "Wikis/Meetings/archive/raw/2026/03/260311-acme-follow-up.txt")

    def test_not_a_repo_is_skipped(self):
        shutil.rmtree(self.meetings / ".git")
        self.record.write_text("changed\n")
        self.assertClean("raw")


CALL = "".join("Dana: line %d of the call.\n" % n for n in range(1, 21))
EDIT = CALL.replace("line 5 ", "line five ")
OTHER = "".join("Lee: another record, line %d.\n" % n for n in range(1, 21))


@unittest.skipUnless(HAVE_GIT, "git is not installed")
class TestRawRestored(CheckCase):
    """#1076: a raw record is what it is now against its first commit, whatever happened in between."""

    def setUp(self):
        super().setUp()
        self.knowledge = self.root / "Wikis" / "Knowledge"
        for wiki in (self.meetings, self.knowledge):
            git_init(wiki)
            write(wiki / "raw" / "inbox" / ".gitkeep", "")
            commit_all(wiki, "first ingest")

    def start(self, wiki, top):
        """A round in the folder `top` of `wiki`, with words of its own: a record is never taken for another round's."""
        self.wiki, self.top = wiki, top
        self.call, self.edit, self.other = (text + "In %s.\n" % top for text in (CALL, EDIT, OTHER))

    def each(self):
        """One round for each wiki, with the last step committed and not."""
        for wiki in (self.meetings, self.knowledge):
            for committed in (True, False):
                self.n = getattr(self, "n", 0) + 1
                self.start(wiki, "raw/r%d/" % self.n)
                self.round = "%s, %s" % (wiki.name, "committed" if committed else "not committed")
                yield lambda: commit_all(wiki, "last step") if committed else None
                commit_all(wiki, "end of the round")

    def put(self, name, text=None, commit=True):
        path = write(self.wiki / self.top / name, self.call if text is None else text)
        if commit:
            commit_all(self.wiki, "put " + name.replace("\n", " "))
        return path

    def drop(self, name):
        (self.wiki / self.top / name).unlink()
        commit_all(self.wiki, "drop")

    def says(self, expected, top=None):
        top = "Wikis/%s/%s" % (self.wiki.name, top or self.top)
        found = {unicodedata.normalize("NFC", f.path[len(top):]): f.message.split(" after ")[0][len("raw record "):]
                 for f in check.check_raw(check.discover(self.root)) if f.path.startswith(top)}
        self.assertEqual({unicodedata.normalize("NFC", n): how for n, how in expected.items()}, found, getattr(self, "round", ""))

    def test_deleted_and_restored(self):
        for last in self.each():
            self.put("call.txt")
            self.drop("call.txt")
            self.says({"call.txt": "deleted"})
            self.put("call.txt", commit=False)
            last()
            self.says({})

    def test_edited_and_put_back(self):
        for last in self.each():
            self.put("call.txt")
            self.put("call.txt", self.edit)
            self.says({"call.txt": "edited"})
            self.put("call.txt", commit=False)
            last()
            self.says({})
            self.put("call.txt", self.edit)                     # and edited once more
            self.says({"call.txt": "edited"})
            self.put("call.txt")
            git(self.wiki, "update-index", "--assume-unchanged", self.top + "call.txt")
            self.put("call.txt", self.edit, commit=False)       # an edit git is told not to look for
            self.says({"call.txt": "edited"})

    def test_it_came_back_with_other_content(self):
        for last in self.each():
            # An edit, and another record in its place.
            for name, text in (("call.txt", self.edit), ("memo.txt", self.other)):
                self.put(name)
                self.drop(name)
                self.put(name, text, commit=False)
            last()
            self.says({"call.txt": "edited", "memo.txt": "edited"})
            commit_all(self.wiki, "came back")
            self.put("call.txt", commit=False)
            self.says({"memo.txt": "edited"})                   # the first is right again

    def test_a_record_that_is_missing(self):
        for last in self.each():
            self.put("call.txt")
            self.put("call.txt", self.edit)
            (self.wiki / self.top / "call.txt").unlink()
            last()
            self.says({"call.txt": "deleted"})

    def test_renamed_and_edited_then_the_edit_taken_back(self):
        for last in self.each():
            self.put("call.txt")
            git(self.wiki, "mv", self.top + "call.txt", self.top + "kick-off.txt")
            self.put("kick-off.txt", self.edit)
            self.says({"kick-off.txt": "edited"})
            self.put("kick-off.txt", commit=False)
            last()
            self.says({})

    def test_moved_to_the_archive_edited_and_put_back(self):
        for last in self.each():
            self.put("call.txt")
            away = "archive/" + self.top
            (self.wiki / away).mkdir(parents=True)
            git(self.wiki, "mv", self.top + "call.txt", away + "call.txt")
            commit_all(self.wiki, "faded")
            write(self.wiki / away / "call.txt", self.edit)
            commit_all(self.wiki, "edited there")
            self.says({"call.txt": "edited"}, away)
            write(self.wiki / away / "call.txt", self.call)
            last()
            self.says({}, away)
            self.says({})

    def test_restored_under_another_name(self):
        for last in self.each():
            self.put("call.txt")
            self.drop("call.txt")
            self.put("kick-off.txt", commit=False)
            last()
            self.says({})
            commit_all(self.wiki, "restored")
            self.put("kick-off.txt", self.edit)                 # the one that stands for it is changed
            self.says({"call.txt": "deleted", "kick-off.txt": "edited"})

    def test_of_two_records_alike_one_is_deleted(self):
        for last in self.each():
            self.put("a.txt")
            self.put("b.txt")
            (self.wiki / self.top / "a.txt").unlink()
            last()
            self.says({"a.txt": "deleted"})
            commit_all(self.wiki, "gone")
            self.drop("b.txt")
            self.put("b.txt", commit=False)                     # b is back, and stands for itself alone
            self.says({"a.txt": "deleted"})
            self.put("c.txt", commit=False)                     # this one stands for a
            self.says({})

    def test_a_record_moved_onto_the_name_of_a_deleted_one(self):
        for last in self.each():
            self.put("a.txt")
            self.put("b.txt")
            self.drop("b.txt")
            git(self.wiki, "mv", self.top + "a.txt", self.top + "b.txt")
            last()
            self.says({"b.txt": "deleted"})

    def test_moved_back_into_the_inbox_it_is_no_record(self):
        for last in self.each():
            self.put("call.txt")
            git(self.wiki, "mv", self.top + "call.txt", "raw/inbox/call%d.txt" % self.n)
            last()
            self.says({"call.txt": "deleted"})
            commit_all(self.wiki, "put back")
            write(self.wiki / "raw" / "inbox" / ("call%d.txt" % self.n), self.edit)
            commit_all(self.wiki, "edited in the inbox")
            git(self.wiki, "mv", "raw/inbox/call%d.txt" % self.n, self.top + "call.txt")
            self.says({"call.txt": "edited"})
            self.put("call.txt")
            self.says({})

    def test_filed_out_of_the_inbox_its_first_content_is_the_filed_one(self):
        for last in self.each():
            write(self.wiki / "raw" / "inbox" / "new.txt", self.call)
            commit_all(self.wiki, "dropped in")
            (self.wiki / self.top).mkdir(parents=True)
            git(self.wiki, "mv", "raw/inbox/new.txt", self.top + "call.txt")
            self.put("call.txt", self.edit)
            self.says({})
            self.put("call.txt", commit=False)                  # what the inbox held, not what was filed
            last()
            self.says({"call.txt": "edited"})
            self.put("call.txt", self.edit, commit=False)
            self.says({})

    def test_born_or_changed_in_a_merge(self):
        for last in self.each():
            main = git(self.wiki, "rev-parse", "--abbrev-ref", "HEAD").strip()
            self.put("old.txt")
            git(self.wiki, "checkout", "-q", "-b", "side%d" % self.n)
            self.put("side.txt", self.other)
            git(self.wiki, "checkout", "-q", main)
            self.put("main.txt", self.other + "main\n")
            git(self.wiki, "merge", "-q", "--no-commit", "--no-ff", "side%d" % self.n)
            self.put("call.txt", commit=False)
            self.put("old.txt", self.edit)                           # the merge commit itself
            self.says({"old.txt": "edited"})
            self.put("call.txt", self.edit)
            self.put("old.txt", self.other)
            self.put("old.txt", self.edit, commit=False)             # as the merge left it: still not its first content
            self.says({"call.txt": "edited", "old.txt": "edited"})
            self.put("call.txt", commit=False)
            self.put("old.txt", commit=False)
            last()
            self.says({})

    def test_the_mode_or_the_line_endings_alone(self):
        for last in self.each():
            path = self.put("call.txt")
            path.chmod(0o755)
            last()
            self.says({})
            commit_all(self.wiki, "mode")
            self.put("call.txt", self.edit)
            write(self.wiki / ".gitattributes", "*.txt text\n")
            path.write_bytes(self.call.replace("\n", "\r\n").encode())
            last()
            self.says({})                                       # git stores what it stored
            write(self.wiki / ".gitattributes", "")
            self.says({"call.txt": "edited"})                   # here the line endings are content

    def test_line_endings_git_keeps_as_they_are(self):
        for last in self.each():
            path = self.put("call.txt", "")
            path.write_bytes(self.call.replace("\n", "\r\n").encode())
            commit_all(self.wiki, "no first content yet")
            crlf = self.put("memo.txt", "").with_name("minutes.txt")
            crlf.write_bytes(self.call.replace("\n", "\r\n").encode())
            commit_all(self.wiki, "a record with its own line endings")
            crlf.unlink()
            commit_all(self.wiki, "gone")
            git(self.wiki, "config", "core.autocrlf", "true")
            crlf.write_bytes(self.call.replace("\n", "\r\n").encode())
            self.says({"call.txt": "edited"})
            git(self.wiki, "config", "core.autocrlf", "false")

    def test_a_filter_of_the_users_own_hides_no_edit(self):
        for last in self.each():
            self.put("call.txt")
            self.put("call.txt", self.edit)
            first = self.wiki.parent / ("first%d.txt" % self.n)
            write(first, self.call)
            git(self.wiki, "config", "filter.same.clean", "cat '%s'" % first)
            write(self.wiki / ".gitattributes", "*.txt filter=same\n")     # git would store the first content again
            self.says({"call.txt": "edited"})
            git(self.wiki, "config", "filter.same.clean", "tr a-z A-Z")     # and one that always changes what is stored
            self.put("memo.txt")
            self.put("memo.txt", self.edit)
            self.says({"call.txt": "edited", "memo.txt": "edited"})
            self.put("memo.txt")                            # as it was; what a filter makes of it is not trusted
            self.says({"call.txt": "edited", "memo.txt": "edited"})
            write(self.wiki / ".gitattributes", "")

    def test_words_that_git_itself_rewrites_hide_no_edit(self):
        for last in self.each():
            self.put("call.txt", self.call + "$Id$\n")
            self.put("call.txt", self.call + "$Id: Lee said no, not Dana $\n")
            self.put("memo.txt", self.call + "caff\u00e8\n")
            (self.wiki / self.top / "memo.txt").write_bytes((self.call + "caff\u00e8\n").encode("latin-1"))
            commit_all(self.wiki, "other bytes")
            write(self.wiki / ".gitattributes", "call.txt ident\nmemo.txt working-tree-encoding=ISO-8859-1\n")
            last()
            self.says({"call.txt": "edited", "memo.txt": "edited"})
            write(self.wiki / ".gitattributes", "")

    def test_a_restore_where_git_writes_other_line_endings(self):
        for last in self.each():
            write(self.wiki / ".gitattributes", "*.txt text eol=crlf\n")
            path = self.put("call.txt")
            self.put("call.txt", self.edit)
            path.write_bytes(self.call.replace("\n", "\r\n").encode())
            last()
            self.says({})
            write(self.wiki / ".gitattributes", "")

    def test_a_link_in_the_place_of_a_record(self):
        for last in self.each():
            path = self.put("call.txt")
            self.put("copy.txt", self.other)
            write(self.wiki / "elsewhere.txt", self.call)
            path.unlink()
            path.symlink_to(self.wiki / "elsewhere.txt")        # the same words, in a file no one protects
            last()
            self.says({"call.txt": "edited"})
            path.unlink()
            self.put("call.txt", commit=False)
            self.says({})
            path.unlink()
            path.symlink_to("copy.txt")
            commit_all(self.wiki, "a link again")
            self.says({"call.txt": "edited"})

    def test_a_folder_that_is_a_link_holds_no_record(self):
        for last in self.each():
            self.put("2026/call.txt")
            away = self.wiki / ("away%d" % self.n)
            os.rename(str(self.wiki / self.top / "2026"), str(away))
            (self.wiki / self.top / "2026").symlink_to(away)
            last()
            self.says({"2026/call.txt": "deleted"})

    def test_names_with_a_space_a_line_break_a_quote_and_accents(self):
        names = ["the call.txt", "the\ncall.txt", '"quoted" \\ call.txt', "caff\u00e8.txt", "cafe\u0301.txt"]
        for last in self.each():
            for name in names:
                self.put(name, name + self.call)
            for name in names:
                self.drop(name)
            self.says({name: "deleted" for name in names})
            for name in names:
                self.put(name, name + self.call, commit=False)
            last()
            self.says({})

    def test_staged_but_not_on_the_disk_and_the_reverse(self):
        for last in self.each():
            path = self.put("call.txt")
            self.drop("call.txt")
            self.put("call.txt", commit=False)
            git(self.wiki, "add", "-A")
            path.unlink()
            self.says({"call.txt": "deleted"})                  # staged only
            git(self.wiki, "rm", "-q", "--cached", self.top + "call.txt")
            self.put("call.txt", commit=False)
            self.says({})                                       # on the disk only
            write(self.wiki / ".gitignore", self.top + "\n")
            self.says({"call.txt": "deleted"})                  # and git would never take it in
            write(self.wiki / ".gitignore", "")

    def test_a_shallow_clone_does_not_know_what_came_before(self):
        for wiki in (self.meetings, self.knowledge):
            self.start(wiki, "raw/s/")
            self.put("call.txt", self.edit)
            self.put("call.txt")
            away = self.root / "Wikis" / (wiki.name + "-full")
            os.rename(str(wiki), str(away))
            git(self.root, "clone", "-q", "--depth", "1", "file://" + str(away), str(wiki))
            shutil.rmtree(str(away))
            self.says({})                                       # as before: nothing changed since
            self.put("new.txt", self.other)
            for name in ("call.txt", "new.txt"):
                text = (wiki / self.top / name).read_text()
                self.put(name, self.edit)
                self.put(name, text)
            self.says({"call.txt": "edited"})                   # its first content is cut off; the other's is there

    def test_a_repository_with_no_commit(self):
        shutil.rmtree(str(self.meetings / ".git"))
        git_init(self.meetings)
        self.start(self.meetings, "raw/")
        self.says({})
        git(self.meetings, "add", "-A")
        self.says({})

    def test_when_git_cannot_say_the_finding_stays(self):
        self.start(self.meetings, "raw/g/")
        self.put("call.txt")
        self.put("call.txt", self.edit)
        self.put("call.txt")
        self.says({})
        real = subprocess.run

        def run(args, *a, **k):
            if "hash-object" in args:
                raise OSError("no such program")
            return real(args, *a, **k)
        with mock.patch.object(check.subprocess, "run", side_effect=run):
            self.says({"call.txt": "edited"})

    def test_every_record_of_a_wiki_is_deleted_with_its_folder(self):
        self.start(self.knowledge, "raw/w/")
        self.put("call.txt")
        shutil.rmtree(str(self.knowledge / "raw"))
        self.says({"call.txt": "deleted"})
        commit_all(self.knowledge, "all gone")
        self.says({"call.txt": "deleted"})

    def accept(self, name, commit="HEAD"):
        sha = git(self.wiki, "rev-parse", commit).strip()
        write(self.root / "System" / "garrick-checks.json",
              json.dumps({"raw-accepted": {"Wikis/%s/%s%s" % (self.wiki.name, self.top, name): sha}}))

    def test_an_accepted_change_is_what_the_record_is_compared_with(self):
        for last in self.each():
            self.put("call.txt")
            self.put("call.txt", self.edit)
            self.accept("call.txt")
            self.says({})
            self.put("call.txt", self.other, commit=False)
            last()
            self.says({"call.txt": "edited"})
            self.put("call.txt")                                # its first content, which is not the accepted one
            self.says({"call.txt": "edited"})
            self.put("call.txt", self.edit, commit=False)
            last()
            self.says({})
            self.drop("call.txt")
            self.says({"call.txt": "deleted"})
            self.put("call.txt", self.edit, commit=False)
            last()
            self.says({})

    def test_an_accepted_deletion(self):
        for last in self.each():
            self.put("call.txt")
            self.drop("call.txt")
            self.accept("call.txt")
            self.says({})
            self.put("call.txt", self.other)
            self.says({})                                       # as before: nothing changed after the accepted commit
            self.put("call.txt", self.edit)
            self.put("call.txt", self.other, commit=False)
            last()
            self.says({"call.txt": "edited"})                   # the accepted commit holds nothing to compare with

    def test_an_accepted_commit_git_does_not_know(self):
        self.start(self.meetings, "raw/u/")
        self.put("call.txt")
        write(self.root / "System" / "garrick-checks.json",
              json.dumps({"raw-accepted": {"Wikis/Meetings/raw/u/call.txt": "0123abc"}}))
        self.assertClean("raw")                                 # nothing changed, so nothing was accepted
        self.put("call.txt", self.edit)
        self.assertFinds("raw", "warning", "git does not know")
        self.assertFinds("raw", "error", "edited")
        self.put("call.txt")
        hits = self.assertFinds("raw", "warning", "git does not know")
        self.assertEqual(["warning"], [f.severity for f in hits])


class TestTextReport(CheckCase):
    def test_grouped_with_count(self):
        write(self.work / "CLAUDE.md", "x")
        write(self.acme / "Deliverables" / "memo.md", "x")
        text = check.report_text(check.run_checks(self.root), self.root)
        self.assertIn("Instruction files\n  error   Zones/Work/CLAUDE.md:", text)
        self.assertIn("Deliverables\n  warning Zones/Work/Acme Review/Deliverables/memo.md:", text)
        self.assertTrue(text.rstrip().endswith("1 error, 1 warning."))

    def test_ear_many_groups_stays_three_sentences(self):
        write(self.work / "CLAUDE.md", "x")
        write(self.acme / "Deliverables" / "memo.md", "x")
        write(self.acme / "Threads" / "Pricing" / "Benchmarks.md", "[[260312-birch-kickoff]]\n")
        write(self.meetings / "wiki" / "sources" / "260315-call.md", meeting_page(zone=None))
        text = check.report_ear(check.run_checks(self.root))
        self.assertEqual(3, text.count("."), text)
        self.assertTrue(text.startswith("Two problems and two warnings."), text)


class TestAppBehind(CheckCase):
    """A1's line (#933): the check reports an installed Garrick.app older than System/status/app/, with app_hash.py's
    line and command, and is silent when the app's stamp matches. It looks only in the folders the test gives."""

    def setUp(self):
        super().setUp()
        import app_hash
        import plistlib
        self.app_hash, self.plistlib = app_hash, plistlib
        folder = self.root / "System" / "status" / "app"
        for name in app_hash.ALWAYS:                    # sources.txt, the build script, the finder: what the hash reads
            write(folder / name, "// %s\n" % name)
        write(folder / "sources.txt", "Main.swift\n")
        write(folder / "Main.swift", "// main\n")
        self.apps = Path(self._tmp.name).resolve() / "Applications"
        patch = mock.patch.object(check, "APP_FOLDERS", [self.apps])
        patch.start()
        self.addCleanup(patch.stop)

    def app(self, built):
        info = self.apps / "Garrick.app" / "Contents" / "Info.plist"
        info.parent.mkdir(parents=True, exist_ok=True)
        info.write_bytes(self.plistlib.dumps({"CFBundleIdentifier": "local.garrick.status", "GarrickWorkspace": str(self.root),
                                              "GarrickAppHash": built}))

    def behind(self):
        return [f for f in self.findings("extras") if f.path == "System/status/app"]

    def test_an_app_built_from_older_code_is_reported_with_the_command(self):
        self.app("0" * 64)
        found = self.behind()
        self.assertEqual(1, len(found))
        self.assertEqual("warning", found[0].severity)
        self.assertIn("Garrick.app is older than its code", found[0].message)
        self.assertIn(self.app_hash.ALWAYS[1], found[0].message)           # the command builds the app again

    def test_an_app_whose_stamp_matches_is_silent(self):
        self.app(self.app_hash.source_hash(self.root / "System" / "status" / "app"))
        self.assertEqual([], self.behind())

    def test_no_app_installed_is_silent_and_the_real_folders_are_never_read(self):
        seen = []
        real = self.app_hash.installed_apps

        def spy(root, folders=None):
            seen.append(folders)
            return real(root, folders)

        with mock.patch.object(self.app_hash, "installed_apps", spy):
            self.assertEqual([], self.behind())
        self.assertEqual([[self.apps]], seen)


if __name__ == "__main__":
    unittest.main()
