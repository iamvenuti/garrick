"""`status` with no id: what this connection really changed, from Garrick's own record (#1020).

Run with the extra's runtime:  python -m unittest test_recent       (from extras/remote/tests)

The fixture is that of test_several_zones, and the changes are real ones: they run through the workspace's own page_action.py, each in a real git
repository.
"""
from __future__ import annotations

import re
import shutil
import sys
import time
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_several_zones import BEHIND, Zones, git  # noqa: E402
from tools import common, manifest, recent, writes  # noqa: E402

REPO = Path(__file__).resolve().parents[3]
LINE = re.compile(r"(?m)^\d{4}-\d{2}-\d{2} \d{2}:\d{2} \| (.*)$")


class Recent(Zones):
    def setUp(self):
        super().setUp()
        shutil.copytree(str(REPO / "template" / "System" / "templates"), str(self.root / "System" / "templates"), dirs_exist_ok=True)
        self.gid = self.grant(held=("Work", "Home"))
        self.srv = self.server(self.gid)
        self.h = {z: self.chat(self.srv, z) for z in ("Work", "Home")}

    def ask(self, zone="Work", srv=None, h=None):
        return self.call(srv or self.srv, "status", {}, h or self.h[zone])["text"]

    def lines(self, *args, **kw):
        return LINE.findall(self.ask(*args, **kw))

    def change(self, verb, zone="Work", srv=None, h=None, **fields):
        srv, h = srv or self.srv, h or self.h[zone]
        made = self.call(srv, "prepare", dict(fields, verb=verb, zone=zone), h)
        self.assertEqual("prepared", made.get("state"), made)
        self.call(srv, "execute", {"operation_id": made["operation_id"]}, h)
        return self.finished(srv, made["operation_id"], h)

    def ops(self):
        return writes.Store(self.remote)

    def put_record(self, n, **more):
        """A record as writes.py keeps it, for what is too many or too old to make."""
        rec = {"id": "%016x" % (n + 1), "grant": common.short(self.gid), "verb": "todo-add", "zone": "Work", "at": "work", "state": "saved", "created": time.time() - n,
               "finished": time.time() - n, "receipt": {"ok": True, "say": "SECRETWORDS"}, "where": "Place %02d" % n}
        rec.update(more)
        self.ops().write(rec["id"], rec)


class TheRecord(Recent):
    def test_with_nothing_changed_it_says_so_and_how_far_back_the_record_goes(self):
        text = self.ask()
        self.assertIn("what this connection changed in Work. It goes back 7 days, to ", text)
        self.assertIn(recent.NONE, text)
        self.assertEqual([], self.lines())
        self.assertNotIn(recent.ELSEWHERE, text)
        self.assertEqual(recent.DAYS * 86400, writes.DONE_KEEP)

    def test_each_change_has_its_kind_its_place_and_what_became_of_it_newest_first(self):
        self.assertTrue(self.change("todo-add", text="Count the boxes")["saved"])
        self.assertTrue(self.change("note-add", project="Acme Review", thread="Pricing", text="The words of a note.")["saved"])
        made = self.change("new-thread", project="Acme Review", name="Delivery")
        self.assertTrue(made["saved"], made)
        self.assertEqual("a new thread | Acme Review/Delivery | saved", self.lines()[0])
        self.assertTrue(self.change("undo", commit=made["commit"])["saved"])
        self.assertEqual(["an undo | saved", "a new thread | Acme Review/Delivery | saved, then undone", "a note | Acme Review/Pricing | saved", "a to-do added | the Todo list | saved"],
                         self.lines())
        for word in ("Count the boxes", "The words"):
            self.assertNotIn(word, self.ask())

    def test_an_undo_at_the_mac_counts_and_an_undo_of_that_brings_it_back(self):
        self.change("new-thread", project="Acme Review", name="Delivery")
        zone = self.root / "Zones" / "Work"
        for became in ("saved, then undone", "saved"):
            git(zone, "revert", "--no-edit", "HEAD")
            self.assertEqual("a new thread | Acme Review/Delivery | " + became, self.lines()[0])

    def test_one_that_was_not_saved_says_so_and_one_that_was_only_prepared_is_not_there(self):
        self.call(self.srv, "prepare", {"verb": "todo-add", "zone": "Work", "text": "Never run"}, self.h["Work"])
        self.assertEqual([], self.lines())
        self.put_record(5, state="refused")
        self.put_record(6, state="unknown")
        self.assertEqual(["a to-do added | Place 05 | not saved", "a to-do added | Place 06 | may or may not be saved: check it at the Mac"], self.lines())

    def test_the_last_ten_and_none_that_is_too_old(self):
        for n in range(13):
            self.put_record(n)
        self.put_record(99, finished=time.time() - 8 * 86400, created=time.time() - 8 * 86400)
        self.assertEqual(["a to-do added | Place %02d | saved" % n for n in range(10)], self.lines())
        self.assertIn("These are the last 10; there are more.", self.ask())
        self.assertNotIn("SECRETWORDS", self.ask())

    def test_a_changed_note_names_its_place(self):
        note = self.change("note-add", project="Acme Review", thread="Pricing", text="PALLETNOTE one.")
        self.assertTrue(note["saved"])
        found = self.call(self.srv, "search", {"words": "PALLETNOTE"}, self.h["Work"])["text"]
        rid = re.search(r"(?m)^\[([^\]]+)\]", found).group(1)
        text_id = self.call(self.srv, "read", {"id": rid}, self.h["Work"])["text_id"]
        out = self.call(self.srv, "save", {"zone": "Work", "operation_id": "an-edit-0001", "changes": [{"verb": "note-edit", "note": rid, "text_id": text_id, "text": "Two."}]}, self.h["Work"])
        self.assertTrue(out["saved"], out)
        self.assertEqual("a change to a note | Acme Review/Pricing | saved", self.lines()[0])

    def test_every_verb_that_is_served_has_its_words(self):
        self.assertEqual(set(), set(manifest.served_verbs(manifest.load())) - set(recent.KINDS) - {"check-name"})


    def test_a_rename_is_named_by_its_receipt_and_its_preview_is_not_kept(self):
        made = self.call(self.srv, "prepare", {"verb": "rename", "zone": "Work", "project": "Acme Review", "thread": "Pricing", "to": "Rates"}, self.h["Work"])
        self.call(self.srv, "execute", {"operation_id": made["operation_id"], "confirmation": made["confirmation"]}, self.h["Work"])
        self.assertTrue(self.finished(self.srv, made["operation_id"], self.h["Work"])["saved"])
        self.assertEqual("", next(iter(self.ops().all()))["where"])
        self.assertRegex(self.lines()[0], r"^a rename \| Renamed .*Pricing.* to .*Rates.* \| saved$")


