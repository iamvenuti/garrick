"""Tests for the first-run setup: System/tools/probe.py, and the check that a
thread's resume point is more than the template's prompts.

    python3 -m unittest discover -s tests

Each workspace is a real install in a temporary folder, with HOME and git's
global config pointed at temporary files. The apps the probe looks for are
fake .app folders, so the result does not depend on the Mac running the tests.
"""

import importlib.util
import json
import os
os.environ["GARRICK_NO_OUTSIDE"] = "1"   # no install or update started here reaches this Mac's home (H1)
import plistlib
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True

REPO = Path(__file__).resolve().parent.parent
INSTALL = REPO / "install.py"
EXAMPLE = REPO / "examples" / "acme.json"
PROBE = REPO / "template" / "System" / "tools" / "probe.py"
sys.path.insert(0, str(REPO / "template" / "System" / "tools"))


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


probe = load(PROBE, "garrick_probe")


def fake_app(folder, name, bundle=None):
    app = folder / (name + ".app")
    (app / "Contents").mkdir(parents=True)
    if bundle:
        with (app / "Contents" / "Info.plist").open("wb") as f:
            plistlib.dump({"CFBundleIdentifier": bundle}, f)
    return app


class Installed(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name).resolve()
        (base / "home").mkdir()
        gitconfig = base / "gitconfig"
        # maintenance.auto off: a new workspace has enough files for git to pack them in the background, still writing at tearDown.
        gitconfig.write_text("[user]\n\tname = Test Runner\n\temail = test@example.invalid\n"
                             "[commit]\n\tgpgsign = false\n[maintenance]\n\tauto = false\n")
        # GARRICK_INSTALL_NO_PAGE: the status page is put in place, not built (#208);
        # GARRICK_CALLER_BUILDS_PAGE: scaffold.py starts no build of it in the background (#243).
        self.env = dict(os.environ, HOME=str(base / "home"), GIT_CONFIG_GLOBAL=str(gitconfig),
                        GIT_CONFIG_NOSYSTEM="1", PYTHONDONTWRITEBYTECODE="1", GARRICK_INSTALL_NO_PAGE="1",
                        GARRICK_CALLER_BUILDS_PAGE="1")
        self.patch = mock.patch.dict(os.environ, self.env)
        self.patch.start()
        self.base = base
        self.root = base / "ws"
        r = subprocess.run([sys.executable, str(INSTALL), "--config", str(EXAMPLE), "--target", str(self.root)],
                           capture_output=True, text=True, env=self.env)
        self.assertEqual(0, r.returncode, r.stderr)

    def tearDown(self):
        self.patch.stop()
        self.tmp.cleanup()

    def run_tool(self, name, *args):
        return subprocess.run([sys.executable, str(self.root / "System" / "tools" / name), *args],
                              capture_output=True, text=True, env=self.env, cwd=str(self.root))


class TestTheHandOver(unittest.TestCase):
    """Setup always ends with work (#1043): step 7 looks at the projects alone."""

    def test_no_project_gets_the_short_way_whether_or_not_a_party_is_known(self):
        text = (REPO / "template" / "System" / "skills" / "setup" / "SKILL.md").read_text(encoding="utf-8")
        step = " ".join(text.split("7. **Hand over.**", 1)[1].split("\n## ", 1)[0].split())
        first = step.split("- ", 2)[1]
        self.assertIn("No projects yet, whether or not", first)
        self.assertIn("short way first", first)
        self.assertNotIn("No parties", step)


