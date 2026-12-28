"""A project or a thread named in other capitals, or with its accents written the other way (#1029).

    <runtime python> -m unittest test_true_names        (from extras/remote/tests)

One folder that matches is used by its own name: in the path, the commit, the record and the answer. Two are a question that names both. None is
refused as before. After each refusal `git status` is what it was, with what the owner had staged still staged. The real service tools over a real
git repository; invented names only.
"""
from __future__ import annotations

import os
import shutil
import sys
import unittest
import unittest.mock
import uuid
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_save_file as saving  # noqa: E402
from fixtures import project_hub, thread_note, write  # noqa: E402
from remote_fixture import REPO  # noqa: E402
from test_several_zones import git  # noqa: E402

NFC, NFD = "Caf\u00e9 Birch", "Cafe\u0301 Birch"


class Named(saving.Way):
    def setUp(self):
        super().setUp()
        write(self.work / "Mine.md", "The owner's own words.\n")
        git(self.work, "add", "Mine.md")                         # staged by the owner, and nobody else's to commit or to unstage
        self.was = self.status()
        self.assertIn("A  Mine.md", self.was)

    def status(self):
        return git(self.work, "status", "--porcelain", "--untracked-files=all")

    def save(self, **change):
        return self.end(self.call(self.srv, "save", {"zone": "Work", "changes": [change], "operation_id": uuid.uuid4().hex}, self.h))

    def end(self, out):
        return self.finished(self.srv, out["operation_id"], self.h) if out.get("state") == "running" else out

    def changed(self):
        return [p for p in git(self.work, "-c", "core.quotepath=false", "log", "-1", "--format=", "--name-only").splitlines() if p]

    def saved(self, out):
        self.assertTrue(out.get("saved"), out)
        self.assertEqual(self.was, self.status(), "the owner's own staged file is not as it was")
        self.assertNotIn("acme review", str(out))
        self.assertNotIn("/pricing", str(out))
        return out

    def refused(self, out, *says):
        self.assertFalse(out.get("saved"), out)
        words = str(out.get("say") or out.get("text"))
        for say in says:
            self.assertIn(say, words)
        self.assertNotIn("pathspec", words)
        self.assertEqual(self.before, self.head(), "a commit was made")
        self.assertEqual(self.was, self.status(), "something was left in the zone")

    def twins(self, folder, *names):
        """Folders of these names. On a disk that takes them for one, the listing says that all are there."""
        for name in names:
            (folder / name).mkdir(parents=True, exist_ok=True)
        if set(names) <= set(os.listdir(str(folder))):
            return
        try:
            from tools import true_name
        except ImportError:                                     # a Garrick before #1029
            return
        real = true_name.folders
        held = unittest.mock.patch.object(true_name, "folders", lambda f: sorted(set(real(f)) | set(names)) if Path(f) == folder else real(f))
        held.start()
        self.addCleanup(held.stop)


