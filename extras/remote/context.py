#!/usr/bin/env python3
"""context.py: what a grant may reach, and the handle that keeps a chat to it.

A grant's reach is the zones it may read and the zones it may write, set at the Mac. A zone is in it only by an entry that the owner turned
on in Settings, by name, with reads and writes as separate choices, the day, and the marker of the zone's folder. That holds for a walled zone
and for an open one (#1014): no zone comes by itself, not a new open one and not one that is made again. Knowledge and Garrick's docs may
always be read. Which zones there are, and which are walled, is the workspace's own zone function's word (`garrick_lib.load_context`, never a
parse of `System/context.md` here).

An entry says whether the zone was walled when it was turned on. One turned on while the zone was open does not count once the zone is walled,
because the owner was never shown what that gives away, and it goes: it is off until the owner turns it on again. One turned on while the zone
was walled goes on when the zone is open: the owner agreed to more, not to less.

A connection from before 0.110.0 reached each open zone without an entry. It gets one for each of them, once (`carry_over`).

No tool changes a reach, a grant or a setting. The tools have no argument that names a zone outside the reach; a zone, a path
or an id in a request is checked against the `Session`, and the check fails closed.

A handle is a signed note that says which grant and which reach an answer came from. It carries no secret and proves nothing
about the chat: it keeps record ids and retries apart, and it stops working the moment the reach changes, so an old chat
that carries on after the owner changed the reach is refused with the words "start a new chat". It names the one zone the chat works in, and
a chat that has chosen none works in none, with one zone held too. That is an aid against honest mistakes, not a boundary.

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
NEW_CONTEXT_SAY = "This connection holds no zone of that name. The owner turns zones on at the Mac, in Settings, Remote access."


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


def was_open(entry: Any) -> bool:
    """Whether an entry was turned on while its zone was open. Its marker is kept under a name of its own (`open_marker`, with `marker` empty): an
    older Garrick, which knows only walled entries, then takes it for no entry, and never for a yes to a walled zone."""
    return isinstance(entry, dict) and not entry.get("marker") and bool(entry.get("open_marker"))


def marker_of(entry: Any) -> str:
    stored = (entry.get("open_marker") if was_open(entry) else entry.get("marker")) if isinstance(entry, dict) else ""
    return stored if isinstance(stored, str) else ""


def entry_holds(ws: Path, zone: str, entry: Any) -> bool:
    """Is this stored entry for this zone good now: it has a marker, the zone folder can be read, and the two are the same folder?
    An entry from before markers has none, so it is not good until the owner turns the zone on again in Settings."""
    stored = marker_of(entry)
    if not stored:
        return False
    now = zone_marker(ws, zone)
    return bool(now) and hmac.compare_digest(stored, now)


# --------------------------------------------------------------------------- reach

def _grant(gid: str) -> Optional[Dict[str, Any]]:
    return _sib("store").get_grant(gid)


def _live(ws: Path, grant: Dict[str, Any], known: Dict[str, bool]) -> Dict[str, Dict[str, Any]]:
    """The entries of a grant that are good now: the zone is still in the workspace, it is on (read or write), it is the same folder that was
    turned on, and it is not one that was open then and is walled now."""
    out = {}
    for zone, entry in (grant.get("zones") or {}).items():
        if zone in known and isinstance(entry, dict) and (entry.get("read") or entry.get("write")) \
                and not (known[zone] and was_open(entry)) and entry_holds(ws, zone, entry):
            out[zone] = entry
    return out


def _from_before(ws: Path, grant: Dict[str, Any], known: Dict[str, bool]) -> List[str]:
    """The zones that an earlier Garrick turned on for a writing connection (no `several` in the entry) and that are not surely gone. An entry whose
    folder is another one by now is dead. One whose zone the list lacks is not: a list that is being saved lacks zones it has, and nothing in it
    says so (#1028). Nor is one whose folder cannot be looked at. Such a one reaches nothing itself (`_live`), and it still counts beside another.
    None for a connection that only reads: its entries never carry `several`, and it always held every zone that was turned on."""
    if grant.get("kind") == "reader":
        return []
    out = []
    for zone, entry in (grant.get("zones") or {}).items():
        if not isinstance(entry, dict) or entry.get("several") is True or not (entry.get("read") or entry.get("write")) or not marker_of(entry):
            continue
        now = zone_marker(ws, zone)
        if entry_holds(ws, zone, entry) if now else zone not in known or not no_folder(ws, zone):
            out.append(zone)
    return out


def _counts(ws: Path, grant: Dict[str, Any], known: Dict[str, bool]) -> Dict[str, Dict[str, Any]]:
    """The zones a connection holds. For a connection that only reads they are the live ones. A writing connection holds every live zone that the
    owner turned on since a connection may hold several (`several` in the entry). What an earlier Garrick stored counts as it counted it: one live zone
    is held, and of more than one it reached none, so none is held until the owner turns it on again (#908). No state of the list of zones makes one of
    two the only one (`_from_before`)."""
    live = _live(ws, grant, known)
    if grant.get("kind") == "reader":
        return live
    before = _from_before(ws, grant, known)
    return {z: e for z, e in live.items() if e.get("several") is True or len(before) == 1}


def live_zones(ws: Path, grant: Dict[str, Any]) -> List[str]:
    """The names of the zones a connection holds now, walled and open."""
    return sorted(_counts(ws, grant, {z["zone"]: z["walled"] for z in zones(ws)}))


def reach_of(ws: Path, grant: Dict[str, Any]) -> Dict[str, Any]:
    """What a grant may reach now: the zones the owner turned on for it, by name, that the workspace still has. A connection that only reads
    reaches all of them at once. A writing one reaches one of them at a time: `held` is each zone it holds, as (zone, may read, may write,
    marker), `readable` and `writable` hold no zone, and `Session.within` adds the one a chat works in. `walls` names the walled ones."""
    known = {z["zone"]: z["walled"] for z in zones(ws)}
    classes = frozenset(c for c in grant.get("classes", ()) if c in ("read", "write"))
    live = _counts(ws, grant, known)
    walls = frozenset(z for z in live if known[z])
    if grant.get("kind") == "reader":                                  # reads in every zone it is given, and never writes
        marks = tuple(sorted((z.casefold(), marker_of(e)) for z, e in live.items() if e.get("read")))
        readable = {z for z, e in live.items() if e.get("read")}
        return {"readable": frozenset(readable | {KNOWLEDGE, DOCS}), "writable": frozenset(), "classes": classes & frozenset(("read",)),
                "marks": marks, "held": (), "walls": walls}
    held = tuple(sorted((z, bool(e.get("read")), bool(e.get("write")), marker_of(e)) for z, e in live.items()))
    return {"readable": frozenset({KNOWLEDGE, DOCS}), "writable": frozenset(), "classes": classes, "marks": (), "held": held, "walls": walls}


SETTLED = 2.0           # seconds since the last save of `System/context.md`, before its list of zones is taken as whole
NOT_READ = "Garrick could not read the list of zones just now, so nothing was changed. Try again in a moment."
NOT_MARKED = "The folder of %s could not be read, and this connection had that zone before the update, so nothing was changed. Make the folder readable, then try again."


def _stamp(ws: Path):
    """What tells one save of the list of zones from another, or None where it cannot be read or was saved a moment ago: a file that is being
    written can show fewer zones than it has, or an open one as walled, and nothing in the text says so."""
    try:
        st = os.stat(str(Path(ws).joinpath(*_lib(ws).CONTEXT_FILE)))            # the file that the workspace's own zone function reads
    except (OSError, AttributeError, TypeError):
        return None
    return None if 0 <= time.time() - st.st_mtime < SETTLED else (st.st_mtime_ns, st.st_size, st.st_ino)


def no_folder(ws: Path, zone: str) -> bool:
    """Whether there is surely no folder of this name: nothing at all is there, or a file. A folder that cannot be looked at, and a link to a disk
    that is away, are not that."""
    try:
        st = os.lstat(str(Path(ws) / "Zones" / str(zone)))
    except (FileNotFoundError, NotADirectoryError, ValueError):
        return True
    except OSError:
        return False
    return not (stat.S_ISDIR(st.st_mode) or stat.S_ISLNK(st.st_mode))


def to_carry(ws: Path):
    """({open zone: marker}, "") for the zones that connections from before 0.110.0 reach now, or ({}, why it cannot be said yet). A zone in the list
    with no folder holds nothing, and one on a disk that keeps no creation time can never be turned on: each is left out and holds up nothing."""
    before = _stamp(ws)
    now = zones(ws)
    if not now or before is None or before != _stamp(ws):
        return {}, NOT_READ
    marks = {}
    for zone in (z["zone"] for z in now if not z["walled"]):
        mark = zone_marker(ws, zone)
        if mark:
            marks[zone] = mark
        elif not (no_folder(ws, zone) or keeps_no_birth_time(ws, zone)):
            return {}, NOT_MARKED % zone
    return marks, ""


def carry_over(ws: Path, gid: str = "") -> int:
    """Give each connection from before 0.110.0 an entry for each open zone it reaches at this moment, with the write it has today, once (#1014).
    How many connections got theirs. `gid` names one; without it, every one that has not had it.

    The service does it when it starts and Settings when it is read, and a request of a connection that has not had it does it first, so no
    connection is without its zones for a moment in which it is asked. All of one connection is one write, with the note that it was done
    (`carried`), under the store's lock: a stop leaves all of it or none, and of two processes the second finds it done. While something is in the
    way (`to_carry`: a list that is empty, not read whole or saved a moment ago, a folder that is there and cannot be read), nothing is written
    and the next look tries again. A list that is read and has no open zone to give is an answer: it is noted as done, with no entry, so a zone
    opened later does not come by itself. A connection made since is
    born with the note, and one that an older Garrick makes later has none, so it gets its zones as that Garrick told its owner."""
    store = _sib("store")
    waiting = [g for g in store.uncarried() if not gid or g == gid]
    if not waiting:
        return 0
    marks, why = to_carry(ws)
    if why:
        return 0
    return sum(1 for g in waiting if store.carry(g, marks))


def carry_waits(ws: Path, gid: str) -> str:
    """Why this connection still waits for the zones it reached before 0.110.0, or "": they can be given now, or they were. Until then
    the owner turns no zone on for it, because that would mark it as done (settings_actions._zone)."""
    return to_carry(ws)[1] if gid in _sib("store").uncarried() else ""


WRITE_TOOLS = ("save", "check_name", "prepare", "execute", "status", "session_preview", "session_start", "session_list", "session_end", "session_status", "session_send", "session_read", "session_cancel", "session_approve")   # the tools a connection that only reads does not list and is refused
READ_ONLY_SAY = "This connection only reads. It has no way to save anything. The owner chooses that when the connection is made."
READS_ONLY = "This connection only reads, so it cannot write in %s."
READER_PLACES = "The projects and threads this connection may reach, with their status. Name a zone to list only that one."     # `places`, as a connection that only reads lists it


def _gone(ws: Path, grant: Optional[Dict[str, Any]]) -> bool:
    """Take out the entries of a grant that can never count again: for a zone the workspace no longer has, and for one turned on while it was open
    that is walled now. Nothing goes when the zone list cannot be read, or was saved a moment ago: one read half saved lacks zones and shows open ones as
    walled (`_stamp`). Such an entry reaches nothing meanwhile (`_live`), and the next look takes it out. Where it is one of two or more from an earlier
    Garrick, of which the connection holds none, they all go: the one that is left is not turned on by the loss of the other (#1028). True when something went."""
    before = _stamp(ws)
    known = {z["zone"]: z["walled"] for z in zones(ws)}
    if before is None or before != _stamp(ws):
        return False
    held = (grant or {}).get("zones") or {}
    if not known or not (any(z not in known or (known[z] and was_open(e)) for z, e in held.items())
                         or any(not known.get(z) for z in _sib("store").went_walled(grant))):
        return False
    old = _from_before(ws, grant, known)
    _sib("store").prune_zones(grant["id"], known, [z for z, walled in known.items() if walled], old if len(old) > 1 and not set(old) <= set(known) else ())
    return True


def prune_absent(ws: Path, gid: str) -> None:
    """Drop the entries of a grant that can never count again. Nothing is dropped when the zone list cannot be read."""
    _gone(ws, _grant(gid))


WENT_WALLED = "Off since it became walled"


def reach_rows(ws: Path, gid: str) -> List[Dict[str, Any]]:
    """What Settings shows of a grant's reach: each zone, whether it is walled, whether the grant reads it and writes it, and the day the
    owner turned it on. Every zone has the same row, and one that nobody turned on is off. `why` says it of one that was on and is walled now."""
    carry_over(ws, gid)
    prune_absent(ws, gid)
    grant = _grant(gid)
    if grant is None:
        return []
    out = []
    now = zones(ws)
    counts = _counts(ws, grant, {z["zone"]: z["walled"] for z in now})
    went = _sib("store").went_walled(grant)
    for z in now:
        entry = counts.get(z["zone"], {})                                 # an old entry, or another folder of that name: off until turned on again
        out.append({"zone": z["zone"], "walled": z["walled"], "read": bool(entry.get("read")), "write": bool(entry.get("write")),
                    "since": str(entry.get("read") or entry.get("write") or "")})
        if not entry and z["walled"] and went.get(z["zone"]) and went[z["zone"]] == zone_marker(ws, z["zone"]):
            out[-1]["why"] = WENT_WALLED
    return out


def zone_tag(zone: str) -> str:
    """How a handle names a zone: twelve characters of a hash, so that a handle shows no name of a zone."""
    return hashlib.sha256(str(zone).encode("utf-8")).hexdigest()[:12]


@dataclasses.dataclass(frozen=True)
class Session:
    """What one grant may do in one chat, as the service holds it. The tools take it as it is: they never build one. A writing connection may hold
    several zones (`held`), walled and open, and a Session reaches one of them at most (`zone`): the one the chat's handle names, and none before it names one. That keeps zones apart in a chat
    that goes on as it should. It is an aid against honest mistakes and not a boundary: an assistant can ask for a handle of another zone it holds."""
    grant_id: str
    workspace: Path
    classes: FrozenSet[str]
    readable: FrozenSet[str]
    writable: FrozenSet[str]
    secret: bytes = dataclasses.field(default=b"", repr=False, compare=False)
    marks: tuple = ()                    # (zone, marker) of the zone this chat works in: a zone made again is another reach. A reader has one for each
    name: str = ""                       # the name the owner sees in Settings for this connection: what a remote write's mark carries (#734)
    kind: str = ""                       # "reader": reads in every zone it is given and has no write tool; "" for the writing kind (#735)
    held: tuple = ()                     # every zone a writing connection holds, walled or open: (zone, may read, may write, marker) (#908, #1014)
    zone: str = ""                       # the one of them this chat works in, or "" while it has chosen none
    walls: frozenset = frozenset()       # the walled ones among the zones the connection holds, whatever zone the chat works in

    def holds(self, zone: Any) -> str:
        """The name of the zone the connection holds under this name, whatever zone the chat works in, or ""."""
        if not isinstance(zone, str) or not zone.strip():
            return ""
        return next((h[0] for h in self.held if h[0].casefold() == " ".join(zone.split()).casefold()), "")

    def names(self) -> list:
        """The zones this connection was given, by name: what an answer may name to the owner."""
        return sorted((h[0] for h in self.held), key=str.casefold) if self.kind != "reader" \
            else sorted(self.readable - {KNOWLEDGE, DOCS}, key=str.casefold)

    def nowhere(self) -> bool:
        """Whether this chat still has to choose its zone. A connection that only reads has none to choose: it reads all of its zones at once."""
        return self.kind != "reader" and not self.zone

    def within(self, zone: str = "") -> "Session":
        """This connection in a chat that works in `zone`, one of the zones it holds. With no zone: in none, with one zone held too, because the owner
        says which one (#1014). A name it does not hold raises: no zone is ever guessed. A connection that only reads has no such choice and stays as it is."""
        if self.kind == "reader":
            return self
        hit = [h for h in self.held if h[0] == zone]
        if zone and len(hit) != 1:
            raise ValueError("That zone is not held.")
        every = frozenset(h[0] for h in self.held)
        readable, writable, marks = self.readable - every, self.writable - every, ()
        for name, read, write, marker in hit:
            readable = readable | {name} if read else readable
            writable = writable | {name} if write else writable
            marks = ((name.casefold(), marker),)
        return dataclasses.replace(self, readable=readable, writable=writable, marks=marks, zone=zone)

    def reach_id(self) -> str:
        """A short fingerprint of what this chat reaches: the classes, the zones with their markers, which are walled, and the one the chat works in.
        Any change of the owner's at the Mac makes it another, and so did the way zones are given in 0.110.0: an older handle fits none."""
        parts = ["zones-by-entry", sorted(self.classes), sorted(z.casefold() for z in self.readable),
                 sorted(z.casefold() for z in self.writable), [list(m) for m in self.marks], self.zone, [list(h) for h in self.held], sorted(self.walls)]
        return hashlib.sha256(json.dumps(parts).encode("utf-8")).hexdigest()[:16]

    def ids_id(self) -> str:
        """A short fingerprint of the whole connection, the same in each of its chats: what the record ids are kept under, so that two chats in two
        zones keep their own (#908). "" for a connection that only reads, whose ids are kept as they were."""
        if self.kind == "reader":
            return ""
        parts = ["zones-by-entry", sorted(self.classes), [list(h) for h in self.held], sorted(self.walls)]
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
        """A handle for an answer, good for twelve hours and for as long as the reach stays as it is. It names the zone the chat works in,
        with one zone held too, and no zone for a chat that has chosen none."""
        body = {"g": self.grant_id, "f": self.reach_id(), "e": int(_clock()) + HANDLE_SECONDS, "n": secrets.token_hex(4)}
        if self.zone:
            body["z"] = zone_tag(self.zone)
        raw = base64.urlsafe_b64encode(json.dumps(body, sort_keys=True).encode("utf-8")).decode("ascii").rstrip("=")
        sig = hmac.new(self._key(), raw.encode("ascii"), hashlib.sha256).hexdigest()[:32]
        return "h1.%s.%s" % (raw, sig)

    def at(self, handle: Any) -> "Session":
        """This connection in the chat a handle belongs to: the Session that works in the zone the handle names. It raises HandleRefused, with the words to
        start a new chat, for a handle this grant did not make, one out of date, one from before a change of the reach, and one whose zone is
        missing, not held any more, off or made again. All of them say the same thing."""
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
    carry_over(ws, gid)
    grant = _grant(gid)
    if _gone(ws, grant):                                                # a zone that left the workspace takes its entry with it
        grant = _grant(gid)
    if grant is None:
        raise ValueError("That connection is not active.")
    reach = reach_of(ws, grant)
    classes = reach["classes"] if scopes is None else reach["classes"] & frozenset(scopes)   # never wider than the token's own scopes
    return Session(grant_id=gid, workspace=Path(ws), classes=classes, readable=reach["readable"],
                   writable=reach["writable"], marks=reach["marks"], name=str(grant.get("name") or ""),
                   kind="reader" if grant.get("kind") == "reader" else "", held=reach["held"], walls=reach["walls"]).within()
