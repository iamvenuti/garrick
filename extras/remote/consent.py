#!/usr/bin/env python3
"""consent.py: the page where the owner lets an assistant in, with the code the Mac shows.

The page sits on the service's own address. It shows the name the assistant gave itself, two choices (read, write), a box for a name
of the owner's own (#897) and one for the six-digit pairing code that Settings shows at the Mac. A code works once and lives five minutes. Each sign-in request has its own five
tries: the fifth wrong code closes that request, and the others stay open. A flood across many requests reaches a shared ceiling, and a
request that no code was made for then takes no code for fifteen minutes. A request with a code is outside the ceiling.

The name on the page is the client's own word, so it is shown as text only, cut short, and never as markup. The page is never framed,
sends a referrer only to its own origin (so the form's post carries that origin, which `answer()` checks) and is never cached. The words are plain: no path, no key, no command.

Runs in the extra's own runtime.
"""
from __future__ import annotations

import html
import sys
from typing import Callable
from urllib.parse import urlsplit

from starlette.requests import Request
from starlette.responses import HTMLResponse, RedirectResponse, Response

sys.dont_write_bytecode = True

HEADERS = {"Cache-Control": "no-store", "Pragma": "no-cache", "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer",
           "X-Content-Type-Options": "nosniff"}
PAGE_HEADERS = dict(HEADERS, **{"Referrer-Policy": "same-origin"})       # the page and its form: a browser posts the page's own origin, never "null" (#825)
CSP = ("default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; frame-ancestors 'none'; "
       "form-action 'self' https://claude.ai https://claude.com https://chatgpt.com http://127.0.0.1:* http://localhost:*")
LOOK = ("body{font:16px/1.5 system-ui,sans-serif;max-width:30rem;margin:2rem auto;padding:0 1rem;color:#1a1a1a;background:#fff}"
        ".muted{color:#595959}"                                                          # the greys of file_pages.py: every line here is one to read
        "@media(prefers-color-scheme:dark){body{color:#eee;background:#161616}.muted{color:#b0b0b0}input,button{color:#eee;background:#222;border-color:#666}}"
        "h1{font-size:1.3rem}label{display:block;margin:.5rem 0}input[type=text]{font-size:1.4rem;letter-spacing:.3em;width:8em;"
        "padding:.3rem;border:1px solid #888;border-radius:6px}input.name[type=text]{font-size:1rem;letter-spacing:normal;width:100%;box-sizing:border-box}button{font-size:1rem;padding:.5rem 1.2rem;border-radius:6px;"
        "border:1px solid #888;cursor:pointer}.say{border-left:4px solid #b00;padding-left:.7rem}")


def page(body: str, status: int = 200) -> Response:
    text = ("<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
            "<title>Connect an assistant</title><style>%s</style></head><body>%s</body></html>" % (LOOK, body))
    return HTMLResponse(text, status_code=status, headers=dict(PAGE_HEADERS, **{"Content-Security-Policy": CSP}))


