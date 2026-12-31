"""Remote access in Settings: each state, drawn (#695, #697, #698, #696).

    cd tests && python3 -m unittest test_remote_settings

The section is drawn from what `view_settings.py` reads through the extra's `state.py`; `status.py` only draws it. Every state is rendered:
not installed, off, on, paused, a roaming computer, a pairing code waiting, grants with their reach. None shows a
path, a key or a command outside its Details fold.
"""
from __future__ import annotations

import json
import os
import re
import sys
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "extras" / "remote" / "tests"))

from remote_fixture import EXTRA, REPO, mod  # noqa: E402
from test_settings_ui import SettingsCase, sh  # noqa: E402
from test_status import status  # noqa: E402

TOOLS = REPO / "template" / "System" / "tools"
sys.path.insert(0, str(TOOLS))
import view_settings  # noqa: E402


class Case(SettingsCase):
    def setUp(self):
        super().setUp()
        base = Path(self._tmp.name).resolve()
        os.environ["GARRICK_REMOTE_HOME"] = str(base / "remote-state")
        self.addCleanup(os.environ.pop, "GARRICK_REMOTE_HOME", None)
        os.environ["GARRICK_REMOTE_LAUNCHCTL"] = str(base / "no-launchctl-here")         # a test never reaches this Mac's own launchd
        self.addCleanup(os.environ.pop, "GARRICK_REMOTE_LAUNCHCTL", None)
        for name in list(sys.modules):
            if name.startswith("garrick_remote_") or name == "garrick_settings_remote_state":
                del sys.modules[name]
        self.state, self.store = mod("state"), mod("store")
        # zones for the fixture's context, with one open and one walled
        (self.root / "System" / "context.md").write_text(
            "# Context\n\n## Zones\n\n| Zone | Holds | Walled |\n|---|---|---|\n| Work | Client work | yes |\n| Personal | Home | no |\n", encoding="utf-8")

    def install(self):
        (self.root / "System" / "remote").symlink_to(EXTRA)

    def go(self, req):
        pa = sys.modules["page_action"] if "page_action" in sys.modules else __import__("page_action")
        return pa.perform(self.root, req, pa.ops_lib(self.root), via="page")[0]

    def draw(self):
        data = status.settings_data(self.root)
        return status.remote_settings(self.root, data)

    def turn_on(self):
        self.state.set_address("https://home.example.test", "own")
        self.state.set_status("on")


