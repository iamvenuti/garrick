"""The first steps card (#959): what the workspace holds of each step, what the one verb records, and that the card and the
Guide say the same words. The card's own rules (when it shows, what closes it) are the app cases:

    python3 tools/app_check.py --only "Start here"

    cd tests && python3 -m unittest test_first_steps
"""

import json
import os
import re
import subprocess
import sys
import unittest
from pathlib import Path

import app_source
from shared_install import SharedInstall
from test_update import install_example, case_env
from test_page_action import pa

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "extras" / "status"))
import guide  # noqa: E402
import live  # noqa: E402

SHARED = SharedInstall(install_example)
NOTHING = {"project": False, "meeting": False, "briefed": False, "wrapped": False, "resumed": False, "closed": False, "example": ""}


def setUpModule():
    SHARED.make()


def tearDownModule():
    SHARED.close()


class WorkspaceCase(unittest.TestCase):
    def setUp(self):
        self.base = SHARED.copy()
        self.addCleanup(SHARED.release)
        self.ws = self.base / "ws"

    def steps(self):
        code = ("import json, sys; sys.path.insert(0, sys.argv[1] + '/System/tools'); import view; "
                "f = getattr(view, 'first_steps', None); print(json.dumps(f(sys.argv[1]) if f else None))")
        out = subprocess.run([sys.executable, "-B", "-c", code, str(self.ws)], capture_output=True, text=True, env=case_env(self.base))
        self.assertEqual(0, out.returncode, out.stderr)
        said = json.loads(out.stdout)
        self.assertIsNotNone(said, "the view model gives no first steps")
        return said

    def scaffold(self, zone="Work", project="Supplier Review", thread="Next Call"):
        out = subprocess.run([sys.executable, str(self.ws / "System" / "tools" / "scaffold.py"), "project", "--zone", zone,
                              "--name", project, "--thread", thread], capture_output=True, text=True, env=case_env(self.base))
        self.assertEqual(0, out.returncode, out.stdout + out.stderr)
        return self.ws / "Zones" / zone / project / "Threads" / thread / (thread + ".md")

    def wrap(self, note):
        text = note.read_text(encoding="utf-8")
        line = next(l for l in text.splitlines() if l.startswith("| Next action |"))
        note.write_text(text.replace(line, "| Next action | Send Dana the price sheet |"), encoding="utf-8")

    def meeting(self, zone, name="261005 - Call with Acme.md"):
        folder = self.ws / "Wikis" / "Meetings" / "wiki" / "sources"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text("---\ntype: meeting\nzone: %s\n---\n\n# Call with Acme\n" % zone, encoding="utf-8")

    def example(self):
        """A zone marked as the worked example, with a wrapped piece of work and a meeting page of its own."""
        zone = self.ws / "Zones" / "Personal"
        (zone / ".example.json").write_text(json.dumps({"zone": "Personal"}), encoding="utf-8")
        self.wrap(self.scaffold("Personal", "Trade Show", "Stand"))
        self.meeting("Personal")


