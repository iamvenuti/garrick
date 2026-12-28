#!/usr/bin/env python3
"""store.py: the sign-in records of remote access: clients, grants, pairing codes, authorization codes, tokens.

One file, `auth.json` in the state folder, mode 0600, outside the workspace and outside git. Every token, every code and
the pairing code are kept as SHA-256 hashes: this file never holds a value that a caller could present. Two processes
write it, the service and the Settings action, so every change runs under one lock (a lock file, and a lock in the
process), reads the file, changes it and writes it whole.

Times are seconds since the epoch, passed in as `now` so a test sets the clock. Standard library only; runs on the
Python that macOS ships (3.9) as well as on the extra's own runtime.
"""
from __future__ import annotations

import contextlib
import datetime as dt
import fcntl
import hashlib
import hmac
import json
import os
import secrets
import sys
import threading
import time
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Tuple
from urllib.parse import urlsplit

sys.dont_write_bytecode = True


def _state():
    key = "garrick_remote_state"
    mod = sys.modules.get(key)
    if mod is None:
        import importlib.util
        spec = importlib.util.spec_from_file_location(key, str(Path(__file__).resolve().parent / "state.py"))
        mod = importlib.util.module_from_spec(spec)
        sys.modules[key] = mod
        spec.loader.exec_module(mod)
    return mod


def _limits():
    key = "garrick_remote_limits"
    mod = sys.modules.get(key)
    if mod is None:
        import importlib.util
        spec = importlib.util.spec_from_file_location(key, str(Path(__file__).resolve().parent / "limits.py"))
        mod = importlib.util.module_from_spec(spec)
        sys.modules[key] = mod
        spec.loader.exec_module(mod)
    return mod


AUTH_FILE = "auth.json"
LOCK_FILE = "auth.lock"
KEY_FILE = "handle.key"
CLASSES = ("read", "write")

ACCESS_SECONDS = 10 * 60                 # an access token lives ten minutes
REFRESH_SECONDS = 30 * 24 * 3600         # a refresh token thirty days, and rotates on every use
CODE_SECONDS = 5 * 60                    # a pairing code lives five minutes and works once
AUTHCODE_SECONDS = 2 * 60                # an authorization code, from consent to the token call
PENDING_SECONDS = 10 * 60                # a sign-in request waits for the owner this long
UNFINISHED_SECONDS = 60 * 60             # a registration that never completes is dropped after an hour
MAX_UNFINISHED = 200                     # and no more than this many wait at once
MAX_PENDING = 50                         # sign-in requests that wait for the owner at once; a new one pushes out the oldest

_THREAD_LOCK = threading.RLock()


def sha(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _empty() -> Dict[str, Any]:
    return {"clients": {}, "grants": {}, "pairing": {}, "authcodes": {}, "pending": {}, "access": {}, "refresh": {},
            "consent": {"wrong": 0, "locked_until": 0}}


@contextlib.contextmanager
def txn(now: Optional[float] = None) -> Iterator[Dict[str, Any]]:
    """The records, read under the lock; changes made inside are written when the block ends without an error. Entries
    that ran out are dropped first, so nothing lives past its time."""
    st = _state()
    now = time.time() if now is None else now
    folder = st.ensure_home()
    with _THREAD_LOCK:
        fd = os.open(str(folder / LOCK_FILE), os.O_RDWR | os.O_CREAT, st.MODE_FILE)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            data = st.read_json(AUTH_FILE, None)
            base = _empty()
            if isinstance(data, dict):
                for key in base:
                    if isinstance(data.get(key), type(base[key])):
                        base[key] = data[key]
            before = json.dumps(base, sort_keys=True)
            _expire(base, now)
            yield base
            if json.dumps(base, sort_keys=True) != before or not (folder / AUTH_FILE).exists():
                st.write_json(AUTH_FILE, base)
        finally:
            with contextlib.suppress(OSError):
                fcntl.flock(fd, fcntl.LOCK_UN)
            os.close(fd)


def _expire(db: Dict[str, Any], now: float) -> None:
    for name in ("pairing", "authcodes", "pending", "access"):
        for key in [k for k, v in db[name].items() if not isinstance(v, dict) or v.get("expires", 0) <= now]:
            del db[name][key]
    for key in [k for k, v in db["refresh"].items() if not isinstance(v, dict) or v.get("expires", 0) <= now]:
        del db["refresh"][key]
    for key in [k for k, v in db["clients"].items()
                if isinstance(v, dict) and not v.get("done") and v.get("made", 0) + UNFINISHED_SECONDS <= now]:
        del db["clients"][key]


def peek(now: Optional[float] = None) -> Dict[str, Any]:
    """The records as they stand, read without a lock, without making the folder and without writing: what Settings reads. What ran out
    is left out of what comes back, and the file is left as it is."""
    now = time.time() if now is None else now
    base = _empty()
    data = _state().read_json(AUTH_FILE, None)
    if isinstance(data, dict):
        for key in base:
            if isinstance(data.get(key), type(base[key])):
                base[key] = data[key]
    _expire(base, now)
    return base


# --------------------------------------------------------------------------- the key behind a handle

def handle_key() -> bytes:
    """32 random bytes, made once and kept in the state folder, mode 0600. They sign a handle; nothing else uses them."""
    st = _state()
    folder = st.ensure_home()
    path = folder / KEY_FILE
    with _THREAD_LOCK:
        try:
            raw = path.read_bytes()
            if len(raw) == 32:
                return raw
        except OSError:
            pass
        raw = secrets.token_bytes(32)
        tmp = folder / (KEY_FILE + ".tmp")
        fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, st.MODE_FILE)
        with os.fdopen(fd, "wb") as handle:
            handle.write(raw)
        os.replace(str(tmp), str(path))
        return raw


