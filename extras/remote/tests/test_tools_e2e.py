"""The real tools, end to end (decision 12): the service on loopback, the SDK's own OAuth client, and a fixture workspace
that has the status extra installed, so that a write runs the workspace's real page_action.py with `--via remote`.

Register, pairing code, token, initialize, tools/list equal to the served rows plus the five reads, a read, a note through
prepare, execute and status, a retry that returns the first receipt, and a walled zone refused.

Uses the fixtures of the service's own tests (`remote_fixture.py`, `service_fixture.py`). Where `extras/remote/service.py` is
not in the tree (this module is built on a branch of its own) it skips, and the release gate checks that it ran on the merge.
"""

from __future__ import annotations

import asyncio
import json
import re
import shutil
import subprocess
import sys
import time
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
EXTRA = HERE.parent
if not (EXTRA / "service.py").is_file():
    raise unittest.SkipTest("extras/remote/service.py is not in this tree: the service's own branch is not merged yet")

sys.path.insert(0, str(HERE))
sys.path.insert(0, str(EXTRA.parents[1] / "tests"))

from remote_fixture import REPO, mod  # noqa: E402
from service_fixture import Memory, ServiceCase, sdk_client  # noqa: E402
from fixtures import project_hub, thread_note, write  # noqa: E402

sys.path.insert(0, str(EXTRA))
from tools import manifest  # noqa: E402

READS = ["places", "thread_state", "search", "read", "owed", "browse", "list_files", "read_file"]
WRITES = ["save", "check_name", "prepare", "execute", "status", "session_preview", "session_start", "session_list", "session_end", "session_status"]


def data_of(result):
    for block in result.content:
        if getattr(block, "text", None):
            try:
                return json.loads(block.text)
            except ValueError:
                return {"text": block.text}
    return getattr(result, "structured_content", None) or {}


def git(folder, *args):
    return subprocess.run(["git", "-C", str(folder), *args], capture_output=True, text=True, check=True).stdout


