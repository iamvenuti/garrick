"""One connection, every walled zone it was given, one of them at a time in each chat (#908).

    <runtime python> -m unittest test_several_zones        (from extras/remote/tests)

A writing connection may hold several walled zones, each turned on by name at the Mac. `places` with a zone gives a handle that names that one zone, and
every other tool works in the open zones and the zone its handle names. The seven ways to get it wrong have a class each. The workspace is the
tools' own fixture with two walled zones (Work, Personal), a third (Vault) and an open one (Home). The real Session, store and tools; invented names.
"""
from __future__ import annotations

import asyncio
import base64
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import unittest
import unittest.mock
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import reach_0990 as old  # noqa: E402
import tools_support as support  # noqa: E402
from fixtures import project_hub, stand_in_hook, thread_note, write  # noqa: E402
from mcp.server.mcpserver import MCPServer  # noqa: E402
from remote_fixture import EXTRA, mod  # noqa: E402
from tools import common, marks, reads, register, writes  # noqa: E402

WALLED = ("Work", "Personal", "Vault")
BEHIND = {"Work": ("Acme", "Pricing"), "Personal": ("Birch", "Entry"), "Vault": ("Cellar", "Rack", "VAULTMARK"), "Home": ("Cedar", "Kitchen", "HOMEMARK")}     # what a chat elsewhere must never see
IDS = re.compile(r"(?m)^\[([0-9a-f]{12}~r\d+-[0-9a-f]+)\]")
DAY = "2026-12-01"


def said(made):
    return json.loads(made.content[0].text)


def git(zone, *args):
    return subprocess.run(["git", "-C", str(zone), *args], capture_output=True, text=True, check=True).stdout


class Zones(support.ToolsCase):
    def setUp(self):
        super().setUp()
        path = self.root / "System" / "context.md"
        text = path.read_text()
        row = "| Personal | Everything else | | walled |\n"
        self.assertIn(row, text)
        path.write_text(text.replace(row, row + "| Vault | What is kept | | walled |\n| Home | The house | | open |\n"))
        (self.root / "System" / "remote").symlink_to(EXTRA)
        for zone, project, thread, mark in (("Vault", "Cellar", "Rack", "VAULTMARK pallet"), ("Home", "Cedar", "Kitchen", "HOMEMARK pallet")):
            z = self.root / "Zones" / zone
            write(z / "Todo.md", "# %s\n\n## Inbox\n\n- [ ] %s: count the shelves %s\n\n## Done\n" % (zone, project, mark))
            write(z / project / (project + ".md"), project_hub(zone, project, "", [thread]))
            write(z / project / "Threads" / thread / (thread + ".md"), thread_note(project, thread, "", "About the shelves. " + mark))
        for zone in WALLED + ("Home",):
            z = self.root / "Zones" / zone
            (z / ".gitignore").write_text(".recall.sqlite*\n.sessions/\n")
            git(z, "init", "-q")                                                                          # again where there is one: it changes nothing
            for k, v in (("user.name", "Test"), ("user.email", "test@example.invalid"), ("maintenance.auto", "false"), ("gc.auto", "0")):
                git(z, "config", k, v)
            stand_in_hook(z)
            git(z, "add", "-A")
            git(z, "commit", "-q", "--allow-empty", "-m", "start")
        self.ctx, self.store, self.act = mod("context"), mod("store"), mod("settings_actions")
        held = unittest.mock.patch.object(self.ctx, "SETTLED", 0, create=True)          # the fixture writes the list of zones a moment before each look
        held.start()
        self.addCleanup(held.stop)

    # ---- a connection and what it holds

    def grant(self, name="Phone", held=("Work", "Personal", "Vault"), classes=("read", "write"), kind="", **how):
        """A connection, and the store as Settings leaves it after each of `held` was turned on."""
        gid = self.store.create_grant("client-" + name, name, list(classes), None, kind)
        self.put(gid, held, **how)
        return gid

    def put(self, gid, held, read=True, write=True):
        with self.store.txn() as db:
            for zone in held:
                mark = self.ctx.zone_marker(self.root, zone)
                entry = {"read": DAY if read else "", "write": DAY if write else "", "marker": "" if zone == "Home" else mark, "several": True}
                if zone == "Home":
                    entry["open_marker"] = mark
                db["grants"][gid]["zones"][zone] = entry

    def zone(self, gid, zone, read=False, write=False, ack=True):
        return self.act.run(self.root, {"action": "zone", "grant": gid, "zone": zone, "read": read, "write": write, "acknowledged": ack})

    def remake(self, zone):
        folder = self.root / "Zones" / zone
        away = folder.with_name(zone + "-away")
        os.rename(str(folder), str(away))
        shutil.copytree(str(away), str(folder))
        shutil.rmtree(str(away))

    # ---- a chat

    def server(self, gid):
        server = MCPServer("t")
        register(server, lambda ctx: self.ctx.session_for(self.root, gid))
        return server

    def call(self, server, name, args=None, handle=None):
        args = dict(args or {})
        if handle:
            args["handle"] = handle
        return said(asyncio.run(server.call_tool(name, args)))

    def chat(self, server, zone=None):
        """The handle of a new chat, in one walled zone or in none."""
        out = self.call(server, "places", {"zone": zone} if zone else {})
        self.assertIn("handle", out, "places(%s) gave no handle: %s" % (zone, out))
        return out["handle"]

    def ids(self, server, handle, words="pallet"):
        return IDS.findall(self.call(server, "search", {"words": words}, handle)["text"])

    def finished(self, server, op, handle):
        end = time.time() + 90
        while time.time() < end:
            out = self.call(server, "status", {"operation_id": op}, handle)
            if out.get("state") != "running":
                return out
            time.sleep(0.2)
        self.fail("the operation did not finish: %s" % out)

    def nothing_of(self, zone, out, say=""):
        for word in BEHIND[zone] + (zone,):
            self.assertNotIn(word, json.dumps(out), say)


