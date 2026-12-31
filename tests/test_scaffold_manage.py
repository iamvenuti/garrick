"""Making, renaming, parking and deleting projects and threads: scaffold.py's
`--check`, `park`, `wake`, `rename` and `delete`, in a workspace the installer
made, each of them also run the way the status page runs it.

    python3 -m unittest discover -s tests
"""

from __future__ import annotations

import contextlib
import datetime
import io
import json
import shutil
import subprocess
import sys
import unittest
from unittest import mock

sys.dont_write_bytecode = True

from test_setup import Installed  # noqa: E402

import importlib.util  # noqa: E402
import os  # noqa: E402
from pathlib import Path  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("garrick_page_action_manage", str(REPO / "extras" / "status" / "page_action.py"))
pa = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(pa)


class ManageCase(Installed):
    def setUp(self):
        super().setUp()
        self.work = self.root / "Zones" / "Work"
        r = self.run_tool("scaffold.py", "project", "--zone", "Work", "--name", "Acme", "--party", "acme",
                          "--thread", "Pricing")
        self.assertEqual(0, r.returncode, r.stderr)
        r = self.run_tool("scaffold.py", "thread", "--zone", "Work", "--project", "Acme", "--name", "Freight")
        self.assertEqual(0, r.returncode, r.stderr)
        self.freight = self.work / "Acme" / "Threads" / "Freight" / "Freight.md"
        self.freight.write_text(self.freight.read_text() + "\nSee [[Pricing]] and [[Acme/Threads/Pricing/Pricing|Pricing]].\n")
        todo = self.work / "Todo.md"
        todo.write_text(todo.read_text().replace("## Inbox\n", "## Inbox\n\n- [ ] [[Pricing]]: call Dana 📅 2026-10-20\n"
                                                 "- [ ] [[Freight]]: send the lanes\n- [x] [[Freight]]: old one ✅ 2026-10-01\n", 1))
        self.commit("Acme set up")

    def git(self, *args):
        return subprocess.run(["git", *args], cwd=str(self.work), capture_output=True, text=True, env=self.env)

    def commit(self, message, hook=True):
        self.git("add", "-A")
        # hook=False: the fixture writes what the zone's wall hook would refuse, to test the move's own check.
        r = self.git("commit", "-q", "-m", message, *([] if hook else ["--no-verify"]))
        self.assertEqual(0, r.returncode, r.stderr + r.stdout)

    def scaffold(self, *args):
        return self.run_tool("scaffold.py", *args)


class TestParty(ManageCase):
    """`party`: the one step of setting work up that reaches outside the zone,
    and the one the user is asked about. It offers the tag, so nobody has to
    invent one; it runs again without writing a second row; and where two
    parties share a name it refuses in a question."""

    def root_git(self, *args):
        return subprocess.run(["git", *args], cwd=str(self.root), capture_output=True, text=True, env=self.env)

    def context(self):
        return (self.root / "System" / "context.md").read_text(encoding="utf-8")

    def test_check_on_a_new_party_offers_the_tag_and_writes_nothing(self):
        before = self.context()
        r = self.scaffold("party", "--name", "Cobalt Freight", "--zone", "Work", "--check")
        self.assertEqual(0, r.returncode, r.stderr)
        self.assertIn("Cobalt Freight is not a party yet, and the tag would be `cobalt`, in Work.", r.stdout)
        self.assertEqual(before, self.context())
        self.assertEqual("", self.root_git("status", "--porcelain").stdout)

    def test_check_on_a_known_party_names_its_tag_its_zone_and_its_project(self):
        """The listing is the code's, not the skill's prose: a project is found by
        its hub's `party:`, whatever the folder is called."""
        r = self.scaffold("party", "--name", "Acme Corp", "--check")
        self.assertEqual(0, r.returncode, r.stderr)
        self.assertIn("Acme Corp is already a party, `acme`, in Work, with the project Acme.", r.stdout)
        r = self.scaffold("party", "--name", "Birch & Co", "--check")
        self.assertEqual(0, r.returncode, r.stderr)
        self.assertIn("Birch & Co is already a party, `birch`, in Work, with no project yet.", r.stdout)

    def test_a_new_party_is_added_and_the_commit_left_to_the_caller(self):
        r = self.scaffold("--today", "2027-01-01", "party", "--name", "Cobalt Freight", "--zone", "Work", "--what", "Supplier")
        self.assertEqual(0, r.returncode, r.stderr)
        self.assertIn("Added Cobalt Freight to the Parties table in System/context.md, with the tag `cobalt`, "
                      "in Work.", r.stdout)
        self.assertIn("| Cobalt Freight | Supplier | Work | `cobalt` |  | 2027-01-01, user |", self.context())
        # The rows typed by hand are left exactly as they were; only the header gains the column (no Walled cell).
        self.assertIn("| Domains | Learned |", self.context())
        self.assertNotIn("|  |  |\n", self.context())
        # Left for the caller to commit, in the workspace's own repository.
        self.assertIn("System/context.md", self.root_git("status", "--porcelain").stdout)
        self.assertIn("Commit System/context.md on its own", r.stdout)
        self.assertIn("refused while the row is not there", r.stdout)

    def test_running_it_again_writes_no_second_row(self):
        """An onboarding picked up again: what it already did is found by re-reading,
        not by a state file of its own."""
        self.assertEqual(0, self.scaffold("party", "--name", "Cobalt Freight", "--zone", "Work",
                                          "--what", "Supplier").returncode)
        after = self.context()
        r = self.scaffold("party", "--name", "cobalt  freight", "--zone", "Work", "--what", "Supplier")
        self.assertEqual(0, r.returncode, r.stderr)
        self.assertIn("Cobalt Freight is already a party, `cobalt`, in Work", r.stdout)
        self.assertEqual(after, self.context())
        self.assertEqual(1, self.context().count("| Cobalt Freight |"))

    def test_the_project_is_refused_until_the_party_row_is_there(self):
        """The ordering the two repositories force: the row first, on its own."""
        r = self.scaffold("project", "--zone", "Work", "--name", "Cobalt Review", "--party", "cobalt",
                          "--thread", "Next Call")
        self.assertEqual(1, r.returncode)
        self.assertIn("not a party tag in System/context.md", r.stderr)
        self.assertFalse((self.work / "Cobalt Review").exists())
        self.assertEqual(0, self.scaffold("party", "--name", "Cobalt Freight", "--zone", "Work",
                                          "--what", "Supplier").returncode)
        r = self.scaffold("project", "--zone", "Work", "--name", "Cobalt Review", "--party", "cobalt",
                          "--thread", "Next Call")
        self.assertEqual(0, r.returncode, r.stderr)
        r = self.scaffold("party", "--name", "Cobalt Freight", "--check")
        self.assertIn("with the project Cobalt Review.", r.stdout)

    def test_a_second_capacity_gets_the_wider_tag_in_its_own_zone(self):
        self.assertEqual(0, self.scaffold("party", "--name", "Cobalt Freight", "--zone", "Work",
                                          "--what", "Supplier").returncode)
        r = self.scaffold("party", "--name", "Cobalt Freight", "--zone", "Personal", "--what", "Advisory client", "--also")
        self.assertEqual(0, r.returncode, r.stderr)
        self.assertIn("with the tag `cobalt-freight`, in Personal", r.stdout)
        self.assertNotIn("walled", r.stdout)                  # a party has no wall of its own: its zone has

    def test_asking_again_for_a_name_two_parties_share_is_not_a_question_any_more(self):
        """One company under two hats is two parties in two zones: the zone wall holds them apart, so the
        same-name refusal is gone. The name finds the first row, as any known party does."""
        for args in (("--name", "Cobalt Freight", "--zone", "Work", "--what", "Supplier"),
                     ("--name", "Cobalt Freight", "--zone", "Personal", "--what", "Client", "--also")):
            self.assertEqual(0, self.scaffold("party", *args).returncode)
        after = self.context()
        r = self.scaffold("party", "--name", "Cobalt Freight", "--zone", "Work", "--what", "Supplier")
        self.assertEqual(0, r.returncode, r.stderr)
        self.assertIn("is already a party", r.stdout)
        self.assertEqual(after, self.context())

    def test_what_it_refuses(self):
        for extra, said in (
            (["--name", "Cobalt Freight", "--what", "Supplier"],
             "Which zone is Cobalt Freight in? The zones are Personal, Work."),
            (["--name", "Cobalt Freight", "--zone", "Garden", "--what", "Supplier"],
             "There is no zone called Garden."),
            (["--name", "4Birch", "--zone", "Work", "--check"], 'No tag can be made from "4Birch"'),
            (["--name", "Cobalt Freight", "--zone", "Work", "--also"],
             "is not a party yet, so there is no first capacity for --also to stand beside"),
        ):
            before = self.context()
            r = self.scaffold("party", *extra)
            self.assertEqual(1, r.returncode, extra)
            self.assertIn(said, r.stderr)
            self.assertEqual(before, self.context())
        self.assertEqual("", self.root_git("status", "--porcelain").stdout)


class TestCheck(ManageCase):
    def test_check_says_whether_a_name_would_do_and_makes_nothing(self):
        r = self.scaffold("thread", "--zone", "Work", "--project", "Acme", "--name", "Renewal", "--check")
        self.assertEqual(0, r.returncode, r.stderr)
        self.assertIn("will do", r.stdout)
        self.assertFalse((self.work / "Acme" / "Threads" / "Renewal").exists())
        r = self.scaffold("thread", "--zone", "Work", "--project", "Acme", "--name", "Prising", "--check")
        self.assertEqual(1, r.returncode)
        self.assertIn("sounds too much like Pricing", r.stderr)
        r = self.scaffold("project", "--zone", "Work", "--name", "Birch", "--party", "birch", "--thread", "Q3_plan",
                          "--check")
        self.assertEqual(1, r.returncode)
        self.assertIn("will not work", r.stderr)
        self.assertFalse((self.work / "Birch").exists())
        self.assertEqual("", self.git("status", "--porcelain").stdout)


class TestNaming(ManageCase):
    """The three naming questions through the script: an ordinary business name
    is made, a name that does not say how it is said is asked about, and a
    sibling collision is a question the user answers."""

    def test_a_business_name_is_made_and_its_spoken_form_asked_for(self):
        r = self.scaffold("thread", "--zone", "Work", "--project", "Acme", "--name", "Q4 Planning")
        self.assertEqual(0, r.returncode, r.stderr)
        note = self.work / "Acme" / "Threads" / "Q4 Planning" / "Q4 Planning.md"
        self.assertTrue(note.is_file())
        self.assertNotIn("spoken:", note.read_text())
        self.assertIn("does not say how it is said", r.stdout)
        self.assertIn("What should be heard for it", r.stdout)

    def test_a_spoken_form_goes_into_the_note_under_the_title(self):
        r = self.scaffold("thread", "--zone", "Work", "--project", "Acme", "--name", "ISO 27001",
                          "--spoken", "I S O twenty seven thousand one")
        self.assertEqual(0, r.returncode, r.stderr)
        note = (self.work / "Acme" / "Threads" / "ISO 27001" / "ISO 27001.md").read_text()
        self.assertIn("title: ISO 27001\nspoken: I S O twenty seven thousand one\ntype: thread", note)
        self.assertNotIn("does not say how it is said", r.stdout)
        r = self.scaffold("project", "--zone", "Work", "--name", "Q4 Planning", "--party", "birch",
                          "--thread", "Audit", "--spoken", "fourth quarter planning")
        self.assertEqual(0, r.returncode, r.stderr)
        self.assertIn("spoken: fourth quarter planning",
                      (self.work / "Q4 Planning" / "Q4 Planning.md").read_text())

    def test_a_spoken_form_has_to_say_how_it_is_said_itself(self):
        r = self.scaffold("thread", "--zone", "Work", "--project", "Acme", "--name", "Q4 Planning",
                          "--spoken", "Q4 planning")
        self.assertEqual(1, r.returncode)
        self.assertIn("will not work as the spoken form", r.stderr)

    def test_a_sibling_collision_is_put_as_a_question(self):
        for extra, said in ((["--name", "Pricing"], "already has a thread called Pricing. Open it, or pick"),
                            (["--name", "pricing"], 'stored as "Pricing", and "pricing" would be the same folder'),
                            (["--name", "Prizing"], "Open Pricing, or pick a name that is easy to tell apart?")):
            r = self.scaffold("thread", "--zone", "Work", "--project", "Acme", *extra)
            self.assertEqual(1, r.returncode, extra)
            self.assertEqual(1, len(r.stderr.strip().splitlines()), r.stderr)
            self.assertIn(said, r.stderr)

    def test_two_spoken_forms_that_sound_alike_are_a_question_too(self):
        r = self.scaffold("thread", "--zone", "Work", "--project", "Acme", "--name", "Q4 Planning",
                          "--spoken", "freight")
        self.assertEqual(1, r.returncode)
        self.assertIn('("freight" and "Freight")', r.stderr)
        self.assertIn("Open Freight, or pick", r.stderr)

    def test_renaming_to_a_business_name_and_giving_it_a_form(self):
        r = self.scaffold("rename", "--zone", "Work", "--project", "Acme", "--thread", "Pricing",
                          "--to", "Q4 Pricing", "--spoken", "fourth quarter pricing")
        self.assertEqual(0, r.returncode, r.stderr)
        note = (self.work / "Acme" / "Threads" / "Q4 Pricing" / "Q4 Pricing.md").read_text()
        self.assertIn("title: Q4 Pricing\nspoken: fourth quarter pricing\n", note)
        r = self.scaffold("rename", "--zone", "Work", "--project", "Acme", "--thread", "Q4 Pricing",
                          "--to", "Renewal")
        self.assertEqual(0, r.returncode, r.stderr)
        note = (self.work / "Acme" / "Threads" / "Renewal" / "Renewal.md").read_text()
        self.assertNotIn("spoken:", note)


