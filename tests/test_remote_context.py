"""Remote access: one reach for each client, set on the Mac (#698).

    cd tests && python3 -m unittest test_remote_context

The default reach is Knowledge and Garrick's docs. A zone joins only through Settings, by name, reads and writes apart, with the day, and a
walled one after the notice (#1014). A handle keeps a chat to the reach it was made under. Standard library only.
"""
from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "extras" / "remote" / "tests"))

from remote_fixture import EXTRA, RemoteCase, mod  # noqa: E402


class Case(RemoteCase):
    def setUp(self):
        super().setUp()
        self.ctx = mod("context")
        was, self.ctx.SETTLED = self.ctx.SETTLED, 0             # the fixture writes the list of zones a moment before each look
        self.addCleanup(setattr, self.ctx, "SETTLED", was)
        self.act = mod("settings_actions")
        self.turn_on()

    def grant(self, classes=("read", "write"), name="Phone", kind=""):
        return self.store.create_grant("client-" + name, name, list(classes), None, kind)

    def session(self, gid):
        return self.ctx.session_for(self.ws, gid)

    def chat(self, gid, zone):
        """The session of a chat in this zone where the connection holds it, and of a chat in none where it does not."""
        s = self.session(gid)
        return s.within(s.holds(zone))

    def zone(self, gid, zone, read=False, write=False, ack=True):
        return self.act.run(self.ws, {"action": "zone", "grant": gid, "zone": zone, "read": read, "write": write, "acknowledged": ack})


class Defaults(Case):
    def test_a_fresh_grant_reaches_knowledge_and_the_docs_and_no_zone(self):
        s = self.session(self.grant())
        self.assertEqual(set(s.readable), {"Knowledge", "docs"})
        self.assertEqual((set(s.writable), s.held), (set(), ()))
        for walled in ("Work", "Vault", "Home", "Garden"):
            self.assertFalse(s.zone_allowed(walled))
            self.assertFalse(s.zone_allowed(walled, write=True))

    def test_the_zone_flags_come_from_the_workspaces_own_zone_function(self):
        self.assertEqual({z["zone"]: z["walled"] for z in self.ctx.zones(self.ws)}, {"Work": True, "Home": False, "Garden": False, "Vault": True})
        src = (EXTRA / "context.py").read_text()
        self.assertIn("load_context", src)
        self.assertNotIn("context.md", src.replace("`System/context.md`", ""))        # it names the file only in prose

    def test_a_zone_no_flag_names_is_walled_and_a_zone_that_changes_to_walled_leaves_the_reach(self):
        gid = self.grant()
        self.assertTrue(self.zone(gid, "Garden", read=True, ack=False)["ok"])
        self.assertTrue(self.chat(gid, "Garden").zone_allowed("Garden"))
        text = (self.ws / "System" / "context.md").read_text().replace("| Garden | Things of garden | no |", "| Garden | Things of garden | yes |")
        (self.ws / "System" / "context.md").write_text(text)
        self.assertFalse(self.chat(gid, "Garden").zone_allowed("Garden"))

    def test_no_zone_function_means_no_zone(self):
        (self.ws / "System" / "tools").unlink()
        self.assertEqual(self.ctx.zones(self.ws), [])
        s = self.session(self.grant())
        self.assertEqual(set(s.readable), {"Knowledge", "docs"})
        self.assertEqual(set(s.writable), set())

    def test_the_class_decides_before_the_zone(self):
        gid = self.grant(classes=("read",))
        self.assertFalse(self.zone(gid, "Home", read=True, write=True)["ok"])
        self.assertTrue(self.zone(gid, "Home", read=True)["ok"])
        s = self.chat(gid, "Home")
        self.assertTrue(s.zone_allowed("Home"))
        self.assertFalse(s.zone_allowed("Home", write=True))

    def test_knowledge_and_docs_are_never_writable(self):
        s = self.session(self.grant())
        self.assertTrue(s.zone_allowed("Knowledge") and s.zone_allowed("docs"))
        self.assertFalse(s.zone_allowed("Knowledge", write=True) or s.zone_allowed("docs", write=True))

    def test_a_name_that_is_not_a_plain_zone_name_says_no(self):
        s = self.session(self.grant())
        for odd in (None, "", " ", 7, ["Home"], "../Work", "Home/../Work", "Work", "Zones/Work", "Home\x00", "<no zone>"):
            self.assertFalse(s.zone_allowed(odd), repr(odd))

    def test_a_grant_that_is_gone_or_revoked_has_no_session(self):
        gid = self.grant()
        self.store.revoke(gid)
        with self.assertRaises(ValueError):
            self.session(gid)
        with self.assertRaises(ValueError):
            self.session("g-000000000000")