# --------------------------------------------------------------------------- the pairing code and the consent lock

def make_pairing_code(now: Optional[float] = None, request: str = "") -> Optional[Tuple[str, int]]:
    """A new six-digit code, kept as a hash, good for five minutes and one use, and good for one sign-in request only: `request` is the
    short id of the request it was made for (`waiting_requests`). A code with no request works for none. A new code replaces the one
    before it. Returns the code, to be shown once, and its life in seconds, or None when `request` names a request that is not waiting
    any more (checked inside the same step that makes the code, so a request dropped a moment ago gets no code)."""
    now = time.time() if now is None else now
    code = "%06d" % secrets.randbelow(1000000)
    with txn(now) as db:
        if request and not any(isinstance(v, dict) and v.get("rid") == request for v in db["pending"].values()):
            return None
        db["pairing"] = {sha(code): {"expires": now + CODE_SECONDS, "request": str(request or "")}}
    return code, CODE_SECONDS


def waiting_requests(now: Optional[float] = None) -> List[Dict[str, Any]]:
    """The sign-in requests that wait for the owner, oldest first: a short id of their own (never the link's secret), the name the client
    gave and when the request started. Reads; writes nothing."""
    now = time.time() if now is None else now
    rows = []
    for row in peek(now)["pending"].values():
        if isinstance(row, dict) and row.get("rid"):
            rows.append({"id": str(row["rid"]), "name": str(row.get("name") or ""), "made": float(row.get("made") or now)})
    return sorted(rows, key=lambda r: r["made"])


def pairing_state(now: Optional[float] = None) -> Dict[str, Any]:
    now = time.time() if now is None else now
    db = peek(now)
    left = max([int(v["expires"] - now) for v in db["pairing"].values()] or [0])
    locked = db["consent"].get("locked_until", 0) - now
    request = ""
    for v in db["pairing"].values():
        if isinstance(v, dict) and v.get("request"):
            request = str(v["request"])
    return {"waiting": left > 0, "seconds": left, "locked": int(locked) + 1 if locked > 0 else 0, "request": request}


def _coded(db: Dict[str, Any], request: str) -> bool:
    """Whether a live code was made for this request: the one the owner started, and so outside the flood ceiling."""
    return bool(request) and any(isinstance(v, dict) and v.get("request") == request for v in db["pairing"].values())


def consent_locked(now: Optional[float] = None, request: str = "") -> int:
    """Seconds left before the consent page takes a code again, for a request; 0 when it is open. The flood ceiling closes the page only
    to a request that no code was made for: with no request named, it is the ceiling's own state. A request with a code is never locked."""
    now = time.time() if now is None else now
    db = peek(now)
    if _coded(db, str(request or "")):
        return 0
    left = db["consent"].get("locked_until", 0) - now
    return int(left) + 1 if left > 0 else 0


