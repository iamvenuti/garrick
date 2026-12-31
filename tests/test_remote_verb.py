"""The page-only verb `remote` (#701, decision 7): Settings' switch for remote access, done only at the Mac.

    cd tests && python3 -m unittest test_remote_verb

The handler is the extra's own System/remote/settings_actions.py, which these tests replace with a fake one in a fixture
workspace. The core only checks the action, loads the module by path and hands the request over.
"""

from __future__ import annotations

import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True

import test_page_action as base  # noqa: E402

pa = base.pa

FAKE = '''
import json
from pathlib import Path

def run(ws, req):
    Path(ws, "System", "remote", "seen.json").write_text(json.dumps(req), encoding="utf-8")
    if req.get("grant") == "bad":
        return {"ok": False, "say": "No such grant."}
    if req.get("grant") == "boom":
        raise RuntimeError("secret detail")
    if req.get("grant") == "mute":
        return {"ok": True}
    return {"ok": True, "say": "Done: %s." % req["action"], "state": "on"}
'''


class RemoteVerbCase(base.ActionCase):
    def install(self, text=FAKE):
        folder = self.root / "System" / "remote"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "settings_actions.py").write_text(text, encoding="utf-8")

    def go(self, req, via="page"):
        return pa.perform(self.root, dict({"verb": "remote"}, **req), pa.ops_lib(self.root), via=via)[0]


class TestDeclared(RemoteVerbCase):
    def test_it_is_declared_page_only_and_a_verb(self):
        self.assertIn("remote", pa.ops_lib(self.root).DECLARED)
        self.assertIn("remote", pa.PAGE_ONLY)
        self.assertIn("remote", pa.VERBS)
        self.assertNotIn("remote", pa.ops_lib(self.root).RECORDED)

    def test_the_actions_are_the_eleven_and_the_extras_own(self):
        self.assertEqual(("enable", "pause", "resume", "off", "pair", "zone", "revoke", "rename", "sessions", "sessions-end", "switch"), pa.REMOTE_ACTIONS)
        from test_remote_names import mod
        self.assertEqual(pa.REMOTE_ACTIONS, mod("settings_actions").ACTIONS)

    def test_a_rename_from_a_remote_caller_a_session_the_ask_box_or_the_outbox_is_refused_as_the_pages_own(self):
        """#897: the owner's name for a connection is changed in the window only, and the extra is never reached."""
        self.install()
        for via in ("remote", "session", "ask", "outbox"):
            with self.subTest(via=via):
                out = self.go({"action": "rename", "grant": "g1"}, via=via)
                self.assertFalse(out["ok"], out)
                said = {"outbox": "the outbox carries only"}.get(via)
                self.assertTrue(said in out["say"] if said else out["say"] in (pa.PAGE_REFUSED, pa.REMOTE_REFUSED), out["say"])
        self.assertFalse((self.root / "System" / "remote" / "seen.json").exists())
        self.assertTrue(self.go({"action": "rename", "grant": "g1"})["ok"])                # the page's own request reaches it

    def test_every_caller_but_the_page_is_refused(self):
        self.install()
        for via in ("ask", "session", "outbox", "remote"):
            with self.subTest(via=via):
                out = self.go({"action": "enable"}, via=via)
                self.assertFalse(out["ok"], out)
        self.assertFalse((self.root / "System" / "remote" / "seen.json").exists())