class Walled(Case):
    def test_a_walled_zone_joins_by_name_with_the_notice_acknowledged_and_the_day_recorded(self):
        gid = self.grant()
        refused = self.zone(gid, "Work", read=True, ack=False)
        self.assertFalse(refused["ok"])
        self.assertFalse(self.chat(gid, "Work").zone_allowed("Work"))
        done = self.zone(gid, "work", read=True)                                   # the name is matched without regard to case
        self.assertTrue(done["ok"], done)
        self.assertTrue(self.chat(gid, "Work").zone_allowed("Work"))
        self.assertFalse(self.chat(gid, "Work").zone_allowed("Work", write=True))      # reads and writes are separate
        row = [r for r in self.ctx.reach_rows(self.ws, gid) if r["zone"] == "Work"][0]
        self.assertEqual((row["walled"], row["read"], row["write"]), (True, True, False))
        self.assertRegex(row["since"], r"^\d{4}-\d\d-\d\d$")

    def test_writes_are_a_second_choice_and_need_the_grant_to_write(self):
        gid = self.grant()
        self.zone(gid, "Work", read=True)
        self.assertTrue(self.zone(gid, "Work", read=True, write=True)["ok"])
        self.assertTrue(self.chat(gid, "Work").zone_allowed("Work", write=True))
        reader = self.grant(classes=("read",), name="Tablet")
        out = self.zone(reader, "Work", read=True, write=True)
        self.assertFalse(out["ok"])
        self.assertFalse(self.chat(reader, "Work").zone_allowed("Work"))             # nothing was half done

    def test_turning_a_zone_off_takes_it_out_and_leaves_the_others(self):
        gid = self.grant()
        self.assertTrue(self.zone(gid, "Work", read=True)["ok"])
        self.assertTrue(self.zone(gid, "Vault", read=True)["ok"])
        self.assertTrue(self.zone(gid, "Work", read=False, write=False, ack=False)["ok"])        # turning off needs no notice
        self.assertFalse(self.chat(gid, "Work").zone_allowed("Work"))
        self.assertTrue(self.chat(gid, "Vault").zone_allowed("Vault"))                                  # and the other one is as it was
        self.assertTrue(self.zone(gid, "Work", read=True)["ok"])

    def test_the_action_takes_only_zones_known_to_the_workspace(self):
        gid = self.grant()
        self.assertFalse(self.zone(gid, "Nowhere", read=True)["ok"])
        self.assertFalse(self.zone(gid, "../Work", read=True)["ok"])
        self.assertFalse(self.zone("g-nope", "Work", read=True)["ok"])
        self.assertFalse(self.zone("", "Work", read=True)["ok"])

    def test_two_grants_with_different_reach_see_only_their_own(self):
        a, b = self.grant(name="Phone"), self.grant(name="Tablet")
        self.zone(a, "Work", read=True)
        self.zone(b, "Vault", read=True)
        sa, sb = self.chat(a, "Work"), self.chat(b, "Vault")
        self.assertTrue(sa.zone_allowed("Work") and not sa.zone_allowed("Vault"))
        self.assertTrue(sb.zone_allowed("Vault") and not sb.zone_allowed("Work"))

    def test_a_walled_zone_that_leaves_the_workspace_leaves_the_reach(self):
        gid = self.grant()
        self.zone(gid, "Work", read=True)
        text = (self.ws / "System" / "context.md").read_text().replace("| Work | Things of work | yes |\n", "")
        (self.ws / "System" / "context.md").write_text(text)
        self.assertFalse(self.chat(gid, "Work").zone_allowed("Work"))

    def test_the_notice_is_the_fixed_text_with_the_zone_in_it(self):
        text = (EXTRA / "notice.md").read_text().strip()
        self.assertEqual(text.count("{zone}"), 1)
        self.assertEqual(self.state.view(self.ws)["notice"], text)
        for must in ("leaves this Mac", "A relay does not read it by design", "controls the name of the address", "public certificate logs", "stays in the chat history after you revoke",
                     "Another connector in the same chat", "commit check does not see a chat"):
            self.assertIn(must, text)