class RealTools(ServiceCase):
    def setUp(self):
        super().setUp()
        ws = self.ws
        tools = ws / "System" / "tools"
        tools.unlink()                                                   # a copy, so that nothing writes into the repository
        shutil.copytree(str(REPO / "template" / "System" / "tools"), str(tools), ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copytree(str(REPO / "template" / "System" / "skills"), str(ws / "System" / "skills"), ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copytree(str(REPO / "extras" / "status"), str(ws / "System" / "status"), ignore=shutil.ignore_patterns("__pycache__", "app"))
        write(ws / "System" / "rules.md", "# Rules\n")
        shutil.copytree(str(REPO / "template" / "System" / "templates"), str(ws / "System" / "templates"))
        home = ws / "Zones" / "Home"
        write(home / "Todo.md", "# Home: open actions\n\n## Inbox\n\n- [ ] Cedar: book the plumber\n\n## Done\n")
        write(home / "Cedar" / "Cedar.md", project_hub("Home", "Cedar", "", ["Kitchen"]))
        write(home / "Cedar" / "Threads" / "Kitchen" / "Kitchen.md", thread_note("Cedar", "Kitchen", "", "Tiles are chosen. TILEMARK"))
        write(ws / "Zones" / "Work" / "Birch" / "Birch.md", project_hub("Work", "Birch", "", ["Pricing"]))
        write(ws / "Zones" / "Work" / "Birch" / "Threads" / "Pricing" / "Pricing.md", thread_note("Birch", "Pricing", "", "WORKMARK"))
        write(ws / "Zones" / "Work" / "Todo.md", "# Work\n\n## Inbox\n\n## Done\n")
        for zone in ("Home", "Work"):
            z = ws / "Zones" / zone
            (z / ".gitignore").write_text(".recall.sqlite*\n.sessions/\n")
            git(z, "init", "-q")
            git(z, "config", "user.name", "Test")
            git(z, "config", "user.email", "test@example.invalid")
            git(z, "config", "maintenance.auto", "false")
            git(z, "config", "gc.auto", "0")
            hook = z / ".git" / "hooks" / "pre-commit"
            hook.parent.mkdir(parents=True, exist_ok=True)
            hook.write_text("#!/bin/sh\n# Garrick wall check (a stand-in)\n")
            hook.chmod(0o755)
            git(z, "add", "-A")
            git(z, "commit", "-q", "-m", "start")

    def chatgpt(self, served, mode):
        """A stand-in signs in with the published document and hands its token to the SDK. No redirect is followed off loopback."""
        from contextlib import asynccontextmanager
        from urllib.parse import parse_qs, urlsplit
        import httpx2
        from mcp.client import Client
        from mcp.client.streamable_http import streamable_http_client
        from service_fixture import Raw
        raw = Raw(served, self, redirect="https://chatgpt.com/connector_platform_oauth_redirect")
        raw.client_id = "https://chatgpt.com/oauth/client.json"
        auth = raw.authorize()
        self.assertEqual(302, auth.status_code)
        self.assertTrue(auth.headers["location"].startswith(served.url + "/consent?p="))
        page = raw.http.get(auth.headers["location"])
        self.assertIn("ChatGPT asks to connect", page.text)
        self.assertIn("https://chatgpt.com", page.headers["content-security-policy"])
        done = raw.consent(auth, write=True)
        self.assertEqual(302, done.status_code)
        self.assertTrue(done.headers["location"].startswith(raw.redirect + "?"))
        params = parse_qs(urlsplit(done.headers["location"]).query)
        self.assertEqual([served.url + "/"], params["iss"])
        self.assertEqual(["st1"], params["state"])
        self.assertEqual("chatgpt.com", self.state.view(self.ws)["grants"][0]["returns"])
        token = raw.token(params["code"][0])
        self.assertEqual(200, token.status_code)
        token = raw.refresh(token.json()["refresh_token"])
        self.assertEqual(200, token.status_code)

        @asynccontextmanager
        async def transport():
            async with httpx2.AsyncClient(headers={"Authorization": "Bearer " + token.json()["access_token"]}, timeout=30) as http:
                async with streamable_http_client(served.mcp_url, http_client=http) as streams:
                    yield streams

        return Client(transport(), mode=mode)

    def drive(self, mode, chatgpt=False):
        act = mod("settings_actions")
        storage = Memory()

        async def fetch(url):
            self.assertEqual("https://chatgpt.com/oauth/client.json", url)
            return (HERE / "fixtures" / "chatgpt-client-metadata.json").read_bytes()

        served = self.serve(None, fetch=fetch if chatgpt else None)
        out = {}
        with served:
            if chatgpt:
                client = self.chatgpt(served, mode)
            else:
                client, _ = sdk_client(served, self.ws, act, storage, writes=True, mode=mode)

            kept = {"handle": None}

            async def call(name, args, bare=False):
                """A call as an assistant makes it: with the handle of the last answer (#735), unless a test sends it bare."""
                if name != "places" and not bare and kept["handle"]:
                    args = dict(args, handle=kept["handle"])
                got = data_of(await client.call_tool(name, args))
                if isinstance(got, dict) and got.get("handle"):
                    kept["handle"] = got["handle"]
                return got

            async def go():
                async with client:
                    out["names"] = sorted(t.name for t in (await client.list_tools()).tools)
                    out["signed_in"] = await call("places", {})                                # a new connection holds no zone (#1014)
                    out["early"] = await call("owed", {})
                    self.turn_on("Home")
                    out["asked"] = await call("places", {})
                    out["places"] = await call("places", {"zone": "Home"})
                    if chatgpt:
                        out["owed"] = await call("owed", {})
                    out["state"] = await call("thread_state", {"place": "Kitchen"})
                    out["search"] = await call("search", {"words": "tiles"})
                    ids = re.findall(r"\[([0-9a-f]{12}~[^\]]+)\]", out["search"].get("text", ""))
                    out["read"] = await call("read", {"id": ids[0]}) if ids else {}
                    out["read_id"] = ids[0] if ids else ""
                    out["files"] = await call("list_files", {"place": "Kitchen"})
                    ids = re.findall(r"\[([0-9a-f]{12}~f[0-9a-f]{16})\] Kitchen\.md", out["files"].get("text", ""))
                    out["file_id"] = ids[0] if ids else ""
                    out["file"] = await call("read_file", {"id": out["file_id"]})
                    out["work_files"] = await call("list_files", {"place": "Birch/Pricing"})
                    out["work_read"] = await call("places", {"zone": "Work"})
                    out["work_place"] = await call("thread_state", {"place": "Birch/Pricing"})
                    out["work_write"] = await call("prepare", {"verb": "note-add", "zone": "Work", "project": "Birch", "text": "x"})
                    out["wrap"] = await call("prepare", {"verb": "delete", "zone": "Home"})
                    made = await call("prepare", {"verb": "note-add", "zone": "Home", "project": "Cedar", "thread": "Kitchen",
                                                  "text": "The plumber comes on Tuesday. E2EMARK"})
                    out["made"] = made
                    first = await call("execute", {"operation_id": made["operation_id"]})
                    out["execute"] = first
                    end = time.time() + 90
                    while time.time() < end:
                        got = await call("status", {"operation_id": made["operation_id"]})
                        if got["state"] not in ("running", "prepared"):
                            break
                        await asyncio.sleep(0.3)
                    out["status"] = got
                    out["retry"] = await call("execute", {"operation_id": made["operation_id"]})
                    out["bare"] = await call("search", {"words": "tiles"}, bare=True)
                    out["bare_places"] = await call("places", {}, bare=True)
                    await call("places", {"zone": "Home"})                                    # that was a new chat, in no zone
                    out["save"] = await call("save", {"zone": "Home", "operation_id": "e2e-save-01", "changes": [
                        {"verb": "note-add", "project": "Cedar", "thread": "Kitchen", "text": "The tiler comes on Friday. E2ESAVE"},
                        {"verb": "todo-add", "text": "Pay the tiler E2ELINE"}, {"verb": "todo-done", "line": "book the plumber"},
                        {"verb": "park", "project": "Cedar", "thread": "Kitchen"}]})
                    end = time.time() + 90
                    while out["save"].get("state") == "running" and time.time() < end:
                        await asyncio.sleep(0.3)
                        out["save"] = await call("status", {"operation_id": "e2e-save-01"})
                    out["retry_prepare"] = await call("prepare", {"verb": "note-add", "zone": "Home", "project": "Cedar", "thread": "Kitchen",
                                                                  "text": "The plumber comes on Tuesday. E2EMARK", "operation_id": made["operation_id"]})

            asyncio.run(go())
        return out

    def test_chatgpt_signs_in_and_calls_every_tool(self):
        self.check("legacy", chatgpt=True)

    def test_chatgpt_signs_in_and_calls_every_tool_on_2026_07_28(self):
        self.check("2026-07-28", chatgpt=True)

    def check(self, mode, chatgpt=False):
        out = self.drive(mode, chatgpt)
        if chatgpt:
            self.assertIn("plumber", out["owed"]["text"])
        self.assertEqual(sorted(READS + WRITES[:5]), out["names"])                                         # the four of a session are off (#952)
        self.assertEqual(sorted(READS), sorted(manifest.served_tools(manifest.load())))
        self.assertIn("holds no zone", out["signed_in"]["text"])
        self.assertEqual("choose_zone", out["early"]["error"])
        self.assertIn("Should it work in Home?", out["asked"]["text"])
        self.assertNotIn("Cedar", out["asked"]["text"])
        self.assertIn("Cedar", out["places"]["text"])
        self.assertNotIn("Birch", out["places"]["text"])
        self.assertIn("Resume here", out["state"]["text"])
        self.assertIn("handle", out["places"])
        self.assertIn("TILEMARK", json.dumps(out["search"]) + out["state"]["text"])
        self.assertTrue(out["read_id"], out["search"])                                                       # #736: the read left a line
        log = [json.loads(l) for l in (self.state.home() / self.state.LOG_FILE).read_text().splitlines()]
        lines = [l for l in log if l["tool"] == "read"]
        self.assertEqual(1, len(lines))                                                                    # C2: one line for the call
        self.assertIn("zone", lines[0])
        states = [l for l in log if l["tool"] == "thread_state"]                                           # X3
        self.assertEqual(["Home"], [l["zone"] for l in states if "zone" in l])
        self.assertEqual(2, len(states))                                                                   # and the refused one, with no zone
        searches = [l for l in log if l["tool"] == "search" and "zone" in l]                               # (the bare call was refused, with no zone)
        self.assertTrue(searches and all(l["zone"] in ("Home", "Knowledge") and l["record"] == "-" for l in searches), searches)
        self.assertEqual(len(searches), len({l["zone"] for l in searches}))                                # one for each zone it asked
        self.assertEqual(out["read_id"], lines[0]["record"])
        self.assertIn(lines[0]["zone"], ("Home", "Knowledge"))                                                  # the zone the hit was in
        self.assertNotIn("TILEMARK", json.dumps(lines))
        self.assertIn("Resume here", out["file"]["text"], out["files"])                                      # #951: a file by its id, and a line for each call
        self.assertEqual("No such place. places() lists the projects and threads.", out["work_files"]["text"])
        self.assertEqual([("Home", "-")], [(l["zone"], l["record"]) for l in log if l["tool"] == "list_files" and "zone" in l])
        self.assertEqual([("Home", out["file_id"])], [(l["zone"], l["record"]) for l in log if l["tool"] == "read_file"])
        self.assertNotIn("Kitchen", json.dumps(log))
        self.assertEqual("new_context_required", out["work_read"]["error"])
        self.assertEqual("new_context_required", out["work_write"]["error"])
        self.assertEqual("No such place. places() lists the projects and threads.", out["work_place"]["text"])
        self.assertEqual("not_available", out["wrap"]["error"])
        self.assertEqual("prepared", out["made"]["state"])
        self.assertEqual("saved", out["status"]["state"], out["status"])
        self.assertEqual(out["status"]["say"], out["retry"]["say"])           # the first receipt
        self.assertEqual("saved", out["retry"]["state"])
        self.assertEqual(out["made"]["operation_id"], out["retry_prepare"]["operation_id"])
        self.assertEqual("call_places_first", out["bare"]["error"])                       # #735: a call with no handle is refused, but for places
        self.assertIn("handle", out["bare_places"])
        notes = [p for p in (self.ws / "Zones" / "Home" / "Cedar").rglob("*.md") if "E2EMARK" in p.read_text()]
        self.assertEqual(1, len(notes))
        self.assertEqual("", git(self.ws / "Zones" / "Home", "status", "--porcelain").strip())
        self.assertNotIn("E2EMARK", "".join(p.read_text() for p in (self.ws / "Zones" / "Work").rglob("*.md")))
        self.assertEqual("", git(self.ws / "Zones" / "Work", "status", "--porcelain").strip())
        self.assertEqual(("saved", 4), (out["save"].get("state"), len(out["save"].get("receipts", []))), out["save"])       # #963: four things, one write call
        self.assertEqual({"saved"}, {r["state"] for r in out["save"]["receipts"]})
        self.assertIn("status: parked", (self.ws / "Zones" / "Home" / "Cedar" / "Threads" / "Kitchen" / "Kitchen.md").read_text())
        self.assertEqual(1, (self.ws / "Zones" / "Home" / "Todo.md").read_text().count("E2ELINE"))
        self.assertEqual(1, len([l for l in log if l["tool"] == "save"]))
        self.assertNotIn("E2E", json.dumps(log))
        record = (self.state.home() / "operations" / (out["made"]["operation_id"] + ".json")).read_text()
        self.assertNotIn("E2EMARK", record)

    def test_a_failed_call_leaves_one_line_with_its_reason_and_nothing_else(self):
        """R4 (#850), through the service: the log the owner reads after a real failed call. A call with no handle, one that names a write tool on a connection that
        only reads, and one with a missing argument each leave one `error` line whose reason is a word from the fixed list, in the keys of any other line."""
        act = mod("settings_actions")
        log = self.state.home() / self.state.LOG_FILE

        def last_lines(count):
            return [json.loads(l) for l in log.read_text().splitlines()][-count:]

        out = {}
        served = self.serve(None)
        with served:
            client, _ = sdk_client(served, self.ws, act, Memory(), writes=False)
            reader, _ = sdk_client(served, self.ws, act, Memory(), writes=False, reader=True, port=19998)

            async def go():
                async with client:
                    first = data_of(await client.call_tool("places", {}))
                    out["no_handle"] = data_of(await client.call_tool("search", {"words": "tiles"}))
                    out["no_handle_line"] = last_lines(1)[0]
                    try:
                        await client.call_tool("read", {"handle": first["handle"]})
                    except Exception:
                        pass                                                    # a client that raises on a refused input still left the line
                    out["missing_line"] = last_lines(1)[0]
                async with reader:
                    out["opened"] = data_of(await reader.call_tool("places", {}))
                    out["read_only"] = data_of(await reader.call_tool("prepare", {"verb": "note-add", "zone": "Home", "text": "x", "handle": out["opened"]["handle"]}))
                    out["read_only_line"] = last_lines(1)[0]

            asyncio.run(go())
        self.assertEqual("call_places_first", out["no_handle"]["error"])
        self.assertEqual("read_only", out["read_only"]["error"])
        for name, tool, reason in (("no_handle_line", "search", "no_handle"), ("missing_line", "read", "bad_request"), ("read_only_line", "prepare", "read_only")):
            line = out[name]
            self.assertEqual((tool, "error", reason), (line["tool"], line["outcome"], line["reason"]), name)
            self.assertEqual({"t", "tool", "grant", "outcome", "ms", "reason"}, set(line), name)           # no message, path, code or name of the request

    def test_why_a_call_failed_is_read_from_the_frameworks_own_kind_not_from_words(self):
        """R2 (L2), through the service: a missing argument is the framework's validation error, `bad_request`; a tool of Garrick's that
        crashes, one that refuses in words that say "validation", and a tool nobody serves are `internal`; a call dropped while it runs is
        `cancelled`. Each leaves one line with the keys of any other error line."""
        import types

        def fake_tools():
            served = types.ModuleType("acme_tools")

            def register(server, session_for):
                @server.tool()
                def crashes(handle: str = "") -> str:
                    raise KeyError("Birch")                                    # a fault of the service, not of the caller

                @server.tool()
                def says_validation(handle: str = "") -> str:
                    from mcp.server.mcpserver.exceptions import ToolError
                    raise ToolError("validation of the ledger failed")         # words, not the framework's validation error

                @server.tool()
                def needs(word: str, count: int) -> str:
                    return "ok"

                @server.tool()
                def own_validation(handle: str = "") -> str:
                    import pydantic
                    pydantic.TypeAdapter(int).validate_python("Birch")      # L3: Garrick's own data that does not fit, after the check
                    return "ok"

                @server.tool()
                async def dropped(handle: str = "") -> str:
                    raise asyncio.CancelledError()                             # what a call's cancelled scope raises in the handler

            served.register = register
            return served

        act = mod("settings_actions")
        log = self.state.home() / self.state.LOG_FILE
        out = {}
        served = self.serve(fake_tools())
        with served:
            client, _ = sdk_client(served, self.ws, act, Memory(), writes=False)

            async def go():
                import anyio
                async with client:
                    for name, args in (("needs", {"word": "a"}), ("crashes", {}), ("says_validation", {}), ("own_validation", {}), ("nosuch", {}),
                                       ("dropped", {})):
                        with anyio.move_on_after(5):
                            try:
                                await client.call_tool(name, args)
                            except Exception:
                                pass
                        for _ in range(50):
                            lines = [json.loads(l) for l in log.read_text().splitlines()] if log.exists() else []
                            mine = [l for l in lines if l.get("tool") == name]
                            if mine:
                                break
                            await asyncio.sleep(0.1)
                        out[name] = mine

            asyncio.run(go())
        for name, reason in (("needs", "bad_request"), ("crashes", "internal"), ("says_validation", "internal"), ("own_validation", "internal"),
                             ("nosuch", "internal"), ("dropped", "cancelled")):
            self.assertEqual(1, len(out[name]), (name, out[name]))
            line = out[name][0]
            self.assertEqual(("error", reason), (line["outcome"], line.get("reason")), name)
            self.assertEqual({"t", "tool", "grant", "outcome", "ms", "reason"}, set(line), name)
        self.assertNotIn("Birch", log.read_text())
        self.assertNotIn("ledger", log.read_text())

    def test_the_whole_flow_on_the_handshake_revisions(self):
        self.check("legacy")

    def test_the_whole_flow_on_2026_07_28(self):
        self.check("2026-07-28")


class ASession(RealTools):
    """#952, through the whole service: sign-in, handle, preview, start, list and end, with a stand-in for `claude`. Home is open and Work is walled."""

    NAMES = ["session_end", "session_list", "session_preview", "session_start", "session_status"]

    test_chatgpt_signs_in_and_calls_every_tool = test_chatgpt_signs_in_and_calls_every_tool_on_2026_07_28 = None      # RealTools' own runs, not again here

    def setUp(self):
        super().setUp()
        import os
        from unittest import mock
        import test_tools_sessions as stand
        self.home = Path(self.ws).resolve().parent / "claude-home"
        self.home.mkdir()
        exe = self.home / "claude"
        exe.write_text(stand.STAND_IN)
        exe.chmod(0o755)
        (self.home / ".claude.json").write_text(json.dumps({"remoteDialogSeen": True, "projects": {str(Path(self.ws).resolve()): {"hasTrustDialogAccepted": True}}}))
        env = mock.patch.dict(os.environ, {"HOME": str(self.home), "GARRICK_CLAUDE": str(exe), "GARRICK_REMOTE_SECRET": "must-not-reach-it"})
        env.start()
        self.addCleanup(env.stop)
        served = self.serve(None)
        served.__enter__()
        self.addCleanup(lambda: served.__exit__(None, None, None))
        self.addCleanup(self.leave)
        self.served, self.handles = served, {}

    def leave(self):
        start = mod("tools/session_start")
        (self.home / "leave").touch()
        end = time.time() + 15
        while time.time() < end and any(start.alive(p.stem, self.state.home()) for p in (self.state.home() / "sessions").glob("*.run")):
            time.sleep(0.05)

    def sign_in(self, **how):
        """(token, grant id) of a new connection, with the handle of its first `places`."""
        from service_fixture import Raw
        self.raw, before = Raw(self.served, self), {g["id"] for g in self.store.listing()}
        token = self.raw.sign_in(**how)["access_token"]
        gid = next(g["id"] for g in self.store.listing() if g["id"] not in before)
        self.turn_on("Home", gid)
        self.call(token, "places", zone="Home")
        return token, gid

    def listed(self, token):
        return sorted(t["name"] for t in self.raw.mcp(token).json()["result"]["tools"] if t["name"].startswith("session_"))

    def call(self, token, name, **args):
        if name != "places":
            args["handle"] = self.handles[token]
        r = self.raw.mcp(token, body={"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": name, "arguments": args}}).json()["result"]
        got = json.loads(r["content"][0]["text"])
        self.handles[token] = got.get("handle") or self.handles.get(token)
        return dict(got, refused=bool(r.get("isError")))

    def switch(self, gid, on):
        return mod("settings_actions").run(self.ws, {"action": "sessions", "grant": gid, "on": on, "acknowledged": on})

    def calls(self):
        f = self.home / "calls"
        return [json.loads(line) for line in f.read_text().splitlines()] if f.exists() else []

    def test_from_the_sign_in_to_the_end_of_a_session(self):
        token, gid = self.sign_in(write=True)
        self.assertEqual([], self.listed(token))                                    # off: none is listed, and a start is refused
        for name in ("session_preview", "session_start"):
            self.assertEqual((True, "sessions_off"), (lambda g: (g["refused"], g["error"]))(self.call(token, name, zone="Home")))
        self.assertTrue(self.switch(gid, True)["ok"])
        self.assertEqual(self.NAMES, self.listed(token))
        shown = self.call(token, "session_preview", zone="Home", project="Cedar", thread="Kitchen")
        self.assertEqual((False, "preview", "Home, Kitchen"), (shown["refused"], shown.get("state"), shown.get("name")), shown)
        self.assertEqual("needs_confirmation", self.call(token, "session_start", zone="Home", project="Cedar", thread="Kitchen")["error"])
        self.assertEqual([], self.calls())
        on = self.call(token, "session_start", zone="Home", project="Cedar", thread="Kitchen", confirmation=shown["confirmation"])
        self.assertEqual((False, "started", "Open \u201cKitchen\u201d in \u201cCedar\u201d"), (on["refused"], on.get("state"), on.get("first")), on)
        one, = self.calls()
        self.assertEqual((["--permission-mode", "manual", "--remote-control", "Home, Kitchen"], str(Path(self.ws).resolve() / "Zones" / "Home")), (one["argv"], one["cwd"]))
        self.assertNotIn("must-not-reach-it", json.dumps(one["env"]))
        self.assertTrue(self.switch(gid, False)["ok"])                              # off again: what is open can still be listed and ended
        self.assertEqual(["session_end", "session_list", "session_status"], self.listed(token))
        row, = self.call(token, "session_list")["sessions"]
        self.assertEqual((on["session"], on["link"]), (row["session"], row["link"]))
        self.assertEqual("ended", self.call(token, "session_end", session=on["session"])["state"])
        self.assertEqual([], self.listed(token))
        self.assertEqual("no_session", self.call(token, "session_end", session=on["session"])["error"])
        text = (self.state.home() / self.state.LOG_FILE).read_text()
        log = [l for l in map(json.loads, text.splitlines()) if l["tool"].startswith("session_")]
        self.assertEqual([("session_preview", "sessions_off"), ("session_start", "sessions_off"), ("session_preview", None), ("session_start", "needs_confirmation"),
                          ("session_start", None), ("session_list", None), ("session_end", None), ("session_end", "no_session")],
                         [(l["tool"], l.get("reason")) for l in log])
        for l in log:
            self.assertEqual({"t", "tool", "grant", "outcome", "ms"}, set(l) - {"reason"})        # no zone on any of them
        for secret in ("Home", "Kitchen", "Cedar", on["link"].rsplit("/", 1)[1], on["session"], shown["confirmation"]):
            self.assertNotIn(secret, json.dumps(log))

    def test_the_list_of_tools_follows_each_of_the_two_switches(self):
        """Asked of the real service, which loads session_start.py by its path: one kind of session never hides the other's tools (#1018)."""
        turns = ["session_approve", "session_cancel", "session_read", "session_send"]
        token, gid = self.sign_in(write=True)
        work = lambda on: self.assertTrue(mod("settings_actions").run(self.ws, {"action": "switch", "grant": gid, "name": "work", "on": on, "acknowledged": on})["ok"])
        self.assertEqual([], self.listed(token))
        self.switch(gid, True)
        self.assertEqual(self.NAMES, self.listed(token))                            # the app's alone
        self.assertEqual("sessions_off", self.call(token, "session_preview", zone="Home", driven_by="garrick")["error"])
        work(True)
        self.assertEqual(sorted(self.NAMES + turns), self.listed(token))            # both
        self.switch(gid, False)
        self.assertEqual(sorted(self.NAMES + turns), self.listed(token))            # Garrick's alone
        self.assertEqual("sessions_off", self.call(token, "session_preview", zone="Home")["error"])
        self.assertEqual("no_claude", self.call(token, "session_preview", zone="Home", driven_by="garrick")["error"])     # it came as far as this stand-in's age
        tr, root = mod("tools/session_start").records(), self.state.home()
        sid = "0123456789abcdef"
        tr.of(root, sid).mkdir()
        tr.keep(root, tr.folder(root) / (sid + ".json"), {"id": sid, "grant": tr.ss.who(gid), "ws": str(self.ws), "zone": "Home", "marker": mod("context").zone_marker(self.ws, "Home"), "name": "Home", "created": time.time(),
                                                          "used": time.time(), "turns": 0, "opened": False, "conversation": "x"})
        work(False)
        self.assertEqual(["session_cancel", "session_end", "session_list", "session_read", "session_status"], self.listed(token))     # one is open: it can be seen and ended
        self.assertEqual("ended", self.call(token, "session_end", session=sid)["state"])
        self.assertEqual([], self.listed(token))

    def test_a_connection_that_only_reads_and_a_zone_outside_the_handle(self):
        token, gid = self.sign_in(reader=True)
        self.assertFalse(self.switch(gid, True)["ok"])
        mod("tools/session_start").allow(gid, True, self.state.home())             # even with the switch forced on in the file
        self.assertEqual([], self.listed(token))
        for name, args in (("session_preview", {"zone": "Home"}), ("session_start", {"zone": "Home", "confirmation": "0" * 20}), ("session_list", {}),
                           ("session_end", {"session": "0" * 16}), ("session_status", {})):
            self.assertEqual("read_only", self.call(token, name, **args)["error"], name)
        token, gid = self.sign_in(write=True)
        self.assertTrue(self.switch(gid, True)["ok"])
        for name, more in (("session_preview", {}), ("session_start", {"confirmation": "0" * 20})):
            got = self.call(token, name, zone="Work", project="Birch", **more)
            self.assertEqual("new_context_required", got["error"])
            self.assertNotIn("Birch", json.dumps(got))
        self.assertEqual([], self.calls())

    def test_what_cannot_be_read_lists_none_of_the_four(self):
        token, gid = self.sign_in(write=True)
        self.switch(gid, True)
        (self.state.home() / "sessions" / "allowed.json").write_text("{broken")
        self.assertEqual([], self.listed(token))


if __name__ == "__main__":
    unittest.main()
