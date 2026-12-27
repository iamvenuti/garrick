#!/usr/bin/env python3
"""file_pages.py: the two public pages of remote access that need no sign-in: one gives one file, one takes one file (#951, #1017).

    /file/<secret>      GET   the file's name and size, and a button         POST  the file itself
    /upload/<secret>    GET   a box to choose one file                       POST  the file, as a form sends it

What stands for a sign-in is the secret in the address (tools/file_links.py). **A link that is wrong, old, used up or dead gets one answer:** one page, one status
and one set of headers, sent no sooner than a fixed moment after the request came. A GET or a HEAD, which is all a chat's preview robot
sends, uses nothing up: only the button does.

The pages load nothing, run no script, send no referrer, are never kept, framed or indexed, and say nothing of the workspace: no zone, no project and
no name of the owner's. Nothing here writes an address, a name or a cause anywhere: the service's log gets the word `file` or `upload`, the
connection, the zone, the outcome and the time.

**A download** is sent from a copy made for this one request, of the file as the walls let it be read now, and only when its SHA-256 is still the one the
chat was given. It is sent whole each time: a request for a part of it gets all of it, and a download that breaks off counts as one of the five.
**An upload** goes to a private file as it comes in, never into memory. The link is asked again while it comes, and once more when it is
whole. Then the link is spent, and tools/files_in.py decides.

Runs in the extra's own runtime.
"""
from __future__ import annotations

import asyncio
import html
import os
import re
import sys
import time
import unicodedata
from urllib.parse import quote

import anyio
from python_multipart.multipart import MultipartParser, parse_options_header
from starlette.requests import ClientDisconnect, Request
from starlette.responses import HTMLResponse, Response, StreamingResponse
from starlette.routing import Route

sys.dont_write_bytecode = True

FLOOR = 0.25                        # seconds a dead link's answer takes at least, whatever it is dead of
IDLE = 30                           # seconds an upload may stand still
AGAIN = 1.0                         # seconds between two looks at whether the link is alive while bytes go by
PIECE = 256 * 1024
HEADS = 16                          # headers of the one part of a form
FRAME = 64 * 1024                   # what a form adds to a file
SAVE_WAIT = 90                      # seconds the page waits for the save
CSP = "default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
HEADERS = {"Cache-Control": "no-store", "Pragma": "no-cache", "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer", "X-Content-Type-Options": "nosniff",
           "X-Robots-Tag": "noindex, nofollow, noarchive", "Cross-Origin-Resource-Policy": "same-origin", "Cross-Origin-Opener-Policy": "same-origin"}
LOOK = ("body{font:17px/1.5 system-ui,sans-serif;max-width:30rem;margin:2rem auto;padding:0 1rem;color:#1a1a1a;background:#fff;overflow-wrap:anywhere}"
        "h1{font-size:1.35rem;line-height:1.25}p{margin:.8rem 0}label{display:block;font-weight:600;margin:1.2rem 0 .5rem}"
        "input[type=file]{font:inherit;width:100%;box-sizing:border-box;padding:.8rem;border:1px solid #767676;border-radius:10px}"
        "button{font:inherit;font-weight:600;width:100%;min-height:3rem;margin-top:1rem;border:0;border-radius:10px;color:#fff;background:#1f5fbf;cursor:pointer}"
        ".name{font-weight:600}.muted{color:#595959;font-size:.95rem}.say{border-left:4px solid #b3261e;padding-left:.8rem}"
        "@media(prefers-color-scheme:dark){body{color:#eee;background:#161616}.muted{color:#b0b0b0}input[type=file]{border-color:#8a8a8a}button{color:#10203a;background:#9cc2ff}"
        ".say{border-color:#ff8a80}}")
KINDS = {".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
         ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation", ".pdf": "application/pdf", ".png": "image/png", ".jpg": "image/jpeg",
         ".jpeg": "image/jpeg", ".csv": "text/csv; charset=utf-8", ".txt": "text/plain; charset=utf-8", ".md": "text/markdown; charset=utf-8"}


