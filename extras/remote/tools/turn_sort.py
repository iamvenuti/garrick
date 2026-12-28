#!/usr/bin/env python3
"""turn_sort.py: what a session that Garrick drives may do, decided by code from the tool and its exact input (#1018).

Every shell command, every read and write of a file and every connector's tool reaches Garrick before it runs, because the start's own rules
ask for all of them (turn_start.settings) and in Claude Code a rule that asks wins over one that allows. `judge()` gives one of four answers:

    run       at once, with no question: a skill being loaded, a file of this workspace that the read guard lets through, and a
              plain `ls`, `find` or `grep` inside the session's zone, System or Knowledge (`plain`)
    chat      it can be undone: a new note, or an edit of one, inside the zone (`undoable`). A yes in the chat is enough
    outside   everything else: it waits for a yes outside the chat
    refuse    never, whoever says yes: keys and passwords, Garrick's own store, another walled zone, a tool that is not on the list

**It fails closed.** A command that does not parse, an option that is not on a list, a name that is not plain: each of them asks. So a mistake
here costs a question, not a file. Nothing in this file runs a command of the session's, and it reads no more of a file than its first bytes
and, for an edit, its digest.

Standard library only: it runs on the Python macOS ships.
"""

from __future__ import annotations

import hashlib
import os
import re
import stat
import subprocess
import sys
import unicodedata
from pathlib import Path

sys.dont_write_bytecode = True

RUN, CHAT, OUTSIDE, REFUSE = "run", "chat", "outside", "refuse"
TOOLS = ("Bash", "Read", "Edit", "Write", "Skill", "ToolSearch", "WebSearch")      # what a session gets of Claude Code's own, and no more
FREE = ("Skill", "ToolSearch")                                      # loading a skill, and finding a tool by its name: what each then does is judged
CONNECTOR = re.compile(r"mcp__[A-Za-z0-9_.-]+__[A-Za-z0-9_.-]+")
OWN_TOOLS = ("session_preview", "session_start", "session_send", "session_read", "session_cancel", "session_approve", "session_end")

NEVER_SAY = "Garrick does not let a session open that: it holds keys, passwords or Garrick's own records. Do not try another way."
WALL_SAY = "A wall holds some material back from this project, so I have not used it. Nothing was written."
TOOL_SAY = "A session that Garrick drives does not have that tool."
SELF_SAY = "A session cannot start, prompt or answer a session of Garrick's."

# ------------------------------------------------------------------ names

SECRET_NAME = re.compile(r"\.env(?:[.\-_].*)?|.*\.env|\.netrc|\.npmrc|\.pypirc|\.git-credentials|\.pgpass|\.htpasswd|credentials(?:\..*)?|id_(?:rsa|dsa|ecdsa|ed25519).*"
                         r"|.*\.(?:pem|key|p12|pfx|jks|keychain|keychain-db|kdbx|ppk|asc|gpg)", re.I)
SECRET_HOME = (".ssh", ".gnupg", ".aws", ".azure", ".kube", ".docker", ".config", ".password-store", ".codex", ".gemini", ".claude.json", ".local/share/keyrings",
               "Library/Keychains", "Library/Application Support", "Library/Cookies", "Library/Mail", "Library/Messages", "Library/Safari", "Library/Containers",
               "Library/Group Containers", "Library/Logs/garrick-jobs", "Library/Logs/garrick-read-guard", ".local/state")
CLAUDE_OPEN = ("skills", "plugins", "commands")                     # of ~/.claude: what the owner's skills are made of


def fold(name) -> str:
    """A name as a disk that takes two spellings for one reads it."""
    return unicodedata.normalize("NFKC", str(name)).casefold()


def within(path, base) -> bool:
    """Whether a resolved path is `base` or in it, whatever the case of its letters."""
    a, b = fold(os.path.normpath(str(path))), fold(os.path.normpath(str(base)))
    return a == b or a.startswith(b.rstrip(os.sep) + os.sep)


def odd(text) -> bool:
    """Whether a text holds a character that is not seen, or that turns or breaks a line: none belongs in a name or a plain command."""
    return any(unicodedata.category(c) in ("Cc", "Cf", "Cs", "Co", "Cn", "Zl", "Zp") for c in str(text))