class SeveralWalledZones(Case):
    """#908: a writing connection may hold several walled zones, and one chat reaches one of them at a time, so one answer never holds two."""

    def stored(self, gid, zones, **more):
        with self.store.txn() as db:
            db["grants"][gid]["zones"] = {z: dict({"read": "2026-11-26", "write": "", "marker": self.ctx.zone_marker(self.ws, z)}, **more) for z in zones}

    def test_each_is_turned_on_by_name_after_the_notice(self):
        gid = self.grant()
        for zone in ("Work", "Vault"):
            self.assertEqual({"ok": False, "say": "Read the notice first. Nothing was changed."}, self.zone(gid, zone, read=True, ack=False))
            self.assertTrue(self.zone(gid, zone, read=True)["ok"], zone)
        self.assertEqual(self.store.get_grant(gid)["zones"].keys(), {"Work", "Vault"})

    def test_a_chat_reaches_the_one_it_names_and_none_when_it_names_none(self):
        gid = self.grant()
        self.zone(gid, "Work", read=True, write=True)
        self.zone(gid, "Vault", read=True)
        s = self.session(gid)
        self.assertEqual({"Knowledge", "docs"}, set(s.readable))
        self.assertEqual(set(), set(s.writable))
        work, vault = s.within("Work"), s.within("Vault")
        self.assertTrue(work.zone_allowed("Work", write=True) and not work.zone_allowed("Vault"))
        self.assertTrue(vault.zone_allowed("Vault") and not vault.zone_allowed("Vault", write=True) and not vault.zone_allowed("Work"))
        self.assertEqual(vault, work.within("Vault"))                                             # from one to the other, never both
        for name in ("Home", "Nowhere", "work", "Work/..", "Knowledge"):
            with self.assertRaises(ValueError):
                s.within(name)

    def test_each_chat_goes_back_to_its_own_zone_by_its_handle(self):
        gid = self.grant()
        self.zone(gid, "Work", read=True)
        self.zone(gid, "Vault", read=True)
        s = self.session(gid)
        for zone in ("Work", "Vault", ""):
            self.assertEqual(zone, self.session(gid).at(s.within(zone).new_handle()).zone)

    def test_one_walled_zone_may_have_its_reads_and_its_writes(self):
        gid = self.grant()
        self.assertTrue(self.zone(gid, "Work", read=True)["ok"])
        self.assertTrue(self.zone(gid, "Work", read=True, write=True)["ok"])
        self.assertTrue(self.chat(gid, "Work").zone_allowed("Work", write=True))

    def test_two_stored_by_hand_under_an_older_garrick_reach_none_and_settings_shows_them_off(self):
        gid = self.grant()
        self.stored(gid, ("Work", "Vault"))                 # the case the reviewer of 0.83.0 ran: a file edited by hand
        s = self.session(gid)
        self.assertEqual((), s.held)
        self.assertEqual(set(s.readable), {"Knowledge", "docs"})
        row = self.state.view(self.ws)["grants"][0]
        self.assertEqual([], [z["zone"] for z in row["reach"] if z["walled"] and z["read"]])
        self.assertTrue(self.zone(gid, "Work", read=True)["ok"])                                  # the owner turns one on: that one only
        self.assertEqual(["Work"], self.ctx.live_zones(self.ws, self.store.get_grant(gid)))

    def test_an_entry_that_says_several_in_another_form_counts_as_an_old_one(self):
        gid = self.grant()
        for odd in ("true", 1, None, [True]):
            self.stored(gid, ("Work", "Vault"), several=odd)
            self.assertEqual((), self.session(gid).held, odd)


class OnlyWalledNow(Case):
    """A zone that was walled when the owner turned it on and is open now: the owner agreed to more, so it stays (#1014). It is no wall any more."""

    def open_work(self):
        path = self.ws / "System" / "context.md"
        path.write_text(path.read_text().replace("| Work | Things of work | yes |", "| Work | Things of work | no |"))

    def test_a_zone_that_is_open_now_is_held_still_and_not_as_a_walled_one(self):
        gid = self.grant()
        self.assertTrue(self.zone(gid, "Work", read=True)["ok"])
        self.open_work()
        self.assertTrue(self.zone(gid, "Vault", read=True)["ok"])
        s = self.session(gid)
        self.assertEqual(["Vault", "Work"], [h[0] for h in s.held])
        self.assertEqual({"Vault"}, set(s.walls))

    def test_the_owner_can_clear_an_entry_for_a_zone_that_is_open_now(self):
        gid = self.grant()
        self.zone(gid, "Work", read=True)
        self.open_work()
        self.assertTrue(self.zone(gid, "Work", read=False, ack=False)["ok"])
        self.assertEqual(self.store.get_grant(gid)["zones"], {})

    def test_what_is_added_after_it_opened_was_agreed_for_an_open_zone(self):
        gid = self.grant()
        self.zone(gid, "Work", read=True)
        self.open_work()
        self.assertTrue(self.zone(gid, "Work", read=True, write=True, ack=False)["ok"])
        entry = self.store.get_grant(gid)["zones"]["Work"]
        self.assertEqual(("", True), (entry["marker"], bool(entry["open_marker"])))
        path = self.ws / "System" / "context.md"
        path.write_text(path.read_text().replace("| Work | Things of work | no |", "| Work | Things of work | yes |"))
        self.assertEqual([], self.session(gid).names())

    def test_of_two_that_an_older_garrick_kept_none_counts_when_one_opens(self):
        gid = self.grant()
        with self.store.txn() as db:
            db["grants"][gid]["zones"] = {z: {"read": "2026-11-26", "write": "", "marker": self.ctx.zone_marker(self.ws, z)} for z in ("Work", "Vault")}
        self.open_work()
        self.assertEqual([], self.session(gid).names())