class SeveralZonesOnOneConnection(Zones):
    def test_a_walled_zone_is_not_turned_on_when_its_notice_cannot_be_read(self):
        state = self.act._sib("state")
        gid = self.store.create_grant("client-Phone", "Phone", ["read", "write"])
        self.assertTrue(self.zone(gid, WALLED[0], read=True)["ok"])
        from unittest import mock
        with mock.patch.object(state, "second_notice", return_value=""):
            got = self.zone(gid, WALLED[1], read=True)
            self.assertFalse(got["ok"], "the second notice cannot be read, and the zone is on")
            self.assertIn("cannot read what this gives away", got["say"])
            row = next(g for g in state.view(self.root)["grants"] if g["id"] == gid)
            self.assertEqual("", next(z for z in row["zones"] if z["zone"] == WALLED[1])["notice"], "the window shows another notice in its place")
            self.assertTrue(self.zone(gid, WALLED[0], ack=False)["ok"], "turning one off needs no notice")

    def test_the_owner_turns_on_each_walled_zone_by_name_after_its_notice(self):
        gid = self.store.create_grant("client-Phone", "Phone", ["read", "write"])
        for zone in WALLED:
            refused = self.zone(gid, zone, read=True, write=True, ack=False)
            self.assertEqual({"ok": False, "say": "Read the notice first. Nothing was changed."}, refused, zone)
            self.assertTrue(self.zone(gid, zone, read=True, write=True)["ok"], "a second walled zone is refused: %s" % zone)
        self.assertEqual(set(WALLED), set(self.store.get_grant(gid)["zones"]))
        rows = {r["zone"]: (r["read"], r["write"]) for r in self.ctx.reach_rows(self.root, gid) if r["walled"]}
        self.assertEqual({z: (True, True) for z in WALLED}, rows)
        with self.store.txn() as db:
            for entry in db["grants"][gid]["zones"].values():
                self.assertEqual({"read", "write", "marker", "several"}, set(entry))                     # what `put` writes is what Settings writes

    def test_reads_and_writes_stay_separate_choices_in_each_zone(self):
        gid = self.grant(held=("Work",))
        self.assertTrue(self.zone(gid, "Personal", read=True)["ok"])
        self.assertFalse(self.zone(gid, "Personal", read=True, write=True, ack=False)["ok"])              # the write asks for the notice too
        server = self.server(gid)
        h = self.chat(server, "Personal")
        self.assertIn("Birch", self.call(server, "places", {}, h)["text"])
        out = self.call(server, "prepare", {"verb": "todo-add", "zone": "Personal", "text": "x"}, h)
        self.assertEqual(common.NEW_REACH, out["error"])

    def test_a_chat_works_in_the_one_zone_it_named_and_in_no_open_one(self):
        server = self.server(self.grant(held=WALLED + ("Home",)))
        for zone in WALLED:
            h = self.chat(server, zone)
            text = self.call(server, "places", {}, h)["text"]
            self.assertIn(BEHIND[zone][0], text, zone)
            for far in WALLED + ("Home",):
                if far != zone:
                    self.assertNotIn(BEHIND[far][0], text, (zone, far))
                    h2 = self.call(server, "places", {}, h)["handle"]
                    for name, args in (("search", {"words": "pallet"}), ("owed", {})):
                        out = self.call(server, name, args, h2)
                        for word in BEHIND[far]:
                            self.assertNotIn(word, json.dumps(out), (zone, far, name))

    def test_a_chat_that_named_no_zone_gets_the_question_and_nothing_of_a_zone_with_one_held_too(self):
        for held in (WALLED, ("Personal",), ("Home",)):
            server = self.server(self.grant("+".join(held), held=held))
            out = self.call(server, "places")
            self.assertEqual({"text", "handle"}, set(out))
            for zone in held:
                self.assertIn(zone, out["text"])
            for name, args in (("places", {}), ("search", {"words": "pallet"}), ("owed", {})):
                got = self.call(server, name, args, out["handle"])
                self.assertEqual("choose_zone" if name == "owed" else None, got.get("error"), name)
                for zone in WALLED + ("Home",):
                    for word in BEHIND[zone]:
                        self.assertNotIn(word, json.dumps(got), (held, name, zone))

    def test_places_says_first_which_zone_the_chat_is_in_and_which_others_it_may_change_to(self):
        server = self.server(self.grant())
        none = self.call(server, "places")["text"]
        for word in ("Which zone", "Personal", "Vault", "Work", "owner"):
            self.assertIn(word, none)
        text = self.call(server, "places", {"zone": "Work"})["text"]
        self.assertTrue(text.startswith("This chat works in Work. It may change to Personal or Vault"), text)
        one = self.call(self.server(self.grant("One", held=("Work",))), "places", {"zone": "Work"})["text"]
        self.assertTrue(one.startswith("This chat works in Work.\n"), one)
        self.assertNotIn("may change", one)

    def test_a_call_that_names_another_held_zone_is_refused_and_says_how_to_change(self):
        server = self.server(self.grant())
        h = self.chat(server, "Work")
        asked = [("thread_state", {"place": p}) for p in ("Personal", "Personal/Birch Entry", "personal/No Such")] \
            + [("search", {"words": "pallet", "place": "Personal"})] \
            + [("prepare", {"verb": v, "zone": "Personal", **f}) for v, f in
               (("todo-add", {"text": "x"}), ("note-add", {"project": "Birch Entry", "text": "x"}), ("park", {"project": "Birch Entry"}),
                ("check-name", {"kind": "project", "name": "Maple"}), ("new-project", {"name": "Maple"}))]
        answers = []
        for start in (h, self.chat(server, "Vault")):
            for name, args in asked:
                out = self.call(server, name, args, start)
                self.assertEqual("change_zone", out.get("error"), (name, args, out))
                self.assertNotIn("handle", out)
                self.assertIn("places", out["say"])
                self.assertIn("owner asks", out["say"])
                self.nothing_of("Personal", out)
                answers.append(json.dumps(out))
        self.assertEqual(1, len(set(answers)), "the refusals differ, so one of them says something")
        self.assertEqual([], list(writes.Store().all()))

    def test_a_project_or_thread_of_another_zone_named_without_it_is_a_place_that_is_not_there(self):
        server = self.server(self.grant())
        for start in (self.chat(server, "Work"),):
            for place in ("Birch Entry", "Cellar", "Rack", "Cellar/Rack"):
                for name, args in (("thread_state", {"place": place}), ("search", {"words": "pallet", "place": place})):
                    self.assertEqual({"text": common.NOT_THERE}, self.call(server, name, args, start), (name, place))

    def test_an_id_of_another_zone_is_one_that_was_never_given(self):
        server = self.server(self.grant())
        work, vault = self.chat(server, "Work"), self.chat(server, "Vault")
        mine = [i for i in self.ids(server, vault) if i.startswith(reads.zone_tag("Vault"))]
        self.assertTrue(mine)
        for start in (work, self.chat(server)):
            self.assertEqual({"text": common.NOT_GIVEN}, self.call(server, "read", {"id": mine[0]}, start))

    def test_changing_zone_inside_a_chat_gives_a_handle_for_the_new_zone_an_open_one_too(self):
        server = self.server(self.grant(held=WALLED + ("Home",)))
        work = self.chat(server, "Work")
        for zone, there in (("Vault", "Cellar"), ("Home", "Cedar")):
            moved = self.call(server, "places", {"zone": zone}, work)["handle"]
            text = self.call(server, "places", {}, moved)["text"]
            self.assertIn(there, text)
            self.assertNotIn("Acme", text)

    def test_a_zone_it_may_only_write_is_chosen_the_same_way_and_lists_nothing(self):
        gid = self.grant(held=("Work",))
        self.put(gid, ("Vault",), read=False)
        server = self.server(gid)
        out = self.call(server, "places", {"zone": "Vault"})
        self.assertIn("handle", out)
        for word in BEHIND["Vault"]:
            self.assertNotIn(word, out["text"])
        made = self.call(server, "prepare", {"verb": "todo-add", "zone": "Vault", "text": "Count again"}, out["handle"])
        self.assertEqual("prepared", made.get("state"), made)
        self.assertEqual(common.NEW_REACH, self.call(server, "thread_state", {"place": "Vault"}, out["handle"]).get("error"))

    def test_a_walled_zone_the_connection_does_not_hold_is_outside_its_reach_as_before(self):
        server = self.server(self.grant(held=("Work", "Personal")))
        for start in (None, self.chat(server, "Work")):
            self.assertEqual(common.NEW_REACH, self.call(server, "places", {"zone": "Vault"}, start)["error"])
        self.assertEqual(common.NEW_REACH, self.call(server, "prepare", {"verb": "todo-add", "zone": "Vault", "text": "x"}, self.chat(server, "Work"))["error"])
        asked = self.call(server, "prepare", {"verb": "todo-add", "zone": "Vault", "text": "x"}, self.chat(server))
        self.assertEqual("choose_zone", asked["error"])
        self.assertNotIn("Vault", json.dumps(asked))


