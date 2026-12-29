"""One zone at a time in a chat, a required handle, and a connection that only reads (#735, gate A6 and A16).

    <runtime python> -m unittest test_reach        (from extras/remote/tests)

A6: several clients, parallel chats, fabricated and missing handles, and a connection used outside its reach, against the real Session.
The reader kind: its tool list holds no write tool, and every write is refused. A16: the notice for it is shown, and it is tested.
"""
from __future__ import annotations

import asyncio
import json
import sys
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import tools_support as support  # noqa: E402
from mcp.server.mcpserver import MCPServer  # noqa: E402
from remote_fixture import EXTRA, mod  # noqa: E402
from service_fixture import Raw, ServiceCase  # noqa: E402
from tools import common, register, writes  # noqa: E402

READS = ["places", "thread_state", "search", "read", "owed", "browse", "list_files", "read_file"]
WRITES = ["save", "check_name", "prepare", "execute", "status", "session_preview", "session_start", "session_list", "session_end", "session_status", "session_send", "session_read", "session_cancel", "session_approve"]
ARGS = {"places": {}, "thread_state": {"place": "Pricing"}, "search": {"words": "pallet"}, "read": {"id": "x"}, "owed": {}, "browse": {}, "list_files": {"place": "Pricing"}, "read_file": {"id": "x"},
        "save": {"zone": "Work", "operation_id": "a-save-01", "changes": [{"verb": "todo-add", "text": "x"}]}, "check_name": {"zone": "Work", "kind": "project", "name": "Gamma"},
        "prepare": {"verb": "todo-add", "zone": "Work", "text": "x"}, "execute": {"operation_id": "0" * 16},
        "status": {"operation_id": "0" * 16},
        "session_preview": {"zone": "Work"}, "session_start": {"zone": "Work"}, "session_list": {}, "session_end": {"session": "0" * 16}, "session_status": {}, "session_send": {"session": "0" * 16, "prompt": "x"}, "session_read": {"session": "0" * 16}, "session_cancel": {"session": "0" * 16},
            "session_approve": {"session": "0" * 16, "approval": "0" * 12, "answer": "no"}}


def said(made):
    return json.loads(made.content[0].text)


class RealSessions(support.ToolsCase):
    """The fixture workspace of the tools, with Work open and Personal walled, and the real Session of grants made in the real store."""

    def setUp(self):
        super().setUp()
        path = self.root / "System" / "context.md"
        path.write_text(path.read_text().replace("| Work | Client work | | walled |", "| Work | Client work | | open |"))
        (self.root / "System" / "remote").symlink_to(EXTRA)                       # remote access is installed in it
        self.ctx, self.store, self.act = mod("context"), mod("store"), mod("settings_actions")

    def grant(self, name="Phone", classes=("read", "write"), kind="", zone=None, write=False):
        gid = self.store.create_grant("client-" + name, name, list(classes), None, kind)
        if zone:
            said_ = self.act.run(self.root, {"action": "zone", "grant": gid, "zone": zone, "read": True, "write": write, "acknowledged": True})
            self.assertTrue(said_["ok"], said_)
        return gid

    def session(self, gid):
        return self.ctx.session_for(self.root, gid)

    def server(self, gid):
        server = MCPServer("t")
        register(server, lambda ctx: self.session(gid))
        return server

    def call(self, server, name, args=None, **more):
        return asyncio.run(server.call_tool(name, dict(ARGS[name] if args is None else args, **more)))


