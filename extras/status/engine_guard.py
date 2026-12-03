#!/usr/bin/env python3
"""engine_guard.py: the pre-tool hook of an engine session at Act (#571). It is the engine's own, bound to one zone.

    GARRICK_ENGINE_WS=<workspace> GARRICK_ENGINE_ZONE=<zone> python3 engine_guard.py < event

A write (Edit, Write, MultiEdit, NotebookEdit) is stopped unless it lands, where it really leads, through any link
and on a disk that ignores case, in one of three places: the zone the exchange is bound to, the `wiki/` folder of a
wiki (never its `raw/`, the record), or the inbox of the Meetings wiki, or the workspace's own `Inbox/`. A path under a
synced shared folder (`.shared/`) is never written here: a write there publishes, so it goes through `hold`. A path
with a `.git` part, and `.gitattributes` and `.gitmodules`, are refused wherever they are: a file there makes git run
code. Anything else, another zone, `System/`, the settings, the rules, is refused.

A Bash command is refused unless it is one call of the engine's own wrapper (engine_cmd.py) with nothing joined to it.

A refusal exits 2, as well as printing the deny reply: Claude treats any other non-zero exit as no block.

It is built on the same idea as the shipped `extras/hooks/zone_guard.py` (a write outside the session's own place is
stopped), and differs in the three ways an unattended engine needs: it **refuses** where the zone guard asks (nobody
is there to ask), it is **bound to the exchange's zone** whatever folder the session runs in, and it **fails closed**:
an event it cannot read, or an error, refuses the write. The zones' commit check runs as for any commit.

Standard library only, Python 3.9 or later.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import sys

sys.dont_write_bytecode = True

WRITES = ("Edit", "Write", "MultiEdit", "NotebookEdit")
HERE = os.path.dirname(os.path.realpath(__file__))
SHARED = ".shared"
# A write that makes `git status` or a commit run code: the git directory (config, hooks) and the two files that
# change how git reads a tree. Refused anywhere, whatever the case of the name.
GIT_NAMES = (".gitattributes", ".gitmodules")


def _real(path: str, cwd: str) -> str:
    return os.path.realpath(os.path.join(cwd or os.getcwd(), os.path.expanduser(path)))


def targets(event: dict) -> list:
    given = event.get("tool_input") or {}
    cwd = event.get("cwd") or os.getcwd()
    found = [given.get("file_path") or given.get("notebook_path") or ""]
    return [_real(p, cwd) for p in found if p]


def _inside(path: str, folder: str, blind: bool) -> bool:
    a, b = (path.casefold(), folder.casefold()) if blind else (path, folder)
    return a == b or a.startswith(b.rstrip(os.sep) + os.sep)


def _blind(root: str) -> bool:
    """Whether the disk under `root` ignores case, as a Mac's does."""
    swapped = root.swapcase()
    return swapped != root and os.path.exists(swapped) and os.path.samefile(swapped, root)


def _git_part(path: str) -> bool:
    parts = [p.casefold() for p in re.split(r"[\\/]", path) if p]
    return ".git" in parts or bool(parts and parts[-1] in GIT_NAMES)


def _wiki_ok(path: str, root: str, blind: bool) -> bool:
    """Whether the path is in a wiki's `wiki/` folder or in the Meetings wiki's inbox: the record beside them is not."""
    base = os.path.join(root, "Wikis")
    if not _inside(path, base, blind) or len(path) <= len(base):
        return False
    rel = [p for p in path[len(base):].split(os.sep) if p]
    if blind:
        rel = [p.casefold() for p in rel]
    if len(rel) >= 3 and rel[1] == "wiki":
        return True
    return len(rel) >= 4 and rel[:3] == ["meetings" if blind else "Meetings", "raw", "inbox"]


def _dot_part(path: str, root: str) -> bool:
    """Whether any part of the path below the workspace root starts with a dot: .git, .claude, .mcp.json, .envrc,
    .vscode and the like hold settings another program runs, so an exchange never writes one."""
    rel = os.path.relpath(path, root)
    return rel.startswith("..") or any(p.startswith(".") for p in rel.split(os.sep) if p)