class TheHandleNamesOneZone(Zones):
    """It fails closed: a handle whose zone is missing, altered, not held any more, off, made again or open now is refused with the new-chat words."""

    def stale(self, server, handle, say=""):
        for name, args in (("places", {}), ("search", {"words": "pallet"}), ("status", {"operation_id": "0" * 16})):
            out = self.call(server, name, args, handle)
            self.assertEqual(common.NEW_CHAT, out.get("error"), (say, name, out))
            for zone in WALLED:
                self.nothing_of(zone, out, say)

    def test_an_altered_handle_is_refused(self):
        gid = self.grant()
        server = self.server(gid)
        work, vault = self.chat(server, "Work"), self.chat(server, "Vault")
        tag, raw, sig = work.split(".")
        body = json.loads(base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4)))
        self.assertNotIn("Work", json.dumps(body))                                                        # it carries no name of a zone in the clear
        other = json.loads(base64.urlsafe_b64decode(vault.split(".")[1] + "=" * (-len(vault.split(".")[1]) % 4)))
        pack = lambda b: base64.urlsafe_b64encode(json.dumps(b, sort_keys=True).encode()).decode().rstrip("=")
        without = {k: v for k, v in body.items() if k != "z"}
        self.assertNotEqual(without, body, "the handle names no zone")
        for say, bad in (("the zone of another", dict(body, z=other["z"])), ("no zone", without), ("an odd zone", dict(body, z=["Work"]))):
            self.stale(server, "%s.%s.%s" % (tag, pack(bad), sig), say)

    def test_a_signed_handle_with_a_zone_that_does_not_fit_is_refused_too(self):
        """As if the key signed it: the zone and the fingerprint are checked against each other."""
        import hashlib
        import hmac
        gid = self.grant()
        server = self.server(gid)
        raw = self.chat(server, "Work").split(".")[1]
        body = json.loads(base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4)))
        for z in (None, "", "0" * 12, 7, ["Work"]):
            made = base64.urlsafe_b64encode(json.dumps(dict(body, z=z), sort_keys=True).encode()).decode().rstrip("=")
            sig = hmac.new(self.store.handle_key(), made.encode("ascii"), hashlib.sha256).hexdigest()[:32]
            self.stale(server, "h1.%s.%s" % (made, sig), repr(z))

    def test_a_handle_of_one_connection_is_worth_nothing_on_another_with_the_same_zones(self):
        a, b = self.server(self.grant("Alpha")), self.server(self.grant("Beta"))
        for zone in WALLED + (None,):
            self.stale(b, self.chat(a, zone), zone)

    def test_a_zone_turned_off_made_again_or_open_now_ends_every_handle_of_the_connection(self):
        def off(gid):
            self.assertTrue(self.zone(gid, "Vault", ack=False)["ok"])

        def again(gid):
            self.remake("Vault")

        def opened(gid):
            path = self.root / "System" / "context.md"
            path.write_text(path.read_text().replace("| Vault | What is kept | | walled |", "| Vault | What is kept | | open |"))
        for change in (off, again, opened):
            gid = self.grant(change.__name__)
            server = self.server(gid)
            handles = [self.chat(server, z) for z in WALLED + (None,)]
            change(gid)
            for h in handles:
                self.stale(server, h, change.__name__)
            self.assertIn("Acme", self.call(server, "places", {}, self.chat(server, "Work"))["text"])

    def test_turning_one_more_zone_on_ends_them_too_and_the_old_default_never_grows(self):
        gid = self.grant(held=("Work",))
        server = self.server(gid)
        h = self.chat(server, "Work")
        self.assertTrue(self.zone(gid, "Personal", read=True)["ok"], "a second walled zone is refused")
        self.stale(server, h)
        self.assertNotIn("Acme", self.call(server, "places")["text"])                                     # no zone named: neither
        gid = self.grant("Other", held=("Work", "Personal"))
        server = self.server(gid)
        h = self.chat(server)                                                                             # a chat with no zone chosen
        self.zone(gid, "Personal", ack=False)
        self.stale(server, h)                                                                             # it does not become a chat in the one that is left

    def test_every_call_of_one_chat_keeps_its_zone_through_the_fresh_handles(self):
        server = self.server(self.grant())
        h = self.chat(server, "Vault")
        out = {}
        for name, args in (("search", {"words": "pallet"}), ("owed", {}), ("thread_state", {"place": "Rack"}), ("places", {})):
            out = self.call(server, name, args, h)
            self.assertIn("handle", out, name)
            h = out["handle"]
        self.assertIn("Cellar", out["text"])


