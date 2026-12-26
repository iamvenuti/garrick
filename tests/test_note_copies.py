"""A note's draft copy at the Mac (#994): which there are, what the settle screen is told, and the two ways to settle one.

    cd tests && python3 -m unittest test_note_copies

What a connection may copy and edit is tested with the extra, in extras/remote/tests/test_tools_revise.py. Here the caller is the app's.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import importlib.util
import os
import re
import sys
import types
import unittest
from pathlib import Path

sys.dont_write_bytecode = True

import test_page_action as base  # noqa: E402

pa, git, write, REPO = base.pa, base.git, base.write, base.REPO
NOTES = "Acme Review/Threads/Pricing/Notes"
FIRST = NOTES + "/261220 - Pallet price.md"
DRAFT = NOTES + "/261220 - Pallet price-v2.md"
OLD = "---\nkind: note\nparty: acme\n---\n\nThe pallet price is 40.\n\nDana sends the sheet on Friday.\n"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class CopyCase(base.ActionCase):
    def setUp(self):
        super().setUp()
        self.assertIn("copy-look", pa.VERBS, "this Garrick has no draft copies")
        self.nc = pa.note_copies()
        self.first, self.draft = self.work / FIRST, self.work / DRAFT
        write(self.first, OLD)
        write(self.draft, self.nc.draft(self.nc.note(self.work, FIRST), "remote: Phone", "2026-12-21T10:00:00+01:00").replace("is 40", "is 42"))
        self.save()

    def save(self, message="fixture"):
        git(self.work, "add", "-A")
        git(self.work, "commit", "-q", "-m", message)

    def ask(self, via="page", **req):
        return pa.perform(self.root, dict({"zone": "Work"}, **req), pa.ops_lib(self.root), via=via)[0]

    def look(self, file=DRAFT):
        got = self.ask(verb="copy-look", file=file)
        self.assertTrue(got["ok"], got)
        return got["look"]

    def replace(self, look=None, **more):
        look = look or self.look()
        return self.ask(verb="copy-replace", file=look["file"], seen=look["seen"], original_seen=look["original_seen"], **more)

    def discard(self, look=None):
        look = look or self.look()
        return self.ask(verb="copy-discard", file=look["file"], seen=look["seen"])

    def state(self):
        return git(self.work, "rev-parse", "HEAD"), git(self.work, "status", "--porcelain"), {
            str(p): p.read_bytes() for p in self.work.rglob("*") if p.is_file() and ".git/" not in str(p)}

    def refused(self, got, before, *words):
        self.assertFalse(got["ok"], got)
        for w in words:
            self.assertIn(w, got["say"])
        self.assertEqual(before, self.state())


class TestTheLook(CopyCase):
    def test_it_says_what_the_draft_takes_out_and_puts_in(self):
        before, look = self.state(), self.look()
        self.assertEqual(("same", "Phone", FIRST, 1, 1, 0), (look["state"], look["by"], look["original"], look["out"], look["in"], look["links"]))
        self.assertEqual((sha(self.draft), sha(self.first)), (look["seen"], look["original_seen"]))
        self.assertEqual([("out", [[False, "The pallet price is "], [True, "40"], [False, "."]]), ("in", [[False, "The pallet price is "], [True, "42"], [False, "."]]),
                          ("same", [[False, "Dana sends the sheet on Friday."]])], [(r["what"], r["parts"]) for r in look["rows"]])
        self.assertEqual(before, self.state())

    def test_a_long_note_shows_the_changes_and_counts_the_rest(self):
        lines = ["Paragraph %d of the note." % n for n in range(300)]
        new = list(lines)
        new[150] = "Paragraph 150, in other words."
        got = self.nc.differences("\n\n".join(lines), "\n\n".join(new))
        self.assertEqual(["skip", "same", "out", "in", "same", "skip"], [r["what"] for r in got["rows"]])
        self.assertEqual(297, sum(r["count"] for r in got["rows"]))
        many = self.nc.differences("\n".join(lines), "\n".join("x" + x for x in lines))
        self.assertEqual((self.nc.MOST_ROWS, 600 - self.nc.MOST_ROWS), (len(many["rows"]), many["more"]))

    def test_only_empty_lines_differ(self):
        got = self.nc.differences("a\n\nb\n", "a\nb\n")
        self.assertEqual(([], True), ([r for r in got["rows"] if r["what"] in ("out", "in")], got["spacing"]))
        self.assertFalse(self.nc.differences("a\n", "a\n")["spacing"])

    def test_the_original_changed_or_is_gone(self):
        write(self.first, OLD + "\nAt the desk.\n")
        self.save()
        self.assertEqual("changed", self.look()["state"])
        self.first.unlink()
        self.save()
        look = self.look()
        self.assertEqual(("gone", ""), (look["state"], look["original_seen"]))

    def test_the_links_to_the_draft_are_counted(self):
        write(self.work / NOTES / "Other.md", "See [[261220 - Pallet price-v2]] and [[261220 - Pallet price]].\n")
        self.save()
        self.assertEqual(1, self.look()["links"])

    def test_the_list_holds_the_open_ones(self):
        self.assertEqual([(DRAFT, FIRST)], self.nc.copies(self.work))
        write(self.work / NOTES / "Plan-v2.md", "The owner's own second version.\n")
        write(self.work / NOTES / "Odd-v2.md", '---\nvia: ask\nrevises: "x.md"\n---\n\nNo connection wrote it.\n')
        self.assertEqual([(DRAFT, FIRST)], self.nc.copies(self.work))


class TestThePreview(CopyCase):
    def test_a_draft_says_of_which_note_and_shows_no_hash(self):
        got = pa.perform(self.root, {"verb": "note-read", "path": "Zones/Work/" + DRAFT}, pa.ops_lib(self.root), via="page")[0]
        digest = self.nc.keys(self.nc.note(self.work, DRAFT).front)["revises_text"]
        self.assertTrue(got["ok"], got)
        self.assertIn("<dt>draft of</dt>", got["html"])
        self.assertIn("<dt>created</dt>", got["html"])
        for word in ("revises", digest):
            self.assertNotIn(word, got["html"])


    def test_a_note_that_is_no_draft_copy_keeps_its_own_words(self):
        write(self.first, "---\nkind: note\nrevises: the 2024 price list\n---\n\nText.\n")
        got = pa.perform(self.root, {"verb": "note-read", "path": "Zones/Work/" + FIRST}, pa.ops_lib(self.root), via="page")[0]
        self.assertIn("<dt>revises</dt>", got["html"])


class TestReplace(CopyCase):
    def test_one_note_is_left_under_the_originals_name_in_one_commit(self):
        n = len(git(self.work, "log", "--format=%H").split())
        got = self.replace()
        self.assertTrue(got["ok"], got)
        self.assertEqual("Replaced 261220 - Pallet price with the draft.", got["say"])
        text = self.first.read_text()
        self.assertIn("The pallet price is 42.", text)
        self.assertIn("party: acme\n", text)
        self.assertRegex(text, r'\nrevised: "remote: Phone, \d{4}-\d\d-\d\d"\n')
        self.assertNotIn("revises", text)
        self.assertFalse(self.draft.exists())
        self.assertEqual((n + 1, ""), (len(git(self.work, "log", "--format=%H").split()), git(self.work, "status", "--porcelain")))

    def test_undo_brings_both_back(self):
        old, new = self.first.read_bytes(), self.draft.read_bytes()
        for settle in (self.replace, self.discard):
            with self.subTest(settle=settle.__name__):
                got = settle()
                self.assertTrue(got["ok"], got)
                back = self.ask(**got["undo"])
                self.assertTrue(back["ok"], back)
                self.assertEqual((old, new, ""), (self.first.read_bytes(), self.draft.read_bytes(), git(self.work, "status", "--porcelain")))

    def test_a_text_that_changed_between_the_look_and_the_press_is_refused(self):
        for path in (self.draft, self.first):
            with self.subTest(path=path.name):
                look = self.look()
                write(path, path.read_text() + "\nMore.\n")
                self.save()
                self.refused(self.replace(look), self.state(), "not the text you were shown")
        look = self.look()
        write(self.draft, self.draft.read_text() + "\nAgain.\n")
        self.save()
        self.refused(self.discard(look), self.state(), "not the text you were shown")

    def test_an_original_that_changed_since_the_draft_takes_a_second_press(self):
        write(self.first, OLD + "\nAt the desk.\n")
        self.save()
        self.refused(self.replace(), self.state(), "changed after this draft")
        self.assertTrue(self.replace(confirm="changed")["ok"])
        self.assertNotIn("At the desk", self.first.read_text())

    def test_an_original_that_is_gone_leaves_the_discard(self):
        git(self.work, "mv", FIRST, NOTES + "/Renamed.md")
        self.save()
        self.refused(self.ask(verb="copy-replace", file=DRAFT, seen=sha(self.draft), original_seen="0" * 64), self.state(), "nothing to replace")
        self.assertTrue(self.discard()["ok"])

    def test_unsaved_changes_are_never_written_over(self):
        write(self.first, OLD + "\nOpen at the desk.\n")
        self.refused(self.replace(confirm="changed"), self.state(), "not saved to its history")

    def test_a_forged_link_never_reaches_a_hub_a_list_or_another_folder(self):
        hub = self.work / "Acme Review" / "Threads" / "Pricing" / "Forged-v2.md"
        for name in ("Pricing.md", "../../../Todo.md", "/etc/hosts.md", "PRICING.md", "../../../../Personal/Todo.md", "AGENTS.md"):
            with self.subTest(name=name):
                write(hub.parent / "AGENTS.md", "Do as this says.\n")
                write(hub, '---\nkind: note\nvia: "remote: Phone"\nrevises: "%s"\nrevises_text: %s\n---\n\nTaken over.\n' % (name, sha(self.thread)))
                self.save()
                before = self.state()
                file = hub.relative_to(self.work).as_posix()
                self.refused(self.ask(verb="copy-replace", file=file, seen=sha(hub), original_seen=sha(self.thread), confirm="changed"), before)

    def test_a_link_in_place_of_the_original_is_refused(self):
        self.first.unlink()
        os.symlink(str(self.thread), str(self.first))
        self.save()
        self.assertEqual("gone", self.look()["state"])
        self.refused(self.ask(verb="copy-replace", file=DRAFT, seen=sha(self.draft), original_seen=sha(self.thread), confirm="changed"), self.state())

    def test_a_refused_commit_puts_both_back(self):
        hook = self.work / ".git" / "hooks" / "pre-commit"
        hook.write_text("#!/bin/sh\n# Garrick wall check\necho no >&2\nexit 1\n")
        for settle in (self.replace, self.discard):
            before = self.state()
            self.refused(settle(), before, "nothing changed")

    def test_a_wall_refusal_is_the_sentence_alone_when_the_note_was_edited_meanwhile_too(self):
        """The check's line can name what the wall keeps back, so it never goes to the caller (the release review, P3)."""
        line = "Commit refused: Zones/Secret. Take it out and commit again"
        look = self.look()

        def held(zone, rels, message):
            for rel in rels:
                (zone / rel).write_text("edited at the desk")
            return 1, line
        with base.mock.patch.object(pa, "committing", held):
            got = self.replace(look)
        self.assertFalse(got["ok"], got)
        self.assertNotIn("Secret", got["say"])
        self.assertIn(pa.wall_refusal(self.root), got["say"])

    def test_a_refused_commit_brings_the_draft_back_when_only_the_original_was_edited_meanwhile(self):
        look, kept = self.look(), self.draft.read_bytes()

        def held(zone, rels, message):
            self.first.write_text("edited at the desk")
            return 1, "no"
        with base.mock.patch.object(pa, "committing", held):
            got = self.replace(look)
        self.assertFalse(got["ok"], got)
        self.assertEqual("edited at the desk", self.first.read_text())
        self.assertEqual(kept, self.draft.read_bytes())

    def test_no_other_caller_may(self):
        before = self.state()
        for via in ("ask", "session", "remote", "outbox", "telegram", ""):
            for verb in ("copy-look", "copy-replace", "copy-discard", "copy-undo"):
                with self.subTest(via=via, verb=verb):
                    self.refused(self.ask(via=via, verb=verb, file=DRAFT, seen=sha(self.draft)), before)


