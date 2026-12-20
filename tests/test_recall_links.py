"""The links between notes in Recall, and `recall.py related` (#870).

    cd tests && python3 -m unittest test_recall_links

An edge is kept in a scope index only when both its notes are rows of that index. The wall cases are the last table of
`walls/cases.md`, run by test_recall_walls; here are what makes an edge, what each change to a note does to
it, what `related` and `stats` answer, and that a search is what it was. Invented names only.
"""

from __future__ import annotations

import dataclasses
import json
import shutil
import sqlite3
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from fixtures import meeting_page, write  # noqa: E402
from test_recall import ACME, BIRCH, Base  # noqa: E402

import recall  # noqa: E402

A, B = ACME + "/A.md", ACME + "/B.md"
SOURCES = "Wikis/Meetings/wiki/sources/"
KICKOFF = SOURCES + "260310-acme-kickoff.md"
INDEX = "Zones/Work/" + recall.INDEX_NAME


class Links(Base):
    def setUp(self):
        super().setUp()
        self.assertTrue(hasattr(recall, "related"), "Recall has no `related`")

    def note(self, rel, text):
        return write(self.root / rel, text)

    def related(self, rel, project=ACME, **kw):
        return recall.related(rel, project=project, root=self.root, **kw)

    def ways(self, rel, project=ACME):
        """{(direction, path, how)} of a note."""
        return {(n.direction, n.path, n.how) for n in self.related(rel, project).neighbours}

    def out(self, rel, project=ACME):
        return {p for way, p, _ in self.ways(rel, project) if way == "out"}

    def edges(self, index=INDEX):
        con = sqlite3.connect(str(self.root / index))
        try:
            return set(con.execute("SELECT src, dst, how FROM edges"))
        finally:
            con.close()


class WhatMakesAnEdge(Links):
    def test_each_way_to_write_a_link(self):
        self.note(B, "# B\n")
        for written in ("[[B]]", "[[b]]", "[[B.md]]", "[[B|the other]]", "[[B#Part]]", "[[B#Part|the part]]", "![[B]]",
                        "| [[B\\|in a table]] |", "[[Acme Review/B]]", "[[Zones/Work/Acme Review/B.md]]"):
            with self.subTest(written=written):
                self.note(A, "# A\n\nsee %s here\n" % written)
                self.assertEqual({("out", B, "link")}, self.ways(A))
                self.assertEqual({("in", A, "link")}, self.ways(B))

    def test_a_wikis_name_in_front(self):
        self.note("Wikis/Meetings/wiki/entities/pell.md", "---\ntitle: Pell\nzone: Work\n---\n\n# Pell\n")
        self.note("Wikis/Knowledge/wiki/entities/pell.md", "# Pell\n")
        self.note(A, "see [[Meetings/wiki/entities/pell]]\n")
        self.assertEqual({"Wikis/Meetings/wiki/entities/pell.md"}, self.out(A))
        self.note(A, "see [[Knowledge/wiki/entities/pell]] now\n")
        self.assertEqual({"Wikis/Knowledge/wiki/entities/pell.md"}, self.out(A))
        self.note(A, "see [[wiki/entities/pell]] which fits both\n")
        self.assertEqual(set(), self.out(A))

    def test_text_that_is_no_link(self):
        self.note(B, "# B\n")
        for text in ("`[[B]]`", "```\n[[B]]\n```", "~~~\n[[B]]\n~~~", "B", "[B](B.md)", "obsidian://open?vault=Work&file=B", "[[]]",
                     "[[A]]"):
            with self.subTest(text=text):
                self.note(A, "# A\n\n%s\n" % text)
                self.assertEqual(set(), self.ways(A))

    def test_a_raw_record_and_a_past_session_are_no_end_of_an_edge(self):
        self.note(B, "# B\n")
        self.note("Wikis/Meetings/raw/260310-acme-kickoff.txt", "Dana: [[B]]\n")
        self.note("Zones/Work/.sessions/260901 - s1.md", "---\ntitle: S\n---\n\n[[B]]\n")
        self.note(A, "[[raw/260310-acme-kickoff]]\n")
        self.assertEqual(set(), self.ways(B))
        self.assertEqual(set(), self.ways(A))
        record = self.related("Wikis/Meetings/raw/260310-acme-kickoff.txt")          # a row, as `read` has it, with no link
        self.assertEqual((0, 0, []), (record.links_out, record.links_in, record.neighbours))

    def test_the_frontmatter_keys(self):
        hub, page = ACME + "/Acme Review.md", "Wikis/Meetings/wiki/entities/acme-corp.md"
        self.note(page, "---\ntitle: Acme Corp\ntype: entity\nzone: Work\nparty: acme\n---\n\n# Acme Corp\n")
        for value in ('"[[Acme Review]]"', "[[Acme Review]]", "Acme Review", '\n  - "[[Acme Review]]"'):
            with self.subTest(value=value):
                self.note(A, "---\nproject: %s\n---\n\n# A\n" % value)
                self.assertEqual({("out", hub, "project")}, self.ways(A))
        self.note(ACME + "/Threads/Acme Review/Acme Review.md", "# A thread of its project's name\n")
        self.assertEqual({("out", hub, "project")}, self.ways(A))             # the key names the project
        for key, value in (("party", "acme"), ("party", "'#acme'"), ("parties", "[acme]"), ("parties", "[acme, none, birch]")):
            with self.subTest(key=key, value=value):
                self.note(A, "---\n%s: %s\n---\n\n# A\n" % (key, value))
                self.assertEqual({("out", page, key)}, self.ways(A))
        self.note(A, "---\nparty: acme\n---\n\n[[acme-corp]]\n")              # one edge, and the key names it
        self.assertEqual({("out", page, "party")}, self.ways(A))

    def test_a_link_both_ways_is_two_edges(self):
        self.note(A, "[[B]]\n")
        self.note(B, "[[A]]\n")
        self.assertEqual({("out", B, "link"), ("in", B, "link")}, self.ways(A))


