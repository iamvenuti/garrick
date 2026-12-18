"""cmuxlib.py: the cmux plumbing desk and the status page share.

Run the cmux CLI, list the live agent sessions, read whether each one is
mid-turn, and place a folder in the workspace. Nothing here knows about any
project or party; the layout it assumes is Garrick's: Zones/<Zone>/<Project>,
with Wikis/ and System/ as neutral ground. Standard library only.

The status page needs one call, which never raises and never waits long:

    sessions_by_folder(workspace)  ->  {folder: "idle" | "working"}

cmux's control socket accepts only processes cmux started, unless it is in
password mode. A process outside cmux (the status page's app, a scheduled job)
then needs the password, which goes in the environment as cmux's own
CMUX_SOCKET_PASSWORD, never on a command line. It is read from that variable,
or else from a file only you can read: GARRICK_CMUX_PASSWORD_FILE, the
`socket_password_file` desk's config names, or cmux-socket.password in the
jobs folder.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

sys.dont_write_bytecode = True

AGENTS = ("claude", "codex")          # the two assistants desk opens, wraps and resumes
# cmux's named workspace colours, which `workspace-action set-color` takes by name.
COLOURS = ("Red", "Crimson", "Orange", "Amber", "Olive", "Green", "Teal", "Aqua", "Blue", "Navy", "Indigo",
           "Purple", "Magenta", "Rose", "Brown", "Charcoal")
NEUTRAL_TOPS = ("Wikis", "System")
APP_ID = "com.cmuxterm.app"
APP_BINARIES = ("/Applications/cmux.app/Contents/Resources/bin/cmux",
                "~/Applications/cmux.app/Contents/Resources/bin/cmux")
STATUS_TIMEOUT = 2                    # seconds: the page waits no longer than this
TAIL = 256 * 1024                     # the end of a transcript is enough to say idle or working
# The system records that close a Claude Code turn. A run with no terminal
# writes only stop_hook_summary; a tab writes it and then turn_duration.
CLAUDE_TURN_ENDS = ("turn_duration", "stop_hook_summary", "local_command")
SHELLS = ("bash", "csh", "dash", "fish", "ksh", "nu", "sh", "tcsh", "zsh")

PASSWORD_FILE: Optional[Path] = None  # set from desk's config; the environment wins


class CmuxError(Exception):
    """A cmux call failed, with a readable message. `code` is the error code
    cmux printed (`Error: <code>: ...`), or None when it printed none.
    `refused` is why cmux did not let this process in: "closed", "password"
    (a wrong one) or "password-file" (others can read it, so it was not used);
    None for any other failure. `last_surface`: cmux said the surface is the
    last one. Both are read from cmux's raw words, which the message may leave out."""

    def __init__(self, message, code=None, refused=None, last_surface=False):
        super().__init__(message)
        self.code = code
        self.refused = refused
        self.last_surface = last_surface


# --------------------------------------------------------------------------- where things are

def jobs_dir() -> Path:
    """The jobs extra's folder (extras/jobs/agent.py): logs, snapshots, the password file."""
    set_to = os.environ.get("GARRICK_JOBS_DIR")
    if set_to:
        return Path(set_to).expanduser()
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Logs" / "garrick-jobs"
    return Path.home() / ".local" / "state" / "garrick-jobs"


def binary() -> Optional[str]:
    """The cmux CLI, or None. GARRICK_CMUX names it; otherwise PATH, then the
    app bundle, since the status app and launchd start with a bare PATH."""
    named = os.environ.get("GARRICK_CMUX")
    if named:
        p = Path(named).expanduser()
        return str(p) if p.is_file() and os.access(str(p), os.X_OK) else None
    found = shutil.which("cmux")
    if found:
        return found
    for candidate in APP_BINARIES:
        p = Path(candidate).expanduser()
        if p.is_file() and os.access(str(p), os.X_OK):
            return str(p)
    return None


def installed() -> bool:
    return binary() is not None


def app() -> Optional[Path]:
    """The cmux.app the CLI belongs to, for bringing it forward or starting it;
    None when the CLI is not inside one."""
    exe = binary()
    if exe is None:
        return None
    for parent in Path(exe).resolve().parents:
        if parent.suffix == ".app":
            return parent
    return None