class States(Case):


    def test_the_role_dialog_refuses_a_laptop_copy_while_remote_access_is_on_or_paused(self):
        """#826: nothing is written and the service is left as it was; the reply carries the panel as it stands."""
        self.install()
        self.turn_on()
        self.role("server", name="mini")
        before = (self.home / ".config" / "garrick" / "machine.json").read_text()
        for state in ("on", "paused"):
            self.state.set_status(state)
            out = self.go({"verb": "machine-role", "role": "roaming", "name": "laptop", "server": "mini"})
            self.assertFalse(out["ok"], out)
            self.assertEqual("Turn remote access off first. A laptop copy cannot serve it.", out["say"])
            self.assertEqual(before, (self.home / ".config" / "garrick" / "machine.json").read_text())
            self.assertEqual(state, self.state.settings()["status"])                     # the service switch is untouched
            self.assertEqual(state, out["remote_view"]["status"])
        self.state.set_status("off")
        again = self.go({"verb": "machine-role", "role": "roaming", "name": "laptop", "server": "mini"})
        self.assertTrue(again["ok"], again)
        self.assertEqual("roaming", again["remote_view"]["role"])
        back = self.go({"verb": "machine-role", "role": "server", "name": "mini"})        # the other roles are never refused
        self.assertTrue(back["ok"], back)
        self.state.set_status("on")
        self.assertTrue(self.go({"verb": "machine-role", "role": "solo", "name": "mini"})["ok"])

    def test_the_waiting_read_and_show_a_code_answer_with_the_list_as_it_is_now(self):
        """#827: opening the section and Show a code both get the waiting list in the reply."""
        self.install()
        self.turn_on()
        self.store.put_pending({"client": "c1", "name": "Maple phone"})
        first = self.go({"verb": "remote", "action": "waiting"})
        self.assertTrue(first["ok"], first)
        self.assertEqual(["Maple phone"], [r["name"] for r in first["remote_view"]["requests"]])
        self.store.put_pending({"client": "c1", "name": "Maple phone"})                  # a newer one from the same client does not replace it
        self.store.put_pending({"client": "c2", "name": "Cedar tablet"})
        again = self.go({"verb": "remote", "action": "waiting"})
        self.assertEqual(["Maple phone", "Maple phone", "Cedar tablet"], [r["name"] for r in again["remote_view"]["requests"]])
        shown = self.go({"verb": "remote", "action": "pair", "request": again["remote_view"]["requests"][2]["id"]})
        self.assertTrue(shown["ok"], shown)
        self.assertEqual(3, len(shown["remote_view"]["requests"]))
        self.assertEqual(again["remote_view"]["requests"][2]["id"], shown["remote_view"]["pairing"]["request"])

    def test_the_waiting_read_changes_nothing_and_needs_the_extra(self):
        self.assertFalse(self.go({"verb": "remote", "action": "waiting"})["ok"])            # not installed
        self.install()
        self.turn_on()
        before = (self.state.settings(), self.store.peek())
        self.assertTrue(self.go({"verb": "remote", "action": "waiting"})["ok"])
        self.assertEqual(before, (self.state.settings(), self.store.peek()))

    def test_without_the_extra_the_role_dialog_is_not_held_back(self):
        out = self.go({"verb": "machine-role", "role": "roaming", "name": "laptop", "server": "mini"})
        self.assertTrue(out["ok"], out)


    def test_a_reply_nobody_could_settle_is_never_drawn_as_not_changed(self):
        js = (EXTRA.parent / "status" / "settings_remote.py").read_text()
        self.assertIn("GarrickFail(said,code||'remote'", js)
        self.assertIn("var none=!out", js)
        self.assertIn("tell(out.say,!out.ok,none?'lost':odd?'unknown':'remote')", js)        # no reply: the lost row, Refresh
        self.assertIn("/^(unknown|lost|crashed)$/.test(String((out.plain&&out.plain.code)||out.outcome||''))", js)
        for code in ("lost", "unknown"):
            self.assertIn('("%s", ' % code, (EXTRA.parent / "status" / "page_action.py").read_text())      # the rows are the page's own

    def test_the_show_a_code_button_sends_the_picked_request(self):
        out = (EXTRA.parent / "status" / "settings_remote.py").read_text()
        self.assertIn("input[name=remote-request]:checked", out)
        self.assertIn("q.request=pick.value", out)
        self.assertIn("q.request=one[0].dataset.request", out)


    def seed_write(self, gid, verb, zone, state, finished, words="SECRETWORDS of the change"):
        """A receipt as the service keeps it: one record in its operations folder, for a grant by the short hash of its id."""
        import hashlib
        folder = self.state.home() / "operations"
        folder.mkdir(parents=True, exist_ok=True)
        op = "%016x" % int(finished)
        rec = {"id": op, "grant": hashlib.sha256(gid.encode("utf-8")).hexdigest()[:12], "verb": verb, "zone": zone, "state": state,
               "created": finished - 2, "finished": finished, "receipt": {"ok": state == "saved", "say": words}}
        (folder / (op + ".json")).write_text(json.dumps(rec), encoding="utf-8")