class ReadingDropsAbsentZones(Case):
    def remove_work(self):
        path = self.ws / "System" / "context.md"
        path.write_text(path.read_text().replace("| Work | Things of work | yes |\n", ""))

    def test_opening_settings_drops_the_entry_of_a_zone_that_left(self):
        gid = self.grant()
        self.zone(gid, "Work", read=True)
        self.remove_work()
        self.state.view(self.ws)
        self.assertEqual(self.store.get_grant(gid)["zones"], {})

    def test_reach_rows_drops_it_too(self):
        gid = self.grant()
        self.zone(gid, "Work", read=True)
        self.remove_work()
        self.ctx.reach_rows(self.ws, gid)
        self.assertEqual(self.store.get_grant(gid)["zones"], {})

    def test_an_unreadable_zone_list_drops_nothing(self):
        gid = self.grant()
        self.zone(gid, "Work", read=True)
        (self.ws / "System" / "tools").unlink()
        self.state.view(self.ws)
        self.ctx.reach_rows(self.ws, gid)
        self.assertIn("Work", self.store.get_grant(gid)["zones"])


class Scopes(Case):
    def test_a_session_is_never_wider_than_its_token(self):
        gid = self.grant()                                    # the grant may read and write
        self.assertEqual(set(self.ctx.session_for(self.ws, gid, ["read"]).classes), {"read"})
        s = self.ctx.session_for(self.ws, gid, ["read"])
        self.assertFalse(s.zone_allowed("Home", write=True))
        self.assertEqual(set(self.ctx.session_for(self.ws, gid).classes), {"read", "write"})


class ZoneThatLeaves(Case):
    def test_an_entry_for_a_zone_that_left_is_dropped_so_a_new_zone_of_that_name_starts_empty(self):
        gid = self.grant()
        self.zone(gid, "Work", read=True)
        path = self.ws / "System" / "context.md"
        text = path.read_text()
        path.write_text(text.replace("| Work | Things of work | yes |\n", ""))
        self.session(gid)                                     # a read of the grant drops the entry
        self.assertEqual(self.store.get_grant(gid)["zones"], {})
        path.write_text(text)                                 # a later zone with the same name
        self.assertFalse(self.chat(gid, "Work").zone_allowed("Work"))

    def test_a_zone_function_that_cannot_load_drops_nothing(self):
        gid = self.grant()
        self.zone(gid, "Work", read=True)
        (self.ws / "System" / "tools").unlink()
        self.session(gid)
        self.assertIn("Work", self.store.get_grant(gid)["zones"])


