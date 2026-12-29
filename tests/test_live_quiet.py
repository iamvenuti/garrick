"""The read helper stays quiet (`extras/status/live.py`, 0.113.0, D9 and D10): what in a zone starts a build, and the pause after an
expensive one.

    cd tests && python3 -m unittest test_live_quiet

What is held here:

    a file      that is no note starts a build of `waiting` and `tabs` only (they count and list every file), when it appears,
                goes or is renamed and at its first write after git changes; writing it again starts none
    a note      is seen however it is written: a temporary file renamed over it, a write through a link, a folder renamed or
                removed, a moved project, after a burst of 5,000 files
    the pause   grows with what the last pass cost, has an upper bound, leaves a change after a quiet time at once and loses
                none made during the pause or during a build
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

sys.dont_write_bytecode = True

import live_case as lc  # noqa: E402
from fixtures import project_hub, write  # noqa: E402

sys.path.insert(0, str(lc.REPO / "template" / "System" / "tools"))
sys.path.insert(0, str(lc.LIVE.parent))
import live  # noqa: E402

FILES = {"waiting", "tabs"}
ALL_NOTES = {"menu", "todo", "work", "sessions", "inbox", "waiting", "context", "tabs"}


class Rule(unittest.TestCase):
    """The rule, a path at a time, with the files there for the classifier to look at."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.ws = Path(self._tmp.name).resolve() / "w"
        self.zone = self.ws / "Zones" / "Work"
        self.folder = self.zone / "Acme" / "Sources"
        self.folder.mkdir(parents=True)
        (self.folder / "kept.py").write_text("x")
        self.rule = live.Classifier(self.ws, self.ws.parent / "jobs")

    def kinds(self, path):
        return self.rule.kinds(str(path))

    def put(self, path, text="x"):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return self.kinds(path)

    def test_a_program_file_counts_when_it_appears_and_not_when_it_is_written_again(self):
        f = self.folder / "a.py"
        self.assertEqual(FILES, self.put(f))
        for n in range(3):
            self.assertEqual(set(), self.put(f, str(n)), "write %d" % n)

    def test_a_picture_and_a_deck_count_as_a_program_file_does(self):
        self.put(self.folder / "first.txt")
        for name in ("a.png", "a.pdf", "a.pptx", "a"):
            self.assertEqual(FILES, self.put(self.folder / name), name)
            self.assertEqual(set(), self.put(self.folder / name, "2"), name)

    def test_a_file_removed_or_renamed_counts_though_it_was_there_before_the_helper(self):
        f = self.folder / "kept.py"
        f.unlink()
        self.assertLessEqual(FILES, self.kinds(f))          # the first change in this folder: it may have been a folder, so everything
        g = self.folder / "new.py"
        self.put(g)
        h = self.folder / "other.py"
        os.replace(g, h)
        self.assertEqual(FILES, self.kinds(g))
        self.assertEqual(FILES, self.kinds(h))

    def test_a_temporary_file_that_is_gone_again_starts_nothing(self):
        f = self.folder / "a.py"
        self.put(f)
        for n in range(3):
            tmp = self.folder / ("a.py.tmp%d" % n)
            tmp.write_text(str(n))
            os.replace(tmp, f)
            self.assertEqual(set(), self.kinds(tmp))
            self.assertEqual(set(), self.kinds(f))

    def test_a_write_after_git_changed_counts_again(self):
        f = self.folder / "kept.py"
        self.put(f)
        self.assertEqual(set(), self.put(f, "2"))
        self.assertEqual(ALL_NOTES, self.kinds(self.zone / ".git" / "index"))
        self.assertEqual(FILES, self.put(f, "3"))

    def test_what_a_document_reads_counts_every_time(self):
        for rel in ("Todo.md", "Acme/Acme.md", "Inbox/mail.eml", "Inbox/.outbox/a.json", ".example.json", ".gitignore",
                    ".obsidian/app.json"):
            for n in range(2):
                self.assertLessEqual(ALL_NOTES, self.put(self.zone / rel, str(n)), rel)
        self.put(self.zone / ".obsidian" / "workspace.json")
        self.assertEqual(set(), self.put(self.zone / ".obsidian" / "workspace.json", "2"))

    def test_a_write_through_a_note_link_counts_every_time(self):
        store = self.zone / "Acme" / "blob"
        store.write_text("x")
        note = self.zone / "Acme" / "Linked.md"
        note.symlink_to(store)
        self.rule.scan_links()
        for n in range(3):
            self.assertEqual(ALL_NOTES, self.put(store, str(n)))
        later, target = self.zone / "Acme" / "Later.md", self.zone / "Acme" / "blob2"
        target.write_text("x")
        later.symlink_to(target)
        self.kinds(later)                        # the link's own event tells the classifier where it points
        for n in range(2):
            self.assertEqual(ALL_NOTES, self.put(target, str(n)))

    def test_a_folder_renamed_removed_or_replaced_concerns_every_document(self):
        self.put(self.folder / "a.py")
        acme, birch = self.zone / "Acme", self.zone / "Birch"
        os.replace(acme, birch)
        self.assertEqual(ALL_NOTES, self.kinds(acme))
        self.assertEqual(ALL_NOTES, self.kinds(birch))
        shutil.rmtree(birch)
        self.assertEqual(ALL_NOTES, self.kinds(birch))
        outside = Path(self._tmp.name) / "outside"
        (outside / "d").mkdir(parents=True)
        birch.mkdir()
        self.kinds(birch)
        os.rename(birch, outside / "old")
        os.rename(outside / "d", birch)          # another folder under the same name
        self.assertEqual(ALL_NOTES, self.kinds(birch))