def check_pairing_code(code: str, now: Optional[float] = None, request: str = "") -> bool:
    """Try a code for one sign-in request. The right code for that request works once. A wrong try, and a right code made for another
    request (which is not used up), counts on the request it was typed on: the fifth closes that request and the code made for it, and the
    other requests stay open. The same wrong tries on requests that no code was made for also count toward one shared ceiling against a
    flood; once it is reached, such a request takes no code for a while. A request that a code was made for is outside the ceiling. With no
    code waiting at all there is nothing to guess, so a wrong try is not counted."""
    now = time.time() if now is None else now
    limits = _limits()
    with txn(now) as db:
        consent = db["consent"]
        mine_coded = _coded(db, str(request or ""))
        if not mine_coded and consent.get("locked_until", 0) > now:
            return False
        if not db["pairing"]:
            return False                                 # no code waits: nothing to guess, so a wrong try is not counted
        key = next((k for k, v in db["pending"].items() if isinstance(v, dict) and request and v.get("rid") == request), None)
        text = str(code or "").strip()
        ok = False
        if len(text) == 6 and text.isdigit():
            for known, entry in list(db["pairing"].items()):
                if hmac.compare_digest(known, sha(text)):
                    mine = entry.get("request") if isinstance(entry, dict) else ""
                    if request and isinstance(mine, str) and mine and hmac.compare_digest(mine, str(request)):
                        ok = True
                        del db["pairing"][known]
        if ok:
            return True
        if key is not None:
            row = db["pending"][key]
            row["wrong"] = int(row.get("wrong", 0)) + 1
            if row["wrong"] >= limits.CONSENT_TRIES_PER_REQUEST:
                del db["pending"][key]                   # this request is closed, and so is the code that was made for it
                for known, entry in list(db["pairing"].items()):
                    if isinstance(entry, dict) and entry.get("request") == request:
                        del db["pairing"][known]
        if not mine_coded:
            if now - float(consent.get("since", 0)) > limits.CONSENT_FLOOD_WINDOW:
                consent["wrong"], consent["since"] = 0, now
            consent["wrong"] = int(consent.get("wrong", 0)) + 1
            if consent["wrong"] >= limits.CONSENT_FLOOD_CEILING:
                consent["wrong"] = 0
                consent["locked_until"] = now + limits.CONSENT_FLOOD_LOCK
        return False


# --------------------------------------------------------------------------- clients

def put_client(client_id: str, info: Dict[str, Any], now: Optional[float] = None) -> bool:
    """Keep a registered client. False when too many registrations wait to be finished: a flood is refused, not stored."""
    now = time.time() if now is None else now
    with txn(now) as db:
        waiting = sum(1 for v in db["clients"].values() if not v.get("done"))
        if client_id not in db["clients"] and waiting >= MAX_UNFINISHED:
            return False
        db["clients"][client_id] = {"info": info, "made": now, "done": db["clients"].get(client_id, {}).get("done", False)}
        return True


def get_client(client_id: str) -> Optional[Dict[str, Any]]:
    db = peek()
    row = db["clients"].get(client_id)
    return dict(row["info"]) if row else None


# --------------------------------------------------------------------------- grants

def today(now: Optional[float] = None) -> str:
    return dt.datetime.fromtimestamp(time.time() if now is None else now).date().isoformat()


READER = "reader"        # a connection that reads in every zone the owner gives it, and has no write tool (#735)


# What Settings shows so that the owner can tell two connections apart (#897). Each of these four fields is optional: a connection from before has
# none, an older Garrick passes over them and keeps them, and `name`, `created` and `last_used` stay as it reads them.
#   label       the owner's name for the connection: the owner's text, shown in Settings and the sign-in page only. No mark, log line or note has it.
#   host        where the sign-in returns to, from the client's redirect address
#   created_at  when it was made, and
#   used_at     when it was last used, in seconds
LABEL_MOST = 60
USED_EVERY = 60                          # a use is written at most once a minute: the file is not rewritten for every call
LOOPBACK_HOSTS = ("127.0.0.1", "localhost")


def clean_label(text: Any) -> str:
    """The owner's name for a connection, as one line of printable text; "" for what is no text. It is not cut here."""
    if not isinstance(text, str):
        return ""
    return " ".join("".join(ch for ch in " ".join(text.split()) if ch.isprintable()).split())


