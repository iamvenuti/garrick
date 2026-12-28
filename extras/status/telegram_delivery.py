#!/usr/bin/env python3
"""telegram_delivery.py: the Bot API client, and the only way a reply reaches Telegram (#570).

**Code sends, the assistant writes.** The assistant writes its answer into the exchange record; this file sends it. It
checks, every time, that the destination is the paired private chat and that the exchange belongs to that chat, and it
refuses any other destination. The assistant has no tool that sends to Telegram, so it cannot choose one, and nothing in
a message's text can: `deliver()` takes the chat from the pairing, never from the text.

**Text only.** A reply opens with its thread's name, so a wrong guess about the thread is seen at once. No `parse_mode` is
set, so Telegram would show a markdown mark as it is: `plain()` takes out `**` and `__` pairs and a heading's `#` before
the text goes (#928), and nothing else.

**The token** is read from the macOS Keychain (`security find-generic-password -s garrick-telegram -a bot -w`, which prints
the secret to this process's pipe and nowhere else): it is never an argument of a Garrick process, never written to a
file, a log or the status page, and `Bot` scrubs it from every error it raises. Store it once, by piping it in:
`security add-generic-password -s garrick-telegram -a bot -w` and typing it at the prompt.

**Delivery is tracked apart from the work.** A send that fails or times out is recorded as `uncertain`, and the work that
made the reply is never run again for it: Garrick records the uncertainty rather than promising exactly-once delivery.

**When nobody is at the Mac (#966).** `away` sends one message for a session that waits for the user, with a link that
starts a Claude voice conversation on an iPhone. agents_working.py starts it once a minute, in a process of its own, only
while *Settings › Notifications* has the choice on and a session waits. The Mac's own notice went out before it and does
not depend on it. The rule is in `away()`: the wait is at least a minute old and still open, the Mac is locked or has had
no input for five minutes, it is not quiet hours, and this wait was not told before. What cannot be read counts against
sending. What was told is written before the message goes, so a crash between the two loses the message and never repeats
it.

    python3 telegram_delivery.py away --workspace PATH      agents_working.py's rows on standard input

Standard library only, Python 3.9 or later.
"""

from __future__ import annotations

import argparse
import datetime as dt
import errno
import fcntl
import importlib.util
import json
import os
import plistlib
import re
import shutil
import socket
import ssl
import subprocess
import sys
import time
import urllib.error
import urllib.request
import xml.parsers.expat
from pathlib import Path
from typing import Callable, List, Optional, Tuple

sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

API = "https://api.telegram.org"
KEYCHAIN = ("garrick-telegram", "bot")
CHUNK = 3800                    # characters of one message; Telegram's own limit is 4096
TIMEOUT = 40                    # seconds a call waits (a long poll adds its own wait)
# The page that opens the iPhone shortcut named Garrick. It carries nothing about the workspace, and nothing is ever added to it.
VOICE_LINK = "https://iamvenuti.github.io/garrick/voice/"
IDLE = 5 * 60                   # seconds with no keyboard or pointer input before the user counts as away
SETTLED = 60                    # seconds a wait has been open before it goes further than the Mac: one answered at once never does
APART = 15 * 60                 # seconds between two messages: waits that begin in between are told together in the next
TRIES = 3                       # how often a wait is tried when the message certainly did not go
NAMED = 3                       # how many waits one message names
AWAY_DAYS = 2                   # days a told wait is remembered; agents_working.py lists none older than one
AWAY_FILE = "away.json"


class Refused(Exception):
    """A delivery this file will not make."""


class ApiError(Exception):
    """The Bot API said no, or could not be reached. Never carries the token. `unsent` is True when the request certainly
    did nothing: it was refused, or no connection was made."""

    def __init__(self, message: str, code: Optional[int] = None, certificate: bool = False, unsent: bool = False):
        super().__init__(message)
        self.code = code
        self.certificate = certificate
        self.unsent = unsent or certificate or (code is not None and 400 <= code < 500)


