#!/usr/bin/env python3
"""context.py: what a grant may reach, and the handle that keeps a chat to it (preview).

A grant's reach is the zones it may read and the zones it may write, set at the Mac. The default reach is every zone whose
walled flag is off, as the workspace's own zone function reads it (`garrick_lib.load_context`, never a parse of
`System/context.md` here), with Knowledge and Garrick's docs for reading. A walled zone joins a grant only through
`settings_actions`, by name, reads and writes as separate choices, with the day it was turned on.

No tool changes a reach, a grant or a setting. The tools have no argument that names a zone outside the reach; a zone, a path
or an id in a request is checked against the `Session`, and the check fails closed.

A handle is a signed note that says which grant and which reach an answer came from. It carries no secret and proves nothing
about the chat: it keeps record ids and retries apart, and it stops working the moment the reach changes, so an old chat
that carries on after the owner changed the reach is refused with the words "start a new chat". Where a writing connection holds several
walled zones, the handle names the one its chat works in (#908). That is an aid against honest mistakes, not a boundary.

Standard library only; runs on the Python that macOS ships (3.9) as well as on the extra's own runtime.
"""
from __future__ import annotations

import base64
import dataclasses
import hashlib
import hmac
import importlib.util
import json
import os
import secrets
import stat
import sys
import time
from pathlib import Path
from typing import Any, Dict, FrozenSet, List, Optional

sys.dont_write_bytecode = True

KNOWLEDGE = "Knowledge"
DOCS = "docs"
HANDLE_SECONDS = 12 * 3600
HANDLE_WORDS = "That chat belongs to an earlier setting. Start a new chat."
NEW_CONTEXT_REQUIRED = "new_context_required"          # the machine code a client may match; its spoken sentence says reach
NEW_CONTEXT_SAY = "That is outside what this connection may reach. The owner sets that at the Mac."


def _sib(name: str):
    key = "garrick_remote_" + name
    mod = sys.modules.get(key)
    if mod is None:
        spec = importlib.util.spec_from_file_location(key, str(Path(__file__).resolve().parent / (name + ".py")))
        mod = importlib.util.module_from_spec(spec)
        sys.modules[key] = mod
        try:
            spec.loader.exec_module(mod)
        except BaseException:
            sys.modules.pop(key, None)
            raise
    return mod


def _clock() -> float:
    return time.time()


class HandleRefused(Exception):
    """A handle that is made up, out of date, for another grant, or from before the reach changed."""


# --------------------------------------------------------------------------- the zones of the workspace

_LIBS: Dict[str, Any] = {}


def _lib(ws: Path):
    """The workspace's own garrick_lib, loaded from its file and kept while the file stays as it is."""
    path = Path(ws) / "System" / "tools" / "garrick_lib.py"
    try:
        stamp = (str(path), path.stat().st_mtime_ns)
    except OSError:
        return None
    hit = _LIBS.get(stamp[0])
    if hit and hit[0] == stamp:
        return hit[1]
    key = "garrick_remote_lib_%d" % (abs(hash(stamp[0])) % 10 ** 8)
    spec = importlib.util.spec_from_file_location(key, str(path))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[key] = mod
    try:
        spec.loader.exec_module(mod)
    except BaseException:
        sys.modules.pop(key, None)
        return None
    _LIBS[stamp[0]] = (stamp, mod)
    return mod


def zones(ws: Path) -> List[Dict[str, Any]]:
    """Each zone the workspace names and whether it is walled, as `load_context` reads it. A zone with no flag is walled.
    Empty where the zone function cannot be read: nothing is then open."""
    lib = _lib(ws)
    if lib is None:
        return []
    try:
        ctx = lib.load_context(Path(ws))
        names = sorted((ctx.get("zone_walled") or {}).keys(), key=str.casefold)
        return [{"zone": str(z), "walled": bool(lib.walled(ctx, z))} for z in names]
    except Exception:
        return []


def open_zones(ws: Path) -> List[str]:
    return [z["zone"] for z in zones(ws) if not z["walled"]]


def keeps_no_birth_time(ws: Path, zone: str) -> bool:
    """True only when the zone's folder is there and the system really gives no birth time for it (no field, or 0). Any other reason
    for an empty marker (a name that does not fit, a stat that fails, a file in its place) is False."""
    try:
        base = Path(ws) / "Zones"
        folder = base / str(zone)
        if str(zone) in ("", ".", "..") or not str(zone).strip() or folder.parent != base or folder.name != str(zone):
            return False
        st = os.stat(str(folder))
        if not stat.S_ISDIR(st.st_mode):
            return False
        born = getattr(st, "st_birthtime_ns", None)
        if born is None:
            born = int((getattr(st, "st_birthtime", 0) or 0) * 1000000000)
        return not born
    except (OSError, ValueError):
        return False


