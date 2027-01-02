#!/usr/bin/env python3
"""turn_record.py: the records of the sessions that Garrick drives, of their turns and of what waits for a yes from the owner (#1018).

They are in the service's own folder, `turns/`, mode 0700, each file 0600:

    <id>.json          a session: its connection (never the id itself), its zone and place, Claude Code's own id for it, how many turns it had
    <id>/turn.json     its last turn: its state, when it began and ended, what it left (a count of files), Claude Code's process
    <id>/text.txt      what that turn answered, whole
    <id>/a-<id>.json   an action that waits, or waited, for a yes: the tool, a digest of its exact input, the words, when it ends, what became of it
    <id>/ask.json      a prompt that was read back and not sent yet: a digest of it, never the prompt
    <id>/run           locked by the turn's holder for as long as it lives: how a turn that ended by itself is told from one that works
    <id>/cancel        told to stop

Every record carries `mark`, the keyed digest that a session's record carries (session_start.digest), over all its other fields. One that was written by
anything but the service, a holder or the owner's own hand at the Mac releases nothing. **What that does not prove:** a program that runs as the
owner and reads the owner's files can read the key too, and could write a yes. A session has no such program without a yes that names the command.

**An approval** is `waiting`, then `yes`, `no`, `late` or `ended`, once, under the session's lock, and a `yes` is `used` before the action goes on. The first
answer counts, wherever it came from.

Standard library only: it runs on the Python macOS ships.
"""

from __future__ import annotations

import contextlib
import errno
import fcntl
import hashlib
import hmac
import importlib.util
import json
import os
import re
import secrets
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parent


def beside(name, key="", folder=HERE):
    """Another file of this folder by its path, for a reader with no package around it: the service's list of tools, the holder, Settings, the receiver. The
    folder is not put on the path of who asks: its `common.py` would be found by others."""
    key = key or name
    mod = sys.modules.get(key)
    if mod is None:
        spec = importlib.util.spec_from_file_location(key, str(folder / (name + ".py")))
        mod = importlib.util.module_from_spec(spec)
        sys.modules[key] = mod
        try:
            spec.loader.exec_module(mod)
        except BaseException:
            sys.modules.pop(key, None)
            raise
    return mod


try:
    from . import session_start as ss
except ImportError:
    ss = beside("session_start")

ID = re.compile(r"[0-9a-f]{16}")
AID = re.compile(r"[0-9a-f]{12}")
APPROVAL_KEEP = 15 * 60                                         # seconds an action waits for a yes
CONFIRM_KEEP = 10 * 60                                          # seconds a prompt that was read back can be sent
IDLE_KEEP = 24 * 3600                                           # seconds a session with no turn stays open
GIVE_UP = 30                                                    # seconds for a holder to have its lock: the copy is made after
ENDING = 15                                                     # seconds Settings waits for the sessions it ends
BUSY = ("starting", "working", "waiting")
SWITCH = "work"                                                 # its line in switches.py: for Claude Code
SWITCH_OF = {"codex": "codex"}                                  # an engine with a yes of its own: one for Claude Code is none for it

NOT_WAITING = "That action is not waiting any more. Nothing was done."
LATE_SAY = "That action waited 15 minutes with no answer, so it did not run."
OUTSIDE_NEEDED = "outside"


def folder(root) -> Path:
    path = Path(root) / "turns"
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(str(path), 0o700)
    return path


def of(root, sid) -> Path:
    if not isinstance(sid, str) or not ID.fullmatch(sid):
        raise ValueError("no session of that id")
    return folder(root) / sid


