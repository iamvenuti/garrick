"""Remote access: a name for each connection, and what Settings knows of it (#897).

    cd tests && python3 -m unittest test_remote_names

The owner's name is the owner's text. It is kept beside the client's own name, cleaned and limited, and it is drawn in Settings only. A revoke
acts on the connection's id. A connection from before lists with the client's name and no invented facts. A temporary store and a fake home only.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import multiprocessing
import os
import sys
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "extras" / "remote" / "tests"))

from remote_fixture import EXTRA, RemoteCase, mod  # noqa: E402

REPO = EXTRA.parent.parent
VIEWS = REPO / "extras" / "status" / "app" / "AppSettingsViews.swift"
NOON = dt.datetime(2026, 12, 18, 12, 5).timestamp()
OLD_FIELDS = {"client_id", "name", "classes", "created", "last_used", "revoked", "zones", "walled_zone", "kind"}      # a grant as v0.98.0 wrote it


def _touch_many(home: str, gid: str, start: float) -> None:
    os.environ["GARRICK_REMOTE_HOME"] = home
    for n in range(40):
        mod("store").touch(gid, start + n * 61)


class Case(RemoteCase):
    def setUp(self):
        super().setUp()
        self.act = mod("settings_actions")
        self.turn_on()

    def grant(self, name="Claude", classes=("read", "write"), client="client-one"):
        return self.store.create_grant(client, name, list(classes), NOON)

    def rename(self, gid, name):
        return self.act.run(self.ws, {"action": "rename", "grant": gid, "name": name})

    def row(self, gid):
        return next(g for g in self.state.view(self.ws)["grants"] if g["id"] == gid)

    def old(self, gid):
        """The grant as v0.98.0 kept it."""
        with self.store.txn() as db:
            db["grants"][gid] = {k: v for k, v in db["grants"][gid].items() if k in OLD_FIELDS}


class TwoOfOneClient(Case):
    def test_two_connections_of_one_client_are_named_apart_and_revoking_one_leaves_the_other_working(self):
        one, two = self.grant("Claude"), self.grant("Claude 2")
        tokens = {g: self.store.issue(g, "client-one", ["read"], "https://home.example.test/mcp")["access"] for g in (one, two)}
        self.assertTrue(self.rename(one, "Claude, personal account")["ok"])
        self.assertTrue(self.rename(two, "Claude, Acme account")["ok"])
        self.assertEqual(("Claude, personal account", "Claude"), (self.row(one)["label"], self.row(one)["name"]))
        self.assertEqual(("Claude, Acme account", "Claude 2"), (self.row(two)["label"], self.row(two)["name"]))
        self.assertTrue(self.act.run(self.ws, {"action": "revoke", "grant": one})["ok"])
        self.assertIsNone(self.store.lookup_access(tokens[one]))
        self.assertEqual(two, self.store.lookup_access(tokens[two])["grant"])
        self.assertEqual([two], [g["id"] for g in self.state.view(self.ws)["grants"]])

    def test_two_with_the_same_typed_name_are_told_apart_by_the_short_id_and_revoked_by_the_id(self):
        one, two = self.grant("Claude"), self.grant("Claude 2")
        for g in (one, two):
            self.assertTrue(self.rename(g, "Phone")["ok"])
        self.assertNotEqual(self.row(one)["short"], self.row(two)["short"])
        self.assertFalse(self.act.run(self.ws, {"action": "revoke", "grant": "Phone"})["ok"])           # a name revokes nothing
        self.assertTrue(self.act.run(self.ws, {"action": "revoke", "grant": two})["ok"])
        self.assertEqual([one], [g["id"] for g in self.store.listing()])


class TheOwnersName(Case):
    def test_it_is_one_line_of_printable_text(self):
        gid = self.grant()
        for typed, kept in (("  Home \n phone\t", "Home phone"), ("a\x00b\x1b[31mc\x7f", "ab[31mc"), ("\u202eenohp\u200b", "enohp"),
                            ("<b>&\"'", "<b>&\"'"), ("日本の電話", "日本の電話")):
            self.assertTrue(self.rename(gid, typed)["ok"], typed)
            self.assertEqual(kept, self.row(gid)["label"])

    def test_a_long_name_is_refused_and_the_one_before_stays(self):
        gid = self.grant()
        self.assertTrue(self.rename(gid, "x" * 60)["ok"])
        out = self.rename(gid, "y" * 61)
        self.assertFalse(out["ok"], out)
        self.assertIn("60", out["say"])
        self.assertEqual("x" * 60, self.row(gid)["label"])

    def test_an_empty_name_takes_it_away_and_the_clients_own_name_is_left(self):
        gid = self.grant()
        self.rename(gid, "Phone")
        self.assertTrue(self.rename(gid, " \n ")["ok"])
        self.assertEqual(("", "Claude"), (self.row(gid)["label"], self.row(gid)["name"]))

    def test_what_is_no_text_and_a_connection_that_is_gone_change_nothing(self):
        gid = self.grant()
        self.assertTrue(self.rename(gid, "Phone")["ok"])
        before = self.store.peek()
        for name in (None, 7, ["x"], {"a": 1}):
            self.assertFalse(self.rename(gid, name)["ok"], name)
        self.assertFalse(self.act.run(self.ws, {"action": "rename", "grant": gid})["ok"])                  # no name given is not an empty one
        self.assertFalse(self.rename("g-000000000000", "Other")["ok"])
        self.assertEqual(before, self.store.peek())
        self.store.revoke(gid)
        self.assertFalse(self.rename(gid, "Other")["ok"])

    def test_no_answer_repeats_it(self):
        gid = self.grant()
        for out in (self.rename(gid, "ZEBRANAME"), self.act.run(self.ws, {"action": "revoke", "grant": gid})):
            self.assertTrue(out["ok"], out)
            self.assertNotIn("ZEBRANAME", json.dumps(out))

    def test_a_value_put_in_the_file_by_hand_is_cleaned_when_it_is_read(self):
        gid = self.grant()
        with self.store.txn() as db:
            db["grants"][gid].update(label="a\nb" + "c" * 200, host="evil.example/<script>", created_at="soon", used_at=[1])
        row = self.row(gid)
        self.assertEqual(60, len(row.get("label", "")))
        self.assertNotIn("\n", row["label"])
        self.assertEqual(("", "", ""), (row["returns"], row["connected_at"], row["used_at"]))


class WhatSettingsKnows(Case):
    def test_the_place_the_sign_in_returns_to(self):
        for redirect, words in (("https://claude.ai/api/mcp/auth_callback", "claude.ai"), ("http://127.0.0.1:19999/callback", "this computer"),
                                ("http://localhost:5/cb", "this computer"), ("https://u:p@claude.ai.<b>/x", ""), ("javascript:alert(1)", ""),
                                ("https://nodots/x", ""), ("https://claude.ai\n.evil/x", ""), ("", ""), (None, "")):
            gid = self.store.create_grant("client-one", "Claude", ["read"], NOON, host=self.store.return_host(redirect))
            self.assertEqual(words, self.row(gid)["returns"], redirect)

    def test_the_time_as_well_as_the_day(self):
        gid = self.grant()
        self.assertEqual("2026-12-18 12:05", self.row(gid).get("connected_at"))
        self.assertEqual("", self.row(gid)["used_at"])
        self.store.touch(gid, NOON + 3600)
        self.assertEqual("2026-12-18 13:05", self.row(gid)["used_at"])
        self.assertEqual("2026-12-18", self.row(gid)["last_used"])                                           # the day stays as an older Garrick reads it

    def test_the_last_use_is_written_at_most_once_a_minute(self):
        gid = self.grant()
        self.store.touch(gid, NOON + 3600)
        before = (self.state_dir / "auth.json").stat().st_mtime_ns
        self.store.touch(gid, NOON + 3630)
        self.assertEqual(before, (self.state_dir / "auth.json").stat().st_mtime_ns)
        self.store.touch(gid, NOON + 3661)
        self.assertEqual("2026-12-18 13:06", self.row(gid).get("used_at"))

    def test_the_short_id_is_no_part_of_a_secret_and_fits_the_mark_of_a_nameless_one(self):
        gid = self.grant()
        pair = self.store.issue(gid, "client-one", ["read"], "r")
        short = self.row(gid).get("short")
        self.assertEqual(hashlib.sha256(gid.encode()).hexdigest()[:8], short)
        raw = (self.state_dir / "auth.json").read_text()
        for secret in (pair["access"], pair["refresh"], *json.loads(raw)["access"], *json.loads(raw)["refresh"]):
            self.assertNotIn(short, secret)

    def test_a_connection_from_before_has_the_clients_name_and_no_invented_fact(self):
        gid = self.grant()
        self.store.touch(gid, NOON)
        self.old(gid)
        row = self.row(gid)
        self.assertEqual(("Claude", "2026-12-18", "2026-12-18"), (row["name"], row["created"], row["last_used"]))
        self.assertEqual(["", "", "", ""], [row.get(k) for k in ("label", "returns", "connected_at", "used_at")])
        self.assertTrue(self.rename(gid, "Old phone")["ok"])                                                 # and it can be named
        self.assertEqual("Old phone", self.row(gid)["label"])


class TheStore(Case):
    def test_the_fields_v0980_reads_are_as_they_were(self):
        gid = self.grant()
        self.rename(gid, "Phone")
        self.store.touch(gid, NOON)
        kept = self.store.peek()["grants"][gid]
        self.assertEqual("Phone", kept.get("label"))
        self.assertLessEqual(OLD_FIELDS, set(kept))
        self.assertEqual(("Claude", "2026-12-18", "2026-12-18"), (kept["name"], kept["created"], kept["last_used"]))

    def test_an_older_garricks_later_use_never_shows_with_the_wrong_time(self):
        gid = self.grant()
        self.store.touch(gid, NOON)
        with self.store.txn() as db:
            db["grants"][gid]["last_used"] = "2026-12-20"                          # v0.98.0 writes the day and knows of no time
        self.assertEqual(("2026-12-20", ""), (self.row(gid)["last_used"], self.row(gid).get("used_at")))

    def test_every_other_change_to_the_connection_keeps_the_name(self):
        gid = self.grant()
        self.assertTrue(self.rename(gid, "Phone")["ok"])
        self.act.run(self.ws, {"action": "zone", "grant": gid, "zone": "Work", "read": True, "acknowledged": True})
        self.store.prune_zones(gid, ["Home"])
        self.store.touch(gid)
        for action in ("pause", "resume", "off"):
            self.act.run(self.ws, {"action": action})
        self.assertEqual("Phone", self.store.listing()[0]["label"])

    def test_the_name_outlives_the_process_and_new_program_files(self):
        gid = self.grant()
        self.assertTrue(self.rename(gid, "Phone")["ok"])
        for name in [n for n in sys.modules if n.startswith("garrick_remote_")]:
            del sys.modules[name]                                                  # the files are loaded again, as after a restart or an update
        self.assertEqual("Phone", mod("store").listing()[0]["label"])

    def test_a_rename_and_a_last_use_at_the_same_moment_both_stay(self):
        gid = self.grant()
        ctx = multiprocessing.get_context("spawn")
        other = ctx.Process(target=_touch_many, args=(str(self.state_dir), gid, NOON))
        other.start()
        for n in range(40):
            self.assertTrue(self.rename(gid, "Phone %d" % n)["ok"])
        other.join(60)
        self.assertEqual(0, other.exitcode)
        row = self.store.listing()[0]
        self.assertEqual("Phone 39", row["label"])
        self.assertEqual(dt.datetime.fromtimestamp(NOON + 39 * 61).strftime("%Y-%m-%d %H:%M"), row["used_at"])


class OnlyTheWindowRenames(unittest.TestCase):
    def test_nothing_the_service_runs_names_a_connection(self):
        files = [EXTRA / n for n in ("service.py", "context.py", "logs.py", "limits.py", "launchagent.py")] + list((EXTRA / "tools").glob("*.py"))
        for path in files:
            text = path.read_text(encoding="utf-8")
            for word in ('"label"', "store.rename", "clean_label"):
                self.assertNotIn(word, text, path.name)

    def test_the_window_draws_every_word_of_a_connection_as_text_and_asks_before_a_revoke(self):
        src = VIEWS.read_text(encoding="utf-8")
        card = src[src.index("@ViewBuilder func grants("):src.index("@ViewBuilder func writes(")]
        self.assertNotIn('Text("\\(', card)                                        # a literal with a value in it is read as Markdown, so a link
        self.assertNotIn("Link(", card)
        self.assertNotIn(".init(", card)
        self.assertIn('Act(id: "remote-revoke-" + id, title: "Revoke") { revoking = id; m.ending = "" }', card)       # and closes the question of End its sessions (#1083)
        self.assertEqual(1, card.count('m.remote("revoke", ["grant": id])'))
        self.assertIn("Every device that uses this sign-in shares it.", src)


if __name__ == "__main__":
    unittest.main()