class SeveralZones(Case):
    """#908: what Settings draws for a connection that may hold several walled zones."""

    def test_each_zone_is_drawn_with_the_notice_it_would_show_and_the_advice_for_chats(self):
        self.install()
        self.turn_on()
        (self.root / "System" / "context.md").write_text("# Context\n\n## Zones\n\n| Zone | Holds | Walled |\n|---|---|---|\n| Work | Client work | yes |\n"
                                                         "| Personal | Home | yes |\n", encoding="utf-8")
        gid = self.store.create_grant("client-a", "Phone", ["read", "write"], None)
        self.store.create_grant("client-b", "Reader", ["read"], None, "reader")
        self.assertTrue(mod("settings_actions").run(self.root, {"action": "zone", "grant": gid, "zone": "Work", "read": True, "acknowledged": True})["ok"])
        sys.path.insert(0, str(REPO / "extras" / "status"))
        self.addCleanup(sys.path.remove, str(REPO / "extras" / "status"))
        import settings_remote
        v = view_settings.remote(self.root)                                  # what the window reads, too
        phone, reader = [settings_remote._reach(next(g for g in v["grants"] if g["name"] == n), v["notice"]) for n in ("Phone", "Reader")]
        self.assertIn("Turning on Personal gives this connection one more zone.", phone)
        self.assertIn("Turning on Work lets a connected assistant see what this zone holds.", phone)
        advice = "Use a separate chat for each zone. Each chat works in one zone at a time."
        self.assertIn('<p class="hint">' + advice, phone)
        self.assertIn("stays off until you turn it on here again", phone)
        self.assertIn("disk", phone)
        self.assertNotIn("before this version", phone)
        self.assertIn(advice, phone)
        self.assertNotIn(advice, reader)
        self.assertNotIn("one more zone", reader)

    def test_an_open_zone_has_the_same_row_and_a_connection_with_none_says_so(self):                                       # #1014
        self.install()
        self.turn_on()
        (self.root / "System" / "context.md").write_text("# Context\n\n## Zones\n\n| Zone | Holds | Walled |\n|---|---|---|\n| Work | Client work | yes |\n"
                                                         "| Home | The house | no |\n", encoding="utf-8")
        (self.root / "Zones" / "Home").mkdir(exist_ok=True)
        gid = self.store.create_grant("client-a", "Phone", ["read", "write"], None)
        sys.path.insert(0, str(REPO / "extras" / "status"))
        self.addCleanup(sys.path.remove, str(REPO / "extras" / "status"))
        import settings_remote

        def card():
            return next(g for g in view_settings.remote(self.root)["grants"] if g["id"] == gid)

        def drawn(g):
            return settings_remote._grants([g], "The notice for {zone}.")
        page = drawn(dict(card(), switches=[]))
        self.assertIn(settings_remote.NO_ZONE, page)
        self.assertEqual(2, page.count('data-rr="read"'))
        self.assertEqual(1, page.count("rnotice"))                                # the walled one only
        self.assertNotIn("Always in reach", page)
        self.assertNotIn("rswitches", page)                                      # no switch in the list, no such part
        self.assertTrue(mod("settings_actions").run(self.root, {"action": "zone", "grant": gid, "zone": "Home", "read": True})["ok"])
        page = drawn(card())
        self.assertNotIn(settings_remote.NO_ZONE, page)
        self.assertIn('data-rr="read" checked', page)
        self.assertEqual(2, page.count('<li class="rreach rcols '))               # one set of columns for every row
        self.assertIn('aria-label="Home, Read"', page)
        self.assertIn('aria-label="Work, Write"', page)
        context = self.root / "System" / "context.md"
        was, mod("context").SETTLED = mod("context").SETTLED, 0                      # a list saved a moment ago drops nothing yet
        self.addCleanup(setattr, mod("context"), "SETTLED", was)
        context.write_text(context.read_text(encoding="utf-8").replace("| The house | no |", "| The house | yes |"), encoding="utf-8")
        page = drawn(card())
        self.assertEqual(1, page.count("<small>Off since it became walled</small>"))
        self.assertIn('<p class="rnozone">', page)                                # not a hint: the page draws those in its light grey
        reads = self.store.create_grant("client-b", "Looks", ["read"], None, "reader")
        page = drawn(next(g for g in view_settings.remote(self.root)["grants"] if g["id"] == reads))
        self.assertIn("> Give links to files</label>", page)                  # the extra's own words for one that can write nothing
        self.assertNotIn("save a file", page)
        self.assertEqual(2, page.count('data-rr="write" disabled'))
        self.assertIn(".rchk:has(input:disabled)", Path(settings_remote.__file__).read_text(encoding="utf-8"))
        row = {"key": "seeded", "title": "Do <it>", "detail": "What it gives away.", "on": True, "cannot": ""}
        page = drawn(dict(card(), switches=[row]))
        self.assertIn('data-key="seeded"', page)
        self.assertIn("Do &lt;it&gt;", page)
        before = {k: v for k, v in card().items() if k not in ("zones", "switches")}                                      # an extra from before 0.110.0
        before["reach"] = [{"zone": "Home", "walled": False, "read": True, "write": True, "since": ""}, {"zone": "Work", "walled": True, "read": False, "write": False, "since": ""}]
        page = drawn(before)
        self.assertIn("Always in reach: reads and writes", page)
        self.assertIn("one walled zone at a time", page)
        self.assertNotIn(settings_remote.NO_ZONE, page)


    def test_a_connection_starts_a_session_only_when_its_switch_is_turned_on(self):                                      # #952
        self.install()
        self.turn_on()
        claude = Path(self._tmp.name) / "claude"
        claude.write_text("#!/bin/sh\nexit 1\n")
        claude.chmod(0o755)
        os.environ["GARRICK_CLAUDE"] = str(claude)
        self.addCleanup(os.environ.pop, "GARRICK_CLAUDE", None)
        gid = self.store.create_grant("client-a", "Phone", ["read", "write"], None)
        rid = self.store.create_grant("client-b", "Reader", ["read"], None, "reader")

        def switch(g):
            return next(row for row in view_settings.remote(self.root)["grants"] if row["id"] == g).get("sessions")
        self.assertEqual({"on": False, "cannot": "", "open": 0}, switch(gid))                          # off until the owner turns it on
        self.assertIn("only reads", switch(rid)["cannot"])
        self.assertFalse(self.go({"verb": "remote", "action": "sessions", "grant": rid, "on": True})["ok"])
        out = self.go({"verb": "remote", "action": "sessions", "grant": gid, "on": True, "acknowledged": True})
        self.assertTrue(out["ok"], out)
        self.assertTrue(next(row for row in out["remote_view"]["grants"] if row["id"] == gid)["sessions"]["on"])
        self.assertTrue(switch(gid)["on"])
        self.assertEqual(1, len(json.loads((Path(os.environ["GARRICK_REMOTE_HOME"]) / "sessions" / "allowed.json").read_text())))
        self.assertEqual("It has no session open.", self.go({"verb": "remote", "action": "sessions-end", "grant": gid})["say"])
        self.assertTrue(self.go({"verb": "remote", "action": "revoke", "grant": gid})["ok"])
        kept = Path(os.environ["GARRICK_REMOTE_HOME"]) / "sessions" / "allowed.json"
        self.assertEqual({}, json.loads(kept.read_text()))                                     # the file holds no id, only a hash: nothing of any connection is left