def password_file() -> Path:
    set_to = os.environ.get("GARRICK_CMUX_PASSWORD_FILE")
    if set_to:
        return Path(set_to).expanduser()
    return PASSWORD_FILE or jobs_dir() / "cmux-socket.password"


def socket_env() -> Dict[str, str]:
    """The environment for a cmux call: the password, where there is one.

    The file is refused when anyone but you can read it, since whoever reads it
    can type into every terminal cmux has open."""
    env = dict(os.environ, CMUX_QUIET="1")
    if env.get("CMUX_SOCKET_PASSWORD"):
        return env
    f = password_file()
    try:
        mode = f.stat().st_mode
    except OSError:
        return env
    if mode & 0o077:
        raise CmuxError("%s can be read by others; run chmod 600 on it" % f, refused="password-file")
    try:
        env["CMUX_SOCKET_PASSWORD"] = f.read_text(encoding="utf-8").strip()
    except OSError as e:
        raise CmuxError("could not read %s: %s" % (f, e.strerror or e))
    return env


# --------------------------------------------------------------------------- cmux

def cmux(*args, parse: bool = False, check: bool = True, timeout: float = 30, password: bool = True):
    """Run a cmux command. Parsed JSON with parse=True, else its output.
    password=False for a command that reads cmux's records on disk: it sends
    the password when there is a good one, and goes without otherwise."""
    exe = binary()
    if exe is None:
        raise CmuxError("cmux is not installed here")
    try:
        env = socket_env()
    except CmuxError:
        if password:
            raise
        env = dict(os.environ, CMUX_QUIET="1")
    try:
        p = subprocess.run([exe] + [str(a) for a in args], capture_output=True, text=True,
                           env=env, timeout=timeout, stdin=subprocess.DEVNULL)
    except OSError as e:
        raise CmuxError("cmux could not be run: %s" % (e.strerror or e))
    except subprocess.TimeoutExpired:
        raise CmuxError("cmux %s took longer than %ss" % (args[0], timeout))
    if check and p.returncode != 0:
        raw = p.stderr or p.stdout                    # read first, and the password taken out after: a short one is part of these words
        codes = [m.group(1) for m in (re.match(r"^Error:\s*([a-z][a-z0-9_]*):\s", l.strip()) for l in raw.strip().splitlines()) if m]
        said = shown(raw, env)
        why = "its words are left out here" if said is None else (said.strip().splitlines() or ["no output"])[-1]
        raise CmuxError("cmux %s failed: %s" % (args[0], why), code=codes[0] if codes else None, refused=refusal(raw, args),
                        last_surface="last surface" in raw.lower())
    if not parse:
        return p.stdout
    said = shown(p.stdout, env)
    if said is not None:
        return json_tail(said)
    try:
        return json_tail(p.stdout)
    except CmuxError:
        raise CmuxError("could not read what cmux sent")


def shown(text: str, env: Dict[str, str]) -> Optional[str]:
    """cmux's words as a message may carry them, or None when they must be left out. The password is taken out of them, should cmux ever print it. A
    short one, or a plain word, is also part of cmux's own words, and the gaps would spell it: then none of them is said."""
    secret = env.get("CMUX_SOCKET_PASSWORD") or ""
    if not secret:
        return text
    if len(secret) < 8:
        return None
    if secret not in text:
        return text
    return text.replace(secret, "[password]") if any(c.isdigit() for c in secret) else None


# cmux's own refusals, by what there is to do about them. The first is its default, processes it started itself; a password it was not given, or has
# not been set, is the same setup left to do. The second is a password it was given and did not take.
CLOSED = re.compile(r"(?i)access denied|only processes started inside cmux|\bauth_(?:required|unconfigured)\b|authentication required|no socket password is configured")
WRONG_PASSWORD = re.compile(r"(?i)\bauth_failed\b|\b(?:invalid|incorrect|wrong) password\b|authentication failed")