class ZoneMadeAgain(Case):
    """W4: the grant keeps a marker of the zone folder, and every read of the reach compares it."""

    def remake(self, zone="Work"):
        import os
        import shutil
        folder = self.ws / "Zones" / zone
        away = folder.with_name(zone + "-away")
        os.rename(str(folder), str(away))
        shutil.copytree(str(away), str(folder))
        shutil.rmtree(str(away))

    def test_a_zone_removed_and_made_again_starts_with_nothing(self):
        gid = self.grant()
        self.assertTrue(self.zone(gid, "Work", read=True, write=True)["ok"])
        self.assertTrue(self.chat(gid, "Work").zone_allowed("Work", write=True))
        self.remake()
        s = self.session(gid)
        self.assertFalse(s.zone_allowed("Work") or s.zone_allowed("Work", write=True))
        self.assertTrue(self.zone(gid, "Work", read=True)["ok"])                       # the owner turns it on again, with the notice
        self.assertTrue(self.chat(gid, "Work").zone_allowed("Work"))
        self.assertFalse(self.chat(gid, "Work").zone_allowed("Work", write=True))

    def test_an_edit_inside_the_zone_keeps_the_grant(self):
        gid = self.grant()
        self.zone(gid, "Work", read=True)
        (self.ws / "Zones" / "Work" / "Note.md").write_text("a note\n")
        self.assertTrue(self.chat(gid, "Work").zone_allowed("Work"))

    def test_an_entry_saved_without_a_marker_is_refused_until_the_zone_is_turned_on_again(self):
        gid = self.grant()
        with self.store.txn() as db:
            db["grants"][gid]["zones"] = {"Work": {"read": "2026-11-20", "write": ""}}
        self.assertFalse(self.chat(gid, "Work").zone_allowed("Work"))
        self.assertTrue(self.zone(gid, "Work", read=True)["ok"])
        self.assertTrue(self.chat(gid, "Work").zone_allowed("Work"))

    def test_an_unreadable_marker_refuses_the_zone_and_the_entry_stays(self):
        import unittest.mock
        gid = self.grant()
        self.zone(gid, "Work", read=True)
        with unittest.mock.patch.object(self.ctx, "zone_marker", return_value=""):
            self.assertFalse(self.chat(gid, "Work").zone_allowed("Work"))
        self.assertTrue(self.chat(gid, "Work").zone_allowed("Work"))

    def test_settings_says_an_old_or_remade_zone_stays_off_until_turned_on_again(self):
        text = (EXTRA.parent / "status" / "settings_remote.py").read_text()
        self.assertIn("stays off until you turn it on here again", text)
        self.assertIn("Garrick 0.82.0 or earlier has no marker", (EXTRA.parent.parent / "docs" / "reference" / "remote-reach.md").read_text())

    def test_the_docs_list_no_done_check_as_open_and_say_what_nobody_has_tried(self):
        """#968: the relay on a real Mac, voice from a phone and the sign-in with the real ChatGPT are done, and so is what 0.106.0 added; correcting a note (0.109.0) is not."""
        text = (EXTRA.parent.parent / "docs" / "extras" / "remote-access.md").read_text(encoding="utf-8")
        self.assertIn("You can sign in from Claude, from ChatGPT,", text)
        for done in ("not yet verified on a real Mac", "real ChatGPT", "hand check", "stand-in only", "(A2)", "(A13)"):
            self.assertNotIn(done, text)
        still = text.split("## What is not verified yet\n", 1)[1].split("\n## ", 1)[0]
        self.assertIn("Correcting a note from a phone", still)
        for done in ("`save`", "PDF text", "slide pictures", "Claude Code session"):
            self.assertNotIn(done, still)
        limits = text.split("## Known limits\n", 1)[1].split("\n## ", 1)[0]
        for limit in ("cannot reach chatgpt.com", "keeps the document for an hour", "other than `read` and `write` is refused", "The caller's address", "saved copies of the sign-in documents", "drawn differently from PowerPoint"):
            self.assertIn(limit, limits)
            self.assertNotIn(limit, still)

    def test_the_docs_say_what_the_sign_in_number_proves_and_what_it_does_not(self):
        text = (EXTRA.parent.parent / "docs" / "reference" / "remote-setup.md").read_text()
        self.assertIn("shows which row in Settings belongs to which sign-in page", text)
        self.assertIn("does not show who opened that page", text)
        self.assertNotIn("keeps a stranger's link", text)                      # the number never kept a stranger's link from your code
        self.assertIn("Pick the sign-in you started", text)


    def test_the_docs_give_each_sign_in_its_own_tries_and_the_ceiling_the_limits_file_holds(self):
        text = (EXTRA.parent.parent / "docs" / "reference" / "remote-setup.md").read_text()
        limits = mod("limits")
        self.assertEqual((5, 30, 900, 900), (limits.CONSENT_TRIES_PER_REQUEST, limits.CONSENT_FLOOD_CEILING,
                                             limits.CONSENT_FLOOD_WINDOW, limits.CONSENT_FLOOD_LOCK))
        self.assertIn("Each sign-in request has its own five tries", text)
        self.assertIn("30 wrong codes in 15 minutes", text)
        self.assertIn("*Show a code* still works under it", text)
        self.assertIn("What a flood can still do", text)
        self.assertIn("Behind a relay all callers count as one, so a flood of 30 calls to the sign-in page in 10 minutes closes it for everyone", text)
        self.assertNotIn("its lock is for everyone", text)

    def test_the_docs_say_how_a_stopped_write_is_settled_from_the_zones_own_record(self):
        text = (EXTRA.parent.parent / "docs" / "reference" / "remote-actions.md").read_text()
        self.assertIn("next status call reads the zone's history and says once whether the change was saved, was not saved, or cannot be told", text)
        self.assertIn("It never commits a second time", text)
        self.assertIn("The five Todo line changes (tick, untick, new date, reword, retire) leave the same record", text)
        self.assertIn("A checkpoint makes no commit and has no record", text)

