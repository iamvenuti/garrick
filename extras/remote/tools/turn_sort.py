#!/usr/bin/env python3
"""turn_sort.py: what a session that Garrick drives may do, decided by code from the tool and its exact input (#1018).

Every shell command, every read and write of a file and every connector's tool reaches Garrick before it runs, because the start's own rules
ask for all of them (turn_start.settings) and in Claude Code a rule that asks wins over one that allows. `judge()` gives one of four answers:

    run       at once, with no question: a skill being loaded, a file on a list of places (`Place.looks`) that the read guard lets through too,
              a web search with a short plain query, and a plain `ls`, `find` or `grep` on the same list without the Meetings wiki (`plain`)
    chat      it can be undone: a new note, or an edit of one, inside the zone (`undoable`). A yes in the chat is enough
    outside   everything else: it waits for a yes outside the chat
    refuse    never, whoever says yes: keys and passwords, Garrick's own store, what holds the words of every zone (`System/.sessions`,
              `System/generated`), a file of another walled zone, a command that plainly names one of those stores, a tool that is not on the list

**It fails closed.** A command that does not parse, an option that is not on a list, a name that is not plain: each of them asks. So a mistake
here costs a question, not a file. Nothing in this file runs a command of the session's, and it reads no more of a file than its first bytes
and, for an edit, its digest.

Standard library only: it runs on the Python macOS ships.
"""

from __future__ import annotations

import hashlib
import os
import re
import shlex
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
EVERY_SAY = "Garrick does not let a session open that: it holds the words of every zone together. Do not try another way."
COMMAND_SAY = "Garrick does not run a command that names its own folders, or the ones where the words of every zone lie together. Do not try another way."
WALL_SAY = "A wall holds some material back from this project, so I have not used it. Nothing was written."
TOOL_SAY = "A session that Garrick drives does not have that tool."
SELF_SAY = "A session cannot start, prompt or answer a session of Garrick's."

# ------------------------------------------------------------------ names

SECRET_NAME = re.compile(r"secrets(?:\..*)?|secret\.(?:json|ya?ml|toml|txt|env)|(?:.*[._-])?tokens?(?:\.(?:json|ya?ml|toml|txt|env|dat|enc))?|\.env(?:[.\-_].*)?|.*\.env|\.netrc|\.npmrc|\.pypirc|\.git-credentials|\.pgpass|\.htpasswd|credentials(?:\..*)?|id_(?:rsa|dsa|ecdsa|ed25519).*"
                         r"|.*\.(?:pem|key|p12|pfx|jks|keychain|keychain-db|kdbx|ppk|asc|gpg)", re.I)
SECRET_HOME = (".ssh", ".gnupg", ".aws", ".azure", ".kube", ".docker", ".config", ".password-store", ".codex", ".gemini", ".claude.json", ".local/share/keyrings",
               "Library/Keychains", "Library/Application Support", "Library/Cookies", "Library/Mail", "Library/Messages", "Library/Safari", "Library/Containers",
               "Library/Group Containers", "Library/Logs/garrick-jobs", "Library/Logs/garrick-read-guard", ".local/state", ".garrick-waiting")
CLAUDE_OPEN = ("skills", "commands")                                # of ~/.claude, and of a plugin there: what the owner's skills are made of
SYSTEM_OPEN = ("rules.md", "rules.local.md", "context.md", "skills", "garrick-docs", "templates", "tools")       # of System/: a list, so what a later release puts there asks
EVERY_ZONE = ("System/.sessions", "System/generated", ".git")       # of the workspace: the words of every zone together


def fold(name) -> str:
    """A name as a disk that takes two spellings for one reads it."""
    return unicodedata.normalize("NFKC", str(name)).casefold()


def within(path, base) -> bool:
    """Whether a resolved path is `base` or in it, whatever the case of its letters."""
    a, b = fold(os.path.normpath(str(path))), fold(os.path.normpath(str(base)))
    return a == b or a.startswith(b.rstrip(os.sep) + os.sep)