class Running(unittest.TestCase):
    """A helper in this process, its documents and its passes."""

    watch = None
    slow = 0.0

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.ws, self.home, self.jobs = lc.workspace(Path(self._tmp.name))
        self.zone = self.ws / "Zones" / "Work"
        env = {"GARRICK_JOBS_DIR": str(self.jobs), "HOME": str(self.home)}
        was = {k: os.environ.get(k) for k in env}
        os.environ.update(env)
        self.addCleanup(lambda: [os.environ.pop(k) if v is None else os.environ.__setitem__(k, v) for k, v in was.items()])
        self.docs = []
        read_end, write_end = os.pipe()

        def read():
            buf = b""
            for chunk in iter(lambda: os.read(read_end, 1 << 20), b""):
                buf += chunk
                *lines, buf = buf.split(b"\n")
                self.docs.extend(json.loads(x) for x in lines)
        threading.Thread(target=read, daemon=True).start()
        helper = self.helper = live.Helper(live.Emitter(fd=write_end), live.Clock(lc.NOW), self.watch)
        helper.read_input = lambda: None
        self.send({"type": "hello", "protocol": 1, "workspace": str(self.ws), "jobs": str(self.jobs)})
        self.send({"type": "inputs", "draws": ["menu", "tabs"]})
        runner = threading.Thread(target=helper.run, daemon=True)
        runner.start()

        def stop():
            helper.lines.put(("eof",))
            helper.events.put(("input",))
            runner.join(30)
            os.close(write_end)
        self.addCleanup(stop)
        self.wait(lambda: helper.builder is not None and len(helper.pass_starts) >= 1, "the first pass")
        real = helper.builder.build
        self.hook = None

        def build(name):
            if name == "menu":
                time.sleep(self.slow)
                if self.hook:
                    hook, self.hook = self.hook, None
                    hook()
            return real(name)
        helper.builder.build = build
        self.rest()

    def send(self, message):
        self.helper.lines.put(("line", json.dumps(message).encode()))
        self.helper.events.put(("input",))

    def wait(self, done, what, seconds=40.0):
        end = time.monotonic() + seconds
        while not done():
            self.assertLess(time.monotonic(), end, "waited for " + what)
            time.sleep(0.02)

    def rest(self, seconds=2.2):
        was = -1
        while was != len(self.helper.pass_starts):
            was = len(self.helper.pass_starts)
            time.sleep(seconds)

    def projects(self):
        menus = [d for d in self.docs if d.get("name") == "menu"]
        return [p["name"] for z in menus[-1]["body"]["zones"] for p in z["projects"]] if menus else []

    def project(self, name):
        write(self.zone / name / (name + ".md"), project_hub("Work", name, ""))

    def files_of(self, project):
        tabs = [d for d in self.docs if d.get("name") == "tabs"]
        return tabs[-1]["body"]["manage"]["cards"]["Work\t%s\t" % project][3]