class Handles(Case):
    def setUp(self):
        super().setUp()
        self.gid = self.grant()
        self.s = self.session(self.gid)
        self.now = [1_000_000.0]
        self.ctx._clock = lambda: self.now[0]
        self.addCleanup(lambda: setattr(self.ctx, "_clock", __import__("time").time))

    def refused(self, handle, session=None):
        with self.assertRaises(self.ctx.HandleRefused) as caught:
            (session or self.s).check_handle(handle)
        self.assertIn("new chat", str(caught.exception).lower())

    def test_a_handle_this_grant_made_passes(self):
        self.s.check_handle(self.s.new_handle())
        self.s.check_handle(self.session(self.gid).new_handle())               # a new Session of the same grant and reach

    def test_a_made_up_handle_is_refused(self):
        for fake in ("", "h1", "h1.abc.def", "x" * 80, None, 7, "h1." + "A" * 60 + "." + "0" * 32):
            self.refused(fake)

    def test_a_tampered_handle_is_refused(self):
        h = self.s.new_handle()
        tag, body, sig = h.split(".")
        self.refused("%s.%s.%s" % (tag, body, "0" * 32))
        self.refused("%s.%sA.%s" % (tag, body, sig))

    def test_an_expired_handle_is_refused(self):
        h = self.s.new_handle()
        self.now[0] += 12 * 3600 + 1
        self.refused(h)

    def test_a_handle_stops_working_when_the_owner_changes_the_reach_and_works_again_when_it_returns(self):
        h = self.s.new_handle()
        self.zone(self.gid, "Work", read=True)
        self.refused(h, self.session(self.gid))
        self.zone(self.gid, "Work", read=False, ack=False)
        self.session(self.gid).check_handle(h)

    def test_another_grants_handle_is_refused(self):
        other = self.session(self.grant(name="Tablet"))
        self.refused(self.s.new_handle(), other)

    def test_a_handle_is_not_a_secret_and_carries_none(self):
        h = self.s.new_handle()
        self.assertNotIn(self.state.home().name, h)
        self.assertRegex(h, r"^h1\.[A-Za-z0-9_-]+\.[0-9a-f]{32}$")

    def test_the_key_behind_a_handle_is_private_and_stays_the_same(self):
        k = self.store.handle_key()
        self.assertEqual(len(k), 32)
        self.assertEqual(k, self.store.handle_key())
        self.assertEqual(oct(self.state.mode_of(self.state.home() / "handle.key")), "0o600")

    def test_the_machine_code_and_the_spoken_words(self):
        self.assertEqual(self.ctx.NEW_CONTEXT_REQUIRED, "new_context_required")
        self.assertIn("holds no zone of that name", self.ctx.NEW_CONTEXT_SAY)
        self.assertNotIn("context", self.ctx.NEW_CONTEXT_SAY.lower())


class NoToolChangesTheReach(unittest.TestCase):
    def test_nothing_the_service_serves_can_reach_the_actions_that_change_a_grant(self):
        for name in ("service.py", "provider.py", "consent.py"):
            text = (EXTRA / name).read_text()
            self.assertNotIn("settings_actions", text, name)
            self.assertNotIn("set_zone", text, name)
        tools = EXTRA / "tools"
        if tools.is_dir():
            for path in tools.rglob("*.py"):
                text = path.read_text()
                for bad in ("settings_actions", "set_zone", "store.revoke", "set_status", "make_pairing_code", "create_grant"):
                    self.assertNotIn(bad, text, path.name)

    def test_only_settings_actions_writes_a_reach(self):
        writers = [p.name for p in EXTRA.glob("*.py") if re.search(r"\bset_zone\(", p.read_text()) and p.name != "store.py"]
        self.assertEqual(writers, ["settings_actions.py"])

    def test_the_service_offers_no_tool_of_its_own(self):
        text = (EXTRA / "service.py").read_text()
        self.assertNotIn("@server.tool", text)
        self.assertNotIn(".tool(", text)