class TheWalls(Recent):
    def test_a_change_in_another_zone_it_holds_has_no_place_and_no_number(self):
        self.change("todo-add", "Home", text="Sweep the yard", target="Cedar")
        one = self.ask()
        self.assertIn(recent.ELSEWHERE, one)
        self.assertEqual([], self.lines())
        self.change("park", "Home", project="Cedar", thread="Kitchen")
        self.assertEqual(one, self.ask())
        for word in BEHIND["Home"] + ("Home", "Sweep"):
            self.assertNotIn(word, one)
        self.assertEqual(["a park | Cedar/Kitchen | saved", "a to-do added | Cedar | saved"], self.lines("Home"))

    def test_a_zone_it_holds_no_more_and_one_made_again_are_not_there_at_all(self):
        self.change("todo-add", "Home", text="Sweep the yard")
        self.change("todo-add", "Work", text="Count the boxes")
        self.remake("Home")
        self.assertTrue(self.zone(self.gid, "Home", read=True, write=True)["ok"])                       # another folder of that name, turned on again
        self.assertNotIn(recent.ELSEWHERE, self.ask(h=self.chat(self.srv, "Work")))
        self.assertEqual([], self.lines(h=self.chat(self.srv, "Home")))
        self.change("todo-add", "Home", h=self.chat(self.srv, "Home"), text="Sweep again")
        self.assertIn(recent.ELSEWHERE, self.ask(h=self.chat(self.srv, "Work")))
        self.assertTrue(self.zone(self.gid, "Home")["ok"])
        self.assertNotIn(recent.ELSEWHERE, self.ask(h=self.chat(self.srv, "Work")))

    def test_another_connections_changes_are_not_there_nor_hinted(self):
        before = self.ask()
        other = self.server(self.grant("Other", held=("Work", "Home")))
        for zone in ("Work", "Home"):
            self.change("todo-add", zone, srv=other, h=self.chat(other, zone), text="Theirs")
        self.assertEqual(before, self.ask())

    def test_a_chat_with_no_zone_gets_the_question(self):
        out = self.call(self.srv, "status", {}, self.chat(self.srv))
        self.assertEqual(common.CHOOSE_ZONE, out.get("error"))

    def test_the_place_holds_only_what_the_connection_sent(self):
        self.change("todo-add", text="Count the boxes", target="Acme Review/Pricing")
        rec = next(iter(self.ops().all()))
        self.assertEqual("Acme Review/Pricing", rec["where"])
        self.assertNotIn("fields", rec)


if __name__ == "__main__":
    unittest.main()
