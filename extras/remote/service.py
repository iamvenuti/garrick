#!/usr/bin/env python3
"""service.py: the remote access service: a remote MCP server for one owner's workspace.

    <the extra's python> service.py --workspace PATH         serve, on this computer's loopback only
    <the extra's python> service.py --workspace PATH --check say why it would not start, or "ok"

It runs in the extra's own runtime and starts at login (`launchagent.py`) while remote access is on. It listens on 127.0.0.1 only; the
address the assistant uses (`address.py`) is a relay or a proxy that forwards to this port. It is its own authorization server
(`provider.py`): there is no tool without a token, no token without the owner's pairing code, and no reach the owner did not set at the
Mac (`context.py`). It refuses to start when remote access is off or paused, when this computer is a roaming one, and when no address is
set; and a pause or an off closes every route at once, without a restart.

The tools are the extra's own (`tools/`, `register(server, session_for)`). Where that folder is not there the service serves none and says
so in its log. It changes no reach, no grant and no setting: those change in Settings at the Mac only.

Logs hold the time, the tool, the grant id, the outcome and the duration, and nothing else (`logs.py`); a failed call adds a reason from a fixed list.
"""
from __future__ import annotations

import argparse
import asyncio
from contextvars import ContextVar
import hashlib
import importlib.util
import json
import sys
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, Optional
from urllib.parse import parse_qsl, urlsplit

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True


def _sib(name: str):
    key = "garrick_remote_" + name
    mod = sys.modules.get(key)
    if mod is None:
        spec = importlib.util.spec_from_file_location(key, str(HERE / (name + ".py")))
        mod = importlib.util.module_from_spec(spec)
        sys.modules[key] = mod
        try:
            spec.loader.exec_module(mod)
        except BaseException:
            sys.modules.pop(key, None)
            raise
    return mod


LOGGED: ContextVar = ContextVar("garrick_remote_logged", default=None)       # the call's own flag: has a line been written for it


def said_once() -> None:
    """Say that the call in hand has its own log line, so the middleware that logs every call writes none."""
    flag = LOGGED.get()
    if flag is not None:
        flag["done"] = True


HOST = "127.0.0.1"                       # the only address this service listens on
MCP_PATH = _sib("address").MCP_PATH
MAX_BODY = 64 * 1024                     # a sign-in request is small
SIGN_IN_PATHS = ("/register", "/token", "/consent", "/authorize", "/revoke")


def quiet() -> None:
    """Nothing the libraries log may leave this process: a traceback can hold the arguments of a call, and a call can hold a record. The
    service's own log (logs.py) is the only one, and it has no field for text."""
    import logging
    logging.disable(logging.CRITICAL)


def refusal(ws: Path) -> str:
    """Why the service must not start: "" when it may."""
    st = _sib("state")
    cfg = st.settings()
    if cfg["status"] == "paused":
        return "Remote access is paused."
    if cfg["status"] != "on":
        return "Remote access is off."
    reason = st.host_refusal(ws)
    if reason:
        return reason
    url = cfg["address"]["url"]
    if not url:
        return "Remote access has no address yet."
    from urllib.parse import urlsplit
    p = urlsplit(url)
    if p.scheme != "https" and (p.hostname or "") not in ("127.0.0.1", "localhost"):
        return "The address is not a secure one."
    return ""