class TestDispatch(RemoteVerbCase):
    def test_without_the_extra_it_says_so(self):
        out = self.go({"action": "enable"})
        self.assertEqual({"ok": False, "say": "Remote access is not installed."}, {k: out[k] for k in ("ok", "say")})

    def test_each_action_reaches_the_module(self):
        self.install()
        for action in pa.REMOTE_ACTIONS:
            with self.subTest(action=action):
                out = self.go({"action": action, "zone": "Work"})
                self.assertTrue(out["ok"], out)
                self.assertEqual("Done: %s." % action, out["say"])
                seen = json.loads((self.root / "System" / "remote" / "seen.json").read_text(encoding="utf-8"))
                self.assertEqual((action, "Work"), (seen["action"], seen["zone"]))

    def test_an_action_outside_the_eight_never_reaches_it(self):
        self.install()
        for action in ("delete", "", None, 3, ["enable"], "ENABLE"):
            with self.subTest(action=action):
                self.assertFalse(self.go({"action": action})["ok"])
        self.assertFalse(self.go({})["ok"])
        self.assertFalse((self.root / "System" / "remote" / "seen.json").exists())

    def test_the_fields_the_settings_page_sends_are_declared(self):
        """Settings' script sends adapter and address with enable, and acknowledged with zone (settings_remote.py)."""
        self.install()
        for req in ({"action": "enable", "adapter": "own", "address": "https://mcp.acme.example"},
                    {"action": "zone", "grant": "g1", "zone": "Work", "read": True, "write": False, "acknowledged": True},
                    {"action": "pair", "request": "ab12cd34"},
                    {"action": "rename", "grant": "g1", "name": "Claude, personal account"},
                    {"action": "sessions", "grant": "g1", "on": True, "acknowledged": True},
                    {"action": "sessions-end", "grant": "g1"},
                    {"action": "switch", "grant": "g1", "name": "files", "on": True, "acknowledged": True},
                    {"action": "revoke", "grant": "g1"}):
            with self.subTest(req=req):
                self.assertTrue(self.go(req)["ok"], req)

    def test_a_rename_from_the_window_reaches_the_store_and_its_name_is_in_no_other_file_the_verb_writes(self):
        """#897: through the real verb and the real extra: the name is in auth.json, and in no sentence of an answer, no record and no file beside it.
        The app is not run here: it keeps Settings' last document, the name with it, in its own folder (`kept/<scope>/settings.json`, the owner's alone)."""
        import tempfile
        from test_remote_names import EXTRA, mod
        (self.root / "System").mkdir(exist_ok=True)
        (self.root / "System" / "remote").symlink_to(EXTRA)
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"GARRICK_REMOTE_HOME": tmp, "GARRICK_REMOTE_LAUNCHCTL": tmp + "/none"}):
            gid = mod("store").create_grant("client-one", "Claude", ["read"])
            for via in ("remote", "session", "ask", "outbox"):
                self.assertFalse(self.go({"action": "rename", "grant": gid, "name": "ZEBRANAME"}, via=via)["ok"], via)
            self.assertEqual("", mod("store").listing()[0]["label"])
            out = self.go({"action": "rename", "grant": gid, "name": "ZEBRANAME"})
            self.assertTrue(out["ok"], out)
            self.assertEqual("ZEBRANAME", out["remote_view"]["grants"][0]["label"])            # the window's own panel, drawn and not kept
            self.assertNotIn("ZEBRANAME", out["say"])
            kept = [p for base in (self.root, Path(tmp)) for p in base.rglob("*") if p.is_file() and b"ZEBRANAME" in p.read_bytes()]
            self.assertEqual(["auth.json"], [p.name for p in kept])

    def test_the_docs_say_both_files_that_keep_the_name(self):
        """The store, and the app's kept copy of the Settings document, which carries each connection's name."""
        repo = Path(__file__).resolve().parent.parent
        app = (repo / "extras" / "status" / "app" / "AppLive.swift").read_text(encoding="utf-8")
        self.assertIn('"settings"', app.split("let liveKept = ", 1)[1].split("\n", 1)[0], "the app no longer keeps Settings' document: the docs' sentence is old")
        line = next(x for x in (repo / "docs" / "reference" / "remote-reach.md").read_text(encoding="utf-8").splitlines() if x.startswith("Your name for a connection is shown"))
        self.assertIn("kept in two files on this Mac", line)
        self.assertIn("the Mac app's copy of what Settings last showed", line)

    def test_the_action_log_names_a_rename_and_never_the_typed_name(self):
        """#897: the owner's name for a connection stays in the store. Done, refused or crashed, the log line leaves it out; another verb's name stays."""
        import tempfile
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"GARRICK_JOBS_DIR": tmp}):
            for ok, via in ((True, "page"), (False, "remote")):
                pa.audit({"verb": "remote", "action": "rename", "grant": "g1", "name": "ZEBRANAME"}, ok, "The name is saved.", via=via)
            pa.audit({"verb": "new-project", "zone": "Work", "name": "Acme Review"}, True, "Made.")
            log = (Path(tmp) / "page-actions.log").read_text(encoding="utf-8")
        self.assertEqual(3, len(log.splitlines()))
        self.assertNotIn("ZEBRANAME", log)
        self.assertIn('name="Acme Review"', log)

    def test_the_ask_windows_approvals_go_to_the_hold_for_the_page_alone(self):
        """#1018: what waits, and the owner's yes or no with the digest of the action shown. Not the extra's settings, no line in the log for a read, and no other caller."""
        import sys
        import tempfile
        import types
        seen = []
        hold = types.ModuleType("hold")
        hold.approvals = lambda ws: [{"approval": "ab" * 6}]
        hold.answer_approval = lambda *a: seen.append(a[1:]) or "No. That action does not run."
        hold.approval_outcome = lambda ws, sid, aid, digest: "late " + digest
        good = {"action": "approval", "session": "a" * 16, "approval": "ab" * 6, "digest": "c" * 64, "on": False}
        with mock.patch.dict(sys.modules, {"hold": hold}), tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"GARRICK_JOBS_DIR": tmp}):
            self.assertEqual([{"approval": "ab" * 6}], self.go({"action": "approvals"}).get("approvals"))
            self.assertNotIn("ended", self.go({"action": "approvals"}))
            shown = {"action": "approvals", "session": "a" * 16, "approval": "cd" * 6, "digest": "c" * 64}
            self.assertEqual({"approval": "cd" * 6, "say": "late " + "c" * 64}, self.go(shown).get("ended"))
            self.assertNotIn("ended", self.go(dict(shown, approval="ab" * 6)), "it still waits")
            self.assertNotIn("ended", self.go(dict(shown, session="../x")))
            out = self.go(good)
            self.assertEqual((True, "No. That action does not run."), (out["ok"], out["say"]))
            self.assertEqual([("a" * 16, "ab" * 6, "c" * 64, False, "mac")], seen)
            for bad in ({"digest": ""}, {"digest": 3}, {"session": "../../x"}, {"on": "yes"}, {"on": 1}, {"approval": None}):
                self.assertFalse(self.go(dict(good, **bad))["ok"], bad)
            for via in ("ask", "session", "outbox", "remote"):
                for req in (good, dict(good, on=True), {"action": "approvals"}):
                    self.assertFalse(self.go(req, via=via)["ok"], via)
            self.assertEqual(1, len(seen))
            pa.audit({"verb": "remote", "action": "approvals"}, True, "", via="page")
            self.assertEqual([], os.listdir(tmp))
            pa.audit({"verb": "remote", "action": "approvals"}, False, "no", via="session")
            self.assertEqual(["page-actions.log"], os.listdir(tmp))

    def test_an_undeclared_field_is_refused_by_name(self):
        self.install()
        out = self.go({"action": "enable", "path": "/etc"})
        self.assertFalse(out["ok"], out)
        self.assertFalse((self.root / "System" / "remote" / "seen.json").exists())

    def test_the_modules_refusal_and_fault_are_plain(self):
        self.install()
        self.assertEqual("No such grant.", self.go({"action": "revoke", "grant": "bad"})["say"])
        out = self.go({"action": "revoke", "grant": "boom"})
        self.assertFalse(out["ok"])
        self.assertNotIn("secret detail", json.dumps(out))
        out = self.go({"action": "revoke", "grant": "mute"})
        self.assertFalse(out["ok"], out)

    def test_a_module_that_does_not_load_counts_as_absent(self):
        self.install("def run(:\n")
        self.assertEqual("Remote access is not installed.", self.go({"action": "enable"})["say"])
        self.install("x = 1\n")
        self.assertEqual("Remote access is not installed.", self.go({"action": "enable"})["say"])

    def test_a_link_out_of_the_folder_is_not_followed(self):
        outside = Path(self._tmp.name).resolve() / "elsewhere.py"
        outside.write_text(FAKE, encoding="utf-8")
        folder = self.root / "System" / "remote"
        folder.mkdir(parents=True)
        os.symlink(outside, folder / "settings_actions.py")
        self.assertEqual("Remote access is not installed.", self.go({"action": "enable"})["say"])

    def test_opening_the_section_tells_the_extra_and_no_other_action_does(self):
        """#984: what is left of a session whose holder died ends when Settings opens. An extra of before 0.109.0 has no `opened`, and one that fails says nothing."""
        seen = self.root / "seen"
        body = "from pathlib import Path\ndef run(ws, req):\n    return {'ok': True, 'say': 'Done.'}\ndef view(ws):\n    return {'installed': True}\n"
        self.install(body)
        self.assertTrue(self.go({"action": "waiting"})["ok"])
        self.install(body + "def opened(ws):\n    Path(%r).write_text('x')\n" % str(seen))
        self.assertTrue(self.go({"action": "pause"})["ok"])
        self.assertFalse(seen.exists())
        self.assertTrue(self.go({"action": "waiting"})["ok"])
        self.assertTrue(seen.exists(), "opening Settings tells the extra nothing")


if __name__ == "__main__":
    unittest.main()