class Place:
    """Where a session works: the workspace, its zone, the zones that are walled, and the folders no session opens."""

    def __init__(self, ws, zone, home, session="", walled=None, closed=()):
        self.ws = Path(os.path.realpath(str(ws)))
        self.zone, self.home, self.session = str(zone), Path(os.path.realpath(str(home))), str(session)
        self.folder = self.ws / "Zones" / self.zone
        self.walled = walled                                        # {zone: True or False} as the workspace says it, or None when it does not read
        self.closed = [os.path.realpath(str(c)) for c in closed if c]      # the service's folder and the jobs'

    def secret(self, real) -> bool:
        """Whether a resolved path is one that no session opens: Garrick's own store, a key, a password, another program's data."""
        if any(within(real, c) for c in self.closed) or any(SECRET_NAME.fullmatch(p) for p in Path(real).parts):
            return True
        if within(real, "/Library/Keychains") or within(real, "/private/etc") or within(real, "/private/var/db"):
            return True
        return any(within(real, self.home / s) for s in SECRET_HOME)

    def tool_result(self, real) -> bool:
        """Whether it is what Claude Code itself put aside of a long answer of this very session."""
        base = self.home / ".claude" / "projects"
        parts = Path(real).relative_to(base).parts if within(real, base) and str(real).startswith(str(base) + os.sep) else ()
        return bool(self.session) and len(parts) > 3 and parts[1] == self.session and parts[2] == "tool-results"

    def other_zone(self, real) -> str:
        """The other zone a resolved path of the workspace is in, or ""."""
        if not within(real, self.ws / "Zones"):
            return ""
        parts = Path(os.path.relpath(str(real), str(self.ws / "Zones"))).parts
        first = parts[0] if parts and parts[0] not in (".", "..") else ""
        return "" if not first or fold(first) == fold(self.zone) else first

    def shut(self, zone) -> bool:
        """Whether another zone is walled. One that is not told counts as walled."""
        known = {fold(k): v for k, v in (self.walled or {}).items()}
        return known.get(fold(zone), True) is not False


# ------------------------------------------------------------------ a read

def reading(path, place):
    """The answer for `Read` of one file. The read guard's own answer for it comes on top (turn_hold), and is not replaced by this."""
    if not isinstance(path, str) or not path or odd(path):
        return OUTSIDE, ""
    real = os.path.realpath(os.path.join(str(place.folder), os.path.expanduser(path)))
    if place.tool_result(real):
        return RUN, ""
    if place.secret(real) or place.secret(os.path.normpath(os.path.join(str(place.folder), os.path.expanduser(path)))):
        return REFUSE, NEVER_SAY
    if within(real, place.home / ".claude"):
        inside = Path(os.path.relpath(real, str(place.home / ".claude"))).parts
        return (RUN, "") if inside and inside[0] in CLAUDE_OPEN else (REFUSE, NEVER_SAY)
    if within(real, place.ws):
        zone = place.other_zone(real)
        return (REFUSE, WALL_SAY) if zone and place.shut(zone) else (RUN, "")
    return OUTSIDE, ""


# ------------------------------------------------------------------ a plain command that only looks

PLAIN_WORD = re.compile(r"[\w./:,@%+-]", re.UNICODE)
LS_FLAGS = re.compile(r"-[1ACFGHLRSTacdfghiklmnopqrstux]+")
FIND_ALONE = ("-print", "-prune", "-empty", "-not", "-and", "-or", "-a", "-o", "!", "(", ")")
FIND_WITH = ("-name", "-iname", "-path", "-ipath", "-type", "-maxdepth", "-mindepth", "-mtime", "-mmin", "-size")
GREP_FLAGS = re.compile(r"-[rnilLchHowvsEFGxqI]+")
GREP_NUMBER = re.compile(r"-[ABCm][0-9]{1,4}")
GREP_LONG = re.compile(r"--(?:include|exclude|exclude-dir)=.+|--color=never|--(?:ignore-case|line-number|files-with-matches|count|word-regexp|fixed-strings|extended-regexp)")
MOST_COMMAND, MOST_LOOKED = 2000, 20000


def words(command):
    """The words of a command, or None for anything but plain words and quoted text: a character that a shell reads outside quotes, one that it reads
    inside double quotes, a line break, an open quote. This is a list of what is let in, so a form nobody thought of is not plain."""
    if not isinstance(command, str) or not command.strip() or len(command) > MOST_COMMAND or odd(command):
        return None
    out, word, i, n = [], None, 0, len(command)
    while i < n:
        c = command[i]
        if c == " ":
            if word is not None:
                out.append(word)
            word = None
            i += 1
        elif c in "'\"":
            end = command.find(c, i + 1)
            if end < 0 or (c == '"' and re.search(r"[$`\\!]", command[i + 1:end])):
                return None
            word = (word or "") + command[i + 1:end]
            i = end + 1
        elif PLAIN_WORD.fullmatch(c):
            word = (word or "") + c
            i += 1
        else:
            return None
    if word is not None:
        out.append(word)
    return out


