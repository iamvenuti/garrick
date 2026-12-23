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

READS = ["places", "thread_state", "search", "read", "owed", "list_files", "read_file"]
WRITES = ["save", "check_name", "prepare", "execute", "status"]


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
                    out["places"] = await call("places", {})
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
        self.assertEqual(sorted(READS + WRITES), out["names"])
        self.assertEqual(sorted(READS), sorted(manifest.served_tools(manifest.load())))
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
        self.assertTrue(searches and all(l["zone"] in ("Home", "Garden") and l["record"] == "-" for l in searches), searches)
        self.assertEqual(len(searches), len({l["zone"] for l in searches}))                                # one for each zone it asked
        self.assertEqual(out["read_id"], lines[0]["record"])
        self.assertIn(lines[0]["zone"], ("Home", "Garden"))                                                  # the zone the hit was in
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


if __name__ == "__main__":
    unittest.main()