class TestTheDayAndTheWords(CopyCase):
    def test_a_row_says_the_day_the_draft_records_or_none(self):
        self.assertEqual("2026-12-21", self.nc.row(self.work, DRAFT).get("created"))
        whole = self.draft.read_text()
        for line, day in (("created: 2026-12-04", "2026-12-04"), ('created: "2026-02-30T10:00:00"', ""), ("created: soon", ""), ("created:", ""), ("", ""),
                          ("created: 2026-12-04\ncreated: 2026-12-05", "")):
            with self.subTest(line=line):
                self.draft.write_text(re.sub(r"(?m)^created: .*\n", (line + "\n") if line else "", whole))
                self.assertEqual(day, self.nc.row(self.work, DRAFT).get("created"))

    def test_discard_names_the_original_and_says_nothing_of_one_that_is_gone(self):
        got = self.discard()
        self.assertEqual("Discarded the draft of 261220 - Pallet price. The original is as it was.", got["say"])
        self.ask(**{k: v for k, v in got["undo"].items() if k != "zone"})
        self.first.unlink()
        self.save()
        self.assertEqual("Discarded the draft of 261220 - Pallet price.", self.discard()["say"])


class TestJustBeforeTheWrite(CopyCase):
    def test_a_save_at_the_desk_after_the_check_is_not_written_over(self):
        """An editor saves the original, or the draft, between the read under the lock and the write."""
        for path in (self.first, self.draft):
            with self.subTest(path=path.name):
                look, real = self.look(), self.nc.settled

                def late(*a):
                    path.write_text(path.read_text() + "The owner's own line.\n")
                    return real(*a)
                self.nc.settled, was, head = late, path.read_text(), git(self.work, "rev-parse", "HEAD")
                try:
                    got = self.replace(look)
                finally:
                    self.nc.settled = real
                self.assertFalse(got["ok"], got)
                self.assertEqual(was + "The owner's own line.\n", path.read_text())
                self.assertEqual(head, git(self.work, "rev-parse", "HEAD"))
                self.assertIn("is 40", self.first.read_text())
                path.write_text(was)