class Guard:
    """The outermost layer: while remote access is not on, every route answers 503 and nothing else runs; the sign-in routes are counted
    and slowed or refused when one caller knocks too often; a sign-in request that is too big is refused before it is read."""

    SLOW_SECONDS = 1.5

    def __init__(self, app, active: Callable[[], bool], trust_forwarded: Callable[[], bool], clock: Callable[[], float] = time.time,
                 mcp_body: Callable[[], int] = lambda: 128 * 1024, known: Callable[[str, str], bool] = lambda kind, secret: False,
                 end_links: Callable[[], None] = lambda: None):
        self.app, self.active, self.trust, self.clock, self.mcp_body = app, active, trust_forwarded, clock, mcp_body
        self.limits = _sib("limits").routes()
        self.file_pages, self.of_a_file = _sib("limits").file_pages(), _sib("limits").FILE_PAGES
        self.good_links, self.known = _sib("limits").good_links(), known
        self.end_links = end_links
        self.address = _sib("address")

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        path, method = scope.get("path", ""), scope.get("method", "GET")
        if not self.active():
            if path.startswith(self.of_a_file):
                await asyncio.to_thread(self.end_links)          # a pause ends every link, and this answer is the first to know of it
            return await self._say(send, 503, b'{"error":"unavailable"}')
        if path == MCP_PATH and method in ("POST", "PUT", "PATCH"):
            # The tool endpoint (#736): no request over the limit is read into a parser, whatever its Content-Length says, and none is
            # asked who sent it before it is counted: the body is small, or the answer is 413.
            limit = self.mcp_body()
            headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers", [])}
            try:
                size = int(headers.get("content-length") or 0)
            except ValueError:
                size = limit + 1
            if size > limit:
                return await self._say(send, 413, b'{"error":"too_large"}')
            body, more = b"", True
            while more:
                msg = await receive()
                if msg["type"] != "http.request":
                    return await self._say(send, 400, b'{"error":"bad_request"}')
                body += msg.get("body", b"")
                more = msg.get("more_body", False)
                if len(body) > limit:
                    return await self._say(send, 413, b'{"error":"too_large"}')
            sent = [False]

            async def replay_mcp():
                if not sent[0]:
                    sent[0] = True
                    return {"type": "http.request", "body": body, "more_body": False}
                return await receive()
            return await self.app(scope, replay_mcp, send)
        if path in SIGN_IN_PATHS and method != "OPTIONS":
            headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers", [])}
            try:
                size = int(headers.get("content-length") or 0)
            except ValueError:
                size = MAX_BODY + 1
            if size > MAX_BODY:
                return await self._say(send, 413, b'{"error":"too_large"}')
            if method in ("POST", "PUT", "PATCH"):
                body, more = b"", True
                while more:                                  # no Content-Length can be trusted: count what really arrives
                    msg = await receive()
                    if msg["type"] != "http.request":
                        return await self._say(send, 400, b'{"error":"bad_request"}')
                    body += msg.get("body", b"")
                    more = msg.get("more_body", False)
                    if len(body) > MAX_BODY:
                        return await self._say(send, 413, b'{"error":"too_large"}')
                sent = [False]

                async def replay():
                    if not sent[0]:
                        sent[0] = True
                        return {"type": "http.request", "body": body, "more_body": False}
                    return await receive()
                receive_for_app = replay
            else:
                receive_for_app = receive
            caller = self.address.caller((scope.get("client") or ("", 0))[0], headers, self.trust())
            verdict, wait = self.limits[path].hit(caller, self.clock())
            receive = receive_for_app
            if verdict == "refuse":
                return await self._say(send, 429, b'{"error":"slow_down"}', [(b"retry-after", str(int(wait) + 1).encode())])
            if verdict == "slow":
                await asyncio.sleep(self.SLOW_SECONDS)
        if path.startswith(self.of_a_file):                  # a link's page (#951, #1017): counted here, and its body is limited where it is received, piece by piece
            headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers", [])}
            kind, _, secret = path[1:].partition("/")
            if self.known(kind, secret):                         # a link that is there is counted by itself, so a flood of others never shuts it
                verdict, wait = self.good_links.hit(hashlib.sha256(path.encode("utf-8", "replace")).hexdigest(), self.clock())
            else:
                caller = self.address.caller((scope.get("client") or ("", 0))[0], headers, self.trust())
                verdict, wait = self.file_pages.hit(caller, self.clock())
            if verdict == "refuse":
                return await self._say(send, 429, b'{"error":"slow_down"}', [(b"retry-after", str(int(wait) + 1).encode())])
            if verdict == "slow":
                await asyncio.sleep(self.SLOW_SECONDS)
        return await self.app(scope, receive, send)

    @staticmethod
    async def _say(send, status: int, body: bytes, more=()):
        await send({"type": "http.response.start", "status": status,
                    "headers": [(b"content-type", b"application/json"), (b"cache-control", b"no-store"), *more]})
        await send({"type": "http.response.body", "body": body})