class EachStep(WorkspaceCase):
    def test_a_new_workspace_has_done_nothing(self):
        self.assertEqual(NOTHING, self.steps())

    def test_a_project_ticks_the_first_and_not_the_third(self):
        self.scaffold()
        self.assertEqual(dict(NOTHING, project=True), self.steps(), "a note the template wrote is no resume point")

    LINK = "[[Meetings/wiki/sources/261005 - Call with Acme|Call with Acme]]"

    def test_a_brief_that_rests_on_a_filed_page_ticks_the_third(self):
        note = self.scaffold()
        project = note.parents[2]
        saved = project / "Deliverables" / "261005 - Brief for the call.md"
        saved.parent.mkdir(parents=True, exist_ok=True)
        saved.write_text("A brief from nothing filed.\n", encoding="utf-8")
        self.assertFalse(self.steps()["briefed"])
        saved.write_text(self.LINK + "\n\nAsk for the quote.\n", encoding="utf-8")
        self.assertTrue(self.steps()["briefed"])
        saved.unlink()
        note.write_text(note.read_text(encoding="utf-8") + "\nSee " + self.LINK + "\n", encoding="utf-8")
        self.assertFalse(self.steps()["briefed"], "a note that cites a call is not yet a brief")
        text = note.read_text(encoding="utf-8")
        note.write_text(re.sub(r"(?m)^<Who asked.*>$", "Dana asked for the next call.", text), encoding="utf-8")
        self.assertTrue(self.steps()["briefed"])

    def test_the_worked_examples_brief_ticks_nothing(self):
        self.example()
        saved = self.ws / "Zones" / "Personal" / "Trade Show" / "Deliverables" / "261005 - Brief.md"
        saved.parent.mkdir(parents=True, exist_ok=True)
        saved.write_text(self.LINK + "\n", encoding="utf-8")
        self.assertFalse(self.steps()["briefed"])

    def test_a_meeting_page_ticks_the_second(self):
        self.meeting("Work")
        self.assertEqual(dict(NOTHING, meeting=True), self.steps())

    def test_a_resume_point_of_its_own_ticks_the_third(self):
        self.wrap(self.scaffold())
        self.assertEqual(dict(NOTHING, project=True, wrapped=True), self.steps())

    INTERVIEWED = ("### Resume here\n\n**Where it stands, 5 October 2026.** Dana asked for it on Monday.\n\n| | |\n|---|---|\n"
                   "| Live artifact | |\n| Rebuild with | |\n| Next action | List the suppliers, mine |\n| Keep in mind | |\n"
                   "| Waiting on | |\n| Deadline | 9 October 2026 |\n\n---\n\n**5 October 2026.** Set up by the interview.\n")

    def interviewed(self):
        """A new thread as the interview skill leaves it: the block that skill shows, with an answer in it (#1073)."""
        skill = (ROOT / "template" / "System" / "skills" / "interview" / "SKILL.md").read_text(encoding="utf-8")
        shown = skill.split("### Resume here\n", 1)[1].split("```", 1)[0]
        labels = lambda text: re.findall(r"(?m)^\| ([A-Z][a-z ]+) \|", text)
        self.assertEqual(labels(shown), labels(self.INTERVIEWED))
        self.assertTrue(shown.rstrip().endswith(".** Set up by the interview."), shown)
        note = self.scaffold()
        head = note.read_text(encoding="utf-8").split("### Resume here", 1)[0]
        note.write_text(re.sub(r"(?m)^<[^\n]*>$", "", head) + self.INTERVIEWED, encoding="utf-8")
        return note

    def git(self, folder, *args):
        out = subprocess.run(["git", "-C", str(folder), *args], capture_output=True, text=True, env=case_env(self.base))
        self.assertEqual(0, out.returncode, out.stdout + out.stderr)
        return out.stdout

    def test_what_the_interview_filled_is_no_wrap(self):
        """#1073: the interview writes the next action and the date, so nothing reads as the template's; nobody has wrapped it."""
        self.interviewed()
        self.assertEqual(dict(NOTHING, project=True), self.steps())
        check = subprocess.run([sys.executable, str(self.ws / "System" / "tools" / "check.py"), "--json"],
                               capture_output=True, text=True, env=case_env(self.base))
        self.assertNotIn("still the template's", check.stdout)

    def test_a_real_wrap_of_that_thread_ticks_it(self):
        note = self.interviewed()
        zone = self.ws / "Zones" / "Work"
        self.git(zone, "add", "-A")
        self.git(zone, "commit", "-qm", "Interview: Supplier Review")
        words = {"zone": "Work", "project": "Supplier Review", "thread": "Next Call", "message": "Next Call: the list is made",
                 "entry": "Made the list.",
                 "resume": {"stands": "The list is made.",
                            "rows": {"Live artifact": "none yet", "Rebuild with": "nothing", "Next action": "Send Dana the list",
                                     "Keep in mind": "nothing", "Waiting on": "nobody", "Deadline": "none"}}}
        done = subprocess.run([sys.executable, str(self.ws / "System" / "tools" / "wrap.py"), "--json"], input=json.dumps(words),
                              capture_output=True, text=True, env=case_env(self.base), cwd=str(self.ws))
        self.assertEqual("saved", json.loads(done.stdout)["outcome"], done.stdout + done.stderr)
        wrapped = note.read_text(encoding="utf-8")
        self.assertLess(wrapped.index("Made the list."), wrapped.index("Set up by the interview."))
        self.assertEqual(dict(NOTHING, project=True, wrapped=True), self.steps())
        # The same work with the interview's entry left on top, as an edit by hand can leave it: every row says something.
        lines = [l for l in wrapped.split("\n") if "Made the list." not in l]
        note.write_text("\n".join(lines), encoding="utf-8")
        self.assertTrue(self.steps()["wrapped"])

    def test_resume_points_filled_in_with_a_row_left_empty_are_no_wrap(self):
        """#1073: "fill in my resume points" adds an entry above the interview's and may leave a row empty; nobody has wrapped it."""
        said = "Resume point filled in."
        skill = (ROOT / "template" / "System" / "skills" / "setup" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("`**<today, as 8 January 2027>.** %s`" % said, " ".join(skill.split()))
        note = self.interviewed()
        text = note.read_text(encoding="utf-8").replace("| Waiting on | |", "| Waiting on | nobody |")
        note.write_text(text.replace("---\n\n**5 October", "---\n\n**6 October 2026.** %s\n\n**5 October" % said, 1), encoding="utf-8")
        self.assertIn(said, note.read_text(encoding="utf-8"))
        self.assertEqual(dict(NOTHING, project=True), self.steps())

    def test_a_thread_wrapped_in_an_older_release_still_ticks_it(self):
        """A template note that v0.115.0's wrap filled in: wrap.py is that release's, and the interview's entry is nowhere."""
        note = self.scaffold()
        self.git(self.ws / "Zones" / "Work", "add", "-A")
        self.git(self.ws / "Zones" / "Work", "commit", "-qm", "New project Supplier Review")
        words = {"zone": "Work", "project": "Supplier Review", "thread": "Next Call", "message": "Next Call: started", "entry": "Started.",
                 "resume": {"stands": "Started.", "rows": dict.fromkeys(("Live artifact", "Rebuild with", "Next action", "Keep in mind",
                                                                         "Waiting on", "Deadline"), "none")}}
        done = subprocess.run([sys.executable, str(self.ws / "System" / "tools" / "wrap.py"), "--json"], input=json.dumps(words),
                              capture_output=True, text=True, env=case_env(self.base), cwd=str(self.ws))
        self.assertEqual("saved", json.loads(done.stdout)["outcome"], done.stdout + done.stderr)
        self.assertNotIn("Set up by the interview", note.read_text(encoding="utf-8"))
        self.assertTrue(self.steps()["wrapped"])

    def test_the_worked_example_counts_for_no_step(self):
        self.example()
        self.assertEqual(dict(NOTHING, example="Personal"), self.steps())

    @unittest.skipIf(not hasattr(os, "geteuid") or os.geteuid() == 0, "a file that cannot be read")
    def test_a_note_that_cannot_be_read_ticks_nothing(self):
        note = self.scaffold()
        note.chmod(0)
        self.addCleanup(note.chmod, 0o644)
        self.assertIsNone(self.steps()["wrapped"])

    def closed_to_listing(self, folder):
        if not hasattr(os, "geteuid") or os.geteuid() == 0:
            self.skipTest("a folder that cannot be listed")
        folder.chmod(0)
        self.addCleanup(folder.chmod, 0o755)

    def test_a_folder_that_cannot_be_listed_is_unknown_and_never_not_done(self):
        """D1: `false` would show an established workspace the card of a new one, and keep it there."""
        self.wrap(self.scaffold())
        work = self.ws / "Zones" / "Work"
        for folder in (work / "Supplier Review" / "Threads", work / "Supplier Review", work, self.ws / "Zones"):
            with self.subTest(folder=folder.relative_to(self.ws).as_posix()):
                self.closed_to_listing(folder)
                said = self.steps()
                folder.chmod(0o755)
                self.assertEqual((None, None), (said["project"], said["wrapped"]))

    def test_what_another_zone_holds_still_ticks(self):
        self.wrap(self.scaffold("Personal", "Trade Show", "Stand"))
        self.closed_to_listing(self.ws / "Zones" / "Work")
        said = self.steps()
        self.assertEqual((True, True), (said["project"], said["wrapped"]))

    def test_the_worked_example_still_counts_for_nothing_beside_a_zone_that_cannot_be_read(self):
        self.example()
        self.closed_to_listing(self.ws / "Zones" / "Work")
        self.assertEqual(dict(NOTHING, project=None, briefed=None, wrapped=None, example="Personal"), self.steps())

    def test_a_meetings_folder_that_cannot_be_listed_is_unknown(self):
        self.meeting("Work")
        self.closed_to_listing(self.ws / "Wikis" / "Meetings" / "wiki")
        self.assertIsNone(self.steps()["meeting"])


OLD_RECORD = """# How I work here

Checked 5 October 2026 by the setup skill. Say "check my setup" after installing or removing a tool.

- **Assistant**: Claude, in its desktop app.
- **Replies**: typed.
- **Notes in Obsidian**: yes, the workspace is a vault.
"""


class SetUp(WorkspaceCase):
    """*Set up Garrick* (#1065): a value of its own beside the steps, never a sixth step."""

    def said(self):
        code = "import json, sys; sys.path.insert(0, sys.argv[1] + '/System/tools'); import view; print(json.dumps(view.set_up(sys.argv[1])))"
        out = subprocess.run([sys.executable, "-B", "-c", code, str(self.ws)], capture_output=True, text=True, env=case_env(self.base))
        self.assertEqual(0, out.returncode, out.stderr)
        return json.loads(out.stdout)

    def test_a_new_install_ships_no_record_and_is_not_set_up(self):
        self.assertIs(False, self.said())
        self.assertEqual(NOTHING, self.steps(), "the five steps hold a sixth")

    def test_the_record_of_this_release_or_of_an_older_one_counts_as_done(self):
        record = self.ws / "System" / "setup.md"
        for text in (OLD_RECORD, OLD_RECORD.replace("- **Notes in Obsidian**: yes, the workspace is a vault.\n", "- **Told of a new Garrick**: not asked.\n"),
                     "# How I work here\n\nMostly by voice.\n"):
            record.write_text(text, encoding="utf-8")
            self.assertIs(True, self.said())
        record.write_text(" \n", encoding="utf-8")
        self.assertIs(False, self.said(), "an empty file is no record")

    @unittest.skipIf(not hasattr(os, "geteuid") or os.geteuid() == 0, "a file that cannot be read")
    def test_a_record_that_cannot_be_read_is_unknown_and_never_not_done(self):
        record = self.ws / "System" / "setup.md"
        record.write_text(OLD_RECORD, encoding="utf-8")
        record.chmod(0)
        self.addCleanup(record.chmod, 0o644)
        self.assertIsNone(self.said())
        record.chmod(0o644)
        record.unlink()
        record.mkdir()
        self.assertIsNone(self.said())

    def test_the_helper_gives_it_beside_the_steps_and_an_older_core_gives_none(self):
        work = ForTheApp.builder(self)
        doc = work._work()
        self.assertEqual((NOTHING, False), (doc["steps"], doc["setup"]))
        view = work.readers.view
        self.addCleanup(setattr, view, "set_up", view.set_up)
        del view.set_up
        doc = work._work()
        self.assertEqual(NOTHING, doc["steps"])
        self.assertNotIn("setup", doc)

    def test_the_record_builds_the_work_document_again(self):
        path = Path(os.path.realpath(str(self.ws))) / "System" / "setup.md"
        self.assertIn("work", live.Classifier(self.ws, self.base / "jobs").kinds(str(path)))


class Recorded(WorkspaceCase):
    def record(self, done):
        try:
            return pa.act(self.ws, {"verb": "first-steps", "done": done})
        except pa.Refused as e:
            self.fail("first-steps was refused: %s" % e)

    def test_resume_pressed_and_the_card_closed_are_kept(self):
        self.record("resumed")
        self.assertEqual(dict(NOTHING, resumed=True), self.steps())
        self.record("closed")
        self.assertEqual(dict(NOTHING, resumed=True, closed=True), self.steps())

    def test_settings_brings_a_closed_card_back(self):
        self.record("resumed")
        self.record("closed")
        self.record("back")
        self.assertEqual(dict(NOTHING, resumed=True), self.steps())

    def test_the_record_is_never_committed(self):
        self.record("closed")
        out = subprocess.run(["git", "-C", str(self.ws), "status", "--porcelain", "--untracked-files=all"], capture_output=True, text=True, check=True)
        self.assertNotIn("first-steps", out.stdout)

    def test_any_other_value_is_refused_and_nothing_is_written(self):
        for bad in ("project", "", None, 1):
            with self.assertRaises(pa.Refused):
                pa.act(self.ws, {"verb": "first-steps", "done": bad})
        self.assertFalse((self.ws / "System" / "generated" / "first-steps.json").exists())

    def test_a_write_that_fails_leaves_no_temporary_file(self):
        """D3."""
        folder = self.ws / "System" / "generated"
        (folder / "first-steps.json").mkdir(parents=True)
        before = sorted(p.name for p in folder.iterdir())
        with self.assertRaises(pa.Refused):
            pa.act(self.ws, {"verb": "first-steps", "done": "resumed"})
        self.assertEqual(before, sorted(p.name for p in folder.iterdir()))

    def test_nothing_is_written_through_a_link(self):
        for linked in (("System", "generated"), ("System",)):
            with self.subTest(linked="/".join(linked)):
                there = self.ws.joinpath(*linked)
                there.mkdir(parents=True, exist_ok=True)
                elsewhere = self.base / ("moved-" + linked[-1])
                os.rename(str(there), str(elsewhere))
                os.symlink(str(elsewhere), str(there))
                try:
                    with self.assertRaises(pa.Refused):
                        pa.first_steps(self.ws, {"done": "resumed"})
                    self.assertEqual([], list(elsewhere.rglob("first-steps.json*")))
                finally:
                    there.unlink()
                    os.rename(str(elsewhere), str(there))

    def test_the_record_keeps_only_its_own_two_keys(self):
        folder = self.ws / "System" / "generated"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "first-steps.json").write_text('{"resumed": true, "closed": 1, "project": true}', encoding="utf-8")
        self.record("resumed")
        self.assertEqual({"resumed": True}, json.loads((folder / "first-steps.json").read_text(encoding="utf-8")))

    def test_a_request_that_names_a_file_or_a_zone_is_refused(self):
        for more in ({"path": "System/context.md"}, {"zone": "Work"}):
            with self.assertRaises(pa.Refused):
                pa.act(self.ws, dict({"verb": "first-steps", "done": "resumed"}, **more))
        self.assertFalse((self.ws / "System" / "generated" / "first-steps.json").exists())

    def test_only_the_app_may_send_it(self):
        self.assertIn("first-steps", pa.PAGE_ONLY)

    def test_a_record_that_cannot_be_read_is_unknown(self):
        folder = self.ws / "System" / "generated"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "first-steps.json").write_text("not json", encoding="utf-8")
        said = self.steps()
        self.assertEqual((None, None), (said["resumed"], said["closed"]))