class TestInstructionNames(ManageCase):
    """#982: a note called Claude or Agents is a file an assistant reads as its instructions, so no name makes one."""

    NAMES = ("Claude", "claude", "CLAUDE", "Claude.local", "Agents", "AGENTS", "agents.Local", "\uff23\uff4c\uff41\uff55\uff44\uff45",
             "Cla\u200bude", "Agents\ufe0f", "\u2060Agents", "Claude. ", "Agents.")

    def notes(self):
        return sorted(p.relative_to(self.root).as_posix() for p in (self.root / "Zones").rglob("*") if ".git" not in p.parts)

    def refused(self, *args):
        before = self.notes()
        r = self.scaffold(*args)
        self.assertEqual(1, r.returncode, (args, r.stdout))
        self.assertIn("an assistant would read a note of that name as its instructions", r.stderr, args)
        self.assertEqual(before, self.notes())

    def test_every_command_that_takes_a_name_refuses_it(self):
        acme = ("--zone", "Work", "--project", "Acme")
        for name in self.NAMES:
            with self.subTest(name=ascii(name)):
                self.refused("thread", *acme, "--name", name)
                self.refused("project", "--zone", "Work", "--name", name)
                self.refused("project", "--zone", "Work", "--name", "Birch", "--thread", name)
                self.refused("rename", *acme, "--thread", "Pricing", "--to", name)
                self.refused("rename", *acme, "--to", name)
                self.refused("zone", "--name", name, "--holds", "travel")
                self.refused("thread", *acme, "--name", name, "--check")

    def test_a_name_that_only_holds_the_word_is_made(self):
        for name in ("Claude Rollout", "Agents and Brokers", "Travel Agents", "Claudette"):
            r = self.scaffold("thread", "--zone", "Work", "--project", "Acme", "--name", name, "--check")
            self.assertEqual(0, r.returncode, r.stderr)

    def old_thread(self):
        """A thread an earlier release let through."""
        threads = self.work / "Acme" / "Threads"
        shutil.copytree(str(threads / "Freight"), str(threads / "Claude"))
        (threads / "Claude" / "Freight.md").rename(threads / "Claude" / "Claude.md")
        note = threads / "Claude" / "Claude.md"
        note.write_text(note.read_text().replace("Freight", "Claude"))
        self.commit("an old thread")
        return threads

    def test_a_thread_that_has_the_name_moves_nowhere_with_it_and_can_be_renamed(self):
        threads = self.old_thread()
        r = self.scaffold("project", "--zone", "Work", "--name", "Apex", "--party", "acme", "--thread", "Kickoff")
        self.assertEqual(0, r.returncode, r.stderr)
        self.commit("Apex")
        self.refused("move", "--zone", "Work", "--project", "Acme", "--thread", "Claude", "--to", "Apex")
        r = self.scaffold("rename", "--zone", "Work", "--project", "Acme", "--thread", "Claude", "--to", "Assistants")
        self.assertEqual(0, r.returncode, r.stderr)
        self.assertTrue((threads / "Assistants" / "Assistants.md").is_file())

    def test_the_page_refuses_it_too(self):
        os.environ["GARRICK_JOBS_DIR"] = str(self.base / "jobs")
        before = self.notes()
        for req in (dict(verb="new-project", zone="Work", name="Claude"), dict(verb="new-project", zone="Work", name="Birch", thread="Agents"),
                    dict(verb="new-thread", zone="Work", project="Acme", name="Claude"),
                    dict(verb="rename", zone="Work", project="Acme", thread="Pricing", to="agents"),
                    dict(verb="check-name", kind="thread", zone="Work", project="Acme", name="Claude"),
                    dict(verb="check-name", kind="rename", zone="Work", project="Acme", thread="Pricing", to="Claude")):
            with self.assertRaises(pa.Refused) as caught:
                pa.act(self.root, req)
            self.assertIn("as its instructions", str(caught.exception), req)
        self.assertEqual(before, self.notes())


class TestRename(ManageCase):
    def test_a_thread_and_every_link_to_it(self):
        r = self.scaffold("--today", "2027-01-01", "rename", "--zone", "Work", "--project", "Acme", "--thread", "Pricing", "--to", "Renewal")
        self.assertEqual(0, r.returncode, r.stderr)
        note = self.work / "Acme" / "Threads" / "Renewal" / "Renewal.md"
        self.assertTrue(note.is_file())
        self.assertFalse((self.work / "Acme" / "Threads" / "Pricing").exists())
        text = note.read_text()
        self.assertIn("title: Renewal", text)
        self.assertIn("\n# Renewal\n", text)
        self.assertIn("Renamed from Pricing.", text)
        self.assertIn("[[Acme/Threads/Renewal/Renewal|Renewal]]", (self.work / "Acme" / "Acme.md").read_text())
        self.assertIn("- [ ] [[Renewal]]: call Dana", (self.work / "Todo.md").read_text())
        self.assertIn("See [[Renewal]] and [[Acme/Threads/Renewal/Renewal|Renewal]].", self.freight.read_text())
        self.assertEqual("", self.git("status", "--porcelain").stdout)                   # one commit, all of it
        self.assertIn("Acme, Pricing: renamed Renewal", self.git("log", "-1", "--format=%s").stdout)
        self.assertIn("Renamed from Pricing.", self.git("log", "-1", "--follow", "-p", "--format=", "--",
                                                        "Acme/Threads/Renewal/Renewal.md").stdout)
        context = (self.root / "System" / "names.md").read_text()
        # The alias a rename leaves is a learned row, and says it came from the user.
        self.assertIn("| pricing | Renewal | 2027-01-01, user |", context)
        self.assertIn("| Heard | Means | Learned |", context)
        found = json.loads(self.run_tool("check.py", "--json").stdout)["findings"]
        self.assertEqual([], [f for f in found if f["severity"] == "error" and "Work" in f["path"]])

    def test_a_thread_and_the_files_in_its_folder(self):
        """#178: links to a file inside a renamed thread's folder follow it,
        from its own note and from anywhere else in the zone."""
        old = self.work / "Acme" / "Threads" / "Pricing"
        (old / "Deliverables").mkdir()
        (old / "Deliverables" / "260914 - Brief.md").write_text("# Brief\n")
        (old / "Sources").mkdir()
        (old / "Sources" / "rates.csv").write_text("lane,rate\n")
        note, hub = old / "Pricing.md", self.work / "Acme" / "Acme.md"
        text = note.read_text()
        self.assertIn("| Live artifact | <path, and what it is> |", text)
        note.write_text(text.replace("| Live artifact | <path, and what it is> |",
                                     "| Live artifact | [[Acme/Threads/Pricing/Deliverables/260914 - Brief|Deliverables/260914 - Brief]] |")
                        + "\nRates: [[Acme/Threads/Pricing/Sources/rates.csv]].\n")
        hub.write_text(hub.read_text() + "\nThe rates: [[Work/Acme/Threads/Pricing/Sources/rates.csv|rates]].\n")
        self.commit("Pricing's files")
        before = self.git("ls-files", "-s").stdout
        r = self.scaffold("rename", "--zone", "Work", "--project", "Acme", "--thread", "Pricing", "--to", "Renewal")
        self.assertEqual(0, r.returncode, r.stderr)
        text = (self.work / "Acme" / "Threads" / "Renewal" / "Renewal.md").read_text()
        self.assertIn("[[Acme/Threads/Renewal/Deliverables/260914 - Brief|Deliverables/260914 - Brief]]", text)
        self.assertIn("[[Acme/Threads/Renewal/Sources/rates.csv]]", text)
        self.assertIn("[[Work/Acme/Threads/Renewal/Sources/rates.csv|rates]]", hub.read_text())
        found = json.loads(self.run_tool("check.py", "--json").stdout)["findings"]
        self.assertEqual([], [f for f in found if "leads nowhere" in f["message"]])    # the Live artifact row too
        commit = self.git("rev-parse", "--short", "HEAD").stdout.strip()
        r = self.scaffold("undo", "--zone", "Work", "--commit", commit)
        self.assertEqual(0, r.returncode, r.stderr)
        self.assertEqual(before, self.git("ls-files", "-s").stdout)
        self.assertIn("[[Acme/Threads/Pricing/Sources/rates.csv]]", note.read_text())
        self.assertIn("[[Work/Acme/Threads/Pricing/Sources/rates.csv|rates]]", hub.read_text())

    def test_a_project_and_its_threads(self):
        r = self.scaffold("rename", "--zone", "Work", "--project", "Acme", "--to", "Apex")
        self.assertEqual(0, r.returncode, r.stderr)
        hub = self.work / "Apex" / "Apex.md"
        self.assertTrue(hub.is_file())
        self.assertIn("[[Apex/Threads/Pricing/Pricing|Pricing]]", hub.read_text())
        self.assertIn('project: "[[Apex]]"', self.freight.parent.parent.parent.parent.joinpath(
            "Apex", "Threads", "Freight", "Freight.md").read_text())
        self.assertIn("[[Apex/Threads/Pricing/Pricing|Pricing]]",
                      (self.work / "Apex" / "Threads" / "Freight" / "Freight.md").read_text())
        self.assertEqual("", self.git("status", "--porcelain").stdout)

    def test_a_project_renamed_leaves_a_same_named_threads_working_notes_on_their_thread(self):
        r = self.scaffold("thread", "--zone", "Work", "--project", "Acme", "--name", "Acme")
        self.assertEqual(0, r.returncode, r.stderr)
        call = self.work / "Acme" / "Threads" / "Acme" / "Call.md"
        call.write_text('---\ntitle: Call\nparent: "[[Acme]]"\n---\n# Call\n')
        top = self.work / "Acme" / "Brief.md"
        top.write_text('---\ntitle: Brief\nparent: "[[Acme]]"\n---\n# Brief\n')
        self.commit("a thread named after its project")
        r = self.scaffold("rename", "--zone", "Work", "--project", "Acme", "--to", "Apex")
        self.assertEqual(0, r.returncode, r.stderr)
        thread = self.work / "Apex" / "Threads" / "Acme"
        self.assertIn('parent: "[[Acme]]"', (thread / "Call.md").read_text())          # its thread, still Acme
        self.assertIn('project: "[[Apex]]"', (thread / "Acme.md").read_text())
        self.assertIn('parent: "[[Apex]]"', (self.work / "Apex" / "Brief.md").read_text())
        self.assertEqual("", self.git("status", "--porcelain").stdout)

    def test_refusals_change_nothing(self):
        cases = [
            (["--thread", "Pricing", "--to", "Freight"], "already has a thread called Freight"),
            (["--thread", "Pricing", "--to", "Pricing_v2"], "will not work"),
            (["--thread", "Pricing", "--to", "Fraight"], "sounds too much like Freight"),
        ]
        for extra, said in cases:
            r = self.scaffold("rename", "--zone", "Work", "--project", "Acme", *extra)
            self.assertEqual(1, r.returncode, extra)
            self.assertIn(said, r.stderr)
        self.freight.write_text(self.freight.read_text() + "An edit not committed.\n")
        r = self.scaffold("rename", "--zone", "Work", "--project", "Acme", "--thread", "Pricing", "--to", "Renewal")
        self.assertEqual(1, r.returncode)
        self.assertIn("not committed", r.stderr)
        self.assertTrue((self.work / "Acme" / "Threads" / "Pricing" / "Pricing.md").is_file())

    def test_a_refused_commit_puts_everything_back(self):
        hook = self.work / ".git" / "hooks" / "pre-commit"
        hook.write_text("#!/bin/sh\n# Garrick wall check (a stand-in)\necho refused >&2\nexit 1\n")
        hook.chmod(0o755)
        before = self.git("ls-files", "-s").stdout
        r = self.scaffold("rename", "--zone", "Work", "--project", "Acme", "--thread", "Pricing", "--to", "Renewal")
        self.assertEqual(1, r.returncode)
        self.assertIn("nothing changed", r.stderr)
        self.assertEqual(before, self.git("ls-files", "-s").stdout)
        self.assertEqual("", self.git("status", "--porcelain").stdout)
        self.assertFalse((self.work / "Acme" / "Threads" / "Renewal").exists())


