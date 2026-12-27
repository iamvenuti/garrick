"""`note-copy` and `note-edit` (#994): what a connection may copy and change, and what it may not.

Against the workspace's real page_action.py and a real git repository with the commit hook, as test_tools_saves.py. The refusals come first: what
the file is, whose it is, which text it is, and what a connection learns of a zone it does not read.
"""

from __future__ import annotations

import json
import os
import re
import sys
import unittest
import unittest.mock
from pathlib import Path

sys.dont_write_bytecode = True

from test_tools_saves import SavesCase  # noqa: E402
from test_tools_writes import TH, git  # noqa: E402
from tools import common, reads, run_op, writes  # noqa: E402

try:
    from tools import made, revise
except ImportError:
    made = revise = None                            # v0.108.0 has neither

NOTES = "Acme Review/Threads/Pricing/Notes"
WORDS = "The pallet price is 40.\n\nDana sends the QUILLMARK sheet on Friday.\n"


class ReviseCase(SavesCase):
    def setUp(self):
        super().setUp()
        self.assertIsNotNone(revise, "this Garrick has no note-copy and no note-edit")
        self.note = self.put(NOTES + "/261220 - Pallet price.md", "---\nkind: note\nvia: ask\ncreated: 2026-12-20\nparty: acme\n---\n\n" + WORDS)

    def put(self, rel, text, zone="Work", commit=True):
        path = self.root / "Zones" / zone / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        if commit:
            git(self.root / "Zones" / zone, "add", "-A", "-f", "--", rel)
            git(self.root / "Zones" / zone, "commit", "-q", "--no-verify", "-m", "fixture " + path.name)
        return path

    def id_of(self, path, session=None):
        """An id for a file, handed out as Ask's read server hands one out. A file it would never list gets one too: the checks must hold without it."""
        path = path if isinstance(path, Path) else self.work / path
        rel = path.relative_to(self.root).as_posix()
        zone = rel.split("/")[1]
        r = reads.Reads(session or self.s)
        given = r.hand(zone, rel)
        if given:
            return given
        folder = r.folder(zone)
        file = folder / "out.json"
        data = json.loads(file.read_text()) if file.is_file() else {"nonce": "abcd", "handed": {}, "count": 0}
        data["count"] += 1
        rid = "r%d-%s" % (data["count"], data["nonce"])
        data["handed"][rid] = {"path": rel, "title": path.stem, "date": "", "imported": "", "rid": "", "scope": "", "kind": "threads", "zone": zone, "raw": "", "owner": "", "zones": [zone]}
        file.write_text(json.dumps(data))
        return "%s~%s" % (reads.zone_tag(zone), rid)

    def copy(self, path=None, **more):
        return self.saved([{"verb": "note-copy", "note": self.id_of(path or self.note)}], **more)

    def edit(self, note, text, passage=None, text_id=None, **more):
        change = {"verb": "note-edit", "note": note, "text": text, "text_id": text_id or self.call("read", id=note).get("text_id") or "0" * 64}
        if passage is not None:
            change["passage"] = passage
        return self.saved([change], **more)

    def refused(self, got, *words):
        self.assertFalse(got.get("saved"), got)
        self.assertNotEqual("running", got.get("state"), got)
        for w in words:
            self.assertIn(w, got["say"], got)
        return got

    def nothing(self, before):
        self.assertEqual(before, self.tree())
        self.assertEqual("", git(self.work, "status", "--porcelain").strip())

    def added(self, text="Dana confirmed the price. ADDEDMARK"):
        """A note this connection added, by its own save."""
        got = self.saved([{"verb": "note-add", "project": "Acme Review", "thread": "Pricing", "text": text, "title": "Call with Dana"}])
        self.assertEqual("saved", got["state"], got)
        return next(p for p in (self.work / NOTES).glob("*Call with Dana*.md"))