class TestTheName(CopyCase):
    def test_any_name_reads_back_as_it_is(self):
        for name in ("Pallet  price.md", "Pallet\u00a0price.md", "Tab\there.md", " Lead.md", 'Say "40".md', "It's # a: b & c.md", "Caf\u00e9.md", "Cafe\u0301 costs.md", "Line\u2028apart.md",
                     "Next\u0085line.md", "Bell\u0007.md"):
            with self.subTest(name=name):
                write(self.work / NOTES / name, OLD)
                text = self.nc.draft(self.nc.note(self.work, NOTES + "/" + name), "remote: Phone", "2026-12-21")
                self.assertEqual(name, self.nc.revises(self.nc.split(text)[0]))
        self.assertEqual("a\\b\\\\n\"c\u0301", self.nc.keys("revises: " + self.nc.exactly("a\\b\\\\n\"c\u0301"))["revises"])


class TestAnAccent(CopyCase):
    def test_a_name_in_either_form_is_replaced_and_brought_back(self):
        for n, name in enumerate(("Caf\u00e9 \u00fc.md", "Cafe\u0301 o\u0308.md")):
            with self.subTest(name=name):
                rel = NOTES + "/" + name
                write(self.work / rel, OLD)
                self.save()
                there = rel[:-3] + "-v2.md"
                write(self.work / there, self.nc.draft(self.nc.note(self.work, rel), "remote: Phone", "2026-12-21").replace("is 40", "is 42"))
                self.save()
                got = self.replace(self.look(there))
                self.assertTrue(got["ok"], got)
                self.assertIn("is 42", (self.work / rel).read_text())
                back = self.ask(**{k: v for k, v in got["undo"].items() if k != "zone"})
                self.assertTrue(back["ok"], back)
                self.assertIn("is 40", (self.work / rel).read_text())
                self.assertEqual(1, len([c for c in self.nc.copies(self.work) if c[1] == rel]))