class KnowledgeStaysClosed(Zones):                                                                         # point 1
    def test_a_connection_that_holds_a_live_walled_zone_never_writes_there_from_any_chat(self):
        (self.root / "Zones" / "Knowledge").mkdir()                                                       # even where a folder of that name would let it
        path = self.root / "System" / "context.md"
        path.write_text(path.read_text().replace("| Home | The house | | open |\n", "| Home | The house | | open |\n| Knowledge | Reading | | open |\n"))
        several = self.server(self.grant())
        for zone in WALLED:
            h = self.chat(several, zone)
            for named in ("Knowledge", "knowledge", "docs"):
                out = self.call(several, "prepare", {"verb": "todo-add", "zone": named, "text": "x"}, h)
                self.assertEqual(common.reach_refusal(), out, (zone, named))
        self.assertEqual([], list(writes.Store().all()))

    def test_the_check_at_execute_looks_at_what_is_held_too(self):
        session = self.ctx.session_for(self.root, self.grant())
        self.assertFalse(writes.Writes(session).may_write("Knowledge"))
        self.assertTrue(writes.Writes(session).knowledge_from_behind_a_wall("Knowledge"))
        none = self.ctx.session_for(self.root, self.grant("None", held=("Home",)))                        # an open zone alone is no wall
        self.assertFalse(writes.Writes(none).knowledge_from_behind_a_wall("Knowledge"))