def never_connected(error: BaseException) -> bool:
    """True when the failure came before a connection: no such name, no network, or nobody listening."""
    why = getattr(error, "reason", None) or error
    return isinstance(why, (socket.gaierror, ConnectionRefusedError)) \
        or getattr(why, "errno", None) in (errno.ENETUNREACH, errno.EHOSTUNREACH, errno.ENETDOWN)


CERTIFICATE_LINE = ("This Python cannot verify Telegram's certificate. Run setup with /usr/bin/python3, which uses the macOS "
                    "Keychain.")


def is_certificate_failure(error: BaseException) -> bool:
    """True when `error`, its URLError reason or anything in its cause chain is a failed certificate check."""
    seen, todo = set(), [error]
    while todo:
        e = todo.pop()
        if not isinstance(e, BaseException) or id(e) in seen:
            continue
        seen.add(id(e))
        if isinstance(e, ssl.SSLCertVerificationError):
            return True
        todo += [getattr(e, "reason", None), e.__cause__, e.__context__]
    return False


def keychain_token(service: str = KEYCHAIN[0], account: str = KEYCHAIN[1]) -> Optional[str]:
    """The bot's token from the macOS Keychain, or None. The secret comes back on a pipe, never in an argument."""
    try:
        r = subprocess.run(["security", "find-generic-password", "-s", service, "-a", account, "-w"], capture_output=True, text=True,
                           timeout=20, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return None
    token = r.stdout.strip() if r.returncode == 0 else ""
    return token or None


class Bot:
    """A small Bot API client over urllib. `base` is the API's address: Telegram's, or a fake on localhost in a test."""

    def __init__(self, token: str, base: str = API):
        if not token:
            raise ApiError("no token")
        self._token, self.base = token, base.rstrip("/")

    def scrub(self, text: str) -> str:
        return str(text).replace(self._token, "<token>")

    def call(self, method: str, params: Optional[dict] = None, wait: float = 0) -> object:
        url = "%s/bot%s/%s" % (self.base, self._token, method)
        data = json.dumps(params or {}).encode("utf-8")
        req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT + wait) as r:
                body = json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            raise ApiError("the Bot API answered %d to %s" % (e.code, method), e.code) from None
        except (urllib.error.URLError, OSError, ValueError) as e:
            if is_certificate_failure(e):
                raise ApiError(CERTIFICATE_LINE, certificate=True) from None
            why = getattr(e, "reason", None) or e
            why = self.scrub(why) or type(e).__name__
            raise ApiError("the Bot API could not be reached for %s (%s)" % (method, why), unsent=never_connected(e)) from None
        if not isinstance(body, dict) or not body.get("ok"):
            code = body.get("error_code") if isinstance(body, dict) else None
            raise ApiError("the Bot API refused %s" % method, code)
        return body.get("result")

    def updates(self, offset: Optional[int] = None, timeout: int = 0, limit: int = 100) -> List[dict]:
        params = {"timeout": timeout, "limit": limit, "allowed_updates": ["message"]}
        if offset is not None:
            params["offset"] = offset
        return self.call("getUpdates", params, wait=timeout) or []

    def webhook_url(self) -> str:
        info = self.call("getWebhookInfo") or {}
        return str(info.get("url") or "") if isinstance(info, dict) else ""

    def send(self, chat_id: int, text: str, reply_to: Optional[int] = None) -> int:
        params = {"chat_id": chat_id, "text": text}
        if reply_to:
            params["reply_parameters"] = {"message_id": reply_to, "allow_sending_without_reply": True}
        got = self.call("sendMessage", params)
        return int(got["message_id"]) if isinstance(got, dict) and "message_id" in got else 0


