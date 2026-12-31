"""A zone is in a connection's reach only when the owner turned it on, open or walled (#1014).

Run with the extra's runtime:  python -m unittest test_zones_by_entry       (from extras/remote/tests)

The fixture is that of test_several_zones: Work, Personal and Vault walled, Home open. Here: the entry of an open zone, what a change of the wall
does to it, the zones that connections from before 0.110.0 keep, the question a chat with no zone gets, what such a chat can read, that no answer in
one zone holds a record of another open one, and the switches of a connection.
"""
from __future__ import annotations

import asyncio
import json
import sys
import threading
import unittest
import unittest.mock
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import reach_0990 as old  # noqa: E402
from mcp.server.mcpserver import MCPServer  # noqa: E402
from remote_fixture import mod  # noqa: E402
from test_several_zones import BEHIND, DAY, IDS, WALLED, Zones, said, write  # noqa: E402
from tools import common, reads, registry  # noqa: E402

REPO = Path(__file__).resolve().parents[3]


class Entries(Zones):
    def fresh(self, name="Phone", kind="", classes=("read", "write")):
        return self.store.create_grant("client-" + name, name, list(classes), None, kind)

    def held_names(self, gid):
        return self.ctx.session_for(self.root, gid).names()

    def rows(self, gid):
        return {r["zone"]: (r["read"], r["write"]) for r in self.ctx.reach_rows(self.root, gid)}

    def wall(self, zone, walled):
        path = self.root / "System" / "context.md"
        rows = path.read_text().splitlines(True)
        n = next(i for i, r in enumerate(rows) if r.startswith("| %s |" % zone))
        rows[n] = rows[n].replace("| open |", "| walled |") if walled else rows[n].replace("| walled |", "| open |")
        path.write_text("".join(rows))

    def add_zone(self, name, walled="open"):
        path = self.root / "System" / "context.md"
        row = "| Home | The house | | open |\n"
        self.assertIn(row, path.read_text())
        path.write_text(path.read_text().replace(row, row + "| %s | More | | %s |\n" % (name, walled)))
        write(self.root / "Zones" / name / "Todo.md", "# %s\n\n## Inbox\n\n- [ ] Shed: %sMARK pallet\n\n## Done\n" % (name, name.upper()))