def _host(text: Any) -> str:
    """A host name as it may be shown: a plain name with a dot, or this computer's own; "" for anything else. It comes from the client."""
    if not isinstance(text, str) or len(text) > 100:
        return ""
    if text in LOOPBACK_HOSTS:
        return text
    parts = text.split(".")
    plain = set("abcdefghijklmnopqrstuvwxyz0123456789-")
    return text if len(parts) > 1 and all(p and set(p) <= plain and p[0] != "-" != p[-1] for p in parts) else ""


def return_host(redirect: Any) -> str:
    """The host of the address a sign-in returns to, or "" where it has none that may be shown."""
    if not isinstance(redirect, str) or any(ch.isspace() for ch in redirect):
        return ""
    try:
        return _host(urlsplit(redirect).hostname)
    except ValueError:
        return ""


def short_id(gid: str) -> str:
    """The short id of a connection: eight characters of a hash of its id, so no part of the id, of a token or of a code. A mark of a connection
    with no usable name ends in the first four (tools/marks.py)."""
    return sha(gid)[:8]


def _clock_words(at: Any, day: Any = None) -> str:
    """A kept moment as its day and time; "" for what is no moment, and for one that is not on `day`, which an older Garrick wrote later."""
    if isinstance(at, bool) or not isinstance(at, (int, float)):
        return ""
    try:
        when = dt.datetime.fromtimestamp(at)
    except (OverflowError, OSError, ValueError):
        return ""
    return when.strftime("%Y-%m-%d %H:%M") if day is None or when.date().isoformat() == day else ""


def create_grant(client_id: str, name: str, classes: List[str], now: Optional[float] = None, kind: str = "", label: str = "", host: str = "") -> str:
    now = time.time() if now is None else now
    chosen = sorted({c for c in classes if c in CLASSES})
    if kind == READER:
        chosen = [c for c in chosen if c == "read"]          # a reader never holds the write class
    gid = "g-" + secrets.token_hex(6)
    with txn(now) as db:
        db["grants"][gid] = {"client_id": client_id, "name": str(name or "An assistant")[:80], "classes": chosen,
                             "created": today(now), "last_used": "", "revoked": False, "zones": {}, "walled_zone": "",
                             "kind": READER if kind == READER else "", "label": clean_label(label)[:LABEL_MOST].strip(), "host": _host(host),
                             "created_at": now, "carried": today(now)}             # born with no zone (#1014): nothing is carried over to it
        if client_id in db["clients"]:
            db["clients"][client_id]["done"] = True
    return gid


def get_grant(gid: str) -> Optional[Dict[str, Any]]:
    """A live grant as stored (no hashes live in it); None when it is gone or revoked."""
    db = peek()
    g = db["grants"].get(gid)
    if not g or g.get("revoked"):
        return None
    return dict(g, id=gid)


def listing() -> List[Dict[str, Any]]:
    """The grants as Settings lists them: id, client name, classes, the day it connected, the day it was last used. And what tells two apart (#897):
    the owner's name, the short id, where the sign-in returns to, and the two times, each "" where it is not known."""
    db = peek()
    return sorted(({"id": gid, "name": g["name"], "classes": list(g["classes"]), "created": g["created"],
                    "last_used": g.get("last_used", ""), "kind": g.get("kind") or "",
                    "label": clean_label(g.get("label"))[:LABEL_MOST].strip(), "short": short_id(gid),
                    "returns": "this computer" if _host(g.get("host")) in LOOPBACK_HOSTS else _host(g.get("host")),
                    "connected_at": _clock_words(g.get("created_at"), g["created"]), "used_at": _clock_words(g.get("used_at"), g.get("last_used", ""))}
                   for gid, g in db["grants"].items() if not g.get("revoked")), key=lambda r: (r["created"], r["id"]))


def touch(gid: str, now: Optional[float] = None) -> None:
    now = time.time() if now is None else now
    with txn(now) as db:
        g = db["grants"].get(gid)
        if not g:
            return
        at = g.get("used_at")
        if g.get("last_used") != today(now) or isinstance(at, bool) or not isinstance(at, (int, float)) or not 0 <= now - at < USED_EVERY:
            g["last_used"], g["used_at"] = today(now), now


def rename(gid: str, label: str, now: Optional[float] = None) -> bool:
    """Give a connection the owner's name, or take it away with an empty one. The client's own name stays. Only this field changes, under the lock,
    so a last use written at the same moment stays too. False when there is no such live grant."""
    with txn(now) as db:
        g = db["grants"].get(gid)
        if not g or g.get("revoked"):
            return False
        g["label"] = clean_label(label)[:LABEL_MOST].strip()
        return True


