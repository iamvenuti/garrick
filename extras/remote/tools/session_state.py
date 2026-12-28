"""session_state.py: what an open session of session_start.py is doing, for `session_status` (#1034). It only reads.

Which session is asked about is settled here: one this connection started, in a zone its chat reaches, by `session_start.mine`. Any other
gets the words of one that does not exist.

The session is matched to its transcript by the id Claude Code keeps for the process of its record (`session_start.conversation`), never by
a folder or a time. In doubt the answer is "cannot tell". The reading of a transcript's state is agents_working.py's, the workspace's own.
From a transcript only the names of tools and the times are taken: never a prompt, a question, a command, a file's name or a path. A tool is
named only when it is one of Claude Code's own, because the name of a connector's tool holds the connector's name.

A permission prompt is not in the transcript. The waiting hook (extras/hooks/waiting_hook.py) marks it, so where that hook is not set up for
the session, or that cannot be told, the answer says that it may not see one.

Standard library only: it runs on the Python macOS ships.
"""

from __future__ import annotations

import datetime
import importlib.util
import json
import os
import shlex
import stat
import sys
import time
from pathlib import Path

from . import common, session_start

sys.dont_write_bytecode = True

NONE_OPEN = "No session started from here is open."
WHICH_SAY = "Several sessions are open: %s. Say which one, by its `session` id."
CANNOT_TELL = "Garrick cannot tell what this session is doing."
ENDED_SAY = "It has ended."
ENDING_SAY = "It has been told to end."
WAITS_SAY = "It waits for you: %s%s. Answer it in the Claude app or at the Mac."
WORKING_SAY = "It is working."
IDLE_SAY = "It is idle: it has finished its last turn and waits for your next message."
LAST_SAY = " The last thing done was %s%s."
BLIND_SAY = (" Garrick may not see a permission prompt here: its waiting hook is not set up for Claude Code, or that cannot be told. "
             "Look in the Claude app.")
# Claude Code's own tools. Any other name may hold the name of a connector, a plugin or a server, and is not said.
OWN_TOOLS = frozenset(("Agent", "AskUserQuestion", "Bash", "BashOutput", "Edit", "ExitPlanMode", "Glob", "Grep", "KillShell", "LS", "MultiEdit",
                       "NotebookEdit", "NotebookRead", "Read", "Skill", "Task", "TaskOutput", "TaskStop", "TodoWrite", "ToolSearch", "WebFetch",
                       "WebSearch", "Write"))


def answer(s, session=None) -> dict:
    rows = [r for r in session_start.running() if r.get("state") == "on" and session_start.mine(s, r)]
    if session in (None, ""):
        if not rows:
            return common.refusal("no_session", NONE_OPEN)
        if len(rows) > 1:
            return common.refusal("which_session", WHICH_SAY % ", ".join(
                "%s (%s)" % (session_start.quoted(r["name"]), r["id"]) for r in rows))
        rec = rows[0]
    else:
        rec = next((r for r in rows if r["id"] == session), None) if isinstance(session, str) else None
        if rec is None:
            return common.refusal("no_session", session_start.NO_SESSION)
    return dict(of(s, rec), session=rec["id"], name=rec["name"])


def said(tool) -> str:
    """A tool's name as an answer says it."""
    name = str(tool or "")
    if name.startswith("mcp__"):
        return "a connector's tool"
    return name if name in OWN_TOOLS else "a tool"


def when(value) -> str:
    """A time of a transcript (ISO) or of the hook's marker (epoch seconds), on the Mac's clock, or ""."""
    try:
        if isinstance(value, str):
            value = datetime.datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
        return time.strftime("%Y-%m-%d %H:%M", time.localtime(value)) if value else ""
    except (ValueError, TypeError, OverflowError, OSError):
        return ""


def reader(workspace):
    """The workspace's own agents_working.py."""
    path = Path(workspace) / "System" / "status" / "agents_working.py"
    spec = importlib.util.spec_from_file_location("garrick_session_reader", str(path))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def transcript(conversation):
    """The one transcript of a conversation: a plain file of the owner's, with no link on the way down from the projects folder. Else None."""
    base = session_start.home() / ".claude" / "projects"
    found = []
    try:
        for folder in base.iterdir():
            path = folder / (conversation + ".jsonl")
            try:
                info = os.lstat(str(path))
            except OSError:
                continue
            found.append(path if stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid() and not folder.is_symlink() else None)
    except OSError:
        return None
    return found[0] if len(found) == 1 else None


