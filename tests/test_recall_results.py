"""What a Recall result carries (#869): the unit, the gap, the correction.

    cd tests && python3 -m unittest test_recall_results

`search --pack CHARS` gives each hit the part of its note that answers (a
*Resume here* block, a wiki page's concise part), all inside CHARS. The header
says the newest date among the hits. A hit on a superseded page carries its
`superseded:` line. None of it changes the index or the ranking: the Recall
test's baseline (test_recall_eval) is the gate. Invented names only.
"""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from fixtures import write  # noqa: E402
from test_recall import ACME, BIRCH, Base  # noqa: E402

import recall  # noqa: E402

SKILLS = HERE.parent / "template" / "System" / "skills"
MEETINGS = "Wikis/Meetings/wiki/sources/"

THREAD = """---
title: Freight Terms
type: thread
project: "[[Acme Review]]"
party: acme
status: active
created: 2026-03-02
updated: 2026-03-25
---

# Freight Terms

The options brief for the carrier renewal.

## State of play

### Resume here

**Where it stands, 25 March 2026.** The brief is drafted with three options for the kestrelword renewal.

| | |
|---|---|
| Next action | Finish the brief |

---

**18 March 2026.** First draft of the brief. An old entry about the kestrelword quote and much else.
"""

PAGE = """---
title: Kestrel renewal call
type: meeting
date: 2026-03-20
zone: Work
parties: [acme]
---

# Kestrel renewal call

Video call, 20 March 2026. Sam with Dana.

## Key points

- The carrier opened at nine percent on the kestrelword renewal.

## Wording that matters

- A long retelling of the kestrelword call, word for word.

## Actions

| What | Who | By when |
|---|---|---|
| Send the brief | Sam | 2 April |
"""


class Results(Base):
    def setUp(self):
        super().setUp()
        self.thread = write(self.root / ACME / "Threads" / "Freight Terms" / "Freight Terms.md", THREAD)
        self.page = write(self.root / MEETINGS / "260320-kestrel-renewal.md", PAGE)

    def by_path(self, words, **kw):
        return {r.path: r for r in self.find(words, **kw)}


class PackTest(Results):
    def test_a_thread_note_gives_its_resume_here_block_and_a_wiki_page_its_concise_part(self):
        hits = self.by_path("kestrelword", pack=4000)
        thread = getattr(hits[self.thread.relative_to(self.root).as_posix()], "text", "")
        self.assertTrue(thread.startswith("### Resume here"), thread)
        self.assertIn("three options for the kestrelword renewal", thread)
        self.assertIn("| Next action | Finish the brief |", thread)
        self.assertNotIn("18 March 2026", thread)                       # the dated entries are not the block
        page = getattr(hits[self.page.relative_to(self.root).as_posix()], "text", "")
        self.assertTrue(page.startswith("# Kestrel renewal call"), page)
        self.assertIn("## Key points", page)
        self.assertIn("## Actions", page)
        self.assertIn("| Send the brief | Sam | 2 April |", page)
        self.assertNotIn("Wording that matters", page)                  # the retelling is not the concise part
        self.assertNotIn("title:", page)

    def test_every_text_fits_inside_the_limit_and_the_rest_are_cut_or_left_out(self):
        for chars in (4000, 300, 120, 10):
            hits = self.find("kestrelword", pack=chars)
            self.assertEqual(2, len(hits))
            self.assertLessEqual(sum(len(getattr(h, "text", "")) for h in hits), chars, chars)
        cut = self.find("kestrelword", pack=120)
        self.assertTrue(any(getattr(h, "text", "").endswith(recall.CUT_SAID) for h in cut))

    def test_without_pack_nothing_is_packed_and_the_ranking_is_the_same(self):
        plain = self.find("kestrelword")
        self.assertEqual(["", ""], [getattr(h, "text", "") for h in plain])
        self.assertEqual([(h.path, h.score) for h in plain], [(h.path, h.score) for h in self.find("kestrelword", pack=500)])

    def test_the_command_line_prints_the_units(self):
        code, out, _ = self.cli(self.root / ACME, "search", "kestrelword", "--pack", "4000")
        self.assertEqual(0, code)
        self.assertIn("   ### Resume here", out)
        self.assertIn("   ## Key points", out)
        code, out, _ = self.cli(self.root / ACME, "search", "kestrelword", "--pack", "4000", "--json")
        self.assertTrue(all(r.get("text") for r in json.loads(out)))

    def test_packing_reads_nothing_a_plain_search_does_not_but_the_hits_own_files(self):
        """Two zones, both walled: packing from Work opens only the files of the hits it returned."""
        write(self.root / BIRCH / "Threads" / "Market Sizing" / "Kestrel.md", "# Kestrel\n\nkestrelword on the other side\n")
        real = recall.read_text

        def reading(seen):
            def read_text(path):
                seen.add(Path(path).resolve().relative_to(self.root).as_posix())
                return real(path)
            return read_text
        plain, packed = set(), set()
        with mock.patch.object(recall, "read_text", reading(plain)):
            recall.search("kestrelword", project=ACME, root=self.root, log=False)
        with mock.patch.object(recall, "read_text", reading(packed)):
            hits = recall.search("kestrelword", project=ACME, root=self.root, log=False, pack=4000)
        self.assertEqual(set(), packed - plain - {h.path for h in hits})
        self.assertEqual([], [p for p in packed if p.startswith("Zones/Personal/")])


