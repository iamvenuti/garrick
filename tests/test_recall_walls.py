"""Recall's raw records and the walls (#478): a record is in a scope only when every page that names it is.
And the links between notes (#870): the last table of `walls/cases.md`, row by row, against the scope indexes.

    cd tests && python3 -m unittest test_recall_walls
"""

from __future__ import annotations

import shutil
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from fixtures import meeting_page, write  # noqa: E402
from test_recall import ACME, BIRCH, Base  # noqa: E402
import zone_fixture  # noqa: E402

import garrick_lib  # noqa: E402
import recall  # noqa: E402

CASES = Path(__file__).resolve().parent / "walls" / "cases.md"
NOTE = "Zones/Work/Northwind/Threads/Pricing/CaseNote.md"
NOWHERE = "Nothing is called this"


class KnowledgeRecordTest(Base):
    def test_a_knowledge_record_two_pages_name_is_out_when_one_is_walled(self):
        """A page that carries a zone is someone's, in no scope: the record it names stays out with it."""
        k = self.root / "Wikis/Knowledge/wiki/sources"
        write(k / "a-mine.md", "---\ntitle: A\nraw: raw/k.txt\nzone: Personal\n---\n\n# A\n\nnothing\n")
        write(k / "b-clean.md", "---\ntitle: B\nraw: raw/k.txt\n---\n\n# B\n\nnothing\n")
        write(self.root / "Wikis/Knowledge/raw/k.txt", "kwtoken in the frozen text\n")
        for project in (ACME, BIRCH, None):
            self.assertEqual([], self.paths("kwtoken", project, raw="always"), project)
            self.assertEqual([], self.paths("kwtoken", project), project)
        write(k / "a-mine.md", "---\ntitle: A\nraw: raw/other.txt\n---\n\n# A\n\nnothing\n")      # no longer a claimer
        self.assertEqual(["Wikis/Knowledge/raw/k.txt"], self.paths("kwtoken", ACME))
        write(k / "a-mine.md", "---\ntitle: A\nraw: raw/k.txt\nzone: Personal\n---\n\n# A\n\nnothing\n")  # claims it again, later
        self.assertEqual([], self.paths("kwtoken", ACME))                  # the index that held it lets it go


