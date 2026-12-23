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

SHARED = SharedInstall(install_example)
NOTHING = {"project": False, "meeting": False, "wrapped": False, "resumed": False, "closed": False, "example": ""}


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

    def test_a_meeting_page_ticks_the_second(self):
        self.meeting("Work")
        self.assertEqual(dict(NOTHING, meeting=True), self.steps())

    def test_a_resume_point_of_its_own_ticks_the_third(self):
        self.wrap(self.scaffold())
        self.assertEqual(dict(NOTHING, project=True, wrapped=True), self.steps())

    def test_the_worked_example_counts_for_no_step(self):
        self.example()
        self.assertEqual(dict(NOTHING, example="Personal"), self.steps())

    @unittest.skipIf(not hasattr(os, "geteuid") or os.geteuid() == 0, "a file that cannot be read")
    def test_a_note_that_cannot_be_read_ticks_nothing(self):
        note = self.scaffold()
        note.chmod(0)
        self.addCleanup(note.chmod, 0o644)
        self.assertIsNone(self.steps()["wrapped"])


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

    def test_only_the_app_may_send_it(self):
        self.assertIn("first-steps", pa.PAGE_ONLY)

    def test_a_record_that_cannot_be_read_is_unknown(self):
        folder = self.ws / "System" / "generated"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "first-steps.json").write_text("not json", encoding="utf-8")
        said = self.steps()
        self.assertEqual((None, None), (said["resumed"], said["closed"]))


class TheWords(unittest.TestCase):
    """What the card says is what the Guide's first session says."""

    def setUp(self):
        swift = app_source.read(ROOT / "extras" / "status" / "app", only="AppOverview.swift")
        self.steps = re.findall(r'FirstStep\(title: "([^"]+)", say: (nil|"[^"]*"), line: "([^"]*)",\s*guide: "([^"]+)"\)', swift)
        self.assertEqual(4, len(self.steps), "the card lists four steps")
        self.page = (ROOT / "docs" / "first-session.md").read_text(encoding="utf-8")

    def test_the_guide_gives_the_same_four_steps_in_the_same_words(self):
        self.assertIn("\n## The four steps\n", self.page)
        section = self.page.split("\n## The four steps\n", 1)[1].split("\n## ", 1)[0]
        items = re.findall(r"^\d\. (.+)$", section, re.M)
        self.assertEqual(4, len(items))
        for (title, say, line, _), item in zip(self.steps, items):
            self.assertIn("**%s.**" % title, item)
            if say == "nil":
                self.assertIn(line.replace("Resume", "*Resume*"), item)
            else:
                self.assertIn("“%s”" % say.strip('"'), item)

    def test_each_step_links_to_a_heading_the_guide_has(self):
        heads = {guide.page_id("first-session.md", guide.slug(h)) for h in re.findall(r"^## (.+)$", self.page, re.M)}
        for _, _, _, place in self.steps:
            self.assertIn(place, heads)


if __name__ == "__main__":
    unittest.main()