class TestMove(ManageCase):
    """#354: a thread moves to another project of its zone, by rename's machinery, and fails closed."""

    WALL = "A wall holds some material back from this project, so I have not used it. Nothing was written."

    def setUp(self):
        super().setUp()
        for name, party in (("Apex", "acme"), ("Birch Entry", "birch")):
            r = self.scaffold("project", "--zone", "Work", "--name", name, "--party", party, "--thread", "Kickoff")
            self.assertEqual(0, r.returncode, r.stderr)
        self.commit("Apex and Birch Entry")
        self.apex = self.work / "Apex"
        self.acme = self.work / "Acme"

    def move(self, *extra, to="Apex", thread="Freight", project="Acme"):
        return self.scaffold("--today", "2027-01-01", "move", "--zone", "Work", "--project", project, "--thread", thread,
                             "--to", to, *extra)

    def test_the_folder_the_links_and_the_hub_lines_follow_in_one_commit(self):
        old = self.acme / "Threads" / "Freight"
        (old / "Deliverables").mkdir()
        (old / "Deliverables" / "260914 - Lanes.md").write_text("# Lanes\n")
        note = old / "Freight.md"
        note.write_text(note.read_text() + "\nLanes: [[Acme/Threads/Freight/Deliverables/260914 - Lanes]].\n")
        todo = self.work / "Todo.md"
        todo.write_text(todo.read_text().replace("- [ ] [[Freight]]: send the lanes",
                                                 "- [ ] [[Acme/Threads/Freight/Freight|Freight]]: send the lanes"))
        hub = self.acme / "Acme.md"
        hub.write_text(hub.read_text().replace("## Finished\n", "## Finished\n\nSee [[Work/Acme/Threads/Freight/Freight|the lanes]].\n", 1))
        self.commit("Freight's links")
        r = self.move()
        self.assertEqual(0, r.returncode, r.stderr)
        new = self.apex / "Threads" / "Freight"
        self.assertTrue((new / "Freight.md").is_file())
        self.assertFalse(old.exists())
        text = (new / "Freight.md").read_text()
        self.assertIn('project: "[[Apex]]"', text)
        self.assertIn('parent: "[[Apex]]"', text)
        self.assertIn("updated: 2027-01-01", text)
        self.assertIn("Moved from Acme to Apex.", text)
        self.assertIn("[[Apex/Threads/Freight/Deliverables/260914 - Lanes]]", text)
        self.assertIn("[[Apex/Threads/Pricing/Pricing", text.replace("Acme/Threads/Pricing", "Apex/Threads/Pricing")) # untouched Pricing link stays Acme's
        self.assertIn("[[Acme/Threads/Pricing/Pricing|Pricing]]", text)
        self.assertNotIn("Freight", hub.read_text().split("## Threads")[1].split("##")[0])
        self.assertIn("[[Apex/Threads/Freight/Freight|Freight]]", (self.apex / "Apex.md").read_text().split("## Threads")[1].split("##")[0])
        self.assertIn("[[Work/Apex/Threads/Freight/Freight|the lanes]]", hub.read_text())
        self.assertIn("- [ ] [[Apex/Threads/Freight/Freight|Freight]]: send the lanes", todo.read_text())
        self.assertEqual("", self.git("status", "--porcelain").stdout)
        self.assertEqual("Freight: moved to Apex", self.git("log", "-1", "--format=%s").stdout.strip())
        found = json.loads(self.run_tool("check.py", "--json").stdout)["findings"]
        self.assertEqual([], [f for f in found if "Work" in f["path"] and (f["severity"] == "error" or "leads nowhere" in f["message"]
                                                                        or "wrong project" in f.get("spoken", "") or "`project`" in f["message"])])

    def test_a_finished_thread_stays_under_finished(self):
        hub = self.acme / "Acme.md"
        text = hub.read_text()
        line = next(l for l in text.splitlines() if "Threads/Freight/Freight|" in l)
        hub.write_text(text.replace(line + "\n", "").replace("## Finished\n", "## Finished\n\n" + line + "\n", 1))
        self.commit("Freight done")
        self.assertEqual(0, self.move().returncode)
        apex = (self.apex / "Apex.md").read_text()
        self.assertIn("Threads/Freight/Freight|Freight]]", apex.split("## Finished")[1].split("##")[0])
        self.assertNotIn("Threads/Freight/Freight|", apex.split("## Finished")[0])

    def test_undo_puts_everything_back_while_it_is_the_last_commit(self):
        before = self.git("ls-files", "-s").stdout
        self.assertEqual(0, self.move().returncode)
        commit = self.git("rev-parse", "--short", "HEAD").stdout.strip()
        r = self.scaffold("undo", "--zone", "Work", "--commit", commit)
        self.assertEqual(0, r.returncode, r.stderr)
        self.assertEqual(before, self.git("ls-files", "-s").stdout)
        self.assertTrue(self.freight.is_file())

    def test_a_ledger_row_for_the_threads_files_goes_with_it(self):
        ledger = self.acme / "Deliverables" / "published.md"
        ledger.parent.mkdir(exist_ok=True)
        ledger.write_text("# Published\n\n## What left\n\n| Date | File | Destination | Recipients | Authoritative |\n|---|---|---|---|---|\n"
                          "| 2026-12-01 | `Threads/Freight/Deliverables/Lanes.xlsx` | `x/Lanes.xlsx` | Dana | here |\n"
                          "| 2026-12-02 | `Deliverables/Brief.docx` | `x/Brief.docx` | Dana | here |\n")
        self.commit("ledger")
        self.assertEqual(0, self.move().returncode)
        self.assertNotIn("Threads/Freight", ledger.read_text())
        self.assertIn("Deliverables/Brief.docx", ledger.read_text())
        moved = (self.apex / "Deliverables" / "published.md").read_text()
        self.assertIn("| Date | File |", moved)
        self.assertIn("`Threads/Freight/Deliverables/Lanes.xlsx`", moved)
        self.assertEqual("", self.git("status", "--porcelain").stdout)

    def refused(self, why, **kw):
        head = self.git("rev-parse", "HEAD").stdout
        r = self.move(**kw)
        self.assertEqual(1, r.returncode, r.stdout)
        self.assertIn(why, r.stderr)
        self.assertEqual(head, self.git("rev-parse", "HEAD").stdout)
        self.assertEqual("", self.git("status", "--porcelain").stdout)
        self.assertTrue(self.freight.is_file())
        return r.stderr

    def test_a_move_between_projects_of_different_parties_in_one_zone_goes(self):
        """The zone is the wall: nothing below it is, so a thread of Acme moves into Birch Entry."""
        r = self.move(to="Birch Entry")
        self.assertEqual(0, r.returncode, r.stderr)
        self.assertTrue((self.work / "Birch Entry" / "Threads" / "Freight" / "Freight.md").is_file())

    def test_a_project_with_no_party_takes_a_thread_and_gives_one(self):
        r = self.scaffold("project", "--zone", "Work", "--name", "Plain", "--thread", "Kickoff")
        self.assertEqual(0, r.returncode, r.stderr)
        self.commit("Plain")
        self.assertEqual(0, self.move(to="Plain").returncode)
        self.assertTrue((self.work / "Plain" / "Threads" / "Freight" / "Freight.md").is_file())

    def test_another_zone_is_refused(self):
        self.assertEqual(0, self.scaffold("party", "--name", "Home Team", "--zone", "Personal", "--what", "Family").returncode)
        r = self.scaffold("project", "--zone", "Personal", "--name", "Garden", "--party", "home", "--thread", "Beds")
        self.assertEqual(0, r.returncode, r.stderr)
        err = self.refused("There is no project called Garden in Work", to="Garden")
        self.assertNotIn("Personal", err)

    def test_a_name_taken_the_same_project_and_a_missing_project_are_refused(self):
        self.assertEqual(0, self.scaffold("thread", "--zone", "Work", "--project", "Apex", "--name", "Freight").returncode)
        self.commit("Freight in Apex too")
        self.refused("already")
        self.refused("already", to="Acme")
        self.refused("There is no project called Nowhere", to="Nowhere")

    def test_a_target_that_is_parked_or_done_is_refused_and_so_is_a_parked_source(self):
        hub = self.apex / "Apex.md"
        hub.write_text(hub.read_text().replace("status: active", "status: parked"))
        self.commit("Apex parked")
        self.refused("Apex is parked")
        hub.write_text(hub.read_text().replace("status: parked", "status: active"))
        src = self.acme / "Acme.md"
        src.write_text(src.read_text().replace("status: active", "status: parked"))
        self.commit("Acme parked")
        self.refused("Wake it before moving")

    def test_files_left_at_the_projects_top_are_refused(self):
        (self.acme / "Deliverables").mkdir(exist_ok=True)
        (self.acme / "Deliverables" / "261001 - Freight deck.md").write_text("# deck\n")
        self.commit("a deck")
        self.refused("outside the Freight folder")

    def test_changes_not_committed_stop_it(self):
        self.freight.write_text(self.freight.read_text() + "\nA new line.\n")
        r = self.move()
        self.assertEqual(1, r.returncode)
        self.assertIn("has changes not committed", r.stderr)
        self.assertTrue(self.freight.is_file())

    def test_the_zones_wall_check_refusing_the_commit_leaves_nothing_moved(self):
        hook = self.work / ".git" / "hooks" / "pre-commit"
        hook.write_text("#!/bin/sh\n# Garrick wall check\necho 'Commit refused: x. Take it out and commit again.' >&2\nexit 1\n")
        hook.chmod(0o755)
        r = self.move()
        self.assertEqual(1, r.returncode)
        self.assertIn("nothing changed", r.stderr)
        self.assertTrue(self.freight.is_file())
        self.assertFalse((self.apex / "Threads" / "Freight").exists())
        self.assertEqual("", self.git("status", "--porcelain").stdout)

    def test_git_sent_past_the_zones_wall_check_moves_nothing(self):
        """A core.hooksPath that leads away from the zone's hook: the move asks git first, and commits nothing."""
        empty = self.root / "no-hooks"
        empty.mkdir()
        self.git("config", "core.hooksPath", str(empty))
        r = self.move()
        self.assertEqual(1, r.returncode)
        self.assertIn("wall check", r.stderr)
        self.assertIn("nothing changed", r.stderr)
        self.assertTrue(self.freight.is_file())
        self.assertFalse((self.apex / "Threads" / "Freight").exists())
        self.assertEqual("", self.git("status", "--porcelain", "--untracked-files=all").stdout)

    def test_a_refused_commit_with_ledger_rows_leaves_the_tree_as_it_was(self):
        ledger = self.acme / "Deliverables" / "published.md"
        ledger.parent.mkdir(exist_ok=True)
        ledger.write_text("# Published\n\n## What left\n\n| Date | File | Destination | Recipients | Authoritative |\n|---|---|---|---|---|\n"
                          "| 2026-12-01 | `Threads/Freight/Deliverables/Lanes.xlsx` | `x/Lanes.xlsx` | Dana | here |\n")
        self.commit("ledger")
        hook = self.work / ".git" / "hooks" / "pre-commit"
        hook.write_text("#!/bin/sh\n# Garrick wall check\necho 'Commit refused: x. Take it out and commit again.' >&2\nexit 1\n")
        hook.chmod(0o755)
        r = self.move()
        self.assertEqual(1, r.returncode)
        self.assertIn("nothing changed", r.stderr)
        self.assertEqual("", self.git("status", "--porcelain", "--untracked-files=all").stdout)
        self.assertTrue(self.freight.is_file())
        self.assertFalse((self.apex / "Deliverables" / "published.md").exists())

    def hub_lines(self, hub, old, new):
        text = hub.read_text()
        self.assertIn(old, text)
        hub.write_text(text.replace(old, new, 1))
        self.commit("hub shaped")

    def test_a_bare_hub_line_keeps_its_description_and_its_continuation(self):
        hub = self.acme / "Acme.md"
        line = next(l for l in hub.read_text().splitlines() if "Threads/Freight/Freight|" in l)
        self.hub_lines(hub, line, "### Active\n\n- [[Freight]]: the lanes and what they cost\n  and a second line of it")
        self.assertEqual(0, self.move().returncode)
        old = hub.read_text()
        self.assertNotIn("Freight", old.split("## Threads")[1].split("## Finished")[0])
        self.assertNotIn("second line", old)
        self.assertNotIn("### Active", old)                                  # not left standing empty
        new = (self.apex / "Apex.md").read_text().split("## Threads")[1].split("## Finished")[0]
        self.assertIn("- [[Freight]]: the lanes and what they cost\n  and a second line of it", new)

    def test_a_hub_line_that_is_not_found_plainly_refuses_the_move(self):
        hub = self.acme / "Acme.md"
        line = next(l for l in hub.read_text().splitlines() if "Threads/Freight/Freight|" in l)
        self.hub_lines(hub, line, line + "\n" + line)
        head = self.git("rev-parse", "HEAD").stdout
        r = self.move()
        self.assertEqual(1, r.returncode)
        self.assertIn("cannot be told apart", r.stderr)
        self.assertEqual(head, self.git("rev-parse", "HEAD").stdout)
        self.assertEqual("", self.git("status", "--porcelain", "--untracked-files=all").stdout)
        self.assertTrue(self.freight.is_file())

    def test_markdown_links_follow_and_what_is_unclear_is_listed(self):
        old = self.acme / "Threads" / "Freight"
        (old / "Deliverables").mkdir()
        (old / "Deliverables" / "Lanes.md").write_text("# Lanes\n")
        (self.acme / "Notes.md").write_text(
            "A [g](Acme/Threads/Freight/Freight.md), a [f](Threads/Freight/Deliverables/Lanes.md#top), a [z](Work/Acme/Threads/Freight/Freight.md),\n"
            "a [w](https://example.com/Freight/Freight.md), a [gone](Threads/Freight/Missing.md).\n")
        pricing = self.acme / "Threads" / "Pricing" / "Pricing.md"
        pricing.write_text(pricing.read_text() + "\nSee [f](../Freight/Freight.md) and [l](../Freight/Deliverables/Lanes.md).\n")
        self.freight.write_text(self.freight.read_text() + "\nBack to [p](../Pricing/Pricing.md) and [h](../../Acme.md).\n")
        self.commit("md links")
        r = self.move()
        self.assertEqual(0, r.returncode, r.stderr)
        notes = (self.acme / "Notes.md").read_text()
        self.assertIn("[g](Apex/Threads/Freight/Freight.md)", notes)
        self.assertIn("[z](Work/Apex/Threads/Freight/Freight.md)", notes)
        self.assertIn("[w](https://example.com/Freight/Freight.md)", notes)
        self.assertIn("[gone](Threads/Freight/Missing.md)", notes)
        self.assertIn("Threads/Freight/Missing.md", r.stdout)                       # listed, not guessed at
        self.assertIn("[f](../../../Apex/Threads/Freight/Freight.md)", pricing.read_text())
        self.assertIn("[l](../../../Apex/Threads/Freight/Deliverables/Lanes.md)", pricing.read_text())
        moved = (self.apex / "Threads" / "Freight" / "Freight.md").read_text()
        self.assertIn("[p](../../../Acme/Threads/Pricing/Pricing.md)", moved)
        self.assertIn("[h](../../../Acme/Acme.md)", moved)

    def test_scaffold_alone_moves_the_effort_record_and_undo_puts_it_back(self):
        moved = self.root / "System" / "generated" / "moved.json"
        self.assertEqual(0, self.move().returncode)
        self.assertEqual({"Zones/Work/Acme/Threads/Freight": "Zones/Work/Apex/Threads/Freight"}, json.loads(moved.read_text()))
        self.assertFalse((self.root / "System" / "generated" / "interrupted.json").exists())
        commit = self.git("rev-parse", "--short", "HEAD").stdout.strip()
        self.assertEqual(0, self.scaffold("undo", "--zone", "Work", "--commit", commit).returncode)
        self.assertNotIn("Zones/Work/Acme/Threads/Freight", json.loads(moved.read_text()))

    def test_undo_knows_a_move_by_its_trailer_not_its_subject(self):
        (self.work / "Lunch.md").write_text("# Lunch\n")
        self.git("add", "-A")
        self.assertEqual(0, self.git("commit", "-q", "-m", "Notes: moved to lunch").returncode)
        commit = self.git("rev-parse", "--short", "HEAD").stdout.strip()
        r = self.scaffold("undo", "--zone", "Work", "--commit", commit)
        self.assertEqual(1, r.returncode)
        self.assertIn("is not a rename", r.stderr)
        self.assertTrue((self.work / "Lunch.md").is_file())

    def meeting(self, parties):
        page = self.root / "Wikis" / "Meetings" / "wiki" / "sources" / "261001-lanes-call.md"
        page.parent.mkdir(parents=True, exist_ok=True)
        page.write_text("---\ntitle: Lanes call\ntype: source\nzone: Work\n%s---\n# Lanes call\n" % parties)
        self.freight.write_text(self.freight.read_text() + "\nHeard in [[261001-lanes-call]].\n")     # uncommitted: the zone hook would refuse it

    def test_a_linked_meeting_page_of_a_kept_party_moves(self):
        self.meeting("parties: [acme]\n")
        self.commit("heard in a call")
        r = self.move()
        self.assertEqual(0, r.returncode, r.stderr)

    def test_the_files_left_behind_test_matches_whole_words(self):
        self.assertEqual(0, self.scaffold("thread", "--zone", "Work", "--project", "Acme", "--name", "Plan").returncode)
        (self.acme / "Deliverables").mkdir(exist_ok=True)
        (self.acme / "Deliverables" / "261001 - Planning deck.md").write_text("# deck\n")
        self.commit("Plan thread and a planning deck")
        r = self.move(thread="Plan")
        self.assertEqual(0, r.returncode, r.stderr)

    def test_check_says_and_writes_nothing(self):
        r = self.move("--check")
        self.assertEqual(0, r.returncode, r.stderr)
        self.assertIn("can move from Acme to Apex", r.stdout)
        self.assertTrue(self.freight.is_file())