# What plain() leaves alone: an address (with a scheme, `www.` or an @). A pair that closes right after one is not part of it.
ADDRESS = re.compile(r"(?:\b[a-zA-Z][a-zA-Z0-9+.-]*://|\bwww\.)\S+?(?=(?:\*\*|__)?[.,;:!?)\]]*(?:\s|$))|[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
HEADING = re.compile(r"(?m)^[ \t]*#{1,6}[ \t]+(?=\S)")
# A pair is two marks on one line, each against a word and not inside one, as markdown reads them; a slash beside a mark makes it part of a path.
# The closing mark is the nearest one: a pair never holds its own mark, so `__init__.py` is not the start of a later pair.
BOLD = re.compile(r"(?<![\w*/])\*\*(?=[^\s*/])((?:(?!\*\*)[^\n])*?(?!\*\*)[^\s*/])\*\*(?![\w*/])")
UNDER = re.compile(r"(?<![\w/.\\-])__(?=[^\s_/])((?:(?!__)[^\n])*?[^\s_/])__(?![\w/\\-]|\.\w)")
LONGEST = 8000          # a longer line goes as it is: the search for pairs grows with the square of its length


def plain(text: str) -> str:
    """`text` without the markdown marks Telegram would show: a heading's `#` (with a space after it, so `#1` stays), `**`
    pairs and `__` pairs. `__init__` and other names of small letters stay, as do a name with marks inside a word, a path,
    an address and a mark with no partner."""
    return "\n".join(line if len(line) > LONGEST else _plain_line(line) for line in text.split("\n"))


def _plain_line(text: str) -> str:
    held: List[str] = []

    def hold(m: "re.Match") -> str:
        held.append(m.group(0))
        return "\x00%d\x00" % (len(held) - 1)

    out = ADDRESS.sub(hold, text.replace("\x00", ""))
    out = HEADING.sub("", out)
    out = BOLD.sub(r"\1", out)
    out = UNDER.sub(lambda m: m.group(0) if re.fullmatch(r"[a-z0-9_]+", m.group(1)) else m.group(1), out)
    return re.sub("\x00(\\d+)\x00", lambda m: held[int(m.group(1))], out)


def chunks(text: str) -> List[str]:
    text = text.strip() or "Done."
    out = []
    while len(text) > CHUNK:
        cut = text.rfind("\n", 0, CHUNK)
        cut = cut if cut > CHUNK // 2 else text.rfind(" ", 0, CHUNK)
        cut = cut if cut > CHUNK // 2 else CHUNK
        out.append(text[:cut].rstrip())
        text = text[cut:].lstrip()
    return out + [text]


def opening(name: str, text: str) -> str:
    """The reply as sent: it opens with its thread's name."""
    text = text.strip()
    return "%s: %s" % (name, text) if name else text


def deliver(bot: Bot, paired_chat: int, chat_id: int, exchange: Optional[dict], text: str, reply_to: Optional[int] = None,
            name: str = "", link: Optional[Callable[[int], None]] = None) -> dict:
    """Send `text` to the paired private chat, as a reply to the message that started the work. Refuses any other chat,
    and an exchange that belongs to any other: the destination is the pairing's, never the text's or the assistant's.
    Returns {"state": "sent"|"uncertain", "ids": [...]}; `link(id)` is called for each message sent, so a reply to it
    resolves to the exchange."""
    if not paired_chat or int(chat_id) != int(paired_chat):
        raise Refused("that is not the paired chat")
    if exchange is not None and exchange.get("chat") not in (None, int(paired_chat)):
        raise Refused("that exchange does not belong to the paired chat")
    ids = []
    try:
        for n, part in enumerate(chunks(opening(name, plain(text)))):
            mid = bot.send(int(paired_chat), part, reply_to if n == 0 else None)
            ids.append(mid)
            if link and mid:
                link(mid)
    except ApiError as e:
        return {"state": "uncertain", "ids": ids, "why": bot.scrub(str(e)), "unsent": e.unsent and not ids}
    return {"state": "sent", "ids": ids}


def send_exact(bot: Bot, paired_chat: int, text: str) -> int:
    """One message as it is written: no mark taken out, nothing cut, never two (#1018). A text that does not fit in one is refused. 0 when it is not known to
    have gone."""
    if not paired_chat or int(paired_chat) <= 0:
        raise Refused("that is not the paired chat")
    if len(text.encode("utf-16-le")) // 2 > 4096:
        raise Refused("that does not fit in one message")
    try:
        return bot.send(int(paired_chat), text)
    except ApiError:
        return 0


# --------------------------------------------------------------------------- when nobody is at the Mac (#966)

def pairing(ws: Path, config: Optional[Path] = None) -> Optional[dict]:
    """{"chat", "base"} of the private chat paired with this workspace, from the config telegram_receiver.py's setup
    writes, or None: no config, no chat, a group (its id is negative), or another workspace's."""
    path = config or Path(os.environ.get("GARRICK_TELEGRAM_CONFIG") or Path.home() / ".config" / "garrick" / "telegram.json")
    try:
        cfg = json.loads(Path(path).expanduser().read_text(encoding="utf-8"))
        chat, named = cfg.get("chat_id"), cfg.get("workspace")
        if isinstance(chat, bool) or not isinstance(chat, int) or chat <= 0 or not isinstance(named, str) or not named:
            return None
        if Path(named).expanduser().resolve() != Path(ws).resolve():
            return None
        return {"chat": chat, "base": str(cfg.get("api_base") or API)}
    except (OSError, ValueError, AttributeError):
        return None


def presence() -> Optional[Tuple[float, bool]]:
    """(seconds since the last keyboard or pointer input, whether the screen is locked), or None when either cannot be
    read. Both come from the IO registry, which a background job may read with no permission."""
    tool = shutil.which("ioreg") or "/usr/sbin/ioreg"
    try:
        idle = subprocess.run([tool, "-c", "IOHIDSystem", "-r", "-d", "1", "-k", "HIDIdleTime"], capture_output=True, text=True,
                              timeout=10, stdin=subprocess.DEVNULL)
        root = subprocess.run([tool, "-n", "Root", "-d1", "-a"], capture_output=True, timeout=10, stdin=subprocess.DEVNULL)
        found = [int(x) for x in re.findall(r'"HIDIdleTime" = (\d+)', idle.stdout)] if idle.returncode == 0 else []
        top = plistlib.loads(root.stdout) if root.returncode == 0 else None
    except (OSError, ValueError, subprocess.SubprocessError, plistlib.InvalidFileException, xml.parsers.expat.ExpatError):
        return None
    if not found or not isinstance(top, dict) or not isinstance(top.get("IOConsoleLocked"), bool):
        return None
    users = top.get("IOConsoleUsers") if isinstance(top.get("IOConsoleUsers"), list) else []
    mine = [u for u in users if isinstance(u, dict) and u.get("kCGSSessionUserIDKey") == os.getuid()]
    return min(found) / 1e9, top["IOConsoleLocked"] or any(u.get("CGSSessionScreenIsLocked") is True for u in mine)


def is_away(seen: Optional[Tuple[float, bool]]) -> bool:
    return seen is not None and (seen[1] or seen[0] >= IDLE)


def notices(ws: Path):
    """The workspace's notifications.py, else the one a clone has; None when it is older than this file."""
    for src in (Path(ws) / "System" / "tools" / "notifications.py", HERE.parent.parent / "template" / "System" / "tools" / "notifications.py"):
        if src.is_file():
            spec = importlib.util.spec_from_file_location("garrick_away_notices", str(src))
            mod = importlib.util.module_from_spec(spec)
            sys.modules[spec.name] = mod
            spec.loader.exec_module(mod)
            return mod if callable(getattr(mod, "wait_said", None)) else None
    return None


def away_text(lib, ws: Path, rows: List[dict]) -> str:
    """The message for these waits: what the Mac's notice says of each, and the link. A session outside the workspace is
    not named: its folder is no thread of the user's."""
    said = []
    for r in rows:
        name, what = lib.wait_said(r)
        said.append("%s, for %s" % (name if lib.place(Path(ws), str(r.get("folder") or "")) else "A session outside your workspace", what))
    if len(said) == 1:
        lines = ["Waiting on you: %s." % said[0]]
    else:
        lines = ["%d sessions are waiting on you:" % len(said)] + ["- " + s for s in said[:NAMED]]
        if len(said) > NAMED:
            lines.append("- and %d more" % (len(said) - NAMED))
    return "\n".join(lines + ["", "Talk to Claude: " + VOICE_LINK])


def away(rows, ws: Path, now: Optional[float] = None, seen: Callable[[], Optional[Tuple[float, bool]]] = presence,
         token: Callable[[], Optional[str]] = keychain_token, env=None) -> str:
    """Send the one message, or say in a word why not. Every reading that fails answers a word and sends nothing."""
    env = os.environ if env is None else env
    now = time.time() if now is None else now
    ws = Path(ws)
    lib = notices(ws)
    if lib is None or env.get("GARRICK_HEADLESS") == "1" or lib.background(env) or lib.override(env):
        return "not here"
    cfg = lib.settings(ws)
    if not cfg.get("phone") or not lib.wanted(cfg, "waiting"):
        return "off"
    if lib.is_quiet(cfg, dt.datetime.fromtimestamp(now)):
        return "quiet"
    pair = pairing(ws)
    if pair is None:
        return "not paired"
    folder = lib.state_dir(ws)
    try:
        folder.mkdir(parents=True, exist_ok=True)
        lock = open(str(folder / "away.lock"), "w")
    except OSError:
        return "no record"
    with lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return "busy"                       # the minute before is still sending
        try:
            kept = json.loads((folder / AWAY_FILE).read_text(encoding="utf-8"))
        except FileNotFoundError:
            kept = {}
        except (OSError, ValueError):
            kept = None
        if not isinstance(kept, dict):          # a record that is there and does not read may hold this very wait: nothing goes
            return "no record"
        told = {k: v for k, v in kept.items()
                if isinstance(v, dict) and isinstance(v.get("at"), (int, float)) and now - v["at"] < AWAY_DAYS * 86400}
        due = {}
        for r in rows if isinstance(rows, list) else []:
            if not isinstance(r, dict) or r.get("state") != "waiting" or not r.get("id"):
                continue
            began = lib._since(r.get("since"))
            if began is None or now - began < SETTLED:
                continue
            key = "%s %s" % (r["id"], r["since"])
            was = told.get(key)
            if was is None or (was.get("state") == "unsent" and int(was.get("tries") or 0) < TRIES):
                due[key] = r
        if not due:
            return "nothing new"
        if any(v.get("state") != "unsent" and 0 <= now - v["at"] < APART for v in told.values()):
            return "too soon"
        if not is_away(seen()):
            return "here"
        for key in due:                         # written first: a crash from here on loses the message, and never sends it twice
            told[key] = {"state": "sending", "at": now, "tries": int((told.get(key) or {}).get("tries") or 0) + 1}
        try:
            lib._write_json(folder / AWAY_FILE, told)
        except OSError:
            return "no record"
        out = {"state": "uncertain", "unsent": True}
        try:
            secret = token()
            if secret:
                out = deliver(Bot(secret, pair["base"]), pair["chat"], pair["chat"], None,
                              away_text(lib, ws, sorted(due.values(), key=lambda r: str(r.get("since")))))
        except (ApiError, Refused):
            pass
        state = "sent" if out["state"] == "sent" else "unsent" if out.get("unsent") else "uncertain"
        for key in due:
            told[key]["state"] = state
        try:
            lib._write_json(folder / AWAY_FILE, told)
        except OSError:
            pass                                # it stays "sending", which is never sent again
        return state


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Tell the paired chat that a session waits, when nobody is at the Mac.")
    ap.add_argument("op", choices=("away",))
    ap.add_argument("--workspace", required=True)
    args = ap.parse_args(argv)
    try:
        data = json.loads(sys.stdin.read() or "{}")
        print(away(data.get("sessions") if isinstance(data, dict) else None, Path(args.workspace)))
    except Exception as e:
        print("failed: %s" % type(e).__name__)  # a name only: an error's text could carry the address the token is in
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