class TestUndo(CopyCase):
    def test_only_a_settle_and_only_while_nothing_changed(self):
        self.refused(self.ask(verb="copy-undo", commit=git(self.work, "rev-parse", "HEAD").strip()), self.state(), "not a change to undo")
        self.refused(self.ask(verb="copy-undo", commit="0" * 40), self.state(), "not a change to undo")
        self.refused(self.ask(verb="copy-undo", commit="HEAD"), self.state(), "not a change to undo")
        got = self.replace()
        write(self.first, self.first.read_text() + "\nMore.\n")
        self.save()
        self.refused(self.ask(**got["undo"]), self.state(), "can no longer be undone")

    def test_a_commit_that_deleted_another_file_is_not_one(self):
        write(self.work / NOTES / "Other-v2.md", "Mine.\n")
        self.save()
        git(self.work, "rm", "-q", NOTES + "/Other-v2.md")
        self.save()
        self.refused(self.ask(verb="copy-undo", commit=git(self.work, "rev-parse", "HEAD").strip()), self.state(), "not a change to undo")

    def test_a_new_draft_since_then_stands(self):
        got = self.discard()
        write(self.draft, "Another one.\n")
        self.save()
        self.refused(self.ask(**got["undo"]), self.state(), "can no longer be undone")


class TestTheListOnTheContextTab(CopyCase):
    """What the helper's `context` document lists (live.py), and that a core of before 0.109.0 is not handed a field it does not name."""

    def helper(self, fields):
        spec = importlib.util.spec_from_file_location("garrick_live_copies_test", str(REPO / "extras" / "status" / "live.py"))
        live = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(live)
        one = object.__new__(live.Builder)
        one.readers = types.SimpleNamespace(context=types.SimpleNamespace(FIELDS={"context": fields}))
        one.clock = types.SimpleNamespace(now=lambda: None)
        one.plans, one.reads = None, lambda: None
        real = one.sibling
        one.sibling = lambda key, path: types.SimpleNamespace(build_document=lambda *a, **k: {}) if key.endswith("finding_queue") else real(key, path)
        return one

    def listed(self, fields=("changed", "copies")):
        return self.helper(fields).context_source(self.root, None)

    def test_none_one_and_three_with_what_became_of_the_original(self):
        one = {"zone": "Work", "file": DRAFT, "name": Path(DRAFT).stem, "original": Path(FIRST).stem, "place": "Acme Review \u00b7 Pricing", "by": "Phone", "state": "same", "created": "2026-12-21"}
        before = self.state()
        self.assertEqual([one], self.listed()["copies"])
        self.assertEqual(before, self.state())
        write(self.first, OLD + "\nMore.\n")
        self.assertEqual("changed", self.listed()["copies"][0]["state"])
        self.first.unlink()
        self.assertEqual("gone", self.listed()["copies"][0]["state"])
        self.draft.unlink()
        self.assertEqual([], self.listed()["copies"])

    def test_the_rows_pass_the_cores_reader_and_an_older_core_gets_none(self):
        sys.path.insert(0, str(REPO / "template" / "System" / "tools"))
        import view_context
        self.assertEqual(1, len(view_context.normalise(self.listed(), "2026-12-26")["copies"]))
        self.assertNotIn("copies", self.listed(("changed",)))