class OncePerHour:
    """At most one log line per word an hour (fix round M2, L7): an anonymous caller who is refused again and again writes at most four lines
    an hour, about a hundred a day, so it cannot push the read audit out of the log. The words are a fixed few, so the table stays small."""

    def __init__(self, write: Callable[[str], None], clock: Callable[[], float], every: float = 3600.0):
        self.write, self.clock, self.every, self.due = write, clock, every, {}

    def __call__(self, word: str) -> None:
        now = self.clock()
        if now < self.due.get(word, float("-inf")):
            return
        self.due[word] = now + self.every
        try:
            self.write(word)
        except Exception:
            pass                                            # a log that cannot be written never stops an answer


class Built:
    """What `build` makes: the ASGI app, the pieces a test drives, and the address it was built for."""

    def __init__(self, **kw: Any):
        self.__dict__.update(kw)


def build(ws: Path, fetch=None, tools=None, clock: Callable[[], float] = time.time) -> Built:
    """Make the service for a workspace. `tools` is the module whose `register(server, session_for)` adds the tools; where it is None the
    extra's own `tools/` is used, and where that is not there either, none are served. `fetch` gets a client's metadata document."""
    from mcp.server.auth.handlers.authorize import AuthorizationHandler
    from mcp.server.auth.handlers.metadata import MetadataHandler
    from mcp.server.auth.middleware.auth_context import get_access_token
    from mcp.server.auth.routes import build_metadata, cors_middleware
    from mcp.server.auth.settings import AuthSettings, ClientRegistrationOptions, RevocationOptions
    from mcp.server.mcpserver import MCPServer
    from mcp.server.transport_security import TransportSecuritySettings
    from mcp_types import CallToolResult, TextContent
    from pydantic import AnyHttpUrl
    from starlette.requests import Request
    from starlette.responses import JSONResponse, Response
    from starlette.routing import Route
    from urllib.parse import urlsplit

    ws = Path(ws)
    st, store, ctx, logs = _sib("state"), _sib("store"), _sib("context"), _sib("logs")
    provider_mod, consent = _sib("provider"), _sib("consent")
    why = refusal(ws)
    if why:
        raise RuntimeError(why)
    try:
        ctx.carry_over(ws)                                  # the zones that each connection from before 0.110.0 reaches, once (#1014)
    except Exception:
        pass                                                # a connection that did not get them gets them at its next request, or at the next start
    cfg = st.settings()
    address = _sib("address")
    issuer = cfg["address"]["url"]
    resource = address.connector(issuer)
    seen_role = {"at": 0.0, "ok": True}

    def active() -> bool:
        """On now, at the address the service was built for, on a computer that may serve. The role is looked at every few seconds, the switch on every call."""
        now = time.monotonic()
        if now - seen_role["at"] > 5:
            seen_role["ok"] = not st.host_refusal(ws)
            seen_role["at"] = now
        now_cfg = st.settings()
        return now_cfg["status"] == "on" and now_cfg["address"]["url"] == issuer and seen_role["ok"]

    provider = provider_mod.Provider(store, issuer, resource, active, fetch or provider_mod.fetch_document, clock)
    options = ClientRegistrationOptions(enabled=True, valid_scopes=list(provider_mod.SCOPES), default_scopes=["read"])
    server = MCPServer(
        "garrick", instructions="Garrick's workspace, read and written for its owner. It answers only inside what the owner allowed. "
        "Call places first. Every later call sends the handle that the last answer gave; a call without one is refused, and the answer says to call places first.",
        auth_server_provider=provider,
        auth=AuthSettings(issuer_url=AnyHttpUrl(issuer), resource_server_url=AnyHttpUrl(resource), validate_token_resource=True,
                          client_registration_options=options, revocation_options=RevocationOptions(enabled=True)))

    def session_for(request: Any = None):
        """The Session of the grant that made this call, from the token the call came with. Raises where there is no token, where remote access is not on,
        where the grant is gone or where it cannot read."""
        tok = get_access_token()
        if tok is None or not active() or str(tok.resource or "").rstrip("/") != resource.rstrip("/"):
            raise PermissionError("Sign in again.")
        try:
            session = ctx.session_for(ws, tok.subject or "", tok.scopes)
        except ValueError:
            raise PermissionError("Sign in again.") from None
        if "read" not in session.classes:
            raise PermissionError("Sign in again.")
        store.touch(session.grant_id, clock())
        return session

    show, answer = consent.routes(provider, store, clock, issuer, lambda why: logs.write("consent:" + why, "-", "refused"))
    server.custom_route("/consent", ["GET"])(show)
    server.custom_route("/consent", ["POST"])(answer)

    @server.custom_route("/health", ["GET"])
    async def health(request: Request) -> Response:
        return JSONResponse({"status": "ok"})

    async def log_calls(call_ctx, call_next):
        if getattr(call_ctx, "method", "") != "tools/call":
            return await call_next(call_ctx)
        began = time.monotonic()
        name = (getattr(call_ctx, "params", None) or {}).get("name", "")
        tok = get_access_token()
        outcome = "error"
        flag = {"done": False}
        token = LOGGED.set(flag)
        reason = "internal"
        try:
            result = await call_next(call_ctx)
            failed = getattr(result, "is_error", False) or (isinstance(result, dict) and result.get("isError"))
            outcome = "error" if failed else "ok"
            if failed:                                   # a word from a fixed list (#850), never the words of the answer
                reason = flag.get("raised") or logs.reason_of_result(result)
            return result
        except BaseException as exc:
            reason = logs.reason_of_exception(exc)
            raise
        finally:
            LOGGED.reset(token)
            if not flag["done"]:                         # one writer for each call (C2): a read or a limited call has written its own line
                logs.write(name, tok.subject if tok else "-", outcome, int((time.monotonic() - began) * 1000), reason=reason)

    server.middleware.append(log_calls)

    framework_call = server.call_tool

    async def call_tool(*args, **kwargs):
        """The framework turns what a call raised into an error result before the middleware sees it, words and all (L2). Its kind is
        read here, where it is still an exception, and handed to the line through the call's flag: never its message."""
        try:
            return await framework_call(*args, **kwargs)
        except BaseException as exc:
            flag = LOGGED.get()
            if flag is not None:
                flag["raised"] = logs.reason_of_exception(exc)
            raise

    server.call_tool = call_tool

    async def reader_view(call_ctx, call_next):
        """A connection that only reads (#735) lists no write tool, and a write tool it names is refused before anything runs."""
        method = getattr(call_ctx, "method", "")
        tok = get_access_token() if method in ("tools/list", "tools/call") else None
        grant = store.get_grant(tok.subject) if tok else None
        if not grant or grant.get("kind") != "reader":
            return await call_next(call_ctx)
        if method == "tools/call" and (getattr(call_ctx, "params", None) or {}).get("name") in ctx.WRITE_TOOLS:
            say = json.dumps({"error": "read_only", "say": ctx.READ_ONLY_SAY}, indent=2)
            return CallToolResult(content=[TextContent(type="text", text=say)], is_error=True)
        result = await call_next(call_ctx)
        if method != "tools/list":
            return result
        name = lambda t: t.get("name") if isinstance(t, dict) else getattr(t, "name", "")

        def shown(t):
            """`places` as it is for this kind: it reads every zone it is given at once, so it has no zone to choose (#908)."""
            if name(t) != "places":
                return t
            return dict(t, description=ctx.READER_PLACES) if isinstance(t, dict) else t.model_copy(update={"description": ctx.READER_PLACES})
        if isinstance(result, dict):
            return dict(result, tools=[shown(t) for t in result.get("tools", []) if name(t) not in ctx.WRITE_TOOLS])
        return result.model_copy(update={"tools": [shown(t) for t in result.tools if name(t) not in ctx.WRITE_TOOLS]})

    server.middleware.append(reader_view)

    async def session_view(call_ctx, call_next):
        """The tools for a Claude Code session (#952) are listed only for a connection the owner turned them on for. One that is called all the
        same answers for itself: a start is refused there, and the list and the end go on working for a session that is open."""
        result = await call_next(call_ctx)
        tok = get_access_token() if getattr(call_ctx, "method", "") == "tools/list" else None
        if tok is None:
            return result
        out = _sib("tools/session_start").unlisted(tok.subject, st.home())
        name = lambda t: t.get("name") if isinstance(t, dict) else getattr(t, "name", "")
        if isinstance(result, dict):
            return dict(result, tools=[t for t in result.get("tools", []) if name(t) not in out])
        return result.model_copy(update={"tools": [t for t in result.tools if name(t) not in out]})

    server.middleware.append(session_view)

    async def file_view(call_ctx, call_next):
        """The tools for a whole file (#1017, #951) are listed only for a connection the owner turned files on for, and to one that can write nothing
        only what gives a file. One that is called all the same refuses by itself."""
        result = await call_next(call_ctx)
        tok = get_access_token() if getattr(call_ctx, "method", "") == "tools/list" else None
        files_in = _of_the_tools("files_in")
        if tok is None or files_in is None:
            return result
        grant = store.get_grant(tok.subject) or {}
        out = files_in.unlisted(tok.subject, grant.get("kind") == "reader" or "write" not in grant.get("classes", ()))
        name = lambda t: t.get("name") if isinstance(t, dict) else getattr(t, "name", "")
        if isinstance(result, dict):
            return dict(result, tools=[t for t in result.get("tools", []) if name(t) not in out])
        return result.model_copy(update={"tools": [t for t in result.tools if name(t) not in out]})

    server.middleware.append(file_view)

    budget = _sib("limits").Budget(st.limits, clock)

    async def within_limits(call_ctx, call_next):
        """Calls a minute and records a day for each connection (#736). A call over a limit is refused before the tool runs, with the sentence
        an assistant can say aloud, and a tool that reads a record counts it once it has answered."""
        if getattr(call_ctx, "method", "") != "tools/call":
            return await call_next(call_ctx)
        tok = get_access_token()
        grant = tok.subject if tok else ""
        name = (getattr(call_ctx, "params", None) or {}).get("name", "")
        lim = _sib("limits")
        over = budget.call(grant, lim.weight(name, (getattr(call_ctx, "params", None) or {}).get("arguments"))) if grant else None
        if over is None and grant and name in lim.READ_TOOLS:
            over = budget.reading(grant)
        if over is not None:
            logs.write(name, grant, "limited", 0)
            said_once()
            say = json.dumps({"error": over[0], "say": over[1], "wait_seconds": over[2]}, indent=2)
            return CallToolResult(content=[TextContent(type="text", text=say)], is_error=True)
        result = await call_next(call_ctx)
        if grant and name in lim.READ_TOOLS and (getattr(result, "is_error", False) or (isinstance(result, dict) and result.get("isError"))):
            budget.give_back(grant)                      # a call that answered with an error read no record
        return result

    server.middleware.append(within_limits)

    served = tools
    if served is None:
        path = HERE / "tools" / "__init__.py"
        if path.is_file():
            spec = importlib.util.spec_from_file_location("garrick_remote_tools", str(path), submodule_search_locations=[str(HERE / "tools")])
            served = importlib.util.module_from_spec(spec)
            sys.modules["garrick_remote_tools"] = served
            spec.loader.exec_module(served)
    if served is not None and hasattr(served, "register"):
        import inspect
        takes = inspect.signature(served.register).parameters

        def on_read(grant, tool, zone, record, ms):
            logs.write(tool, grant, "ok", ms, zone=zone, record=record)           # the zone and the id of the record, never its text (#736)
            said_once()
        if "on_read" in takes:
            served.register(server, session_for, on_read=on_read)
        else:
            served.register(server, session_for)
        tools_note = "tools"
    else:
        tools_note = "no-tools"
    logs.write(tools_note, "-", "started", 0)

    def _of_the_tools(name: str):
        """A module of the tools that are served, or None where they have none of that name (a test's own)."""
        return sys.modules.get("%s.%s" % (getattr(served, "__name__", ""), name))

    host = urlsplit(issuer).netloc
    security = TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=["127.0.0.1:*", "localhost:*", host],
        allowed_origins=["http://127.0.0.1:*", "http://localhost:*", issuer])
    app = server.streamable_http_app(streamable_http_path=MCP_PATH, json_response=True, stateless_http=True, transport_security=security,
                                     host=HOST)
    metadata = build_metadata(server.settings.auth.issuer_url, None, options, RevocationOptions(enabled=True)).model_copy(update={
        "client_id_metadata_document_supported": True, "token_endpoint_auth_methods_supported": ["none"],
        "authorization_response_iss_parameter_supported": True})
    provider.iss = str(metadata.issuer)                    # the one value, so the metadata and the answers can never differ
    app.router.routes.insert(0, Route("/.well-known/oauth-authorization-server",
                                      endpoint=cors_middleware(MetadataHandler(metadata).handle, ["GET", "OPTIONS"]),
                                      methods=["GET", "OPTIONS"]))

    # Guard limits the body before this route. Keep the SDK's own handler, including its PKCE and scope checks.
    handler = AuthorizationHandler(provider)

    said_refused = OncePerHour(lambda cause: logs.write("authorize:" + cause, "-", "refused"), clock)

    def refused(cause: str) -> Response:
        """One page for every cause, with nothing of the request in it (M2). The log gets the cause as a fixed word, for the owner, at most
        once an hour for each word."""
        said_refused(cause)
        return consent.UNSUPPORTED

    async def authorize(request: Request) -> Response:
        try:
            params = request.query_params if request.method == "GET" else await request.form()
        except Exception:
            return refused("request")                      # a body that does not parse gets the same page, never the framework's own error
        # Check the literal address before the SDK normalises it. An omitted callback takes the document's sole address.
        if len(params.getlist("client_id")) != 1 or len(params.getlist("redirect_uri")) > 1:
            return refused("request")
        client_id = params.get("client_id")
        if not isinstance(client_id, str):
            return refused("request")
        callback = provider_mod.EXACT_DOCUMENTS.get(client_id)
        if callback and params.get("redirect_uri", callback) != callback:
            return refused("address")
        response = await handler.handle(request)
        if response.status_code == 400:                   # no valid pair to redirect to: never echo the request in the page
            return refused("fetch" if provider.fetch_failed(client_id) else "client")
        where = response.headers.get("location")
        if where and any(k == "error" for k, _ in parse_qsl(urlsplit(where).query, keep_blank_values=True)):
            response.headers["location"] = provider_mod.with_iss(where, provider.iss)       # RFC 9207, including errors (#730)
        return response

    app.router.routes.insert(0, Route("/authorize", endpoint=authorize, methods=["GET", "POST"]))
    known, end_links = (lambda kind, secret: False), (lambda: None)
    if _of_the_tools("files_in") is not None:                # the two pages of a link: no sign-in, so they come after Guard and before nothing else
        files_in, file_links = _of_the_tools("files_in"), _of_the_tools("file_links")
        file_links.LINKS.start(issuer, active, clock, files_in.link_ended)
        known, end_links = file_links.LINKS.known, file_links.LINKS.sweep
        app.router.routes[0:0] = _sib("file_pages").routes(files_in, file_links, logs)
    app.add_middleware(Guard, active=active, trust_forwarded=lambda: st.address()["trust_forwarded"], clock=clock,
                       mcp_body=lambda: st.limits()["body_kb"] * 1024, known=known, end_links=end_links)
    return Built(app=app, server=server, provider=provider, session_for=session_for, issuer=issuer, resource=resource, active=active,
                 port=cfg["port"])