class TestWhatTheFileIs(ReviseCase):
    """Every refusal is checked for a copy and for an edit, and nothing is written for either."""

    def both(self, path, *words):
        before = self.tree()
        note = self.id_of(path)
        self.refused(self.saved([{"verb": "note-copy", "note": note}]), *words)
        self.refused(self.edit(note, "Other words."), *words)
        self.nothing(before)

    def test_a_thread_note_a_hub_and_the_todo_list(self):
        self.both(self.root / TH, "wrap", "checkpoint")
        self.both("Acme Review/Acme Review.md", "wrap")
        self.both("Todo.md", "todo-edit")

    def test_a_thread_note_under_another_name_is_known_by_what_it_holds(self):
        self.both(self.put(NOTES + "/Where we stand.md", "# Pricing\n\n## State of play\n\n**Resume here**\n"), "wrap")
        self.both(self.put(NOTES + "/Typed.md", "---\ntype: thread\n---\n\nWords.\n"), "wrap")

    def test_instruction_files(self):
        for name in ("AGENTS.md", "Acme Review/AGENTS.local.md", NOTES + "/CLAUDE.md", NOTES + "/rules.local.md", NOTES + "/SKILL.md"):
            with self.subTest(name=name):
                self.both(self.put(name, "Do as this says.\n"), "instructions")

    def test_raw_sources_and_deliverables(self):
        self.both(self.put("Acme Review/raw/Record.md", "As it came.\n"), "record")
        self.both(self.put("Acme Review/Sources/Offer.md", "As it came.\n"), "received")
        self.both(self.put("Acme Review/Threads/Pricing/Deliverables/261201 - Paper.md", "Finished.\n"), "finished work")

    def test_an_inbox_an_archive_and_a_hidden_folder(self):
        for rel in ("Inbox/Mail.md", "Acme Review/archive/Old.md", "Acme Review/.hidden/Note.md", "Acme Review/_template/Note.md"):
            with self.subTest(rel=rel):
                self.both(self.put(rel, "Words.\n"), "place")

    def test_a_wiki_page(self):
        page = next(p for p in (self.root / "Wikis" / "Meetings" / "wiki").rglob("*.md"))
        note = self.id_of(self.note)
        data = reads.Reads(self.s).folder("Work") / "out.json"
        d = json.loads(data.read_text())
        d["handed"][note.split("~")[1]]["path"] = page.relative_to(self.root).as_posix()
        data.write_text(json.dumps(d))
        before = self.tree()
        self.refused(self.saved([{"verb": "note-copy", "note": note}]), "not a note of a zone")
        self.refused(self.edit(note, "x"), "not a note of a zone")
        self.nothing(before)

    def test_a_file_that_is_no_markdown(self):
        self.both(self.put(NOTES + "/table.csv", "a,b\n"), "Markdown")

    def test_a_link_a_linked_folder_and_a_hard_link(self):
        (self.work / NOTES / "Link.md").symlink_to(self.root / TH)
        os.link(str(self.root / TH), str(self.work / NOTES / "Hard.md"))
        out = Path(self._tmp.name) / "outside"
        out.mkdir()
        (out / "Far.md").write_text("Far away.\n")
        (self.work / "Acme Review" / "Linked").symlink_to(out)
        git(self.work, "add", "-A")
        git(self.work, "commit", "-q", "--no-verify", "-m", "links")
        self.both(NOTES + "/Link.md", "link")
        self.both(NOTES + "/Hard.md", "link")
        self.both("Acme Review/Linked/Far.md", "link")

    def test_another_spelling_of_the_path(self):
        for rel in (NOTES + "/261220 - PALLET PRICE.md", "acme review/Threads/Pricing/Notes/261220 - Pallet price.md", "./" + NOTES + "/261220 - Pallet price.md",
                    NOTES + "/../Notes/261220 - Pallet price.md", "Acme Review/Threads/Pricing/PRICING.md", "TODO.md"):
            with self.subTest(rel=rel):
                note = self.id_of(self.note)
                file = reads.Reads(self.s).folder("Work") / "out.json"
                d = json.loads(file.read_text())
                d["handed"][note.split("~")[1]]["path"] = "Zones/Work/" + rel
                file.write_text(json.dumps(d))
                before = self.tree()
                self.refused(self.saved([{"verb": "note-copy", "note": note}]))
                self.refused(self.edit(note, "x", text_id="0" * 64))
                self.nothing(before)

    def test_a_note_with_unsaved_changes_or_never_saved(self):
        note = self.id_of(self.note)
        self.note.write_text(self.note.read_text() + "At the desk.\n")
        new = self.put(NOTES + "/Fresh.md", "Fresh.\n", commit=False)
        head = git(self.work, "rev-parse", "HEAD")
        for path in (note, self.id_of(new)):
            self.refused(self.saved([{"verb": "note-copy", "note": path}]), "not saved to its history")
        self.assertEqual(head, git(self.work, "rev-parse", "HEAD"))
        self.assertEqual([], list((self.work / NOTES).glob("*-v2.md")))

    def test_a_path_is_never_taken(self):
        for change in ({"verb": "note-copy", "note": NOTES + "/261220 - Pallet price.md"}, {"verb": "note-copy", "file": "x.md"},
                       {"verb": "note-copy", "note": self.id_of(self.note), "text": "x"}):
            with self.subTest(change=change):
                before = self.tree()
                self.refused(self.saved([change]))
                self.nothing(before)