def zone_marker(ws: Path, zone: str) -> str:
    """A marker of one zone's folder: it changes when the folder is removed and made again, and not when something inside it is edited.
    It is made of the folder's device, its inode and its birth time. "" when the folder cannot be read or the system gives no birth time:
    a caller treats that as no zone."""
    try:
        base = Path(ws) / "Zones"
        folder = base / str(zone)
        if str(zone) in ("", ".", "..") or not str(zone).strip() or folder.parent != base or folder.name != str(zone):
            return ""
        st = os.stat(str(folder))
        if not stat.S_ISDIR(st.st_mode):
            return ""
        born = getattr(st, "st_birthtime_ns", None)
        if born is None:
            born = int((getattr(st, "st_birthtime", 0) or 0) * 1000000000)
        if not born:
            return ""                                                 # no birth time: an inode can come back, so the zone cannot be marked
        text = "zone1:%d:%d:%d" % (st.st_dev, st.st_ino, born)
        return hashlib.sha256(text.encode("ascii")).hexdigest()[:32]
    except (OSError, ValueError):
        return ""


def entry_holds(ws: Path, zone: str, entry: Any) -> bool:
    """Is this stored entry for this zone good now: it has a marker, the zone folder can be read, and the two are the same folder?
    An entry from before markers has none, so it is not good until the owner turns the zone on again in Settings."""
    if not isinstance(entry, dict):
        return False
    stored = entry.get("marker")
    if not isinstance(stored, str) or not stored:
        return False
    now = zone_marker(ws, zone)
    return bool(now) and hmac.compare_digest(stored, now)


# --------------------------------------------------------------------------- reach

def _grant(gid: str) -> Optional[Dict[str, Any]]:
    return _sib("store").get_grant(gid)


def _live(ws: Path, grant: Dict[str, Any], known: Dict[str, bool]) -> Dict[str, Dict[str, Any]]:
    """The walled zones a grant holds that count now: still in the workspace, still walled, turned on (read or write), and the same folder
    that was turned on. An entry for a zone that is open now adds nothing here: an open zone is in every reach anyway."""
    out = {}
    for zone, entry in (grant.get("zones") or {}).items():
        if known.get(zone) and isinstance(entry, dict) and (entry.get("read") or entry.get("write")) and entry_holds(ws, zone, entry):
            out[zone] = entry
    return out


def _counts(ws: Path, grant: Dict[str, Any], known: Dict[str, bool]) -> Dict[str, Dict[str, Any]]:
    """The walled zones a connection holds. For a connection that only reads they are the live ones. A writing connection holds every live zone that the
    owner turned on since a connection may hold several (`several` in the entry). What an earlier Garrick stored counts as it counted it: one live zone
    is held, and of more than one it reached none, so none is held until the owner turns it on again (#908)."""
    live = _live(ws, grant, known)
    if grant.get("kind") == "reader":
        return live
    before = [z for z, e in live.items() if e.get("several") is not True]
    return {z: e for z, e in live.items() if e.get("several") is True or len(before) == 1}


def live_zones(ws: Path, grant: Dict[str, Any]) -> List[str]:
    """The names of the walled zones a connection holds now."""
    return sorted(_counts(ws, grant, {z["zone"]: z["walled"] for z in zones(ws)}))


def reach_of(ws: Path, grant: Dict[str, Any]) -> Dict[str, Any]:
    """What a grant may reach now: the zones that are open today, plus the walled zones the owner turned on for it, by name, that the workspace still
    has and that are still walled. A connection that only reads reaches all of its walled zones at once. A writing one reaches one of them at a
    time: `readable` and `writable` are the open zones, and `held` is each walled zone it holds, as (zone, may read, may write, marker).
    `Session.within` adds the one a chat works in."""
    known = {z["zone"]: z["walled"] for z in zones(ws)}
    classes = frozenset(c for c in grant.get("classes", ()) if c in ("read", "write"))
    live = _counts(ws, grant, known)
    readable = {z for z, walled in known.items() if not walled}
    if grant.get("kind") == "reader":                                  # reads in every zone it is given, walled ones too, and never writes
        marks = tuple(sorted((z.casefold(), str(e.get("marker"))) for z, e in live.items() if e.get("read")))
        readable |= {z for z, e in live.items() if e.get("read")}
        return {"readable": frozenset(readable | {KNOWLEDGE, DOCS}), "writable": frozenset(), "classes": classes & frozenset(("read",)),
                "marks": marks, "held": ()}
    held = tuple(sorted((z, bool(e.get("read")), bool(e.get("write")), str(e.get("marker"))) for z, e in live.items()))
    return {"readable": frozenset(readable | {KNOWLEDGE, DOCS}), "writable": frozenset(readable), "classes": classes, "marks": (), "held": held}