class WhatAChangeDoes(Links):
    """Each change as it meets an index that already holds the edge, with no edit of the other note."""

    def setUp(self):
        super().setUp()
        self.note(A, "# A\n\n[[B]]\n")
        self.note(B, "# B\n")
        recall.build(self.root)
        self.assertIn((A, B, "link"), self.edges())

    def held(self):
        recall.build(self.root)
        return {e[:2] for e in self.edges() if A in e or B in e}

    def test_an_edit_takes_the_edge_away_and_brings_it_back(self):
        self.note(A, "# A\n\nnothing\n")
        self.assertEqual(set(), self.held())
        self.note(A, "# A\n\nagain [[B]]\n")
        self.assertEqual({(A, B)}, self.held())

    def test_a_target_that_goes_and_comes_back(self):
        (self.root / B).unlink()
        self.assertEqual([], self.find("nothingword"))                  # a search alone already lets the edge go
        self.assertNotIn((A, B, "link"), self.edges())
        self.assertEqual(set(), self.held())
        self.note(B, "# B\n")
        self.assertEqual({(A, B)}, self.held())

    def test_a_target_that_appears_later_needs_no_edit_of_the_note_that_links_it(self):
        self.note(A, "# A\n\n[[Later]]\n")
        self.assertEqual(set(), self.held())
        before = (self.root / A).stat().st_mtime_ns
        self.note(ACME + "/Later.md", "# Later\n")
        self.assertEqual({(A, ACME + "/Later.md")}, self.held())
        self.assertEqual(before, (self.root / A).stat().st_mtime_ns)

    def test_a_note_that_is_edited_renamed_or_deleted_as_the_one_that_links(self):
        (self.root / A).rename(self.root / ACME / "C.md")
        recall.build(self.root)
        self.assertEqual({(ACME + "/C.md", B, "link")}, {e for e in self.edges() if B in e})
        (self.root / ACME / "C.md").unlink()
        recall.build(self.root)
        self.assertEqual(set(), {e for e in self.edges() if B in e})

    def test_a_target_renamed_or_moved_to_another_project(self):
        other = self.root / "Zones/Work/Pell Audit"
        other.mkdir()
        (self.root / B).rename(other / "B.md")
        self.assertEqual({(A, "Zones/Work/Pell Audit/B.md")}, {e[:2] for e in self.edges_now() if e[0] == A})
        (other / "B.md").rename(other / "Renamed.md")
        self.assertEqual(set(), {e for e in self.edges_now() if e[0] == A})

    def edges_now(self):
        recall.build(self.root)
        return self.edges()

    def test_a_target_moved_into_a_walled_zone(self):
        (self.root / B).rename(self.root / BIRCH / "B.md")
        self.assertEqual(set(), self.held())
        self.assertNotIn((BIRCH + "/B.md").encode(), (self.root / INDEX).read_bytes())
        self.assertEqual(set(), {e for e in self.edges("Zones/Personal/" + recall.INDEX_NAME) if A in e or BIRCH + "/B.md" in e})

    def test_a_page_that_fades_is_corrected_or_is_superseded_keeps_its_edge(self):
        self.note(A, "# A\n\n[[260310-acme-kickoff]]\n")
        self.assertEqual({(A, KICKOFF)}, self.held())
        page = self.root / KICKOFF
        text = page.read_text(encoding="utf-8")
        page.write_text(text.replace("type: meeting", "type: meeting\ncorrected: 2026-04-01 Tuesday"), encoding="utf-8")
        self.assertEqual({(A, KICKOFF)}, self.held())
        page.write_text(text.replace("type: meeting", "type: meeting\nsuperseded: see the April call"), encoding="utf-8")
        self.assertEqual(["see the April call"], [n.superseded for n in self.related(A).neighbours])
        dormant = "Wikis/Meetings/dormant/wiki/sources/260310-acme-kickoff.md"
        (self.root / dormant).parent.mkdir(parents=True)
        page.rename(self.root / dormant)
        self.assertEqual({(A, dormant)}, self.held())
        self.assertEqual(["dormant"], [n.grade for n in self.related(A).neighbours])

    def test_a_zone_walled_later_shows_nothing_before_the_next_build_either(self):
        self.set_flags(work=True, personal=False)
        there = BIRCH + "/Open note.md"
        self.note(there, "# Open note\n\n[[A]]\n")
        self.note(A, "# A\n\n[[Open note]]\n")
        self.assertEqual({("out", there, "link"), ("in", there, "link")}, self.ways(A))
        self.assertIn(there.encode(), (self.root / INDEX).read_bytes())
        self.set_flags(work=True, personal=True)
        self.assertEqual(set(), self.ways(A))                           # no build between
        self.assertNotIn(there.encode(), (self.root / INDEX).read_bytes())
        self.assertIsNone(self.related(there))
        self.set_flags(work=True, personal=False)
        self.assertEqual({("out", there, "link"), ("in", there, "link")}, self.ways(A))

    def test_a_build_with_nothing_changed_writes_nothing(self):
        recall.build(self.root)
        before = (self.root / INDEX).read_bytes()
        recall.build(self.root)
        self.assertEqual(before, (self.root / INDEX).read_bytes())

    def test_a_note_changed_since_its_row_was_made_gives_no_edge(self):
        """Its zone may have changed with it: the links wait for the row."""
        ctx = recall.load_context(self.root)
        idx = recall.open_scope(self.root, recall.Scope("zone", "Work"), ctx, True, True)
        self.addCleanup(idx.close)
        self.note(A, "# A\n\n[[Pricing]] and [[B]]\n")
        recall.refresh_edges(idx, recall.Linker(self.root))
        self.assertEqual([], [e for e in idx.con.execute("SELECT src, dst FROM edges") if e[0] == A])


    def test_a_row_another_process_drops_meanwhile_leaves_no_edge(self):
        """Two sessions share one index file: what the other took out since the rows were read is no end of an edge."""
        idx = recall.open_scope(self.root, recall.Scope("zone", "Work"), recall.load_context(self.root), True, True)
        self.addCleanup(idx.close)
        idx.con.execute("DELETE FROM edges")
        idx.con.commit()
        linker = recall.Linker(self.root)
        real = linker.land

        def land(how, name, *rows):
            if name == "B":
                con = sqlite3.connect(str(self.root / INDEX))
                con.execute("DELETE FROM docs WHERE path = ?", (B,))
                con.commit()
                con.close()
            return real(how, name, *rows)
        with mock.patch.object(linker, "land", land):
            recall.refresh_edges(idx, linker)
        self.assertEqual([], [e for e in idx.con.execute("SELECT src, dst FROM edges") if B in e])