class AConnectionFromBefore(Case):
    """#908: the one zone for life of 0.87.0 to 0.99.0 is gone. An older connection keeps the zone it has and gains nothing until the owner turns one on."""

    def legacy(self, zones=("Work",), dead=(), pinned=None):
        gid = self.grant()
        with self.store.txn() as db:
            g = db["grants"][gid]
            g["zones"] = {z: {"read": "2026-11-26", "write": "", "marker": self.ctx.zone_marker(self.ws, z)} for z in zones}
            g.pop("carried", None)
            g["zones"].update({z: {"read": "2026-01-01", "write": "", "marker": ""} for z in dead})
            g.pop("walled_zone", None)
            if pinned is not None:
                g["walled_zone"] = pinned
        return gid

    def held(self, gid):
        """The walled zones it holds. The open ones it gets by the update are test_zones_by_entry's."""
        return [h[0] for h in self.session(gid).held if h[0] not in ("Home", "Garden")]

    def test_it_keeps_its_zone_and_a_second_look_at_it_writes_nothing(self):
        for pinned in (None, "", "Work"):
            gid = self.legacy(pinned=pinned)
            self.assertEqual(["Work"], self.held(gid))
            before = self.store.peek()["grants"][gid]
            self.assertEqual("2026-11-26", before["zones"]["Work"]["read"])
            self.assertTrue(self.chat(gid, "Work").zone_allowed("Work"))
            self.state.view(self.ws)
            self.assertEqual(before, self.store.peek()["grants"][gid])

    def test_the_owner_may_turn_on_a_second_one_and_it_keeps_the_first(self):
        for pinned in (None, "Work"):
            gid = self.legacy(pinned=pinned)
            self.assertFalse(self.zone(gid, "Vault", read=True, ack=False)["ok"])
            self.assertTrue(self.zone(gid, "Vault", read=True)["ok"])
            self.assertEqual(["Vault", "Work"], self.held(gid))

    def test_one_whose_zone_is_off_holds_nothing_and_may_be_given_any(self):
        gid = self.legacy(zones=(), pinned="Work")
        self.assertEqual([], self.held(gid))
        self.assertTrue(self.zone(gid, "Vault", read=True)["ok"])
        self.assertEqual(["Vault"], self.held(gid))

    def test_an_entry_with_no_marker_beside_a_live_one_counts_for_nothing_and_never_comes_back(self):          # N1
        gid = self.legacy(dead=("Vault",))
        self.assertEqual(["Work"], self.held(gid))
        self.assertTrue(self.zone(gid, "Work", read=False, ack=False)["ok"])
        self.assertEqual([], self.held(gid))
        self.assertEqual({"Home", "Garden"}, set(self.store.get_grant(gid)["zones"]))

    def test_a_sole_entry_with_no_marker_may_be_turned_on_again_as_the_docs_say(self):                        # N1
        gid = self.legacy(zones=(), dead=("Work",))
        self.assertEqual([], self.held(gid))
        self.assertTrue(self.zone(gid, "Work", read=True)["ok"])
        self.assertEqual(["Work"], self.held(gid))

    def test_a_zone_that_leaves_the_workspace_takes_its_entry_with_it(self):                                  # L1
        gid = self.legacy()
        self.store.prune_zones(gid, ["Vault", "Home", "Garden"])
        self.assertEqual({}, self.store.peek()["grants"][gid]["zones"])

    def test_a_new_sign_in_starts_with_no_zone(self):
        first = self.grant()
        self.zone(first, "Work", read=True)
        self.assertTrue(self.store.revoke(first))
        self.assertEqual([], self.held(self.grant()))


class TheReaderKind(Case):
    """#735: a connection that reads in every zone the owner gives it, walled ones too, and never writes."""

    def reader(self, **kw):
        return self.grant(kind="reader", **kw)

    def test_it_holds_the_read_class_only_whatever_was_asked(self):
        gid = self.reader(classes=("read", "write"))
        self.assertEqual(["read"], self.store.get_grant(gid)["classes"])
        self.assertEqual("reader", self.store.get_grant(gid)["kind"])
        self.assertEqual("reader", self.store.listing()[0]["kind"])
        self.assertEqual(set(self.session(gid).classes), {"read"})
        self.assertEqual("reader", self.session(gid).kind)

    def test_it_reads_every_zone_it_is_given_and_two_walled_zones_are_not_refused(self):
        gid = self.reader()
        self.assertTrue(self.zone(gid, "Work", read=True)["ok"])
        self.assertTrue(self.zone(gid, "Vault", read=True)["ok"])
        s = self.session(gid)
        self.assertEqual(set(s.readable), {"Work", "Vault", "Knowledge", "docs"})

    def test_it_never_writes_anywhere(self):
        gid = self.reader()
        self.zone(gid, "Work", read=True)
        s = self.session(gid)
        self.assertEqual(set(s.writable), set())
        for zone in ("Home", "Garden", "Work", "Vault", "Knowledge"):
            self.assertFalse(s.zone_allowed(zone, write=True), zone)

    def test_turning_a_write_on_is_refused_with_a_plain_sentence_and_nothing_is_stored(self):
        gid = self.reader()
        out = self.zone(gid, "Work", read=True, write=True)
        self.assertEqual({"ok": False, "say": "This connection only reads, so it cannot write in Work."}, out)
        self.assertEqual(self.store.get_grant(gid)["zones"], {})
        self.assertFalse(self.store.set_zone(gid, "Work", True, True, marker=self.ctx.zone_marker(self.ws, "Work")))

    def test_a_token_scope_of_write_gives_it_nothing_more(self):
        gid = self.reader()
        self.assertEqual(set(self.ctx.session_for(self.ws, gid, ["read", "write"]).classes), {"read"})

    def test_settings_shows_no_write_for_any_zone_and_the_kind(self):
        gid = self.reader()
        self.zone(gid, "Work", read=True)
        row = self.state.view(self.ws)["grants"][0]
        self.assertEqual("reader", row["kind"])
        self.assertEqual([], [z["zone"] for z in row["zones"] if z["write"]])

    def test_a_handle_stops_working_when_a_zone_is_added(self):
        gid = self.reader()
        self.zone(gid, "Work", read=True)
        handle = self.session(gid).new_handle()
        self.zone(gid, "Vault", read=True)
        with self.assertRaises(self.ctx.HandleRefused):
            self.session(gid).check_handle(handle)

    def test_the_notice_for_it_says_it_reads_in_more_than_one_zone_and_never_writes(self):
        text = (EXTRA / "notice-reader.md").read_text().strip()
        self.assertEqual(text.count("{zone}"), 1)
        row = self.state.view(self.ws)["grants"][0] if self.grant() else None
        self.assertEqual(row.get("notice", ""), "")                         # a writing connection shows the ordinary notice
        gid = self.reader(name="Reader")
        rows = {g["name"]: g for g in self.state.view(self.ws)["grants"]}
        self.assertEqual(text, rows["Reader"]["notice"])
        for must in ("more than one walled zone", "never writes", "Two connectors switched on in one chat", "Garrick cannot see it"):
            self.assertIn(must, text)