class TwoChatsAtOnce(Zones):                                                                               # point 2
    def test_each_still_reads_its_own_ids_after_the_others_calls(self):
        server = self.server(self.grant())
        chats = {z: self.chat(server, z) for z in WALLED}
        none = self.chat(server)
        kept = {z: [i for i in self.ids(server, chats[z], "pallet") if i.startswith(reads.zone_tag(z))] for z in WALLED}
        public = self.ids(server, none)
        self.assertTrue(all(kept.values()) and public, (kept, public))
        for z in WALLED:
            for i in kept[z]:
                self.assertNotEqual(common.NOT_GIVEN, self.call(server, "read", {"id": i}, chats[z])["text"], z)
        self.assertNotEqual(common.NOT_GIVEN, self.call(server, "read", {"id": public[0]}, none)["text"])
        self.assertNotEqual(common.NOT_GIVEN, self.call(server, "read", {"id": public[0]}, chats["Work"])["text"])      # a chat reads on what it found before it chose

    def test_two_threads_calling_at_the_same_moment_never_delete_mix_or_read_each_others_ids(self):
        server = self.server(self.grant())
        wrong, start = [], threading.Barrier(4)

        def run(zone):
            try:
                h = self.chat(server, zone)
                start.wait(30)
                for _ in range(4):
                    found = self.ids(server, h)
                    mine = [i for i in found if i.startswith(reads.zone_tag(zone))]
                    odd = [i for i in found if i.split("~")[0] != reads.zone_tag(zone)]
                    if odd or not mine:
                        wrong.append((zone, "ids", found))
                        return
                    text = self.call(server, "read", {"id": mine[0]}, h)["text"]
                    if text == common.NOT_GIVEN or any(w in text for far in WALLED if far != zone for w in BEHIND[far]):
                        wrong.append((zone, "read", text[:80]))
            except Exception as exc:
                wrong.append((zone, repr(exc)))
                start.abort()
        threads = [threading.Thread(target=run, args=(z,)) for z in ("Work", "Vault", "Work", "Vault")]
        for t in threads:
            t.start()
        for t in threads:
            t.join(180)
        self.assertEqual([], wrong)

    def test_the_ids_go_when_the_owner_changes_the_reach(self):
        for say, change in (("off", lambda g: self.zone(g, "Vault", ack=False)), ("made again", lambda g: self.remake("Vault")),
                            ("the writes", lambda g: self.zone(g, "Vault", read=True, ack=False))):
            gid = self.grant(say, held=("Work", "Vault"))
            server = self.server(gid)
            mine = [i for i in self.ids(server, self.chat(server, "Work")) if i.startswith(reads.zone_tag("Work"))]
            self.assertTrue(mine, say)
            change(gid)
            if say == "made again":
                self.put(gid, ("Vault",))                                                                 # turned on again, with no call in between
            out = self.call(server, "read", {"id": mine[0]}, self.chat(server, "Work"))
            self.assertEqual({"text": common.NOT_GIVEN}, out, say)