class TestDelete(ManageCase):
    def test_without_confirm_it_only_says_what_would_go(self):
        r = self.scaffold("delete", "--zone", "Work", "--project", "Acme", "--thread", "Freight")
        self.assertEqual(0, r.returncode, r.stderr)
        self.assertIn("its line in the hub", r.stdout)
        self.assertIn("1 open line in Todo.md", r.stdout)
        self.assertIn("[[Freight]]: send the lanes", r.stdout)
        self.assertIn('--confirm "Freight"', r.stdout)
        self.assertTrue(self.freight.is_file())
        r = self.scaffold("delete", "--zone", "Work", "--project", "Acme", "--thread", "Freight", "--confirm", "freight")
        self.assertEqual(1, r.returncode)
        self.assertTrue(self.freight.is_file())

    def test_confirmed_it_goes_in_one_commit_and_a_revert_brings_it_back(self):
        before = self.git("ls-files", "-s").stdout
        r = self.scaffold("delete", "--zone", "Work", "--project", "Acme", "--thread", "Freight", "--confirm", "Freight")
        self.assertEqual(0, r.returncode, r.stderr)
        self.assertFalse(self.freight.parent.exists())
        self.assertNotIn("Threads/Freight/", (self.work / "Acme" / "Acme.md").read_text())
        todo = (self.work / "Todo.md").read_text()
        self.assertNotIn("send the lanes", todo)
        self.assertIn("[x] [[Freight]]: old one", todo)                  # a done line is the record: it stays
        self.assertIn("removed: - [ ] [[Freight]]: send the lanes", r.stdout)
        self.assertIn("- [ ] [[Freight]]: send the lanes", self.git("log", "-1", "--format=%b").stdout)
        self.assertEqual("", self.git("status", "--porcelain").stdout)
        commit = self.git("rev-parse", "--short", "HEAD").stdout.strip()
        self.assertIn("scaffold.py undo --zone Work --commit " + commit, r.stdout)
        r = self.scaffold("undo", "--zone", "Work", "--commit", commit)
        self.assertEqual(0, r.returncode, r.stderr)
        self.assertEqual(before, self.git("ls-files", "-s").stdout)
        r = self.scaffold("undo", "--zone", "Work", "--commit", commit)             # no longer the last commit
        self.assertEqual(1, r.returncode)
        self.assertIn("no longer the last commit", r.stderr)

    def delete_refused(self):
        before = self.git("ls-files", "-s").stdout
        r = self.scaffold("delete", "--zone", "Work", "--project", "Acme", "--thread", "Freight", "--confirm", "Freight")
        self.assertEqual(1, r.returncode)
        self.assertTrue(self.freight.is_file())
        self.assertIn("send the lanes", (self.work / "Todo.md").read_text())
        self.assertEqual(before, self.git("ls-files", "-s").stdout)
        self.assertEqual("", self.git("status", "--porcelain").stdout)
        return r.stderr.strip()

    def test_git_sent_past_the_zones_wall_check_deletes_nothing(self):
        empty = self.root / "no-hooks"
        empty.mkdir()
        self.git("config", "core.hooksPath", str(empty))
        self.assertIn("wall check", self.delete_refused())

    def test_a_deletion_the_wall_check_refuses_is_put_back(self):
        hook = self.work / ".git" / "hooks" / "pre-commit"
        hook.write_text("#!/bin/sh\n# Garrick wall check (a stand-in)\n"
                        "echo 'Commit refused: Todo.md names Birch & Co. Take it out and commit again.' >&2\nexit 1\n")
        hook.chmod(0o755)
        self.assertIn("Commit refused: ", self.delete_refused())             # the terminal keeps the check's line (#172)

    def test_a_whole_project(self):
        r = self.scaffold("delete", "--zone", "Work", "--project", "Acme")
        self.assertIn("with its threads", r.stdout)
        self.assertIn("2 open lines in Todo.md", r.stdout)
        r = self.scaffold("delete", "--zone", "Work", "--project", "Acme", "--confirm", "Acme")
        self.assertEqual(0, r.returncode, r.stderr)
        self.assertFalse((self.work / "Acme").exists())
        self.assertNotIn("- [ ] [[Pricing]]", (self.work / "Todo.md").read_text())