def end_left_over() -> None:
    """The sessions whose holder died and whose connection is gone, ended at the start and not at the next call (#984)."""
    try:
        _sib("tools/session_start").sweep(_sib("state").home())
    except Exception:
        pass


def main(argv: Optional[list] = None) -> int:
    parser = argparse.ArgumentParser(description="Serve the workspace to a remote assistant, on this computer's loopback only.")
    parser.add_argument("--workspace", required=True)
    parser.add_argument("--check", action="store_true", help="say why it would not start, or ok")
    args = parser.parse_args(argv)
    ws = Path(args.workspace)
    why = refusal(ws)
    if args.check:
        print(why or "ok")
        return 0
    logs = _sib("logs")
    if why:
        logs.write("service", "-", "stopped", 0)
        print(why)
        return 0                                            # a clean stop: launchd does not start it again in a loop
    quiet()
    import uvicorn
    built = build(ws)
    files = sys.modules.get("garrick_remote_tools.files")
    if files is not None:
        files.clear_left_over()                             # what a service that was stopped while it read a file left behind
    files_in = sys.modules.get("garrick_remote_tools.files_in")
    if files_in is not None:
        files_in.clear_left_over()                          # and what an upload or a save did (#1017)
    threading.Thread(target=end_left_over, daemon=True).start()        # beside the service: it waits for a session to go
    logs.write("service", "-", "started", 0)
    uvicorn.run(built.app, host=HOST, port=built.port, log_level="critical", log_config=None, access_log=False, server_header=False,
                date_header=False, proxy_headers=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