def entry(path):
    """What the disk calls a file or a folder, whatever the spelling: (device, number), or None."""
    try:
        st = os.stat(str(path))
        return st.st_dev, st.st_ino
    except (OSError, ValueError):
        return None


def under(real, bases) -> bool:
    """Whether a resolved path is one of `bases` or in one, asked of the disk and not of the letters: for what is let in."""
    known = {entry(b) for b in bases} - {None}
    at = Path(os.path.normpath(str(real)))
    return any(entry(p) in known for p in [at] + list(at.parents))


def inside(real, base) -> bool:
    """The same for what is kept out: the letters or the disk, whichever says yes."""
    return within(real, base) or under(real, [base])


def git_config(real) -> bool:
    """Whether it is the settings file of a repository, whose addresses can hold a password."""
    names = [fold(p) for p in Path(real).parts]
    return ".git" in names and any(n.startswith(("config", "credentials")) for n in names[names.index(".git") + 1:])


def odd(text) -> bool:
    """Whether a text holds a character that is not seen, or that turns or breaks a line: none belongs in a name or a plain command."""
    return any(unicodedata.category(c) in ("Cc", "Cf", "Cs", "Co", "Cn", "Zl", "Zp") for c in str(text))


def plain_query(text) -> bool:
    """Whether a web search is one the owner need not see first: short, on one line, with nothing hidden, no run of blanks and no letter that passes for another."""
    if not isinstance(text, str) or not text.strip() or len(text) > MOST_QUERY or odd(text) or re.search(r"\s{4,}", text):
        return False
    for c in unicodedata.normalize("NFC", text):
        kind = unicodedata.category(c)
        if kind[0] == "M" or (kind[0] == "N" and not c.isascii()) or (kind[0] == "L" and not unicodedata.name(c, "").startswith(QUERY_LETTERS)):
            return False
    return True


MOST_QUERY = 400                        # characters
QUERY_LETTERS = ("LATIN ", "CJK UNIFIED", "HIRAGANA", "KATAKANA", "HANGUL")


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
        if any(inside(real, c) for c in self.closed) or any(SECRET_NAME.fullmatch(n) for p in Path(real).parts for n in (p, fold(p))) or git_config(real):
            return True
        if within(real, "/Library/Keychains") or within(real, "/private/etc") or within(real, "/private/var/db"):
            return True
        return any(inside(real, self.home / s) for s in SECRET_HOME)

    def tool_result(self, real) -> bool:
        """Whether it is what Claude Code itself put aside of a long answer of this very session."""
        base = self.home / ".claude" / "projects"
        parts = Path(real).relative_to(base).parts if within(real, base) and str(real).startswith(str(base) + os.sep) else ()
        return bool(self.session) and len(parts) > 3 and parts[1] == self.session and parts[2] == "tool-results"

    def every_zone(self, real) -> bool:
        """Whether it is where the words of every zone lie together."""
        return any(inside(real, self.ws / p) for p in EVERY_ZONE)

    def looks(self, real, meetings=False) -> bool:
        """Whether a resolved path is in a place that a session looks at with no question: its own zone, the Knowledge wiki, and a list of names in System.
        With `meetings`, the pages and the settled records of that wiki too: the read guard decides each of them by its own zone."""
        if self.every_zone(real) or self.secret(real) or ".git" in [fold(p) for p in Path(real).parts]:
            return False
        try:
            st = os.lstat(str(real))
            if stat.S_ISREG(st.st_mode) and st.st_nlink != 1:
                return False                                        # a second name of a file whose first one may be anywhere
        except OSError:
            pass
        if under(real, [self.folder] + [self.ws / "System" / n for n in SYSTEM_OPEN]):
            return True
        wikis = [self.ws / "Wikis" / "Knowledge"] + ([self.ws / "Wikis" / "Meetings" / n for n in ("wiki", "raw")] if meetings else [])
        base = self.ws / "Wikis"
        hidden = within(real, base) and any(n.startswith(".") for n in Path(os.path.relpath(str(real), str(base))).parts)
        return under(real, wikis) and not hidden and not inside(real, base / "Meetings" / "raw" / "inbox")

    def other_zone(self, real) -> str:
        """The other zone a resolved path of the workspace is in, or ""."""
        if not within(real, self.ws / "Zones"):
            try:
                rows = [n for n in os.listdir(str(self.ws / "Zones")) if fold(n) != fold(self.zone)] if under(real, [self.ws / "Zones"]) else []
            except OSError:
                rows = []
            return next((n for n in rows if under(real, [self.ws / "Zones" / n])), "")       # the same folder by another way through the disk
        parts = Path(fold(os.path.normpath(str(real)))[len(fold(self.ws / "Zones")):].lstrip(os.sep)).parts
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
        part = Path(os.path.relpath(real, str(place.home / ".claude"))).parts
        if part and part[0] == "plugins":
            return (RUN, "") if any(p in CLAUDE_OPEN for p in part[1:-1]) else (OUTSIDE, "")
        return (RUN, "") if part and part[0] in CLAUDE_OPEN else (REFUSE, NEVER_SAY)
    if place.every_zone(real):
        return REFUSE, EVERY_SAY
    zone = place.other_zone(real)
    if zone and place.shut(zone):
        return REFUSE, WALL_SAY
    return (RUN, "") if place.looks(real, True) else (OUTSIDE, "")