class TestAZoneItCannotRead(ReviseCase):
    def test_an_id_of_another_zone_is_answered_as_one_never_given(self):
        far = self.put("Birch File/Notes/261220 - Secret.md", "BIRCHMARK\n", zone="Personal", commit=False)
        wide = self.session(readable=("Work", "Personal"), writable=("Work", "Personal"))
        far_id = self.id_of(far, wide)
        self.id_of(self.note)
        made_up = far_id.split("~")[0] + "~r99-ffff"
        before = self.tree()
        said = set()
        for x in (far_id, made_up, "0" * 12 + "~r1-abcd", "nothing"):
            for verb, more in (("note-copy", {}), ("note-edit", {"text": "x", "text_id": "0" * 64})):
                got = self.call("save", zone="Work", changes=[{"verb": verb, "note": x, **more}])
                got.pop("handle", None)
                said.add(json.dumps(got, sort_keys=True))
        self.assertEqual(1, len(said), said)
        self.assertIn(common.NOT_GIVEN, said.pop())
        self.nothing(before)

    def test_a_connection_that_writes_and_does_not_read_copies_nothing(self):
        note = self.id_of(self.note)
        self.s = self.session(readable=("Knowledge",), writable=("Work",))
        self.handle = self.call("places")["handle"]
        before = self.tree()
        got = self.call("save", zone="Work", changes=[{"verb": "note-copy", "note": note}])
        self.refused(got, common.NOT_GIVEN)
        got = self.call("save", zone="Work", changes=[{"verb": "note-edit", "note": note, "text": "x", "text_id": "0" * 64}])
        self.refused(got, common.NOT_GIVEN)
        self.nothing(before)

    def test_a_connection_that_reads_and_does_not_write_gets_no_text_id_and_saves_nothing(self):
        self.s = self.session(readable=("Work",), writable=("Personal",))
        self.handle = self.call("places")["handle"]
        note = self.id_of(self.note)
        self.assertNotIn("text_id", self.call("read", id=note))
        got = self.call("save", zone="Work", changes=[{"verb": "note-copy", "note": note}])
        self.assertEqual(common.NEW_REACH, got["error"])

    def test_a_note_of_another_zone_it_reads_is_not_copied_across(self):
        self.s = self.session(readable=("Work", "Personal"), writable=("Work",))
        self.handle = self.call("places")["handle"]
        far = self.put("Birch File/Notes/261220 - Secret.md", "BIRCHMARK\n", zone="Personal", commit=False)
        before = self.tree()
        self.refused(self.copy(far), "another zone")
        self.nothing(before)