def page(title: str, body: str, status: int = 200) -> Response:
    text = ('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            '<meta name="robots" content="noindex,nofollow"><title>%s</title><style>%s</style></head><body><main><h1>%s</h1>%s</main></body></html>'
            % (html.escape(title), LOOK, html.escape(title), body))
    return HTMLResponse(text, status_code=status, headers=dict(HEADERS, **{"Content-Security-Policy": CSP}))


def dead() -> Response:
    """The one answer of every link that does not work."""
    return page("This link does not work", "<p>It may have ended, or it was used already. Ask for a new one in your chat.</p>", 404)


def busy() -> Response:
    return page("Try again in a minute", "<p>This Mac is busy with other files. The link still works.</p>", 503)


def broken() -> Response:
    return page("That did not work", "<p>Ask for a new link in your chat.</p>", 500)


def says(words: str) -> str:
    return '<p class="say">%s</p>' % html.escape(words)


ONE_FILE = "Send one file. The page takes one at a time."
MAC_BUSY = "This Mac is busy with other files. Nothing was saved. The page still works: send the file again in a minute."
CHOOSE = "Choose a file first."
CUT_OFF = "The file did not arrive whole. Nothing was saved. Try again."
TOO_LARGE = "That file is too large. The page takes a file of up to 25 MB. Nothing was saved."


def upload_form(say: str = "", status: int = 200) -> Response:
    return page("Send a file to Garrick", (says(say) if say else "")
                + '<form method="post" enctype="multipart/form-data"><label for="file">Your file</label><input type="file" id="file" name="file" required '
                  'accept=".xlsx,.docx,.pptx,.png,.jpg,.jpeg,.csv,.txt"><button type="submit">Send</button></form>'
                  '<p class="muted">Excel, Word, PowerPoint, PNG, JPG, CSV or plain text, up to 25 MB. A PDF cannot be sent here yet. </p>'
                  '<p class="muted">The chat named the place beside this link. If you do not see it there, ask before you send.</p>'
                  '<p class="muted">The page takes one file and works for ten minutes. Keep it open until it says that the file was saved.</p>', status)


