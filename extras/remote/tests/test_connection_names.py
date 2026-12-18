"""The owner's name for a connection, from the sign-in page to what the connection writes (#897).

    <runtime python> -m unittest test_connection_names        (from extras/remote/tests)

The name is typed on the sign-in page or in Settings. The page escapes it. Revoking one of two connections of one client leaves the other working.
No mark, no log line and no note has it: a connection named after a zone, a party and a path writes as the client's own name says, and the name is
looked for in every file of the workspace, its git history and the service's state folder. Invented names only.
"""
from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_marks as marked  # noqa: E402
from remote_fixture import mod  # noqa: E402
from service_fixture import Raw  # noqa: E402
from test_signin import Case  # noqa: E402
from tools import marks, writes  # noqa: E402

HOSTILE = '"><script>alert(1)</script><b title=\'x'


class AtTheSignInPage(Case):
    def row(self):
        return self.store.listing()[0]

    def test_the_name_typed_there_is_kept_beside_the_clients_own(self):
        self.raw.sign_in(label="  Claude,\n personal account ")
        row = self.row()
        self.assertEqual(("Claude, personal account", "Test phone", "this computer"), (row.get("label"), row["name"], row["returns"]))
        self.assertRegex(row["connected_at"], r"^\d{4}-\d\d-\d\d \d\d:\d\d$")

    def test_no_name_is_no_fault(self):
        self.raw.sign_in()
        self.assertEqual("", self.row().get("label"))

    def test_a_name_longer_than_the_box_takes_is_cut(self):
        self.raw.sign_in(label="n" * 500)
        self.assertEqual("n" * 60, self.row().get("label"))

    def test_the_page_asks_for_it_and_says_what_a_connection_is(self):
        self.raw.register()
        page = self.raw.http.get(self.raw.authorize().headers["location"]).text
        self.assertIn('name="label" maxlength="60"', page)
        self.assertIn("Every device that uses this sign-in shares it.", page)

    def test_a_name_that_is_markup_comes_back_as_text_on_the_page_of_a_wrong_code(self):
        self.raw.register()
        done = self.raw.consent(self.raw.authorize(), code="abcdef", label=HOSTILE)
        self.assertEqual(400, done.status_code)
        self.assertNotIn("<script", done.text)
        self.assertNotIn("<b title", done.text)
        self.assertIn("&quot;&gt;&lt;script&gt;alert(1)&lt;/script&gt;&lt;b title=&#x27;x", done.text)          # what was typed is still in its box

    def test_two_of_one_client_named_apart_and_revoking_one_leaves_the_other_working(self):
        other = Raw(self.served, self)
        first, second = self.raw.sign_in(label="Phone"), other.sign_in(label="Phone")                        # even under one typed name
        rows = self.store.listing()
        self.assertEqual(["Phone", "Phone"], [r.get("label") for r in rows])
        self.assertEqual(2, len({r["short"] for r in rows}))
        self.assertEqual({"Test phone", "Test phone 2"}, {r["name"] for r in rows})
        gid = self.store.lookup_access(first["access_token"])["grant"]
        self.assertTrue(self.act.run(self.ws, {"action": "rename", "grant": gid, "name": "Old phone"})["ok"])
        self.assertTrue(self.act.run(self.ws, {"action": "revoke", "grant": gid})["ok"])
        self.assertEqual(401, self.raw.mcp(first["access_token"]).status_code)
        self.assertEqual(400, self.raw.refresh(first["refresh_token"]).status_code)
        self.assertEqual(200, other.mcp(second["access_token"]).status_code)
        self.assertEqual(200, other.refresh(second["refresh_token"]).status_code)

    def test_no_line_of_the_log_has_it(self):
        for label, code in (("ZEBRANAME one", None), ("ZEBRANAME two", "abcdef")):
            raw = Raw(self.served, self)
            raw.register()
            done = raw.consent(raw.authorize(), code=code, label=label)
            if code is None:
                token = raw.token(parse_qs(urlsplit(done.headers["location"]).query)["code"][0]).json()["access_token"]
                raw.mcp(token, body={"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "stub-who", "arguments": {}}})
        self.act.run(self.ws, {"action": "rename", "grant": self.grant_id(), "name": "ZEBRANAME three"})
        logs = [p for p in self.state_dir.rglob("*.log*") if p.is_file()]
        self.assertTrue(logs and any("stub-who" in p.read_text() for p in logs))
        for path in [p for p in self.state_dir.rglob("*") if p.is_file() and p.name != "auth.json"]:
            self.assertNotIn("ZEBRANAME", path.read_text(errors="replace"), path.name)


class InWhatItWrites(marked.MarkCase):
    LABEL = "ZEBRANAME Personal Birch Entry /Users/jo/Zones/Personal"

    def test_a_connection_named_after_a_zone_a_party_and_a_path_leaves_no_trace_of_the_name(self):
        store, ctx = mod("store"), mod("context")
        gid = store.create_grant("client-one", "Maple phone", ["read", "write"], label=self.LABEL, host="claude.ai")
        self.assertEqual(self.LABEL, store.listing()[0]["label"])
        real = ctx.session_for(self.root, gid)                                    # the Session the service makes, from the stored grant
        self.assertEqual("Maple phone", real.name)
        self.assertNotIn("ZEBRANAME", repr(real))
        self.as_connection(real.name)
        self.s.grant_id = gid
        self.w = writes.Writes(self.s)
        out = self.do_wrap()[1]
        self.assertEqual("saved", out["state"], out)
        for verb, fields in (("note-add", dict(project=marked.PROJECT, thread=marked.THREAD, text="Dana confirmed. LABELNOTE")),
                             ("todo-add", dict(text="Call Dana LABELTODO")),
                             ("checkpoint", dict(project=marked.PROJECT, thread=marked.THREAD,
                                                 items=[{"id": "d1", "kind": "decided", "said": "The price holds. LABELCHECK"}]))):
            op, out = self.go(verb, **fields)
            self.assertEqual("saved", out["state"], out)
            self.assertNotIn("ZEBRANAME", repr(out))
        self.assertIn("(remote: Maple phone)", (self.work / "Todo.md").read_text())                          # the client's name is what a mark has
        self.assertNotIn("ZEBRANAME", repr(marks.origin(real, "Work", self.root)))
        for base in (self.root, self.remote):
            for path in [p for p in base.rglob("*") if p.is_file() and p.name != "auth.json"]:
                self.assertNotIn(b"ZEBRANAME", path.read_bytes(), str(path))
        history = subprocess.run(["git", "-C", str(self.work), "log", "--all", "-p", "--format=full"], capture_output=True, text=True).stdout
        self.assertIn("LABELNOTE", history)
        self.assertNotIn("ZEBRANAME", history)

    def test_the_mark_of_a_nameless_client_ends_in_the_short_id_settings_shows(self):
        store = mod("store")
        gid = store.create_grant("client-one", "Personal phone", ["read", "write"])
        name = marks.origin(mod("context").session_for(self.root, gid), "Work", self.root)["name"]
        self.assertEqual("An assistant " + store.listing()[0]["short"][:4], name)


del Case      # the base case of another module: its own tests run there


if __name__ == "__main__":
    unittest.main()