class TheMarkOnAWrite(Zones):                                                                              # point 3
    def line(self, zone, start, held=WALLED):
        gid = self.grant("Garden phone %s" % (start or "none"), held=held)
        server = self.server(gid)
        h = self.chat(server, start)
        made = self.call(server, "prepare", {"verb": "todo-add", "zone": zone, "text": "Call the plumber MARKED"}, h)
        self.assertEqual("prepared", made.get("state"), made)
        self.call(server, "execute", {"operation_id": made["operation_id"]}, h)
        out = self.finished(server, made["operation_id"], h)
        self.assertEqual("saved", out.get("state"), out)
        rec = writes.Store().read(made["operation_id"])
        line = [l for l in (self.root / "Zones" / zone / "Todo.md").read_text().splitlines() if "MARKED" in l][-1]
        return line, rec

    def test_a_write_into_an_open_zone_says_so_when_a_walled_one_is_held_and_never_which(self):
        line, rec = self.line("Home", "Home", held=WALLED + ("Home",))
        self.assertIn("reaches a walled zone)", line)
        for zone in WALLED:
            self.assertNotIn(zone, line)
            self.assertNotIn(zone.lower(), json.dumps(rec["origin"]).lower())

    def test_open_zones_alone_are_no_walled_one(self):
        gid = self.grant("Open", held=("Home",))
        self.assertFalse(marks.origin(self.ctx.session_for(self.root, gid).within("Home"), "Home", self.root)["outside"])

    def test_a_write_into_a_walled_zone_says_it_when_another_one_is_held(self):
        line, _ = self.line("Work", "Work")
        self.assertIn("reaches a walled zone)", line)
        self.assertNotIn("Personal", line)
        one = self.ctx.session_for(self.root, self.grant("One", held=("Work",)))
        self.assertFalse(marks.origin(one, "Work", self.root)["outside"])
        self.assertTrue(marks.origin(one, "Home", self.root)["outside"])


class AChangePreparedInOneZone(Zones):                                                                     # point 4
    def setUp(self):
        super().setUp()
        self.gid = self.grant(held=WALLED + ("Home",))
        self.srv = self.server(self.gid)
        self.h = {z: self.chat(self.srv, z) for z in WALLED + ("Home", None)}

    def prepared(self, start, **args):
        made = self.call(self.srv, "prepare", args, self.h[start])
        self.assertEqual("prepared", made.get("state"), made)
        return made

    def test_another_zones_handle_runs_nothing_and_learns_nothing_of_it(self):
        asked = dict(verb="todo-add", zone="Vault", text="Turn the bottles VAULTMARK")
        move = dict(verb="rename", zone="Vault", project="Cellar", thread="Rack", to="Shelf")
        for args in (asked, move):
            made = self.prepared("Vault", **args)
            op = made["operation_id"]
            before = writes.Store().read(op)
            for far in ("Work", "Home"):
                h = self.h[far]
                for name, more in (("execute", {}), ("execute", {"confirmation": made.get("confirmation") or "x"}), ("status", {})):
                    out = self.call(self.srv, name, dict(more, operation_id=op), h)
                    self.assertEqual("other_zone", out.get("error"), (args["verb"], far, name, out))
                    self.nothing_of("Vault", out)
                again = self.call(self.srv, "prepare", dict(verb="todo-add", zone=far, text="Something else", operation_id=op), h)
                self.assertEqual("other_zone", again.get("error"), again)
                self.nothing_of("Vault", again)
            self.assertEqual(before, writes.Store().read(op), "another zone's call changed the record")
            self.assertEqual("prepared", self.call(self.srv, "status", {"operation_id": op}, self.h["Vault"])["state"])       # and its own chat goes on

    def test_a_chat_in_a_zone_prepares_nothing_for_an_open_one(self):
        ask = dict(verb="todo-add", zone="Home", text="Buy tiles")
        for z in WALLED:
            self.assertEqual("change_zone", self.call(self.srv, "prepare", ask, self.h[z])["error"])
        self.assertEqual([], list(writes.Store().all()))
        op = self.prepared("Home", **ask)["operation_id"]
        self.assertEqual(op, self.prepared("Home", **ask)["operation_id"])                                # the same chat's retry is the same one

    def test_a_chat_with_no_zone_runs_and_shows_none_of_them(self):
        op = self.prepared("Vault", verb="todo-add", zone="Vault", text="Turn the bottles VAULTMARK")["operation_id"]
        for name in ("status", "execute"):
            got = self.call(self.srv, name, {"operation_id": op}, self.h[None])
            self.assertEqual("choose_zone", got.get("error"), got)
            self.assertNotIn("VAULTMARK", json.dumps(got))

    def test_a_receipt_is_shown_in_its_own_zone_only(self):
        made = self.prepared("Vault", verb="todo-add", zone="Vault", text="Turn the bottles VAULTMARK")
        op = made["operation_id"]
        self.call(self.srv, "execute", {"operation_id": op}, self.h["Vault"])
        out = self.finished(self.srv, op, self.h["Vault"])
        self.assertEqual("saved", out["state"], out)
        for far in ("Work", "Home"):
            for name in ("status", "execute"):
                got = self.call(self.srv, name, {"operation_id": op}, self.h[far])
                self.assertEqual("other_zone", got.get("error"), got)
                self.nothing_of("Vault", got)

    def test_a_status_from_another_zone_never_settles_a_run_whose_worker_is_gone(self):
        op = self.prepared("Vault", verb="todo-add", zone="Vault", text="Turn the bottles")["operation_id"]
        store = writes.Store()
        rec = dict(store.read(op), state="running", started=time.time() - 3600)
        store.write(op, rec)
        self.call(self.srv, "status", {"operation_id": op}, self.h["Work"])
        self.assertEqual("running", store.read(op)["state"])
        self.assertEqual("unknown", self.call(self.srv, "status", {"operation_id": op}, self.h["Vault"])["state"])

    def test_a_record_an_older_garrick_wrote_is_shown_only_in_its_own_zone(self):
        op = self.prepared("Vault", verb="todo-add", zone="Vault", text="Turn the bottles")["operation_id"]
        store = writes.Store()
        rec = store.read(op)
        self.assertEqual("vault", rec.pop("at", None), "the record does not say which zone its chat was in")
        for zone in ("Vault", "Home"):
            store.write(op, dict(rec, zone=zone, state="saved", receipt={"ok": True, "say": "Added: VAULTMARK"}, finished=time.time()))
            got = self.call(self.srv, "status", {"operation_id": op}, self.h["Work"])
            self.assertEqual("other_zone", got.get("error"), (zone, got))

    def test_an_undo_of_another_zones_change_is_refused_by_the_zone(self):
        out = self.call(self.srv, "prepare", {"verb": "undo", "zone": "Vault", "commit": "a" * 40}, self.h["Work"])
        self.assertEqual("change_zone", out.get("error"), out)