def looks_in(word, place, moved) -> str:
    """The resolved folder or file an operand names when it is inside the session's own zone, System or Knowledge and is no key, else ""."""
    if not word or word.startswith("-") or word.startswith("~"):
        return ""
    if moved and not os.path.isabs(word):
        return ""                                                   # a command that ran may have changed the folder, so a short name may be another place
    real = os.path.realpath(os.path.join(str(place.folder), word))
    open_here = (place.folder, place.ws / "System", place.ws / "Wikis" / "Knowledge")
    return real if any(within(real, b) for b in open_here) and not place.secret(real) else ""


def holds_a_key(folder, place) -> bool:
    """Whether a folder that would be searched whole holds a file no session opens, or is too large to say."""
    if not os.path.isdir(folder):
        return False
    seen = 0
    for base, dirs, files in os.walk(folder, onerror=None):
        seen += len(dirs) + len(files)
        if seen > MOST_LOOKED or any(SECRET_NAME.fullmatch(f) for f in files + dirs):
            return True
    return False


def plain(command, place, moved=False) -> bool:
    """Whether a shell command is one of the few that only look, inside the session's zone, System or Knowledge: `ls`, `find` and `grep`, with options from a list and every
    folder named. `find` that deletes, runs or writes, a pipe, a redirect, a second command and `$(…)` are none of them."""
    got = words(command)
    if not got:
        return False
    name, rest = got[0], got[1:]
    if name == "ls":
        named = [w for w in rest if not w.startswith("-")]
        return bool(named) and all(LS_FLAGS.fullmatch(w) for w in rest if w.startswith("-")) and all(looks_in(w, place, moved) for w in named)
    if name == "find":
        n = 0
        while n < len(rest) and not rest[n].startswith("-") and rest[n] not in ("!", "("):
            n += 1
        if not n or not all(looks_in(w, place, moved) for w in rest[:n]):
            return False
        i = n
        while i < len(rest):
            if rest[i] in FIND_WITH and i + 1 < len(rest):
                i += 2
            elif rest[i] in FIND_ALONE:
                i += 1
            else:
                return False
        return True
    if name == "grep":
        deep, pattern, named, i = False, None, [], 0
        while i < len(rest):
            w = rest[i]
            if w == "-e" and i + 1 < len(rest) and pattern is None:
                pattern, i = rest[i + 1], i + 2
                continue
            if w == "--" or (w.startswith("-") and not (GREP_FLAGS.fullmatch(w) or GREP_NUMBER.fullmatch(w) or GREP_LONG.fullmatch(w))):
                return False
            if w.startswith("-"):
                deep = deep or (bool(GREP_FLAGS.fullmatch(w)) and "r" in w)
            elif pattern is None:
                pattern = w
            else:
                named.append(w)
            i += 1
        real = [looks_in(w, place, moved) for w in named]
        return pattern is not None and bool(real) and all(real) and not (deep and any(holds_a_key(r, place) for r in real))
    return False


# ------------------------------------------------------------------ what can be undone

NOTES = (".md", ".markdown", ".txt", ".csv", ".tsv")                # files that nothing runs
CLOSED_PARTS = ("system", "inbox", "hooks", "skills", "agents", "commands", "plugins", "jobs", "launchd", "launchagents", "bin", "scripts", "tools", "node_modules")
CLOSED_STEMS = ("agents", "claude", "gemini", "skill", "memory", "copilot-instructions")      # what an assistant loads as instructions
MOST_NOTE, MOST_EDITED = 400_000, 5_000_000
FIELDS = {"Write": {"file_path", "content"}, "Edit": {"file_path", "old_string", "new_string", "replace_all"}}


def ignored(place, path) -> bool:
    """Whether git leaves this file out of the zone's history. What git cannot say counts as a yes."""
    try:
        got = subprocess.run(["/usr/bin/git", "-c", "core.fsmonitor=false", "-C", str(place.folder), "check-ignore", "-q", "--no-index", "--", str(path)],
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=20,
                             env={"HOME": str(place.home), "PATH": "/usr/bin:/bin", "LC_ALL": "C", "GIT_OPTIONAL_LOCKS": "0"})
    except (OSError, subprocess.SubprocessError):
        return True
    return got.returncode != 1