# ------------------------------------------------------------------ a plain command that only looks

PLAIN_WORD = re.compile(r"[\w./:,@%+-]", re.UNICODE)
LS_FLAGS = re.compile(r"-[1ACFGRSTacdfghiklmnopqrstux]+")        # not H and L, which follow a link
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
    """The resolved folder or file an operand names when it is on the list of what a session looks at, else "". A folder that only holds such a place is not."""
    if not word or word.startswith("-") or word.startswith("~"):
        return ""
    if moved and not os.path.isabs(word):
        return ""                                                   # a command that ran may have changed the folder, so a short name may be another place
    real = os.path.realpath(os.path.join(str(place.folder), word))
    return real if place.looks(real) else ""


def holds_a_key(folder, place) -> bool:
    """Whether a folder that would be searched whole holds a file no session opens, or is too large to say."""
    if not os.path.isdir(folder):
        return False
    seen = 0
    for base, dirs, files in os.walk(folder, onerror=None):
        seen += len(dirs) + len(files)
        if seen > MOST_LOOKED or any(SECRET_NAME.fullmatch(f) or SECRET_NAME.fullmatch(fold(f)) for f in files + dirs):
            return True
        own = ".git" in Path(base).parts
        for f in files:
            path = os.path.join(base, f)
            if own and git_config(path) and tells_a_password(path):
                return True
            try:
                if not own and os.lstat(path).st_nlink != 1:
                    return True
            except OSError:
                return True
    return False


def tells_a_password(path) -> bool:
    """Whether the settings of a repository hold more than plain addresses."""
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read(1 << 20)
    except (OSError, UnicodeDecodeError):
        return True
    return bool(re.search(r"://[^/\s]*@|extraheader|password|token|secret|helper", text, re.I))


def bare(command) -> str:
    """A plain command with the program's own path in place of its name, so that no alias or function of the owner's shell stands in for it."""
    name, _, rest = command.strip().partition(" ")
    return "%s %s" % ({"ls": "/bin/ls", "find": "/usr/bin/find", "grep": "/usr/bin/grep"}[name], rest)