class ForTheApp(WorkspaceCase):
    """The read helper: the steps travel with the work document, and the record is watched."""

    def builder(self):
        return live.Builder(self.ws, self.base / "jobs", live.Readers(self.ws), live.Inputs(), live.Clock("2026-10-05T12:00:00"))

    def test_the_work_document_carries_the_steps(self):
        self.meeting("Work")
        self.assertEqual(dict(NOTHING, meeting=True), self.builder()._work().get("steps"))

    def test_the_record_and_nothing_else_builds_the_work_document_again(self):
        kinds = live.Classifier(self.ws, self.base / "jobs").kinds
        record = Path(os.path.realpath(str(self.ws))) / "System" / "generated" / "first-steps.json"
        self.assertEqual({"work"}, kinds(str(record)))


class TheWords(unittest.TestCase):
    """What the card says is what the Guide's first session says."""

    def setUp(self):
        swift = app_source.read(ROOT / "extras" / "status" / "app", only="AppOverview.swift")
        self.steps = re.findall(r'FirstStep\(title: "([^"]+)", say: (nil|"[^"]*"), line: "([^"]*)",\s*guide: "([^"]+)"\)', swift)
        self.assertEqual(5, len(self.steps), "the card lists five steps")
        self.notes = "".join(re.findall(r'"([^"]*)"', swift.split("let firstNotes = ", 1)[1].split("\n\n", 1)[0].split("\nfinal class", 1)[0]))
        self.page = (ROOT / "docs" / "first-session.md").read_text(encoding="utf-8")
        self.detail = (ROOT / "docs" / "app" / "overview.md").read_text(encoding="utf-8")
        self.assertEqual(1, self.detail.count("\n### The five first steps\n"))
        self.detail = self.detail.split("\n### The five first steps\n", 1)[1].split("\n## ", 1)[0]

    def test_the_guide_gives_the_same_five_steps_in_the_same_words(self):
        items = re.findall(r"^\d\. (.+)$", self.detail, re.M)
        self.assertEqual(5, len(items))
        for (title, say, line, _), item in zip(self.steps, items):
            self.assertIn("**%s.**" % title, item)
            if say == "nil":
                self.assertIn(line.replace("Resume", "*Resume*"), item)
            else:
                self.assertIn("“%s”%s." % (say.strip('"'), " " + line if line else ""), item)

    def test_the_card_and_the_guide_say_whom_to_tell_and_what_goes_with_the_request(self):
        swift = app_source.read(ROOT / "extras" / "status" / "app", only="AppOverview.swift")
        said = "Say these to your assistant."
        self.assertIn('Text("%s")' % said, swift)
        self.assertIn(said, self.detail)
        self.assertEqual(["Say what you need to prepare", "Give Garrick one conversation", "Get a brief from Garrick", "Save where you stand", "Come back to it"],
                         [s[0] for s in self.steps])
        self.assertEqual(("with your own notes; Copy takes this sentence with sample notes after it", "Press Resume on the row of the work you saved."),
                         (self.steps[1][2], self.steps[4][2]))

    def test_the_setup_row_is_no_sixth_step_and_its_words_and_buttons_can_be_told_apart(self):
        """The design review of 0.115.0: no circle, no secondary grey on the words, and Copy a link beside an Open button and the button where it is alone."""
        swift = app_source.read(ROOT / "extras" / "status" / "app", only="AppOverview.swift")
        row = swift.split("\tvar setupRow: some View {", 1)[1].split("\n\tfunc row(", 1)[0]
        self.assertNotIn("Image(", row)
        self.assertNotIn("Not done", row)
        self.assertNotIn(".secondary", row)
        self.assertIn('.accessibilityElement(children: .contain).accessibilityLabel("Before the steps")', row)
        self.assertIn("if o.setupWays.isEmpty { copy } else { copy.buttonStyle(.link) }", row)

    def test_the_first_day_page_says_the_cards_words_and_holds_its_sample_notes(self):
        for _, say, _, _ in self.steps:
            if say != "nil":
                said = say.strip('"')
                self.assertIn(said[0].upper() + said[1:], self.page)
        self.assertIn("Northwind Paper", self.notes)
        self.assertIn("\n> %s\n" % self.notes, self.page)

    def test_each_step_links_to_a_heading_the_guide_has(self):
        heads = {guide.page_id("first-session.md", guide.slug(h)) for h in re.findall(r"^## (.+)$", self.page, re.M)}
        for _, _, _, place in self.steps:
            self.assertIn(place, heads)


if __name__ == "__main__":
    unittest.main()