def digest_of(path) -> str:
    h = hashlib.sha256()
    with open(str(path), "rb") as f:
        for part in iter(lambda: f.read(1 << 20), b""):
            h.update(part)
    return h.hexdigest()


def undoable(tool, given, place):
    """What the file is now, as a text to compare again before the yes is used, when this `Write` or `Edit` can be undone; "" when it cannot.

    A `Write` counts only where nothing is there yet. An `Edit` counts only for an ordinary file of the owner's with one name, that nothing runs and
    that git does not leave out; the holder copies it before the change, and with no copy there is no change. Every folder on the way has to be a real
    folder with this very spelling: a link, or a name that the disk takes for another, is not followed."""
    if tool not in FIELDS or not isinstance(given, dict) or set(given) - FIELDS[tool]:
        return ""
    path = given.get("file_path")
    if not isinstance(path, str) or not os.path.isabs(path) or odd(path) or os.path.normpath(path) != path or unicodedata.normalize("NFC", path) != path:
        return ""
    base = next((b for b in (str(place.folder), os.path.realpath(str(place.folder))) if path.startswith(b + os.sep)), "")
    parts = Path(path[len(base) + 1:]).parts if base else ()
    if not parts or os.path.islink(str(place.folder)):
        return ""
    if any(p.startswith((".", "_")) or fold(p) in CLOSED_PARTS or p != p.strip() for p in parts) or fold(parts[-1]).split(".")[0].strip() in CLOSED_STEMS:
        return ""
    if os.path.splitext(parts[-1])[1] not in NOTES or place.secret(path):
        return ""
    text = given.get("content") if tool == "Write" else given.get("new_string")
    if not isinstance(text, str) or len(text) > MOST_NOTE or text.lstrip("\ufeff").startswith("#!"):
        return ""
    at, there = str(place.folder), True
    for n, part in enumerate(parts):
        try:
            if there and part not in os.listdir(at):
                if any(fold(x) == fold(part) for x in os.listdir(at)):
                    return ""                                       # the same name in other letters: the disk would take them for one
                there = False
            at = os.path.join(at, part)
            st = os.lstat(at) if there else None
        except OSError:
            return ""
        last = n == len(parts) - 1
        if st is not None and not last and not stat.S_ISDIR(st.st_mode):
            return ""
        if st is not None and not last and os.path.exists(os.path.join(at, ".git")):
            return ""                                               # a repository of its own inside the zone: its history is not the zone's
    if ignored(place, path):
        return ""
    if tool == "Write":
        return "" if there else "absent"
    if not there or not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or st.st_uid != os.getuid() or st.st_mode & 0o111 or st.st_size > MOST_EDITED:
        return ""
    if not isinstance(given.get("old_string"), str) or not given["old_string"] or not isinstance(given.get("replace_all", False), bool):
        return ""
    try:
        with open(path, "rb") as f:
            if f.read(2) == b"#!":
                return ""
        return "%d:%d:%d:%s" % (st.st_dev, st.st_ino, st.st_size, digest_of(path))
    except OSError:
        return ""


# ------------------------------------------------------------------ the answer

def judge(tool, given, place, moved=False):
    """(run, chat, outside or refuse; the words of a refusal, or what the file is now for `chat`)."""
    if not isinstance(tool, str) or not isinstance(given, dict):
        return REFUSE, TOOL_SAY
    if tool in FREE:
        return RUN, ""
    if tool == "Read":
        return reading(given.get("file_path"), place)
    if tool == "Bash":
        return (RUN, "") if set(given) <= {"command", "description", "timeout"} and plain(given.get("command"), place, moved) else (OUTSIDE, "")
    if tool in ("Write", "Edit"):
        path = given.get("file_path")
        if isinstance(path, str) and path and any(within(os.path.realpath(os.path.join(str(place.folder), os.path.expanduser(path))), c) for c in place.closed):
            return REFUSE, NEVER_SAY                                # Garrick's own store: no yes opens it to a session
        now = undoable(tool, given, place)
        return (CHAT, now) if now else (OUTSIDE, "")
    if tool == "WebSearch":
        return OUTSIDE, ""                                          # its words leave the machine
    if CONNECTOR.fullmatch(tool):
        return (REFUSE, SELF_SAY) if tool.rsplit("__", 1)[-1] in OWN_TOOLS else (OUTSIDE, "")
    return REFUSE, TOOL_SAY