def refusal(raw: str, args=()) -> Optional[str]:
    """Why cmux did not let this process in, read from its own raw words where the call is made: "closed" or "password" (a wrong one); None for any
    other failure. `args` is what the call sent: cmux may say a folder's or a tab's name back, and a name is never a refusal."""
    def word(text):
        return "password" if WRONG_PASSWORD.search(text) else "closed" if CLOSED.search(text) else None
    for a in args:
        for name in [str(a)] + str(a).split("/"):
            if word(name):
                raw = raw.replace(name, " ")
    return word(raw)


def reach(timeout: float = 5) -> str:
    """Whether cmux lets this process in: "ok", CmuxError.refused's word, or "unknown" for anything else (not installed, not running, no answer). One
    ping, which changes nothing in cmux; the password, where there is one, goes as it does with every call, and no word of the answer is kept."""
    try:
        cmux("ping", timeout=timeout)
        return "ok"
    except CmuxError as e:
        return e.refused or "unknown"


def json_tail(text: str):
    """JSON from cmux's output, past any notice lines in front of it."""
    s = text.strip()
    starts = [i for i in (s.find("{"), s.find("[")) if i >= 0]
    if not starts:
        raise CmuxError("expected JSON from cmux, got: %s" % (s[:120] or "nothing"))
    try:
        return json.loads(s[min(starts):])
    except ValueError as e:
        raise CmuxError("could not read cmux's JSON: %s" % e)


def alive() -> bool:
    try:
        cmux("ping", timeout=5)
        return True
    except CmuxError:
        return False


def resume_command(agent: str, session_id: str) -> str:
    """The command that brings back one exact saved session."""
    if agent not in AGENTS:
        raise CmuxError("desk cannot resume a %s session" % agent)
    if not session_id:
        raise CmuxError("a session id is needed to resume")
    return shlex.join([agent, "--resume", session_id] if agent == "claude" else [agent, "resume", session_id])


# --------------------------------------------------------------------------- sessions

