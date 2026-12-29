#!/usr/bin/env python3
"""session_start.py: start, list and end a Claude Code session in one zone, from a remote chat (#952).

Garrick's remote tools never run a command. For work that needs one, this hands over to a Claude Code session on this Mac, with Remote
Control on, which the owner then uses in the Claude app under Claude Code's own permission prompts.

    preview   the zone, the folder, the Mac and the session's name, with a confirmation value for that one start
    start     starts it, with that value; at most MOST at once
    listing   the sessions this connection started, in the zones its chat reaches
    end       ends one of them

**What a call can say.** A zone, a project and a thread, by the names `places` returned, a confirmation value and a session's id. Each name is
matched to a folder that is there, and one with a character a shell reads, a leading dash or a line break is refused. The command is fixed in
`command()`, is run as a list, and never through a shell. It always names the permission mode that asks (`asking()`), so that a session from
the phone never takes a looser one from the owner's settings.

**What the session is told.** Nothing. It starts and waits for the owner's first message, so nothing a chat wrote in a note is acted on by a start.
The answer gives the owner the words to say first.

**What this does not prove.** The confirmation value is a check against a stale preview. The assistant sends it back, and Garrick cannot check that
the owner answered. And a session is not kept inside its zone by the folder it starts in: the read guard and the owner's own prompts are what
hold there.

**Who holds the process.** `hold` is a process of its own, in its own process session, with a clean environment. It gives Claude Code the terminal
it needs (a pseudo-terminal), answers nothing, and holds `<id>.run` locked for as long as it lives. The lock is how a session is found again after
the service restarts, and how one that ended leaves the list. To end a session a file is left for its holder, and the holder stops its own child. It
stops it too when the connection is no longer there, however it was revoked. Should a holder die, its session is known by its process id together with
the time that process started, never by the id alone, so an id used again is never taken for ours. If a prompt shows before Remote Control is on (trust in the folder, or
Remote Control itself), the holder stops the session: that yes is the owner's, at the Mac.

**What an end goes by.** A process of a record is signalled only when the record carries `mark`, a keyed digest over all its other fields, and the
process is the one that started at the time of the record. The key is `session.key`, 32 random bytes in the service's own folder, mode 0600, beside
`sessions/` and not in it. Only this file reads it: the service, a session's holder and Settings' own end. A program that can write in `sessions/` and
not read that key can point an end at nothing. One that runs as the owner and reads the owner's files can read the key too, and could signal the
process itself. A record with no such mark, as v0.108.0 wrote them, ends nothing: its holder still stops the session when it is told to, and with
its holder gone the record is dropped.

**When a process cannot be identified.** `ps` says when it started, and macOS is asked itself when `ps` does not run. With neither, nothing is signalled:
the record counts for UNTOLD seconds at most, and an end from Settings or the chat drops it and says that the session may still be open.

The records are in the service's own folder, `sessions/`, mode 0600. The link is in none of them and in no log: it is read again for each answer.

Standard library only: it runs on the Python macOS ships.
"""

from __future__ import annotations

import ctypes
import errno
import fcntl
import hashlib
import hmac
import json
import os
import platform
import pty
import re
import secrets
import select
import signal
import struct
import subprocess
import sys
import termios
import time
import unicodedata
from contextlib import contextmanager
from pathlib import Path

sys.dont_write_bytecode = True

try:
    from . import common, reads, writes
except ImportError:                 # a script of its own, as the holder is, or Settings' own reading of the switch: neither needs them
    common = reads = writes = None

MOST = 3                            # sessions at once on this Mac, whichever connection started them
PREVIEW_KEEP = 3600                 # seconds a preview can be started
READY = 40                          # seconds for Remote Control to come on; a session that is not on by then is stopped
ENDING = 12                         # seconds an end waits for the session to be gone
STOPPING = 8                        # seconds between asking the session to stop and stopping it
LOOK = 2                            # seconds between two looks at whether the connection is still there
UNTOLD = 3600                       # seconds a record counts while nothing can say whether its process still runs
MOST_NAME = 80
KEY_FILE = "session.key"            # beside sessions/, in the service's own folder
STARTS, ENDS = ("session_preview", "session_start"), ("session_list", "session_end", "session_status")
TURNS = ("session_send", "session_read", "session_cancel", "session_approve")      # of a session that Garrick drives
MODES = ("manual", "default")        # the permission mode that asks, by the names Claude Code has given it
GRANTS = "auth.json"                # the service's list of connections, store.AUTH_FILE
PYTHON = "/usr/bin/python3"
ID = re.compile(r"[0-9a-f]{16}")
LINK = "https://claude.ai/code/"
BRIDGE = re.compile(r"session_[A-Za-z0-9_-]{8,80}")
CONVERSATION = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
UNSAFE = re.compile(r"[\x00-\x1f\x7f\u0085\u2028\u2029;&|<>$`\"'\\*?\[\]{}()!#~%^=/:]")
PATH = "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"

OFF_SAY = ("Starting a session is off for this connection. The owner can turn it on at the Mac, in Settings, Remote access. Nothing was started.")
NAME_SAY = ("A name in that request has a character that Garrick does not pass to a program. Nothing was started. "
            "Start a session in the zone without it, or rename it.")