class TestACopy(ReviseCase):
    def test_it_makes_a_draft_beside_the_note_and_leaves_the_note_alone(self):
        before, commits = self.note.read_bytes(), self.commits()
        got = self.copy()
        self.assertEqual("saved", got["state"], got)
        copy = self.note.with_name("261220 - Pallet price-v2.md")
        text = copy.read_text()
        self.assertEqual(before, self.note.read_bytes())
        self.assertEqual(commits + 1, self.commits())
        self.assertIn('revises: "261220 - Pallet price.md"\n', text)
        self.assertIn('via: "remote: Test phone"\n', text)
        self.assertIn("party: acme\n", text)
        self.assertEqual(1, text.count("\ncreated:"))
        self.assertTrue(text.endswith("---\n\n" + WORDS), text)
        self.assertEqual("", git(self.work, "status", "--porcelain").strip())
        read = self.call("read", id=got["receipts"][0]["note"])
        self.assertIn("QUILLMARK", read["text"])
        self.assertRegex(read["text_id"], r"^[0-9a-f]{64}$")

    def test_the_same_save_twice_is_one_copy(self):
        change = [{"verb": "note-copy", "note": self.id_of(self.note)}]
        first = self.saved(change, operation_id="copy-one-0001")
        again = self.call("save", zone="Work", changes=change, operation_id="copy-one-0001")
        self.assertEqual(first["receipts"], self.as_first(again)["receipts"])
        self.assertEqual(1, len(list((self.work / NOTES).glob("*-v*.md"))))

    def test_one_open_copy_a_note(self):
        got = self.copy()
        before = self.tree()
        again = self.refused(self.copy(), "261220 - Pallet price-v2", "This connection made it")
        self.assertIn("QUILLMARK", self.call("read", id=again["note"])["text"])
        self.s = self.session(readable=("Work",), writable=("Work",), grant_id="grant-two", name="Tablet")
        self.handle = self.call("places")["handle"]
        self.refused(self.copy(), "261220 - Pallet price-v2", "no record that this connection made it")
        self.nothing(before)
        self.assertTrue(got["saved"])

    def test_a_copy_of_a_copy_is_refused(self):
        self.copy()
        before = self.tree()
        self.refused(self.copy(self.note.with_name("261220 - Pallet price-v2.md")), "draft already")
        self.nothing(before)

    def test_a_name_that_is_taken_is_not_written_over(self):
        self.put(NOTES + "/261220 - Pallet Price-V2.md", "Mine.\n")
        self.assertTrue(self.copy()["saved"])
        self.assertEqual("Mine.\n", (self.work / NOTES / "261220 - Pallet Price-V2.md").read_text())
        self.assertTrue((self.work / NOTES / "261220 - Pallet price-v3.md").is_file())

    def test_a_note_as_long_as_one_may_be_is_copied_and_written_whole_and_a_longer_one_is_not(self):
        long = self.put(NOTES + "/Long.md", "word " * 3999 + "end.\n")
        got = self.copy(long)
        self.assertTrue(got["saved"], got)
        self.assertTrue(self.edit(got["receipts"][0]["note"], "text " * 3999)["saved"])
        before = self.tree()
        self.refused(self.copy(self.put(NOTES + "/Longer.md", "word " * 4001)), "too long")
        self.assertNotEqual(before, self.tree())
        self.assertFalse((self.work / NOTES / "Longer-v2.md").exists())

    def test_prepare_does_not_take_them(self):
        note = self.id_of(self.note)
        for verb in ("note-copy", "note-edit"):
            self.assertEqual("use_save", self.call("prepare", verb=verb, zone="Work")["error"])
        self.assertTrue(note)