class TestTheShortSetup(unittest.TestCase):
    """Setup asks one thing (#1044), and what it runs on the first day is allowed by the installer's rules."""

    def setUp(self):
        self.text = (REPO / "template" / "System" / "skills" / "setup" / "SKILL.md").read_text(encoding="utf-8")
        self.day = self.text.split('## "Set up Garrick"', 1)[1].split("\n## ", 1)[0]

    def part(self, start, end):
        return self.day[self.day.index(start):self.day.index(end)]

    def test_one_question_and_the_rest_under_what_else(self):
        asked = self.part("3. **Ask one thing**", "4. **Write")
        self.assertEqual(1, asked.count("?"), asked)
        self.assertIn("type, dictate, or talk and listen", " ".join(asked.split()))
        first = self.part("Run each command", "5. **Fix what is missing")
        for moved in ("cleanupPeriodDays", "zone guard", "notifications.py", "desk.py",
                      "Tell me when a new", "install.py --allowlist"):
            self.assertNotIn(moved, first, moved)
        rest = self.text.split('## "What else can Garrick do"', 1)[1].split("\n## ", 1)[0]
        for moved in ("cleanupPeriodDays", "zone guard", "notifications.py hooks --install", "desk.py",
                      "Tell me when a new", "install.py --allowlist", "extra_manifest.py list"):
            self.assertIn(moved, " ".join(rest.split()), moved)
        self.assertIn('"what else can Garrick do"', self.text.split("---", 2)[1].replace("\n  ", " "))

    def test_what_else_is_one_message_and_asks_only_about_what_was_picked(self):
        """#1073: one list, one line each, what costs and what sends on the line; remote access by name only; not picked is not a no."""
        rest = self.text.split('## "What else can Garrick do"', 1)[1].split("\n## ", 1)[0]
        said = " ".join(rest.split())
        for needle in ("**Answer in one message**", "Explain and ask about only what they picked", "each with its own yes",
                       "**Leave out remote access.**", "only when the user asks for it by name", "**What they did not pick is not a *no*.**",
                       '"not asked"', "**For a user who is listening**", "say the first three that apply",
                       "In Codex: the notice after a long turn, and nothing else", "whose `requires.extras` are installed",
                       "All three are free, and nothing leaves this Mac", "Codex has no event for a session that waits"):
            self.assertIn(needle, said, needle)
        self.assertNotIn("one per turn", said)
        rows = [l.split("|") for l in rest.splitlines() if l.startswith("| ") and not l.startswith("| Where")]
        self.assertGreaterEqual(len(rows), 6)
        for row in rows:        # each line says what leaves this Mac, but the cmux one, which chooses between two programs already here
            self.assertTrue(re.search("leaves this Mac|sends|cmux tab", row[2]), row[2])

    def test_it_asks_and_records_nothing_about_another_notes_app(self):
        """#1063: the one phrase left is the trigger a user may still say, and it has an answer that writes no line of its own."""
        header, body = self.text.split("---", 2)[1:]
        self.assertIn('"I\'ve installed Obsidian"', header)
        self.assertNotIn("obsidian", body.lower())
        self.assertNotIn("Notes in", body)
        answer = " ".join(body.split('## "I\'ve installed <a tool>"', 1)[1].split("\n## ", 1)[0].split())
        for said in ("Run the probe again", "needs nothing set up", "Markdown files", "does not apply the walls"):
            self.assertIn(said, answer)

    def test_what_is_still_said_on_the_first_day(self):
        fixes = self.part("5. **Fix what is missing", "6. **Offer the Mac app**")
        for said in ("git has no name or address", "git skips the wall check"):
            self.assertIn(said, fixes)

    def test_every_command_of_the_first_day_has_the_form_of_a_rule(self):
        # Steps 5 and 6 change a setting or build the app, each on a yes of its own, so those may ask.
        first = self.part("Run each command", "5. **Fix what is missing") + self.day[self.day.index("7. **Hand over.**"):]
        commands = [c for c in re.findall(r"`([^`\n]+)`", first) if c.startswith(("python3 ", "git "))]
        self.assertEqual(3, len(commands), commands)
        rules = [r[len("Bash("):-len(":*)")] for r in load(INSTALL, "garrick_install_rules").claude_allow_rules(["Work", "Personal"])]
        for command in commands:
            self.assertTrue(any(command == r or command.startswith(r + " ") for r in rules), command)
            for chained in (";", "&&", "|", "<<"):
                self.assertNotIn(chained, command)