class NewestTest(Results):
    def test_the_header_says_the_newest_date_among_the_hits(self):
        code, out, _ = self.cli(self.root / ACME, "search", "kestrelword")
        self.assertEqual(0, code)
        header = out.splitlines()[0]
        self.assertIn("newest source: 25 March 2026", header)          # the thread note, updated 25 March
        self.assertEqual("2026-03-25", recall.newest(self.find("kestrelword")))

    def test_no_date_no_newest(self):
        undated = recall.Result("i", "p", "t", "", "s", "", 0.0)
        self.assertEqual("", recall.newest([undated]))
        self.assertEqual("3 November 2026", recall.said_date("2026-11-03"))


class SupersededTest(Results):
    def test_a_hit_on_a_superseded_page_carries_its_line(self):
        write(self.page, PAGE.replace("parties: [acme]\n", 'parties: [acme]\nsuperseded: "2026-04-02: the carrier opened at seven percent, not nine"\n'))
        hits = self.by_path("kestrelword")
        page = hits[self.page.relative_to(self.root).as_posix()]
        self.assertEqual("2026-04-02: the carrier opened at seven percent, not nine", getattr(page, "superseded", ""))
        self.assertEqual("", getattr(hits[self.thread.relative_to(self.root).as_posix()], "superseded", None))
        code, out, _ = self.cli(self.root / ACME, "search", "kestrelword")
        self.assertIn("   superseded: 2026-04-02: the carrier opened at seven percent, not nine", out)
        for chars in (4000, 1):                                          # packed, even with no room for its text
            hit = {h.path: h for h in self.find("kestrelword", pack=chars)}[page.path]
            self.assertTrue(hit.superseded)

    def test_a_raw_hit_carries_its_pages_line(self):
        write(self.root / "Wikis/Meetings/raw/260320-kestrel-renewal.txt", "Dana: the lynxword in the raw words.\n")
        write(self.page, PAGE.replace("parties: [acme]\n", 'parties: [acme]\nraw: raw/260320-kestrel-renewal.txt\n'
                                                           'superseded: "2026-04-02: seven percent"\n'))
        hits = self.find("lynxword")
        self.assertEqual(1, len(hits))
        self.assertTrue(hits[0].raw)
        self.assertEqual("2026-04-02: seven percent", getattr(hits[0], "superseded", ""))


class SkillTest(unittest.TestCase):
    def test_the_recall_skill_says_the_unit_the_gap_and_the_correction(self):
        text = (SKILLS / "recall" / "SKILL.md").read_text(encoding="utf-8")
        for said in ("--pack", "newest source", "superseded:"):
            self.assertIn(said, text)

    def test_the_meetings_brief_says_the_gap(self):
        text = (SKILLS / "meetings" / "reference" / "prep.md").read_text(encoding="utf-8")
        prep = text[text.index("## Prep:"):]
        self.assertIn("older than the question implies", prep[:prep.index("\n## ", 5)])


if __name__ == "__main__":
    unittest.main()