def revoke(gid: str, now: Optional[float] = None) -> bool:
    """Close a grant: its tokens go with it, so the next call is refused. False when there is no such live grant."""
    with txn(now) as db:
        g = db["grants"].get(gid)
        if not g or g.get("revoked"):
            return False
        g["revoked"] = True
        for name in ("access", "refresh", "authcodes"):
            for key in [k for k, v in db[name].items() if v.get("grant") == gid]:
                del db[name][key]
        return True


def uncarried() -> List[str]:
    """The live grants from before 0.110.0 that have no entry for the open zones they reached yet. Reads; writes nothing."""
    return sorted(gid for gid, g in peek()["grants"].items() if isinstance(g, dict) and not g.get("revoked") and not g.get("carried"))


def carry(gid: str, marks: Dict[str, str], now: Optional[float] = None) -> bool:
    """Turn on, for one grant from before 0.110.0, each open zone in `marks` (zone to marker), with the write it was let in with, and note that
    it was done: one write, whole or not at all. False when it was done already, or the grant is not live."""
    with txn(now) as db:
        g = db["grants"].get(gid)
        if not g or g.get("revoked") or g.get("carried"):
            return False
        day = today(now)
        write = day if "write" in g.get("classes", ()) and g.get("kind") != READER else ""
        zones = dict(g.get("zones") or {})
        for zone, marker in marks.items():
            old = zones.get(zone)
            if isinstance(old, dict) and old.get("several") is True and old.get("marker") == marker and old.get("read") and (old.get("write") or not write):
                zones[zone] = dict(old)                        # turned on with the notice while it was walled, and nothing is added: that yes stands. Not one
                                                              # from before `several`: of two of those none counts, and the update makes neither count (#908)
            else:
                zones[zone] = {"read": day, "write": write, "marker": "", "open_marker": marker, "several": True}
        g["zones"], g["carried"] = zones, day
        return True


def set_zone(gid: str, zone: str, read: bool, write: bool, now: Optional[float] = None, marker: str = "", held=None, opened: bool = False, settled: bool = True) -> bool:
    """Turn a zone's reads and writes on or off for a grant, with the day of the change and the marker of the zone's folder. Both off takes
    the zone out. Turning a zone on needs a marker: without one nothing is stored and False comes back. An earlier entry whose marker is
    not this one belongs to another folder, so it counts for nothing and the days start again. `opened` says that the zone is open, so that
    the owner saw no notice for it: the entry does not count when the zone is walled later (context.was_open).

    A writing connection may hold several zones (#908). Each entry turned on for one carries `several`, which an older Garrick passes over: it
    gives a connection with two live entries none of them. `held` is the zones the connection holds now, as context.live_zones says: an entry from an
    older Garrick that is among them is kept as one of the several, and one that counted for nothing goes, so that no change can bring it back."""
    with txn(now) as db:
        g = db["grants"].get(gid)
        if not g or g.get("revoked"):
            return False
        if (read or write) and not (isinstance(marker, str) and marker):
            return False
        if (read or write) and g.get("kind") == READER and write:
            return False                                       # a reader never writes
        if settled:                                            # False while the zones it had before 0.110.0 are still to come
            g["carried"] = g.get("carried") or today(now)      # the owner has set this connection's zones: nothing is carried over to it later
        if g.get("kind") != READER:
            g["walled_zone"] = ""                              # the one zone for life that an older Garrick kept here: it holds nothing now
            for name, entry in list(g["zones"].items()):
                if isinstance(entry, dict) and entry.get("several") is True:
                    continue
                if held is not None and name in held:
                    entry["several"] = True
                else:
                    del g["zones"][name]
        if isinstance(g.get("went_walled"), dict):
            g["went_walled"].pop(zone, None)                   # the owner has set this zone: why it was off is past
        old = g["zones"].get(zone, {})
        if (old.get("marker") or old.get("open_marker")) != marker:
            old = {}
        day = today(now)
        entry = {"read": (old.get("read") or day) if read else "", "write": (old.get("write") or day) if write else "",
                 "marker": "" if opened else marker}
        if opened:
            entry["open_marker"] = marker
        if g.get("kind") != READER:
            entry["several"] = True
        if entry["read"] or entry["write"]:
            g["zones"][zone] = entry
        else:
            g["zones"].pop(zone, None)
        count = g.get("zone_changes")                          # how often a zone of this connection was set: a link to a file made before a change ends, also when the
        g["zone_changes"] = (count if type(count) is int else 0) + 1        # zone is on again before anybody looked (file_reach.kept_now). No part of the reach
        return True