class LinkCases(unittest.TestCase):
    """`## Recall links` of walls/cases.md. Each row writes its note in a fixture workspace of its own, builds, and reads
    the edges the scope's index holds. A dropped row is also held against a twin workspace where the same note
    links a name nothing has: the index's edges, `related` and `stats` must not differ."""

    def workspace(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        return zone_fixture.build(Path(tmp).resolve() / "ws")

    def flag(self, root, zone, walled):
        path = root / "System" / "context.md"
        text = path.read_text(encoding="utf-8")
        lines = ["| %s | %s | %s |" % (zone, l.split("|")[2].strip(), "yes" if walled else "no")
                 if l.startswith("| %s |" % zone) else l for l in text.splitlines()]
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    def edges(self, root, scope):
        """Every edge of the scope's index as (src, dst), after the index has been brought up to date."""
        self.assertIn("CREATE TABLE edges", recall.SCHEMA, "Recall's index holds no links between notes")
        if scope == "root":
            idx = recall.open_scope(root, recall.ROOT, garrick_lib.load_context(root), True, True)     # in memory: no file
            recall.refresh_edges(idx, recall.Linker(root))
            found = set(idx.con.execute("SELECT src, dst FROM edges"))
            idx.close()
            return found
        recall.build(root)
        con = sqlite3.connect(str(root / "Zones" / scope / recall.INDEX_NAME))
        try:
            return set(con.execute("SELECT src, dst FROM edges"))
        finally:
            con.close()

    # each: `note` where the note is, its `text`, `dst` the note it names, steps taken `before` a first build and `after` it,
    # and `outside` the file that the scope may not read (a dropped row: `dst`, unless it says another; None: there is none)
    def rows(self):
        garden, harbour = "Zones/Home/Garden/Threads/Beds/", "Zones/Work/Harbour/Threads/Sizing/"
        orchard, src = "Zones/Ventures/Orchard/Threads/Drafts/", "Wikis/Meetings/wiki/sources/"
        to = lambda target: "# N\n\nSee [[%s]].\n" % target
        own = lambda rel, text: (lambda root: write(root / rel, text))
        zone_key = lambda zone: "---\ntitle: Odd\nzone: %s\n---\n\n# Odd\n" % zone

        twins = lambda *folders: (lambda root: [write(root / (d + "Twin.md"), "# T\n") for d in folders])
        dormant = "Wikis/Meetings/dormant/wiki/sources/260310-work-call.md"
        second = "Wikis/Meetings/wiki/entities/acme-second.md"
        entity = "---\ntitle: Acme again\ntype: entity\nzone: Home\nparty: acme\n---\n\n# Acme again\n"

        def record(root):
            write(root / "Wikis/Meetings/raw/260318-own-call.txt", "Dana: the crew is early.\n")
            write(root / (src + "260318-own.md"), meeting_page("Work", "[acme]", "Own").replace(
                "people:", zone_fixture.cite("260318-own-call")))

        def rezone(root):
            page = root / (src + "260310-work-call.md")
            page.write_text(page.read_text(encoding="utf-8").replace("zone: Work", "zone: Home"), encoding="utf-8")

        def move(root):
            (root / (harbour + "Movable.md")).rename(root / (garden + "Movable.md"))
        return {
            "r01": dict(text=to(harbour + "Notes"), dst=harbour + "Notes.md"),
            "r02": dict(text=to(garden + "Notes"), dst=garden + "Notes.md"),
            "r03": dict(text=to("Garden/Threads/Beds/Notes.md#Beds|the beds"), dst=garden + "Notes.md"),
            "r04": dict(text=to(orchard + "Notes"), dst=orchard + "Notes.md"),
            "r05": dict(note=orchard + "CaseNote.md", text=to("Zones/Work/Northwind/Threads/Pricing/Notes"),
                        dst="Zones/Work/Northwind/Threads/Pricing/Notes.md"),
            "r06": dict(text=to(garden + "Notes"), dst=garden + "Notes.md", outside=NOTE),
            "r07": dict(text=to(garden + "Notes"), dst=garden + "Notes.md"),
            "r08": dict(text=to(orchard + "Notes"), dst=orchard + "Notes.md", after=lambda r: self.flag(r, "Ventures", True)),
            "r09": dict(text=to(garden + "Notes"), dst=garden + "Notes.md", after=lambda r: self.flag(r, "Home", False)),
            "r10": dict(text=to("Odd"), dst=garden + "Odd.md", before=own(garden + "Odd.md", zone_key("Work"))),
            "r11": dict(text=to("Odd"), dst=harbour + "Odd.md", before=own(harbour + "Odd.md", zone_key("Home"))),
            "r12": dict(text=to("260310-work-call"), dst=src + "260310-work-call.md", after=rezone),
            "r13": dict(text=to("Movable"), dst=garden + "Movable.md", before=own(harbour + "Movable.md", "# M\n"), after=move),
            "r14": dict(text=to("260310-work-call"), dst=src + "260310-work-call.md"),
            "r15": dict(text=to("260311-home-call"), dst=src + "260311-home-call.md"),
            "r16": dict(text=to("260313-unzoned-call"), dst=src + "260313-unzoned-call.md"),
            "r17": dict(text=to("260314-two-zones-call"), dst=src + "260314-two-zones-call.md"),
            "r18": dict(text=to("wiki/concepts/resilience"), dst="Wikis/Knowledge/wiki/concepts/resilience.md"),
            "r19": dict(text=to("raw/260311-home-call"), dst="Wikis/Meetings/raw/260311-home-call.txt"),
            "r20": dict(text=to("Twin"), dst=harbour + "Twin.md", outside=garden + "Twin.md", before=twins(harbour, garden)),
            "r21": dict(text=to("Twin"), dst=harbour + "Twin.md", outside=None,
                        before=twins(harbour, "Zones/Work/Northwind/Threads/Pricing/")),
            "r22": dict(text='---\nproject: "[[Garden]]"\n---\n\n# N\n', dst="Zones/Home/Garden/Garden.md"),
            "r23": dict(text="---\nparty: acme\n---\n\n# N\n", dst="Wikis/Meetings/wiki/entities/acme-corp.md"),
            "r24": dict(text="---\nparty: jo\n---\n\n# N\n", dst="Wikis/Meetings/wiki/entities/own-affairs.md",
                        before=lambda r: [(r / "Wikis/Meetings/wiki/entities/party-only.md").unlink(),
                                          write(r / "Wikis/Meetings/wiki/entities/own-affairs.md",
                                                "---\ntitle: Own affairs\ntype: entity\nzone: Home\nparty: jo\n---\n\n# Own affairs\n")]),
            "r25": dict(text=to("Harbour/Threads/Sizing/Twin"), dst=harbour + "Twin.md",
                        outside="Zones/Home/Harbour/Threads/Sizing/Twin.md", before=twins(harbour, "Zones/Home/Harbour/Threads/Sizing/")),
            "r26": dict(text=to("Meetings/wiki/sources/260310-work-call"), dst=src + "260310-work-call.md",
                        outside="Zones/Home/Garden/" + src[6:] + "260310-work-call.md",
                        before=own("Zones/Home/Garden/" + src[6:] + "260310-work-call.md", "# T\n")),
            "r27": dict(text=to("wiki/sources/260310-work-call"), dst=src + "260310-work-call.md",
                        outside=dormant, before=own(dormant, meeting_page("Home", "[jo]", "T"))),
            "r28": dict(text=to("Twin"), dst=harbour + "Twin.md", outside=src + "Twin.md",
                        before=lambda r: (twins(harbour)(r), write(r / (src + "Twin.md"), meeting_page(None, "[jo]", "T")))),
            "r29": dict(text=to("raw/260318-own-call"), dst="Wikis/Meetings/raw/260318-own-call.txt",
                        outside="Zones/Home/Garden/raw/260318-own-call.md",
                        before=lambda r: (record(r), write(r / "Zones/Home/Garden/raw/260318-own-call.md", "# T\n"))),
            "r30": dict(text='---\nproject: "[[Harbour]]"\n---\n\n# N\n', dst="Zones/Work/Harbour/Harbour.md",
                        outside="Zones/Home/Harbour/Harbour.md", before=own("Zones/Home/Harbour/Harbour.md", "# T\n")),
            "r31": dict(text='---\nproject: "[[Sizing]]"\n---\n\n# N\n', dst=harbour + "Sizing.md",
                        outside="Zones/Home/Sizing/Sizing.md", before=own("Zones/Home/Sizing/Sizing.md", "# T\n")),
            "r32": dict(text="---\nparty: acme\n---\n\n# N\n", dst="Wikis/Meetings/wiki/entities/acme-corp.md",
                        outside=second, before=own(second, entity)),
            "r33": dict(text="---\nparties: [acme]\n---\n\n# N\n", dst="Wikis/Meetings/wiki/entities/acme-corp.md",
                        outside=second, before=own(second, entity)),
            "r34": dict(note=orchard + "CaseNote.md", text=to("Twin"), dst=orchard + "Twin.md", outside=garden + "Twin.md",
                        before=twins(orchard, garden)),
            "r35": dict(text=to("Twin"), dst=harbour + "Twin.md", outside=None, before=twins(harbour, orchard)),
            "r36": dict(text=to("raw/260318-own-call"), dst="Wikis/Meetings/raw/260318-own-call.txt", outside=src + "260319-home.md",
                        before=lambda r: (record(r), write(r / (src + "260319-home.md"), meeting_page("Home", "[jo]", "H").replace(
                            "people:", zone_fixture.cite("260318-own-call")))), files=False),
        }

    def run_case(self, scope, case, text=None):
        root, note = self.workspace(), case.get("note", NOTE)
        case.get("before", lambda r: None)(root)
        write(root / note, text or case["text"])
        if "after" in case:
            self.edges(root, scope)
            case["after"](root)
        found = self.edges(root, scope)
        self.assertEqual([], [p for p in (root / "System").glob(".recall*")])
        return root, note, found

    def said(self, root, note, scope):
        """What `related` and `stats` answer about the note in the scope."""
        sc = recall.ROOT if scope == "root" else recall.Scope("zone", scope)
        return recall.related(note, project=None, root=root, scope=sc), recall.stats(None, root, scope=sc)

    def whole(self, root, note, scope, rebuild=False, files=True):
        """Everything a scope can tell of its links: the edges table as it is on disk, `related` and `stats`. Without
        `files`, not the number of files: a raw record is a row only while every page that cites it is (#478)."""
        recall.build(root, rebuild=rebuild)
        con = sqlite3.connect(str(root / "Zones" / scope / recall.INDEX_NAME))
        try:
            edges = sorted(con.execute("SELECT src, dst, how FROM edges"))
        finally:
            con.close()
        near, counts = self.said(root, note, scope)
        return edges, near, [{k: v for k, v in row.items() if files or k != "files"} for row in counts]

    def there_or_not(self, root, note, scope, outside, files=True):
        """A file the scope may not read changes nothing, whether it is there, goes, was never there or appears."""
        if outside is None:
            return
        path = root / outside
        held = path.read_bytes()
        there = self.whole(root, note, scope, files=files)
        path.unlink()
        for when, rebuild in (("goes", False), ("was never there", True)):
            self.assertEqual(there, self.whole(root, note, scope, rebuild, files), "the scope tells that the file %s" % when)
        path.write_bytes(held)
        self.assertEqual(there, self.whole(root, note, scope, files=files), "the scope tells that the file appears")

    def test_every_row_with_a_note_behind_a_wall_is_read_without_it_too(self):
        table = garrick_lib.wall_cases(CASES.read_text(encoding="utf-8")).get("Recall links", [])
        rows = self.rows()
        none = {r[0] for r in table if r[3] == "dropped" and rows[r[0]].get("outside", "") is None}
        self.assertEqual({"r21", "r35"}, none)                # the two whose notes are all in the scope
        self.assertEqual({"r01", "r04", "r07", "r09", "r11", "r14", "r18", "r23"},
                         {r[0] for r in table if r[3] == "stored" and "outside" not in rows[r[0]]})

    def test_every_row_of_the_recall_table(self):
        table = garrick_lib.wall_cases(CASES.read_text(encoding="utf-8")).get("Recall links", [])
        rows = self.rows()
        self.assertEqual(sorted(rows), sorted(r[0] for r in table))
        for ident, scope, item, expect, source in table:
            with self.subTest(case=ident, item=item):
                case = rows[ident]
                root, note, found = self.run_case(scope, case)
                self.assertTrue((root / case["dst"]).is_file(), "the case names a note that is there")
                self.there_or_not(root, note, scope, case.get("outside", case["dst"] if expect == "dropped" else None),
                                  case.get("files", True))
                if expect == "stored":
                    self.assertIn((note, case["dst"]), found, source)
                    continue
                self.assertEqual([], [e for e in found if note in e], source)
                blank = case["text"]
                for name in ("jo", "[[Garden]]") if blank.startswith("---") else ():
                    blank = blank.replace(name, "nobody" if name == "jo" else "[[%s]]" % NOWHERE)
                if blank == case["text"]:
                    blank = "# N\n\nSee [[%s]].\n" % NOWHERE
                other, _, nothing = self.run_case(scope, case, blank)
                self.assertEqual(nothing, found, "the index's edges tell the two apart")
                self.assertEqual(self.said(other, note, scope), self.said(root, note, scope), "an answer tells the two apart")


if __name__ == "__main__":
    unittest.main()