class TheHandleIsRequired(RealSessions):
    def test_a_call_with_no_handle_is_refused_on_every_tool_but_places(self):
        server = self.server(self.grant(zone="Personal", write=True))
        for name in READS + WRITES:
            made = self.call(server, name)
            if name == "places":
                self.assertFalse(made.is_error)
                continue
            self.assertTrue(made.is_error, name)
            self.assertEqual(common.NO_HANDLE, said(made)["error"], name)
            self.assertNotEqual(common.NEW_CHAT, said(made)["error"], name)
            self.assertEqual(common.NO_HANDLE_SAY, said(made)["say"], name)                      # #831: the fix in the same chat
            self.assertIn("call places first", said(made)["say"].lower(), name)
            self.assertNotIn("Personal", json.dumps(said(made)), name)

    def test_the_handle_places_gives_opens_the_other_tools(self):
        server = self.server(self.grant(zone="Work"))
        handle = said(self.call(server, "places", {"zone": "Work"}))["handle"]
        for name in ("thread_state", "search", "owed", "status"):
            self.assertNotEqual(common.NEW_CHAT, said(self.call(server, name, handle=handle)).get("error"), name)

    def test_a_blank_or_made_up_handle_is_not_a_handle(self):
        server = self.server(self.grant())
        good = said(self.call(server, "places"))["handle"]
        head, body, sig = good.split(".")
        for bad in ("", " ", "h1", "h1.x.y", "made-up", good[:-1] + ("0" if good[-1] != "0" else "1"), "h1.%s.%s" % (body, "0" * 32),
                    "h1.%s.%s" % (body[::-1], sig), "x" * 5000):
            for name in ("search", "read"):
                made = self.call(server, name, handle=bad)
                self.assertTrue(made.is_error, (name, bad[:20]))
                self.assertEqual(common.NO_HANDLE if bad == "" else common.NEW_CHAT, said(made)["error"], (name, bad[:20]))      # an empty handle is no handle (M2)

    def test_two_chats_of_one_connection_may_each_hold_a_handle_and_neither_sees_the_other_zone_change(self):
        gid = self.grant(zone="Work")
        server = self.server(gid)
        one, two = (said(self.call(server, "places", {"zone": "Work"}))["handle"] for _ in range(2))
        self.assertNotEqual(one, two)
        for h in (one, two):
            self.assertFalse(self.call(server, "owed", handle=h).is_error)
        self.assertTrue(self.act.run(self.root, {"action": "zone", "grant": gid, "zone": "Personal", "read": True, "acknowledged": True})["ok"])
        for h in (one, two):
            made = self.call(server, "owed", handle=h)
            self.assertEqual(common.NEW_CHAT, said(made)["error"])             # both old chats are told to start again

    def test_a_handle_of_one_connection_is_refused_on_another(self):
        a, b = self.grant("Alpha", zone="Work"), self.grant("Beta", zone="Work")
        sa, sb = self.server(a), self.server(b)
        ha, hb = (said(self.call(s, "places", {"zone": "Work"}))["handle"] for s in (sa, sb))
        self.assertTrue(self.call(sb, "owed", handle=ha).is_error)
        self.assertTrue(self.call(sa, "owed", handle=hb).is_error)
        self.assertFalse(self.call(sa, "owed", handle=ha).is_error)
        self.assertFalse(self.call(sb, "owed", handle=hb).is_error)

    def test_a_connection_used_outside_its_reach_is_refused_and_names_nothing(self):
        a = self.server(self.grant("Alpha", zone="Work"))                      # reaches Work (open) and not Personal (walled)
        h = said(self.call(a, "places", {"zone": "Work"}))["handle"]
        out = self.call(a, "places", {"zone": "Personal"}, handle=h)
        self.assertEqual(common.NEW_REACH, said(out)["error"])
        self.assertTrue(out.is_error)
        out = self.call(a, "prepare", {"verb": "note-add", "zone": "Personal", "project": "Birch Entry", "text": "x"}, handle=h)
        self.assertEqual(common.NEW_REACH, said(out)["error"])
        out = self.call(a, "thread_state", {"place": "Birch Entry"}, handle=h)
        self.assertTrue(out.is_error)
        self.assertNotIn("Birch", json.dumps(said(out)))


class TheReaderCannotWrite(RealSessions):
    def reader(self):
        return self.grant("Reader", kind="reader", zone="Personal")

    def test_every_write_is_refused_whatever_the_handle(self):
        server = self.server(self.reader())
        handle = said(self.call(server, "places"))["handle"]
        for name in WRITES:
            made = self.call(server, name, handle=handle)
            self.assertTrue(made.is_error, name)
            self.assertEqual("read_only", said(made)["error"], name)
            self.assertIn("only reads", said(made)["say"], name)

    def test_it_reads_two_walled_zones_at_once_and_a_writing_connection_never_does(self):
        gid = self.reader()
        self.assertTrue(self.act.run(self.root, {"action": "zone", "grant": gid, "zone": "Work", "read": True, "acknowledged": True})["ok"])
        self.assertTrue(self.session(gid).zone_allowed("Personal") and self.session(gid).zone_allowed("Work"))
        path = self.root / "System" / "context.md"
        path.write_text(path.read_text().replace("| Work | Client work | | open |", "| Work | Client work | | walled |"))
        writer = self.grant("Writer", zone="Personal", write=True)
        self.assertTrue(self.act.run(self.root, {"action": "zone", "grant": writer, "zone": "Work", "read": True, "acknowledged": True})["ok"])
        for zone in ("", "Work", "Personal"):
            chat = self.session(writer).within(zone)
            self.assertEqual([zone] if zone else [], [z for z in ("Personal", "Work") if chat.zone_allowed(z)])

    def test_the_writes_class_refuses_it_too_if_the_tool_were_reached(self):
        gid = self.reader()
        w = writes.Writes(self.session(gid))
        for zone in ("Work", "Personal"):
            self.assertEqual(common.NEW_REACH, w.prepare("todo-add", zone, text="x")["error"])
        self.assertEqual([], list(w.store.all()))