def prune_zones(gid: str, known, walled=(), old=()) -> None:
    """Drop the entries of a grant whose zone is not among `known` any more, so a later zone of the same name starts with nothing, and those that
    were turned on while the zone was open and that is among `walled` now. Of one of those that was on, `went_walled` keeps the zone's name and the
    marker of its folder, so that Settings can say why it is off (context.reach_rows). It is no entry: it stands apart from them and nothing that says
    what a connection holds or reaches looks at it. It goes when the zone is open again or gone, and when the owner sets that zone.
    `old` is the zones of entries from an older Garrick that go too, unless the owner turned one on meanwhile (`several`)."""
    names, walls = set(known), set(walled)
    with txn() as db:
        g = db["grants"].get(gid)
        if g:
            why = {z: m for z, m in went_walled(g).items() if z in names and z in walls}
            for zone in [z for z, e in g["zones"].items() if z not in names
                         or (z in walls and isinstance(e, dict) and not e.get("marker") and e.get("open_marker"))]:
                entry = g["zones"].pop(zone)
                if zone in names and (entry.get("read") or entry.get("write")):
                    why[zone] = entry["open_marker"]
            for zone in old:
                if isinstance(g["zones"].get(zone), dict) and g["zones"][zone].get("several") is not True:
                    del g["zones"][zone]
            g.pop("went_walled", None)
            if why:
                g["went_walled"] = why


def went_walled(grant) -> Dict[str, str]:
    """{zone: marker of its folder} for the zones that were taken out of a grant because they became walled. For the words in Settings only."""
    kept = (grant or {}).get("went_walled")
    return {z: m for z, m in kept.items() if isinstance(m, str) and m} if isinstance(kept, dict) else {}


# --------------------------------------------------------------------------- sign-in requests and codes

def put_pending(data: Dict[str, Any], now: Optional[float] = None) -> Optional[str]:
    """Keep a sign-in request while the owner decides, and give it a short random id of its own (`rid`) for Settings to name it by. When 50
    already wait, the oldest goes and this one stays, so a flood of new sign-ins cannot shut the owner out. The request that a live pairing
    code was made for is never the one that goes."""
    now = time.time() if now is None else now
    pid = secrets.token_urlsafe(32)
    with txn(now) as db:
        held = {v.get("request") for v in db["pairing"].values() if isinstance(v, dict)} - {None, ""}
        while len(db["pending"]) >= MAX_PENDING:
            order = sorted(((float(v.get("made", 0)) if isinstance(v, dict) else 0.0), k) for k, v in db["pending"].items()
                           if not (isinstance(v, dict) and v.get("rid") in held))
            if not order:
                return None                                  # nothing may go: refuse the new one, as before
            del db["pending"][order[0][1]]
        db["pending"][pid] = dict(data, expires=now + PENDING_SECONDS, made=now, rid=secrets.token_hex(4))
    return pid


def get_pending(pid: str, now: Optional[float] = None) -> Optional[Dict[str, Any]]:
    db = peek(now)
    row = db["pending"].get(pid)
    return dict(row) if row else None


def close_request(pid: str, now: Optional[float] = None) -> bool:
    """Close a sign-in request, and the code that was made for it: it leaves the waiting list. For a post the consent page refused (its origin,
    or the flood ceiling), where waiting on would only leave the owner a request that cannot be finished (#827). True when a request was
    waiting under this link's secret."""
    now = time.time() if now is None else now
    with txn(now) as db:
        row = db["pending"].pop(pid, None) if isinstance(pid, str) and pid else None
        if not isinstance(row, dict):
            return False
        for known, entry in list(db["pairing"].items()):
            if isinstance(entry, dict) and row.get("rid") and entry.get("request") == row.get("rid"):
                del db["pairing"][known]
        return True


def pop_pending(pid: str, now: Optional[float] = None) -> Optional[Dict[str, Any]]:
    with txn(now) as db:
        row = db["pending"].pop(pid, None)
        return dict(row) if row else None