WRITE_TOOLS = ("save", "check_name", "prepare", "execute", "status", "session_preview", "session_start", "session_list", "session_end")   # the tools a connection that only reads does not list and is refused
READ_ONLY_SAY = "This connection only reads. It has no way to save anything. The owner chooses that when the connection is made."
READS_ONLY = "This connection only reads, so it cannot write in %s."
READER_PLACES = "The projects and threads this connection may reach, with their status. Name a zone to list only that one."     # `places`, as a connection that only reads lists it


def prune_absent(ws: Path, gid: str) -> None:
    """Drop the walled-zone entries of a grant for zones the workspace no longer has. Nothing is dropped when the zone list cannot be read."""
    known = [z["zone"] for z in zones(ws)]
    grant = _grant(gid)
    if known and grant and any(z not in known for z in (grant.get("zones") or {})):
        _sib("store").prune_zones(gid, known)


def reach_rows(ws: Path, gid: str) -> List[Dict[str, Any]]:
    """What Settings shows of a grant's reach: each zone, whether it is walled, whether the grant reads it and writes it, and
    the day the owner turned a walled zone on. Open zones are in the reach of every grant; the owner cannot take them out
    here, so the row says so."""
    prune_absent(ws, gid)
    grant = _grant(gid)
    if grant is None:
        return []
    out = []
    now = zones(ws)
    counts = _counts(ws, grant, {z["zone"]: z["walled"] for z in now})
    for z in now:
        entry = counts.get(z["zone"], {})                                 # an old entry, or another folder of that name: off until turned on again
        out.append({"zone": z["zone"], "walled": z["walled"],
                    "read": (not z["walled"]) or bool(entry.get("read")),
                    "write": ((not z["walled"]) and "write" in grant["classes"]) or bool(entry.get("write")),
                    "since": str(entry.get("read") or entry.get("write") or "")})
    return out


def zone_tag(zone: str) -> str:
    """How a handle names a walled zone: twelve characters of a hash, so that a handle shows no name of a zone."""
    return hashlib.sha256(str(zone).encode("utf-8")).hexdigest()[:12]