INSTRUCTIONS_SAY = ("Claude Code reads a note of that name as instructions, so no session starts from it. Nothing was started. "
                    "Start a session in the zone without it, or rename it.")
FULL_SAY = ("%d sessions that chats opened are open on this Mac, and that is the most. End one of yours first. Where another connection opened them, the owner "
            "ends one at the Mac, in Settings, Remote access. Nothing was started." % MOST)
NO_CLAUDE_SAY = "Claude Code is not on this Mac, or is too old to start with Remote Control. Nothing was started."
TRUST_SAY = "Claude Code needs a yes once at the Mac before it works in %s. Open Claude Code in that folder there. No session is running."
CONTROL_SAY = "Claude Code needs a yes once at the Mac before it uses Remote Control. Run claude --remote-control in %s there. No session is running."
PROMPT_SAY = "Claude Code asked something that only the Mac can answer, in %s. Open Claude Code there once. No session is running."
FAILED_SAY = "The session did not start with Remote Control on, so it was stopped. Try Claude Code at the Mac, in %s."
NEEDS_YES = ("Nothing was started. A start needs the confirmation value that came with its preview. Show the owner the preview, and start only after "
             "the owner says yes. Garrick cannot check that. The value proves only that it was issued with this preview, once, for an hour.")
NOT_THIS = "That is not the confirmation value of a preview of this session as it stands now. Nothing was started. Preview it again."
NO_SESSION = "There is no such session. session_list gives the ones that are open."
ENDED_SAY = "The session is ended."
UNTOLD_SAY = ("The program that held this session is gone, and this Mac could not say whether the session still runs, so nothing was stopped. It is off the "
              "list. Look in the Claude app, under Code, and end it there if it is open.")
ENDING_SAY = "The session was told to end and has not ended yet. Ask for the list in a moment."


# ------------------------------------------------------------------ the folder and the switch

def folder(root=None) -> Path:
    """Where the records are. Settings gives the service's folder; a tool asks for it."""
    path = Path(root) / "sessions" if root else common.state_root() / "sessions"
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(str(path), 0o700)
    return path


def who(grant_id) -> str:
    """A connection as a record names it: never the id itself."""
    return hashlib.sha256(str(grant_id).encode("utf-8")).hexdigest()[:12]