class OneMatches(Named):
    def test_a_note(self):
        out = self.saved(self.save(verb="note-add", project="acme review", thread="pricing", title="What Dana said", text="Dana said yes."))
        self.assertIn("Acme Review/Pricing", out["say"])
        self.assertTrue(self.changed()[0].startswith("Acme Review/Threads/Pricing/Notes/"), self.changed())
        self.assertIn("Acme Review", git(self.work, "log", "-1", "--format=%s"))
        self.assertIn("Acme Review/Pricing", self.call(self.srv, "status", {}, self.h)["text"])

    def test_a_note_with_an_action_links_the_thread_by_its_name(self):
        self.saved(self.save(verb="note-add", project="ACME REVIEW", thread="PRICING", title="Call", text="Dana said yes.\n\n- [ ] Call Dana about pallets"))
        self.assertIn("[[Pricing]]", git(self.work, "show", "HEAD:Todo.md"))

    def test_a_todo_for_a_thread(self):
        self.saved(self.save(verb="todo-add", text="Count the pallets", target="acme review/pricing"))
        self.assertIn("[[Pricing]]: Count the pallets", git(self.work, "show", "HEAD:Todo.md"))

    def test_a_park_a_wake_and_a_checkpoint(self):
        self.saved(self.save(verb="park", project="acme review", thread="pricing"))
        self.assertEqual("Acme Review/Threads/Pricing/Pricing.md", self.changed()[0])
        self.saved(self.save(verb="wake", project="acme review", thread="pricing"))
        out = self.save(verb="checkpoint", project="acme review", thread="pricing", items=[{"kind": "decided", "said": "Dana said yes", "by": "user"}])
        self.assertTrue(out.get("saved"), out)
        self.assertIn('M "Acme Review/Threads/Pricing/Pricing.md"', self.status())

    def test_a_note_open_at_the_desk_is_seen(self):
        note = self.work / "Acme Review" / "Threads" / "Pricing" / "Pricing.md"
        note.write_text(note.read_text() + "\nHalf a sentence\n")
        self.was = self.status()
        self.refused(self.save(verb="park", project="acme review", thread="pricing"), "not saved to its history yet")

    def run_it(self, verb, **fields):
        made = self.call(self.srv, "prepare", dict(fields, verb=verb, zone="Work"), self.h)
        self.assertEqual("prepared", made.get("state"), made)
        more = {"confirmation": made["confirmation"]} if "confirmation" in made else {}
        return made, self.end(self.call(self.srv, "execute", dict(more, operation_id=made["operation_id"]), self.h))

    def test_a_new_thread_a_rename_and_a_move(self):
        shutil.copytree(str(REPO / "template" / "System" / "templates"), str(self.root / "System" / "templates"), dirs_exist_ok=True)
        write(self.work / "Second" / "Second.md", project_hub("Work", "Second", "", ["One"]))
        write(self.work / "Second" / "Threads" / "One" / "One.md", thread_note("Second", "One", "", "x"))
        git(self.work, "add", "Second")
        git(self.work, "commit", "-q", "-m", "second")                      # with the owner's file: a rename takes a zone with nothing staged
        self.was = self.status()
        made, out = self.run_it("new-thread", project="acme review", name="Terms")
        self.saved(out)
        self.assertIn("Acme Review/Threads/Terms/Terms.md", self.changed())
        made, out = self.run_it("rename", project="acme review", thread="terms", to="Wording")
        self.assertIn("Rename the thread Terms to Wording in Work, Acme Review", made["say"])
        self.saved(out)
        made, out = self.run_it("move", project="acme review", thread="wording", to="second")
        self.assertIn("Move the thread Wording from Acme Review to Second", made["say"])
        self.saved(out)
        self.assertTrue((self.work / "Second" / "Threads" / "Wording" / "Wording.md").is_file())

    def test_a_wrap(self):
        rows = {k: "None" for k in ("Live artifact", "Rebuild with", "Next action", "Keep in mind", "Waiting on", "Deadline")}
        made, out = self.run_it("wrap", project="acme review", thread="pricing", message="Acme Review: wrapped",
                                resume={"stands": "Dana said yes.", "rows": rows}, entry="Dana said yes.")
        self.assertIn("Work, Acme Review / Pricing", made["say"])
        self.assertNotIn("pathspec", out["say"])

    def test_a_file_and_an_upload_link(self):
        out = self.saved(self.end(self.give(place="work/acme review/pricing")))
        self.assertEqual(["Acme Review/Threads/Pricing/Quote.xlsx"], self.changed())
        saving.file_links.LINKS.start("https://home.example.test", lambda: True)
        self.addCleanup(saving.file_links.LINKS.start, "", lambda: False)
        made = self.call(self.srv, "upload_link", {"place": "acme review/PRICING"}, self.h)
        self.assertEqual(("Work/Acme Review/Pricing", "Acme Review / Pricing"), (made.get("place"), made.get("folder")), made)

    def test_the_two_forms_of_an_accent(self):
        for there, sent in ((NFD, NFC), (NFC, NFD)):
            with self.subTest(there=ascii(there)):
                name = there.replace("Birch", "Birch %d" % len(there))
                asked = sent.replace("Birch", "birch %d" % len(there))
                write(self.work / name / (name + ".md"), project_hub("Work", name, "", ["One"]))
                write(self.work / name / "Threads" / "One" / "One.md", thread_note(name, "One", "", "x"))
                git(self.work, "add", name)
                git(self.work, "commit", "-q", "-m", "accent", "--", name)
                self.was = self.status()
                self.saved(self.save(verb="note-add", project=asked, thread="one", title="Said", text="Dana said yes."))
                self.saved(self.save(verb="park", project=asked, thread="one"))
                self.saved(self.end(self.give(place="Work/%s/one" % asked)))