def _ledger(path: str, root: str, blind: bool) -> bool:
    """Whether the path is the notes ledger, its lock or its temporary file: what proves a note is the owner's (#584)."""
    base = os.path.join(root, "System")
    name = os.path.basename(path)
    if blind:
        return os.path.dirname(path).casefold() == base.casefold() and name.casefold().startswith("notes-ledger.json")
    return os.path.dirname(path) == base and name.startswith("notes-ledger.json")


def hook_command() -> str:
    """The command line of this hook as the session's settings carry it: both words quoted, so a path with a space
    in it still runs this file (a hook that cannot start is not a block)."""
    return "%s %s" % (shlex.quote(sys.executable or "python3"), shlex.quote(os.path.join(HERE, "engine_guard.py")))


def bash_ok(command) -> bool:
    """Whether a Bash command is one call of the engine's own wrapper and nothing joined to it: no second command, no
    pipe, redirect, substitution or line break. The permission list names the wrapper; this holds what it cannot."""
    if not isinstance(command, str) or not command.strip() or "\n" in command or "\r" in command:
        return False
    if any(c in command for c in "`$~*?[]{}\\"):          # no substitution, expansion, glob or escape of any kind
        return False
    lex = shlex.shlex(command, posix=True, punctuation_chars=True)
    lex.whitespace_split = True
    lex.commenters = ""                                 # bash reads "x#;" as x# then ;, so this reader must too
    tokens = list(lex)
    if any(t and set(t) <= set(";&|<>()") for t in tokens):
        return False
    return (len(tokens) >= 3 and tokens[0] in ("python3", sys.executable)
            and os.path.realpath(tokens[1]) == os.path.join(HERE, "engine_cmd.py"))


def only_files(raw, root: str) -> list:
    """The files a bounded run is bound to (GARRICK_ENGINE_ONLY: a JSON list of paths from the workspace), as real paths.
    Raises when the value cannot be read, so the guard refuses."""
    found = json.loads(raw)
    if not isinstance(found, list) or not found or not all(isinstance(x, str) and x for x in found):
        raise ValueError("no files")
    # a name ending in "/" is a folder: new notes may be written anywhere inside it (a split, #626)
    return [os.path.realpath(os.path.join(root, x)) + (os.sep if x.endswith("/") else "") for x in found]


def decide(event: dict, ws: str, zone: str, only=None):
    """None to let the write run, or the hook's reply that refuses it. `only`, for a bounded run, is the list of real
    paths of the files it may write: any other write is refused, wherever it would lead."""
    if event.get("tool_name") == "Bash":
        if bash_ok((event.get("tool_input") or {}).get("command")):
            return None
        return _deny("Refused: a command here is one call of the engine's own wrapper (engine_cmd.py), alone on its line, "
                     "with no pipe, redirect, substitution or second command, and none of $ ~ * ? [ ] { } \\ ` in it, "
                     "even in quotes: reword a title or message without them.")
    if event.get("tool_name") not in WRITES:
        return None
    root = os.path.realpath(ws)
    blind = _blind(root)
    home = os.path.join(root, "Zones", zone)
    allowed = [home, os.path.join(root, "Inbox")]
    bad = []
    for path in targets(event):
        shared = SHARED in re.split(r"[\\/]", path)
        if shared or _git_part(path) or _dot_part(path, root) or not (any(_inside(path, a, blind) for a in allowed) or _wiki_ok(path, root, blind)):
            bad.append(path)
    if not event.get("tool_input") or not targets(event):
        bad = ["(no path)"]
    if any(_ledger(path, root, blind) for path in targets(event)):
        return _deny("Refused: the notes ledger (System/notes-ledger.json) is written only by the channel that receives a note, "
                     "never by an exchange.")
    if only is not None:
        keep = {p.casefold() if blind else p for p in only}
        folders = [k for k in keep if k.endswith(os.sep)]
        if any((p.casefold() if blind else p) not in keep and not any((p.casefold() if blind else p).startswith(k) for k in folders)
               for p in targets(event)):
            return _deny("Refused: this is one bounded change, and a write goes only in the file or files it names.")
    if only is not None:
        for path in targets(event):
            try:
                if os.stat(path).st_nlink > 1:              # a second name could be a file in another zone: judged as it is written
                    return _deny("Refused: that file has a second name on this disk, so a write to it could reach another folder.")
            except OSError:
                pass
    if not bad:
        return None
    reason = ("Refused: this exchange is bound to the %s zone. A write goes in that zone, a wiki's wiki/ folder or the "
              "workspace's Inbox, never in another zone, System/, a wiki's raw record, a .git folder or any other dot folder or file, or a shared folder; "
              "a write to a shared folder is queued with hold." % zone)
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                   "permissionDecisionReason": reason}}