class TestWhatCannotBeBroughtBack(ManageCase):
    """A rename or deletion refuses whatever a revert could not restore."""

    def test_ignored_files_and_a_nested_repository_are_refused_and_kept(self):
        acme = self.work / "Acme"
        (self.work / ".gitignore").write_text((self.work / ".gitignore").read_text() + "Acme/build/\n")
        self.commit("ignore build")
        (acme / "build").mkdir()
        (acme / "build" / "out.bin").write_bytes(b"x")
        for args in (["delete", "--zone", "Work", "--project", "Acme", "--confirm", "Acme"],
                     ["rename", "--zone", "Work", "--project", "Acme", "--to", "Apex"]):
            r = self.scaffold(*args)
            self.assertEqual(1, r.returncode, args)
            self.assertIn("not in the zone's history", r.stderr)
        self.assertTrue((acme / "build" / "out.bin").exists())
        (acme / "build" / "out.bin").unlink()
        (acme / "build").rmdir()
        repo = acme / "Site"
        repo.mkdir()
        subprocess.run(["git", "init", "-q"], cwd=str(repo), env=self.env, check=True)
        r = self.scaffold("delete", "--zone", "Work", "--project", "Acme", "--confirm", "Acme")
        self.assertEqual(1, r.returncode)
        self.assertIn("repository of its own", r.stderr)
        self.assertTrue((repo / ".git").is_dir())

    def machine_made(self, folder):
        """What Finder, Python and Obsidian leave in a folder they have opened (#177)."""
        (folder / ".DS_Store").write_bytes(b"\0\0\0\1Bud1")
        (folder / "__pycache__").mkdir()
        (folder / "__pycache__" / "x.cpython-39.pyc").write_bytes(b"\0")
        (folder / ".obsidian").mkdir()
        (folder / ".obsidian" / "workspace.json").write_text("{}")

    def test_what_a_machine_makes_is_cleared_and_never_refuses_a_rename(self):
        old = self.work / "Acme" / "Threads" / "Pricing"
        self.machine_made(old)
        r = self.scaffold("rename", "--zone", "Work", "--project", "Acme", "--thread", "Pricing", "--to", "Renewal")
        self.assertEqual(0, r.returncode, r.stderr)
        new = self.work / "Acme" / "Threads" / "Renewal"
        self.assertTrue((new / "Renewal.md").is_file())
        self.assertFalse(old.exists())                                        # nothing left behind
        self.assertEqual(["Renewal.md"], sorted(os.listdir(new)))            # and nothing carried over
        self.assertEqual("", self.git("status", "--porcelain", "--ignored").stdout)

    def test_a_file_anybody_wrote_still_refuses_a_rename_beside_them(self):
        old = self.work / "Acme" / "Threads" / "Pricing"
        self.machine_made(old)
        (old / "notes.txt").write_text("not committed")
        r = self.scaffold("rename", "--zone", "Work", "--project", "Acme", "--thread", "Pricing", "--to", "Renewal")
        self.assertEqual(1, r.returncode)
        self.assertIn("Acme/Threads/Pricing/notes.txt is in Pricing but not in the zone's history", r.stderr)
        self.assertNotIn(".DS_Store", r.stderr)
        self.assertTrue((old / ".DS_Store").exists())                         # a refusal clears nothing
        self.assertTrue((old / "notes.txt").exists())

    def test_what_a_machine_makes_is_cleared_and_never_refuses_a_deletion(self):
        self.machine_made(self.freight.parent)
        r = self.scaffold("delete", "--zone", "Work", "--project", "Acme", "--thread", "Freight", "--confirm", "Freight")
        self.assertEqual(0, r.returncode, r.stderr)
        self.assertFalse(self.freight.parent.exists())
        self.assertEqual("", self.git("status", "--porcelain", "--ignored").stdout)
        self.machine_made(self.work / "Acme")
        (self.work / "Acme" / "notes.txt").write_text("not committed")
        r = self.scaffold("delete", "--zone", "Work", "--project", "Acme", "--confirm", "Acme")
        self.assertEqual(1, r.returncode)
        self.assertIn("Acme/notes.txt is in Acme but not in the zone's history", r.stderr)
        self.assertTrue((self.work / "Acme" / "Acme.md").is_file())

    def test_something_staged_elsewhere_is_never_swept_in(self):
        (self.work / "Birch Sources").mkdir()
        (self.work / "Birch Sources" / "contract.pdf").write_bytes(b"%PDF staged by hand")
        self.git("add", "Birch Sources/contract.pdf")
        r = self.scaffold("rename", "--zone", "Work", "--project", "Acme", "--thread", "Pricing", "--to", "Renewal")
        self.assertEqual(1, r.returncode)
        self.assertIn("staged", r.stderr)

    def test_a_thread_of_the_same_name_in_another_project_is_left_alone(self):
        r = self.scaffold("project", "--zone", "Work", "--name", "Birch", "--party", "birch", "--thread", "Pricing")
        self.assertEqual(0, r.returncode, r.stderr)
        todo = self.work / "Todo.md"
        self.assertIn("[[Acme/Threads/Pricing/Pricing|Pricing]]: call Dana", todo.read_text())      # the first owner's line, in full since then (#1082)
        todo.write_text(todo.read_text().replace("## Inbox\n", "## Inbox\n\n- [ ] [[Birch/Threads/Pricing/Pricing|Pricing]]: Birch's\n"
                                                 "- [ ] [[Pricing]]: ring Theo\n", 1))
        self.commit("Birch")
        r = self.scaffold("delete", "--zone", "Work", "--project", "Acme", "--thread", "Pricing", "--confirm", "Pricing")
        self.assertEqual(0, r.returncode, r.stderr)
        self.assertIn("Birch's", todo.read_text())                              # another thread's line stays
        self.assertNotIn("call Dana", todo.read_text())                         # its own line goes with it
        self.assertIn("[[Pricing]]: ring Theo", todo.read_text())               # ambiguous: left, not guessed

    def test_renaming_a_project_leaves_a_thread_that_shares_its_name(self):
        for project in ("Pallets", "Ledger"):
            r = self.scaffold("project", "--zone", "Work", "--name", project, "--party", "acme", "--thread", "Pallets")
            self.assertEqual(0, r.returncode, r.stderr)
        self.commit("two projects with a Pallets thread")
        r = self.scaffold("rename", "--zone", "Work", "--project", "Pallets", "--to", "Crates")
        self.assertEqual(0, r.returncode, r.stderr)
        self.assertIn("[[Ledger/Threads/Pallets/Pallets|Pallets]]", (self.work / "Ledger" / "Ledger.md").read_text())
        self.assertIn("[[Crates/Threads/Pallets/Pallets|Pallets]]", (self.work / "Crates" / "Crates.md").read_text())