def names_closed(command, place) -> bool:
    """Whether a shell command shows plainly that it reaches a folder no session opens: by its path as written, with `~`, `$HOME`, quotes and `..` read as a shell
    reads them, or through a link. What a script does by itself is not seen here."""
    if not isinstance(command, str):
        return False
    places = place.closed + [str(place.home / ".garrick-waiting")] + [str(place.ws / p) for p in EVERY_ZONE[:2]]
    text = re.sub(r"\$\{HOME\}|\$HOME\b|(?<![\w./~-])~(?=/|$)", lambda m: str(place.home), re.sub(r"[\\'\"]", "", command))
    flat = re.sub(r"/(?:\./)+", "/", re.sub(r"/{2,}", "/", text))
    if any(re.search(re.escape(fold(c)) + r"(?![\w.-])", fold(flat)) for c in places):
        return True
    try:
        whole = shlex.split(command, comments=False)
    except ValueError:
        whole = []
    for w in (whole + re.split(r"[\s;|&<>()=,:]+", flat))[:2000]:
        for at in {w, w.partition("=")[2]}:
            at = re.sub(r"^(?:\$\{HOME\}|\$HOME|~)(?=/|$)", lambda m: str(place.home), at)
            if at and "\0" not in at and ("/" in at or os.path.lexists(os.path.join(str(place.folder), at))):
                real = os.path.realpath(os.path.join(str(place.folder), at))
                if any(inside(real, c) for c in places):
                    return True
    return False


def plain(command, place, moved=False) -> bool:
    """Whether a shell command is one of the few that only look, on the list of `Place.looks`: `ls`, `find` and `grep`, with options from a list and every
    folder named. `find` that deletes, runs or writes, a pipe, a redirect, a second command and `$(…)` are none of them."""
    got = words(command)
    if not got:
        return False
    name, rest = got[0], got[1:]
    if not command.strip().startswith(name + " "):
        return False                                                # a name in quotes: `bare` could not put the program's path there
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
CLOSED_PARTS = ("system", "inbox", "hooks", "skills", "agents", "commands", "plugins", "jobs", "launchd", "launchagents", "bin", "scripts", "tools", "node_modules", "templates")
CLOSED_STEMS = ("agent", "agents", "claude", "gemini", "skill", "memory", "copilot-instructions")      # what an assistant loads as instructions
BUILDS = re.compile(r"requirements.*|constraints.*|cmakelists")    # a .txt that a program installs or builds from
RUNS = re.compile(r"^[ \t>]*(?:`{3,}|~{3,})[ \t]*\{?(?:dataviewjs|js-engine|templater|run-|button)|<%|!\[[^\]]*\]\(\s*<?(?:[a-z][a-z0-9+.-]*:)?//|!\[[^\]]*\]\[|<\s*(?:img|iframe|script|object|embed|video|audio|link|style|svg|source)\b", re.I | re.M)
MOST_NOTE, MOST_EDITED = 400_000, 5_000_000
FIELDS = {"Write": {"file_path", "content"}, "Edit": {"file_path", "old_string", "new_string", "replace_all"}}


def kind(path, place) -> str:
    """What a write to this path changes besides a file: "rules" for what an assistant or Garrick goes by, "starts" for what runs by itself, else ""."""
    if not isinstance(path, str) or not path:
        return ""
    full = os.path.normpath(os.path.join(str(place.folder), os.path.expanduser(path)))
    for at in (full, os.path.realpath(full)):
        parts = [fold(p) for p in Path(at).parts]
        if {"launchagents", "launchdaemons", "startupitems"} & set(parts) or ".git" in parts or ".ssh" in parts or (".config", "git") in zip(parts, parts[1:]) or parts[-1] in STARTS or "cron" in parts or "crontabs" in parts:
            return "starts"
        if RULES & set(parts) or parts[-1].split(".")[0] in CLOSED_STEMS or inside(at, place.ws / "System"):
            return "rules"
    return ""


STARTS = {".zshrc", ".zshenv", ".zprofile", ".zlogin", ".zlogout", ".bashrc", ".bash_profile", ".bash_login", ".bash_logout", ".profile", ".gitconfig", "config.fish"}
RULES = {".claude", ".claude.json", ".mcp.json", ".codex", ".agents", ".gemini"}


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


