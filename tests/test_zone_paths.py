"""A path into another zone, in a Resume here block or a checkpoint (#340), and what only looks like one (#945).

    cd tests && python3 -m unittest test_zone_paths

A path on a remote drive (`share:Shared Projects/...`), and a folder whose name only ends as a zone's does, are not that
zone's. Each such form stands beside its twin: a form close to it that may be a real path into the zone, and is still an
error. In doubt, the path is reported. Every workspace is built in a temporary folder; invented names only.
"""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.dont_write_bytecode = True

import fixtures  # noqa: E402  (puts the tools folder on sys.path)
from fixtures import checkpoint, write  # noqa: E402

import check  # noqa: E402

DECK = "260315 - Acme - Review.pptx"


class Case(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name).resolve() / "Workspace"
        fixtures.build_workspace(self.root)
        self.zones = self.root / "Zones"
        self.project = self.zones / "Work" / "Acme Review"
        self.note = self.project / "Threads" / "Pricing" / "Pricing.md"

    def zone(self, name):
        (self.zones / name / ".git").mkdir(parents=True)
        return self.zones / name

    def crossings(self, sentence):
        write(self.note, fixtures.thread_note("Acme Review", "Pricing", "acme").replace("Drafting.", sentence))
        return self.errors()

    def errors(self):
        return [f.message for f in check.run_checks(self.root) if f.check == "links" and f.severity == "error"
                and f.path.endswith("Pricing.md")]

    def refused(self, *forms):
        for form in forms:
            with self.subTest(refused=form):
                found = self.crossings("Waiting on %s." % form)
                self.assertTrue(found, form)
                self.assertIn("a path in another zone", found[0])

    def clear(self, *forms):
        for form in forms:
            with self.subTest(clear=form):
                self.assertEqual([], self.crossings("Waiting on %s." % form))


class TestAPathIntoAnotherZone(Case):
    """The cases of #340."""

    def setUp(self):
        super().setUp()
        write(self.zones / "Personal" / "Notes" / "home.md", "# Home\n")
        write(self.zones / "Work" / "Notes" / "plan.md", "# Plan\n")

    def one(self, *forms):
        for form in forms:
            with self.subTest(form=form):
                self.assertEqual(1, len(self.crossings("Waiting on %s." % form)), form)

    def test_however_it_is_written(self):
        self.one("`../../Personal/Notes/home.md`", "`../../../Personal/Notes/home.md`", "`Zones/Personal/Notes/home.md`",
                 "`Personal/Notes/home.md`", "`../../Personal/Notes/not-made-yet.md`")

    def test_in_any_case_with_a_suffix_and_with_or_without_backticks(self):
        self.one("`../../personal/Notes/home.md`", "`../../PERSONAL/Notes/home.md`", "`Zones/personal/Notes/home.md`",
                 "`Zones/Personal/Notes`", "`../../Personal/Notes`", "`Zones/Personal/Notes/home.md:3`",
                 "`Zones/Personal/Notes/home.md#h`", "[h](../../Personal/Notes/home.md)",
                 "[h](<../../Personal/Notes/home.md>)", "[[Personal/Notes/home]]", "<../../Personal/Notes/home.md>",
                 "../../Personal/Notes/home.md", "see Zones/Personal/Notes/home.md in text",
                 "`..\\..\\Personal\\Notes\\home.md`", "[h](%2E%2E/%2E%2E/Personal/Notes/home.md)",
                 "```\n../../Personal/Notes/home.md\n```")

    def test_through_a_symbolic_link(self):
        os.symlink(str(self.zones / "Personal"), str(self.project / "away"))
        self.one("`away/Notes/home.md`")

    def test_a_zone_named_with_a_space_or_an_apostrophe(self):
        for zone in ("Side Work", "Jo's Stuff"):
            write(self.zone(zone) / "Notes" / "home.md", "# Home\n")
            escaped = zone.replace(" ", "%20").replace("'", "%27")
            self.one("`../../%s/Notes/home.md`" % zone, "`Zones/%s/Notes/home.md`" % zone, "Zones/%s/Notes/home.md" % zone,
                     "`../../%s`" % zone, "[[%s/Notes/home]]" % zone, "[h](<../../%s/Notes/home.md>)" % zone,
                     "[h](../../%s/Notes/home.md)" % escaped, "`Zones/%s/Notes/home.md`" % zone.lower(),
                     "`../../%s/Notes/home.md`" % zone.replace(" ", "  "))

    def test_a_folder_of_that_name_in_the_project_is_that_folder(self):
        write(self.zone("Side Work") / "Notes" / "home.md", "# Home\n")
        write(self.project / "Side Work" / "Notes" / "plan.md", "# Plan\n")
        write(self.project / "Personal" / "Notes" / "plan.md", "# Plan\n")
        self.clear("`Side Work/Notes/plan.md` and Side Work/Notes/plan.md",
                   "`Personal/Notes/plan.md`, [p](Personal/Notes/plan.md) and Personal/Notes/plan.md")

    def test_a_path_in_the_notes_own_zone_is_not(self):
        self.clear("`../../Work/Notes/plan.md` and `Deliverables/260301 - Pricing memo.md`")

    def test_a_bare_word_in_prose_is_a_path_only_when_it_is_there(self):
        self.clear("a personal/life balance and Personal/Notes/not-made-yet", "the personal/life balance")
        self.one("the text in Personal/Notes for it")

    def test_a_marked_path_is_one_whether_it_is_there_or_not(self):
        self.one("`Personal/Nothing/x.md`", "`personal/life`", "[h](personal/life)", "[[personal/life]]",
                 "Personal/Nothing/x.md", "Personal%2Flife", "`Personal%2Flife`")

    def test_in_a_checkpoint(self):
        text = fixtures.thread_note("Acme Review", "Pricing", "acme")
        items = fixtures.CHECKPOINT_ITEMS + (("made", "`../../Personal/Notes/home.md`, saved 14:20", "m2"),)
        write(self.note, checkpoint(text, items=items))
        self.assertEqual(1, len(self.errors()))
        self.assertIn("its checkpoint names", self.errors()[0])