def pid_alive(pid) -> Optional[bool]:
    """True, False, or None when there is no pid to check."""
    if not pid:
        return None
    try:
        os.kill(int(pid), 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except (ValueError, TypeError, OverflowError):
        return None


def pid_recycled(s: dict) -> bool:
    """A session's pid now belongs to another program. Pids come round again
    after a restart, so a long-gone session can still answer os.kill; cmux
    keeps the arguments it launched and the ones it reads at that pid now."""
    stored, launched = s.get("stored_pid_arguments"), s.get("launch_arguments")
    if not stored or not launched:
        return False
    return Path(str(stored[0])).name != Path(str(launched[0])).name


def records(timeout: float = 30) -> List[dict]:
    """Every session cmux has a record of, live or not. Read from disk, so it
    works without the socket."""
    data = cmux("sessions", "list", "--json", "--all", parse=True, timeout=timeout, password=False)
    found = data.get("sessions", []) if isinstance(data, dict) else []
    return [s for s in found if isinstance(s, dict)]


def roster(running_only: bool = True, titles: Optional[dict] = None, timeout: float = 30) -> List[dict]:
    """The agent sessions cmux knows about, each with its tab and workspace name
    when the socket answers (titles={} skips asking)."""
    out = []
    for s in records(timeout):
        # cmux can report a session as running after its process has gone; ask the kernel.
        live = pid_alive(s.get("pid"))
        if live is None:
            live = s.get("agent_lifecycle") == "running"
        if live and pid_recycled(s):
            live = False
        if running_only and not live:
            continue
        out.append({
            "agent": s.get("agent"),
            "session_id": s.get("session_id"),
            "workspace": s.get("workspace_id"),
            "surface": s.get("surface_id"),
            "cwd": s.get("cwd") or s.get("launch_working_directory"),
            "transcript": s.get("transcript_path"),
            "restorable": s.get("is_restorable"),
            "pid": s.get("pid"),
            "alive": bool(live),
        })
    if titles is None:
        titles = surface_titles()
    for r in out:
        meta = titles.get(r.get("surface") or "", {})
        r["tab"] = meta.get("tab", "")
        r["workspace_name"] = meta.get("workspace", "")
    return out


def surface_titles() -> Dict[str, dict]:
    """{surface id: {"tab", "workspace"}} for every open tab; empty when the socket is down."""
    out: Dict[str, dict] = {}
    try:
        windows = cmux("list-windows", "--json", parse=True)
    except CmuxError:
        return out
    if isinstance(windows, dict):
        windows = windows.get("windows", [])
    for win in windows or []:
        args = ["workspace", "list", "--json", "--id-format", "both"]
        if isinstance(win, dict) and win.get("id"):
            args += ["--window", win["id"]]
        try:
            spaces = cmux(*args, parse=True).get("workspaces", [])
        except (CmuxError, AttributeError):
            continue
        for ws in spaces:
            name = ws.get("custom_title") or ws.get("title") or ""
            try:
                surfaces = cmux("list-pane-surfaces", "--workspace", ws["id"], "--json", "--id-format", "both",
                                parse=True).get("surfaces", [])
            except (CmuxError, KeyError, AttributeError):
                continue
            for sf in surfaces:
                if sf.get("id"):
                    out[sf["id"]] = {"tab": sf.get("title") or "", "workspace": name}
    return out


def turn_state(path, agent: Optional[str] = None, tail: Optional[int] = None) -> Tuple[str, int]:
    """(idle | working | ?, turns started) from a Claude Code or Codex transcript.

    Claude Code closes a turn with a system record: turn_duration, or
    stop_hook_summary alone in a run with no terminal, or local_command for a
    slash command. A reply after that record, with no prompt typed, is a turn
    the session began itself, on a task's notice or a stop hook that sent it
    back to work. Codex records event_msg task_started,
    then task_complete or turn_aborted for the same turn id; its commentary,
    tool output and final message do not end a turn. With no agent given it is
    told from the records. A transcript that is missing, or whose records are
    not recognised, reads ?, never idle. `tail` reads only that many bytes from
    the end: enough for the state, but the count is then of those bytes only.
    """
    if agent is not None and agent not in AGENTS:
        return "?", 0
    state, turns, recognised = "?", 0, False
    active = set()
    try:
        with open(path, "rb") as f:
            if tail:
                f.seek(0, 2)
                size = f.tell()
                f.seek(max(0, size - tail))
                if size > tail:
                    f.readline()                 # the first line is cut
            for raw in f:
                try:
                    d = json.loads(raw)
                except ValueError:
                    continue
                if not isinstance(d, dict):
                    continue
                kind = d.get("type")
                if agent is None:
                    if kind in ("session_meta", "event_msg", "response_item"):
                        agent = "codex"
                    elif kind in ("user", "assistant", "system"):
                        agent = "claude"
                if agent == "codex":
                    payload = d.get("payload")
                    if not isinstance(payload, dict):
                        continue
                    if kind == "session_meta":
                        recognised = True
                        if state == "?":
                            state = "idle"
                    elif kind == "event_msg":
                        event, turn = payload.get("type"), payload.get("turn_id") or "current"
                        if event == "task_started":
                            recognised = True
                            turns += 1
                            active.add(turn)
                            state = "working"
                        elif event in ("task_complete", "turn_aborted"):
                            recognised = True
                            active.discard(turn)
                            state = "working" if active else "idle"
                elif agent == "claude":
                    if kind == "user" and not d.get("isMeta"):
                        content = (d.get("message") or {}).get("content")
                        text = content if isinstance(content, str) else " ".join(
                            x.get("text", "") for x in content or [] if isinstance(x, dict))
                        recognised = True
                        turns += 1
                        state = "idle" if "[Request interrupted" in text else "working"
                    elif kind == "system" and d.get("subtype") in CLAUDE_TURN_ENDS:
                        recognised = True
                        state = "idle"
                    elif kind == "assistant" and state == "idle" \
                            and (d.get("message") or {}).get("model") != "<synthetic>":
                        state = "working"
    except (OSError, TypeError, ValueError):
        return "?", 0
    return (state if recognised else "?"), turns


# Claude Code's own record of each running session, one file per process.
CLAUDE_SESSIONS = Path.home() / ".claude" / "sessions"


def session_state(s: dict, tail: Optional[int] = None) -> str:
    """idle | working | empty | ?, for a session in the roster.

    From its transcript, as turn_state reads it. Claude Code writes the
    transcript only once the first prompt arrives, so a tab just launched,
    or cleared with /clear, has none. Such a session reads `empty` (no turn
    yet: nothing to wrap, nothing mid-turn) when Claude Code's own record of
    that process names the same session as idle and no transcript file is
    there at all. A transcript that is there but unreadable, or a record
    that says anything else, stays ?."""
    path = s.get("transcript")
    state = turn_state(path, s.get("agent"), tail=tail)[0] if path else "?"
    if state != "?" or s.get("agent") != "claude" or not s.get("pid") or not s.get("session_id"):
        return state
    if path and os.path.lexists(path):
        return state
    try:
        record = json.loads((CLAUDE_SESSIONS / ("%s.json" % int(s["pid"]))).read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return state
    if isinstance(record, dict) and record.get("sessionId") == s["session_id"] and record.get("status") == "idle":
        return "empty"
    return state


# ------------------------------------------------------------------ handing a prompt to a tab (#740)
#
# A prompt goes into a tab as one paste, then one submit key. `cmux send` is not used for it: its key path reads a
# literal backslash and `n` as a newline key, so one prompt could become several. The two calls below are the only
# place that names cmux's paste and submit; a different verb is a change to these lines and nothing else.

PASTE_METHOD = "terminal.paste"                   # cmux 0.65.2's paste, through `cmux rpc`: the text travels as JSON, never as keys
INPUT_METHOD = "surface.input_state"              # its live view of the prompt: draft, dialog, and what the assistant is doing
# cmux 0.65.2 refuses a request over 4 KiB whose `params` come before its `method` (cmux issue 21222, fixed upstream in
# a later release). The installed cmux cannot be fixed from here, so a prompt that would make such a request is refused.
REQUEST_LIMIT = 4096
ENVELOPE = 96                                     # the bytes a request holds besides the text: its id, version and field names
# What cmux says when it refused a call before it did anything. Any other failure (a timeout, a lost connection, a
# message in no known shape) may have come after the paste, so it is reported as not confirmed and never retried.
NOT_DONE_CODES = frozenset({"invalid_params", "invalid_request", "method_not_found", "unknown_method", "not_found",
                            "unauthorized", "forbidden", "invalid_state"})
ACCEPT_WAIT_S = 20                                # how long a submitted prompt is looked for in the transcript
ACCEPT_POLL_S = 1


def selectors(s: dict) -> dict:
    """The ids that name a tab for cmux: its surface and, when the roster has it, its workspace."""
    out = {"surface_id": s["surface"]}
    if s.get("workspace"):
        out["workspace_id"] = s["workspace"]
    return out


def paste_request(s: dict, text: str) -> Tuple[str, dict, int]:
    """(method, params, bytes): the paste call for `text` as `cmux rpc` sends it, and its encoded size in UTF-8.
    `submit_key` "return" has cmux pick the submit key that suits the assistant in the tab (multi-line Claude Code
    prompts take another one than Enter), so the paste and the submit are one call."""
    params = dict(selectors(s), text=text, submit_key="return")
    body = json.dumps({"method": PASTE_METHOD, "params": params}, ensure_ascii=False, separators=(",", ":"))
    return PASTE_METHOD, params, worst_case_bytes(body) + ENVELOPE


def worst_case_bytes(body: str) -> int:
    """The size of the compact JSON `body` under the most spacious encoder cmux might use, never a guess at a lower one:
    a `/` may be written `\\/` (2 bytes); a character outside ASCII may be written as `\\uXXXX`, 6 bytes for each
    UTF-16 unit (12 for a character outside the BMP); and a tab, a newline or any other control character may be
    written as `\\u0009`, `\\u000a` and so on, 6 bytes, though `body` writes them as `\\t` or `\\n` (2 bytes). A
    quote and a backslash count as written, 2 bytes."""
    size = 0
    for m in _JSON_PIECE.finditer(body):
        piece = m.group(0)
        if len(piece) == 2 and piece[0] == "\\":
            size += 6 if piece[1] in "tnrbf" else 2
        else:
            c = piece
            size += (2 if c == "/" else 6 if c < " " or c == "\x7f" else 1 if ord(c) < 128
                     else 6 if ord(c) < 0x10000 else 12)
    return size


_JSON_PIECE = re.compile(r"\\.|.", re.S)           # an escape (a backslash and the character after it), or one character


def paste(s: dict, text: str) -> dict:
    """Paste `text` into the tab and submit it, in one call, and give cmux's answer: `submitted` is true when the
    submit key was sent. When it is not, the text is already at the prompt, and the call is never made again."""
    method, params, _ = paste_request(s, text)
    answer = cmux("rpc", method, json.dumps(params, ensure_ascii=False), parse=True)
    return answer if isinstance(answer, dict) else {}


def live_input(s: dict) -> str:
    """clear | draft | question | busy | ?: what cmux says about the tab's prompt right now. Anything it cannot say
    is `?`: unlike cmux's own CLI, which writes on, this fails closed."""
    try:
        a = cmux("rpc", INPUT_METHOD, json.dumps(selectors(s)), parse=True)
    except CmuxError:
        return "?"
    if not isinstance(a, dict):
        return "?"
    state, life = a.get("state"), a.get("lifecycle")
    if state not in ("empty", "draft", "dialog", "unknown") or life not in ("unknown", "running", "idle", "needsInput"):
        return "?"
    if state == "dialog" or life == "needsInput" or a.get("waiting_on_human"):
        return "question"
    if state == "draft":
        return "draft"
    if life == "running":
        return "busy"
    if a.get("blocks_typing") or state == "unknown" or life == "unknown":
        return "?"
    return "clear"


def not_done(e: "CmuxError") -> bool:
    """Whether the call failed in a way that says cmux did nothing."""
    return e.code in NOT_DONE_CODES


def input_state(s: dict) -> str:
    """clear | busy | question | draft | ?, read now, for a session of the roster: whether a prompt may be pasted.

    The transcript must say the last turn has ended (or, for a Claude Code tab, that no prompt has been typed yet).
    For Claude Code, its own record of the process must also be there, name the same session and say `idle`: a record
    that says it waits, or anything else, or that cannot be read, is no. Codex has no such record, so its transcript
    alone is read. A tab whose state cannot be told is `?`, never clear."""
    state = session_state(s)
    if state == "working":
        return "busy"
    if state not in ("idle", "empty"):
        return "?"
    if s.get("agent") != "claude":
        return "clear"
    try:
        record = json.loads((CLAUDE_SESSIONS / ("%s.json" % int(s["pid"]))).read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, KeyError):
        return "?"
    if not isinstance(record, dict) or record.get("sessionId") != s.get("session_id"):
        return "?"
    status = str(record.get("status") or "").lower()
    if status == "idle":
        return "clear"
    if "wait" in status or "question" in status or "permission" in status:
        return "question"
    if "draft" in status or "typing" in status or "input" in status:
        return "draft"
    if status in ("busy", "working", "running"):
        return "busy"
    return "?"


def transcript_size(path) -> int:
    try:
        return os.path.getsize(path) if path else 0
    except OSError:
        return 0


def user_texts(path, offset: int = 0) -> List[str]:
    """The text of each prompt a person typed that the transcript at `path` holds past byte `offset`: Claude Code's
    `user` records that are not its own notices, and Codex's user messages. Empty when it cannot be read."""
    out: List[str] = []
    try:
        with open(path, "rb") as f:
            f.seek(offset)
            lines = f.read().split(b"\n")
    except (OSError, TypeError, ValueError):
        return out
    for raw in lines:
        try:
            d = json.loads(raw)
        except ValueError:
            continue
        if not isinstance(d, dict):
            continue
        kind, payload = d.get("type"), d.get("payload")
        if kind == "user" and not d.get("isMeta"):
            content = (d.get("message") or {}).get("content")
            out.append(content if isinstance(content, str) else "".join(
                x.get("text", "") for x in content or [] if isinstance(x, dict)))
        elif kind == "response_item" and isinstance(payload, dict) and payload.get("type") == "message" \
                and payload.get("role") == "user":
            out.append("".join(x.get("text", "") for x in payload.get("content") or [] if isinstance(x, dict)))
        elif kind == "event_msg" and isinstance(payload, dict) and payload.get("type") == "user_message":
            out.append(str(payload.get("message") or ""))
    return out


def sessions_by_folder(workspace: Path) -> Dict[str, str]:
    """{folder: "idle" | "working"} for every live session in the workspace.

    The folder is the absolute, resolved path a tab was opened in: a project's,
    a thread's, a wiki's. Several sessions in one folder read working when any
    of them is. A session whose state cannot be read counts as idle. Empty when
    cmux is not installed or does not answer within two seconds. Never raises.
    """
    try:
        root = Path(workspace).expanduser().resolve()
        out: Dict[str, str] = {}
        for s in roster(running_only=True, titles={}, timeout=STATUS_TIMEOUT):
            if not s.get("cwd"):
                continue
            folder = Path(s["cwd"]).expanduser().resolve()
            if folder != root and root not in folder.parents:
                continue
            state = turn_state(s.get("transcript"), s.get("agent"), tail=TAIL)[0] if s.get("transcript") else "?"
            key = str(folder)
            out[key] = "working" if state == "working" or out.get(key) == "working" else "idle"
        return out
    except Exception:
        return {}


def _foreground_view() -> Dict[str, Tuple[Optional[List[str]], Optional[List[int]]]]:
    """{surface id: (program names, process groups)} of each terminal's
    foreground, from one read of cmux's process view. Names are None when
    cmux shows a group without its programs; groups are None when it shows
    none. Empty when cmux does not answer."""
    try:
        data = cmux("top", "--all", "--processes", "--json", "--id-format", "both", parse=True)
    except CmuxError:
        return {}
    out: Dict[str, Tuple[Optional[List[str]], Optional[List[int]]]] = {}

    def processes(items, found):
        for p in items or []:
            if isinstance(p, dict):
                found.append(p)
                processes(p.get("children"), found)
        return found

    def visit(node):
        if isinstance(node, list):
            for x in node:
                visit(x)
        elif isinstance(node, dict):
            if node.get("kind") == "surface" and node.get("id"):
                groups = node.get("foreground_pgids") or []
                procs = processes(node.get("processes"), [])
                names: Optional[List[str]] = []
                for g in groups:
                    members = [p for p in procs if p.get("pgid") == g]
                    leaders = [p for p in members if p.get("pid") == g] or members
                    if not leaders:
                        names = None
                        break
                    names += [Path(str(p.get("name") or "")).name.lstrip("-") for p in leaders]
                out[node["id"]] = (names or None, list(groups) or None)
                return
            for v in node.values():
                visit(v)

    visit(data)
    return out


def foregrounds() -> Dict[str, Optional[List[str]]]:
    """{surface id: the names of the programs in its terminal's foreground}.

    Read from cmux's process view. A surface whose foreground cmux does not
    show, or shows without its programs, maps to None: nobody can say what
    would read a line typed there. Empty when cmux does not answer."""
    return {k: v[0] for k, v in _foreground_view().items()}


def foreground_groups() -> Dict[str, Optional[List[int]]]:
    """{surface id: the process groups in its terminal's foreground}, or None
    where cmux shows none. An assistant's name in the process view is its
    version number, so a tab's own assistant is told by its process id, which
    leads its group. Empty when cmux does not answer."""
    return {k: v[1] for k, v in _foreground_view().items()}


def at_shell_prompt(names: Optional[List[str]]) -> bool:
    """Only a shell holds the terminal: a line typed there is a command. An
    editor, a database client, a password prompt or an assistant would take it
    as their own input."""
    return bool(names) and all(n in SHELLS for n in names)


# --------------------------------------------------------------------------- places

def zone_of(workspace: Path, path) -> Optional[str]:
    """The zone's name, "neutral" for System/ and the wikis, "root" at the top,
    or None outside the workspace."""
    try:
        rel = Path(path).resolve().relative_to(Path(workspace).resolve())
    except ValueError:
        return None
    parts = rel.parts
    if not parts:
        return "root"
    if parts[0] == "Zones" and len(parts) >= 2:
        return parts[1]
    if parts[0] in NEUTRAL_TOPS:
        return "neutral"
    return "root"