def _deny(reason: str) -> dict:
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": reason}}


def _reads_only(command) -> bool:
    """Whether an allowed Bash command is one of the wrapper's git reads (status, diff, log), which write nothing."""
    try:
        tokens = shlex.split(command)
    except ValueError:
        return False
    return len(tokens) >= 4 and tokens[2] == "git" and tokens[3] in ("status", "diff", "log")


def _identity(path: str):
    """[device, inode] of what the path names now, as the call is about to write it; None when nothing is there yet. A file
    with a second name has the same pair under both: the engine tells the run's write through a hard link by it."""
    try:
        st = os.stat(path)
    except OSError:
        return None
    return [st.st_dev, st.st_ino]


def report(event: dict, reply, path: str, phase: str = "before") -> None:
    """Add one line to the run's own log of the calls this hook saw (a bounded run names the file: GARRICK_ENGINE_WRITES):
    the tool, whether the guard let it through, the real paths it named with the device and inode of each, and for a shell command whether it only reads.
    `phase` is "before" for the call as the guard judged it, and "after" for the same call once the tool had run, with the
    file's identity as the tool left it (a tool that replaces a file leaves another inode there).
    The engine reads it to tell what the run wrote from what another process did. Raises when the line cannot be written."""
    tool = event.get("tool_name")
    entry = {"tool": str(tool), "allowed": reply is None, "phase": phase, "paths": [] if tool == "Bash" else targets(event)}
    entry["ids"] = [_identity(x) for x in entry["paths"]]
    if tool == "Bash":
        entry["read"] = bool(reply is None and _reads_only((event.get("tool_input") or {}).get("command")))
    fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
    try:
        os.write(fd, (json.dumps(entry, ensure_ascii=False) + "\n").encode("utf-8"))
    finally:
        os.close(fd)


def after(event: dict, ws: str, zone: str, log: str) -> int:
    """The post-tool hook: the write call has run, so its file's identity now goes in the log. It judges nothing and
    blocks nothing; a line that cannot be written leaves the engine unable to tell, which fails the run when it matters."""
    try:
        if ws and zone and log and isinstance(event, dict) and event.get("tool_name") in WRITES:
            report(event, None, log, "after")
    except BaseException:
        pass
    return 0


def main() -> int:
    ws, zone = os.environ.get("GARRICK_ENGINE_WS", ""), os.environ.get("GARRICK_ENGINE_ZONE", "")
    log = os.environ.get("GARRICK_ENGINE_WRITES")
    try:
        event = json.load(sys.stdin)
        if isinstance(event, dict) and event.get("hook_event_name") == "PostToolUse":
            return after(event, ws, zone, log or "")
        if not ws or not zone or not isinstance(event, dict):
            raise ValueError("no binding")
        raw = os.environ.get("GARRICK_ENGINE_ONLY")
        reply = decide(event, ws, zone, only_files(raw, os.path.realpath(ws)) if raw is not None else None)
        if log and (event.get("tool_name") in WRITES or event.get("tool_name") == "Bash"):
            report(event, reply, log)          # a call that cannot be written down is not let through
    except BaseException:                      # fail closed, and with the exit code Claude blocks on
        reply = _deny("Refused: the engine's guard could not judge this write.")
    if reply:
        print(json.dumps(reply, ensure_ascii=False))
        print(reply["hookSpecificOutput"]["permissionDecisionReason"], file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    try:
        code = main()
    except BaseException:
        code = 2
    sys.exit(code)