class TestFindApps(unittest.TestCase):
    def test_known_by_bundle_id_not_by_name(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            fake_app(folder, "Claude", "com.anthropic.claudefordesktop")
            fake_app(folder, "Codex", "com.openai.chat")       # not Codex, whatever its name
            fake_app(folder, "Obsidian")                       # no Info.plist: taken at its name
            found = probe.find_apps([folder])
            self.assertEqual({"claude", "obsidian"}, set(found))

    def test_nothing_found_is_said_plainly(self):
        found = {"macos": "15.0", "python": "3.9.6", "git": "git version 2.39.5", "apps": {}, "commands": {},
                 "git_identity": {"name": "", "email": "", "garrick_address": False}, "hooks_skipped": [],
                 "obsidian_vaults": [], "zones": []}
        said = probe.say(found)
        self.assertIn("Apps: none of Claude, Codex, ChatGPT, cmux or Obsidian.", said)
        self.assertIn("saving history will fail", said)


class TestProbe(Installed):
    def test_reads_this_workspace(self):
        apps = self.base / "Applications"
        apps.mkdir()
        fake_app(apps, "cmux", "com.cmuxterm.app")
        fake_app(apps, "Obsidian", "md.obsidian")
        (self.root / ".obsidian").mkdir()
        subprocess.run(["git", "-C", str(self.root / "Zones" / "Work"), "config", "core.hooksPath", "/elsewhere"],
                       check=True, env=self.env)
        bin_dir = self.base / "bin"
        bin_dir.mkdir()
        tool = bin_dir / "codex"
        tool.write_text("#!/bin/sh\n")
        tool.chmod(0o755)
        with mock.patch.object(probe, "app_folders", return_value=[apps]), \
                mock.patch.object(probe.sys, "platform", "darwin"):
            found = probe.probe(self.root, path=str(bin_dir))
        self.assertEqual({"cmux", "obsidian"}, set(found["apps"]))
        self.assertEqual({"codex"}, set(found["commands"]))
        self.assertEqual(["Zones/Work"], found["hooks_skipped"])
        self.assertEqual(["the workspace"], found["obsidian_vaults"])
        self.assertEqual(["Personal", "Work"], found["zones"])
        self.assertEqual("test@example.invalid", found["git_identity"]["email"])
        said = probe.say(found)
        self.assertIn("Apps: cmux, Obsidian.", said)
        self.assertIn("git skips the wall check in: Zones/Work.", said)

    def test_it_says_which_commands_are_allowed_here(self):
        # The setup skill asks about the allowance only where there is none.
        found = probe.probe(self.root)
        self.assertGreater(found["allow_rules"], 0)
        self.assertEqual(found["allow_rules"], found["allow_rules_garricks"])
        self.assertIn("Commands allowed here without asking: %d rules in .claude/settings.json, %d of them "
                      "Garrick's own." % (found["allow_rules"], found["allow_rules"]), probe.say(found))
        (self.root / ".claude" / "settings.json").unlink()
        found = probe.probe(self.root)
        self.assertEqual(0, found["allow_rules"])
        self.assertIn("No command is allowed here without asking", probe.say(found))

    def test_command_line_changes_nothing(self):
        before = subprocess.run(["git", "-C", str(self.root), "status", "--porcelain"], capture_output=True,
                                text=True, env=self.env).stdout
        r = self.run_tool("probe.py", "--json")
        self.assertEqual(0, r.returncode, r.stderr)
        self.assertIn("zones", json.loads(r.stdout))
        self.assertEqual(0, self.run_tool("probe.py").returncode)
        after = subprocess.run(["git", "-C", str(self.root), "status", "--porcelain"], capture_output=True,
                               text=True, env=self.env).stdout
        self.assertEqual(before, after)


class TestAnOlderSetupFile(Installed):
    def test_a_setup_file_with_the_old_line_still_works(self):
        """#1063: an older skill wrote a *Notes in Obsidian* line. Nothing reads it, and the check finds nothing in it."""
        note = self.root / "System" / "setup.md"
        note.write_text("# How I work here\n\nChecked 6 October 2026 by the setup skill. Say \"check my setup\" after installing or "
                        "removing a tool.\n\n- **Assistant**: Claude Code, in its desktop app.\n- **Replies**: typed.\n"
                        "- **Installed**: cmux, Obsidian.\n- **Notes in Obsidian**: yes, the workspace is a vault.\n", encoding="utf-8")
        (self.root / ".obsidian").mkdir()
        before = note.read_bytes()
        r = self.run_tool("check.py", "--root", str(self.root), "--json")
        self.assertEqual([], [f for f in json.loads(r.stdout)["findings"] if "setup.md" in f["path"]])
        self.assertEqual(0, self.run_tool("probe.py").returncode)
        self.assertEqual(before, note.read_bytes())


class TestResumePoints(Installed):
    def resume_findings(self):
        r = self.run_tool("check.py", "--root", str(self.root), "--json")
        return [f for f in json.loads(r.stdout)["findings"]
                if f["check"] == "resume" and "still the template's" in f["message"]]

    def test_a_thread_from_the_template_is_flagged_until_filled_in(self):
        r = self.run_tool("scaffold.py", "project", "--zone", "Work", "--name", "Acme", "--party", "acme",
                          "--thread", "Pricing")
        self.assertEqual(0, r.returncode, r.stderr)
        found = self.resume_findings()
        self.assertEqual(["Zones/Work/Acme/Threads/Pricing/Pricing.md"], [f["path"] for f in found])
        self.assertIn('say "wrap Pricing"', found[0]["message"])
        self.assertIn("next action", found[0]["message"])
        note = self.root / "Zones/Work/Acme/Threads/Pricing/Pricing.md"
        text = note.read_text()
        start = text.index("**Where it stands, <")
        end = text.index("\n---\n", start) + 1
        note.write_text(text[:start] + "**Where it stands, 6 October 2026.** First draft sent.\n\n"
                        "| | |\n|---|---|\n| Live artifact | none yet |\n| Rebuild with | nothing to rebuild |\n"
                        "| Next action | Sam: read Dana's answer |\n| Waiting on | Dana |\n| Deadline | none |\n\n"
                        + text[end:])
        self.assertEqual([], self.resume_findings())                  # a block without Keep in mind is whole

    def test_keep_in_mind_left_as_the_prompt_is_flagged(self):
        self.run_tool("scaffold.py", "project", "--zone", "Work", "--name", "Acme", "--party", "acme",
                      "--thread", "Pricing")
        note = self.root / "Zones/Work/Acme/Threads/Pricing/Pricing.md"
        text = note.read_text()
        self.assertIn("| Keep in mind | <", text)
        self.assertIn("small enough to start in two minutes", text)
        start = text.index("**Where it stands, <")
        end = text.index("| Keep in mind |", start)
        note.write_text(text[:start] + "**Where it stands, 6 October 2026.** First draft sent.\n\n"
                        "| | |\n|---|---|\n| Live artifact | none yet |\n| Rebuild with | nothing to rebuild |\n"
                        "| Next action | Sam: read Dana's answer |\n" + text[end:])
        text = note.read_text()
        for row in ("Waiting on", "Deadline"):
            text = text.replace(next(l for l in text.splitlines() if l.startswith("| %s |" % row)), "| %s | none |" % row)
        note.write_text(text)
        [found] = self.resume_findings()
        self.assertIn("keep in mind", found["message"].lower())

    def test_a_parked_thread_is_left_alone(self):
        self.run_tool("scaffold.py", "project", "--zone", "Work", "--name", "Acme", "--party", "acme",
                      "--thread", "Pricing")
        note = self.root / "Zones/Work/Acme/Threads/Pricing/Pricing.md"
        note.write_text(note.read_text().replace("status: active", "status: parked", 1))
        self.assertEqual([], self.resume_findings())


if __name__ == "__main__":
    unittest.main()