@dataclasses.dataclass(frozen=True)
class Session:
    """What one grant may do in one chat, as the service holds it. The tools take it as it is: they never build one. A writing connection may hold
    several walled zones (`held`), and a Session reaches one of them at most (`zone`): the one the chat's handle names. That keeps zones apart in a chat
    that goes on as it should. It is an aid against honest mistakes and not a boundary: an assistant can ask for a handle of another zone it holds."""
    grant_id: str
    workspace: Path
    classes: FrozenSet[str]
    readable: FrozenSet[str]
    writable: FrozenSet[str]
    secret: bytes = dataclasses.field(default=b"", repr=False, compare=False)
    marks: tuple = ()                    # (zone, marker) of the walled zone this chat works in: a zone made again is another reach. A reader has one for each
    name: str = ""                       # the name the owner sees in Settings for this connection: what a remote write's mark carries (#734)
    kind: str = ""                       # "reader": reads in every zone it is given and has no write tool; "" for the writing kind (#735)
    held: tuple = ()                     # every walled zone a writing connection holds: (zone, may read, may write, marker) (#908)
    zone: str = ""                       # the one of them this chat works in, or ""

    def holds(self, zone: Any) -> str:
        """The name of the walled zone the connection holds under this name, whatever zone the chat works in, or ""."""
        if not isinstance(zone, str) or not zone.strip():
            return ""
        return next((h[0] for h in self.held if h[0].casefold() == " ".join(zone.split()).casefold()), "")

    def within(self, zone: str = "") -> "Session":
        """This connection in a chat that works in `zone`, one of the zones it holds. With no zone: in the only one it holds, and in none where it holds
        several. A name it does not hold raises: no zone is ever guessed. A connection that only reads has no such choice and stays as it is."""
        if self.kind == "reader":
            return self
        want = zone or (self.held[0][0] if len(self.held) == 1 else "")
        hit = [h for h in self.held if h[0] == want]
        if want and len(hit) != 1:
            raise ValueError("That zone is not held.")
        walled = frozenset(h[0] for h in self.held)
        readable, writable, marks = self.readable - walled, self.writable - walled, ()
        for name, read, write, marker in hit:
            readable = readable | {name} if read else readable
            writable = writable | {name} if write else writable
            marks = ((name.casefold(), marker),)
        return dataclasses.replace(self, readable=readable, writable=writable, marks=marks, zone=want)

    def reach_id(self) -> str:
        """A short fingerprint of what this chat reaches: the classes, the two zone sets and the marker of its walled zone. For a connection that holds
        several it has all of them too, and the one the chat works in, so any change of the owner's at the Mac makes it another."""
        parts = [sorted(self.classes), sorted(z.casefold() for z in self.readable),
                 sorted(z.casefold() for z in self.writable), [list(m) for m in self.marks]]
        if len(self.held) > 1:
            parts += [self.zone, [list(h) for h in self.held]]
        return hashlib.sha256(json.dumps(parts).encode("utf-8")).hexdigest()[:16]

    def ids_id(self) -> str:
        """A short fingerprint of the whole connection, the same in each of its chats: what the record ids are kept under, so that two chats in two
        zones keep their own (#908). "" for a connection that only reads, whose ids are kept as they were."""
        if self.kind == "reader":
            return ""
        walled = frozenset(h[0] for h in self.held)
        parts = [sorted(self.classes), sorted(self.readable - walled), sorted(self.writable - walled), [list(h) for h in self.held]]
        return hashlib.sha256(json.dumps(parts).encode("utf-8")).hexdigest()[:12]

    def zone_allowed(self, zone: Any, write: bool = False) -> bool:
        """May this chat read (or write) this zone? Anything that is not a plain zone name, a zone it does not reach and a
        class the grant lacks all say no."""
        if not isinstance(zone, str) or not zone.strip():
            return False
        if ("write" if write else "read") not in self.classes:
            return False
        names = self.writable if write else self.readable
        return zone.strip().casefold() in {n.casefold() for n in names}

    def _key(self) -> bytes:
        return self.secret or _sib("store").handle_key()

    def new_handle(self) -> str:
        """A handle for an answer, good for twelve hours and for as long as the reach stays as it is. It names the walled zone the chat works in where the
        connection holds several; with one or none there is nothing to choose."""
        body = {"g": self.grant_id, "f": self.reach_id(), "e": int(_clock()) + HANDLE_SECONDS, "n": secrets.token_hex(4)}
        if self.zone and len(self.held) > 1:
            body["z"] = zone_tag(self.zone)
        raw = base64.urlsafe_b64encode(json.dumps(body, sort_keys=True).encode("utf-8")).decode("ascii").rstrip("=")
        sig = hmac.new(self._key(), raw.encode("ascii"), hashlib.sha256).hexdigest()[:32]
        return "h1.%s.%s" % (raw, sig)

    def at(self, handle: Any) -> "Session":
        """This connection in the chat a handle belongs to: the Session that works in the zone the handle names. It raises HandleRefused, with the words to
        start a new chat, for a handle this grant did not make, one out of date, one from before a change of the reach, and one whose zone is
        missing, not held any more, off, made again or open now. All of them say the same thing."""
        try:
            tag, raw, sig = str(handle).split(".")
            if tag != "h1" or len(sig) != 32:
                raise ValueError("form")
            good = hmac.new(self._key(), raw.encode("ascii"), hashlib.sha256).hexdigest()[:32]
            if not hmac.compare_digest(good, sig):
                raise ValueError("signature")
            body = json.loads(base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4)).decode("utf-8"))
            if body.get("g") != self.grant_id or int(body.get("e", 0)) <= _clock():
                raise ValueError("stale")
            zone = ""
            if "z" in body:
                named = [h[0] for h in self.held if zone_tag(h[0]) == body["z"]]
                if len(named) != 1:
                    raise ValueError("zone")
                zone = named[0]
            chat = self.within(zone)
            if body.get("f") != chat.reach_id():                       # the fingerprint holds the zone too, so the two must fit each other
                raise ValueError("stale")
            return chat
        except Exception:
            raise HandleRefused(HANDLE_WORDS) from None

    def check_handle(self, handle: Any) -> None:
        """Pass for a handle of this connection as it stands now, in any of its zones; otherwise raise HandleRefused."""
        self.at(handle)


def session_for(ws: Path, gid: str, scopes=None) -> Session:
    """The Session of a live grant, from the reach as it stands now, in a chat that has named no zone: `Session.at` gives the one of a handle. Raises
    ValueError for a grant that is gone or revoked: the caller turns that into a refusal."""
    grant = _grant(gid)
    if grant is None:
        raise ValueError("That connection is not active.")
    known = [z["zone"] for z in zones(ws)]
    if known and any(z not in known for z in (grant.get("zones") or {})):
        _sib("store").prune_zones(gid, known)                          # a zone that left the workspace takes its entry with it
        grant = _grant(gid) or grant
    reach = reach_of(ws, grant)
    classes = reach["classes"] if scopes is None else reach["classes"] & frozenset(scopes)   # never wider than the token's own scopes
    return Session(grant_id=gid, workspace=Path(ws), classes=classes, readable=reach["readable"],
                   writable=reach["writable"], marks=reach["marks"], name=str(grant.get("name") or ""),
                   kind="reader" if grant.get("kind") == "reader" else "", held=reach["held"]).within()