@contextlib.contextmanager
def locked(root, sid=""):
    """One hand at a time: on the list of sessions, or on one of them."""
    path = (of(root, sid) if sid else folder(root)) / "lock"
    fd = os.open(str(path), os.O_RDWR | os.O_CREAT, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def keep(root, path, rec) -> dict:
    raw = ss.key(folder(root), make=True)
    if raw is None:
        raise OSError("no key for the record")
    rec = {k: v for k, v in rec.items() if k != "mark"}
    rec["at"] = str(Path(path).relative_to(folder(root)))           # a record that is copied to another place is not that one
    rec["mark"] = ss.digest(rec, raw)
    ss.write(Path(path), rec)
    return rec


def load(root, path):
    """A record as the service wrote it, or None: gone, not read, changed by another hand, or moved."""
    rec = ss.read(Path(path))
    raw = ss.key(folder(root))
    if not rec or raw is None or rec.get("at") != str(Path(path).relative_to(folder(root))):
        return None
    return rec if hmac.compare_digest(str(rec.get("mark") or "").encode("utf-8"), ss.digest(rec, raw).encode("ascii")) else None


# ------------------------------------------------------------------ sessions

def session(root, sid):
    return load(root, folder(root) / (sid + ".json")) if isinstance(sid, str) and ID.fullmatch(sid) else None


def sessions(root) -> list:
    """The sessions that are open, oldest first. Reads; removes nothing."""
    if not (Path(root) / "turns").is_dir():
        return []
    out = [session(root, p.stem) for p in folder(root).glob("*.json")]
    return sorted((r for r in out if r), key=lambda r: r["created"])


def named(rec) -> str:
    """A session's name as the owner is asked about it: one that is not Claude Code's says whose it is."""
    return "%s (%s)" % (rec["name"], "Codex") if rec.get("engine") == "codex" else rec["name"]


def change(root, sid, **fields):
    with locked(root):
        rec = session(root, sid)
        return keep(root, folder(root) / (sid + ".json"), dict(rec, **fields)) if rec else None


GONE, GONE_KEEP = "gone-", 24 * 3600


def forget(root, sid) -> None:
    """Take a session's record away with all that is under it. How its approvals ended stays for a day, with no word of them: the box at the Mac may still
    show one, and has to say what became of it."""
    where = of(root, sid)
    with contextlib.suppress(Exception):
        rec, rows = session(root, sid), {a["id"]: {k: a[k] for k in ("digest", "state", "by")} for a in approvals(root, sid)}
        if rec and rows:
            keep(root, folder(root) / (GONE + sid + ".json"), {"ws": rec["ws"], "approvals": rows})
        for p in folder(root).glob(GONE + "*.json"):
            if time.time() - p.stat().st_mtime > GONE_KEEP:
                p.unlink()
    with contextlib.suppress(OSError):
        (folder(root) / (sid + ".json")).unlink()
    shutil.rmtree(str(where), ignore_errors=True)


def held(root, sid) -> bool:
    """Whether the holder of a session's turn lives."""
    try:
        fd = os.open(str(of(root, sid) / "run"), os.O_RDWR)
    except OSError:
        return False
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return False
    except OSError as e:
        return e.errno in (errno.EWOULDBLOCK, errno.EACCES)
    finally:
        os.close(fd)


def turn(root, sid):
    return load(root, of(root, sid) / "turn.json")


def put_turn(root, sid, rec) -> dict:
    return keep(root, of(root, sid) / "turn.json", rec)


def text_of(root, sid) -> str:
    try:
        return (of(root, sid) / "text.txt").read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return ""


def put_text(root, sid, text) -> None:
    path = of(root, sid) / "text.txt"
    with os.fdopen(os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8", errors="replace") as f:
        f.write(text)


def of_grant(grant_id, root) -> list:
    """A connection's sessions, for Settings and for the list of tools. Reads; writes nothing."""
    return [r for r in sessions(root) if r["grant"] == ss.who(grant_id)]


# ------------------------------------------------------------------ the end of a turn that nobody holds, and of a session

def reap(root, rec) -> dict:
    """The last turn of a session as it is now, or {}. One whose holder died is over: what is left of its process is stopped, and it says so."""
    now = turn(root, rec["id"])
    if not now or now["state"] not in BUSY or held(root, rec["id"]):
        return now or {}
    with locked(root, rec["id"]):
        now = turn(root, rec["id"]) or {}
        if now.get("state") not in BUSY or held(root, rec["id"]) or (now["state"] == "starting" and time.time() - now["started"] < GIVE_UP):
            return now
        if now.get("pid") and now.get("began") and ss.began(now["pid"]) == now["began"]:
            try:
                os.killpg(now["pid"], signal.SIGKILL)               # the process of our own record, by its id and the time it started
            except OSError:
                pass
        end_all(now.get("under") or [])                             # what its engine started in a group of its own, as the holder last saw it
        for name in ("rules.md", "settings.json", "began", "cancel"):
            try:
                (of(root, rec["id"]) / name).unlink()
            except OSError:
                pass
        return put_turn(root, rec["id"], dict(now, state="lost", why="lost", say=LOST_SAY, ended=time.time()))


def ids_under(pid) -> list:
    """The id of every process that came from this one, whatever group it is in now."""
    try:
        got = subprocess.run(["/bin/ps", "-axo", "pid=,ppid="], capture_output=True, text=True, timeout=10, stdin=subprocess.DEVNULL, env={"LC_ALL": "C"}).stdout
        pairs = [tuple(int(n) for n in line.split()) for line in got.splitlines() if len(line.split()) == 2]
    except (OSError, ValueError, subprocess.SubprocessError):
        return []
    found, more = [], {pid}
    while more:
        more = {p for p, up in pairs if up in more and p not in found and p != pid}
        found += sorted(more)
    return found


def under(pid) -> list:
    """The same, each with when it began."""
    return [(p, ss.began(p)) for p in ids_under(pid)]


def end_all(rows) -> None:
    """Stop what `under` gave, each by its id and the time it began."""
    for pid, when in rows:
        if when and ss.began(pid) == when:
            try:
                os.kill(pid, signal.SIGKILL)
            except OSError:
                pass


def tell_end(rec, root) -> None:
    """Stop the turn of a session, if one runs."""
    if held(root, rec["id"]):
        (of(root, rec["id"]) / "cancel").touch(0o600)


def finish(recs, root, seconds=None) -> list:
    """End these sessions, a turn that runs included, for the chat and for Settings: each record goes once its turn is over. Gives back the ones whose turn
    has not ended yet."""
    for rec in recs:
        tell_end(rec, root)
    until, left = time.time() + (ENDING if seconds is None else seconds), []
    for rec in recs:
        while held(root, rec["id"]) and time.time() < until:
            time.sleep(0.1)
        if held(root, rec["id"]):
            left.append(rec)
            continue
        reap(root, rec)
        forget(root, rec["id"])
    return left


# ------------------------------------------------------------------ whether the owner still lets it

def allowed(grant_id, root, engine=None) -> bool:
    """Whether the owner's switch for this is on for a connection, asked now: the one of Claude Code, or of the engine that is named."""
    return _sib("switches").on(grant_id, SWITCH_OF.get(engine, SWITCH), root)


@contextlib.contextmanager
def with_path(folder):
    """A folder on the module path while one of its files loads, and off again after: what the file put there itself goes too. The service keeps no folder of
    the workspace on its path, or a file a session wrote there could stand in for a module."""
    before, own = list(sys.path), os.path.realpath(str(folder))
    if str(folder) not in sys.path:
        sys.path.append(str(folder))
    try:
        yield
    finally:
        if not any(os.path.realpath(p) == own for p in before if p):
            sys.path[:] = [p for p in sys.path if not p or os.path.realpath(p) != own]


def _sib(name):
    return beside(name, "garrick_remote_" + name, HERE.parent)


def _grant(root, rec):
    """(id, record) of a session's connection, or None when it is gone."""
    grants = (ss.read(Path(root) / ss.GRANTS) or {}).get("grants")
    return next(((g, v) for g, v in grants.items() if ss.who(g) == rec["grant"] and isinstance(v, dict) and not v.get("revoked")), None)


def reaches(root, rec) -> bool:
    """Whether a session's connection holds its zone, the very folder it was, with the right to read and write. It raises where that cannot be read."""
    hit = _grant(root, rec)
    if hit is None:
        return False
    reach = _sib("context").reach_of(Path(rec["ws"]), dict(hit[1], id=hit[0]))
    return "write" in reach["classes"] and any(h[0] == rec["zone"] and h[1] and h[2] and h[3] == rec["marker"] for h in reach["held"])


def still(root, rec) -> bool:
    """Whether the owner's own settings still let this session work, asked now: remote access is on, not paused or off, its connection is there with the
    switch on, and it holds the zone. What cannot be read says no."""
    try:
        hit = _grant(root, rec)
        return (ss.read(Path(root) / "settings.json") or {}).get("status") == "on" and hit is not None and allowed(hit[0], root, rec.get("engine")) and reaches(root, rec)
    except Exception:
        return False


# ------------------------------------------------------------------ approvals

def digest_of(tool, given) -> str:
    """The digest of one exact action: the tool and every field of its input."""
    return hashlib.sha256(json.dumps([tool, given], ensure_ascii=False, sort_keys=True).encode("utf-8", "surrogatepass")).hexdigest()


def approval_path(root, sid, aid) -> Path:
    if not isinstance(aid, str) or not AID.fullmatch(aid):
        raise ValueError("no approval of that id")
    return of(root, sid) / ("a-%s.json" % aid)


def approval(root, sid, aid):
    try:
        return load(root, approval_path(root, sid, aid))
    except ValueError:
        return None


def approvals(root, sid) -> list:
    """The session's approvals, oldest first."""
    out = [load(root, p) for p in of(root, sid).glob("a-*.json")]
    return sorted((a for a in out if a), key=lambda a: (a["made"], a["id"]))


def ask(root, sid, n, tool, given, way, told, now_is="") -> dict:
    """Write down an action that waits. `way` is "chat" or "outside"; `now_is` is what the file is at the question."""
    aid, at = secrets.token_hex(6), time.time()
    return keep(root, approval_path(root, sid, aid), {
        "id": aid, "session": sid, "turn": n, "tool": tool, "digest": digest_of(tool, given), "way": way, "what": told["what"], "exact": told["exact"],
        "mac_only": told["mac_only"], "why": told["why"], "means": told.get("means", ""), "now": now_is, "made": at, "ends": at + APPROVAL_KEEP, "state": "waiting", "by": "", "message": 0})


def waits(root, sid, a, now=None) -> bool:
    return bool(a) and a["state"] == "waiting" and (now or time.time()) < a["ends"] and held(root, sid)


def answer(root, sid, aid, yes, by, seen="", message=0) -> tuple:
    """(whether this answer counts, the words). `by` is "chat", "telegram" or "mac". A yes from the chat counts only for what can be undone; `seen` is the
    digest of the action that the question showed, and a yes to another one is no yes; one from Telegram also has to answer the very `message` that this
    record names. The first answer is the one: after a yes, any other gets what the record says became of it, never that nothing was done."""
    if by not in ("chat", "telegram", "mac"):
        return False, NOT_WAITING
    try:
        rec = session(root, sid)
        if rec is None:
            return False, _had_yes(root, sid, aid, seen) or NOT_WAITING
        with locked(root, sid):
            a = approval(root, sid, aid)
            if a is None or (by != "chat" and not hmac.compare_digest(str(seen), a["digest"])) or (by == "telegram" and (not message or a["message"] != message)):
                return False, NOT_WAITING
            now = time.time()                                       # one clock for the whole answer: what is told as in time is written as in time
            if not waits(root, sid, a, now):
                late = a["state"] == "late" or (a["state"] == "waiting" and now >= a["ends"])
                return False, LATE_SAY if late else _had_yes(root, sid, aid, a["digest"]) or NOT_WAITING
            if yes and by == "chat" and a["way"] != "chat":
                return False, OUTSIDE_NEEDED
            if yes and (not still(root, rec) or (by == "telegram" and a["mac_only"])):
                return False, NOT_WAITING
            keep(root, approval_path(root, sid, aid), dict(a, state="yes" if yes else "no", by=by, answered=now))
    except (OSError, ValueError, KeyError):
        return False, UNKNOWN
    return True, "Yes. The session goes on with that one action." if yes else "No. That action does not run."


LOST_SAY = "The turn ended by itself before it had an answer. What waited for a yes did not run."
MAC_ONLY = {"long": "It is too long for a message, so only the Mac shows it whole.",
            "odd": "It holds characters that do not show, or that look like others, so only the Mac may show it. Each is written out."}


def open_now(root, ws) -> list:
    """The approvals that wait now in the sessions of this workspace, oldest first, for the Mac. Reads only."""
    out = []
    for rec in sessions(root):
        if os.path.realpath(rec["ws"]) == os.path.realpath(str(ws)) and held(root, rec["id"]):
            out += [{"session": rec["id"], "approval": a["id"], "digest": a["digest"], "name": named(rec), "zone": rec["zone"], "what": a["what"], "exact": a["exact"],
                     "why": MAC_ONLY.get(a["why"], ""), "means": a.get("means") or "Garrick cannot tell what this does.", "way": a["way"], "made": a["made"], "minutes": max(1, int((a["ends"] - time.time() + 59) // 60))}
                    for a in approvals(root, rec["id"]) if waits(root, rec["id"], a)]
    return sorted(out, key=lambda r: r["made"])


PLACES = {"chat": "in the chat", "telegram": "in Telegram", "mac": "at the Mac"}
UNKNOWN = "Garrick does not know whether it ran."


def outcome(root, ws, sid, aid, digest) -> str:
    """What became of an action that does not wait any more, for the box at the Mac that had it on show: who asks names its digest. Reads only. "Nothing was
    done" is said only where the record shows that no yes was used and none can be; what is missing or does not verify says that Garrick does not know."""
    now = time.time()                                               # before the record is read: a yes that lands after it was in time
    try:
        if not (isinstance(sid, str) and ID.fullmatch(sid)):
            return UNKNOWN
        rec = session(root, sid)
        gone = None if rec else load(root, folder(root) / (GONE + sid + ".json"))
        a = approval(root, sid, aid) if rec else gone["approvals"].get(aid) if gone else None
        if not a or os.path.realpath((rec or gone)["ws"]) != os.path.realpath(str(ws)) or not hmac.compare_digest(str(digest), a["digest"]):
            return UNKNOWN
        state, live, where = a["state"], bool(rec) and held(root, sid), PLACES.get(a["by"], "")
        if state == "late" or (state == "waiting" and rec and now >= a["ends"]):
            return "nobody answered in time. Nothing was done."
        if state == "ended" or (state == "waiting" and not live):
            return "the %s before the action ran. Nothing was done." % ("work was stopped" if rec else "session was ended")
        if not where:
            return UNKNOWN
        if state == "no":
            return "answered No %s. Nothing was done." % where
        if state == "changed":
            return "answered Yes %s, but the file had changed since the question. Nothing was done." % where
        if state in ("yes", "used") and live and not (state == "yes" and a.get("taken")):
            return "answered Yes %s. The session goes on with that one action." % where
        if state == "used":
            return "answered Yes %s. The action was let through." % where
    except Exception:
        pass
    return UNKNOWN


def _had_yes(root, sid, aid, digest) -> str:
    """What is told to an answer that comes after a yes to that very action, also when the session is over; "" when the record shows no yes."""
    rec = session(root, sid)
    gone = None if rec or not (isinstance(sid, str) and ID.fullmatch(sid)) else load(root, folder(root) / (GONE + sid + ".json"))
    a = approval(root, sid, aid) if rec else gone["approvals"].get(aid) if gone else None
    if not a or a["state"] not in ("yes", "used") or not hmac.compare_digest(str(digest), a["digest"]):
        return ""
    said = outcome(root, (rec or gone)["ws"], sid, aid, digest)
    return "It was " + said if said.startswith("answered") else said


def settle(root, sid, aid, **fields):
    """The holder's own hand on an approval: noted, late or ended."""
    with locked(root, sid):
        a = approval(root, sid, aid)
        return keep(root, approval_path(root, sid, aid), dict(a, **fields)) if a else None


def too_late(root, sid, aid) -> bool:
    """Close an action that nobody answered in time. False when an answer landed since the holder read the record: that answer was told to the owner, so it
    is the one that counts."""
    with locked(root, sid):
        a = approval(root, sid, aid)
        if a and a["state"] in ("yes", "no"):
            return False
        if a and a["state"] == "waiting":
            keep(root, approval_path(root, sid, aid), dict(a, state="late"))
    return True


def use(root, sid, aid, tool, given) -> bool:
    """Spend a yes, once, for the very input that waits: True when the action may go on. Everything is asked again here."""
    rec = session(root, sid)
    with locked(root, sid):
        a = approval(root, sid, aid)
        if not rec or not a or a["state"] != "yes" or a["digest"] != digest_of(tool, given) or not a.get("answered") or a["answered"] >= a["ends"] or not still(root, rec):
            return False
        if a["by"] == "chat" and a["way"] != "chat":
            return False
        keep(root, approval_path(root, sid, aid), dict(a, state="used", used=time.time()))
    return True


# ------------------------------------------------------------------ a prompt, read back first

def prompt_digest(grant, sid, prompt) -> str:
    return hashlib.sha256(json.dumps([grant, sid, prompt], ensure_ascii=False).encode("utf-8", "surrogatepass")).hexdigest()


def value_digest(value) -> str:
    return hashlib.sha256(str(value).encode("utf-8", "replace")).hexdigest()


def offer(root, rec, prompt) -> str:
    """Keep that this prompt was read back, and give the value that sends it. One at a time for a session: a new one ends the one before."""
    value = secrets.token_hex(8)
    with locked(root, rec["id"]):
        keep(root, of(root, rec["id"]) / "ask.json", {"value": value_digest(value), "digest": prompt_digest(rec["grant"], rec["id"], prompt), "made": time.time()})
    return value


def confirmed(root, rec, prompt, value) -> str:
    """"" when the value is the one of this very prompt, not used and not old; else "late" or "other"."""
    a = load(root, of(root, rec["id"]) / "ask.json")
    if not a or not hmac.compare_digest(value_digest(value), a["value"]) or not hmac.compare_digest(a["digest"], prompt_digest(rec["grant"], rec["id"], prompt)):
        return "other"
    return "" if 0 <= time.time() - a["made"] < CONFIRM_KEEP else "late"