def attachment(name: str) -> str:
    """Content-Disposition for a name of any kind: a plain one for old programs, and the real one, with nothing in either that could end the line."""
    name = "".join(c for c in name if unicodedata.category(c)[0] != "C") or "file"
    plain = re.sub(r'[^A-Za-z0-9 ._()+,=-]', "_", unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii")).strip() or "file"
    return 'attachment; filename="%s"; filename*=UTF-8\'\'%s' % (plain, quote(name, safe=""))


class Form:
    """One file out of a form, written to `fd` as it comes in. Anything but one part called `file` is refused."""

    def __init__(self, boundary: bytes, fd: int, most: int):
        self.fd, self.most = fd, most
        self.name = self.why = None
        self.size, self.parts, self.done = 0, 0, False
        self.field, self.value, self.headers = b"", b"", {}
        self.parser = MultipartParser(boundary, {
            "on_part_begin": self.begin, "on_part_data": self.data, "on_header_field": lambda d, a, b: self.head("field", d[a:b]),
            "on_header_value": lambda d, a, b: self.head("value", d[a:b]), "on_header_end": self.header, "on_headers_finished": self.opened, "on_end": self.end},
            max_header_count=HEADS)

    def begin(self):
        self.parts += 1
        self.headers = {}
        if self.parts > 1:
            self.why = self.why or ONE_FILE

    def head(self, which, data):
        setattr(self, which, getattr(self, which) + data)
        if len(self.field) + len(self.value) > 8192:
            self.why = self.why or ONE_FILE

    def header(self):
        self.headers[self.field.lower()] = self.value
        self.field = self.value = b""

    def opened(self):
        _, options = parse_options_header(self.headers.get(b"content-disposition", b""))
        name = options.get(b"filename")
        if options.get(b"name") != b"file" or name is None or b"content-transfer-encoding" in self.headers:
            self.why = self.why or ONE_FILE
        else:
            try:
                self.name = name.decode("utf-8")
            except UnicodeDecodeError:
                self.name = name.decode("latin-1")

    def data(self, data, a, b):
        if self.why:
            return
        self.size += b - a
        if self.size > self.most:
            self.why = TOO_LARGE
            return
        view = memoryview(data)[a:b]
        while view:
            view = view[os.write(self.fd, view):]

    def end(self):
        self.done = True

    def feed(self, piece: bytes) -> None:
        try:
            self.parser.write(piece)
        except OSError:
            raise
        except Exception:
            self.why = self.why or CUT_OFF


def routes(files_in, file_links, logs):
    """The routes of the two pages, over the extra's own `tools`."""
    links = file_links.LINKS

    async def off_loop(work, *args):
        return await anyio.to_thread.run_sync(work, *args)

    async def dead_at(began: float) -> Response:
        await asyncio.sleep(max(0.0, FLOOR - (time.monotonic() - began)))
        return dead()

    def wrote(link, outcome: str, began: float, reason: str = "") -> None:
        logs.write(link.kind, link.grant, outcome, int((time.monotonic() - began) * 1000), zone=link.zone, record=link.what.get("file", ""), reason=reason)

    def safely(kind, get, post):
        async def handle(request: Request) -> Response:
            """One link found, and one way out for whatever goes wrong: no error leaves here with the address in it."""
            began = time.monotonic()
            try:
                link = await off_loop(links.find, kind, request.path_params.get("secret", ""))
                if link is None:
                    return await dead_at(began)
                return await (post if request.method == "POST" else get)(request, link, began)
            except Exception:
                pass
            return broken()
        return handle

    # ---- a file that goes out

    async def shown(request, link, began) -> Response:
        name, size = link.what["name"], files_in.files.size_said(link.what["size"])
        return page("A file for you", '<p class="name">%s</p><p>%s</p><form method="post"><button type="submit">Download</button></form>'
                                      '<p class="muted">This link works for ten minutes from when the chat made it.</p>' % (html.escape(name), html.escape(size)))

    async def sent(request, link, began) -> Response:
        if not links.take(link):
            return await dead_at(began)
        copy, why = None, ""
        try:
            copy, why = await off_loop(files_in.copy_of, link)
        finally:
            if copy is None:                                    # nothing was sent, so the use is not gone
                links.give_back(link, used=False)
            else:
                links.sent(link)
        if copy is None:
            if why == "gone":                                   # not given to this connection any more, or not the same file: the link is dead
                links.drop(link)
                wrote(link, "refused", began)
                return await dead_at(began)
            wrote(link, "error", began, "refused")
            return busy()
        state = {"left": link.what["size"]}

        async def body():
            looked = time.monotonic()
            while True:
                piece = await off_loop(copy.read, PIECE)
                if not piece:
                    return
                if time.monotonic() - looked > AGAIN:
                    looked = time.monotonic()
                    if await off_loop(links.session, link) is None:
                        raise ConnectionAbortedError()          # the owner took it away: the rest is not sent
                state["left"] -= len(piece)
                yield piece

        class Sent(StreamingResponse):
            async def __call__(self, scope, receive, send):
                try:
                    await super().__call__(scope, receive, send)
                finally:
                    copy.close()
                    wrote(link, "ok" if not state["left"] else "error", began, "cancelled")

        kind = KINDS.get(os.path.splitext(link.what["name"])[1].lower(), "application/octet-stream")
        return Sent(body(), media_type=None, headers=dict(HEADERS, **{
            "Content-Type": kind, "Content-Length": str(link.what["size"]), "Content-Disposition": attachment(link.what["name"]), "Accept-Ranges": "none",
            "Content-Security-Policy": "default-src 'none'; sandbox"}))

    # ---- a file that comes in

    async def asked(request, link, began) -> Response:
        return upload_form()

    async def received(request: Request, link, path) -> tuple:
        """(the name the form gave, "") for a file that arrived whole at `path`, else (None, why)."""
        kind, options = parse_options_header(request.headers.get("content-type", ""))
        boundary = options.get(b"boundary", b"")
        if kind != b"multipart/form-data" or not 0 < len(boundary) <= 200:
            return None, ONE_FILE
        length = request.headers.get("content-length", "")
        if length and (not length.isdigit() or int(length) > files_in.MOST + FRAME):
            return None, TOO_LARGE
        fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
        try:
            form, total, looked = Form(boundary, fd, files_in.MOST), 0, time.monotonic()
            stream = request.stream().__aiter__()
            while True:
                try:
                    piece = await asyncio.wait_for(stream.__anext__(), IDLE)
                except StopAsyncIteration:
                    break
                except (asyncio.TimeoutError, ClientDisconnect):
                    return None, CUT_OFF
                total += len(piece)
                if total > files_in.MOST + FRAME:
                    return None, TOO_LARGE
                await off_loop(form.feed, piece)
                if form.why:
                    return None, form.why
                if time.monotonic() - looked > AGAIN:
                    looked = time.monotonic()
                    if await off_loop(links.session, link) is None:
                        return None, "gone"
        finally:
            os.close(fd)
        if not form.done or form.parts != 1:
            return None, CUT_OFF
        return (form.name, "") if form.name and form.size else (None, CHOOSE)

    async def taken(request: Request, link, began) -> Response:
        if not links.take(link):
            return await dead_at(began)
        path, name, why = files_in.standing(link.id), None, CUT_OFF
        try:
            name, why = await received(request, link, path)
        except OSError:
            why = files_in.file_reach.FULL
        finally:                                                # also when the client went away in the middle
            if name is None:
                files_in.put_away(link.id)
                links.give_back(link)
                wrote(link, "error", began, "cancelled")
        if name is None:
            if why == "gone" or await off_loop(links.find, link.kind, request.path_params["secret"]) is None:
                return await dead_at(began)
            return upload_form(why, 413 if why == TOO_LARGE else 400)
        session = await off_loop(links.session, link)
        got = {}
        if session is not None:                                 # looked at before the link is spent, and nobody else can use the link meanwhile
            coming = files_in.Coming(session)
            try:
                clean, got = await off_loop(coming.looked_at, path, name)
            except BaseException:
                files_in.put_away(link.id)
                links.give_back(link)
                raise
            if got.get("say") == files_in.files.BUSY:
                files_in.put_away(link.id)
                links.give_back(link, used=False)
                wrote(link, "error", began, "refused")
                return upload_form(MAC_BUSY, 503)
            session = await off_loop(links.session, link)
        if session is None:                                     # the owner took it away while the last bytes came
            files_in.put_away(link.id)
            links.drop(link)
            wrote(link, "refused", began)
            return await dead_at(began)
        if not links.spend(link):
            files_in.put_away(link.id)
            wrote(link, "refused", began)
            return await dead_at(began)
        why = await off_loop(coming.arrived, link, path, clean, got)
        got = {}
        until = time.monotonic() + SAVE_WAIT
        while not why:
            got = await off_loop(coming.look, link.id)
            if got.get("state") != "running" or time.monotonic() > until:
                break
            await asyncio.sleep(0.3)
        wrote(link, "ok" if got.get("saved") else "refused", began)
        if got.get("saved"):
            return page("The file was saved", '<p class="name">%s</p><p>You can close this page and go back to your chat.</p>' % html.escape(str(got.get("file", ""))))
        if got.get("state") == "running":
            return page("The file has arrived", "<p>It is still being saved. Ask in your chat how it ended. You can close this page.</p>")
        return page("The file was not saved", says(why or str(got.get("say") or "")) + "<p>Ask for a new link in your chat to send another file.</p>", 400)

    return [Route("/%s/{secret:path}" % kind, endpoint=safely(kind, get, post), methods=["GET", "POST"])
            for kind, get, post in ((file_links.OUT, shown, sent), (file_links.IN, asked, taken))]