class TheServiceListsToolsByKind(ServiceCase):
    class Tools:
        @staticmethod
        def register(server, session_for):
            for name in ("places", "thread_state", "save", "check_name", "prepare", "execute", "status"):
                server.tool(name=name, description="A stand-in.")(lambda: {"ok": True})

    def setUp(self):
        super().setUp()
        mod("service").Guard.SLOW_SECONDS = 0
        self.addCleanup(lambda: setattr(mod("service").Guard, "SLOW_SECONDS", 1.5))
        self.served = self.serve(self.Tools)
        self.served.__enter__()
        self.addCleanup(lambda: self.served.__exit__(None, None, None))
        self.raw = Raw(self.served, self)

    def listed(self, token):
        r = self.raw.mcp(token)
        self.assertEqual(200, r.status_code, r.text)
        return sorted(t["name"] for t in r.json()["result"]["tools"])

    def called(self, token, name):
        body = {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": name, "arguments": {}}}
        r = self.raw.mcp(token, body=body)
        self.assertEqual(200, r.status_code, r.text)
        return r.json()["result"]

    def test_a_writing_connection_lists_the_write_tools(self):
        token = self.raw.sign_in(write=True)["access_token"]
        self.assertEqual(["check_name", "execute", "places", "prepare", "save", "status", "thread_state"], self.listed(token))

    def test_a_reader_lists_no_write_tool_and_is_refused_one_it_names(self):
        token = self.raw.sign_in(reader=True)["access_token"]
        self.assertEqual(["places", "thread_state"], self.listed(token))
        self.assertEqual("reader", self.store.listing()[0]["kind"])
        self.assertEqual(["read"], self.store.listing()[0]["classes"])
        for name in ("save", "check_name", "prepare", "execute", "status"):
            result = self.called(token, name)
            self.assertTrue(result["isError"], name)
            self.assertEqual("read_only", json.loads(result["content"][0]["text"])["error"], name)
        self.assertFalse(self.called(token, "places")["isError"])

    def test_a_reader_lists_places_in_the_words_it_always_had_and_a_writing_connection_in_the_new_ones(self):        # #908
        class Real:
            @staticmethod
            def register(server, session_for):
                from tools import registry
                registry.register(server, session_for)
        was = "The projects and threads this connection may reach, with their status. Name a zone to list only that one."       # as v0.99.0 lists it
        with self.serve(Real) as served:
            raw = Raw(served, self)
            for more, same in (({"reader": True}, True), ({"write": True}, False)):
                r = raw.mcp(raw.sign_in(**more)["access_token"])
                got = {t["name"]: t["description"] for t in r.json()["result"]["tools"]}
                self.assertEqual(same, got["places"] == was, got["places"])
                self.assertEqual(not same, "one zone at a time" in got["places"])

    def test_ticking_both_boxes_is_refused_on_the_page_and_nothing_connects(self):
        self.raw.register()
        r = self.raw.consent(self.raw.authorize(), write=True, reader=True)
        self.assertEqual(400, r.status_code)
        self.assertIn("Choose one", r.text)
        self.assertEqual([], self.store.listing())

    def test_the_server_tells_the_assistant_to_call_places_first_and_send_the_handle(self):
        said_ = self.served.built.server.instructions
        self.assertIn("Call places first", said_)
        self.assertIn("sends the handle that the last answer gave", said_)

    def test_the_page_offers_the_choice_in_plain_words(self):
        self.raw.register()
        page = self.raw.http.get(self.raw.authorize().headers["location"]).text
        self.assertIn('name="reader"', page)
        self.assertIn("only read, in every zone I give it", page)


if __name__ == "__main__":
    unittest.main()