class TheLifetimePinIsGone(Zones):                                                                         # point 5
    def legacy(self, zones, pinned, name="Old phone"):
        """A connection as v0.99.0 kept it."""
        gid = self.store.create_grant("client-" + name, name, ["read", "write"])
        with self.store.txn() as db:
            g = db["grants"][gid]
            del g["carried"]                                                                              # which no Garrick before 0.110.0 wrote
            g["walled_zone"] = pinned
            g["zones"] = {z: {"read": DAY, "write": DAY, "marker": self.ctx.zone_marker(self.root, z)} for z in zones}
        return gid

    def walled(self, gid):
        return [z for z in self.ctx.live_zones(self.root, self.store.get_grant(gid)) if z != "Home"]

    def test_an_old_connection_keeps_its_zone_and_gains_one_only_when_the_owner_turns_it_on(self):
        gid = self.legacy(("Work",), "Work")
        server = self.server(gid)
        self.assertIn("Acme", self.call(server, "places", {}, self.chat(server, "Work"))["text"])         # no new sign-in
        before = self.store.peek()["grants"][gid]
        self.assertEqual(common.NEW_REACH, self.call(server, "places", {"zone": "Personal"})["error"])
        self.assertEqual(before, self.store.peek()["grants"][gid])                                        # and looking at it again writes nothing
        self.assertTrue(self.zone(gid, "Personal", read=True)["ok"], "the old pin still holds")
        self.assertEqual(["Personal", "Work"], self.walled(gid))

    def test_an_old_connection_whose_zone_is_off_holds_nothing_and_may_be_given_any(self):
        gid = self.legacy((), "Work")
        self.assertEqual([], self.walled(gid))
        self.assertNotIn("Acme", self.call(self.server(gid), "places")["text"])
        self.assertTrue(self.zone(gid, "Personal", read=True)["ok"], "the old pin still holds")
        self.assertEqual(["Personal"], self.walled(gid))

    def test_two_zones_an_older_garrick_stored_and_reached_none_of_are_still_none(self):
        gid = self.legacy(("Work", "Personal"), "")
        self.assertEqual([], self.walled(gid))
        self.assertEqual([], [r["zone"] for r in self.ctx.reach_rows(self.root, gid) if r["walled"] and (r["read"] or r["write"])])
        self.assertTrue(self.zone(gid, "Work", read=True)["ok"])
        self.assertEqual(["Work"], self.walled(gid))              # the one the owner turned on, and not the other

    def test_turning_one_of_those_off_does_not_turn_the_other_on(self):
        gid = self.legacy(("Work", "Personal"), "")
        self.zone(gid, "Work", ack=False)
        self.assertEqual([], self.walled(gid))

    def test_a_handle_of_the_old_version_gets_the_words_to_start_a_new_chat(self):
        gid = self.legacy(("Work",), "Work")
        h = old.new_handle(self.ctx, self.store, self.root, gid)
        server = self.server(gid)
        for name, args in (("places", {}), ("places", {"zone": "Work"}), ("search", {"words": "pallet"})):
            out = self.call(server, name, args, h)
            self.assertEqual((common.NEW_CHAT, self.ctx.HANDLE_WORDS), (out["error"], out["say"]), name)
        two = self.legacy(("Work", "Personal"), "", "Two")                                                # it reached neither
        self.assertNotIn("Acme", json.dumps(self.call(self.server(two), "places", {}, old.new_handle(self.ctx, self.store, self.root, two))))


