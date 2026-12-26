"""A note's draft copy at the Mac (#994): which there are, what the settle screen is told, and the two ways to settle one.

    cd tests && python3 -m unittest test_note_copies

What a connection may copy and edit is tested with the extra, in extras/remote/tests/test_tools_revise.py. Here the caller is the app's.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import importlib.util
import os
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

    def test_no_other_caller_may(self):
        before = self.state()
        for via in ("ask", "session", "remote", "outbox", "telegram", ""):
            for verb in ("copy-look", "copy-replace", "copy-discard", "copy-undo"):
                with self.subTest(via=via, verb=verb):
                    self.refused(self.ask(via=via, verb=verb, file=DRAFT, seen=sha(self.draft)), before)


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
        one = {"zone": "Work", "file": DRAFT, "name": Path(DRAFT).stem, "original": Path(FIRST).stem, "place": "Acme Review \u00b7 Pricing", "by": "Phone", "state": "same"}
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