class TestNames(ReviseCase):
    """A draft names its original exactly, whatever the name holds (review M1)."""
    NAMES = ("Pallet  price.md", "Pallet\u00a0price.md", "Tab\there.md", " Lead.md", 'Say "40".md', "It's 40: a #1 & more.md", "Caf\u00e9 price.md", "Cafe\u0301 costs.md")

    def test_each_reads_back_is_edited_and_has_one_open_draft(self):
        self.put(NOTES + "/Pallet price.md", "Another note, with one space.\n")
        for name in self.NAMES:
            with self.subTest(name=name):
                path = self.put(NOTES + "/" + name, "The price is 40.\n")
                self.assertIn(name, os.listdir(str(path.parent)))
                got = self.copy(path)
                self.assertTrue(got["saved"], got)
                draft = path.with_name(name[:-3] + "-v2.md")
                self.assertEqual([(draft.name, name)], [c for c in self.of_disk().copies_in(path.parent) if c[1] == name])
                before = self.tree()
                again = self.refused(self.copy(path), "open draft already", "This connection made it")
                self.nothing(before)
                self.assertIn("A newer draft", self.call("read", id=self.id_of(path))["text"])
                self.assertIn("This is a draft that revises", self.call("read", id=again["note"])["text"])
                self.assertTrue(self.edit(got["receipts"][0]["note"], "The price is 42.")["saved"])
                self.assertEqual("same", self.of_disk().row(self.work, draft.relative_to(self.work).as_posix())["state"])

    def test_a_backslash_or_a_new_line_gets_no_draft(self):
        for name in ("Back\\slash.md", "Two\nlines.md"):
            with self.subTest(name=name):
                note = self.id_of(self.put(NOTES + "/" + name, "Words.\n"))
                before = self.tree()
                self.refused(self.saved([{"verb": "note-copy", "note": note}]), "place")
                self.nothing(before)

    def of_disk(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("nc_of_disk", str(self.root / "System" / "status" / "note_copies.py"))
        mod = importlib.util.module_from_spec(spec)
        sys.modules["nc_of_disk"] = mod
        spec.loader.exec_module(mod)
        return mod

    def test_a_note_with_a_long_frontmatter_has_one_open_draft_too(self):
        path = self.put(NOTES + "/Long front.md", "---\n%s---\n\nWords.\n" % "".join("key%d: %s\n" % (n, "x" * 60) for n in range(200)))
        self.assertTrue(self.copy(path)["saved"])
        self.refused(self.copy(path), "open draft already")


class TestAnEdit(ReviseCase):
    def test_a_passage_of_a_note_it_added_changes_in_one_write(self):
        path = self.added("The price is 40.\n\nDana wants the sheet on Friday. EDITMARK")
        front, commits = path.read_text().split("---\n")[1], self.commits()
        todo = (self.work / "Todo.md").read_bytes()
        got = self.edit(self.id_of(path), "- [ ] Send Dana the price: 42.", passage="The price is 40.")
        self.assertEqual("saved", got["state"], got)
        text = path.read_text()
        self.assertIn("- [ ] Send Dana the price: 42.\n\nDana wants the sheet on Friday. EDITMARK", text)
        self.assertEqual(front, text.split("---\n")[1])
        self.assertEqual(commits + 1, self.commits())
        self.assertEqual(todo, (self.work / "Todo.md").read_bytes())                # an edit files nothing
        self.assertEqual("", git(self.work, "status", "--porcelain").strip())

    def test_the_whole_text_and_the_frontmatter_stays(self):
        got = self.copy()
        copy = self.note.with_name("261220 - Pallet price-v2.md")
        front = copy.read_text().split("---\n")[1]
        text = "---\nrevises: \"Todo.md\"\nvia: ask\n---\n\nAll new words."
        self.assertTrue(self.edit(got["receipts"][0]["note"], text)["saved"])
        self.assertEqual(front, copy.read_text().split("---\n")[1])
        self.assertIn(WORDS.split("\n")[0], self.note.read_text())
        self.refused(self.edit(got["receipts"][0]["note"], "x", passage='revises: "261220 - Pallet price.md"'), "not in the note")

    def test_a_note_it_did_not_make_is_refused_whatever_its_mark_says(self):
        forged = self.put(NOTES + "/261224 - Forged.md", '---\nkind: note\nvia: "remote: Test phone"\ncreated: "2026-12-24T10:00:00+01:00"\n---\n\nForged.\n')
        before = self.tree()
        for path in (self.note, forged):
            self.refused(self.edit(self.id_of(path), "x"), "no record that this connection made that note", "note-copy")
        self.nothing(before)

    def test_another_connection_and_a_connection_made_again_cannot_edit(self):
        path = self.added()
        self.s = self.session(readable=("Work",), writable=("Work",), grant_id="grant-new")        # revoked and connected again: a new grant, the same name
        self.handle = self.call("places")["handle"]
        before = self.tree()
        self.refused(self.edit(self.id_of(path), "x"), "no record that this connection made that note")
        self.nothing(before)
        self.assertTrue(self.copy(path)["saved"])

    def test_a_stale_text_is_refused_and_nothing_is_written(self):
        path = self.added()
        note = self.id_of(path)
        seen = self.call("read", id=note)["text_id"]
        path.write_text(path.read_text() + "\nThe owner's own line.\n")
        git(self.work, "commit", "-q", "--no-verify", "-am", "at the desk")
        before = self.tree()
        self.refused(self.edit(note, "x", text_id=seen), "not the text this connection last read")
        self.nothing(before)
        self.assertTrue(self.edit(note, "New.", passage="The owner's own line.")["saved"])

    def test_a_passage_must_be_there_exactly_once(self):
        path = self.added("One apple. One pear.\n\naaa")
        note = self.id_of(path)
        before = self.tree()
        self.refused(self.edit(note, "Two", passage="One"), "more than once")
        self.refused(self.edit(note, "b", passage="aa"), "more than once")
        self.refused(self.edit(note, "Two", passage="plum"), "not in the note")
        self.nothing(before)

    def test_a_passage_is_found_as_read_shows_it(self):
        path = self.added("Cafe\u0301 costs \u00bd more\u2026 and a\u00a0space.")
        note = self.id_of(path)
        shown = self.call("read", id=note)["text"].splitlines()[-1]
        self.assertTrue(self.edit(note, "Tea costs less.", passage=shown)["saved"])
        self.assertIn("\nTea costs less.", path.read_text())

    def test_two_edits_of_one_note_in_one_save_are_refused_at_the_check(self):
        path = self.added("One apple. A pear.")
        a, b = self.id_of(path), self.id_of(path)
        seen = self.call("read", id=a)["text_id"]
        before = self.tree()
        got = self.saved([{"verb": "note-edit", "note": n, "text_id": seen, "passage": p, "text": "x"} for n, p in ((a, "One apple."), (b, "A pear."))])
        self.refused(got, "same note as change 1")
        self.nothing(before)

    def test_the_same_save_twice_is_one_edit(self):
        path = self.added("The price is 40.")
        note = self.id_of(path)
        change = [{"verb": "note-edit", "note": note, "text_id": self.call("read", id=note)["text_id"], "passage": "40", "text": "40 and 40"}]
        self.assertTrue(self.saved(change, operation_id="edit-one-0001")["saved"])
        commits = self.commits()
        self.assertTrue(self.call("save", zone="Work", changes=change, operation_id="edit-one-0001")["repeated"])
        self.assertEqual(commits, self.commits())
        self.assertIn("The price is 40 and 40.", path.read_text())

    def test_it_is_not_made_into_a_thread_note_or_into_nothing(self):
        path = self.added()
        note = self.id_of(path)
        before = self.tree()
        self.refused(self.edit(note, "# X\n\n## State of play\n\nGo.\n"), "State of play")
        self.refused(self.edit(note, "x " * 10001), "longer than")
        self.nothing(before)

    def test_a_connection_that_reaches_a_walled_zone_says_so_in_what_it_changes(self):
        path = self.added()
        self.s.marks, self.s.walls = (("Personal", "m"),), frozenset(("Personal",))
        note = self.id_of(path)
        for words in ("First.", "> Written remotely by Nobody on 2026-01-01.\n\nSecond."):
            self.assertTrue(self.edit(note, words)["saved"])
        text = path.read_text()
        self.assertEqual(1, text.count("> Written remotely by"), text)
        self.assertIn("reaches a walled zone", text)
        self.assertNotIn("Nobody", text)


class TestTheRecord(ReviseCase):
    def store(self):
        return made.file_of(self.remote, common.short("grant-one"))

    def test_it_is_private_and_holds_what_the_history_says(self):
        path = self.added()
        self.assertEqual(0o600, self.store().stat().st_mode & 0o777)
        row = json.loads(self.store().read_text())["notes"][-1]
        self.assertEqual(("Work", path.relative_to(self.work).as_posix(), git(self.work, "rev-parse", "HEAD").strip()), (row["zone"], row["file"], row["commit"]))

    def cannot(self, path):
        before = self.tree()
        self.refused(self.edit(self.id_of(path), "x"), "no record that this connection made that note")
        self.nothing(before)
        got = self.copy(path)
        self.assertTrue(got["saved"], got)

    def test_a_commit_with_no_record(self):
        with unittest.mock.patch.dict(os.environ, {}):
            path = self.added()
        self.store().unlink()                               # the service stopped between the commit and the entry
        self.cannot(path)

    def test_a_record_with_no_commit(self):
        path = self.added()
        d = json.loads(self.store().read_text())
        d["notes"][-1]["commit"] = "0" * 40
        self.store().write_text(json.dumps(d))
        self.cannot(path)

    def test_a_note_that_moved_and_one_that_came_back(self):
        path = self.added()
        new = path.with_name("Renamed.md")
        git(self.work, "mv", str(path), str(new))
        git(self.work, "commit", "-q", "--no-verify", "-m", "renamed")
        self.cannot(new)
        git(self.work, "mv", str(new), str(path))
        git(self.work, "commit", "-q", "--no-verify", "-m", "back")
        self.cannot(path)

    def test_a_new_file_at_an_old_path(self):
        path = self.added()
        text = path.read_text()
        git(self.work, "rm", "-q", str(path))
        git(self.work, "commit", "-q", "--no-verify", "-m", "gone")
        self.put(path.relative_to(self.work).as_posix(), text)               # the very same words, by another hand
        self.cannot(path)

    def test_a_new_file_in_place_of_the_old_one_in_one_commit(self):
        path = self.added()
        self.put(path.relative_to(self.work).as_posix(), '---\nkind: note\nvia: "remote: Test phone"\ncreated: "2026-12-01"\n---\n\nMine.\n')
        self.cannot(path)

    def test_a_store_that_is_broken_open_or_a_link(self):
        path = self.added()
        whole = self.store().read_text()
        note = self.id_of(path)
        before = self.tree()
        for how in ("broken", "open", "link", "list"):
            with self.subTest(how=how):
                self.store().unlink()
                self.store().write_text({"broken": whole[:40], "list": "[]"}.get(how, whole))
                self.store().chmod(0o644 if how == "open" else 0o600)
                if how == "link":
                    other = self.store().with_name("other")
                    self.store().rename(other)
                    self.store().symlink_to(other)
                self.refused(self.edit(note, "x"), "no record that this connection made that note")
        self.nothing(before)


class TestTheDesk(ReviseCase):
    """What page_action.py asks again, with no help from the extra."""

    def ask(self, req, via="remote"):
        import subprocess
        done = subprocess.run([run_op.python(), str(self.root / "System" / "status" / "page_action.py"), "--workspace", str(self.root), "--via", via],
                              input=json.dumps(req), capture_output=True, text=True, env=dict(os.environ, GARRICK_JOBS_DIR=str(self._tmp.name) + "/jobs"))
        return json.loads(done.stdout)

    def test_the_verbs_of_the_settle_screen_are_refused_to_every_other_caller(self):
        self.copy()
        file = NOTES + "/261220 - Pallet price-v2.md"
        before = self.tree()
        for via in ("remote", "ask", "session", "page"):                          # `page` too: this process is not Garrick.app
            for verb in ("copy-look", "copy-replace", "copy-discard", "copy-undo"):
                with self.subTest(via=via, verb=verb):
                    got = self.ask({"verb": verb, "zone": "Work", **({"commit": git(self.work, "rev-parse", "HEAD").strip()} if verb == "copy-undo" else {"file": file})}, via)
                    self.assertFalse(got["ok"], got)
                    self.assertIn("Mac" if via == "remote" else "page's own button", got["say"])
        self.nothing(before)

    def test_the_connection_is_told_so_too(self):
        for verb in ("copy-look", "copy-replace", "copy-discard", "copy-undo"):
            self.assertEqual("not_available", self.call("prepare", verb=verb, zone="Work")["error"])
            self.assertEqual("not_available", self.call("save", zone="Work", changes=[{"verb": verb}])["error"])

    def test_a_copy_and_an_edit_are_refused_to_ask_a_session_and_the_page(self):
        for via in ("ask", "session", "page"):
            for verb in ("note-copy", "note-edit"):
                got = self.ask({"verb": verb, "zone": "Work", "file": self.note.relative_to(self.work).as_posix()}, via)
                self.assertFalse(got["ok"], got)
        self.assertFalse(self.note.with_name("261220 - Pallet price-v2.md").exists())

    def test_a_program_of_the_owner_that_says_remote_is_believed_and_the_record_is_the_extras_check(self):
        """page_action.py holds the text, the commit and the mark, and cannot see the record: the enforced page says so. A connection never gets this far."""
        import hashlib
        path = self.put(NOTES + "/Forged.md", '---\nkind: note\nvia: "remote: Test phone"\ncreated: "2026-12-20"\n---\n\nWords.\n')
        req = {"verb": "note-edit", "zone": "Work", "file": path.relative_to(self.work).as_posix(), "text": "Other words.", "seen": hashlib.sha256(path.read_bytes()).hexdigest(),
               "made": git(self.work, "rev-parse", "HEAD").strip()}
        self.refused(self.edit(self.id_of(path), "Other words."), "no record")
        self.assertTrue(self.ask(req)["ok"])

    def test_it_refuses_an_edit_whose_proof_does_not_hold(self):
        path = self.added()
        rel, head = path.relative_to(self.work).as_posix(), git(self.work, "rev-parse", "HEAD").strip()
        import hashlib
        seen = hashlib.sha256(path.read_bytes()).hexdigest()
        before = self.tree()
        for req in ({"seen": seen, "made": "0" * 40}, {"seen": "0" * 64, "made": head}):
            got = self.ask({"verb": "note-edit", "zone": "Work", "file": rel, "text": "x", **req})
            self.assertFalse(got["ok"], got)
        self.nothing(before)


class TestWhatTheRefusalsSay(ReviseCase):
    def test_the_id_of_an_open_draft_is_a_field_and_never_in_the_sentence(self):
        made_ = self.copy()["receipts"][0]["note"]
        got = self.copy()
        self.assertNotIn("~", got["say"])
        self.assertNotIn(" id ", got["say"])
        self.assertEqual(self.call("read", id=made_)["text"].split("\n", 1)[1], self.call("read", id=got["note"])["text"].split("\n", 1)[1])
        two = self.saved([{"verb": "todo-add", "text": "Call Dana"}, {"verb": "note-copy", "note": self.id_of(self.note)}])
        self.assertIn("note", two)
        self.assertNotIn("~", two["say"])

    def test_a_draft_with_no_record_is_for_the_owner_to_settle(self):
        draft = self.copy()["receipts"][0]["note"]
        made.file_of(self.remote, common.short("grant-one")).unlink()
        before = self.tree()
        for got in (self.edit(draft, "x"), self.copy(), self.saved([{"verb": "note-copy", "note": draft}])):
            self.refused(got, "The owner settles it at the Mac, on the Context tab")
            self.assertNotIn("note-copy makes", got["say"])
        self.nothing(before)

    def test_a_raw_record_is_called_one_only_to_a_connection_that_may_read_it(self):
        r = reads.Reads(self.s)
        self.id_of(self.note)
        file = r.folder("Work") / "out.json"
        data = json.loads(file.read_text())
        data["handed"]["r77-" + data["nonce"]] = {"path": "Wikis/Meetings/raw/2026/x.md", "title": "x", "date": "", "imported": "", "rid": "", "scope": "", "kind": "meetings", "zone": "Work",
                                                  "raw": "always", "owner": "Wikis/Meetings/wiki/x.md", "zones": ["Work"]}
        file.write_text(json.dumps(data))
        note = "%s~r77-%s" % (reads.zone_tag("Work"), data["nonce"])
        for text, bad, words in (("[r77-%s] 2026-12-01 x\nWords" % data["nonce"], False, "That is a record, kept as it came. Add a note"),
                                 (common.NOT_GIVEN, False, common.NOT_GIVEN), ("That did not work.", True, common.NOT_GIVEN), ("Nothing was found.", False, common.NOT_GIVEN)):
            with self.subTest(text=text), unittest.mock.patch.object(reads.Reads, "conv_call", lambda *a, _r=(text, bad): _r):
                for verb in ({"verb": "note-copy"}, {"verb": "note-edit", "text": "x", "text_id": "0" * 64}):
                    self.refused(self.saved([dict(verb, note=note)]), words)
        self.refused(self.saved([{"verb": "note-copy", "note": note}]), common.NOT_GIVEN)       # Ask's own server does not read it out, so it is not named

    def test_a_raw_record_that_search_gave(self):
        page = next(p for p in sorted((self.root / "Wikis" / "Meetings" / "wiki").rglob("*.md")) if re.search(r"(?m)^zone: Work$", p.read_text()))
        page.write_text(page.read_text().replace("---\n\n", "raw: raw/261201-wombat-call.txt\n---\n\n", 1))
        (self.root / "Wikis" / "Meetings" / "raw").mkdir(exist_ok=True)
        (self.root / "Wikis" / "Meetings" / "raw" / "261201-wombat-call.txt").write_text("Dana: the wombatraw numbers.\n")
        found = self.call("search", words="wombatraw")["text"]
        note = re.search(r"(?m)^\[([^\]]+)\].*from the raw record", found)
        self.assertTrue(note, found)
        self.assertIn("wombatraw", self.call("read", id=note.group(1))["text"])
        self.refused(self.saved([{"verb": "note-copy", "note": note.group(1)}]), "That is a record, kept as it came. Add a note")


class TestSearchAndRead(ReviseCase):
    def test_both_say_the_link_and_other_answers_stay(self):
        note = self.id_of(self.note)
        first = self.call("read", id=note)["text"]
        self.assertNotIn("draft", first)
        got = self.copy()
        there = self.call("read", id=note)["text"]
        self.assertIn('A newer draft of this note exists: "261220 - Pallet price-v2".', there)
        self.assertEqual(first, "\n".join(x for x in there.split("\n") if "A newer draft of" not in x))
        self.assertIn('This is a draft that revises "261220 - Pallet price".', self.call("read", id=got["receipts"][0]["note"])["text"])
        found = self.call("search", words="QUILLMARK")["text"]
        self.assertIn("A newer draft of this note exists", found)
        self.assertIn("This is a draft that revises", found)

    def test_a_forged_link_out_of_the_folder_is_not_said(self):
        for n, name in enumerate(("../../../../Todo.md", "/etc/x.md", "Todo.txt", "")):
            path = self.put(NOTES + "/Forged %d-v2.md" % n, '---\nvia: "remote: x"\nrevises: "%s"\n---\n\nWords.\n' % name)
            self.assertNotIn("revises", self.call("read", id=self.id_of(path))["text"])


if __name__ == "__main__":
    unittest.main()