class Quiet(Running):
    def test_a_program_file_written_again_and_again_starts_no_pass(self):
        f = self.zone / "Acme Review" / "Sources" / "a.py"
        f.write_text("0")
        time.sleep(2.0)
        self.rest()
        was = len(self.helper.pass_starts)
        for n in range(5):
            f.write_text(str(n))
            time.sleep(0.6)
        time.sleep(1.5)
        self.assertEqual(was, len(self.helper.pass_starts))

    def test_a_file_that_appears_and_goes_changes_the_count_the_delete_warning_shows(self):
        before = self.files_of("Acme Review")
        f = self.zone / "Acme Review" / "Sources" / "a.pdf"
        f.write_text("x")
        self.wait(lambda: self.files_of("Acme Review") == before + 1, "the file counted")
        f.unlink()
        self.wait(lambda: self.files_of("Acme Review") == before, "the file no longer counted")

    def test_a_note_written_by_a_temporary_file_and_a_rename_is_seen(self):
        tmp = self.zone / "Zulu" / "Zulu.tmp"
        write(tmp, project_hub("Work", "Zulu", ""))
        time.sleep(1.5)
        os.replace(tmp, self.zone / "Zulu" / "Zulu.md")
        self.wait(lambda: "Zulu" in self.projects(), "Zulu")

    def test_a_project_moved_and_one_removed_are_seen(self):
        self.project("Zulu")
        self.wait(lambda: "Zulu" in self.projects(), "Zulu")
        away = Path(self._tmp.name) / "away"
        os.rename(self.zone / "Zulu", away)
        self.wait(lambda: "Zulu" not in self.projects(), "Zulu gone")
        os.rename(away, self.zone / "Zulu")
        self.wait(lambda: "Zulu" in self.projects(), "Zulu back")
        shutil.rmtree(self.zone / "Zulu")
        self.wait(lambda: "Zulu" not in self.projects(), "Zulu removed")

    def test_a_note_after_a_burst_of_five_thousand_files_is_seen(self):
        build = self.zone / "Acme Review" / "Sources" / "build"
        build.mkdir()
        for n in range(5000):
            (build / ("o%d.o" % n)).write_text("")
        self.project("Zulu")
        self.wait(lambda: "Zulu" in self.projects(), "Zulu", 90)


class QuietPolled(Quiet):
    watch = "poll"


class Pause(Running):
    slow = 0.4                  # a pass of about half a second: a pause of about five

    def expensive(self):
        """One change, built: from here the pause is the one the slow pass set."""
        self.project("One")
        self.wait(lambda: "One" in self.projects(), "One")
        return self.helper.pass_starts[-1]

    def test_the_pause_grows_and_a_change_during_it_is_not_lost(self):
        first = self.expensive()
        self.project("During")
        self.wait(lambda: "During" in self.projects(), "the change made during the pause")
        self.assertGreaterEqual(self.helper.pass_starts[-1] - first, 3.5)
        self.assertLessEqual(self.helper.pass_starts[-1] - first, live.MAX_GAP + 1)

    def test_a_change_made_while_a_pass_is_building_is_not_lost(self):
        self.hook = lambda: self.project("Inside")
        self.project("One")
        self.wait(lambda: "Inside" in self.projects(), "the change made during the build")

    def test_the_apps_own_request_does_not_wait_for_the_pause(self):
        self.expensive()
        asked = time.monotonic()
        self.send({"type": "reread", "documents": ["menu"]})
        self.wait(lambda: len(self.helper.pass_starts) and self.helper.pass_starts[-1] > asked, "the reread")
        self.assertLess(self.helper.pass_starts[-1] - asked, 2.0)

    def test_a_change_after_a_quiet_time_is_read_at_once(self):
        self.expensive()
        time.sleep(live.MAX_GAP)               # the longest pause there is: on a busy machine the pass costs more, and the pause grows with it
        changed = time.monotonic()
        self.project("Later")
        self.wait(lambda: self.helper.pass_starts[-1] > changed, "the pass")
        self.assertLess(self.helper.pass_starts[-1] - changed, 1.5)


class TheBound(unittest.TestCase):
    def test_the_pause_is_ten_times_the_cost_between_one_second_and_fifteen(self):
        self.assertEqual(live.MIN_GAP, live.pause(0.0))
        self.assertEqual(5.0, live.pause(0.5))
        self.assertEqual(15.0, live.pause(60.0))
        self.assertGreater(lc.LATER, live.MAX_GAP)      # what the helper's tests wait for a second change


if __name__ == "__main__":
    unittest.main()