class AnOpenZoneNeedsAnEntry(Entries):
    def test_a_new_connection_reaches_no_zone_and_an_open_one_only_after_the_owner_turned_it_on(self):
        gid = self.fresh()
        self.assertEqual([], self.held_names(gid))
        self.assertEqual({z: (False, False) for z in WALLED + ("Home",)}, self.rows(gid))
        self.assertTrue(self.zone(gid, "Home", read=True, ack=False)["ok"])                              # it has no notice of its own
        self.assertEqual((True, False), self.rows(gid)["Home"])
        chat = self.ctx.session_for(self.root, gid).within("Home")
        self.assertTrue(chat.zone_allowed("Home"))
        self.assertFalse(chat.zone_allowed("Home", write=True))                                          # read and write are two choices
        self.assertTrue(self.zone(gid, "Home", write=True)["ok"])
        self.assertEqual((False, True), self.rows(gid)["Home"])
        self.assertTrue(self.zone(gid, "Home")["ok"])
        self.assertEqual([], self.held_names(gid))

    def test_a_new_open_zone_and_one_made_again_come_to_no_connection(self):
        gid, reader = self.fresh(), self.fresh("Reader", "reader", ("read",))
        for g in (gid, reader):
            self.assertTrue(self.zone(g, "Home", read=True)["ok"])
        self.add_zone("Yard")
        for g in (gid, reader):
            self.assertEqual(["Home"], self.held_names(g))
        self.remake("Home")
        for g in (gid, reader):
            self.assertEqual([], self.held_names(g))
            self.assertEqual((False, False), self.rows(g)["Home"])

    def test_one_turned_on_while_open_is_off_while_it_is_walled_and_goes_at_the_next_look(self):
        gid = self.fresh()
        self.assertTrue(self.zone(gid, "Home", read=True, write=True)["ok"])
        server = self.server(gid)
        h = self.chat(server, "Home")
        self.wall("Home", True)
        self.assertEqual(common.NEW_CHAT, self.call(server, "owed", {}, h)["error"])
        self.assertEqual([], self.held_names(gid))
        self.assertEqual((False, False), self.rows(gid)["Home"])                                          # and Settings shows it off
        self.wall("Home", False)
        self.assertEqual([], self.held_names(gid))
        self.wall("Home", True)
        self.assertFalse(self.zone(gid, "Home", read=True, ack=False)["ok"])                             # it is a walled one now: the notice first
        self.assertTrue(self.zone(gid, "Home", read=True)["ok"])

    def why(self, gid):
        return {r["zone"]: r["why"] for r in self.ctx.reach_rows(self.root, gid) if "why" in r}

    def test_one_that_is_off_since_it_became_walled_says_so_until_the_owner_sets_it(self):
        said = {"Home": "Off since it became walled"}
        for kind, classes in (("", ("read", "write")), ("reader", ("read",))):
            for answer in ("on", "off"):
                gid = self.fresh("Phone", kind, classes)
                self.assertTrue(self.zone(gid, "Work", read=True)["ok"])
                self.assertTrue(self.zone(gid, "Home", read=True)["ok"])
                self.assertEqual({}, self.why(gid))
                self.wall("Home", True)
                self.assertEqual(["Work"], self.held_names(gid))                                           # a request may come before Settings
                self.assertEqual(said, self.why(gid))
                self.assertFalse(self.zone(gid, "Home", read=True, ack=False)["ok"])                       # refused: nothing was set
                self.assertTrue(self.zone(gid, "Work", read=True, write=not kind)["ok"])                   # nor by setting another one
                self.assertEqual(said, self.why(gid))
                self.assertTrue(self.zone(gid, "Home", read=answer == "on")["ok"])
                self.assertEqual({}, self.why(gid))
                self.assertFalse(self.store.get_grant(gid).get("went_walled"))
                self.wall("Home", False)

    def test_the_reason_goes_when_the_zone_is_open_again_gone_or_another_folder(self):
        for end in ("open", "gone", "another"):
            gid = self.fresh()
            self.assertTrue(self.zone(gid, "Home", read=True)["ok"])
            self.wall("Home", True)
            self.assertIn("Home", self.why(gid))
            path = self.root / "System" / "context.md"
            whole = path.read_text()
            if end == "another":
                self.remake("Home")
                self.assertEqual({}, self.why(gid))
            elif end == "gone":
                path.write_text("".join(ln for ln in whole.splitlines(True) if not ln.startswith("| Home |")))
                self.assertEqual([], self.held_names(gid))
                self.assertNotIn("went_walled", self.store.get_grant(gid))
                path.write_text(whole)
            self.wall("Home", False)
            self.assertEqual([], self.held_names(gid))                                                     # it does not come back
            self.assertNotIn("went_walled", self.store.get_grant(gid))
            self.wall("Home", True)
            self.assertEqual({}, self.why(gid))
            self.wall("Home", False)

    def test_a_list_of_zones_read_half_saved_drops_no_entry_and_grants_nothing_meanwhile(self):
        path = self.root / "System" / "context.md"
        whole = path.read_text()
        row = next(ln for ln in whole.splitlines(True) if ln.startswith("| Home |"))
        for half in (whole[:whole.index("| Home |")], whole.replace(row, "| Home | The ho"), whole.replace(row, "")):
            gid = self.fresh()
            for zone in ("Work", "Home"):
                self.assertTrue(self.zone(gid, zone, read=True)["ok"])
            with unittest.mock.patch.object(self.ctx, "SETTLED", 60):
                path.write_text(half)
                self.assertNotIn("Home", self.held_names(gid))
                self.assertFalse(self.rows(gid).get("Home", (False, False))[0])
                self.assertNotIn("Home", str(self.ctx.reach_of(self.root, self.store.get_grant(gid))["held"]))
                path.write_text(whole)
                self.assertEqual(["Home", "Work"], self.held_names(gid))
            path.write_text(half)                                                                          # saved for good: now it goes
            self.assertNotIn("Home", self.held_names(gid))
            path.write_text(whole)
            self.assertNotIn("Home", self.held_names(gid))

    def test_a_change_in_settings_on_a_half_saved_list_drops_no_old_entry(self):
        path = self.root / "System" / "context.md"
        whole = path.read_text()
        gid = self.fresh()
        self.assertTrue(self.zone(gid, "Vault", read=True)["ok"])
        with self.store.txn() as db:
            del db["grants"][gid]["zones"]["Vault"]["several"]                                             # the one zone of an older Garrick
        with unittest.mock.patch.object(self.ctx, "SETTLED", 60):
            path.write_text("".join(ln for ln in whole.splitlines(True) if not ln.startswith("| Vault |")))
            out = self.zone(gid, "Work", read=True)
            self.assertEqual((False, self.ctx.NOT_READ), (out["ok"], out["say"]))
            path.write_text(whole)
            self.assertEqual(["Vault"], self.held_names(gid))
            self.assertTrue(self.zone(gid, "Work", read=True)["ok"])
        self.assertEqual(["Vault", "Work"], self.held_names(gid))

    def two_from_before(self, name="Phone", zones=("Work", "Vault")):
        """A connection with two walled zones from a Garrick before `several`: it holds neither."""
        gid = self.fresh(name)
        for zone in zones:
            self.assertTrue(self.zone(gid, zone, read=True, write=True)["ok"])
        with self.store.txn() as db:
            for zone in zones:
                del db["grants"][gid]["zones"][zone]["several"]
        self.assertEqual([], self.held_names(gid))
        return gid

    def nothing_held(self, gid, say):
        grant = self.store.get_grant(gid)
        self.assertEqual([], self.ctx.live_zones(self.root, grant), say)
        reach = self.ctx.reach_of(self.root, grant)
        self.assertEqual(((), frozenset()), (reach["held"], reach["walls"]), say)
        self.assertEqual([], self.held_names(gid), say)
        self.assertEqual([], [z for z, on in self.rows(gid).items() if any(on)], say)
        out = self.call(self.server(gid), "places", {"zone": "Work"})
        self.assertEqual("new_context_required", out.get("error"), say)

    def halves(self, whole, *zones):
        """What an editor may have written of the list so far, each with one of `zones` or more of them missing."""
        for zone in zones:
            row = next(ln for ln in whole.splitlines(True) if ln.startswith("| %s |" % zone))
            yield "without %s's row" % zone, whole.replace(row, "")
            yield "cut before %s's row" % zone, whole[:whole.index(row)]
            yield "%s's row cut short" % zone, whole.replace(row, row[:len(zone) + 4])
        yield "empty", ""
        yield "no table yet", whole[:whole.index("## Zones")]

    def test_two_from_before_are_neither_held_while_the_list_lacks_one_of_them(self):
        path = self.root / "System" / "context.md"
        whole = path.read_text()
        gid = self.two_from_before()
        kept = self.store.get_grant(gid)["zones"]
        with unittest.mock.patch.object(self.ctx, "SETTLED", 60):
            for name, half in self.halves(whole, "Vault", "Work"):
                with self.subTest(name):
                    path.write_text(half)
                    self.nothing_held(gid, name)
                    self.assertEqual(kept, self.store.get_grant(gid)["zones"], "a list that is being saved took an entry out")
            path.write_text(whole)
            self.nothing_held(gid, "whole again")

    def test_a_folder_that_cannot_be_looked_at_leaves_no_other_one_held(self):
        gid = self.two_from_before()
        real = self.ctx.zone_marker
        with unittest.mock.patch.object(self.ctx, "zone_marker", lambda ws, zone: "" if zone == "Vault" else real(ws, zone)):
            self.nothing_held(gid, "Vault's folder cannot be read")
        self.nothing_held(gid, "and it can again")

    def test_a_zone_that_leaves_the_list_for_good_turns_on_no_other_and_locks_nothing(self):
        path = self.root / "System" / "context.md"
        whole = path.read_text()
        for name, half in list(self.halves(whole, "Vault"))[:1]:
            for after in ("Work", "Home", "Personal"):
                with self.subTest(after):
                    path.write_text(whole)
                    gid = self.two_from_before("Phone " + after)
                    path.write_text(half)                                                                  # and it is settled (SETTLED is 0 here)
                    self.nothing_held(gid, name)
                    self.assertTrue(self.zone(gid, after, read=True, write=True)["ok"])
                    self.assertEqual([after], self.held_names(gid))
                    path.write_text(whole)
                    self.assertEqual([after], self.held_names(gid))
                    self.assertTrue(self.zone(gid, "Vault", read=True)["ok"])
                    self.assertEqual(sorted([after, "Vault"]), self.held_names(gid))

    def test_a_connection_that_only_reads_loses_the_zone_that_left_the_list_and_no_other(self):
        """Its entries never carry `several`, and none of them is one from before."""
        path = self.root / "System" / "context.md"
        whole = path.read_text()
        for n, (zones, gone) in enumerate(((("Work", "Personal", "Vault"), "Vault"), (("Work", "Personal"), "Personal"), (("Work", "Home"), "Home"), (("Work", "Personal"), "Vault"))):
            with self.subTest("%s, without %s" % (", ".join(zones), gone)):
                gid = self.fresh("Reader %d" % n, "reader", ("read",))
                for zone in zones:
                    self.assertTrue(self.zone(gid, zone, read=True)["ok"])
                kept = {z: e for z, e in self.store.get_grant(gid)["zones"].items() if z != gone}
                left = sorted(z for z in zones if z != gone)
                try:
                    for of, half in self.halves(whole, gone):
                        path.write_text(half)
                        with unittest.mock.patch.object(self.ctx, "SETTLED", 60):                             # as it is being saved
                            self.held_names(gid)
                        path.write_text(whole)
                        self.assertEqual(sorted(zones), self.held_names(gid), of)
                    path.write_text(whole.replace(next(ln for ln in whole.splitlines(True) if ln.startswith("| %s |" % gone)), ""))
                    self.assertEqual(left, self.held_names(gid))                                             # and it is settled (SETTLED is 0 here)
                    self.assertEqual(left, sorted(z for z, on in self.rows(gid).items() if any(on)))
                finally:
                    path.write_text(whole)
                self.assertEqual(left, self.held_names(gid), "with the list whole again")
                self.assertEqual(kept, self.store.get_grant(gid)["zones"])

    def test_one_from_before_and_one_that_is_surely_gone(self):
        """One zone from before is held as it was, also beside an entry that is dead: its folder was made again."""
        gid = self.two_from_before()
        self.remake("Vault")
        self.assertEqual(["Work"], self.held_names(gid))
        path = self.root / "System" / "context.md"
        path.write_text("".join(ln for ln in path.read_text().splitlines(True) if not ln.startswith("| Vault |")))
        self.assertEqual(["Work"], self.held_names(gid))

    def test_a_list_saved_in_the_middle_of_a_change_in_settings_turns_on_nothing_else(self):
        path = self.root / "System" / "context.md"
        whole = path.read_text()
        half = "".join(ln for ln in whole.splitlines(True) if not ln.startswith("| Vault |"))
        real = self.ctx.zones
        for moment in range(1, 9):                                                                         # saved after the first look at the list, the second, and so on
            path.write_text(whole)
            gid = self.fresh("Phone %d" % moment)
            for zone in ("Work", "Vault"):
                self.assertTrue(self.zone(gid, zone, read=True)["ok"])
            with self.store.txn() as db:
                for zone in ("Work", "Vault"):
                    del db["grants"][gid]["zones"][zone]["several"]                                         # two zones of an older Garrick: it holds neither
            self.assertEqual([], self.held_names(gid))
            looks = []

            def zones(ws):
                got = real(ws)
                looks.append(1)
                if len(looks) == moment:
                    path.write_text(half)
                return got
            with unittest.mock.patch.object(self.ctx, "SETTLED", 60), unittest.mock.patch.object(self.ctx, "zones", zones):
                self.zone(gid, "Home", read=True)
            path.write_text(whole)
            self.assertLessEqual(set(self.held_names(gid)), {"Home"}, moment)

    def test_the_reach_is_the_same_with_and_without_the_reason(self):
        for kind, classes in (("", ("read", "write")), ("reader", ("read",))):
            gid = self.fresh("Phone", kind, classes)
            for zone in ("Work", "Home"):
                self.assertTrue(self.zone(gid, zone, read=True)["ok"])
            self.wall("Home", True)
            self.held_names(gid)
            grant = self.store.get_grant(gid)
            self.assertEqual({"Home": self.ctx.zone_marker(self.root, "Home")}, grant["went_walled"])
            bare = {k: v for k, v in grant.items() if k != "went_walled"}
            every = dict(bare, went_walled={z: self.ctx.zone_marker(self.root, z) for z in WALLED + ("Home",)})
            for other in (bare, every):
                self.assertEqual(self.ctx.reach_of(self.root, grant), self.ctx.reach_of(self.root, other))
                self.assertEqual(["Work"], self.ctx.live_zones(self.root, other))
            self.assertNotIn("Home", str(self.ctx.reach_of(self.root, grant)))
            with_it = self.ctx.session_for(self.root, gid)
            with self.store.txn() as db:
                del db["grants"][gid]["went_walled"]
            without = self.ctx.session_for(self.root, gid)
            self.assertEqual((with_it, with_it.reach_id(), with_it.within("Work")), (without, without.reach_id(), without.within("Work")))
            self.assertFalse(with_it.zone_allowed("Home"))
            if not kind:
                with self.assertRaises(ValueError):
                    with_it.within("Home")
            self.assertNotIn("Home", old.session_for(self.ctx, self.store, self.root, gid)["readable"])
            self.wall("Home", False)

    def test_one_turned_on_while_walled_still_counts_once_it_is_open(self):
        self.wall("Home", True)
        gid = self.fresh()
        self.assertTrue(self.zone(gid, "Home", read=True)["ok"])
        self.wall("Home", False)
        self.assertEqual(["Home"], self.held_names(gid))
        self.wall("Home", True)                                                                           # the owner read the notice for it
        self.assertEqual(["Home"], self.held_names(gid))

    def test_an_older_garrick_takes_the_entry_of_an_open_zone_for_none(self):
        gid = self.fresh()
        self.assertTrue(self.zone(gid, "Home", read=True, write=True)["ok"])
        self.wall("Home", True)
        self.assertNotIn("Home", old.session_for(self.ctx, self.store, self.root, gid)["readable"])