def put_authcode(data: Dict[str, Any], now: Optional[float] = None) -> str:
    """An authorization code for the token call, kept as a hash, good for two minutes and one use."""
    now = time.time() if now is None else now
    code = secrets.token_urlsafe(32)
    with txn(now) as db:
        db["authcodes"][sha(code)] = dict(data, expires=now + AUTHCODE_SECONDS, used=False)
    return code


def load_authcode(code: str, now: Optional[float] = None) -> Optional[Dict[str, Any]]:
    db = peek(now)
    row = db["authcodes"].get(sha(code))
    return dict(row) if row else None


def spend_authcode(code: str, now: Optional[float] = None) -> Optional[Dict[str, Any]]:
    """Take an authorization code once. A second use of the same code closes the grant it made: it was copied."""
    with txn(now) as db:
        row = db["authcodes"].get(sha(code))
        if row is None:
            return None
        if row.get("used"):
            gid = row.get("grant")
            g = db["grants"].get(gid)
            if g:
                g["revoked"] = True
                for name in ("access", "refresh"):
                    for key in [k for k, v in db[name].items() if v.get("grant") == gid]:
                        del db[name][key]
            return None
        row["used"] = True
        return dict(row)


# --------------------------------------------------------------------------- tokens

def _issue(db: Dict[str, Any], gid: str, client_id: str, scopes: List[str], resource: str, now: float) -> Dict[str, Any]:
    access, refresh = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    db["access"][sha(access)] = {"grant": gid, "client": client_id, "scopes": list(scopes), "resource": resource,
                                 "expires": now + ACCESS_SECONDS}
    db["refresh"][sha(refresh)] = {"grant": gid, "client": client_id, "scopes": list(scopes), "resource": resource,
                                   "expires": now + REFRESH_SECONDS, "used": False}
    return {"access": access, "refresh": refresh, "expires_in": ACCESS_SECONDS}


def issue(gid: str, client_id: str, scopes: List[str], resource: str, now: Optional[float] = None) -> Optional[Dict[str, Any]]:
    now = time.time() if now is None else now
    with txn(now) as db:
        g = db["grants"].get(gid)
        if not g or g.get("revoked"):
            return None
        return _issue(db, gid, client_id, scopes, resource, now)


def lookup_access(token: str, now: Optional[float] = None) -> Optional[Dict[str, Any]]:
    """What an access token stands for, or None: unknown, expired, or its grant revoked."""
    now = time.time() if now is None else now
    db = peek(now)
    row = db["access"].get(sha(token))
    if not row:
        return None
    g = db["grants"].get(row["grant"])
    if not g or g.get("revoked"):
        return None
    return dict(row, expires=int(row["expires"]))


def lookup_refresh(token: str, now: Optional[float] = None) -> Optional[Dict[str, Any]]:
    now = time.time() if now is None else now
    db = peek(now)
    row = db["refresh"].get(sha(token))
    if not row:
        return None
    g = db["grants"].get(row["grant"])
    if not g or g.get("revoked"):
        return None
    return dict(row, expires=int(row["expires"]))


def rotate(token: str, scopes: List[str], now: Optional[float] = None) -> Optional[Dict[str, Any]]:
    """Use a refresh token once. It answers with a new pair and is marked used. Used a second time, it closes the grant:
    two parties held it. Returns the new pair, or None."""
    now = time.time() if now is None else now
    with txn(now) as db:
        row = db["refresh"].get(sha(token))
        if row is None:
            return None
        gid = row["grant"]
        g = db["grants"].get(gid)
        if not g or g.get("revoked"):
            return None
        if row.get("used"):
            g["revoked"] = True
            for name in ("access", "refresh"):
                for key in [k for k, v in db[name].items() if v.get("grant") == gid]:
                    del db[name][key]
            return None
        row["used"] = True
        narrowed = [s for s in scopes if s in row["scopes"]] or list(row["scopes"])
        return _issue(db, gid, row["client"], narrowed, row["resource"], now)


def drop_token(token: str) -> None:
    """Revoke one token and its partner: the grant stays, the pair goes."""
    with txn() as db:
        h = sha(token)
        row = db["access"].pop(h, None) or db["refresh"].pop(h, None)
        if row:
            for name in ("access", "refresh"):
                for key in [k for k, v in db[name].items() if v.get("grant") == row["grant"] and v.get("client") == row["client"]]:
                    del db[name][key]