class TestWhatOnlyLooksLikeOne(Case):
    """#945, with a zone called Projects that holds one project, Acme, and one note in it."""

    def setUp(self):
        super().setUp()
        self.projects = self.zone("Projects")
        write(self.projects / "Acme" / "note.md", "# Note\n")

    def test_a_path_after_a_remote_prefix(self):
        self.clear("`team-share:Shared Projects/Acme/%s`" % DECK, "`team-share:shared projects/Birch/%s`" % DECK,
                   "`team-share:Projects/Birch/%s`" % DECK, "`team-share:Decks/Shared Projects/Acme/%s`" % DECK,
                   "`git@host.example:Projects/birch.git`")

    def test_its_twins_are_refused(self):
        self.refused("`Projects/Acme/%s`" % DECK, "`Projects/Birch/%s`" % DECK, "`../../../Projects/Acme/new.md`",
                     "`team-share/x:Projects/Birch/new.md`",         # a `/` before the colon
                     "`team-share: Projects/Birch/new.md`",         # a label and a space
                     "`C:Projects/Birch/new.md`", "`file:Projects/Birch/new.md`", "`14:Projects/Birch/new.md`",
                     "`plan.md:Projects/Birch/new.md`",             # what a search prints
                     "`team-share:../Projects/Birch/new.md`",
                     "`team-share:Projects/Birch/../Acme/new.md`", "`team-share:Shared Projects/../Projects/Birch/new.md`")

    def test_a_label_before_a_real_path(self):
        self.refused("Master:Projects/Acme/note.md", "`Master:Projects/Acme/note.md`", "`Master:Projects/Acme/note.md:3`",
                     "`Master:Projects/Acme/new.md`",               # the project is there, the file is not yet
                     "`see:Projects/Acme`", "`Master:Projects/`", "`Master:Projects/ for all of it`",
                     "`TODO:see Projects/Acme/new.md`",
                     "TODO:see Projects/Birch/new.md", "master:Projects/Birch/new.md")

    def test_a_zones_name_that_ends_a_longer_folder_name(self):
        self.clear("`Shared Projects/Birch/%s`" % DECK, "`Archive/Shared Projects/Birch/%s`" % DECK,
                   "`../../Shared Projects/Birch/%s`" % DECK, "`/Volumes/Shared Projects/Birch/%s`" % DECK, "`Shared Projects/`",
                   "`2026 Projects/Birch/plan.md`", "[[Shared Projects/Birch/plan]]", "[p](<Shared Projects/Birch/plan.md>)")

    def test_with_no_remote_prefix_a_project_of_the_zone_is_enough(self):
        """The word may be a verb, or the end of another path: the file need not be there yet."""
        self.refused("`Review Projects/Acme/new.md`", "`Update Projects/Acme/Deliverables/plan-v2.md`",
                     "`Drafts/Memo Projects/Acme/new.md`", "`Shared Projects/Acme/%s`" % DECK)

    def test_in_prose_the_word_before_is_only_a_word(self):
        self.refused("see Projects/Acme/note.md", "See Projects/Acme/new.md", "See Projects/Birch/new.md",
                     "the Archive/Shared Projects/Acme/new.md", "team-share:Shared Projects/Birch/new.md")

    def test_a_command_or_a_sentence_in_backticks(self):
        self.refused("`see Projects/Acme/new.md`", "`See Projects/Acme/new.md`", "`Open Projects/Birch/new.md`",
                     "`cp Projects/Birch/new.md .`", "`mv Drafts/Memo Projects/Birch/new.md`",
                     "`Drafts/memo.md Projects/Birch/new.md`", "`Memo.md, Projects/Birch/new.md`",
                     "`Drafts/ Projects/Birch/new.md`", "`Rebuild with Projects/Birch/build.md`")

    def test_prose_between_angle_brackets(self):
        self.refused("sizes <2 Review Projects/Birch/new.md then -> send", "<Shared Projects/Birch/new.md>")

    def test_a_name_too_long_for_the_disk_does_not_stop_the_check(self):
        long = "`team-share:Shared Projects/Acme/%s.pptx`" % ("x" * 300)
        found = self.crossings("On %s, from `../../../Personal/Notes/home.md`." % long)
        self.assertEqual(2, len(found), found)
        self.assertTrue(all("a path in another zone" in f for f in found), found)
        self.assertTrue(any("Projects/Acme/xxx" in f for f in found) and any("Personal/Notes/home.md" in f for f in found), found)

    def test_a_path_that_is_there_in_the_zone(self):
        self.refused("`team-share:Shared Projects/Acme/note.md`", "`team-share:Projects/Acme/note.md`",
                     "`Shared Projects/Acme/note.md`", "`Archive/Shared Projects/Acme/note.md`",
                     "`Old Projects/Acme/note.md for it`", "`Old Projects/Acme/note.md#terms`",
                     "`Old Projects/Acme`",
                     "[[Shared Projects/Acme/note.md]]")

    def test_a_real_path_later_in_the_line(self):
        share = "`team-share:Shared Projects/Acme/%s`" % DECK
        self.refused(share + " and `Projects/Acme/new.md`", share + " and Projects/Acme/note.md",
                     share + " and `../../../Personal/new.md`", share[:-1] + " ../../../Personal/new.md`",
                     share[:-1] + " Projects/Birch/new.md`", share[:-1] + " and Zones/Projects/Birch/new.md`")
        # The other path is the one named.
        self.assertEqual(1, len(self.crossings("On %s, from `Projects/Birch/new.md`." % share)))
        self.assertIn("`Projects/Birch/new.md`", self.errors()[0])

    def test_a_link_that_leads_into_the_zone(self):
        os.symlink(str(self.projects), str(self.project / "Shared Projects"))
        os.symlink(str(self.projects), str(self.project / "away"))
        self.refused("`Shared Projects/Birch/new.md`", "`Master:Shared Projects/Birch/new.md`",
                     "`team-share:Old Projects/Birch/x.md away/new.md`")

    def test_a_line_that_is_rewritten_to_be_read(self):
        self.refused("`team-share:Shared%20Projects/Birch/new.md`", "`team-share:Shared Projects\\Birch\\new.md`",
                     "`team-share:Shared \u200bProjects/Birch/new.md`", "`Shared Projects/Birch/re\u0301sume\u0301.md`")

    def reader(self):
        """`other_zone_paths()` itself on one line of the note, for a table too long to check note by note."""
        ws = check.discover(self.root)
        bases, local = check.path_bases(ws, self.project, self.note), check.local_base_count(self.project, self.note)
        return lambda line: check.other_zone_paths(ws, self.note, bases, [line], local)

    def test_a_remote_path_on_a_line_with_an_escaped_bar(self):
        share = "`team-share:Shared Projects/Acme/%s`" % DECK
        self.clear("| [[Pricing\\|the note]] | %s |" % share, "| %s | [[Pricing\\|the note]] |" % share,
                   "%s \\| `git@host.example:Projects/birch.git` \\| [[Pricing\\|a]] and [[Pricing\\|b]]" % share,
                   "| a\\|b | [deck](<team-share:Shared Projects/Birch/new.md>) | `c\\|d` |")

    def test_its_twins_with_an_escaped_bar_are_refused(self):
        """A real path on the same row, before and after the remote one, is the one path that is named."""
        share, row = "`team-share:Shared Projects/Birch/new.md`", "| %s | [[Pricing\\|the note]] | %s |"
        read = self.reader()
        for real in ("`Projects/Acme/note.md`", "`../../../Projects/Acme/note.md`", "Projects/Acme/note.md", "[[Projects/Acme/note\\|n]]",
                     "[[n\\|Projects/Acme/note]]", "[n](<../../../Projects/Acme/note.md>)", "`Projects\\|/x`", "[[Pricing\\|p]]Projects/Acme/note.md"):
            for line in (row % (share, real), row % (real, share), share + " " + real + "\\|", real + "\\|" + share):
                found = read(line)
                self.assertTrue(found, line)
                self.assertFalse([f for f in found if "Birch" in f], line)
        self.refused(row % (share, "`Projects/Birch/real.md`"), row % ("[[Projects/Acme/note\\|n]]", share))

    def test_any_other_backslash_keeps_every_path(self):
        share = "`team-share:Shared Projects/Birch/new.md`"
        read = self.reader()
        for other in ("\\\\|", "\\\\\\|", "\\", "\\` \\|", "\\* \\|", "``x`` \\|", "` \\|", "\\|\u200b", "%20 \\|", "re\u0301sume\u0301 \\|", "x\\y \\|"):
            for line in ("%s %s" % (share, other), "%s %s" % (other, share), other + share):
                self.assertTrue(read(line), line)
        for marked in ("`team-share:Shared Projects\\|/Birch/new.md`", "[[team-share:Shared Projects/Birch/new.md\\|deck]]",
                       "`team-share:Shared Projects/Birch\\|new.md`", "`team-share:Shared Projects\\Birch\\new.md` \\|",
                       "`\\|team-share:Shared Projects/Birch/new.md`",
                       "`Shared Projects/Birch/new.md` \\|", "team-share:Shared Projects/Birch/new.md \\|",     # no prefix, no marks
                       "`Master:Projects/Acme/new.md` \\|", "`team-share:../Projects/Birch/new.md` \\|"):
            self.assertTrue(read(marked), marked)

    def test_a_bar_after_a_closing_mark_keeps_every_path(self):
        """A line like this keeps every path in it, as before."""
        share, read = "`team-share:Shared Projects/Birch/new.md`", self.reader()
        for mark in (".", ",", ":", "!", "?", "...", ":12"):
            for line in ("| %s | the deck%s\\|x |" % (share, mark), "| the deck%s\\|x | %s |" % (mark, share)):
                self.assertTrue(read(line), line)
        self.assertEqual([], read("| %s | the deck\\|x. |" % share))

    def test_a_remote_path_that_starts_with_a_folder_of_the_note(self):
        """Beside an escaped bar it is kept, as before: the prefix may be the start of that folder's name."""
        share, read = "`team-share:Shared Projects/Birch/new.md`", self.reader()
        rows = ("| %s | [[Pricing\\|the note]] |" % share, "a\\|b %s" % share)
        self.assertEqual([[], []], [read(row) for row in rows])
        folder = self.project / "team-share:Shared Projects"
        for make in (folder.mkdir, lambda: folder.symlink_to(self.projects), lambda: folder.symlink_to(self.projects / "not-there")):
            make()
            for row in rows:
                self.assertTrue(read(row), row)
            folder.unlink() if folder.is_symlink() else folder.rmdir()

    def test_an_escaped_bar_changes_no_other_answer(self):
        """A generated table: with escaped bars a row names what the same row names with words in their place, and
        beside that only a path that is no remote one."""
        self.zone("Side Work")
        self.zone("Jo's Stuff")
        read = self.reader()
        bars, seen = ("\\|", "[[Pricing\\|the note]]", "`a\\|b`", "a\\|b\\|c"), 0
        for zone in ("Projects", "Side Work", "Jo's Stuff"):
            shares = ["`team-share:Shared %s/Birch/new.md`" % zone, "`team-share:%s/Birch/new.md`" % zone, "[[team-share:Old %s/Birch/new.md]]" % zone]
            reals = ["", "`%s/Cedar/real.md`" % zone, "%s/Cedar/real.md" % zone, "[[%s/Cedar/real\\|x]]" % zone, "`../../../%s/Cedar/real.md`" % zone]
            for share in shares:
                for real in reals:
                    for bar in bars:
                        for parts in ((bar, share, real), (share, bar, real), (real, bar, share), (real, share, bar), (bar, real, share)):
                            line, seen = "| %s | %s | %s |" % parts, seen + 1
                            found = read(line)
                            self.assertEqual(bool(real), bool(found), line)
                            self.assertFalse([f for f in found if "Birch" in f], line)
                            self.assertEqual(read("| %s | %s | %s |" % tuple("words" if x is bar else x for x in parts)), found, line)
        self.assertEqual(900, seen)

    def test_backticks_that_do_not_pair(self):
        self.refused("a` and `Shared Projects/Birch/new.md` b `c", "``x`` Shared Projects/Birch/new.md ``y``")

    def test_two_zones_where_one_name_ends_the_other(self):
        self.zone("Shared Projects")
        self.refused("`Shared Projects/Birch/new.md`", "`../../../Shared Projects/Birch/new.md`",
                     "`team-share:Old Shared Projects/../../Shared Projects/x.md`")
        write(self.zones / "Shared Projects" / "Birch" / "note.md", "# Note\n")
        self.refused("`Master:Shared Projects/Birch/new.md`")

    def test_the_notes_own_zone_ends_as_another_does(self):
        hub = self.zone("Shared Projects") / "Birch Entry" / "Birch Entry.md"
        write(hub, fixtures.project_hub("Shared Projects", "Birch Entry", "birch"))
        bases, ws = check.path_bases, check.discover(self.root)
        read = lambda line: check.other_zone_paths(ws, hub, bases(ws, hub.parent, hub), [line], 1)
        self.assertEqual([], read("The plan is `Zones/Shared Projects/Birch Entry/plan.md`."))
        self.assertTrue(read("The plan is `Zones/Projects/Acme/plan.md`."))

    def test_a_zone_named_with_a_space_or_an_apostrophe(self):
        self.zone("Side Work")
        self.zone("Jo's Stuff")
        self.clear("`team-share:Old Side Work/Birch/new.md`", "`Old Jo's Stuff/Birch/new.md`")
        self.refused("`Side Work/Birch/new.md`", "`old Side Work/Birch/new.md`", "`see Jo's Stuff/Birch/new.md`",
                     "`team-share:../Jo’s Stuff/Birch/new.md`")

    def test_any_case(self):
        self.clear("`team-share:SHARED PROJECTS/Birch/new.md`", "`Shared projects/Birch/new.md`")
        self.refused("`team-share:../PROJECTS/Birch/new.md`", "`SEE: PROJECTS/Birch/new.md`", "`projects/Birch/new.md`")


if __name__ == "__main__":
    unittest.main()