def last_done(lib, path):
    """(the name, the time) of the last tool call of a transcript that has its result, or None."""
    called, last = {}, None
    for d in lib.records(path):
        message = d.get("message") if isinstance(d.get("message"), dict) else {}
        content = message.get("content")
        for x in content if isinstance(content, list) else []:
            if not isinstance(x, dict):
                continue
            if d.get("type") == "assistant" and x.get("type") == "tool_use":
                called[str(x.get("id") or "")] = x.get("name")
            elif d.get("type") == "user" and x.get("type") == "tool_result" and str(x.get("tool_use_id") or "") in called:
                last = (called.pop(str(x.get("tool_use_id"))), str(d.get("timestamp") or ""))
    return last


def names_the_hook(command) -> bool:
    """Whether a hook's command names a waiting_hook.py that is there."""
    try:
        words = shlex.split(command)
    except (ValueError, TypeError, AttributeError):
        return False
    for word in words:
        if word.endswith("waiting_hook.py"):
            word = word.replace("${HOME}", "$HOME").replace("$HOME", str(session_start.home()))
            word = str(session_start.home()) + word[1:] if word.startswith("~/") else word
            return os.path.isabs(word) and os.path.isfile(word)
    return False


def sees_prompts(folder) -> bool:
    """Whether the settings that a session in `folder` reads run the waiting hook at a notification. Only that is taken from them, and a
    settings file that does not read, or anything else in doubt, is a no."""
    files = [session_start.home() / ".claude" / "settings.json", Path(folder) / ".claude" / "settings.json",
             Path(folder) / ".claude" / "settings.local.json"]
    found = False
    for path in files:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            continue
        except (OSError, ValueError):
            return False
        if not isinstance(data, dict) or data.get("disableAllHooks"):
            return False
        hooks = data.get("hooks")
        entries = hooks.get("Notification") if isinstance(hooks, dict) else None
        for entry in entries if isinstance(entries, list) else []:
            if not isinstance(entry, dict) or entry.get("matcher") not in (None, "", "*", "permission_prompt", "permission_prompt|idle_prompt"):
                continue
            inner = entry.get("hooks")
            found = found or any(isinstance(h, dict) and names_the_hook(h.get("command")) for h in (inner if isinstance(inner, list) else []))
    return found


def state_of_process(rec) -> str:
    """"on", "ended" or "cannot_tell" for the process of a record."""
    if (session_start.folder() / (rec["id"] + ".end")).exists():
        return "ending"
    if not rec.get("began") or not session_start.marked(rec, session_start.folder()):
        return "cannot_tell"
    now = session_start.began(rec.get("pid"))
    return "cannot_tell" if now is None else "on" if now == rec["began"] else "ended"


def of(s, rec) -> dict:
    """{state, say, ...} for one record. A session of another kind, with a record of its own turns, adds its branch here, before this one."""
    seen = sees_prompts(Path(s.workspace) / "Zones" / rec["zone"])
    blind = "" if seen else BLIND_SAY

    def out(state, words, **more):
        return dict({"state": state, "say": words, "sees_permission_prompts": seen}, **more)

    process = state_of_process(rec)
    if process in ("ended", "ending"):
        return out("ended", ENDING_SAY if process == "ending" else ENDED_SAY)
    try:
        conversation = session_start.conversation(rec) if process == "on" else ""
        path = transcript(conversation) if conversation else None
        if path is None:
            return out("cannot_tell", CANNOT_TELL + blind)
        lib = reader(s.workspace)
        mtime = path.stat().st_mtime
        got = lib.read(path)
        done = last_done(lib, path)
        mark = lib.prompted(session_start.home(), conversation, mtime, time.time())
    except Exception:                                   # a transcript that went, or a reader that does not load: nothing is guessed
        return out("cannot_tell", CANNOT_TELL + blind)

    last = {"tool": said(done[0]), "at": when(done[1])} if done else None
    did = LAST_SAY % (last["tool"], ", at " + last["at"] if last["at"] else "") if last else ""
    more = {"last": last} if last else {}
    if mark:
        waits, since = "an approval for %s" % said(mark["tool"]), when(mark["since"])
    elif got["state"] == "waiting":
        waits, since = got["waits"], when(got["since"])
    else:
        if got["state"] == "working":
            return out("working", WORKING_SAY + did + blind, **more)
        if got["state"] == "idle":
            return out("idle", IDLE_SAY + did + blind, **more)
        return out("cannot_tell", CANNOT_TELL + blind)
    words = WAITS_SAY % (waits, ", since " + since if since else "")
    return out("waiting", words + did, waiting_for=waits, since=since, **more)