class TestFromThePage(ManageCase):
    """The page's buttons run scaffold.py and nothing else."""

    def setUp(self):
        super().setUp()
        os.environ["GARRICK_JOBS_DIR"] = str(self.base / "jobs")

    def act(self, **req):
        return pa.act(self.root, req)

    def test_new_project_and_thread_match_the_script_and_are_committed(self):
        said = self.act(verb="check-name", kind="thread", zone="Work", project="Acme", name="Renewal")
        self.assertIn("will do", said)
        with self.assertRaisesRegex(pa.Refused, "sounds too much like Pricing"):
            self.act(verb="check-name", kind="thread", zone="Work", project="Acme", name="Prising")
        self.assertIn("Created thread Renewal", self.act(verb="new-thread", zone="Work", project="Acme", name="Renewal"))
        self.assertIn("Created project Birch", self.act(verb="new-project", zone="Work", name="Birch", party="birch",
                                                         thread="Launch Plan"))
        self.assertEqual("", self.git("status", "--porcelain").stdout)
        self.assertIn("New project Birch (birch), first thread Launch Plan", self.git("log", "-1", "--format=%s").stdout)
        self.assertTrue((self.work / "Birch" / "Threads" / "Launch Plan" / "Launch Plan.md").is_file())
        found = json.loads(self.run_tool("check.py", "--json").stdout)["findings"]
        self.assertEqual([], [f for f in found if f["severity"] == "error" and "Work" in f["path"]])

    def test_a_new_thread_commits_only_what_it_wrote(self):
        """#183: an uncommitted edit to another thread's note stays out of the
        new thread's commit, and stays uncommitted."""
        self.freight.write_text(self.freight.read_text() + "\nAn edit another session has not committed.\n")
        said = self.act(verb="new-thread", zone="Work", project="Acme", name="Renewal")
        self.assertIn("Created thread Renewal", said)
        self.assertNotIn("Touched:", said)
        changed = set(filter(None, self.git("show", "--name-only", "--format=", "HEAD").stdout.splitlines()))
        self.assertEqual({"Acme/Acme.md", "Acme/Threads/Renewal/Renewal.md"}, changed)
        diff = self.git("show", "--format=", "HEAD", "--", "Acme/Acme.md").stdout
        self.assertEqual(["+- [[Acme/Threads/Renewal/Renewal|Renewal]]: <what it produces>"],
                         [l for l in diff.splitlines() if l.startswith("+") and not l.startswith("+++") and "Renewal" in l])
        self.assertEqual(" M Acme/Threads/Freight/Freight.md\n", self.git("status", "--porcelain").stdout)

    def test_a_hub_with_other_changes_is_left_for_the_next_wrap(self):
        """#183: the hub had an edit of its own, so it is not committed; the
        new thread's folder is, and the reply says the hub waits."""
        hub = self.work / "Acme" / "Acme.md"
        hub.write_text(hub.read_text() + "\nA line typed in Obsidian, not committed yet.\n")
        said = self.act(verb="new-thread", zone="Work", project="Acme", name="Renewal")
        self.assertIn("left for the next wrap", said)
        changed = set(filter(None, self.git("show", "--name-only", "--format=", "HEAD").stdout.splitlines()))
        self.assertEqual({"Acme/Threads/Renewal/Renewal.md"}, changed)
        self.assertEqual(" M Acme/Acme.md\n", self.git("status", "--porcelain").stdout)
        self.assertIn("Renewal|Renewal]]", hub.read_text())
        self.assertIn("A line typed in Obsidian", hub.read_text())

    def test_scaffold_names_what_a_new_thread_touched_only_when_asked(self):
        r = self.scaffold("thread", "--zone", "Work", "--project", "Acme", "--name", "Renewal", "--touched")
        self.assertEqual(0, r.returncode, r.stderr)
        self.assertEqual('Touched: ["Acme/Threads/Renewal", "Acme/Acme.md"]', r.stdout.strip().splitlines()[-1])
        r = self.scaffold("thread", "--zone", "Work", "--project", "Acme", "--name", "Lanes")
        self.assertNotIn("Touched:", r.stdout)

    def slow_hook(self, seconds):
        """The zone's own wall check, after `seconds` of sleep: a workspace whose check takes that long."""
        hook = Path(self.git("rev-parse", "--git-path", "hooks/pre-commit").stdout.strip())
        hook = hook if hook.is_absolute() else self.work / hook
        shipped = hook.read_text()
        hook.write_text(shipped.replace("\n", "\nsleep %s\n" % seconds, 1))
        return hook, shipped

    def test_a_wall_check_slower_than_a_git_command_still_commits(self):
        self.slow_hook(4)
        real = pa.GIT_TIMEOUT, pa.COMMIT_TIMEOUT
        pa.GIT_TIMEOUT, pa.COMMIT_TIMEOUT = 2, 60
        try:
            self.assertIn("Created project Birch", self.act(verb="new-project", zone="Work", name="Birch", party="birch",
                                                             thread="Launch Plan"))
        finally:
            pa.GIT_TIMEOUT, pa.COMMIT_TIMEOUT = real
        self.assertEqual("", self.git("status", "--porcelain").stdout)
        self.assertIn("New project Birch (birch), first thread Launch Plan", self.git("log", "-1", "--format=%s").stdout)

    def test_a_wall_check_stopped_leaves_the_files_for_a_commit_by_hand(self):
        hook, shipped = self.slow_hook(30)
        real, pa.COMMIT_TIMEOUT = pa.COMMIT_TIMEOUT, 2
        try:
            with self.assertRaisesRegex(pa.Refused, "^made, but not committed: the wall check was still running after "
                                        "2 s and was stopped. The files are there, unstaged; commit them by hand: that "
                                        "commit waits for the check and goes through$"):
                self.act(verb="new-project", zone="Work", name="Birch", party="birch", thread="Launch Plan")
        finally:
            pa.COMMIT_TIMEOUT = real
        self.assertTrue((self.work / "Birch" / "Threads" / "Launch Plan" / "Launch Plan.md").is_file())
        self.assertEqual("?? Birch/\n", self.git("status", "--porcelain").stdout)
        self.assertFalse((self.work / ".git" / "index.lock").exists())
        hook.write_text(shipped.replace("\n", "\nsleep 3\n", 1))     # by hand, git waits as long as the check takes
        self.commit("New project Birch")
        self.assertEqual("", self.git("status", "--porcelain").stdout)

    def test_rename_delete_and_undo(self):
        out = self.act(verb="rename", zone="Work", project="Acme", thread="Pricing", to="Renewal")
        self.assertEqual({"say": "Renamed Pricing to Renewal.", "commit": self.git("rev-parse", "HEAD").stdout.strip()},
                         out)                                              # the whole id (S6)
        listed = self.act(verb="delete", zone="Work", project="Acme", thread="Freight")
        self.assertIn("Nothing was deleted", listed)
        said = self.act(verb="delete", zone="Work", project="Acme", thread="Freight", confirm="Freight")
        commit = self.git("rev-parse", "--short", "HEAD").stdout.strip()
        self.assertEqual(self.git("rev-parse", "HEAD").stdout.strip(), said["commit"])    # what the page's Undo reverts: the whole id (S6)
        self.assertEqual("Deleted Acme, Freight in commit %s" % commit, said["say"])     # one line, no terminal advice
        self.assertIn("Undone", self.act(verb="undo", zone="Work", commit=said["commit"]))
        self.assertTrue(self.freight.is_file())
        for bad in ({"verb": "undo", "zone": "Work", "commit": "HEAD~1"},
                    {"verb": "rename", "zone": "Work", "project": "Acme", "to": "--root=/"},
                    {"verb": "new-thread", "zone": "../Personal", "project": "Acme", "name": "X"}):
            with self.assertRaises(pa.Refused):
                pa.act(self.root, bad)

    def wall(self):
        ops = pa.ops_lib(self.root)
        self.assertIsNotNone(ops)
        return ops.WALL_REFUSAL


    def test_a_manage_verb_refused_for_any_other_reason_still_says_why(self):
        hook = Path(self.git("rev-parse", "--git-path", "hooks/pre-commit").stdout.strip())
        hook = hook if hook.is_absolute() else self.work / hook
        hook.write_text("#!/bin/sh\n# Garrick wall check (a stand-in)\necho 'fatal: the disk is full' >&2\nexit 1\n")
        for req in ({"verb": "rename", "zone": "Work", "project": "Acme", "thread": "Freight", "to": "Lanes"},
                    {"verb": "delete", "zone": "Work", "project": "Acme", "thread": "Freight", "confirm": "Freight"},
                    {"verb": "new-thread", "zone": "Work", "project": "Acme", "name": "Renewal"}):
            with self.assertRaises(pa.Refused, msg=req) as said:
                self.act(**req)
            self.assertIn("the disk is full", str(said.exception), req)
            self.assertNotIn(self.wall(), str(said.exception), req)
        self.assertTrue((self.work / "Acme" / "Threads" / "Renewal" / "Renewal.md").is_file())    # made, left for the user

    def test_a_rename_and_a_delete_keep_no_stack_file(self):
        """There is no interruption stack (#367): the record of where a thread
        stood is its note, and a rename or a deletion writes nothing else."""
        self.act(verb="rename", zone="Work", project="Acme", thread="Pricing", to="Renewal")
        self.act(verb="rename", zone="Work", project="Acme", to="Apex")
        self.act(verb="delete", zone="Work", project="Apex", thread="Freight", confirm="Freight")
        self.assertFalse((self.root / "System" / "generated" / "interrupted.json").exists())
        with self.assertRaises(pa.Refused):
            self.act(verb="stack")


class TestNewProjectDialog(ManageCase):
    """The New project dialog (#522): a first thread and a party are optional, and the party may be new, added by
    the user's own choice in the dialog and committed on its own before the project."""

    def setUp(self):
        super().setUp()
        os.environ["GARRICK_JOBS_DIR"] = str(self.base / "jobs")

    def act(self, **req):
        return pa.act(self.root, req)

    def root_git(self, *args):
        return subprocess.run(["git", *args], cwd=str(self.root), capture_output=True, text=True, env=self.env)

    def context(self):
        return (self.root / "System" / "context.md").read_text(encoding="utf-8")

    def test_an_empty_first_thread_makes_no_thread(self):
        said = self.act(verb="new-project", zone="Work", name="Birch", party="birch")
        self.assertNotIn("first thread", said)
        self.assertFalse((self.work / "Birch" / "Threads").exists())
        self.assertIn("### Resume here", (self.work / "Birch" / "Birch.md").read_text(encoding="utf-8"))
        self.assertEqual("New project Birch (birch)", self.git("log", "-1", "--format=%s").stdout.strip())

    def test_no_party_gives_a_hub_with_no_party_line(self):
        self.act(verb="new-project", zone="Work", name="Birch", thread="Launch Plan")
        hub = (self.work / "Birch" / "Birch.md").read_text(encoding="utf-8")
        self.assertNotIn("party:", hub)
        self.assertEqual("", self.git("status", "--porcelain").stdout)

    def test_a_new_party_is_committed_on_its_own_before_the_project(self):
        before = self.root_git("rev-list", "--count", "HEAD").stdout.strip()
        self.act(verb="new-project-party", zone="Work", name="Cobalt Review", new_party="Cobalt Freight",
                 party_what="Supplier", thread="Next Call")
        self.assertIn("| Cobalt Freight | Supplier | Work | `cobalt` |", self.context())
        self.assertEqual(str(int(before) + 1), self.root_git("rev-list", "--count", "HEAD").stdout.strip())
        self.assertEqual(["System/context.md"], self.root_git("show", "--name-only", "--format=", "HEAD").stdout.split())
        self.assertIn("New party Cobalt Freight (cobalt), in Work", self.root_git("log", "-1", "--format=%s").stdout)
        self.assertEqual("", self.root_git("status", "--porcelain").stdout)
        self.assertIn("New project Cobalt Review (cobalt), first thread Next Call", self.git("log", "-1", "--format=%s").stdout)
        self.assertIn("cobalt", (self.work / "Cobalt Review" / "Cobalt Review.md").read_text(encoding="utf-8"))

    def test_a_party_already_there_is_refused_and_nothing_is_made(self):
        head = self.root_git("rev-parse", "HEAD").stdout
        with self.assertRaisesRegex(pa.Refused, "already a party"):
            self.act(verb="new-project-party", zone="Work", name="Cobalt Review", new_party="Acme Corp")
        self.assertFalse((self.work / "Cobalt Review").exists())
        self.assertEqual(head, self.root_git("rev-parse", "HEAD").stdout)

    def test_a_party_of_another_zone_is_refused_naming_nothing_of_it(self):
        self.assertEqual(0, self.scaffold("party", "--name", "Cedar Supply", "--zone", "Work", "--what", "Supplier").returncode)
        self.assertEqual(0, self.scaffold("project", "--zone", "Work", "--name", "Cedar Rollout", "--party", "cedar",
                                          "--thread", "Start").returncode)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "Cedar")
        self.root_git("add", "-A")
        self.root_git("commit", "-q", "-m", "Cedar party")
        head = self.root_git("rev-parse", "HEAD").stdout
        with self.assertRaises(pa.Refused) as cm:
            self.act(verb="new-project-party", zone="Personal", name="Garden Plan", new_party="Cedar Supply")
        said = str(cm.exception)
        self.assertEqual("That name is already taken in another zone. Choose another name.", said)
        for word in ("Work", "Cedar Rollout", "cedar"):
            self.assertNotIn(word, said)
        self.assertEqual(head, self.root_git("rev-parse", "HEAD").stdout)

    def test_a_party_of_the_dialogs_own_zone_keeps_the_full_message(self):
        with self.assertRaises(pa.Refused) as cm:
            self.act(verb="new-project-party", zone="Work", name="Cobalt Review", new_party="Acme Corp")
        self.assertIn("is already a party, `acme`, in Work", str(cm.exception))

    def test_a_project_refused_after_the_party_step_says_the_party_stays(self):
        orig = pa.commit_new
        def boom(*a, **k):
            raise pa.Refused("the project commit was refused")
        pa.commit_new = boom
        try:
            with self.assertRaises(pa.Refused) as cm:
                self.act(verb="new-project-party", zone="Work", name="Cobalt Review", new_party="Cobalt Freight")
        finally:
            pa.commit_new = orig
        self.assertIn("the project commit was refused", str(cm.exception))
        self.assertIn("The party Cobalt Freight was added and committed", str(cm.exception))
        self.assertIn("Cobalt Freight", self.context())

    def test_a_refused_party_leaves_no_project_no_commit_and_no_row(self):
        head, rows = self.root_git("rev-parse", "HEAD").stdout, self.context()
        for bad in ("none", "!!!"):
            with self.assertRaises(pa.Refused, msg=bad):
                self.act(verb="new-project-party", zone="Work", name="Cobalt Review", new_party=bad)
        self.assertFalse((self.work / "Cobalt Review").exists())
        self.assertEqual(head, self.root_git("rev-parse", "HEAD").stdout)
        self.assertEqual(rows, self.context())
        self.assertEqual("", self.root_git("status", "--porcelain").stdout)

    def test_a_context_file_with_other_changes_is_refused_before_anything_is_written(self):
        ctx = self.root / "System" / "context.md"
        ctx.write_text(self.context() + "\nAn edit not committed yet.\n", encoding="utf-8")
        with self.assertRaisesRegex(pa.Refused, "changes not committed"):
            self.act(verb="new-project-party", zone="Work", name="Cobalt Review", new_party="Cobalt Freight")
        self.assertFalse((self.work / "Cobalt Review").exists())
        self.assertNotIn("Cobalt Freight", self.context())

    def test_a_project_name_that_is_refused_adds_no_party(self):
        rows = self.context()
        with self.assertRaises(pa.Refused):
            self.act(verb="new-project-party", zone="Work", name="Acme", new_party="Cobalt Freight")      # Acme exists
        self.assertEqual(rows, self.context())
        self.assertEqual("", self.root_git("status", "--porcelain").stdout)

    def test_a_party_and_a_new_party_together_are_refused(self):
        with self.assertRaisesRegex(pa.Refused, "no party field|not both"):
            self.act(verb="new-project-party", zone="Work", name="Cobalt Review", new_party="Cobalt Freight", party="acme")

    def test_the_ask_box_and_a_session_never_add_a_party(self):
        rows = self.context()
        req = {"verb": "new-project-party", "zone": "Work", "name": "Cobalt Review", "new_party": "Cobalt Freight"}
        for via in ("ask", "session"):
            out, _, why = pa.perform(self.root, dict(req), None, via=via)
            self.assertFalse(out["ok"], via)
            self.assertIn("only from the New project dialog", why)
        self.assertEqual(rows, self.context())
        self.assertFalse((self.work / "Cobalt Review").exists())
        # the box does not offer the verb at all, and a new-project it proposes carries no new-party field
        self.assertNotIn("new-project-party", pa.command_parser().format_help())
        ask_src = (REPO / "extras" / "status" / "ask.py").read_text(encoding="utf-8")
        self.assertNotIn("new-project-party", ask_src)
        self.assertNotIn("new_party", ask_src)