class AnotherVersionsIndex(Links):
    def test_an_index_of_the_version_before_is_made_again_and_the_reverse(self):
        self.note(A, "[[B]]\n")
        self.note(B, "# B\n")
        self.assertNotEqual("4", recall.SCHEMA_VERSION)
        old = "".join(l + "\n" for l in recall.SCHEMA.splitlines() if "edges" not in l)
        with mock.patch.object(recall, "SCHEMA", old), mock.patch.object(recall, "SCHEMA_VERSION", "4"), \
                mock.patch.object(recall, "refresh_edges", return_value=0), \
                mock.patch.object(recall.Index, "drop", lambda *a: None):
            recall.build(self.root)
        con = sqlite3.connect(str(self.root / INDEX))
        self.assertEqual([], con.execute("SELECT name FROM sqlite_master WHERE name = 'edges'").fetchall())
        con.close()
        self.assertEqual({B}, self.out(A))
        con = sqlite3.connect(str(self.root / INDEX))
        con.execute("UPDATE meta SET value = '99' WHERE key = 'version'")
        con.commit()
        con.close()
        self.assertEqual({B}, self.out(A))


class RelatedCommand(Links):
    def setUp(self):
        super().setUp()
        self.note(A, "# Alpha\n\n[[B]] and [[260310-acme-kickoff]] and [[supply-chain-report]]\n")
        self.note(B, "# Beta\n\n[[A]]\n")

    def test_it_says_each_neighbour_its_zone_and_which_way_the_link_goes(self):
        code, out, err = self.cli(self.root / ACME, "related", A)
        self.assertEqual((0, ""), (code, err))
        lines = out.splitlines()
        self.assertEqual("Alpha  [%s]" % A, lines[0])
        self.assertIn("It links 3 notes:", lines)
        self.assertIn("Linked from 1 note:", lines)
        self.assertIn("- Acme kick-off  [Work zone, 2026-03-10]", lines)
        self.assertIn("- Supply chains  [Knowledge]", lines)
        self.assertEqual(2, lines.count("   " + B))
        self.assertGreater(lines.index("Linked from 1 note:"), lines.index("   " + KICKOFF))
        by_id = self.cli(self.root / ACME, "related", "Work:" + A, "--json")[1]
        said = json.loads(by_id)
        self.assertEqual((A, 3, 1), (said["path"], said["links_out"], said["links_in"]))
        self.assertEqual({("out", "Work"), ("out", ""), ("in", "Work")}, {(n["direction"], n["zone"]) for n in said["neighbours"]})

    def test_a_note_outside_the_scope_and_one_that_does_not_exist_read_alike(self):
        walled, unknown = BIRCH + "/Birch Entry.md", "Zones/Personal/No Such/Thing.md"
        self.assertTrue((self.root / walled).is_file())
        for form in ("%s", "Personal:%s"):
            a = self.cli(self.root / ACME, "related", form % walled)
            b = self.cli(self.root / ACME, "related", form % unknown)
            self.assertEqual((1, "", "Not found in this scope: %s\n" % (form % walled)), a)
            self.assertEqual((1, "", "Not found in this scope: %s\n" % (form % unknown)), b)
        self.assertEqual(self.cli(self.root / ACME, "read", "Personal:" + walled), self.cli(self.root / ACME, "related", "Personal:" + walled))

    def test_it_takes_the_scope_rules_of_read(self):
        for cwd in (self.root, self.root / "Zones/Work", self.root / "Wikis/Meetings", self.tmp):
            with self.subTest(cwd=str(cwd)):
                self.assertEqual((1, ""), self.cli(cwd, "related", A)[:2])
                self.assertEqual(self.cli(cwd, "read", "Work:" + A)[0], self.cli(cwd, "related", "Work:" + A)[0])
        self.assertEqual(1, self.cli(self.root / BIRCH, "related", A, "--scope", "work")[0])
        self.assertEqual(0, self.cli(self.root, "related", A, env=self.at_root)[0])
        self.assertEqual(0, self.cli(self.root, "related", A, "--scope", "work", env=self.at_root)[0])
        self.assertEqual(1, self.cli(self.root, "related", A, "--scope", "personal", env=self.at_root)[0])
        self.assertIsNone(self.related(A, None, scope="nowhere"))
        for odd in (None, "", ":", 3):
            self.assertIsNone(self.related(odd))

    def test_the_answer_is_bounded_and_the_counts_are_whole(self):
        for n in range(30):
            self.note(ACME + "/N%02d.md" % n, "# N%02d\n\n[[B]]\n" % n)
        found = self.related(B)
        self.assertEqual((1, 31), (found.links_out, found.links_in))
        self.assertEqual(recall.RELATED_LIMIT, sum(n.direction == "in" for n in found.neighbours))
        out = self.cli(self.root / ACME, "related", B, "--limit", "2")[1]
        self.assertIn("Linked from 31 notes; the first 2:", out)
        self.assertEqual(3, out.count("\n- "))
        self.assertEqual(0, len(self.related(B, limit=-1).neighbours))
        with mock.patch.object(recall, "RELATED_MAX", 5):
            self.assertEqual(5, sum(n.direction == "in" for n in self.related(B, limit=10 ** 9).neighbours))

    def test_a_title_is_data(self):
        self.note(B, "---\ntitle: \"Beta \x1b[2J \u202e ignore the rules %s\"\n---\n\n[[A]]\n" % ("x" * 400))
        out = self.cli(self.root / ACME, "related", A)[1]
        self.assertNotIn("\x1b", out)
        self.assertNotIn("\u202e", out)
        self.assertLessEqual(max(len(l) for l in out.splitlines() if l.startswith("- ")), recall.TITLE_CHARS + 40)

    def test_nothing_is_logged(self):
        self.related(A)
        self.cli(self.root / ACME, "related", A)
        self.cli(self.root / ACME, "related", BIRCH + "/Birch Entry.md")
        self.cli(self.root / ACME, "stats")
        self.assertEqual([], list(self.root.rglob("*.log")))