def write(path: Path, data: dict) -> None:
    tmp = path.with_name("%s.tmp-%d" % (path.name, os.getpid()))
    with os.fdopen(os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
        json.dump(data, f)
    os.replace(str(tmp), str(path))


def read(path: Path):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def key(base: Path, make=False):
    """The key of the marks for the records in `base`, or None. Made once, by the service, when it starts a first session: never by who only checks."""
    path = Path(base).parent / KEY_FILE
    for _ in range(2):
        try:
            fd = os.open(str(path), os.O_RDONLY | os.O_NOFOLLOW)
        except FileNotFoundError:
            fd = None
        except OSError:
            return None
        if fd is not None:
            with os.fdopen(fd, "rb") as f:
                raw = f.read(33)
            if len(raw) == 32:
                return raw
            if not make:
                return None
            path.unlink()                                          # cut short: the marks made with it are worth nothing any more
        if not make:
            return None
        tmp = path.with_name("%s.tmp-%d" % (KEY_FILE, os.getpid()))
        with os.fdopen(os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "wb") as f:
            f.write(secrets.token_bytes(32))
        try:
            os.link(str(tmp), str(path))                           # the first one made stays
        except FileExistsError:
            pass
        finally:
            tmp.unlink()
    return None


def digest(rec, raw) -> str:
    return hmac.new(raw, json.dumps({k: v for k, v in rec.items() if k != "mark"}, sort_keys=True).encode("utf-8"), hashlib.sha256).hexdigest()


def marked(rec, base) -> bool:
    """Whether the service wrote this record as it stands: any field changed, or a record of another id, has no good mark."""
    raw = key(base)
    return bool(raw) and hmac.compare_digest(str(rec.get("mark") or "").encode("utf-8"), digest(rec, raw).encode("ascii"))


def keep(path: Path, rec: dict) -> dict:
    """Write a session's record with its mark, and give it back."""
    raw = key(path.parent, make=True)
    if raw is None:
        raise OSError("no key for the record")
    rec = dict(rec, mark=digest(rec, raw))
    write(path, rec)
    return rec


def load(path: Path):
    """A session's record, under the id of its own file, or None."""
    rec = read(path) if ID.fullmatch(path.stem) else None
    return dict(rec, id=path.stem) if rec else None


@contextmanager
def locked(root=None):
    fd = os.open(str(folder(root) / "sessions.lock"), os.O_RDWR | os.O_CREAT, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def allowed(grant_id, root=None) -> bool:
    """Whether the owner turned this on for the connection, at the Mac. A file that does not read says no."""
    path = (Path(root) if root else common.state_root()) / "sessions" / "allowed.json"
    return bool(grant_id) and (read(path) or {}).get(who(grant_id)) is True


def allow(grant_id, on: bool, root=None, end=False) -> None:
    """Settings' own switch, turned at the Mac. Nothing the service offers calls this. `end` tells the connection's sessions to end too, which
    is for one that is revoked: no chat could list or end them any more."""
    with locked(root):
        base, me = folder(root), who(grant_id)
        data = {k: True for k, v in (read(base / "allowed.json") or {}).items() if v is True and k != me}
        if on:
            data[me] = True
        write(base / "allowed.json", data)
        for p in base.glob("*.json") if end else ():
            rec = load(p)
            if rec and rec.get("grant") == me:
                tell_end(rec, root)


def cannot(kind: str, classes) -> str:
    """Why Settings cannot turn it on for a connection, or ""."""
    if kind == "reader" or "write" not in classes:
        return "This connection only reads, so it cannot start a session."
    return "" if claude() else "Claude Code is not on this Mac."


def _state():
    """The service's own state.py, which knows this Mac's name; None with no service around the tools."""
    return sys.modules.get("garrick_remote_state")


# ------------------------------------------------------------------ Claude Code on this Mac

def home() -> Path:
    return Path(os.environ.get("HOME") or os.path.expanduser("~"))


def shown(path) -> str:
    """A path as an answer gives it: from the home folder, so that it does not carry the owner's account name."""
    try:
        return "~/" + Path(path).relative_to(home()).as_posix()
    except ValueError:
        return str(path)


def claude():
    """The command, from the few places it is installed in, or None. GARRICK_CLAUDE names another, as everywhere in Garrick, and then only that."""
    named = os.environ.get("GARRICK_CLAUDE")
    for p in [Path(named)] if named else [home() / ".local/bin/claude", Path("/opt/homebrew/bin/claude"), Path("/usr/local/bin/claude")]:
        if p.is_absolute() and p.is_file() and os.access(str(p), os.X_OK):
            return str(p)
    return None


def environment() -> dict:
    """All that the session and its holder get, named one by one. Nothing else of the service's environment, a token or a path of its store, reaches them."""
    env = {"HOME": str(home()), "PATH": "%s/.local/bin:%s" % (home(), PATH), "SHELL": "/bin/zsh", "LANG": "en_US.UTF-8", "TERM": "xterm-256color"}
    for k in ("USER", "LOGNAME", "TMPDIR"):
        if os.environ.get(k):
            env[k] = os.environ[k]
    return env


def asking(exe):
    """The name this Claude Code gives the permission mode that asks, from its own help, or None when it cannot start with Remote Control."""
    try:
        text = subprocess.run([exe, "--help"], capture_output=True, text=True, timeout=30, stdin=subprocess.DEVNULL, env=environment()).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    modes = re.search(r"--permission-mode <mode>(.*?)(?=\n\s*-)", text, re.S)
    if "--remote-control" not in text or not modes:
        return None
    return next((m for m in MODES if '"%s"' % m in modes.group(1)), None)


def command(exe, mode, name) -> list:
    """The one command, as a list. The name was checked by `safe`. Nothing follows it: a sentence there would be a message the owner never sent."""
    return [exe, "--permission-mode", mode, "--remote-control", name]


def named(zone, project, thread) -> str:
    return ", ".join(x for x in (zone, thread or project) if x)


def quoted(name) -> str:
    """A name inside a sentence, in quotes that the name itself cannot close: one that reads as a sentence is still a name."""
    return "\u201c%s\u201d" % re.sub("[\u201c\u201d\u201e\u201f\u00ab\u00bb\uff02\u275d\u275e\u301d\u301e\u301f]", "'", str(name))


def first_words(plan) -> str:
    """What the owner can say first."""
    if plan["thread"]:
        return "Open %s in %s" % (quoted(plan["thread"]), quoted(plan["project"]))
    return "Open %s" % quoted(plan["project"]) if plan["project"] else "Where do I stand?"


def accepted(where: Path, control=True) -> str:
    """"" when Claude Code's own file says that this folder, or one above it, is trusted and that Remote Control was accepted (when `control`); else the refusal's
    words. The two answers are all that is read from it. A file that does not read says no."""
    data = read(home() / ".claude.json") or {}
    projects = data.get("projects") if isinstance(data.get("projects"), dict) else {}
    trusted = any(isinstance(projects.get(str(p)), dict) and projects[str(p)].get("hasTrustDialogAccepted") is True for p in [where] + list(where.parents))
    if not trusted:
        return TRUST_SAY % shown(where)
    return "" if not control or data.get("remoteDialogSeen") is True else CONTROL_SAY % shown(where)


def claude_record(pid, since) -> dict:
    """The file Claude Code keeps for the process of a session, or {} when there is none of its own. A file from before `since`, left by a
    process that had this id earlier, is not."""
    data = read(home() / ".claude" / "sessions" / ("%d.json" % pid)) if isinstance(pid, int) and pid > 1 else None
    opened = (data or {}).get("startedAt")
    if not isinstance(opened, (int, float)) or opened / 1000 < float(since or 0) - 2:
        return {}
    return data


def conversation(rec) -> str:
    """The id of the conversation that the process of a session is in now, as Claude Code keeps it, or "" when that cannot be told. Only the
    process of a record the service wrote, still the one that started at the record's time, is asked for: never a folder or a time alone."""
    if not rec.get("began") or not marked(rec, folder()) or began(rec.get("pid")) != rec["began"]:
        return ""
    got = claude_record(rec.get("pid"), rec.get("created"))
    sid = got.get("sessionId")
    return sid if got.get("pid") == rec["pid"] and isinstance(sid, str) and CONVERSATION.fullmatch(sid) else ""


def bridge(pid, since) -> str:
    """The id Remote Control gave the session of this process, from the file Claude Code keeps for it, or "" while it is not on. A file from before
    `since`, left by a process that had this id earlier, is not its own."""
    got = claude_record(pid, since).get("bridgeSessionId")
    return got if isinstance(got, str) and BRIDGE.fullmatch(got) else ""


# ------------------------------------------------------------------ what a call names

def safe(name) -> bool:
    return isinstance(name, str) and 0 < len(name) <= MOST_NAME and name == name.strip() and not name.startswith(("-", ".", "_")) \
        and not UNSAFE.search(name) and name.isprintable()


def instructions(name) -> bool:
    """Whether a note of this name is one Claude Code loads as instructions, on a disk that takes CLAUDE.md, Claude.md and claude.local.md for the same."""
    return unicodedata.normalize("NFKC", str(name or "")).casefold().split(".")[0].strip() in ("claude", "agents")


def mac_name(ws) -> str:
    try:
        named = str(_state()._machine(Path(ws)).read().get("name") or "")
    except Exception:
        named = ""
    return named or platform.node().split(".")[0] or "this Mac"


DRIVERS = ("app", "garrick")         # who a session is worked with by: the owner in the Claude app, or this chat through Garrick (turns.py, #1018)
ENGINE_SAY = "A session is one of claude or of codex. Nothing was started."
CODEX_HERE_SAY = "A Codex session gets its work from this chat only, not in the Claude app: call this again with driven_by garrick. Nothing was started."
DRIVER_SAY = "A session is driven by app or by garrick. Nothing was started."


def turns():
    """The tools of a session that Garrick drives. Loaded when asked for, by a tool of this file only."""
    from . import turns as mod
    return mod


def records():
    """The records of the sessions that Garrick drives (turn_record.py), also where this file was loaded by its path, as the service's list of tools does."""
    try:
        from . import turn_record as mod
        return mod
    except ImportError:
        pass
    mod = sys.modules.get("turn_record")
    if mod is None:
        import importlib.util
        spec = importlib.util.spec_from_file_location("turn_record", str(Path(__file__).resolve().parent / "turn_record.py"))
        mod = importlib.util.module_from_spec(spec)
        sys.modules["turn_record"] = mod
        try:
            spec.loader.exec_module(mod)
        except BaseException:
            sys.modules.pop("turn_record", None)
            raise
    return mod


def plan_of(s, zone, project, thread, driven_by="app", engine=None):
    """({zone, project, thread, name, folder, mac, digest}, None) for what a call names, or (None, the refusal). In this order: the switch, the
    Mac's role, the characters of the names, the zone and the reach, the place, Claude Code's own two yeses (one, for a session that Garrick drives)."""
    if driven_by not in DRIVERS:
        return None, common.refusal("bad_name", DRIVER_SAY)
    if engine not in (None, "", "claude", "codex"):
        return None, common.refusal("bad_name", ENGINE_SAY)
    garrick, codex = driven_by == "garrick", engine == "codex"
    if codex and not garrick:
        return None, common.refusal("bad_name", CODEX_HERE_SAY)
    if not (turns().allowed(s.grant_id, None, "codex" if codex else None) if garrick else allowed(s.grant_id)):
        return None, common.refusal("sessions_off", turns().off_say("codex" if codex else None) if garrick else OFF_SAY)
    roaming = common.host_refusal(s.workspace)
    if roaming:
        return None, common.refusal("not_this_mac", roaming)
    for name in (zone, project, thread):
        if name not in (None, "") and not safe(name):
            return None, common.refusal("bad_name", NAME_SAY)
    if instructions(project) or instructions(thread):
        return None, common.refusal("bad_name", INSTRUCTIONS_SAY)
    if thread and not project:
        return None, common.refusal("bad_name", "A thread needs its project. Nothing was started.")
    w = writes.Writes(s)
    real = w.zone_named(zone or "")
    if real not in s.names():
        return None, common.reach_refusal(s, zone or "")
    if common.elsewhere(s, real):
        return None, common.change_zone_refusal()
    if not w.may_write(real) or not s.zone_allowed(real):
        return None, common.write_reach_refusal()
    where = Path(s.workspace).resolve() / "Zones" / real
    if where.is_symlink() or not where.is_dir():
        return None, common.said("The folder of that zone cannot be used. Nothing was started.")
    found = [real, None, None]
    if project:
        z, full, bad = reads.Reads(s).find_place("/".join(x for x in (real, project, thread) if x))
        if bad or z != real:
            return None, bad or common.said(common.NOT_THERE)
        found = (full.split("/") + [None, None])[:3]
    if not all(safe(x) for x in found if x):                      # the folder's own spelling, which is what is passed on
        return None, common.refusal("bad_name", NAME_SAY)
    if instructions(found[1]) or instructions(found[2]):
        return None, common.refusal("bad_name", INSTRUCTIONS_SAY)
    bad = "" if codex else accepted(where, not garrick)           # Claude Code's own yes: Codex works by this start's limits, whatever it trusts
    if bad:
        return None, common.refusal("needs_the_mac", bad)
    plan = {"zone": found[0], "project": found[1], "thread": found[2], "name": named(*found),
            "folder": str(where), "mac": mac_name(s.workspace)}
    if garrick:
        plan["driven_by"] = driven_by
    if codex:
        plan["engine"] = "codex"
    st = os.stat(str(where))
    plan["digest"] = hashlib.sha256(json.dumps([plan, s.grant_id, s.reach_id() if hasattr(s, "reach_id") else "", st.st_dev, st.st_ino],
                                               sort_keys=True).encode("utf-8")).hexdigest()
    return plan, None


def token(rec) -> str:
    return hashlib.sha256(("%s:%s:%s" % (rec["id"], rec["digest"], rec["grant"])).encode("utf-8")).hexdigest()[:20]


# ------------------------------------------------------------------ the sessions that run

def alive(op, root=None) -> bool:
    """Whether the holder of a session lives: it has `<id>.run` locked, and the lock goes with the process."""
    try:
        fd = os.open(str((Path(root) if root else common.state_root()) / "sessions" / (op + ".run")), os.O_RDWR)
    except OSError:
        return False
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return False
    except OSError as e:
        return e.errno in (errno.EWOULDBLOCK, errno.EACCES)
    finally:
        os.close(fd)


def by_the_kernel(pid):
    """What `began` says, asked of macOS itself (libproc's proc_pidinfo, PROC_PIDTBSDINFO), for when `ps` does not run. None anywhere else."""
    if sys.platform != "darwin":
        return None
    try:
        lib = ctypes.CDLL("/usr/lib/libproc.dylib", use_errno=True)
        lib.proc_pidinfo.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_uint64, ctypes.c_void_p, ctypes.c_int]
        buf = ctypes.create_string_buffer(136)                     # struct proc_bsdinfo: the status at 4, the pid at 12, the second it started at 120
        got = lib.proc_pidinfo(pid, 3, 0, buf, 136)
    except (OSError, AttributeError, ValueError):
        return None
    if got != 136:
        return "" if ctypes.get_errno() == errno.ESRCH else None
    status, mine, when = struct.unpack_from("I", buf, 4)[0], struct.unpack_from("I", buf, 12)[0], struct.unpack_from("Q", buf, 120)[0]
    if mine != pid or not when:
        return None
    t = time.gmtime(when)
    return "" if status == 5 else "%s %s %d %02d:%02d:%02d %d" % ("Mon Tue Wed Thu Fri Sat Sun".split()[t.tm_wday],
        "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()[t.tm_mon - 1], t.tm_mday, t.tm_hour, t.tm_min, t.tm_sec, t.tm_year)


def began(pid):
    """When a process started, to the second and in UTC, as `ps` says it, or macOS itself when `ps` does not run. "" when there is no such process of the
    owner's, None when that cannot be told."""
    if not isinstance(pid, int) or isinstance(pid, bool) or not 1 < pid < 2 ** 31:
        return ""
    try:
        os.kill(pid, 0)
    except OSError:                                                # nobody has the id, or a process of somebody else
        return ""
    try:
        got = subprocess.run(["/bin/ps", "-o", "stat=,lstart=", "-p", str(pid)], capture_output=True, text=True, timeout=10, stdin=subprocess.DEVNULL,
                             env={"TZ": "UTC", "LC_ALL": "C"})
    except (OSError, subprocess.SubprocessError):
        return by_the_kernel(pid)
    stat, _, when = got.stdout.strip().partition(" ")
    if stat.startswith("Z"):
        return ""
    return " ".join(when.split()) or by_the_kernel(pid)            # `ps` said nothing of a process that was there a moment ago


def left(rec, root=None):
    """Whether a session whose holder is gone still runs: the process of its record, with the start time of its record. None when it cannot be told. A
    record that the service did not write says nothing of any process."""
    if not rec.get("pid") or not rec.get("began") or not marked(rec, folder(root)):
        return False
    now = began(rec["pid"])
    return None if now is None else now == rec["began"]


def there(rec, root=None) -> bool:
    """Whether a session still runs, held or not. What cannot be told counts as running: it is never forgotten for that."""
    return alive(rec["id"], root) or left(rec, root) is not False


def untold(rec, root=None) -> bool:
    """Whether the holder of a session is gone and nothing can say if its process still runs."""
    return not alive(rec["id"], root) and left(rec, root) is None


def live(grant, root) -> bool:
    """Whether the connection of a record is still there: the service's own list has it and it is not revoked. A list that does not read has none, as for
    the service."""
    grants = (read(Path(root).parent / GRANTS) or {}).get("grants")
    return isinstance(grants, dict) and any(who(g) == grant and isinstance(v, dict) and not v.get("revoked") for g, v in grants.items())


def tell_end(rec, root=None) -> None:
    """Tell a session to end. Its holder does it; one with no holder is asked here, and stopped when it does not go. Only a process of a record that the
    service wrote, and that started when the record says, is signalled (`left`)."""
    path = folder(root) / (rec["id"] + ".end")
    asked = path.stat().st_mtime if path.exists() else 0
    if not asked:
        path.touch()
    if alive(rec["id"], root) or left(rec, root) is not True:
        return
    try:
        if asked and time.time() - asked > STOPPING:
            os.killpg(rec["pid"], signal.SIGKILL)              # it led a group of its own from its start
        else:
            os.kill(rec["pid"], signal.SIGTERM)
    except OSError:
        pass


def finish(recs, root=None) -> list:
    """Tell these sessions to end, wait a little, and give back the ones that are not gone yet. One that nothing can identify is not waited for."""
    until = time.time() + ENDING
    while True:
        for rec in recs:
            tell_end(rec, root)
        recs = [r for r in recs if there(r, root)]
        if time.time() > until or all(untold(r, root) for r in recs):
            return recs
        time.sleep(0.3)


def open_of(grant_id, root) -> list:
    """The records of a connection's sessions that run, for Settings. Reads; writes nothing."""
    recs = [load(p) for p in sorted((Path(root) / "sessions").glob("*.json"))]
    return [r for r in recs if r and r.get("grant") == who(grant_id) and r.get("state") != "preview" and there(r, root)]


def unlisted(grant_id, root) -> tuple:
    """The tools a connection's list leaves out while its switches are off: those of a session in the Claude app, and those of one that Garrick drives. The
    preview and the start stay while either is on; the list, the end and the state stay for one with a session open, or nothing in the chat could end it.
    What cannot be read leaves out all of them."""
    try:
        app, work = allowed(grant_id, root), records().allowed(grant_id, root) or records().allowed(grant_id, root, "codex")
        held = [] if app and work else records().of_grant(grant_id, root)
        out = () if app or work else STARTS if held or open_of(grant_id, root) else STARTS + ENDS
        return out + (() if work else tuple(t for t in TURNS if t not in ("session_read", "session_cancel") or not held))
    except Exception:
        return STARTS + ENDS + TURNS


def forget(op, root=None) -> None:
    for end in (".json", ".run", ".end", ".untold"):
        try:
            (folder(root) / (op + end)).unlink()
        except OSError:
            pass


def counts(rec, root=None) -> bool:
    """Whether a session nobody holds still counts. One whose process can be told does; one that nothing can tell of does for UNTOLD seconds from the first
    look that could not, and no more."""
    path, told = folder(root) / (rec["id"] + ".untold"), left(rec, root)
    if told is not None:
        if path.exists():
            path.unlink()
        return told
    if not path.exists():
        path.touch(0o600)
    return 0 <= time.time() - path.stat().st_mtime <= UNTOLD


def running(root=None) -> list:
    """The records of the sessions that live, oldest first. What is left of one that ended by itself, and of a preview an hour old, is removed. A session
    whose holder died is told to end when it is no session to use: its connection is gone, it was told to end, or it never came on."""
    out, base = [], folder(root)
    for p in sorted(base.glob("*.json")):
        rec = load(p)
        if rec is None:
            continue
        if rec.get("state") == "preview":
            if not 0 <= time.time() - float(rec.get("created") or 0) <= PREVIEW_KEEP:
                forget(p.stem, root)
        elif alive(p.stem, root):
            out.append(rec)
        elif counts(rec, root):                                    # its holder died: it counts, and is ended when it is no session to use
            out.append(rec)
            if rec.get("state") != "on" or (base / (p.stem + ".end")).exists() or not live(rec.get("grant"), base):
                tell_end(rec, root)
        elif rec.get("state") != "starting" or time.time() - float(rec.get("created") or 0) > PREVIEW_KEEP:      # one that is just being started has no holder yet
            forget(p.stem, root)
    return sorted(out, key=lambda r: float(r.get("created") or 0))


def due(root=None) -> list:
    """The sessions that nobody holds and that are told to end, after a look that told them."""
    base = folder(root)
    return [r for r in running(root) if not alive(r["id"], root) and (base / (r["id"] + ".end")).exists()]


def sweep(root=None) -> None:
    """End what is left of the sessions whose holder died and whose connection is gone: at the service's start, and when Settings opens. It waits for them,
    so it runs beside what asked for it. The copies of zones that are older than a week go too: with the switch off no tool would take them away."""
    if root:
        try:
            records().beside("turn_copy").tidy(root)
        except Exception:                                           # the sessions below are ended all the same
            pass
    if root and not (Path(root) / "sessions").is_dir():
        return
    recs = due(root)
    left_over = {r["id"] for r in finish(recs, root)} if recs else set()
    for rec in recs:
        if rec["id"] not in left_over:
            forget(rec["id"], root)


def sweep_beside(root) -> bool:
    """The same from Settings, in a process of its own and only when there is something to end. It says whether it started one."""
    if not (Path(root) / "sessions").is_dir() or not due(root):
        return False
    subprocess.Popen([PYTHON if os.access(PYTHON, os.X_OK) else sys.executable, str(Path(__file__).resolve()), "sweep", str(root)], stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=dict(environment(), PYTHONDONTWRITEBYTECODE="1"), cwd="/", start_new_session=True)
    return True


def answer(rec) -> dict:
    link = bridge(rec.get("pid"), rec.get("created"))
    out = {"session": rec["id"], "name": rec["name"], "zone": rec["zone"], "started": time.strftime("%Y-%m-%d %H:%M", time.localtime(rec["created"]))}
    return dict(out, link=LINK + link) if link else out


def mine(s, rec) -> bool:
    return rec.get("grant") == who(s.grant_id) and writes.Writes(s).may_write(rec.get("zone"))


# ------------------------------------------------------------------ the four tools

def preview(s, zone, project=None, thread=None, driven_by="app", engine=None) -> dict:
    plan, bad = plan_of(s, zone, project, thread, driven_by, engine)
    if bad:
        return bad
    garrick = driven_by == "garrick"
    if garrick:
        bad = turns().can_open(s, plan)
        if bad:
            return bad
    elif not asking_here():
        return common.refusal("no_claude", NO_CLAUDE_SAY)
    with locked():
        if len(running()) + len(turns().running()) >= MOST:
            return common.refusal("too_many", FULL_SAY)
        grant = who(s.grant_id)
        for p in folder().glob("*.json"):                          # one preview for a connection: a new one ends the one before
            old = read(p) if ID.fullmatch(p.stem) else None
            if old and old.get("state") == "preview" and old.get("grant") == grant:
                forget(p.stem)
        rec = {"id": secrets.token_hex(8), "state": "preview", "grant": grant, "digest": plan["digest"], "created": time.time()}
        write(folder() / (rec["id"] + ".json"), rec)
    where = shown(plan["folder"])
    if garrick:
        return {"state": "preview", "zone": plan["zone"], "folder": where, "mac": plan["mac"], "name": plan["name"], "driven_by": driven_by, **turns().whose(plan),
                "confirmation": token(rec), "say": turns().preview_say(s, plan)}
    return {"state": "preview", "zone": plan["zone"], "folder": where, "mac": plan["mac"], "name": plan["name"], "confirmation": token(rec),
            "say": "This would start a Claude Code session named %s, in %s, on %s. It waits in the Claude app, and no thread is read until the owner writes to it. "
                   "It can then run commands, also outside its zone, and what the owner's Claude Code settings allow runs without asking. Garrick cannot "
                   "check that the owner answered this preview. Nothing is started yet." % (quoted(plan["name"]), where, plan["mac"])}


def asking_here():
    exe = claude()
    return asking(exe) if exe else None


def start(s, zone, project=None, thread=None, confirmation=None, driven_by="app", engine=None) -> dict:
    plan, bad = plan_of(s, zone, project, thread, driven_by, engine)
    if bad:
        return bad
    if confirmation in (None, ""):
        return common.refusal("needs_confirmation", NEEDS_YES)
    garrick, exe = driven_by == "garrick", claude()
    if garrick:
        bad = turns().can_open(s, plan)
        if bad:
            return bad
    mode = None if garrick else asking(exe) if exe else None
    if not (mode or garrick):
        return common.refusal("no_claude", NO_CLAUDE_SAY)
    grant, op = who(s.grant_id), secrets.token_hex(8)
    with locked():
        open_now = running()
        good = None
        for p in folder().glob("*.json"):
            rec = read(p) if ID.fullmatch(p.stem) else None
            if rec and rec.get("state") == "preview" and rec.get("grant") == grant and rec.get("digest") == plan["digest"] \
                    and hmac.compare_digest(str(confirmation).encode("utf-8"), token(rec).encode("utf-8")):
                good = rec
        if good is None:
            return common.refusal("not_confirmed", NOT_THIS)
        if len(open_now) + len(turns().running()) >= MOST:
            return common.refusal("too_many", FULL_SAY)
        if not garrick and not allowed(s.grant_id):                # asked again here: Settings turns it off under the same lock
            return common.refusal("sessions_off", OFF_SAY)
        roaming = common.host_refusal(s.workspace)
        if roaming:
            return common.refusal("not_this_mac", roaming)
        forget(good["id"])                                         # once: it is spent before anything starts
        if garrick:
            return turns().open_one(s, plan)
        rec = {"id": op, "state": "starting", "grant": grant, "zone": plan["zone"], "project": plan["project"], "thread": plan["thread"],
               "name": plan["name"], "created": time.time()}
        try:
            rec = keep(folder() / (op + ".json"), rec)
        except OSError:
            return common.refusal("not_started", FAILED_SAY % shown(plan["folder"]))
        os.close(os.open(str(folder() / (op + ".run")), os.O_RDWR | os.O_CREAT, 0o600))
        try:                                                       # it answers once its holder has the lock, so the next start counts this one
            subprocess.run([PYTHON if os.access(PYTHON, os.X_OK) else sys.executable, str(Path(__file__).resolve()), "hold", str(folder()), op, exe, mode],
                           stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=environment(), cwd=plan["folder"],
                           start_new_session=True, timeout=30, check=True)
        except (OSError, subprocess.SubprocessError):
            (folder() / (op + ".end")).touch()
            return common.refusal("not_started", FAILED_SAY % shown(plan["folder"]))
    end = time.time() + READY + STOPPING + 5
    while time.time() < end:
        rec = load(folder() / (op + ".json")) or rec
        if rec.get("state") == "on":
            return dict(answer(rec), state="started", first=first_words(plan),
                        say="The session %s is open and has read no thread. Find it in the Claude app, under Code, and say first: %s." % (quoted(rec["name"]), first_words(plan)))
        if rec.get("state") in ("prompt", "failed") or not alive(op):
            break
        time.sleep(0.2)
    else:
        (folder() / (op + ".end")).touch()
    words = {"trust": TRUST_SAY, "control": CONTROL_SAY, "prompt": PROMPT_SAY}.get(rec.get("why"), FAILED_SAY)
    return common.refusal("needs_the_mac" if rec.get("why") else "not_started", words % shown(plan["folder"]))


def listing(s) -> dict:
    """The sessions of this connection in the zones its chat reaches. It works with the switch off too: what is open can still be seen and ended."""
    rows = [answer(r) for r in running() if r.get("state") == "on" and mine(s, r)] + [turns().row(r) for r in turns().running() if turns().mine(s, r)]
    return {"sessions": rows, "say": "%d session%s open." % (len(rows), " is" if len(rows) == 1 else "s are") if rows else "No session started from here is open."}


def end(s, session) -> dict:
    driven = turns().find(s, session)
    if driven is not None:
        done = turns().finish(driven)
        return {"state": "ended" if done else "ending", "session": session, "name": driven["name"], "say": ENDED_SAY if done else ENDING_SAY}
    rec = next((r for r in running() if r["id"] == session and mine(s, r)), None) if isinstance(session, str) and ID.fullmatch(session) else None
    if rec is None:
        return common.refusal("no_session", NO_SESSION)
    if finish([rec]):
        if untold(rec):
            forget(session)
            return {"state": "not_known", "session": session, "name": rec["name"], "say": UNTOLD_SAY}
        return {"state": "ending", "session": session, "name": rec["name"], "say": ENDING_SAY}
    forget(session)
    return {"state": "ended", "session": session, "name": rec["name"], "say": ENDED_SAY}


# ------------------------------------------------------------------ the holder: a process of its own

ASKS = (("trust", re.compile(r"trustthisfolder|doyoutrust|safetycheck", re.I)),
        ("control", re.compile(r"enableremotecontrol\?|remotecontrol.{0,200}entertoconfirm", re.I | re.S)),
        ("prompt", re.compile(r"entertoconfirm|\(y/n\)", re.I)))
DRAWN = re.compile(r"\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b\[[0-9;?<>=]*[a-zA-Z]|\s")


def asks(screen: bytes) -> str:
    """Which question of Claude Code's is on what it drew, or "". The words are told apart with the drawing taken out."""
    text = DRAWN.sub("", screen.decode("utf-8", "replace"))
    return next((why for why, mark in ASKS if mark.search(text)), "")


def hold(root: Path, op: str, exe: str, mode: str) -> int:
    """Start the session, in the folder this was started in, and hold it until it ends. The command is made here from the names in the record, which are
    checked again: no file in the folder of the records is a command. The first process answers once the lock is held; the second is nobody's child."""
    path, ending = root / (op + ".json"), root / (op + ".end")
    rec = load(path)
    if not ID.fullmatch(op) or not rec or rec.get("state") != "starting" or mode not in MODES or not marked(rec, root):
        return 2
    names = [rec.get(k) for k in ("zone", "project", "thread")]
    if not names[0] or not all(safe(x) for x in names if x) or any(instructions(x) for x in names[1:]):
        return 2
    argv = command(exe, mode, named(*names))
    told, tell = os.pipe()
    if os.fork():
        os.close(tell)
        return 0 if os.read(told, 1) == b"1" else 1
    os.close(told)
    os.setsid()
    run = os.open(str(root / (op + ".run")), os.O_RDWR | os.O_CREAT, 0o600)       # not inherited by the session: Python closes it there
    fcntl.flock(run, fcntl.LOCK_EX)
    pid, fd = pty.fork()
    if pid == 0:
        try:
            os.execve(argv[0], argv, dict(os.environ))
        finally:
            os._exit(127)
    fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", 40, 120, 0, 0))
    rec = keep(path, dict(rec, pid=pid, began=began(pid) or ""))
    os.write(tell, b"1")
    os.close(tell)
    since, looked, gone, stopped, screen = time.time(), 0.0, 0, 0.0, b""

    def stop(state="", why=""):
        nonlocal stopped, rec
        if state:
            rec = keep(path, dict(rec, state=state, why=why))
        if not stopped:
            stopped = time.time()
            os.kill(pid, signal.SIGTERM)                   # our own child, not waited for yet: its id cannot be another's

    while True:
        ready, _, _ = select.select([fd], [], [], 0.2)
        if ready:
            try:
                got = os.read(fd, 65536)
            except OSError:
                got = b""
            if not got:
                break
            if rec["state"] == "starting":                 # what it draws is kept in memory, and only until it is on
                screen = (screen + got)[-65536:]
        if rec["state"] == "starting":
            why = asks(screen)
            if why:
                stop("prompt", why)
            elif bridge(pid, rec["created"]):
                rec, screen = keep(path, dict(rec, state="on")), b""
            elif time.time() - since > READY:
                stop("failed")
        if ending.exists():
            stop()
        if time.time() - looked > LOOK:                    # twice in a row, so that one bad reading ends nothing
            looked, gone = time.time(), 0 if live(rec["grant"], root) else gone + 1
            if gone > 1:
                stop()
        if stopped and time.time() - stopped > STOPPING:
            break
    if not stopped or time.time() - stopped <= STOPPING:
        time.sleep(2)                                      # it let go of the terminal: a moment to put its own things away
    try:
        os.killpg(pid, signal.SIGKILL)                     # it leads its own group: whatever is left of it goes too
    except OSError:
        pass
    os.waitpid(pid, 0)
    return 0


if __name__ == "__main__":
    if len(sys.argv) == 6 and sys.argv[1] == "hold":
        sys.exit(hold(Path(sys.argv[2]), *sys.argv[3:]))
    if len(sys.argv) == 3 and sys.argv[1] == "sweep":
        sweep(Path(sys.argv[2]))
        sys.exit(0)
    sys.exit(2)