class TestARenameFromThePageFinishes(ManageCase):
    """A rename from the page says one line and does what scaffold.py's
    report leaves to whoever ran it in a terminal (#184): the heard name it
    adds to System/context.md is committed by name in the workspace's own
    repository, and the move is kept for the effort history."""

    def setUp(self):
        super().setUp()
        os.environ["GARRICK_JOBS_DIR"] = str(self.base / "jobs")

    def act(self, **req):
        return pa.act(self.root, req)

    def root_git(self, *args):
        return subprocess.run(["git"] + list(args), cwd=str(self.root), capture_output=True, text=True, env=self.env).stdout

    def moved(self):
        return json.loads((self.root / "System" / "generated" / "moved.json").read_text())

    def test_a_project_renamed_commits_its_heard_name_and_keeps_the_move(self):
        if not (self.root / ".git").exists():
            self.skipTest("this workspace has no repository of its own")
        out = self.act(verb="rename", zone="Work", project="Acme", to="Apex")
        self.assertEqual("Renamed Acme to Apex.", out["say"])
        self.assertIn("| acme | Apex |", (self.root / "System" / "names.md").read_text())
        self.assertEqual(["System/names.md"], self.root_git("show", "--name-only", "--format=", "HEAD").split())
        self.assertNotIn("names.md", self.root_git("status", "--porcelain"))
        self.assertEqual({"Zones/Work/Acme": "Zones/Work/Apex"}, self.moved())
        self.act(verb="rename", zone="Work", project="Apex", thread="Pricing", to="Renewal")
        self.assertEqual({"Zones/Work/Acme": "Zones/Work/Apex", "Zones/Work/Apex/Threads/Pricing": "Zones/Work/Apex/Threads/Renewal"},
                         self.moved())
        self.act(verb="rename", zone="Work", project="Apex", to="Summit")
        self.assertEqual("Zones/Work/Summit", self.moved()["Zones/Work/Acme"])                # a second move follows on
        import importlib.util
        spec = importlib.util.spec_from_file_location("garrick_effort_t", str(pa.HERE / "effort.py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        self.assertEqual("Zones/Work/Summit", mod.kept_moves(self.root)["Zones/Work/Acme"])

    def test_a_context_with_other_changes_is_left_for_its_own_commit(self):
        if not (self.root / ".git").exists():
            self.skipTest("this workspace has no repository of its own")
        context = self.root / "System" / "names.md"
        context.write_text(context.read_text() + "\nA line another session has not committed.\n")
        head = self.root_git("rev-parse", "HEAD")
        out = self.act(verb="rename", zone="Work", project="Acme", to="Apex")
        self.assertTrue(out["say"].startswith("Renamed Acme to Apex. Its old name is added as a heard one in "
                                              "System/names.md, which had other changes not committed"), out["say"])
        self.assertEqual(head, self.root_git("rev-parse", "HEAD"))
        self.assertIn("A line another session has not committed.", context.read_text())


class TestParkBothWays(ManageCase):
    """One request run both ways. The page and the command line must make the
    same change and give the same refusal, word for word, which is what the
    ticket asks of every operation the two share."""

    def setUp(self):
        super().setUp()
        os.environ["GARRICK_JOBS_DIR"] = str(self.base / "jobs")
        self.note = self.work / "Acme" / "Threads" / "Pricing" / "Pricing.md"
        self.today = datetime.date.today().isoformat()

    def cli(self, verb, *args):
        """scaffold.py, as the threads skill runs it."""
        return self.scaffold("--today", self.today, verb, "--zone", "Work", "--project", "Acme", *args)

    def page(self, **req):
        """page_action.py, as the status page's host runs it: one JSON request
        on stdin, one JSON reply, the whole way through main()."""
        done = subprocess.run([sys.executable, str(REPO / "extras" / "status" / "page_action.py"),
                               "--workspace", str(self.root)], input=json.dumps(req), capture_output=True,
                              text=True, env=dict(self.env, GARRICK_JOBS_DIR=str(self.base / "jobs")))
        self.assertTrue(done.stdout, done.stderr)
        return json.loads(done.stdout)

    def restore(self):
        self.git("checkout", "--", "Acme")
        self.assertEqual("", self.git("status", "--porcelain").stdout)

    def test_a_park_both_ways_makes_the_same_change(self):
        r = self.cli("park", "--thread", "Pricing")
        self.assertEqual(0, r.returncode, r.stderr)
        self.assertEqual("Acme, Pricing is parked", r.stdout.strip())
        by_cli = self.note.read_text()
        self.assertIn("\nstatus: parked\n", by_cli)
        self.assertIn("**%d " % datetime.date.fromisoformat(self.today).day, by_cli)
        self.assertEqual(["Acme/Threads/Pricing/Pricing.md"],                  # left for the caller to commit
                         [l[3:] for l in self.git("status", "--porcelain").stdout.splitlines()])
        self.restore()
        reply = self.page(verb="park", zone="Work", project="Acme", thread="Pricing")
        self.assertEqual({"ok": True, "say": "Acme, Pricing is parked"}, {k: reply[k] for k in ("ok", "say")})
        self.assertEqual(by_cli, self.note.read_text())                        # the same note, to the byte
        self.assertEqual("Acme, Pricing: parked", self.git("log", "-1", "--format=%s").stdout.strip())
        self.assertEqual("", self.git("status", "--porcelain").stdout)         # and committed, which the page does

    def test_a_wake_both_ways_makes_the_same_change(self):
        self.cli("park", "--thread", "Pricing")
        self.commit("Pricing parked")
        r = self.cli("wake", "--thread", "Pricing")
        self.assertEqual(0, r.returncode, r.stderr)
        self.assertEqual("Acme, Pricing is awake again", r.stdout.strip())
        by_cli = self.note.read_text()
        self.restore()
        reply = self.page(verb="wake", zone="Work", project="Acme", thread="Pricing")
        self.assertEqual("Acme, Pricing is awake again", reply["say"])
        self.assertEqual(by_cli, self.note.read_text())

    def test_a_second_park_is_refused_in_the_same_words_both_ways(self):
        self.cli("park", "--thread", "Pricing")
        self.commit("Pricing parked")
        again = self.cli("park", "--thread", "Pricing")
        self.assertEqual(1, again.returncode, again.stdout)
        self.assertEqual("Not done. Pricing was set aside already, so nothing was changed.", again.stderr.strip())
        self.assertEqual("", self.git("status", "--porcelain").stdout)          # the refusal changed nothing
        reply = self.page(verb="park", zone="Work", project="Acme", thread="Pricing")
        self.assertEqual(False, reply["ok"])
        self.assertEqual(again.stderr.strip(), reply["say"])                    # the same sentence, to the byte
        self.assertEqual(("failed", "refused"), (reply["state"], reply["outcome"]))
        self.assertEqual("", self.git("status", "--porcelain").stdout)
        self.assertEqual(1, self.note.read_text().count("Parked."))             # and no second dated entry

    def test_a_project_and_a_thread_of_it_are_told_apart_both_ways(self):
        r = self.cli("park")                                                    # the project, by name alone
        self.assertEqual("Acme is parked", r.stdout.strip())
        self.assertIn("\nstatus: parked\n", (self.work / "Acme" / "Acme.md").read_text())
        self.assertNotIn("\nstatus: parked\n", self.note.read_text())          # its threads keep their own
        by_cli = (self.work / "Acme" / "Acme.md").read_text()
        self.restore()
        self.assertEqual("Acme is parked", self.page(verb="park", zone="Work", project="Acme")["say"])
        self.assertEqual(by_cli, (self.work / "Acme" / "Acme.md").read_text())

    def test_what_neither_way_will_do(self):
        r = self.cli("park", "--thread", "Nope")
        self.assertEqual(1, r.returncode, r.stdout)
        self.assertIn("There is no thread called Nope", r.stderr)
        r = self.scaffold("park", "--zone", "Work", "--project", "Nothing")
        self.assertEqual(1, r.returncode, r.stdout)
        self.assertIn("There is no project called Nothing", r.stderr)
        for req in ({"verb": "park", "zone": "Work", "project": "Acme", "thread": "Nope"},
                    {"verb": "park", "zone": "Work", "project": "Nothing"}):
            with self.assertRaises(pa.Refused, msg=req):
                pa.act(self.root, req)
        # a field the table does not declare, the one refusal the two make
        # differently: argparse names the flag, operations.py names the field
        # (undo's `commit`: `confirm` is park's own since #137, naming an earlier park it was asked about)
        bad = self.cli("park", "--thread", "Pricing", "--commit", "abc1234")
        self.assertEqual(2, bad.returncode)
        self.assertIn("--commit", bad.stderr)
        reply = self.page(verb="park", zone="Work", project="Acme", thread="Pricing", commit="abc1234")
        self.assertEqual("Not done. Park takes no commit field.", reply["say"])

    def test_the_two_dated_entry_copies_agree_where_a_note_has_an_anchor(self):
        """scaffold.py's dated_entry writes rename's entry and now park's;
        page_action.py keeps its own for `answer`. The two already read a
        note with no anchor differently, so park asks for the page's reading
        of that one, and the other difference is pinned here rather than
        left to be found by a note."""
        scaffold = self.tool("scaffold.py")
        today, iso = datetime.date(2026, 10, 5), "2026-10-05"
        for body in ("### Resume here\n\n| Next action | x |\n\n---\n\n<Dated entries, newest first.>\n\n**1 March 2026.** Started.\n",
                     "## State of play\n\n**1 March 2026.** Started.\n",
                     "### Resume here\n\n---\n**1 March 2026.** Started.\n"):
            for said in ("Parked.", "Woken."):
                self.assertEqual(scaffold.dated_entry(body, said, iso, append=False),
                                 pa.dated_entry(body, today, said), body)
        bare = "Nothing to add to.\n"                      # no block of either kind
        self.assertEqual(bare, pa.dated_entry(bare, today, "Parked."))
        self.assertEqual(bare, scaffold.dated_entry(bare, "Parked.", iso, append=False))
        self.assertIn("**5 October 2026.** Renamed.", scaffold.dated_entry(bare, "Renamed.", iso))
        odd = "### Resume here\n\nWhere it stands.\n\n## State of play\n\n**1 March 2026.** Started.\n"
        self.assertEqual(odd, pa.dated_entry(odd, today, "Parked."))          # a block with no rule under it
        self.assertIn("## State of play\n\n**5 October 2026.** Parked.",
                      scaffold.dated_entry(odd, "Parked.", iso, append=False))

    def tool(self, name):
        spec = importlib.util.spec_from_file_location("garrick_" + name[:-3], str(self.root / "System" / "tools" / name))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod


class TestNoPageIsAskedFor(ManageCase):
    """0.98.0 (P7k): no verb starts a build of a page any more (it was #243's settled build). A verb that changes what the App
    shows, a refusal, a read, a request from the page and a workspace without the status extra all start no status.py; the
    app's read helper sees the change itself."""

    def setUp(self):
        super().setUp()
        os.environ.pop("GARRICK_CALLER_BUILDS_PAGE", None)       # as a session runs it, not as the page does
        self.builder = self.root / "System" / "status" / "status.py"
        self.assertTrue(self.builder.is_file(), "the installer puts the status extra in place")
        spec = importlib.util.spec_from_file_location("garrick_scaffold_page", str(self.root / "System" / "tools" / "scaffold.py"))
        self.tool = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.tool)

    def run_it(self, *args, stdin=""):
        """scaffold.py's exit code, its stderr, and every status.py it started, detached or not."""
        import garrick_lib
        err = io.StringIO()
        seen = []
        real = subprocess.Popen

        class Spy(real):
            def __init__(self, argv, *a, **kw):
                seen.append(list(argv) if isinstance(argv, (list, tuple)) else [argv])
                super().__init__(argv, *a, **kw)
        with mock.patch.object(garrick_lib, "detach", return_value=True) as spawn, mock.patch("subprocess.Popen", Spy), \
                mock.patch.object(sys, "stdin", io.StringIO(stdin)), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
            code = self.tool.main(["--root", str(self.root), *args])
        started = [c.args[0] for c in spawn.call_args_list] + [a for a in seen if any(str(x).endswith("status.py") for x in a)]
        return code, err.getvalue(), started

    def asks_nothing(self, *args, code=0, stdin=""):
        got, err, spawned = self.run_it(*args, stdin=stdin)
        self.assertEqual(code, got, err)
        self.assertEqual([], spawned, args)

    def test_no_verb_that_changes_what_the_app_shows_starts_a_build(self):
        self.assertFalse(hasattr(self.tool, "ask_for_page"))
        self.asks_nothing("thread", "--zone", "Work", "--project", "Acme", "--name", "Renewal")
        self.commit("Renewal")
        self.asks_nothing("park", "--zone", "Work", "--project", "Acme", "--thread", "Renewal")
        self.commit("Renewal parked")
        self.asks_nothing("wake", "--zone", "Work", "--project", "Acme", "--thread", "Renewal")
        self.commit("Renewal woken")
        self.asks_nothing("rename", "--zone", "Work", "--project", "Acme", "--thread", "Renewal", "--to", "Renewals")
        self.asks_nothing("delete", "--zone", "Work", "--project", "Acme", "--thread", "Renewals", "--confirm", "Renewals")
        commit = self.git("rev-parse", "--short", "HEAD").stdout.strip()
        self.asks_nothing("undo", "--zone", "Work", "--commit", commit)
        self.asks_nothing("project", "--zone", "Work", "--name", "Birch", "--party", "birch", "--thread", "Launch Plan")
        self.asks_nothing("zone", "Garden", "--holds", "The house and the garden")
        self.assertFalse((self.root / "System" / "generated" / "status.html").exists())

    def test_a_refusal_asks_for_nothing(self):
        self.asks_nothing("thread", "--zone", "Work", "--project", "Acme", "--name", "Pricing", code=1)
        self.asks_nothing("delete", "--zone", "Work", "--project", "Acme", "--thread", "Freight", "--confirm", "freight",
                          code=1)
        commit = self.git("rev-parse", "--short", "HEAD").stdout.strip()
        self.asks_nothing("undo", "--zone", "Work", "--commit", commit, code=1)          # not a rename or a deletion
        self.asks_nothing("wake", "--zone", "Work", "--project", "Acme", "--thread", "Freight", code=1)  # not parked

    def test_what_only_reads_asks_for_nothing(self):
        self.asks_nothing("delete", "--zone", "Work", "--project", "Acme", "--thread", "Freight")
        self.assertTrue(self.freight.is_file())
        self.asks_nothing("thread", "--zone", "Work", "--project", "Acme", "--name", "Renewal", "--check")
        self.asks_nothing("project", "--zone", "Work", "--name", "Birch", "--party", "birch", "--thread", "Plan", "--check")
        self.asks_nothing("rename", "--zone", "Work", "--project", "Acme", "--thread", "Freight", "--to", "Lanes", "--check")
        read = json.dumps({"verb": "checkpoint", "zone": "Work", "project": "Acme", "thread": "Pricing", "read": True})
        self.asks_nothing("checkpoint", stdin=read)

    def test_a_request_from_the_page_asks_for_nothing(self):
        os.environ["GARRICK_CALLER_BUILDS_PAGE"] = "1"
        self.asks_nothing("thread", "--zone", "Work", "--project", "Acme", "--name", "Renewal")
        self.assertTrue((self.work / "Acme" / "Threads" / "Renewal" / "Renewal.md").is_file())

    def test_page_action_tells_scaffold_the_app_builds_the_page(self):
        self.assertEqual(self.tool.CALLER_BUILDS_PAGE, pa.CALLER_BUILDS_PAGE)
        done = subprocess.CompletedProcess([], 0, stdout="Created thread Renewal.\n", stderr="")
        with mock.patch.object(pa.subprocess, "run", return_value=done) as ran:
            pa.scaffold(self.root, "thread", "--zone", "Work", "--project", "Acme", "--name", "Renewal")
        self.assertEqual("1", ran.call_args.kwargs["env"]["GARRICK_CALLER_BUILDS_PAGE"])
        self.assertEqual(os.environ["HOME"], ran.call_args.kwargs["env"]["HOME"])      # the rest of the environment kept

    def test_correct_builds_no_page(self):
        """0.98.0 (P7k): a correction rebuilds the Meetings index where a page of it changed, and no status page."""
        self.freight.write_text(self.freight.read_text(encoding="utf-8") + "\nLantern Ltd ships it.\n", encoding="utf-8")
        import correct                       # the repository's own; fixtures puts the tools folder on sys.path
        hits = correct.find_hits(self.root, "Lantern Ltd", "Lantern Group")
        ran = subprocess.CompletedProcess([], 0, stdout="", stderr="")
        with mock.patch.object(correct.subprocess, "run", return_value=ran) as run:
            done = correct.apply(self.root, "Lantern Ltd", "Lantern Group", hits=hits, commit=False)
        self.assertNotIn("System/generated/status.html", done.rebuilt)
        self.assertEqual([], [c.args[0] for c in run.call_args_list if any(str(x).endswith("status.py") for x in c.args[0])])

    def test_an_older_builder_is_not_asked_to_reuse_the_check(self):
        """#260: a status.py from before --reuse-check would refuse the flag,
        and a build started apart would fail without a word."""
        import garrick_lib
        self.assertEqual(float("inf"), garrick_lib.CHECK_REUSE)
        self.builder.write_text("# an older status page, with --same-flags and --settle\n", encoding="utf-8")
        self.assertEqual([sys.executable, str(self.builder), "--workspace", str(self.root), "--same-flags"],
                         garrick_lib.status_command(self.root))

    def test_without_the_status_extra_nothing_happens_and_nothing_is_said(self):
        self.builder.unlink()
        out, err = io.StringIO(), io.StringIO()
        import garrick_lib
        with mock.patch.object(garrick_lib, "detach") as spawn, contextlib.redirect_stdout(out), \
                contextlib.redirect_stderr(err):
            code = self.tool.main(["--root", str(self.root), "thread", "--zone", "Work", "--project", "Acme",
                                   "--name", "Renewal"])
        self.assertEqual(0, code, err.getvalue())
        self.assertEqual([], spawn.call_args_list)
        self.assertEqual("", err.getvalue())
        self.assertNotIn("status", out.getvalue().lower())

    def test_the_libs_detach_still_starts_a_process_apart_and_does_not_wait(self):
        """garrick_lib.detach() is unchanged (a wall file): it still starts what it is given apart, for its other callers."""
        import garrick_lib
        cmd = [sys.executable, "-c", "pass"]
        with mock.patch("subprocess.Popen") as popen:
            self.assertTrue(garrick_lib.detach(cmd))
        popen.assert_called_once()
        self.assertEqual(cmd, popen.call_args.args[0])
        kw = popen.call_args.kwargs
        self.assertTrue(kw["start_new_session"])
        self.assertEqual((subprocess.DEVNULL,) * 3, (kw["stdin"], kw["stdout"], kw["stderr"]))
        popen.return_value.wait.assert_not_called()


if __name__ == "__main__":
    unittest.main()


class TestATemplateLeftUnfilled(Installed):
    """M4 of 0.97.0's review: a template that still holds a placeholder after scaffold.py fills it (an edited template with a
    mistyped name, or templates newer than the script) is refused when it happens: nothing is written, and the refusal names
    the placeholder, in a code span, and the template it is in."""

    BAD = "{" * 2 + "OWNERX" + "}" * 2

    def spoil(self, kind):
        note = next((self.root / "System" / "templates" / kind).glob("*.md"))
        text = note.read_text(encoding="utf-8")
        note.write_text(text.replace("status: active\n", "status: active\nowner: %s\n" % self.BAD, 1), encoding="utf-8")

    def made(self):
        return sorted(p.name for p in (self.root / "Zones" / "Work").iterdir())

    def test_a_project_template_with_an_unknown_placeholder_is_refused_and_nothing_is_made(self):
        self.spoil("project")
        before = self.made()
        for extra in ((), ("--check",)):
            r = self.run_tool("scaffold.py", "project", "--zone", "Work", "--name", "Alpha", *extra)
            self.assertNotEqual(0, r.returncode, r.stdout)
            said = r.stdout + r.stderr
            self.assertIn("`%s`" % self.BAD, said)
            self.assertIn("System/templates/project", said)
            self.assertEqual(before, self.made())

    def test_a_thread_template_with_an_unknown_placeholder_is_refused_and_nothing_is_made(self):
        self.spoil("thread")
        before = self.made()
        r = self.run_tool("scaffold.py", "project", "--zone", "Work", "--name", "Alpha", "--thread", "Pricing")
        self.assertNotEqual(0, r.returncode, r.stdout)
        self.assertIn("`%s`" % self.BAD, r.stdout + r.stderr)
        self.assertEqual(before, self.made())                                  # not even the project
        r = self.run_tool("scaffold.py", "project", "--zone", "Work", "--name", "Beta")
        self.assertEqual(0, r.returncode, r.stderr)
        r = self.run_tool("scaffold.py", "thread", "--zone", "Work", "--project", "Beta", "--name", "Freight")
        self.assertNotEqual(0, r.returncode, r.stdout)
        self.assertIn("System/templates/thread", r.stdout + r.stderr)
        self.assertFalse((self.root / "Zones" / "Work" / "Beta" / "Threads" / "Freight").exists())

    def test_the_shipped_templates_still_make_a_project_and_a_thread(self):
        r = self.run_tool("scaffold.py", "project", "--zone", "Work", "--name", "Alpha", "--thread", "Pricing")
        self.assertEqual(0, r.returncode, r.stderr)
        self.assertTrue((self.root / "Zones" / "Work" / "Alpha" / "Threads" / "Pricing" / "Pricing.md").is_file())

    def test_a_placeholder_quoted_in_a_code_span_in_a_template_is_no_refusal(self):
        """Confirmation pass, fault 3: the refusal takes code spans out as check.py does, so a template that quotes a
        placeholder in backticks still makes its project; one outside them is still refused."""
        note = next((self.root / "System" / "templates" / "project").glob("*.md"))
        note.write_text(note.read_text(encoding="utf-8") + "\nThe installer fills `%s`.\n\n```\n%s\n```\n" % (self.BAD, self.BAD),
                        encoding="utf-8")
        r = self.run_tool("scaffold.py", "project", "--zone", "Work", "--name", "Alpha")
        self.assertEqual(0, r.returncode, r.stdout + r.stderr)
        self.assertTrue((self.root / "Zones" / "Work" / "Alpha" / "Alpha.md").is_file())

    def test_the_code_span_rule_is_the_checks_own(self):
        import importlib.util as iu
        tools = REPO / "template" / "System" / "tools"
        sys.path.insert(0, str(tools))
        self.addCleanup(sys.path.remove, str(tools))
        loaded = []
        for name in ("check", "scaffold"):
            spec = iu.spec_from_file_location("k1_code_re_" + name, str(tools / (name + ".py")))
            mod = iu.module_from_spec(spec)
            sys.modules[spec.name] = mod                   # its dataclasses look their module up by name
            self.addCleanup(sys.modules.pop, spec.name, None)
            spec.loader.exec_module(mod)
            loaded.append((mod.CODE_RE.pattern, mod.CODE_RE.flags))
        self.assertEqual(loaded[0], loaded[1])