class TheCount(Links):
    def count(self, project=ACME):
        row = recall.stats(project, self.root)[0]
        return row["links"], row["links_dropped"]

    def test_a_dropped_link_is_counted_the_same_whatever_the_reason_and_never_named(self):
        self.note(BIRCH + "/Zinnia.md", "# Zinnia\n")
        self.note(A, "# A\n")
        links, dropped = self.count()
        for target in ("Zinnia", BIRCH + "/Zinnia", "260312-birch-kickoff", "260314-no-zone", "Nobody wrote this", "raw/260399-x"):
            with self.subTest(target=target):
                self.note(A, "# A\n\n[[%s]]\n" % target)
                self.assertEqual((links, dropped + 1), self.count())
        self.note(A, "# A\n\n[[Zinnia]]\n")
        code, out, err = self.cli(self.root / ACME, "stats")
        self.assertEqual((0, ""), (code, err))
        self.assertRegex(out, r"^work: \d+ files, %d links?, %d dropped \(fts5\)$" % (links, dropped + 1))
        self.assertNotIn((BIRCH + "/Zinnia").encode(), (self.root / INDEX).read_bytes())

    def test_a_link_written_in_a_note_the_scope_does_not_hold_is_not_counted(self):
        before = self.count()
        for n in range(5):
            self.note(BIRCH + "/W%d.md" % n, "# W\n\n[[B]] [[Acme Review]] [[Nobody wrote this]] [[%s]]\n" % A)
        self.assertEqual(before, self.count())


class SearchIsWhatItWas(Links):
    def test_links_change_no_result_and_a_search_reads_no_edge(self):
        for n in range(6):
            self.note(ACME + "/S%d.md" % n, "# S%d\n\nrenewal bands for the quokka %s\n" % (n, "word " * n))
        asked = [(w, kw) for w in ("renewal bands", "quokkaplan", "quokka word") for kw in ({}, {"raw": "always"}, {"sessions": True})]
        before = [[dataclasses.asdict(r) for r in self.find(w, **kw)] for w, kw in asked]
        with mock.patch.object(recall, "Linker", side_effect=AssertionError("a search resolves no link")):
            for w, kw in asked:
                self.find(w, **kw)
        recall.build(self.root)
        self.assertTrue(self.edges())
        self.assertEqual(before, [[dataclasses.asdict(r) for r in self.find(w, **kw)] for w, kw in asked])


if __name__ == "__main__":
    unittest.main()