def minutes(seconds: int) -> str:
    n = max(1, (seconds + 59) // 60)
    return "%d minute%s" % (n, "" if n == 1 else "s")


def form(pid: str, name: str, say: str = "", ago: int = 0, rid: str = "", label: str = "") -> str:
    note = '<p class="say">%s</p>' % html.escape(say) if say else ""
    return ('<h1>Connect an assistant</h1>%s<p>%s asks to connect to your Garrick workspace on this Mac.</p>'
            '<p>This sign-in was started %s. Go on only if you started it yourself a moment ago. If you did not, close this page.</p>'
            '%s'
            '<form method="post" action="/consent"><input type="hidden" name="p" value="%s">'
            '<p>What may it do?</p>'
            '<label><input type="checkbox" name="read" value="1" checked> Read in the zones I turn on for it</label>'
            '<label><input type="checkbox" name="write" value="1"> Save notes and actions in them</label>'
            '<label><input type="checkbox" name="reader" value="1"> Instead, only read, in every zone I give it, and never save anything</label>'
            '<p><label for="label">A name for this connection, if you want one, so that you know it in Settings later</label>'
            '<input type="text" class="name" id="label" name="label" maxlength="60" autocomplete="off" placeholder="For example: My personal account" value="%s"></p>'
            '<p class="muted">A connection is one sign-in. Every device that uses this sign-in shares it.</p>'
            '<p>Type the six-digit code that Settings shows on your Mac.</p>'
            '<p><input type="text" name="code" inputmode="numeric" autocomplete="off" maxlength="6" pattern="[0-9]{6}" '
            'aria-label="Code from your Mac" required autofocus></p>'
            '<p><button type="submit">Connect</button></p></form>'
            '<p class="muted">After this it reaches no zone, open or walled, until you turn one on in Settings, under Remote access. Until then it can look in Knowledge and in the pages about Garrick.</p>'
            % (note, html.escape(name), ago_words(ago), ID % html.escape(rid) if rid else "", html.escape(pid, quote=True), html.escape(label, quote=True)))


ID = '<p>This is sign-in <b>%s</b>. Settings must show the same sign-in when you make the code.</p>'


def ago_words(seconds: int) -> str:
    n = max(0, int(seconds)) // 60
    return "less than a minute ago" if n < 1 else ("%d minute%s ago" % (n, "" if n == 1 else "s"))


def age(row, now: float) -> int:
    return int(now - float(row.get("made") or now))


UNSUPPORTED = page("<h1>Garrick could not start this sign-in</h1>"
                   "<p>Close this page and start again from your assistant.</p>", 400)      # every cause, so it names none and repeats nothing (M2)


GONE = page('<h1>This link has run out</h1><p>Start again from your assistant.</p>', 400)


CLOSED = page('<h1>This sign-in is closed</h1><p class="say">Too many wrong codes were typed on it. Start again from your assistant.</p>', 429)


SHUT = page('<h1>This sign-in is closed</h1><p class="say">Start again from your assistant.</p>', 429)          # a post the flood ceiling locked: no cause, as no code need have been typed on it


def locked(seconds: int) -> Response:
    return page('<h1>Try again later</h1><p class="say">Too many wrong codes were typed. This page takes a code again in about %s.</p>'
                % minutes(seconds), 429)


def routes(provider, store, clock: Callable[[], float], origin: str, log: Callable[[str], None] = None):
    """The two handlers of the consent page: (show, answer). `log(reason)` is told why a post was refused: a short word, never the code."""

    def said(reason: str) -> None:
        try:
            if log:
                log(reason)
        except Exception:
            pass                                         # a log that cannot be written never stops an answer


    def close(pid) -> None:
        """A post that was refused for its origin or by the lock closes the request it names, so that it leaves Settings' waiting list (#827).
        A wrong code does not: that request waits until its fifth try, so the code can be typed again."""
        try:
            store.close_request(str(pid or ""), clock())
        except Exception:
            pass                                         # a request that cannot be closed here still runs out by itself

    async def show(request: Request) -> Response:
        pid = request.query_params.get("p", "")
        row = store.get_pending(pid, clock())
        if not row:
            return GONE
        wait = store.consent_locked(clock(), str(row.get("rid") or ""))
        return locked(wait) if wait else page(form(pid, row["name"], ago=age(row, clock()), rid=str(row.get("rid") or "")))

    async def answer(request: Request) -> Response:
        sent = request.headers.get("origin")
        if sent and sent.rstrip("/") != origin.rstrip("/") and urlsplit(sent).hostname not in ("127.0.0.1", "localhost"):
            said("origin-null" if sent.strip().lower() == "null" else "origin-foreign")
            try:
                close((await request.form()).get("p"))
            except Exception:
                pass                                     # a body that does not read names no request
            return page("<h1>That did not come from this page</h1>", 403)
        data = await request.form()
        pid, code = str(data.get("p") or ""), str(data.get("code") or "")
        row = store.get_pending(pid, clock())
        if not row:
            said("gone")
            return GONE
        wait = store.consent_locked(clock(), str(row.get("rid") or ""))
        if wait:
            said("locked")
            close(pid)
            return SHUT                                  # the request is closed: the page says so, not that a later try would work
        classes = [c for c in ("read", "write") if data.get(c)]
        reader = bool(data.get("reader"))
        label = store.clean_label(data.get("label"))[:store.LABEL_MOST].strip()          # the owner's own text: cleaned and cut here, escaped in form()
        if reader and "write" in classes:
            return page(form(pid, row["name"], "Choose one: saving notes, or only reading in every zone. Not both.", age(row, clock()), str(row.get("rid") or ""), label), 400)
        if reader and "read" not in classes:
            classes = ["read"]                                 # reading in every zone is reading: the box for it needs no second tick
        if "read" not in classes:
            return page(form(pid, row["name"], "It needs to be allowed to read. Tick that box to connect.", age(row, clock()), str(row.get("rid") or ""), label), 400)
        if not store.check_pairing_code(code, clock(), str(row.get("rid") or "")):
            wait = store.consent_locked(clock(), str(row.get("rid") or ""))
            if store.get_pending(pid, clock()) is None:
                said("closed")
                return CLOSED                            # the fifth wrong code closed this request
            said("locked" if wait else "wrong-code")
            return locked(wait) if wait else page(form(pid, row["name"], "That code is not right, or it has run out.", age(row, clock()), str(row.get("rid") or ""), label), 400)
        target = provider.finish(pid, classes, "reader" if reader else "", label)
        if target is None:
            return GONE
        return RedirectResponse(target, status_code=302, headers=HEADERS)

    return show, answer