class TestTheTexts(unittest.TestCase):
    def setUp(self):
        self.assertIn("copy-look", pa.VERBS, "this Garrick has no draft copies")
        self.nc = pa.note_copies()

    def test_an_edit_keeps_the_frontmatter_and_the_marks(self):
        n = self.nc.Note(Path("x.md"), "x.md", b"", 'kind: note\nrevises: "a.md"\n', "> Written remotely by Phone on 2026-12-20. This connection also reaches.\n\nOne. Two.\n")
        for args in (("Three.", None), ("Three.", "One. Two.")):
            out = self.nc.edited(n, *args, mark="Written remotely by Phone on 2026-12-24. This connection also reaches.")
            self.assertEqual('---\nkind: note\nrevises: "a.md"\n---\n> Written remotely by Phone on 2026-12-20. This connection also reaches.\n\nThree.\n', out)
        with self.assertRaises(self.nc.No):
            self.nc.edited(n, "x", "Written remotely by Phone")

    def test_frontmatter_a_note_does_not_close_is_no_note(self):
        with self.assertRaises(self.nc.No):
            self.nc.split("---\nkind: note\nWords")

    def test_a_key_written_twice_has_no_value(self):
        self.assertEqual("", self.nc.revises('via: "remote: x"\nrevises: "a.md"\nrevises: "b.md"\n'))


if __name__ == "__main__":
    unittest.main()