class TheSecondNotice(Case):
    """#908, #1014: Settings shows a writing connection's first zone the first notice when it is a walled one, and each walled one beside another zone the second."""

    def test_each_row_carries_the_notice_it_would_show(self):
        second = (EXTRA / "notice-second.md").read_text(encoding="utf-8").strip()
        gid = self.grant()

        def rows(key="zones"):
            return {z["zone"]: z.get("notice", "") for z in self.state.view(self.ws)["grants"][0][key]}
        none = {"Work": "", "Vault": "", "Home": "", "Garden": ""}
        self.assertEqual(none, rows())
        self.zone(gid, "Work", read=True)
        self.assertEqual(dict(none, Vault=second), rows())                                        # Write in the zone it holds alone is no second zone
        self.zone(gid, "Vault", write=True)
        self.assertEqual(dict(none, Work=second, Vault=second), rows())
        self.zone(gid, "Work")
        self.assertEqual(dict(none, Work=second), rows())
        self.zone(gid, "Vault")
        self.zone(gid, "Home", read=True, ack=False)
        self.assertEqual(dict(none, Work=second, Vault=second), rows())                           # an open zone is one it holds too, and has no notice itself
        self.assertEqual({"Work": second, "Vault": second}, rows("reach"))                        # what an app from before draws: it would call an open one always in reach

    def test_what_it_says_a_further_zone_does_is_what_it_does(self):
        """M4: a chat that was open is told to start again, and a chat that names no zone reaches none."""
        second = (EXTRA / "notice-second.md").read_text(encoding="utf-8")
        self.assertIn("Chats already open on this connection are refused at their next request, and the assistant is told: \"Start a new chat.\" It can still carry on inside the same chat, which remembers what it read, so close those chats yourself.", second)
        self.assertNotIn(" stop", second)                                  # a handle stops; the chat does not (fix round M1)
        self.assertIn("A chat must name the zone it works in.", second)
        self.assertIn("Each chat works in one zone at a time. This helps against honest mistakes.", second)       # "This" is the one-zone rule
        gid = self.grant()
        self.zone(gid, "Work", read=True)
        handle = self.chat(gid, "Work").new_handle()
        self.zone(gid, "Vault", read=True)
        after = self.session(gid)
        with self.assertRaises(self.ctx.HandleRefused) as caught:
            after.check_handle(handle)
        self.assertIn("new chat", str(caught.exception).lower())
        self.assertFalse(after.zone_allowed("Work") or after.zone_allowed("Vault"))
        self.assertTrue(after.within("Work").zone_allowed("Work") and after.within("Vault").zone_allowed("Vault"))
        after.check_handle(after.within("Work").new_handle())             # the same chat can ask for a new handle: why the owner starts a new chat

    def test_a_connection_that_only_reads_keeps_its_own_notice_for_every_zone(self):
        gid = self.grant(("read",), "Reader", "reader")
        self.zone(gid, "Work", read=True)
        row = self.state.view(self.ws)["grants"][0]
        self.assertEqual((EXTRA / "notice-reader.md").read_text().strip(), row["notice"])
        self.assertFalse([z for z in row["zones"] if "notice" in z])


if __name__ == "__main__":
    unittest.main()