class TheZonesItHadBefore(Entries):
    """Decision 4: a connection from before 0.110.0 gets an entry for each open zone, once."""

    def before(self, name="Old", kind="", classes=("read", "write"), zones=()):
        gid = self.fresh(name, kind, classes)
        with self.store.txn() as db:
            g = db["grants"][gid]
            g.pop("carried", None)
            g["zones"] = {z: {"read": DAY, "write": DAY, "marker": self.ctx.zone_marker(self.root, z), "several": True} for z in zones}
        return gid

    def test_each_keeps_the_open_zones_with_the_write_it_had(self):
        self.add_zone("Yard")
        phone, look = self.before(zones=("Work",)), self.before("Look", classes=("read",))
        reader = self.before("Reader", "reader", ("read",))
        self.assertEqual(3, self.ctx.carry_over(self.root))
        self.assertEqual({"Home": (True, True), "Yard": (True, True), "Work": (True, True), "Personal": (False, False), "Vault": (False, False)}, self.rows(phone))
        for gid in (look, reader):
            self.assertEqual({"Home": (True, False), "Yard": (True, False), "Work": (False, False), "Personal": (False, False), "Vault": (False, False)}, self.rows(gid))
        self.assertEqual(0, self.ctx.carry_over(self.root))

    def test_it_is_done_once_so_a_zone_turned_off_stays_off_and_a_later_one_does_not_come(self):
        gid = self.before()
        self.assertEqual(["Home"], self.held_names(gid))                                                       # its own request does it, when nothing did before
        self.assertTrue(self.zone(gid, "Home")["ok"])
        self.add_zone("Yard")
        self.assertEqual(0, self.ctx.carry_over(self.root))
        self.assertEqual([], self.held_names(gid))

    def test_the_first_change_in_settings_keeps_the_other_open_zones(self):
        self.add_zone("Yard")
        gid = self.before()
        self.assertTrue(self.zone(gid, "Yard")["ok"])
        self.assertEqual(["Home"], self.held_names(gid))

    def test_nothing_is_written_when_the_zones_or_one_marker_cannot_be_read_and_the_next_look_tries_again(self):
        self.add_zone("Yard")
        gid = self.before()
        kept = self.store.peek()["grants"][gid]
        real = self.ctx.zone_marker
        with unittest.mock.patch.object(self.ctx, "zone_marker", side_effect=lambda ws, z: "" if z == "Yard" else real(ws, z)):
            self.assertEqual([], self.held_names(gid))
        with unittest.mock.patch.object(self.ctx, "zones", return_value=[]):
            self.assertEqual([], self.held_names(gid))
        self.assertEqual(kept, self.store.peek()["grants"][gid])
        self.assertEqual(["Home", "Yard"], self.held_names(gid))

    def test_a_zone_with_no_folder_or_on_a_disk_with_no_creation_time_holds_up_no_other(self):
        gid, second = self.before(zones=("Work",)), self.before("Second")
        path = self.root / "System" / "context.md"
        row = "| Home | The house | | open |\n"
        path.write_text(path.read_text().replace(row, row + "| Ghost | No folder | | open |\n"))
        self.assertEqual(["Home", "Work"], self.held_names(gid))
        self.assertTrue(self.zone(gid, "Vault", read=True)["ok"])
        (self.root / "Zones" / "Ghost").mkdir()
        self.assertEqual(["Home", "Vault", "Work"], self.held_names(gid))
        self.add_zone("Yard")
        real, none = self.ctx.zone_marker, self.ctx.keeps_no_birth_time
        with unittest.mock.patch.object(self.ctx, "zone_marker", side_effect=lambda ws, z: "" if z == "Yard" else real(ws, z)), \
                unittest.mock.patch.object(self.ctx, "keeps_no_birth_time", side_effect=lambda ws, z: z == "Yard" or none(ws, z)):
            self.assertEqual(["Ghost", "Home"], self.held_names(second))

    def test_while_the_carry_is_owed_a_zone_is_turned_off_but_none_on_and_nothing_is_lost(self):
        """One folder that cannot be read never makes the loss final, and never shuts the owner out: a zone goes off and a connection is revoked."""
        self.add_zone("Yard")
        gid = self.before(zones=("Work",))
        real = self.ctx.zone_marker
        with unittest.mock.patch.object(self.ctx, "zone_marker", side_effect=lambda ws, z: "" if z == "Yard" else real(ws, z)):
            for zone in ("Vault", "Home"):
                out = self.zone(gid, zone, read=True)
                self.assertFalse(out["ok"], zone)
                self.assertIn("The folder of Yard could not be read", out["say"])
            self.assertFalse(self.zone(gid, "Home")["ok"])                                                 # it is not off for good yet, so the answer does not say so
            self.assertTrue(self.zone(gid, "Work")["ok"])
            self.assertEqual([], self.held_names(gid))
            other = self.before("Other")
            self.assertTrue(self.act.run(self.root, {"action": "revoke", "grant": other})["ok"])
        self.assertEqual(["Home", "Yard"], self.held_names(gid))
        self.assertTrue(self.zone(gid, "Vault", read=True)["ok"])

    def test_a_folder_that_is_away_with_its_disk_is_not_one_that_is_not_there(self):
        gid = self.before()
        link = self.root / "Zones" / "Yard"
        self.add_zone("Yard")
        link.rename(self.root / "yard-disk")
        link.symlink_to(self.root / "yard-disk")
        (self.root / "yard-disk").rename(self.root / "away")
        self.assertEqual([], self.held_names(gid))
        (self.root / "away").rename(self.root / "yard-disk")
        self.assertEqual(["Home", "Yard"], self.held_names(gid))

    def test_a_list_of_zones_that_is_empty_or_saved_a_moment_ago_is_not_recorded_as_done(self):
        gid, path = self.before(), self.root / "System" / "context.md"
        whole = path.read_text()
        with unittest.mock.patch.object(self.ctx, "SETTLED", 60, create=True):
            path.write_text(whole[:whole.index("| Home |")])
            self.assertEqual([], self.held_names(gid))
            self.assertFalse(self.zone(gid, "Vault", read=True)["ok"])
            path.write_text(whole)
            self.wall("Home", True)                                                                        # no open zone in it, and it is not settled
            self.assertEqual([], self.held_names(gid))
        path.write_text(whole[:whole.index("| Zone |")])
        self.assertEqual([], self.ctx.zones(self.root))
        self.assertEqual([], self.held_names(gid))
        self.assertIn(gid, self.store.uncarried())
        path.write_text(whole)
        self.assertEqual(["Home"], self.held_names(gid))

    def test_with_every_zone_walled_at_the_update_one_opened_later_does_not_come(self):
        gid = self.before(zones=("Work",))
        self.wall("Home", True)
        self.ctx.carry_over(self.root)                                                                     # as the service does when it starts
        self.assertNotIn(gid, self.store.uncarried())
        self.wall("Home", False)
        self.assertEqual(["Work"], self.held_names(gid))
        self.assertTrue(self.zone(gid, "Home", read=True)["ok"])                                           # by the owner's hand, as any other
        self.assertEqual(["Home", "Work"], self.held_names(gid))

    def test_an_open_zone_with_no_folder_at_the_update_does_not_come_when_it_gets_one(self):
        gid, path = self.before(), self.root / "System" / "context.md"
        self.wall("Home", True)
        row = "| Home | The house |"
        path.write_text(path.read_text().replace(row, "| Ghost | No folder | | open |\n" + row))
        self.ctx.carry_over(self.root)
        self.assertNotIn(gid, self.store.uncarried())
        (self.root / "Zones" / "Ghost").mkdir()
        self.assertEqual({"Ghost": False}, {z["zone"]: z["walled"] for z in self.ctx.zones(self.root) if z["zone"] == "Ghost"})
        self.assertEqual([], self.held_names(gid))

    def test_with_every_zone_walled_the_owner_still_turns_one_on(self):
        gid = self.before()
        self.wall("Home", True)
        self.assertTrue(self.zone(gid, "Work", read=True)["ok"])
        self.assertEqual(["Work"], self.held_names(gid))

    def test_a_yes_given_with_the_notice_stands_when_the_zone_is_open_at_the_update(self):
        gid = self.before(zones=("Vault", "Work"))
        self.wall("Vault", False)
        self.assertEqual(["Home", "Vault", "Work"], self.held_names(gid))
        self.wall("Vault", True)
        self.assertEqual(["Home", "Vault", "Work"], self.held_names(gid))

    def test_a_write_that_the_notice_was_never_shown_for_does_not_outlive_the_open_zone(self):
        gid = self.before(zones=("Vault",))
        with self.store.txn() as db:
            db["grants"][gid]["zones"]["Vault"]["write"] = ""
        self.wall("Vault", False)
        self.assertEqual((True, True), self.rows(gid)["Vault"])                                            # what it does today, while it is open
        self.wall("Vault", True)
        self.assertEqual((False, False), self.rows(gid)["Vault"])

    def test_of_two_walled_ones_from_before_several_the_update_makes_neither_one_of_the_several(self):
        gid = self.before(zones=("Vault", "Work"))
        with self.store.txn() as db:
            for entry in db["grants"][gid]["zones"].values():
                del entry["several"]
        self.wall("Vault", False)
        self.assertEqual(["Home", "Vault", "Work"], self.held_names(gid))                                  # what v0.109.0 reached at that moment
        self.wall("Vault", True)
        self.assertEqual(["Home", "Work"], self.held_names(gid))                                           # never two walled ones: Vault came as an open zone
        self.assertEqual((False, False), self.rows(gid)["Vault"])

    def test_two_at_once_write_it_once(self):
        gid, start, done = self.before(), threading.Barrier(6), []

        def run():
            start.wait(20)
            done.append(self.ctx.carry_over(self.root))
        threads = [threading.Thread(target=run) for _ in range(6)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(60)
        self.assertEqual(1, sum(done))
        self.assertEqual(["Home"], self.held_names(gid))

    def test_a_revoked_one_and_a_store_that_does_not_read_are_left_as_they_are(self):
        gid = self.before()
        self.store.revoke(gid)
        self.assertEqual(0, self.ctx.carry_over(self.root))
        self.assertNotIn("Home", (self.store.peek()["grants"].get(gid) or {}).get("zones") or {})
        path = next(p for p in self.remote.rglob("auth.json"))
        path.write_text("{broken")
        self.assertEqual(0, self.ctx.carry_over(self.root))
        self.assertEqual("{broken", path.read_text())

    def test_the_service_and_settings_do_it(self):
        source = (REPO / "extras" / "remote" / "service.py").read_text()
        self.assertLess(source.index("ctx.carry_over(ws)"), source.index("def build(") + 4000)
        gid = self.before()
        with unittest.mock.patch.object(self.ctx, "session_for", side_effect=AssertionError):
            card = next(g for g in mod("state").view(self.root)["grants"] if g["id"] == gid)
        self.assertEqual({"Home"}, {z["zone"] for z in card["zones"] if z["read"]})


class AChatWithNoZone(Entries):
    def test_every_tool_but_the_three_gets_the_question_a_new_one_too_and_its_code_does_not_run(self):
        ran, gid = [], self.grant(held=("Work", "Home"))
        run = registry.Runner(lambda ctx: self.ctx.session_for(self.root, gid))
        handle = self.ctx.session_for(self.root, gid).new_handle()
        for name in common.WRITE_TOOLS + ("thread_state", "owed", "list_files", "read_file", "a_tool_of_tomorrow"):
            made = asyncio.run(run.run(None, name, handle, lambda s: ran.append(name) or {"text": "ran"}))
            self.assertTrue(made.is_error, name)
            self.assertEqual({"error": "choose_zone", "say": "Which zone should this chat work in: Home or Work? When the owner has said it, call places with its name."},
                             said(made), name)
        self.assertEqual([], ran)
        self.assertEqual(("places", "search", "read", "browse"), registry.WITHOUT_A_ZONE)

    def test_the_question_names_the_zones_it_holds_and_no_other(self):
        for held, words in ((("Work",), "Should it work in Work?"), ((), "holds no zone. The owner turns one on at the Mac, in Settings"),
                            (("Work", "Vault", "Home"), "Home, Vault or Work?")):
            text = self.call(self.server(self.grant("+".join(held) or "None", held=held)), "places")["text"]
            self.assertIn(words, text)
            for zone in WALLED + ("Home",):
                self.assertEqual(zone in held, zone in text, (held, zone))

    def test_search_and_read_give_the_library_and_the_docs_and_nothing_of_a_zone(self):
        write(self.root / "System" / "garrick-docs" / "walls.md", "# Walls\n\nA pallet of words about walls.\n")
        for held in ((), ("Work", "Home")):
            server = self.server(self.grant("+".join(held) or "None", held=held))
            h = self.chat(server)
            out = self.call(server, "search", {"words": "pallet"}, h)
            ids = IDS.findall(out["text"])
            self.assertTrue(ids, out)
            self.assertIn("Library", out["text"])
            for word in ("Acme", "Birch", "Meeting", "Thread", "HOMEMARK", "VAULTMARK"):
                self.assertNotIn(word, out["text"])
            for i in ids:
                self.assertNotEqual({"text": common.NOT_GIVEN}, self.call(server, "read", {"id": i}, h))
            for more in ({"kind": "meetings"}, {"kind": "threads"}, {"place": "Home"}):
                self.assertEqual("choose_zone", self.call(server, "search", dict(more, words="pallet"), h).get("error"), more)

    def test_an_id_from_a_zone_is_not_read_before_the_chat_chose_it(self):
        server = self.server(self.grant(held=("Work", "Home")))
        mine = self.ids(server, self.chat(server, "Home"))
        self.assertTrue(mine)
        for start in (None, "Work"):
            self.assertEqual({"text": common.NOT_GIVEN}, self.call(server, "read", {"id": mine[0]}, self.chat(server, start)))

    def test_a_near_name_gets_a_hint_from_the_zones_it_holds_only(self):
        server = self.server(self.grant(held=("Work", "Personal")))
        plain = "This connection holds no zone of that name. The owner turns zones on at the Mac, in Settings, Remote access."
        for asked, hint in (("Persnal", " Did you mean Personal?"), ("Wrk", " Did you mean Work?"), ("person", " Did you mean Personal?"),
                            ("Vaullt", ""), ("Hom", ""), ("Attic", "")):
            self.assertEqual({"error": common.NEW_REACH, "say": plain + hint}, self.call(server, "places", {"zone": asked}), asked)

    def test_a_zone_it_does_not_hold_and_a_name_that_is_none_get_one_answer_from_every_tool(self):
        server = self.server(self.grant(held=("Work", "Personal")))
        h = self.chat(server, "Work")
        for name, args in (("places", lambda z: {"zone": z}), ("thread_state", lambda z: {"place": z}), ("thread_state", lambda z: {"place": z + "/Cellar"}),
                           ("thread_state", lambda z: {"place": z + "/Cellar/Rack"}), ("search", lambda z: {"words": "pallet", "place": z}),
                           ("list_files", lambda z: {"place": z + "/Cellar"}), ("prepare", lambda z: {"verb": "todo-add", "zone": z, "text": "x"}),
                           ("check_name", lambda z: {"zone": z, "kind": "project", "name": "Maple"}),
                           ("save", lambda z: {"zone": z, "operation_id": "a-save-0001", "changes": [{"verb": "todo-add", "text": "x"}]})):
            real, made_up = (self.call(server, name, args(z), h) for z in ("Vault", "Attic"))
            self.assertEqual(made_up, real, name)
            self.assertNotIn("handle", real, name)

    def test_a_search_with_no_zone_says_that_it_looked_in_no_zone(self):
        server = self.server(self.grant(held=("Work", "Home")))
        h = self.chat(server)
        for words in ("pallet", "zzzznothing"):
            text = self.call(server, "search", {"words": words}, h)["text"]
            self.assertTrue(text.startswith("This chat has no zone yet, so this looked in the library and Garrick's docs only. Which zone should this chat work in: Home or Work?"), text)
        self.assertNotIn("no zone yet", self.call(server, "search", {"words": "pallet"}, self.chat(server, "Home"))["text"])


class OneOpenZoneAtATime(Entries):
    """An open zone is in no answer of a chat in another zone: its threads, its to-dos and its meetings."""

    def setUp(self):
        super().setUp()
        self.add_zone("Yard")
        for zone, mark in (("Home", "HOMEMEET"), ("Yard", "YARDMEET"), ("Work", "WORKMEET")):
            for n in range(6):
                write(self.root / "Wikis/Meetings/wiki/sources" / ("2604%02d-%s-call.md" % (n + 1, zone.lower())),
                      "---\ntitle: %s call %d\ndate: 2026-04-%02d\nzone: %s\nparties: []\n---\n%s pallet talk.\n" % (zone, n, n + 1, zone, mark))
        self.gid = self.grant(held=("Work", "Home"))
        self.put(self.gid, ("Work",))
        mark = self.ctx.zone_marker(self.root, "Yard")
        with self.store.txn() as db:
            db["grants"][self.gid]["zones"]["Yard"] = {"read": DAY, "write": DAY, "marker": "", "open_marker": mark, "several": True}
        self.srv = self.server(self.gid)

    def test_no_search_of_one_zone_holds_a_record_or_a_number_of_another(self):
        marks = {"Home": ("HOMEMARK", "HOMEMEET", "Cedar"), "Yard": ("YARDMARK", "YARDMEET", "Shed"), "Work": ("Acme", "WORKMEET")}
        for zone in marks:
            h = self.chat(self.srv, zone)
            for more in ({}, {"kind": "meetings"}, {"kind": "threads"}, {"order": "newest"}):
                text = self.call(self.srv, "search", dict(more, words="pallet"), h)["text"]
                for far in marks:
                    for word in marks[far]:
                        if far != zone:
                            self.assertNotIn(word, text, (zone, far, more))
                if more.get("kind") == "meetings":
                    self.assertIn(marks[zone][1], text)
            owed = self.call(self.srv, "owed", {}, h)["text"]
            for far in marks:
                if far != zone:
                    self.assertNotIn(marks[far][0], owed, (zone, far))

    def test_the_answer_is_the_same_with_and_without_the_other_zones_records(self):
        h = self.chat(self.srv, "Home")
        ask = {"words": "pallet", "kind": "meetings", "order": "newest"}
        strip = lambda t: IDS.sub("", t)
        first = strip(self.call(self.srv, "search", ask, h)["text"])
        for p in (self.root / "Wikis/Meetings/wiki/sources").glob("*-yard-call.md"):
            p.unlink()
        self.assertEqual(first, strip(self.call(self.srv, "search", ask, h)["text"]))

    def test_a_page_moved_to_another_zone_since_it_was_found_is_not_read(self):
        h = self.chat(self.srv, "Home")
        found = self.call(self.srv, "search", {"words": "pallet", "kind": "meetings"}, h)["text"]
        first = IDS.findall(found)[0]
        self.assertIn("HOMEMEET", self.call(self.srv, "read", {"id": first}, h)["text"])
        for p in (self.root / "Wikis/Meetings/wiki/sources").glob("*-home-call.md"):
            p.write_text(p.read_text().replace("zone: Home", "zone: Yard"))
        self.assertNotIn("HOMEMEET", self.call(self.srv, "read", {"id": first}, h)["text"])

    def test_every_tool_that_names_another_open_zone_is_told_to_change(self):
        h = self.chat(self.srv, "Work")
        for name, args in (("thread_state", {"place": "Home/Cedar"}), ("list_files", {"place": "Home/Cedar"}), ("search", {"words": "pallet", "place": "Home"}),
                           ("check_name", {"zone": "Home", "kind": "project", "name": "Maple"}), ("prepare", {"verb": "todo-add", "zone": "Home", "text": "x"}),
                           ("save", {"zone": "Home", "operation_id": "a-save-0001", "changes": [{"verb": "todo-add", "text": "x"}]})):
            out = self.call(self.srv, name, args, h)
            self.assertEqual("change_zone", out.get("error"), (name, out))
            for word in BEHIND["Home"]:
                self.assertNotIn(word, json.dumps(out), name)
        self.assertEqual({"text": common.NOT_THERE}, self.call(self.srv, "thread_state", {"place": "Cedar"}, h))


class TheReadServer(Entries):
    """zone_reads.py: Ask's read server with no zone, asked past the tools that would not ask it these."""

    def test_the_public_server_gives_no_zone_whatever_it_is_asked(self):
        r = reads.Reads(self.ctx.session_for(self.root, self.grant()))
        for tool, args in (("places", {}), ("places", {"zone": "Home"}), ("owed", {}), ("thread_state", {"place": "Kitchen"}), ("search", {"words": "pallet"}),
                           ("search", {"words": "pallet", "kind": "threads"}), ("search", {"words": "pallet", "kind": "meetings"}),
                           ("search", {"words": "pallet", "kind": "library", "place": "Home"})):
            text, _ = r.conv_call(reads.PUBLIC, tool, args)
            self.assertNotEqual("That did not work.", text, (tool, args))
            for word in ("Acme", "Birch", "Cedar", "Kitchen", "Cellar", "Home", "Work"):
                self.assertNotIn(word, text, (tool, args))


    def test_the_button_for_a_change_is_not_given_in_a_zone_either(self):
        r = reads.Reads(self.ctx.session_for(self.root, self.grant(held=("Work",))).within("Work"))
        text, _ = r.conv_call("Work", "propose", {"verb": "todo-add", "zone": "Work", "text": "x"})
        self.assertEqual("Name the project or thread you mean.", text)


class Switches(Entries):
    """switches.py: what the owner lets one connection do besides its zones."""
    ROW = {"key": "seeded", "title": "Do the seeded thing", "detail": "What it gives away.", "kinds": ("write",)}

    def setUp(self):
        super().setUp()
        self.sw = mod("switches")
        self.gid = self.fresh()

    def seeded(self):
        return unittest.mock.patch.object(self.sw, "ROWS", [self.ROW])

    def card(self, gid):
        return next(g for g in mod("state").view(self.root)["grants"] if g["id"] == gid)

    def test_it_is_off_until_the_owner_turns_it_on_and_counts_at_the_next_look(self):
        with self.seeded():
            self.assertFalse(self.sw.on(self.gid, "seeded"))
            self.assertEqual([dict({k: self.ROW[k] for k in ("key", "title", "detail")}, says=self.ROW["detail"], on=False, cannot="")], self.card(self.gid)["switches"])
            self.assertTrue(self.act.run(self.root, {"action": "switch", "grant": self.gid, "name": "seeded", "on": True, "acknowledged": True})["ok"])
            self.assertTrue(self.sw.on(self.gid, "seeded"))
            self.assertTrue(self.card(self.gid)["switches"][0]["on"])
            self.assertTrue(self.act.run(self.root, {"action": "switch", "grant": self.gid, "name": "seeded", "on": False})["ok"])
            self.assertFalse(self.sw.on(self.gid, "seeded"))

    def test_a_request_that_does_not_say_the_warning_was_read_turns_nothing_on(self):                                   # #1072: an app from before 0.116.0
        got = self.act.run(self.root, {"action": "switch", "grant": self.gid, "name": "files", "on": True})
        self.assertEqual({"ok": False, "say": self.act.READ_FIRST}, got)
        self.assertFalse(self.sw.on(self.gid, "files"))
        for line in self.sw.ROWS:                                                    # each says in one short sentence what it gives away, and all of it before it is on
            self.assertTrue(line["says"] and len(line["says"]) < 240 and len(line["detail"]) > len(line["says"]), line["key"])
            self.assertTrue(self.act.run(self.root, {"action": "switch", "grant": self.gid, "name": line["key"], "on": True, "acknowledged": True})["ok"])
            self.assertTrue(self.act.run(self.root, {"action": "switch", "grant": self.gid, "name": line["key"], "on": True})["ok"], "it was on already")
            self.assertTrue(self.act.run(self.root, {"action": "switch", "grant": self.gid, "name": line["key"], "on": False})["ok"])

    def test_it_is_off_for_what_cannot_be_read_a_revoked_one_a_wrong_kind_and_a_key_that_is_not_there(self):
        reader = self.fresh("Reader", "reader", ("read",))
        with self.seeded():
            self.assertFalse(self.act.run(self.root, {"action": "switch", "grant": reader, "name": "seeded", "on": True})["ok"])
            self.assertEqual(self.sw.NOT_FOR, self.card(reader)["switches"][0]["cannot"])
            self.assertEqual("This connection only reads, so it cannot give work to a session.", self.sw.not_for({"kinds": ("write",), "cannot": "This connection only reads, so it cannot give work to a session."}))
            for bad in ({"name": "other", "on": True}, {"name": "seeded", "on": "yes"}, {"on": True}, {"name": "seeded"}):
                self.assertFalse(self.act.run(self.root, dict(bad, action="switch", grant=self.gid))["ok"], bad)
            self.assertTrue(self.sw.put(self.gid, "seeded", True))
            path = self.remote / "switches.json"
            self.assertEqual(0o600, path.stat().st_mode & 0o777)
            kept = path.read_text()
            path.write_text("{broken")
            self.assertFalse(self.sw.on(self.gid, "seeded"))
            path.write_text(kept)
            self.assertTrue(self.sw.on(self.gid, "seeded"))
            self.store.revoke(self.gid)
            self.assertFalse(self.sw.on(self.gid, "seeded"))
        self.assertFalse(self.sw.on(self.gid, "seeded"))

    def test_the_switch_for_files_says_of_each_kind_what_it_gives_it_and_no_more(self):
        looks, reader = self.fresh("Looks", classes=("read",)), self.fresh("Reader", "reader", ("read",))
        rows = {gid: next(r for r in self.card(gid)["switches"] if r["key"] == "files") for gid in (self.gid, looks, reader)}
        self.assertEqual("Save whole files, and give links to files", rows[self.gid]["title"])
        self.assertIn("save a file it made", rows[self.gid]["detail"])
        for gid in (looks, reader):
            self.assertEqual(("Give links to files", ""), (rows[gid]["title"], rows[gid]["cannot"]))
            for word in ("save", "write", "send"):
                self.assertNotIn(word, rows[gid]["detail"])
        for r in rows.values():
            self.assertEqual(2, len(r["detail"].split(". ")), r["detail"])
            self.assertIn("whoever has it can use it while it works, and the wall check does not read inside", r["detail"])

    def test_the_reason_fits_the_kind_that_it_is_not_for(self):
        with unittest.mock.patch.object(self.sw, "ROWS", [dict(self.ROW, kinds=("reader",))]):
            self.assertEqual("This is only for a connection that only reads.", self.card(self.gid)["switches"][0]["cannot"])

    def test_with_no_line_in_the_list_there_is_no_such_part_on_the_card(self):
        self.assertEqual([("write",)], [r["kinds"] for r in self.sw.ROWS if r["key"] == "work"])       # its line came with #1018
        with unittest.mock.patch.object(self.sw, "ROWS", []):
            self.assertEqual([], self.card(self.gid)["switches"])

    def test_no_tool_turns_one_on(self):
        for p in (REPO / "extras" / "remote" / "tools").rglob("*.py"):
            self.assertNotIn("switches.put", p.read_text(), p.name)


if __name__ == "__main__":
    unittest.main()