class GoingBack(Zones):                                                                                    # point 6
    def test_v0990s_own_reading_of_the_new_store_gives_none_of_two_walled_zones(self):
        gid = self.store.create_grant("client-Phone", "Phone", ["read", "write"])
        for zone in ("Work", "Personal"):
            self.assertTrue(self.zone(gid, zone, read=True, write=True)["ok"], zone)
        got = old.session_for(self.ctx, self.store, self.root, gid)
        self.assertEqual({"Home", "Knowledge", "docs"}, set(got["readable"]))                             # that Garrick gives every open zone, whatever is stored
        self.assertEqual({"Home"}, set(got["writable"]))
        self.assertEqual((), got["marks"])
        self.assertTrue(self.zone(gid, "Personal", ack=False)["ok"])                                      # one left, which the owner turned on: that one
        self.assertEqual({"Home", "Work", "Knowledge", "docs"}, set(old.session_for(self.ctx, self.store, self.root, gid)["readable"]))

    def test_a_handle_of_a_connection_with_several_never_fits_the_old_fingerprint(self):
        gid = self.grant()
        server = self.server(gid)
        was = old.reach_id(old.session_for(self.ctx, self.store, self.root, gid))
        for zone in WALLED + (None,):
            raw = self.chat(server, zone).split(".")[1]
            self.assertNotEqual(was, json.loads(base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4)))["f"])


class TheWordsOfPlaces(Zones):                                                                             # point 7
    def test_its_description_says_how_to_choose_a_zone_and_when_to_change(self):
        tools = {t.name: t.description for t in asyncio.run(self.server(self.grant()).list_tools())}
        for must in ("one zone at a time", "name", "only when the owner asks", "handle"):
            self.assertIn(must, tools["places"])
        for promise in ("cannot", "never", "guarantee", "safe"):
            self.assertNotIn(promise, tools["places"].lower())


class AReaderReadsAllOfItsZones(Zones):
    """A connection that only reads: every zone it holds, walled and open, at once, and no zone to choose (#735, #1014)."""

    def reader(self, held=("Work", "Personal", "Home")):
        gid = self.store.create_grant("client-Reader", "Reader", ["read"], None, "reader")
        for zone in held:
            self.assertTrue(self.zone(gid, zone, read=True)["ok"])
        return gid

    def test_it_reads_the_zones_it_was_given_at_once_and_no_open_one_that_it_was_not(self):
        server = self.server(self.reader())
        out = self.call(server, "places")
        for word in ("Acme", "Birch", "Cedar"):
            self.assertIn(word, out["text"])
        self.assertNotIn("This chat works", out["text"])
        self.assertEqual(sorted(reads.zone_tag(z) for z in ("Work", "Personal", "Home")),
                         sorted({i.split("~")[0] for i in self.ids(server, out["handle"])}))
        text = self.call(self.server(self.reader(("Work",))), "places")["text"]
        self.assertIn("Acme", text)
        self.assertNotIn("Cedar", text)

    def test_naming_a_zone_lists_that_one_and_takes_nothing_away(self):
        server = self.server(self.reader())
        one = self.call(server, "places", {"zone": "Work"})
        self.assertNotIn("Birch", one["text"])
        self.assertIn("Birch", self.call(server, "places", {}, one["handle"])["text"])

    def test_its_handles_name_no_zone(self):
        raw = self.chat(self.server(self.reader()), "Work").split(".")[1]
        body = json.loads(base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4)))
        self.assertEqual({"g", "f", "e", "n"}, set(body))

    def test_its_walled_entries_are_stored_as_v0990_stored_them(self):
        zones = self.store.get_grant(self.reader())["zones"]
        self.assertEqual({"read", "write", "marker"}, set(zones["Work"]))


if __name__ == "__main__":
    unittest.main()
