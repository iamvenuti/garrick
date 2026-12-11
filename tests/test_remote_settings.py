"""Remote access (preview) in Settings: each state, drawn (#695, #697, #698, #696).

    cd tests && python3 -m unittest test_remote_settings

The section is drawn from what `view_settings.py` reads through the extra's `state.py`; `status.py` only draws it. Every state is rendered:
not installed, off, on, paused, a roaming computer, a pairing code waiting, grants with their reach. Each says Preview, and none shows a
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
    def test_not_installed_says_so_and_offers_one_step(self):
        out = self.draw()
        self.assertIn('id="remote-settings"', out)
        self.assertIn('data-state="missing"', out)
        self.assertIn("Not installed", out)
        self.assertIn("data-request=", out)
        self.assertIn("extras/remote", out)
        self.assertIn("Updating Garrick then keeps it current", out)
        self.assertIn("Preview", out)

    def test_off(self):
        self.install()
        out = self.draw()
        self.assertIn('data-state="off"', out)
        self.assertIn(">Off<", out)
        self.assertIn("Preview", out)
        self.assertIn('data-raction="enable"', out)
        self.assertIn("Through a relay", out)
        self.assertIn("Through an address I already have", out)
        self.assertIn("No assistant is connected yet", out)

    def test_on_shows_the_address_the_buttons_and_the_steps(self):
        self.install()
        self.turn_on()
        out = self.draw()
        self.assertIn('data-state="on"', out)
        self.assertIn("https://home.example.test", out)
        for action in ("pause", "off", "pair"):
            self.assertIn('data-raction="%s"' % action, out)
        self.assertEqual(re.findall(r'data-step="(\w+)" data-done="(\w+)"', out),
                         [("on", "true"), ("software", "false"), ("address", "true"), ("service", "false"), ("assistant", "false")])

    def test_paused_offers_resume(self):
        self.install()
        self.turn_on()
        self.state.set_status("paused")
        out = self.draw()
        self.assertIn('data-state="paused"', out)
        self.assertIn(">Paused<", out)
        self.assertIn('data-raction="resume"', out)

    def test_a_roaming_computer_is_told_why_and_gets_no_switch(self):
        self.install()
        self.role("roaming")
        out = self.draw()
        self.assertIn('data-state="refused"', out)
        self.assertIn("roaming", out)
        self.assertNotIn("data-raction", out)

    def test_a_laptop_copy_that_is_still_serving_says_so_and_offers_turn_off(self):
        self.install()
        self.turn_on()
        self.role("roaming")
        for state in ("on", "paused"):
            self.state.set_status(state)
            out = self.draw()
            self.assertIn('data-state="refused"', out)
            self.assertIn("Remote access is still on. Turn it off: a laptop copy cannot serve it.", out)
            self.assertNotIn("Remote access is on.", out)
            self.assertIn("Cannot be turned on", out)
            self.assertEqual(1, out.count('data-raction="off"'))
            self.assertEqual(1, out.count("Turn off<"))
            self.assertNotIn('data-raction="enable"', out)
        self.state.set_status("off")
        plain = self.draw()                                                         # off: the plain refusal, with no switch
        self.assertNotIn("still on", plain)
        self.assertNotIn("data-raction", plain)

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

    def test_the_lock_line_says_a_flood_never_locks_the_sign_in_the_owner_started(self):
        import time
        self.install()
        self.turn_on()
        self.assertNotIn("remote-locked", self.draw())
        with self.store.txn() as db:
            db["consent"]["locked_until"] = time.time() + 600
        out = self.draw()
        self.assertIn('id="remote-locked"', out)
        self.assertIn("A sign-in with no code made for it takes none for a while. Show a code still works.", out)
        self.assertNotIn("page is locked", out)

    def test_a_pairing_code_waiting_is_said_without_the_code(self):
        self.install()
        self.turn_on()
        code, _ = self.store.make_pairing_code()
        out = self.draw()
        self.assertIn("A code is waiting", out)
        self.assertNotIn(code, out)

    def test_the_waiting_sign_in_requests_are_listed_with_their_name_and_start(self):
        self.install()
        self.turn_on()
        self.store.put_pending({"client": "c1", "name": "Maple <b>phone</b>", "challenge": "CHALLENGEX", "state": "STATEX", "redirect": "http://r.example"})
        self.store.put_pending({"client": "c2", "name": "Cedar tablet"})
        out = self.draw()
        block = re.search(r'<div class="rrequests" id="remote-requests">.*?</ul></div>', out, re.S).group(0)
        self.assertEqual(2, block.count('class="rreq"'))
        self.assertIn("Maple &lt;b&gt;phone&lt;/b&gt;", block)
        self.assertNotIn("<b>phone</b>", block)
        self.assertIn("Cedar tablet", block)
        self.assertEqual(2, block.count("Started less than a minute ago."))
        self.assertEqual(2, block.count('type="radio"'))                               # with several waiting, one is picked
        self.assertIn("Pick the sign-in you started", block)
        for secret in ("CHALLENGEX", "STATEX", "r.example"):
            self.assertNotIn(secret, out)

    def test_with_one_request_waiting_there_is_nothing_to_pick(self):
        self.install()
        self.turn_on()
        self.store.put_pending({"client": "c1", "name": "Maple phone"})
        block = re.search(r'<div class="rrequests" id="remote-requests">.*?</ul></div>', self.draw(), re.S).group(0)
        self.assertEqual(1, block.count('class="rreq"'))
        self.assertNotIn('type="radio"', block)
        self.assertIn("Choose Show a code for this sign-in.", block)

    def test_an_older_extra_with_no_list_gets_no_list_and_no_request_field(self):
        mod_sr = status.settings_mod("settings_remote")
        view = {"installed": True, "status": "on", "port": 8781, "address": {"url": "https://home.example.test", "adapter": "own"},
                "steps": [], "grants": [], "pairing": {}, "notice": ""}                # what 0.82.0's state.view gives: no requests key
        helpers = {"set_head": lambda *a: "", "help_text": lambda *a: "", "set_row": lambda *a, **k: "", "row_label": lambda *a, **k: "",
                   "request_button": lambda *a, **k: ""}
        self.assertNotIn("remote-requests", mod_sr.section(view, helpers, str(self.root)))
        self.assertIn("remote-requests", mod_sr.section(dict(view, requests=[]), helpers, str(self.root)))
        js = mod_sr.JS
        self.assertIn("q.action==='pair'&&sec.querySelector('#remote-requests')", js)     # no list drawn: no `request` is sent

    def test_the_list_says_it_is_as_of_the_last_refresh(self):
        self.install()
        self.turn_on()
        self.store.put_pending({"client": "c1", "name": "Maple phone"})
        self.assertIn("This list is as of the last refresh.", self.draw())

    def test_with_none_waiting_the_page_says_so_in_one_sentence(self):
        self.install()
        self.turn_on()
        out = self.draw()
        self.assertIn('id="remote-norequests">No sign-in was waiting when this page was last refreshed. Start one in your assistant, then choose Show a code.', out)
        self.assertNotIn('class="rreq"', out)

    def test_a_failed_reply_is_drawn_by_the_pages_failure_row_never_as_raw_text(self):
        js = (EXTRA.parent / "status" / "settings_remote.py").read_text()
        tell = js.split("function tell(", 1)[1].split("\nfunction send(", 1)[0]
        self.assertIn("GarrickFail(said,code||'remote',String(t||''))", tell)           # the sentence, the tool's text under Details
        self.assertIn("GarrickFailClear(said)", tell)                              # a later success takes the drawing away
        self.assertLess(tell.index("GarrickFail(said"), tell.index("said.textContent=String(t||'')}"))
        self.assertIn("tell(out.say,!out.ok,", js)
        built = (EXTRA.parent / "status" / "status.py").read_text()
        self.assertIn("window.GarrickFail=function", built)                         # the page defines it, with a default row for an unknown code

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

    def test_a_pairing_code_waiting_names_the_request_it_is_for_by_its_id_only(self):
        self.install()
        self.turn_on()
        self.store.put_pending({"client": "c1", "name": "Maple phone"})
        self.store.put_pending({"client": "c2", "name": "Cedar tablet"})
        first, second = self.store.waiting_requests()
        code, _ = self.store.make_pairing_code(request=second["id"])
        out = self.draw()
        self.assertRegex(out, r'<input type="radio" name="remote-request" value="%s" checked>' % second["id"])
        self.assertNotIn(code, out)

    def test_grants_are_listed_with_their_reach_and_a_revoke(self):
        self.install()
        self.turn_on()
        gid = self.store.create_grant("c1", "Maple phone", ["read", "write"])
        self.store.set_zone(gid, "Work", True, False, marker=mod("context").zone_marker(self.root, "Work"))
        out = self.draw()
        self.assertIn("Maple phone", out)
        self.assertIn('data-revoke="%s"' % gid, out)
        self.assertIn("can read and write", out)
        work = re.search(r'<li class="rreach walled" data-zone="Work".*?</li>', out, re.S).group(0)
        self.assertRegex(work, r'data-rr="read" checked')
        self.assertNotRegex(work, r'data-rr="write" checked')
        self.assertIn("On since", work)
        self.assertRegex(out, r'<li class="rreach open" data-zone="Personal"')

    def test_the_notice_is_in_the_page_for_each_walled_zone_before_it_can_be_turned_on(self):
        self.install()
        self.turn_on()
        self.store.create_grant("c1", "Maple phone", ["read"])
        out = self.draw()
        notice = (EXTRA / "notice.md").read_text().strip().replace("{zone}", "Work")
        work = re.search(r'<li class="rreach walled" data-zone="Work".*?</li>', out, re.S).group(0)
        self.assertIn('<p class="hint rnotice" hidden>', work)
        self.assertIn(notice.replace("&", "&amp;").replace("'", "&#x27;"), work)
        self.assertIn("data-rconfirm", out)
        self.assertRegex(work, r'data-rr="write"[^>]* disabled')                    # a read-only grant cannot be given writes

    def test_a_connection_that_only_reads_says_so_and_shows_its_own_notice_before_a_walled_zone(self):    # #735, A16
        self.install()
        self.turn_on()
        self.store.create_grant("c1", "Maple phone", ["read", "write"], None, "reader")
        self.store.create_grant("c2", "Birch tablet", ["read"])
        out = self.draw()
        self.assertIn("reads in every zone you give it, and never writes", out)
        rows = {re.search(r"<b>([^<]+)</b>", row).group(1): row for row in out.split('<li class="rgrant"')[1:]}
        mine = rows["Maple phone"]
        reader = (EXTRA / "notice-reader.md").read_text().strip().replace("{zone}", "Work")
        shown = lambda text: text.replace("&", "&amp;").replace("'", "&#x27;")
        self.assertIn(shown(reader), mine)
        self.assertNotIn(shown((EXTRA / "notice.md").read_text().strip().replace("{zone}", "Work")), mine)
        theirs = rows["Birch tablet"]
        self.assertIn(shown((EXTRA / "notice.md").read_text().strip().replace("{zone}", "Work")), theirs)       # the ordinary one for a connection that may write
        self.assertRegex(mine, r'data-rr="write"[^>]* disabled')                                                 # and no way to turn a write on

    def seed_write(self, gid, verb, zone, state, finished, words="SECRETWORDS of the change"):
        """A receipt as the service keeps it: one record in its operations folder, for a grant by the short hash of its id."""
        import hashlib
        folder = self.state.home() / "operations"
        folder.mkdir(parents=True, exist_ok=True)
        op = "%016x" % int(finished)
        rec = {"id": op, "grant": hashlib.sha256(gid.encode("utf-8")).hexdigest()[:12], "verb": verb, "zone": zone, "state": state,
               "created": finished - 2, "finished": finished, "receipt": {"ok": state == "saved", "say": words}}
        (folder / (op + ".json")).write_text(json.dumps(rec), encoding="utf-8")

    def test_each_connection_lists_its_last_changes_from_the_receipts_and_never_their_words(self):         # #736
        import time
        self.install()
        self.turn_on()
        gid = self.store.create_grant("c1", "Maple phone", ["read", "write"])
        other = self.store.create_grant("c2", "Birch tablet", ["read", "write"])
        now = time.time()
        for i in range(7):
            self.seed_write(gid, "todo-add", "Personal", "saved", now - 100 * (7 - i))
        self.seed_write(gid, "park", "Personal", "refused", now - 5)
        self.seed_write(other, "wrap", "Personal", "saved", now - 50)
        rows = {g["name"]: g for g in self.state.view(self.root)["grants"]}
        mine = rows["Maple phone"]["writes"]
        self.assertEqual(5, len(mine))
        self.assertEqual(["park", "todo-add", "todo-add", "todo-add", "todo-add"], [w["verb"] for w in mine])
        self.assertEqual(["Not saved", "Saved"], [mine[0]["state"], mine[1]["state"]])
        self.assertEqual([w["verb"] for w in rows["Birch tablet"]["writes"]], ["wrap"])
        out = self.draw()
        block = [r for r in out.split('<li class="rgrant"')[1:] if "<b>Maple phone</b>" in r][0]
        self.assertIn('<details class="rwrites"><summary>Its last changes</summary>', block)
        self.assertIn("park in Personal. <b>Not saved</b>", block)
        self.assertNotIn("SECRETWORDS", out)
        for word in ("wrap",):
            self.assertNotIn(word, block)                                                                  # the other connection's change is not listed here

    def test_a_connection_that_has_saved_nothing_says_so_in_one_sentence(self):                           # #736
        self.install()
        self.turn_on()
        self.store.create_grant("c1", "Maple phone", ["read", "write"])
        self.assertIn("It has not saved anything in the last seven days.", self.draw())

    def test_the_limits_are_shown_in_details_and_say_they_are_settings_of_this_mac(self):                  # #736
        self.install()
        self.turn_on()
        out = self.draw()
        self.assertIn("Each connection may make 60 calls a minute and read 500 records a day. A request may be 128 KB.", out)
        self.state.set_limits({"calls_per_minute": 30})
        self.assertIn("may make 30 calls a minute", self.draw())
        details = re.search(r'<details class="rdetails"><summary>Details</summary>.*?</details>', out, re.S).group(0)
        self.assertIn("remote-limits", details)

    def test_nothing_secret_is_drawn(self):
        self.install()
        self.turn_on()
        gid = self.store.create_grant("c1", "Maple phone", ["read"])
        pair = self.store.issue(gid, "c1", ["read"], "https://home.example.test/mcp")
        out = self.draw()
        for secret in (pair["access"], pair["refresh"], self.store.sha(pair["access"])):
            self.assertNotIn(secret, out)

    def test_every_state_says_preview_and_has_plain_words(self):
        pages = []
        pages.append(self.draw())                                                   # not installed
        self.install()
        pages.append(self.draw())                                                   # off
        self.turn_on()
        pages.append(self.draw())                                                   # on
        self.state.set_status("paused")
        pages.append(self.draw())                                                   # paused
        self.role("roaming")
        pages.append(self.draw())                                                   # roaming
        for out in pages:
            self.assertIn("Preview", out)
            text = re.sub(r"<details.*?</details>", "", out, flags=re.S)             # Details is where a technical word may live
            text = re.sub(r"<[^>]+>", " ", text)
            for bad in ("/Users", "~/", ".py", "launchctl", "settings.json", "127.0.0.1", "Traceback", "stdout", "--"):
                self.assertNotIn(bad, text)

    def test_reading_writes_nothing(self):
        self.install()
        status.settings_data(self.root)
        self.assertFalse(Path(os.environ["GARRICK_REMOTE_HOME"]).exists())

    def test_the_section_is_in_settings_after_walls_and_listed_in_the_nav(self):
        self.install()
        full = self.full()
        self.assertIn('id="remote-settings"', full)
        self.assertLess(full.index('id="walls-settings"'), full.index('id="remote-settings"'))
        self.assertLess(full.index('id="remote-settings"'), full.index('id="look-settings"'))
        self.assertRegex(full, r'data-setgo="remote-settings">Remote access<')

    def test_a_garrick_without_the_extra_draws_the_section_as_not_installed_and_nothing_breaks(self):
        full = self.full()
        self.assertIn('data-state="missing"', full)

    def test_the_script_sends_only_the_remote_verb_and_the_reach_choices_are_separate(self):
        js = status.SETREMOTE_JS
        self.assertIn("verb:'remote'", js)
        for action in ("enable", "pause", "resume", "off", "pair", "zone", "revoke"):
            self.assertIn("'%s'" % action, js)
        self.assertNotIn("fetch(", js)
        self.assertNotIn("XMLHttpRequest", js)


class Document(Case):
    def test_the_document_holds_the_remote_part_and_only_when_asked(self):
        self.install()
        doc = view_settings.read(self.root, REPO / "extras" / "status", only=("remote",))
        self.assertEqual(set(doc), {"api", "remote"})
        self.assertTrue(doc["remote"]["installed"])
        self.assertEqual(doc["remote"]["label"], "Preview")
        self.assertNotIn("remote", view_settings.read(self.root, REPO / "extras" / "status", only=("desk",)))
        json.dumps(view_settings.read(self.root, REPO / "extras" / "status"))

    def test_a_reader_that_fails_leaves_the_part_not_installed(self):
        self.install()
        (self.root / "System" / "remote").unlink()
        (self.root / "System" / "remote").mkdir()
        (self.root / "System" / "remote" / "state.py").write_text("raise RuntimeError('x')")
        self.assertFalse(view_settings.remote(self.root)["installed"])


if __name__ == "__main__":
    unittest.main()