def runs(tool, given, place) -> bool:
    """Whether a `Write` or an `Edit` holds, or makes whole, text that a program can run or fetch from, or writes a file that one builds from or runs."""
    if tool not in FIELDS or not isinstance(given, dict):
        return False
    path, text = given.get("file_path"), given.get("content") if tool == "Write" else given.get("new_string")
    if not isinstance(path, str) or not isinstance(text, str):
        return False
    stem, end = os.path.splitext(fold(Path(path).name))
    if RUNS.search(text) or text.lstrip("\ufeff").startswith("#!") or BUILDS.fullmatch(stem) or end in PROGRAMS or "templates" in [fold(p) for p in Path(path).parts]:
        return True
    try:
        full = os.path.join(str(place.folder), os.path.expanduser(path))
        if tool == "Edit" and stat.S_ISREG(os.stat(full).st_mode) and not place.secret(os.path.realpath(full)):
            with open(full, encoding="utf-8", errors="replace") as f:
                was = f.read(MOST_EDITED)
            old = given.get("old_string")
            return was.startswith("#!") or isinstance(old, str) and bool(old) and len(RUNS.findall(was.replace(old, text))) > len(RUNS.findall(was))
    except OSError:
        pass
    return False


PROGRAMS = tuple(".py .sh .bash .zsh .command .js .mjs .ts .rb .pl .php .applescript .scpt .plist .html .htm .svg .swift .c .go .rs .lua .canvas .mk .toml .ipynb".split())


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
    if any(p.startswith((".", "_")) or fold(p) in CLOSED_PARTS or p != p.strip() for p in parts) or fold(parts[-1]).split(".")[0].strip() in CLOSED_STEMS \
            or BUILDS.fullmatch(fold(os.path.splitext(parts[-1])[0])):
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
        return "" if there or RUNS.search(text) else "absent"
    if not there or not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or st.st_uid != os.getuid() or st.st_mode & 0o111 or st.st_size > MOST_EDITED:
        return ""
    if not isinstance(given.get("old_string"), str) or not given["old_string"] or not isinstance(given.get("replace_all", False), bool):
        return ""
    try:
        with open(path, "rb") as f:
            was = f.read(MOST_EDITED + 1)
        if was.startswith(b"#!"):
            return ""
        was = was.decode("utf-8")
        then = was.replace(given["old_string"], text) if given.get("replace_all") else was.replace(given["old_string"], text, 1)
        if len(RUNS.findall(then)) > len(RUNS.findall(was)) or (RUNS.search(text) and text != given["old_string"]):
            return ""                                               # what a viewer would run or fetch, made whole by this change too
        return "%d:%d:%d:%s" % (st.st_dev, st.st_ino, st.st_size, digest_of(path))
    except (OSError, UnicodeDecodeError):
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
        if set(given) <= {"command", "description", "timeout"} and plain(given.get("command"), place, moved):
            return RUN, ""
        return (REFUSE, COMMAND_SAY) if names_closed(given.get("command"), place) else (OUTSIDE, "")
    if tool in ("Write", "Edit"):
        path = given.get("file_path")
        if isinstance(path, str) and path:
            real = os.path.realpath(os.path.join(str(place.folder), os.path.expanduser(path)))
            if any(inside(real, c) for c in place.closed) or place.every_zone(real) and not under(real, [place.ws / ".git"]):
                return REFUSE, NEVER_SAY                            # Garrick's own store: no yes opens it to a session
            zone = place.other_zone(real)
            if zone and place.shut(zone):
                return REFUSE, WALL_SAY
        now = undoable(tool, given, place)
        return (CHAT, now) if now else (OUTSIDE, "")
    if tool == "WebSearch":
        return (RUN, "") if set(given) == {"query"} and plain_query(given["query"]) else (OUTSIDE, "")       # a plain one does not ask, though its words leave the Mac
    if CONNECTOR.fullmatch(tool):
        return (REFUSE, SELF_SAY) if tool.rsplit("__", 1)[-1] in OWN_TOOLS else (OUTSIDE, "")
    return REFUSE, TOOL_SAY