class Document(Case):
    def test_the_document_holds_the_remote_part_and_only_when_asked(self):
        self.install()
        doc = view_settings.read(self.root, REPO / "extras" / "status", only=("remote",))
        self.assertEqual(set(doc), {"api", "remote"})
        self.assertTrue(doc["remote"]["installed"])
        self.assertNotIn("label", doc["remote"])
        self.assertNotIn("remote", view_settings.read(self.root, REPO / "extras" / "status", only=("desk",)))
        json.dumps(view_settings.read(self.root, REPO / "extras" / "status"))

    def test_a_reader_that_fails_leaves_the_part_not_installed(self):
        self.install()
        (self.root / "System" / "remote").unlink()
        (self.root / "System" / "remote").mkdir()
        (self.root / "System" / "remote" / "state.py").write_text("raise RuntimeError('x')")
        self.assertFalse(view_settings.remote(self.root)["installed"])


class TestTheShortSentences(unittest.TestCase):
    """What a switch says in the open holds what its whole text says a person must know before the tick (the outside review of 0.116.0)."""
    MUST = {"files": ("sign-in", "picture"), "work": ("without asking", "wiki", "context file", "every zone", "web", "assistant's provider"),
            "codex": ("without asking", "Knowledge", "context file", "every zone", "accounts", "apps", "network setup", "Codex's")}

    def test_each_says_what_the_whole_text_says(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("short_switches", str(Path(__file__).resolve().parent.parent / "extras" / "remote" / "switches.py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        self.assertEqual(set(self.MUST), {r["key"] for r in mod.ROWS})
        for row in mod.ROWS:
            for word in self.MUST[row["key"]]:
                self.assertIn(word.casefold(), row["says"].casefold(), row["key"])
                self.assertIn(word.casefold(), row["detail"].casefold(), row["key"])
            self.assertNotIn("Anything else waits for your yes", row["says"])


if __name__ == "__main__":
    unittest.main()