class TwoMatch(Named):
    def test_two_are_a_question_that_names_both(self):
        self.twins(self.work, "Acme Review", "ACME Review")
        self.was = self.status()
        for change in ({"verb": "note-add", "thread": "Pricing", "text": "Dana said yes."}, {"verb": "park", "thread": "Pricing"},
                       {"verb": "checkpoint", "thread": "Pricing", "items": [{"kind": "decided", "said": "x", "by": "user"}]}):
            with self.subTest(change["verb"]):
                self.refused(self.save(project="acme review", **change), "More than one project has that name: ACME Review or Acme Review.")
        self.refused(self.save(verb="todo-add", text="Count", target="acme review/Pricing"), "ACME Review or Acme Review")
        self.refused(self.call(self.srv, "prepare", {"verb": "new-thread", "zone": "Work", "project": "acme review", "name": "Terms"}, self.h), "ACME Review or Acme Review")
        self.refused(self.call(self.srv, "prepare", {"verb": "check-name", "zone": "Work", "kind": "move", "project": "Acme Review", "thread": "Pricing",
                                                     "to": "acme review"}, self.h), "ACME Review or Acme Review")

    def test_two_threads(self):
        self.twins(self.work / "Acme Review" / "Threads", "Pricing", "PRICING")
        self.was = self.status()
        self.refused(self.save(verb="note-add", project="acme review", thread="pricing", text="Dana said yes."), "More than one thread has that name: PRICING or Pricing.")

    def test_the_letters_as_they_are_name_one(self):
        self.twins(self.work, "Acme Review", "ACME Review")
        self.was = self.status()
        self.saved(self.save(verb="note-add", project="Acme Review", thread="Pricing", text="Dana said yes."))


class NoneMatches(Named):
    def test_none_is_refused_as_before(self):
        self.refused(self.save(verb="note-add", project="acme reviews", thread="pricing", text="Dana said yes."), "cme reviews, pricing has no note of its own")
        self.refused(self.save(verb="park", project="Acme  Review", thread="Pricing"))
        self.refused(self.save(verb="todo-add", text="Count", target="nowhere"), "o project called 'nowhere' in Work")
        self.refused(self.give(place="Work/Nowhere"), "No such place")


class NothingStaysStaged(Named):
    def test_a_folder_that_history_knows_by_other_capitals(self):
        os.rename(str(self.work / "Acme Review"), str(self.work / "away"))
        os.rename(str(self.work / "away"), str(self.work / "ACME review"))
        if git(self.work, "config", "--default", "false", "core.ignorecase").strip() != "true":
            self.skipTest("this disk tells capitals apart, so git knows the folder's new name")
        self.assertEqual(self.was, self.status())
        notes = self.work / "ACME review" / "Threads" / "Pricing" / "Notes"
        self.assertFalse(notes.exists())
        note = dict(verb="note-add", project="acme review", thread="pricing", text="Dana said yes.")
        self.refused(self.save(**note), "other capitals")
        self.assertFalse(os.path.lexists(str(notes)), "an empty folder was left")
        self.refused(self.end(self.give(place="Work/acme review/pricing")), "Nothing was saved: the zone's history has that folder under a name with other capitals. Commit the folder's new name at the Mac, then try again.")
        notes.mkdir()
        self.refused(self.save(**note), "other capitals")
        self.assertTrue(notes.is_dir(), "the owner's own folder is gone")

    def test_a_folder_that_somebody_put_something_in_meanwhile_stays(self):
        way = self.work / "Acme Review" / "Threads" / "Pricing" / "Notes"
        shutil.rmtree(str(way), ignore_errors=True)
        saving.stand_in_hook(self.work, "touch '%s/mine.txt'\nexit 1\n" % way)
        self.assertFalse(self.save(verb="note-add", project="Acme Review", thread="Pricing", text="Dana said yes.").get("saved"))
        self.assertEqual(["mine.txt"], os.listdir(str(way)))

    def test_a_project_that_is_a_link(self):
        os.symlink("Acme Review", str(self.work / "Linked Twin"))
        self.was = self.status()
        for name in ("linked twin", "Linked Twin"):
            with self.subTest(name):
                out = self.save(verb="note-add", project=name, thread="pricing", text="Through a link.")
                self.assertNotIn("fatal", str(out))
                self.assertNotIn("symbolic", str(out))
                self.refused(out, "is a link to another folder")
        self.assertFalse(os.path.lexists(str(self.work / "Acme Review" / "Threads" / "Pricing" / "Notes")))

    def test_a_list_that_takes_no_action(self):
        todo = self.work / "Todo.md"
        todo.write_text("# Work\n\n## Done\n")
        git(self.work, "commit", "-q", "-m", "no inbox", "--", "Todo.md")
        self.before, self.was = self.head(), self.status()
        self.refused(self.save(verb="note-add", project="Acme Review", thread="Pricing", text="Yes.\n\n- [ ] Call Dana"), "no Inbox section")
        self.assertFalse(os.path.lexists(str(self.work / "Acme Review" / "Threads" / "Pricing" / "Notes")), "an empty folder was left")


if __name__ == "__main__":
    unittest.main()
