#!/usr/bin/env python3
"""The read guard: a check on what an assistant session reads, and on what a
mail or calendar connector hands back to it (#613, #614).

The zone guard stops writes outside the session's project. This one covers
reads. It is a hook for Claude Code and Codex, reading the event on stdin, and
it asks `garrick_lib.decide()` of the workspace it runs in, the same question
every other enforcement point asks.

- SessionStart records the session's scope: the zone, project and parties of
  the folder it was opened in. The record lives in the read guard's folder
  (garrick_lib.read_guard_dir(), next to the jobs' folder), outside every
  workspace, keyed by the session id. A session with no record is judged by its
  working folder, as the zone guard judges writes.
- PreToolUse, on Read, Grep, Glob and Bash: each file the call names is
  labelled by where it is (a zone's folder, a Meetings page's `zone:`, a
  Knowledge page, System) and decided. `deny` is the rules' wall sentence and
  names nothing. A raw Grep or Glob over a wiki, or over a folder that holds
  several zones, is refused with a pointer to `recall.py search`. A Bash command
  gets the same decision for the plain path words in it; a command that cannot
  be read that way is allowed and logged as unread, because a shell command
  cannot be parsed completely. A command refused that way goes ahead when all of
  it is on the short list under "ordinary work": going to a folder, a git command
  that prints no name of a note, a plain listing of a top folder, a Recall search.
- PostToolUse, on a connector's tool (Gmail, Calendar, any pattern in the
  settings): each result is labelled by the addresses on it, matched against
  the Parties table as the intake skill matches a mail, and decided. A refused
  result is removed from what the assistant sees, and the output ends with the
  wall sentence, once and with no count. This works only where the harness lets
  a hook replace a tool's output, which Claude Code does and Codex does not.

A session opened at the workspace root or in System/ keeps full read. Nothing
is refused unless System/garrick-settings.json says `"read-guard": "enforce"`:
by default the guard decides and logs, and lets every call through. The log
holds the time, the tool, the decision, the scope's zone and a hash of what
it named, and for the list in Settings the session's project, a hash of the session, the file's path from the workspace and its zone
(or only that it is outside the workspace), or for a mail or calendar result the connector and the zone held back: never a file's or a
message's content, a party, a title, a count, or the path of anything outside the workspace. Any
error lets the call through and logs that it did; a broken guard must not stop
work. A scheduled job (GARRICK_HEADLESS=1) is logged and never refused.

    python3 read_guard.py --check

says whether the guard is registered, and changes nothing.

The guard has its own deadline (#919): under Watch a call goes on within a second of Python starting, under On within four,
under the five the assistant allows a hook. The work runs in a child process the hook stops at the deadline, so nothing it
does, an import of the workspace's library included, can hold the call longer. A late read goes through, as when the
assistant stops a hook; a late mail or calendar result is removed under On. The log says `timed out` in place of a decision.
A deadline inside the hook cannot bound Python's own start-up.
"""
import time

STARTED = time.monotonic()      # the deadline counts from here, before every other import

import hashlib  # noqa: E402
import json  # noqa: E402
import os  # noqa: E402
import re  # noqa: E402
import select  # noqa: E402
import shlex  # noqa: E402
import shutil  # noqa: E402
import signal  # noqa: E402
import sys  # noqa: E402
import threading  # noqa: E402
import types  # noqa: E402

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import zone_guard as zg  # noqa: E402

# The rules' wall sentence, word for word. Nothing else is said across a wall.
WALL_REFUSAL = ("A wall holds some material back from this project, so I have not used it. "
                "Nothing was written.")
SEARCH_POINTER = ("To search the wikis, stay in the project's folder and run recall.py search by its path to System/tools, with no cd.")
ASK_AGAIN = " Ask the user whether to read it; once they agree, read it again."

READ_TOOLS = ("Read", "Grep", "Glob")
SHELL_TOOLS = ("Bash", "shell", "exec_command", "local_shell")
AGENTS_FILES = ("agents.md", "agents.local.md")
EMAIL = re.compile(r"[\w.+'-]+@[\w-]+(?:\.[\w-]+)+")
LOG_BYTES = 1_000_000
PRUNE_DAYS = 30

ALLOW, CONFIRM, DENY = "allow", "confirm", "deny"
RANK = {ALLOW: 0, CONFIRM: 1, DENY: 2}


# ------------------------------------------------------------------ the guard's own folder


def digest(text):
    return hashlib.sha1(str(text).encode("utf-8", "replace")).hexdigest()[:12]


def safe(name):
    return re.sub(r"[^A-Za-z0-9_.-]", "", str(name or ""))


# What a line says about the session and the file, for the list in Settings (#674): set by handle() for the call in hand.
LOGCTX = {}
PARTS = ("System", "Wikis", "Zones")


def session_fields(tool, what, kind=""):
    """What a line says beyond when, the tool and the decision, so the list in Settings can name what was read: the session's
    project and a hash of the session (so reads of one file in one session fold into one line); for a file, its path from the
    workspace and the zone or part it belongs to, or only that it is outside the workspace; for a mail or calendar result, the
    connector it came from and the zone of what was held back. Never the contents of a file or a message, and never the
    path of a file outside the workspace."""
    out = {}
    scope = LOGCTX.get("scope") or {}
    if scope.get("project"):
        out["project"] = str(scope["project"])[:80]
    if LOGCTX.get("session"):
        out["session"] = LOGCTX["session"]
    root, lib = LOGCTX.get("root"), LOGCTX.get("lib")
    is_mail = str(tool).startswith("mcp__")
    # a mail or calendar result's text is never taken for a file, whatever it looks like (#674 review W3)
    if isinstance(what, str) and os.path.isabs(what) and root and not is_mail and kind not in ("unparsed", "error"):
        names = zg.parts(root, what, zg.case_blind(root))
        if names is None:
            out["outside"] = True
        elif names:
            out["file"] = "/".join(names)[:300]
            out["part"] = names[0] if names[0] in PARTS else ""
            try:
                if names[0] == "Zones" and len(names) >= 2:
                    out["file_zone"] = lib.zone_of(root, "Zones/%s/x" % names[1]) or names[1]
                elif names[:2] == ["Wikis", "Meetings"] and len(names) >= 3:
                    zone = lib.zone_of(root, "/".join(names))
                    if zone:
                        out["file_zone"] = zone
            except Exception:
                pass
    elif is_mail:
        pieces = str(tool).split("__")
        if len(pieces) >= 3 and pieces[1]:
            out["source"] = pieces[1][:60]
        held = sorted(LOGCTX.get("held") or ())
        if len(held) == 1:
            out["held_zone"] = held[0]
    return out


def log(folder, tool, decision, zone, what, kind=""):
    """One line: when, the tool, the decision, the scope's zone, a hash of what it named, and what session_fields() says: the
    session's project, the file's path from the workspace and its zone, or the connector and the zone of what was held back.
    Never a file's or a message's contents, a party, a title or a count."""
    try:
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, "read-guard.log")
        try:
            if os.path.getsize(path) > LOG_BYTES:
                os.replace(path, path + ".1")
        except OSError:
            pass
        line = {"t": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "tool": str(tool)[:80], "decision": decision,
                "zone": zone or "", "id": digest(what)}
        if kind:
            line["kind"] = kind
        try:
            line.update(session_fields(tool, what, kind))
        except Exception:
            pass
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(line, ensure_ascii=False) + "\n")
    except OSError:
        pass


def inside(folder, path):
    """Whether `path` lies in `folder`, on a disk that ignores case without it (fix round N1)."""
    folder = os.path.realpath(folder)
    if zg.case_blind(zg.nearest_existing(folder)):
        folder, path = folder.casefold(), path.casefold()
    try:
        return os.path.commonpath([folder, path]) == folder
    except ValueError:
        return False


# ------------------------------------------------------------------ the session's scope


def home_of(event):
    """Where the session was opened: $CLAUDE_PROJECT_DIR when Claude Code sets it, else the event's folder."""
    given = os.environ.get("CLAUDE_PROJECT_DIR") or event.get("cwd")
    return os.path.realpath(given) if given else None


def derive(lib, root, home):
    """The scope of a session opened in `home`: {kind, zone, project, wiki, parties}. `root` is the workspace root,
    which with System/ keeps full read. A zone, or a project in it, holds that zone. A wiki holds its own wiki only.
    Any other folder holds no zone: it reads what no zone owns."""
    blind = zg.case_blind(root)
    names = zg.parts(root, home, blind)
    if names is None:
        return None
    if not names or names[0] == "System":
        return {"kind": "root", "zone": "", "project": "", "wiki": "", "parties": []}
    if names[0] == "Zones" and len(names) >= 2:
        zone = lib.zone_of(root, "Zones/%s/x" % names[1]) or names[1]
        project = names[2] if len(names) >= 3 else ""
        parties = []
        if project:
            try:
                fm = lib.parse_frontmatter(os.path.join(root, "Zones", names[1], project, project + ".md"))
                value = fm.get("party")
                parties = [str(p) for p in (value if isinstance(value, list) else [value]) if p]
            except Exception:
                parties = []
        return {"kind": "zone", "zone": zone, "project": project, "wiki": "", "parties": parties}
    if names[0] == "Wikis" and len(names) >= 2:
        return {"kind": "wiki", "zone": "", "project": "", "wiki": names[1], "parties": []}
    return {"kind": "other", "zone": "", "project": "", "wiki": "", "parties": []}


def record_path(folder, event):
    session = safe(event.get("session_id"))
    return os.path.join(folder, "sessions", session + ".json") if session else None


def record_scope(lib, root, event, folder):
    home = home_of(event)
    path = record_path(folder, event)
    if not home or not path:
        return
    scope = derive(lib, root, home)
    if scope is None:
        return
    scope["root"] = root
    scope["time"] = int(time.time())
    os.makedirs(os.path.dirname(path), exist_ok=True)
    temporary = "%s.%d.tmp" % (path, os.getpid())     # a child stopped mid-write leaves the old record whole, never half a new one
    try:
        with open(temporary, "w", encoding="utf-8") as fh:
            json.dump(scope, fh)
        os.replace(temporary, path)
    finally:
        try:
            os.remove(temporary)
        except OSError:
            pass
    prune(os.path.dirname(path))


def prune(folder):
    cutoff = time.time() - PRUNE_DAYS * 86400
    try:
        for name in os.listdir(folder):
            full = os.path.join(folder, name)
            if os.path.getmtime(full) < cutoff:
                os.remove(full)
    except OSError:
        pass


def session_scope(lib, root, event, folder):
    """The recorded scope of the session when the workspace matches, else the one its folder gives."""
    path = record_path(folder, event)
    if path:
        try:
            with open(path, encoding="utf-8") as fh:
                got = json.load(fh)
            if isinstance(got, dict) and got.get("root") == root and got.get("kind") in ("root", "zone", "wiki", "other"):
                return got
        except (OSError, ValueError):
            pass
    home = home_of(event)
    return derive(lib, root, home) if home else None


def open_workspace(event):
    """(root, lib) for the workspace the session's folder is in, or (None, None)."""
    home = home_of(event)
    if not home:
        return None, None
    root = zg.workspace_root(home)
    if root is None:
        return None, None
    tools = os.path.join(root, "System", "tools")
    if tools not in sys.path:
        sys.path.insert(1, tools)
    import garrick_lib
    return root, garrick_lib


# ------------------------------------------------------------------ what a path is


def text_file(path):
    """Whether a Knowledge file can be read as a page: a regular file under the size cap, with no NUL byte in it."""
    try:
        import recall
        if os.path.islink(path) or not os.path.isfile(path) or os.path.getsize(path) > recall.MAX_FILE_BYTES:
            return False
        with open(path, "rb") as fh:
            return b"\0" not in fh.read(8192)
    except Exception:
        return False


def label_of(lib, root, ctx, names, path, searching):
    """(zones the path is labelled with or None, kind), kind one of ok, span, wall-less. `span` is a search over
    several zones' material: refused whole, whatever each file holds."""
    if not names:
        return (None, "span") if searching else ({lib.KNOWLEDGE}, "ok")
    top = names[0]
    if top == "Zones":
        if len(names) == 1:
            return (None, "span") if searching else ({lib.KNOWLEDGE}, "ok")
        if len(names) == 3 and names[2].casefold() in AGENTS_FILES:
            return {lib.KNOWLEDGE}, "ok"
        zone = lib.zone_of(root, "Zones/%s/x" % names[1]) or names[1]
        return {zone}, "ok"
    if top == "Wikis":
        if len(names) == 1:
            return (None, "span") if searching else ({lib.KNOWLEDGE}, "ok")
        wiki, rel = names[1], "/".join(names)
        if len(names) == 3 and names[2].casefold() in AGENTS_FILES:
            return {lib.KNOWLEDGE}, "ok"
        if wiki == "Knowledge":
            if len(names) == 2:
                return {lib.KNOWLEDGE}, "ok"
            if os.path.isdir(path) or not os.path.exists(path):
                return {lib.KNOWLEDGE}, "ok"      # a folder, or nothing there: Knowledge's own, readable from any scope
            if not text_file(path):
                return {lib.UNZONED}, "ok"        # a file that cannot be read as text, or is over the size cap
            try:
                import recall
                zone = recall.Refresher.page_zone(types.SimpleNamespace(root=__import__("pathlib").Path(root)), rel,
                                                  __import__("pathlib").Path(path))
            except Exception:
                zone = lib.UNZONED
            return ({zone} if zone else {lib.KNOWLEDGE}), "ok"
        if wiki == "Meetings":
            if searching and (len(names) == 2 or os.path.isdir(path) or re.search(r"[*?\[]", path)):
                return None, "span"
            if len(names) == 2:
                return {lib.KNOWLEDGE}, "ok"
            return {lib.zone_of(root, rel) or lib.UNZONED}, "ok"
        return None, "ok"      # another wiki: no label, so no permit
    return {lib.KNOWLEDGE}, "ok"   # System/, the root's own files, anything no zone owns


def judge(lib, root, ctx, scope, path, searching):
    """(ALLOW | CONFIRM | DENY, kind) for one path. kind is span, wall or unlabelled for a refusal, else ok."""
    if scope["kind"] == "root":
        return ALLOW, "ok"
    names = zg.parts(root, path, zg.case_blind(root))
    if names is None:
        return ALLOW, "outside"
    if scope["kind"] == "wiki" and names[:2] == ["Wikis", scope["wiki"]]:
        return ALLOW, "ok"
    labels, kind = label_of(lib, root, ctx, names, path, searching)
    if kind == "span":
        return DENY, "span"
    mine = {scope["zone"]} if scope["kind"] == "zone" and scope["zone"] else set()
    verdict = lib.decide(mine, labels, "read", ctx)
    if verdict == "permit":
        return ALLOW, "ok"
    if verdict == "confirm":
        return CONFIRM, "wall"
    known = set((ctx.get("zone_walled") or {})) - {lib.UNZONED}
    real = labels is not None and (labels & known) - mine
    return DENY, ("wall" if real else "unlabelled")


# ------------------------------------------------------------------ the tool calls


def both(joined, searching):
    """[(path, searching)] for a path as written and as it really leads. A link in the workspace to a place outside it
    is judged by where it sits as well as where it leads, and the stricter verdict stands."""
    real, written = os.path.realpath(joined), os.path.abspath(joined)
    return [(real, searching)] + ([(written, searching)] if written != real else [])


BRACE_LIMIT = 64


def braces(pattern):
    """The patterns a brace group stands for, `{a,b}/x` as `a/x` and `b/x`, nested groups too. More than BRACE_LIMIT
    of them, or a group never closed, cuts the pattern at the first brace, so it is judged by what comes before."""
    open_at = pattern.find("{")
    if open_at < 0:
        return [pattern]
    depth, parts, start = 0, [], open_at + 1
    for i in range(open_at, len(pattern)):
        c = pattern[i]
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                parts.append(pattern[start:i])
                head, tail = pattern[:open_at], pattern[i + 1:]
                out = []
                for part in parts:
                    out.extend(braces(head + part + tail))
                    if len(out) > BRACE_LIMIT:
                        return [pattern[:open_at] + "*"]
                return out
        elif c == "," and depth == 1:
            parts.append(pattern[start:i])
            start = i + 1
    return [pattern[:open_at] + "*"]


def glob_paths(cwd, given_base, pattern):
    """[(real path, searching)] for a glob pattern: each brace expansion judged by its own literal prefix, up to the
    first wildcard. A prefix that is empty is the folder the pattern is based in, searched as a span of it."""
    out = []
    for one in braces(pattern):
        cut = re.search(r"[*?\[{]", one)
        prefix = one[:cut.start()] if cut else one
        prefix = prefix if not cut else prefix.rsplit("/", 1)[0] if "/" in prefix else ""
        joined = os.path.join(cwd, given_base, prefix)
        out.extend(both(joined, bool(cut) or os.path.isdir(joined)))
    return out


def tool_paths(event, lib):
    """[(real path, searching)] the call names, and whether a part of it could not be read."""
    tool, given = event.get("tool_name"), event.get("tool_input") or {}
    cwd = event.get("cwd") or os.getcwd()
    if tool == "Read":
        return both(os.path.join(cwd, os.path.expanduser(given.get("file_path") or "")), False), False
    if tool == "Grep":
        joined = os.path.join(cwd, os.path.expanduser(given.get("path") or ""))
        found = both(joined, os.path.isdir(joined))
        if isinstance(given.get("glob"), str) and given["glob"]:
            found += glob_paths(cwd, os.path.expanduser(given.get("path") or ""), given["glob"])
        return found, False
    if tool == "Glob":
        return glob_paths(cwd, os.path.expanduser(given.get("path") or ""), os.path.expanduser(given.get("pattern") or "")), False
    if tool in SHELL_TOOLS:
        command = given.get("command") or given.get("cmd") or ""
        if isinstance(command, list):
            command = " ".join(str(c) for c in command)
        return shell_paths(str(command), cwd)
    return [], False


def shell_paths(command, cwd):
    """The plain path words of a shell command, and whether anything in it could not be read. Best effort: a word
    with a variable in it, a substitution or an unbalanced quote makes the command partly unread."""
    unread = "$(" in command or "`" in command
    try:
        lex = shlex.shlex(command, posix=True, punctuation_chars=True)
        lex.whitespace_split = True
        words = list(lex)
    except ValueError:
        return [], True
    out = []
    for word in words:
        for cand in {word, word.split("=", 1)[-1]}:
            if not cand or re.fullmatch(r"[|&;<>()]+", cand):
                continue
            if "$" in cand:
                unread = True
                continue
            if "/" not in cand and not cand.startswith("~") and cand not in ("Zones", "Wikis"):
                continue
            cut = re.search(r"[*?\[{]", cand)
            glob = bool(cut)
            if cut:
                cand = cand[:cut.start()].rsplit("/", 1)[0] if "/" in cand[:cut.start()] else ""
            joined = os.path.join(cwd, os.path.expanduser(cand or "."))
            out.extend(both(joined, glob or os.path.isdir(joined)))
    return out, unread


# ------------------------------------------------------------------ ordinary work

# What goes ahead although a word in it names a folder over several zones. The list is written out: a command, an option or a
# piece of shell that is not here is never guessed at, and the call is judged by its path words alone, as before. Every part of
# a command has to be on the list, and each is judged from the folder the `cd` before it leads to.
OPERATORS = ("&&", "||", ";", "|", "\n")
QUIET_REDIRECT = re.compile(r"(?:2>&1|[12]?>[ \t]*/dev/null)(?=[\s;|&]|$)")
GIVEN_TEXT = re.compile(r"\$\(cat <<'([A-Za-z_]+)'\n")
LS_LETTERS = "laA1htrFpdG"
GREP_LETTERS = {"grep": "rnilcEFwHhvosI", "rg": "nilcwFov"}
COUNTED = {"head": "nc", "tail": "nc", "grep": "mABC", "rg": "mABC"}      # options that take a number
READER_LETTERS = {"cat": "nbs", "head": "q", "tail": "q", "wc": "lwcm"}
# git, by the repository it works in. The workspace's own holds System and the root's files, and no note. The wikis' holds the
# Meetings pages, whose file names hold people and parties: `status` and `pull` print them, and so does `commit`, of the files
# it takes and, with nothing staged, of every changed file (`-q` too). A repository of the session's own zone, or of an open
# one, may be read as well.
GIT_ROOT = ("status", "add", "commit", "push", "pull", "fetch")
GIT_WIKIS = ("add", "push", "fetch")
GIT_OWN = ("log", "show", "diff")
GIT_OPTIONS = {
    "status": ("-s", "--short", "--porcelain", "-b", "--branch", "-sb"),
    "add": ("-A", "--all", "-u", "--update"),
    "commit": ("-q", "--quiet", "-a", "--all"),
    "push": ("-q", "--quiet", "-u", "--set-upstream"),
    "pull": ("-q", "--quiet", "--ff-only", "--rebase", "--no-rebase"),
    "fetch": ("-q", "--quiet", "--all", "-p", "--prune", "--tags"),
}
REMOTE = "origin"
BRANCH_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*")
SEARCH_FLAGS = ("--sessions", "--archived", "--raw", "--json")
SEARCH_VALUES = ("--scope", "--after", "--zone", "--wiki", "--limit", "--pack")


class NotOrdinary(Exception):
    """This command, or a part of it, is not on the list. `path` is what it names behind a wall, when that is why."""

    def __init__(self, path=None):
        super().__init__("not on the list")
        self.path = path


class Word(str):
    """A word as the shell hands it over. `wild` when an unquoted wildcard is in it, so the shell may put names in its place."""
    wild = False


class Part:
    """One simple command: the operator before it, its words, and the files it reads through `<`."""

    def __init__(self, before):
        self.before, self.words, self.inputs = before, [], []


def shell_parts(command):
    """The simple commands of a line, in order. Raises NotOrdinary for anything but plain and quoted words, the operators
    `&&`, `||`, `;`, `|` and a new line, `< file`, and output that is dropped or joined to the other: no variable, no
    substitution (but a fixed text through `$(cat <<'EOF'`), no group, brace, background job, comment or other redirect."""
    parts, now = [], Part("")
    text, wild, started, into = "", False, False, None
    i, n = 0, len(command)

    def close():
        nonlocal text, wild, started, into
        if started:
            word = Word(text)
            word.wild = wild
            (now.words if into is None else into).append(word)
            into = None
        text, wild, started = "", False, False

    while i < n:
        c = command[i]
        if c in " \t":
            close()
            i += 1
        elif command.startswith("\\\n", i):
            i += 2
        elif c == "\\":
            if i + 1 >= n:
                raise NotOrdinary()
            text, started, i = text + command[i + 1], True, i + 2
        elif c == "'":
            end = command.find("'", i + 1)
            if end < 0:
                raise NotOrdinary()
            text, started, i = text + command[i + 1:end], True, end + 1
        elif c == '"':
            got, i = double_quoted(command, i + 1)
            text, started = text + got, True
        elif not started and QUIET_REDIRECT.match(command, i):
            if into is not None:
                raise NotOrdinary()
            i = QUIET_REDIRECT.match(command, i).end()
        elif c == "<":
            if started or into is not None or command[i + 1:i + 2] in ("<", ">", "&", "("):
                raise NotOrdinary()
            into, i = now.inputs, i + 1
        elif c in "&|;\n":
            close()
            op = command[i:i + 2] if command[i:i + 2] in ("&&", "||") else c
            if op not in OPERATORS or into is not None:
                raise NotOrdinary()
            i += len(op)
            if now.words:
                parts.append(now)
                now = Part(op)
            elif now.inputs or op != "\n":
                raise NotOrdinary()
        elif c in "$`(){}>" or ord(c) < 32 or ord(c) == 127:
            raise NotOrdinary()
        elif not started and c in "#=+!^":
            raise NotOrdinary()
        elif not started and c == "~":
            if command[i + 1:i + 2] not in ("", "/", " ", "\t", "\n", ";", "&", "|"):
                raise NotOrdinary()
            text, started, i = os.path.expanduser("~"), True, i + 1
        else:
            wild = wild or c in "*?["
            text, started, i = text + c, True, i + 1
    close()
    if into is not None:
        raise NotOrdinary()
    if now.words:
        parts.append(now)
    elif now.inputs or now.before not in ("", ";", "\n"):
        raise NotOrdinary()
    return parts


def double_quoted(command, i):
    """(text, index after the closing quote) for what follows a double quote."""
    text, n = "", len(command)
    while i < n:
        c = command[i]
        if c == '"':
            return text, i + 1
        if c == "\\" and command[i + 1:i + 2] and command[i + 1] in '"\\$`\n':
            text += "" if command[i + 1] == "\n" else command[i + 1]
            i += 2
            continue
        given = GIVEN_TEXT.match(command, i)
        if given:
            got, i = given_text(command, given)
            text += got
            continue
        if c in "$`":
            raise NotOrdinary()
        text += c
        i += 1
    raise NotOrdinary()


def given_text(command, given):
    """(text, index after it) for `$(cat <<'EOF'`, the way a commit message is given: a fixed text the shell reads nothing in.
    An old bash looks for the end of `$(` with no regard for the here-document, so a text with a quote, a backslash or an
    uneven bracket is not read here."""
    end = re.compile(r"^%s\n[ \t]*\)" % given.group(1), re.M).search(command, given.end())
    if not end:
        raise NotOrdinary()
    body, depth = command[given.end():end.start()], 0
    if re.search(r"^%s$" % given.group(1), body, re.M) or re.search(r"[\"'`\\$]", body):
        raise NotOrdinary()
    for c in body:
        depth += (c == "(") - (c == ")")
        if depth < 0:
            raise NotOrdinary()
    if depth:
        raise NotOrdinary()
    return body, end.end()


class Ordinary:
    """Judges a whole command against the list. `run()` returns when all of it is ordinary work, else raises NotOrdinary.
    `reached` then holds the folders a `cd` led to for the part that stopped it, and what that part named behind a wall."""

    def __init__(self, lib, root, ctx, scope, folder):
        self.lib, self.root, self.ctx, self.scope, self.folder = lib, root, ctx, scope, folder
        self.blind = zg.case_blind(root)
        walled = ctx.get("zone_walled") or {}
        self.reached = set()
        self.others = {z.casefold() for z in walled if walled[z] and z != scope["zone"]} | {"meetings"}

    # -- places

    def names(self, path):
        return zg.parts(self.root, path, self.blind)

    def clear(self, path, whole=True):
        """Whether the session may read `path`, all that is under it included, as the path itself in a command would be
        judged. A folder that holds the workspace or the guard's own folder is never clear."""
        for real, searching in both(path, whole and os.path.isdir(path)):
            if inside(self.folder, real) or inside(real, self.folder) or (real != self.root and inside(real, self.root)):
                return False
            if judge(self.lib, self.root, self.ctx, self.scope, real, searching)[0] != ALLOW:
                return False
        return True

    def need(self, base, word):
        """The path `word` names from `base`, once it is known to be clear."""
        path = os.path.join(base, word)
        if word.wild or not self.clear(path):
            raise NotOrdinary(os.path.realpath(path))

    def need_value(self, base, word):
        """An argument that may be a path or not: judged as one when it has a slash or names something that is there. The bare
        name of another walled zone, or of Meetings, is refused too."""
        if word.wild:
            raise NotOrdinary()
        for one in {str(word), word.split("=", 1)[-1]}:
            if one.casefold() in self.others:
                raise NotOrdinary()
            if one and ("/" in one or one in (".", "..") or os.path.lexists(os.path.join(base, one))):
                self.need(base, Word(one))

    # -- the line

    def run(self, command, cwd):
        """`where` is every folder the next part may run in, and `seen` every one the line may have been in. Only `&&` says that
        the `cd` before it worked: after `;`, a new line or `||` it may have failed or not have run, whatever it leads to, and
        after a `||` a `cd` may be skipped and the line still go on (`a || cd b && c`). A folder is (as the shell writes it, as
        it really is)."""
        parts = command if isinstance(command, list) else shell_parts(command)
        start = (os.path.abspath(cwd), os.path.realpath(cwd))
        where, seen, either = {start}, {start}, False
        for i, part in enumerate(parts):
            piped = part.before == "|"
            in_pipe = piped or (i + 1 < len(parts) and parts[i + 1].before == "|")
            if part.before in (";", "\n", "||"):
                where = set(seen)
            either = part.before == "||" or (either and part.before not in (";", "\n"))
            if part.words[0] == "cd":
                if in_pipe or part.inputs:
                    raise NotOrdinary()
                led = {self.cd(part.words, folder) for folder in where}
                seen = seen | led
                where = set(seen) if either else led
                continue
            for folder in where:
                if folder == start and len(where) > 1 and self.alone(part, start[1]):
                    continue
                try:
                    self.part(part, folder[1], piped)
                except NotOrdinary as stop:
                    if where != {start}:
                        self.reached = ({real for _, real in where} | {stop.path}) - {None, start[1]}
                    raise

    def alone(self, part, here):
        """Whether the part, run where the call began because no `cd` worked, is what the guard lets through there by itself: its
        path words are clear, and so is the folder."""
        paths, unread = shell_paths(" ".join(shlex.quote(w) for w in part.words + part.inputs), here)
        return (not unread and self.clear(here)
                and all(not inside(self.folder, p) and judge(self.lib, self.root, self.ctx, self.scope, p, s)[0] == ALLOW for p, s in paths))

    def cd(self, words, folder):
        """The folder `cd` leads to. The path as given has to be there, each step of it: a shell refuses `nothere/..` and
        `file.md/..`. The shell takes `..` off the path as written, and the disk as it really is: where a link makes them differ,
        the command is not read."""
        if len(words) != 2 or words[1].wild or not words[1] or words[1].startswith("-") or os.environ.get("CDPATH"):
            raise NotOrdinary()
        written = os.path.normpath(os.path.join(folder[0], words[1]))
        real = os.path.realpath(written)
        if real != os.path.realpath(os.path.join(folder[1], words[1])) or not os.path.isdir(real) or not os.access(real, os.X_OK):
            raise NotOrdinary()
        if inside(self.folder, real) or not all(os.path.isdir(os.path.join(f, words[1])) for f in folder):
            raise NotOrdinary()
        return written, real

    def part(self, part, here, piped):
        name, args = part.words[0], part.words[1:]
        if name.wild:
            raise NotOrdinary()
        for word in part.inputs:
            if name != "python3" and name not in READER_LETTERS:
                raise NotOrdinary()
            self.need(here, word)
        if name == "git":
            self.git(args, here)
        elif name == "ls":
            self.ls(args, here)
        elif name == "python3":
            self.python(args, here)
        elif name in ("grep", "rg"):
            self.grep(name, args, here, piped)
        elif name in READER_LETTERS:
            _, files = self.options(name, args, READER_LETTERS[name])
            if not files and not piped and not part.inputs:
                raise NotOrdinary()
            for word in files:
                self.need(here, word)
        elif name == "echo":
            for word in args:
                if word.wild or "/" in word:
                    self.need(here, word)
        elif name not in ("pwd", "true") or args:
            raise NotOrdinary()

    # -- the commands

    def options(self, name, args, letters):
        """(the letters given, the operands), or NotOrdinary for an option that is not in `letters`."""
        given, rest, i, ended = set(), [], 0, False
        while i < len(args):
            word = args[i]
            i += 1
            if ended or word == "-" or not word.startswith("-"):
                rest.append(word)
            elif word == "--":
                ended = True
            elif word.wild:
                raise NotOrdinary()
            elif name in ("head", "tail") and re.fullmatch(r"-\d+", word):
                pass
            elif re.fullmatch(r"-[%s]\d+" % COUNTED.get(name, "\0"), word):
                pass
            elif len(word) == 2 and word[1] in COUNTED.get(name, ""):
                if i >= len(args) or not re.fullmatch(r"\+?\d+", args[i]):
                    raise NotOrdinary()
                i += 1
            elif all(c in letters for c in word[1:]):
                given |= set(word[1:])
            else:
                raise NotOrdinary()
        return given, rest

    def ls(self, args, here):
        """One level of the workspace's top folder, of `Zones` or of `Wikis`, or a place the session may read."""
        _, folders = self.options("ls", args, LS_LETTERS)
        for word in folders or [Word(".")]:
            if word.wild:
                raise NotOrdinary()
            real = os.path.realpath(os.path.join(here, word))
            if self.names(real) not in ([], ["Zones"], ["Wikis"]):
                self.need(here, word)

    def grep(self, name, args, here, piped):
        """A search that names each place it looks in, or that reads what is piped to it."""
        given, rest = self.options(name, args, GREP_LETTERS[name])
        if not rest or rest[0].wild:
            raise NotOrdinary()
        if len(rest) == 1 and (name == "rg" or not piped or "r" in given):
            raise NotOrdinary()
        for word in rest[1:]:
            self.need(here, word)

    def python(self, args, here):
        """Garrick's own tools, by their path in this workspace's System/. A Recall search takes any words: Recall keeps the
        walls itself. It takes its scope from the folder it runs in, so it never runs in one behind a wall."""
        if not args or args[0].wild or args[0].startswith("-"):
            raise NotOrdinary()
        script = os.path.normpath(os.path.join(here, args[0]))
        names = self.names(script)
        held = os.path.join(os.path.realpath(os.path.dirname(script)), os.path.basename(script))
        if (not names or names[0] != "System" or not script.endswith(".py") or not os.path.isfile(script)
                or os.path.realpath(script) != held or os.path.realpath(os.path.join(here, args[0])) != held):
            raise NotOrdinary()
        if self.names(here) != [] and not self.clear(here):
            raise NotOrdinary()
        if names == ["System", "tools", "recall.py"] and args[1:2] == ["search"]:
            return self.recall_search(args[2:])
        for word in args[1:]:
            self.need_value(here, word)

    def recall_search(self, args):
        words, i = 0, 0
        while i < len(args):
            word = args[i]
            i += 1
            if word.wild:
                raise NotOrdinary()
            if word in SEARCH_FLAGS or word.split("=", 1)[0] in SEARCH_VALUES and "=" in word:
                continue
            if word in SEARCH_VALUES:
                if i >= len(args) or args[i].wild or args[i].startswith("-"):
                    raise NotOrdinary()
                i += 1
            elif word.startswith("-"):
                raise NotOrdinary()
            else:
                words += 1
        if words != 1:
            raise NotOrdinary()

    def git(self, args, here):
        """git, with `-C` and no other option before the command: `-c`, `--git-dir` and the rest can make it run or read
        anything."""
        at = here
        while args[:1] in (["-C"], ["--no-pager"]):
            if args[0] == "--no-pager":
                args = args[1:]
                continue
            if len(args) < 2 or args[1].wild or not args[1]:
                raise NotOrdinary()
            at, args = os.path.realpath(os.path.join(at, args[1])), args[2:]
        if not args or args[0].wild:
            raise NotOrdinary()
        does, args = args[0], args[1:]
        names, top = self.names(at), self.repository(at)
        if names is None or (names[:1] == ["Zones"] and len(names) > 1):
            if not self.clear(at):
                raise NotOrdinary()
            held = self.names(top) if top else None
            if top and (names is None or (held is not None and len(held) > 1 and held[:2] == names[:2])):
                if does in GIT_OWN + ("status",):
                    return self.git_own(args, at, here)
            elif top not in (None, self.root):
                raise NotOrdinary()
            allowed = GIT_ROOT                        # a zone with no repository of its own is in the workspace's
        elif names[:1] == ["Wikis"]:
            allowed = GIT_WIKIS
        else:
            allowed = GIT_ROOT
            if top not in (None, self.root):
                raise NotOrdinary()                   # a repository of its own below the top folder: not known here
        if does not in allowed:
            raise NotOrdinary()
        if does in ("push", "pull", "fetch"):
            self.git_remote(at, top)
        self.git_args(does, args, at, here, allowed is GIT_WIKIS)

    def repository(self, at):
        """The folder of the repository git would work in from `at`, or None when there is none. Git passes over a `.git` that is
        not a repository, and follows one that points elsewhere: neither is read here. Nor is one above the workspace."""
        for folder in [at] + zg.parents(at):
            held = os.path.join(folder, ".git")
            if not os.path.lexists(held):
                continue
            whole = (os.path.isdir(held) and not os.path.islink(held) and os.path.isfile(os.path.join(held, "HEAD"))
                     and all(os.path.isdir(os.path.join(held, n)) for n in ("objects", "refs"))
                     and not os.path.lexists(os.path.join(held, "commondir")))
            if not whole or (folder != self.root and inside(folder, self.root)):
                raise NotOrdinary()
            return folder
        return None

    def git_remote(self, at, top):
        """git takes a word that is no remote it knows for a folder, and would bring that folder's files in or write to it. The
        remote is `origin`, and nothing of that name may stand where git would look for one."""
        for folder in {at, top or at}:
            if any(os.path.lexists(os.path.join(folder, REMOTE + end)) for end in ("", ".git", ".bundle")):
                raise NotOrdinary()

    def git_own(self, args, at, here):
        for word in args:
            if word.startswith(("--output", "--no-index", "-O")):
                raise NotOrdinary()
            self.need_value(at, word)
            self.need_value(here, word)

    def git_args(self, does, args, at, here, wikis):
        ended, message, i, remote = False, does != "commit", 0, None
        while i < len(args):
            word = args[i]
            i += 1
            if not ended and word == "--":
                ended = True
            elif not ended and does == "commit" and re.fullmatch(r"-[aq]*m", word):
                if i >= len(args) or args[i].wild:
                    raise NotOrdinary()
                message, i = True, i + 1
            elif not ended and word.startswith("-"):
                if word not in GIT_OPTIONS[does] or (wikis and does == "add"):
                    raise NotOrdinary()
            elif does in ("push", "pull", "fetch"):
                if not BRANCH_NAME.fullmatch(word) or (remote is None and word != REMOTE):
                    raise NotOrdinary()
                remote = REMOTE
            else:
                self.git_path(word, at, here)
        if not message:
            raise NotOrdinary()                       # git would open an editor

    def git_path(self, word, at, here):
        """A file or a folder given to git: from the folder git works in, and from the one the shell is in, which is where it
        puts names in the place of a wildcard."""
        if word.startswith(":") or not word:
            raise NotOrdinary()
        cut = re.search(r"[*?\[]", word)
        if cut:
            if ".." in word[cut.start():]:
                raise NotOrdinary()
            word = Word(word[:cut.start()].rpartition("/")[0] or ".")
        for base in (at, here):
            if base != self.root or word != ".":
                self.need(base, Word(word))
            elif cut:
                raise NotOrdinary()


def ordinary(event, lib, root, ctx, scope, folder):
    """(whether the whole command is ordinary work, and if not, the places a `cd` in it led the part that stopped it to)."""
    given = event.get("tool_input") or {}
    cwd = event.get("cwd") or os.getcwd()
    command = given.get("command") or given.get("cmd") or ""
    where = given.get("workdir")
    if where and (not isinstance(where, str) or os.path.realpath(os.path.join(cwd, where)) != os.path.realpath(cwd)):
        return False, set()                           # a folder of its own that the rest of the guard does not read
    if isinstance(command, list):
        words = [str(c) for c in command]
        if len(words) == 3 and os.path.basename(words[0]) in ("bash", "sh", "zsh") and words[1] in ("-c", "-lc"):
            command = words[2]
        elif not words or any(re.search(r"[*?\[$`~&|;<>(){}\n]", w) for w in words):
            return False, set()                       # nothing says whether a shell will read these
        else:
            command = [Part("")]
            command[0].words = [Word(w) for w in words]
    line = Ordinary(lib, root, ctx, scope, folder)
    try:
        line.run(command, cwd)
    except NotOrdinary:
        return False, line.reached
    return True, set()


def moved_to(event, scope):
    """The folder the call runs in, unless the session was opened there: an earlier `cd` led to it, and a command with no path in
    it reads that folder all the same. A session opened in a folder over several zones is judged there as it always was."""
    here = os.path.realpath(event.get("cwd") or os.getcwd())
    return set() if here == home_of(event) and scope["kind"] == "other" else {here}


def pre(event, lib, root, ctx, scope, folder):
    tool = event.get("tool_name")
    if tool not in READ_TOOLS and tool not in SHELL_TOOLS:
        return None
    paths, unread = tool_paths(event, lib)
    mode, cross = lib.read_guard_mode(root), lib.read_guard_cross(root)
    zone = scope["zone"] or scope["kind"]
    stop = own_folder(event, folder, tool, paths, zone, mode)
    if stop is not None:
        return stop or None
    worst, kind, what, named = ALLOW, "ok", "", False
    for path, searching in paths:
        verdict, why = judge(lib, root, ctx, scope, path, searching)
        if why == "outside":
            continue
        if not named or RANK[verdict] > RANK[worst]:
            worst, kind, what, named = verdict, why, path, True
    if tool in SHELL_TOOLS:
        fine, reached = ordinary(event, lib, root, ctx, scope, folder)
        if fine:
            worst, kind, unread = ALLOW, "ok", False
        elif worst == ALLOW:
            for path in sorted(reached | moved_to(event, scope)):
                verdict, why = judge(lib, root, ctx, scope, path, True)
                if RANK[verdict] > RANK[worst]:
                    worst, kind, what, named = verdict, why, path, True
    if worst == DENY and kind == "wall" and cross == "ask":
        worst = CONFIRM
    if worst == ALLOW and unread:
        kind = "unread"
    if not named and not unread:
        return None                    # nothing in the workspace was named
    log(folder, tool, worst, zone, what or tool, kind if kind != "ok" else "")
    if mode != "enforce" or os.environ.get("GARRICK_HEADLESS") == "1" or worst == ALLOW:
        return None
    reason = WALL_REFUSAL + (" " + SEARCH_POINTER if kind == "span" else "")
    if worst == CONFIRM:
        if codex(event):
            key = digest(what)
            if key in asked(event, folder):
                return None
            remember(event, folder, key)
            return deny_reply(reason + ASK_AGAIN, DENY)
        return deny_reply(reason, "ask")
    return deny_reply(reason, DENY)


def own_folder(event, folder, tool, paths, zone, mode):
    """The guard's own folder holds the log and the scope records: no session reads it, wherever it sits. None when
    the call names nothing in it; else {} when it is let through (warn-only, a scheduled job), or the refusal."""
    hit = [p for p, _ in paths if inside(folder, p)]
    if not hit:
        return None
    log(folder, tool, DENY, zone, hit[0], "folder")
    if mode != "enforce" or os.environ.get("GARRICK_HEADLESS") == "1":
        return {}
    return deny_reply(WALL_REFUSAL, DENY)


def codex(event):
    """A harness that cannot ask: Codex. Claude Code sets CLAUDE_PROJECT_DIR and names its own read tools."""
    return not os.environ.get("CLAUDE_PROJECT_DIR") and event.get("tool_name") not in READ_TOOLS


def asked(event, folder):
    path = os.path.join(folder, "asked", safe(event.get("session_id")) or "none")
    try:
        with open(path, encoding="utf-8") as fh:
            return {l.strip() for l in fh if l.strip()}
    except OSError:
        return set()


def remember(event, folder, key):
    path = os.path.join(folder, "asked", safe(event.get("session_id")) or "none")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(key + "\n")


def deny_reply(reason, decision):
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": decision,
                                   "permissionDecisionReason": reason}}


# ------------------------------------------------------------------ connector results


def mode_of(lib, root):
    """The connector filter's mode: `enforce` or `warn`. A settings file that is there and cannot be read is `enforce`:
    the filter cannot tell it was not On, and a result it passed unchecked cannot be taken back. The read checks keep
    `read_guard_mode()`, which reads such a file as `warn`, as before."""
    try:
        if not lib.settings_readable(root):
            return "enforce"
    except Exception:
        return "enforce"
    return lib.read_guard_mode(root)


def note_tool(folder, tool):
    """Remember the name of a connector tool the session used, and nothing else about the call. The note is a
    convenience for the check: a folder that cannot be written never stops a result being judged."""
    try:
        _note_tool(folder, tool)
    except OSError:
        pass


def _note_tool(folder, tool):
    path = os.path.join(folder, "tools-seen.json")
    try:
        with open(path, encoding="utf-8") as fh:
            seen = json.load(fh)
        seen = seen if isinstance(seen, dict) else {}
    except (OSError, ValueError):
        seen = {}
    today = time.strftime("%Y-%m-%d")
    if seen.get(tool) == today:
        return
    seen[tool] = today
    os.makedirs(folder, exist_ok=True)
    temporary = "%s.%d.tmp" % (path, os.getpid())
    with open(temporary, "w", encoding="utf-8") as fh:
        json.dump(seen, fh, sort_keys=True)
    os.replace(temporary, path)


def blocks_of(response):
    """A tool's response as a list of content blocks, whatever shape it came in; None when it has none."""
    if isinstance(response, str):
        return [{"type": "text", "text": response}]
    if isinstance(response, dict):
        if isinstance(response.get("content"), list):
            return response["content"]
        return [{"type": "text", "text": json.dumps(response, ensure_ascii=False)}]
    return response if isinstance(response, list) else None


ID_KEYS = ("id", "threadId", "messageId", "eventId", "iCalUID")
TOKEN_KEY = re.compile(r"token|cursor|page", re.I)
NUMERIC = re.compile(r"\s*[-+]?[\d.,]+\s*")


def is_results(value):
    """A list of results: not empty, and every item an object with an id of its own. An empty list is never one."""
    return (isinstance(value, list) and bool(value) and all(isinstance(i, dict) for i in value)
            and all(any(isinstance(i.get(k), (str, int)) for k in ID_KEYS) for i in value))


def has_results(value):
    """Whether a results list sits anywhere inside `value`."""
    if is_results(value):
        return True
    if isinstance(value, dict):
        return any(has_results(v) for v in value.values())
    if isinstance(value, list):
        return any(has_results(v) for v in value)
    return False


class Filter:
    """Judges a parsed connector result, failing closed. Every item of every list of objects is judged by its own
    addresses. What is left outside the kept items (the scalar fields of a container) is judged by its own
    addresses too, and a field that holds an address no zone permits is dropped. An object with no list of
    results is one result, judged whole. When anything is removed, no count stays outside the kept items."""

    def __init__(self, lib, ctx, scope, suggest, strip):
        self.lib, self.ctx, self.scope, self.suggest, self.strip = lib, ctx, scope, suggest, strip
        self.removed = []

    def permitted(self, value):
        text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
        return decide_result(self.lib, self.ctx, self.scope, self.suggest, text)

    def harmless(self, value):
        """A part with no address passes; one with addresses passes only when decide() permits them."""
        text = json.dumps(value, ensure_ascii=False)
        return not EMAIL.search(text) or self.permitted(text)

    def top(self, data):
        """The filtered tree, or None for a result removed whole."""
        if isinstance(data, list):
            return self.items(data, True)
        if is_results_free(data):
            if self.permitted(data):
                return data
            self.removed.append((result_id(data), ""))
            return None
        return self.container(data)

    def items(self, items, strict):
        kept = []
        for item in items:
            ok = self.permitted(item) if strict else self.harmless(item)
            if ok:
                kept.append(item)
            else:
                self.removed.append((result_id(item) if isinstance(item, dict) else item, ""))
        return kept

    def container(self, data):
        """A dict that holds lists of results. Each list is judged item by item. What is left over, taken as one
        more result, is judged by its own addresses: when they are not permitted, all of it goes."""
        leftover = {k: v for k, v in data.items() if not is_results(v) and not (isinstance(v, dict) and has_results(v))}
        gone = bool(leftover) and not self.harmless(leftover)
        if gone:
            self.removed.append(("fields", ""))
        new = {}
        for key, value in data.items():
            if is_results(value):
                new[key] = self.items(value, True)
            elif isinstance(value, dict) and has_results(value):
                new[key] = self.container(value)
            elif not gone:
                part = self.residue(key, value)
                if part is not DROP:
                    new[key] = part
        return new

    def residue(self, key, value):
        if isinstance(value, bool) or isinstance(value, (int, float)):
            return DROP if self.strip else value
        if isinstance(value, str):
            if self.strip and NUMERIC.fullmatch(value) and not TOKEN_KEY.search(key):
                return DROP
            if not self.harmless(value):
                self.removed.append((key, ""))
                return DROP
            return value
        if isinstance(value, dict):
            out = {}
            for k, v in value.items():
                part = self.residue(k, v)
                if part is not DROP:
                    out[k] = part
            return out
        if isinstance(value, list):
            if not value:
                return value
            out = []
            for item in value:
                part = self.residue(key, item) if not isinstance(item, (dict, list)) else self.residue_item(key, item)
                if part is not DROP:
                    out.append(part)
            return out
        return value

    def residue_item(self, key, item):
        if not self.harmless(item):
            self.removed.append((key, ""))
            return DROP
        return self.residue(key, item)


DROP = object()


def is_results_free(data):
    """A dict with no list of results anywhere in it: one object, one result."""
    return isinstance(data, dict) and not has_results(data)


def filter_tree(lib, ctx, scope, suggest, data):
    """(tree or None, removed): the data with what no zone permits taken out; None when the whole result goes."""
    first = Filter(lib, ctx, scope, suggest, False)
    tree = first.top(data)
    if not first.removed:
        return data, []
    second = Filter(lib, ctx, scope, suggest, True)
    tree = second.top(data)
    return tree, second.removed


def result_id(item):
    for key in ("id", "threadId", "messageId", "eventId", "iCalUID"):
        if isinstance(item.get(key), (str, int)):
            return item[key]
    return json.dumps(item, sort_keys=True, ensure_ascii=False)


def decide_result(lib, ctx, scope, suggest, text):
    addresses = EMAIL.findall(text)
    labels = lib.connector_labels(ctx, addresses, suggest) if addresses else None
    mine = {scope["zone"]} if scope["kind"] == "zone" and scope["zone"] else set()
    permitted = lib.decide(mine, labels, "read", ctx) == "permit"
    if not permitted:           # the log names the zone a held-back result belongs to (#674), never what it says
        LOGCTX.setdefault("held", set()).update(z for z in (labels or ()) if z not in mine and z in (ctx.get("zone_walled") or {}))
    return permitted


def load_suggest(root):
    import importlib.util
    path = os.path.join(root, "System", "skills", "intake", "intake.py")
    spec = importlib.util.spec_from_file_location("garrick_intake_for_read_guard", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.suggest


def is_error(event, response):
    return bool(event.get("is_error") or event.get("error")
                or (isinstance(response, dict) and (response.get("isError") or response.get("is_error") or response.get("error"))))


def named_elsewhere(lib, ctx, scope, text):
    """Whether `text` holds a name the Parties or People table gives to another walled zone: the full name, or the
    first word of a party's name when it is four letters or more."""
    mine = {scope["zone"]} if scope["kind"] == "zone" and scope["zone"] else set()
    walled = ctx.get("zone_walled") or {}
    zones = {}
    tags = {}
    for tag, row in (ctx.get("parties") or {}).items():
        zone = (row.get("zone") or "").strip()
        tags[tag] = zone
        name = (row.get("party") or "").strip()
        if name:
            zones.setdefault(name.casefold(), set()).add(zone)
            first = re.split(r"[\s&,]+", name)[0]
            if len(first) >= 4:
                zones.setdefault(first.casefold(), set()).add(zone)
    for person in ctx.get("people") or []:
        name = (person.get("name") or "").strip()
        if name:
            zones.setdefault(name.casefold(), set()).add(tags.get(str(person.get("party") or "").strip("`").lower(), ""))
    low = text.casefold()
    for name, where in zones.items():
        if re.search(r"(?<!\w)%s(?!\w)" % re.escape(name), low) and any(z not in mine and walled.get(z, True) for z in where):
            return True
    return False


def judge_text(lib, ctx, scope, suggest, text, error):
    """(text kept or None, removed) for one piece of text from a connector."""
    try:
        data = json.loads(text)
    except ValueError:
        data = None
    if not isinstance(data, (dict, list)):
        # Not JSON. An error's text with no address passes unless it names another walled zone's party or person.
        if error and not EMAIL.search(text):
            if named_elsewhere(lib, ctx, scope, text):
                return None, [(text, "error")]
            return text, []
        if decide_result(lib, ctx, scope, suggest, text):
            return text, []
        return None, [(text, "unparsed")]
    if isinstance(data, list) and not all(isinstance(i, dict) for i in data):
        return None, [(text, "unparsed")]
    tree, gone = filter_tree(lib, ctx, scope, suggest, data)
    if not gone:
        return text, []
    if tree is None:
        return None, gone
    return json.dumps(tree, ensure_ascii=False), gone


def judge_block(lib, ctx, scope, suggest, block, error):
    """([blocks to show], removed) for one content block. A text block, and the text of a resource block, are
    judged; a block of any other type has no text to read and passes."""
    if not isinstance(block, dict):
        return [block], []
    kind = block.get("type", "text")
    if kind == "resource" and isinstance(block.get("resource"), dict):
        res = block["resource"]
        if isinstance(res.get("text"), str):
            text, gone = judge_text(lib, ctx, scope, suggest, res["text"], error)
            if not gone:
                return [block], []
            return ([] if text is None else [dict(block, resource=dict(res, text=text))]), gone
        if res.get("blob"):
            return [], [("resource", "unparsed")]       # bytes the filter cannot read
        return [block], []
    text = block.get("text") if kind == "text" else None
    if not isinstance(text, str):
        return [block], []
    text, gone = judge_text(lib, ctx, scope, suggest, text, error)
    if not gone:
        return [block], []
    return ([] if text is None else [dict(block, text=text)]), gone


def removal_reply():
    return {"hookSpecificOutput": {"hookEventName": "PostToolUse",
                                   "updatedMCPToolOutput": [{"type": "text", "text": WALL_REFUSAL}]}}


def cannot_decide(folder, tool, zone, mode):
    """The filter cannot read the Parties table (or the intake script that matches an address), so it cannot tell which
    result belongs behind which wall. On: every result of the tool goes, and the wall sentence stands alone, once.
    Watch only: nothing is removed, and one line says it could not decide. The line names no path, party, title or
    count. A scheduled job is logged and never refused, as everywhere else."""
    log(folder, tool, "undecided", zone, tool, "no-parties")
    if mode != "enforce" or os.environ.get("GARRICK_HEADLESS") == "1":
        return None
    return removal_reply()


def failed_closed(event):
    """What the hook says when it failed on a connector result: under On, the result is removed, since a result that
    could not be judged is not one to pass. None for anything else, which goes through as it always did."""
    if event.get("hook_event_name") != "PostToolUse" or os.environ.get("GARRICK_HEADLESS") == "1":
        return None
    tool = str(event.get("tool_name") or "")
    if not tool.startswith("mcp__") or event.get("tool_response") is None:
        return None
    root, lib = open_workspace(event)
    if root is None:
        return None
    if mode_of(lib, root) != "enforce" or not lib.tool_matches(lib.connector_patterns(root), tool):
        return None
    try:
        scope = session_scope(lib, root, event, str(lib.read_guard_dir()))
    except Exception:
        scope = None
    if scope is not None and scope.get("kind") == "root":
        return None
    return removal_reply()


def failed_closed_plain(event):
    """The same answer as `failed_closed`, for when Garrick's own tools cannot be loaded (`garrick_lib` fails to import, say,
    after a half-applied update). It needs only the standard library: the settings file read as plain JSON from the
    workspace root `zone_guard` finds. A file that is there and does not read counts as On. A session opened at the root and
    a tool on neither the settings' list nor the default one go through. With no workspace root found, nothing can be known
    and the result goes through."""
    import fnmatch
    if event.get("hook_event_name") != "PostToolUse" or os.environ.get("GARRICK_HEADLESS") == "1":
        return None
    tool = str(event.get("tool_name") or "")
    if not tool.startswith("mcp__") or event.get("tool_response") is None:
        return None
    home = home_of(event)
    root = zg.workspace_root(home) if home else None
    if root is None or os.path.realpath(root) == home:
        return None
    patterns = ["mcp__*Gmail*", "mcp__*Calendar*"]
    try:
        with open(os.path.join(root, "System", "garrick-settings.json"), encoding="utf-8") as fh:
            data = json.load(fh)
        if not isinstance(data, dict):
            raise ValueError("not an object")
        if data.get("read-guard") != "enforce":
            return None
        listed = data.get("connector-tools")
        if isinstance(listed, list) and listed and all(isinstance(p, str) and p.strip() for p in listed):
            patterns = [p.strip() for p in listed]
    except FileNotFoundError:
        return None
    except (OSError, ValueError):
        pass                                                  # there and unreadable: On, with the default list
    if any(fnmatch.fnmatchcase(tool.lower(), p.lower()) for p in patterns):
        return removal_reply()
    return None


def post(event, lib, root, ctx, scope, folder):
    tool = str(event.get("tool_name") or "")
    if not tool.startswith("mcp__"):
        return None
    note_tool(folder, tool)
    if not lib.tool_matches(lib.connector_patterns(root), tool) or scope["kind"] == "root":
        return None
    response = event.get("tool_response")
    if response is None:
        return None
    mode = mode_of(lib, root)
    zone = scope["zone"] or scope["kind"]
    if lib.connector_filter_problem(root, ctx):
        return cannot_decide(folder, tool, zone, mode)
    try:
        suggest = load_suggest(root)
    except Exception:
        return cannot_decide(folder, tool, zone, mode)
    blocks = blocks_of(response)
    error = is_error(event, response)
    extra = response.get("structuredContent") if isinstance(response, dict) else None
    if blocks is None:
        removed, out = [("unparsed", "unparsed")], []
    else:
        removed, out = [], []
        for block in blocks:
            got, gone = judge_block(lib, ctx, scope, suggest, block, error)
            out.extend(got)
            removed.extend(gone)
        if extra is not None and isinstance(response.get("content"), list):
            text = extra if isinstance(extra, str) else json.dumps(extra, ensure_ascii=False)
            removed.extend(judge_block(lib, ctx, scope, suggest, {"type": "text", "text": text}, error)[1])
    if not removed:
        log(folder, tool, ALLOW, zone, tool)
        return None
    for what, kind in removed:
        log(folder, tool, DENY, zone, what, kind)
    if mode != "enforce" or os.environ.get("GARRICK_HEADLESS") == "1":
        return None
    out.append({"type": "text", "text": WALL_REFUSAL})
    return {"hookSpecificOutput": {"hookEventName": "PostToolUse", "updatedMCPToolOutput": out}}


# ------------------------------------------------------------------ the hook


def handle(event):
    stage = event.get("hook_event_name")
    if stage not in ("SessionStart", "PreToolUse", "PostToolUse"):
        return None
    root, lib = open_workspace(event)
    if root is None:
        return None
    folder = str(lib.read_guard_dir())
    if stage == "SessionStart":
        record_scope(lib, root, event, folder)
        return None
    scope = session_scope(lib, root, event, folder)
    LOGCTX.clear()
    LOGCTX.update(root=root, lib=lib, scope=scope or {}, session=digest(event.get("session_id")) if event.get("session_id") else "")
    if scope is None:
        return failed_closed(event) if stage == "PostToolUse" else None
    if stage == "PostToolUse":
        # The tools seen are noted for every session, the root's too, so the check can name one on no list.
        return post(event, lib, root, lib.load_context(root), scope, folder)
    if scope["kind"] == "root":
        if event.get("tool_name") not in READ_TOOLS and event.get("tool_name") not in SHELL_TOOLS:
            return None
        paths, _ = tool_paths(event, lib)
        stop = own_folder(event, folder, event.get("tool_name"), paths, "root", lib.read_guard_mode(root))
        return stop or None
    return pre(event, lib, root, lib.load_context(root), scope, folder)


def answer(event):
    """The guard's reply to one event, or None: what handle() says, and on any error what the error path says."""
    try:
        return handle(event)
    except Exception:
        # A broken guard must not stop work: the call goes through, and the log says so.
        try:
            import garrick_lib
            log(str(garrick_lib.read_guard_dir()), event.get("tool_name") or event.get("hook_event_name"), "error", "", "error")
        except Exception:
            pass
        try:
            return failed_closed(event)
        except Exception:
            try:
                return failed_closed_plain(event)
            except Exception:
                return None


# ------------------------------------------------------------------ the deadline (#919)

# How long a call may wait for the guard, in seconds from STARTED: under Watch the guard only logs, so a call never waits
# more than a second; under On it waits up to four, under the assistant's five. GIVE_UP is when the guard stops waiting,
# which under Watch leaves time to answer and write the log line inside the second. A settings file that is there and does
# not read, or one not read in time, counts as On: the guard waits the longer time rather than let a call through early.
DEADLINE = {"watch": 1.0, "enforce": 4.0}
GIVE_UP = {"watch": DEADLINE["watch"] - 0.2, "enforce": DEADLINE["enforce"]}
HARNESS = 5.0                   # the time limit the registration gives the hook: past it, nobody waits for an answer
LOG_WAIT = 0.15                 # the most the timed-out line may hold the hook's end, on a disk that does not answer: the reply is already out
TIMED_OUT = "timed out"


def guard_dir_plain():
    """garrick_lib.read_guard_dir(), with the standard library only: the timed-out path never imports the workspace's library."""
    jobs = os.environ.get("GARRICK_JOBS_DIR")
    if jobs:
        return os.path.join(os.path.dirname(os.path.expanduser(jobs).rstrip(os.sep) or os.sep), "garrick-read-guard")
    if sys.platform == "darwin":
        return os.path.join(os.path.expanduser("~"), "Library", "Logs", "garrick-read-guard")
    return os.path.join(os.path.expanduser("~"), ".local", "state", "garrick-read-guard")


def mode_plain(event):
    """`watch` or `enforce` for the deadline, from the settings file read as plain JSON. `enforce` when the file says so, or is
    there and does not read; `watch` for a scheduled job, which is never refused, and where no workspace is found."""
    if os.environ.get("GARRICK_HEADLESS") == "1":
        return "watch"
    home = home_of(event)
    root = zg.workspace_root(home) if home else None
    if root is None:
        return "watch"
    try:
        with open(os.path.join(root, "System", "garrick-settings.json"), encoding="utf-8") as fh:
            data = json.load(fh)
    except FileNotFoundError:
        return "watch"
    except (OSError, ValueError):
        return "enforce"
    if not isinstance(data, dict):
        return "enforce"
    return "enforce" if data.get("read-guard") == "enforce" else "watch"


class Plain(threading.Thread):
    """Beside the child, with the standard library only: the mode, for which deadline applies, and the answer a late
    connector result gets, `failed_closed_plain()`'s. Either may not come in time on a disk that does not answer."""

    def __init__(self, event):
        super().__init__(daemon=True)
        self.event, self.mode, self.late, self.done = event, None, None, False

    def run(self):
        try:
            self.mode = mode_plain(self.event)
        except Exception:
            self.mode = "enforce"
        try:
            self.late = failed_closed_plain(self.event)
        except Exception:
            self.late = None
        self.done = True

    def give_up(self):
        return GIVE_UP["watch" if self.mode == "watch" else "enforce"]

    def late_reply(self):
        """What a call the guard gave up on gets: nothing for a read or a session start, which go on as when the assistant
        stops a hook; for a mail or calendar result, the removal under On. Not known in time: removed, as under On. Under
        Watch nothing is ever removed, whatever moment the guard gave up at."""
        event = self.event
        if self.mode == "watch":
            return None
        if event.get("hook_event_name") != "PostToolUse" or os.environ.get("GARRICK_HEADLESS") == "1":
            return None
        if not str(event.get("tool_name") or "").startswith("mcp__") or event.get("tool_response") is None:
            return None
        if self.done:
            return self.late
        return removal_reply()


def log_late(event, decision):
    """The line for a call the guard gave up on, from what the event holds: no zone, no path, no workspace library, and at
    most LOG_WAIT spent on a disk that does not answer."""
    def write():
        LOGCTX.clear()
        LOGCTX.update(session=digest(event.get("session_id")) if event.get("session_id") else "")
        what = event.get("tool_name") or event.get("hook_event_name")
        log(guard_dir_plain(), what, decision, "", what)
    writer = threading.Thread(target=write, daemon=True)
    writer.start()
    writer.join(LOG_WAIT)


def child_answer(event, write_end):
    """In the child: work out the reply and hand it to the parent, then leave without running anything of the parent's."""
    status = 1
    try:
        # Should the parent be stopped before it stops this child, the child ends itself at the assistant's own limit:
        # SIGALRM's default action ends the process even in the middle of a slow call, with no Python handler to wait for.
        left = STARTED + HARNESS - time.monotonic()
        if left <= 0:
            os._exit(1)
        signal.signal(signal.SIGALRM, signal.SIG_DFL)
        signal.setitimer(signal.ITIMER_REAL, left)
        quiet = os.open(os.devnull, os.O_RDWR)
        for fd in (0, 1, 2):                          # the assistant waits for the hook's output to close: only the parent holds it
            os.dup2(quiet, fd)
        reply = answer(event)
        data = b"=" + json.dumps(reply, ensure_ascii=False).encode("utf-8")
        view = memoryview(data)
        while view:
            view = view[os.write(write_end, view):]
        status = 0
    except BaseException:
        pass
    finally:
        os._exit(status)


def collect(read_end, plain):
    """The child's bytes, or None when the deadline came first. At the deadline the pipe is read once more without waiting,
    so an answer already written is taken, not dropped."""
    chunks = []
    while True:
        left = STARTED + plain.give_up() - time.monotonic()
        if left <= 0:
            return drain(read_end, chunks)
        try:
            ready, _, _ = select.select([read_end], [], [], min(left, 0.05))
        except InterruptedError:
            continue
        if ready:
            chunk = os.read(read_end, 65536)
            if not chunk:
                return b"".join(chunks)
            chunks.append(chunk)


def drain(read_end, chunks):
    """What is already in the pipe, without waiting: the whole answer when the child has written it and closed its end,
    else None."""
    while True:
        try:
            ready, _, _ = select.select([read_end], [], [], 0)
        except InterruptedError:
            continue
        if not ready:
            return None
        chunk = os.read(read_end, 65536)
        if not chunk:
            return b"".join(chunks)
        chunks.append(chunk)


def within_deadline(event):
    """(reply, after): answer(event), from a child process the guard stops at the deadline, and what is left to do once the
    reply is out, the line for a call the guard gave up on, or None. Where a child cannot be started, the work runs here
    with no deadline, as it did before."""
    if not hasattr(os, "fork"):
        return answer(event), None
    try:
        read_end, write_end = os.pipe()
        pid = os.fork()
    except OSError:
        return answer(event), None
    if pid == 0:
        os.close(read_end)
        child_answer(event, write_end)
    os.close(write_end)
    plain = Plain(event)
    plain.start()
    got = collect(read_end, plain)
    if got is None:
        try:
            os.kill(pid, signal.SIGKILL)
        except OSError:
            pass
        try:
            os.waitpid(pid, os.WNOHANG)
        except OSError:
            pass
        return plain.late_reply(), lambda: log_late(event, TIMED_OUT)
    try:
        os.waitpid(pid, 0)
    except OSError:
        pass
    if got.startswith(b"="):
        try:
            return json.loads(got[1:].decode("utf-8")), None
        except ValueError:
            pass
    # The child ended with no answer: as for any error, a read goes through and a connector result is judged by the file alone.
    plain.join(max(0.0, STARTED + plain.give_up() - time.monotonic()))
    return plain.late_reply(), lambda: log_late(event, "error")


def main():
    if sys.argv[1:] == ["--check"]:
        return check()
    try:
        event = json.load(sys.stdin)
    except Exception:
        return 0
    if not isinstance(event, dict):
        event = {}
    try:
        reply, after = within_deadline(event)
    except Exception:
        # The deadline's own machinery failed (a thread, the pipe, the wait): the answer any error gets, with the standard
        # library only, so under On a mail or calendar result is removed and a read goes through, as before the deadline.
        try:
            reply = failed_closed_plain(event)
        except Exception:
            reply = None
        after = lambda: log_late(event, "error")
    if reply:                   # the reply goes out first, so a slow log line never holds a removal past the assistant's limit
        print(json.dumps(reply, ensure_ascii=False))
        sys.stdout.flush()
    if after:
        try:
            after()
        except Exception:
            pass                # the reply is out: a log line that fails never changes the exit
    return 0


# ------------------------------------------------------------------ --check


def hook_path(word):
    """The full path a hook command word names, or None. One reader of a hook path, written alike in settings_guard.py, update.py
    and here (the hooks stay self-contained: #670): the shell's `$HOME`, `${HOME}` and `~` expand, any other variable the same
    way, and a word that is still not a full path is dropped."""
    path = os.path.expanduser(os.path.expandvars(word))
    return path if os.path.isabs(path) else None


def registered(path, wants):
    """Problems with the read guard's hooks in the settings file at `path`. `wants` is [(event, [tools])]."""
    shown = path.replace(os.path.expanduser("~"), "~", 1)
    try:
        with open(path) as fh:
            hooks = json.load(fh).get("hooks") or {}
    except FileNotFoundError:
        return ["%s does not exist" % shown]
    except (OSError, ValueError, AttributeError):
        return ["%s is not readable JSON with a hooks block" % shown]
    problems = []
    for event, tools in wants:
        entries = hooks.get(event) or []
        covered = set()
        for entry in entries if isinstance(entries, list) else []:
            if not isinstance(entry, dict):
                continue
            for hook in entry.get("hooks") or []:
                command = hook.get("command", "") if isinstance(hook, dict) else ""
                try:
                    words = shlex.split(command)
                except ValueError:
                    words = command.split()
                scripts = [hook_path(w) or "" for w in words if w.endswith("read_guard.py")]
                if scripts and all(os.path.isfile(s) for s in scripts):
                    covered |= {t for t in tools if zg.matches(str(entry.get("matcher") or ""), t)}
        missed = [t for t in tools if t not in covered]
        if missed:
            problems.append("%s: no read guard on %s for %s" % (shown, event, ", ".join(missed) or "any tool"))
    return problems


def assistants(home):
    """Each assistant with a folder in `home`: (name, folder, settings file, what the read guard needs there). `wants` is
    [(event, matcher, [tools the matcher must cover])]; `check_lines()` reads it and `register()` writes it."""
    return (("Claude Code", os.path.join(home, ".claude"), "settings.json",
             [("SessionStart", "", ["startup"]), ("PreToolUse", "|".join(READ_TOOLS + ("Bash",)), list(READ_TOOLS) + ["Bash"]),
              ("PostToolUse", "mcp__.*", ["mcp__claude_ai_Gmail__search_threads"])]),
            ("Codex", os.path.join(home, ".codex"), "hooks.json",
             [("SessionStart", "", ["startup"]), ("PreToolUse", "Bash", ["Bash"])]))


def check_lines(home=None):
    """(lines, ok) for the read guard: one line for each assistant found. The zone guard's --check prints these
    beside its own; they never change its exit code, since the read guard is optional."""
    home = home or os.path.expanduser("~")
    lines, ok = [], True
    for name, folder, settings, wants in assistants(home):
        if not os.path.isdir(folder):
            continue
        problems = registered(os.path.join(folder, settings), [(e, tools) for e, _, tools in wants])
        if problems:
            ok = False
            lines.append("%s: the read guard is not registered. %s." % (name, "; ".join(problems)))
        else:
            lines.append("%s: the read guard is registered on %s." % (name, " and ".join(e for e, _, _ in wants)))
    return lines, ok


class RegisterError(Exception):
    """Why the hooks could not be registered or taken out; `kind` says which of the ways it went wrong."""

    def __init__(self, kind, text):
        super().__init__(text)
        self.kind = kind


def _runs_us(hook):
    command = hook.get("command", "") if isinstance(hook, dict) else ""
    try:
        words = shlex.split(command)
    except ValueError:
        words = command.split()
    return any(w.endswith("read_guard.py") for w in words)


def register(script, home=None, install=True):
    """Put the read guard in each assistant's hooks, or take it out (`install` false), the way extras/hooks/README.md
    says to by hand: for each assistant with a folder in `home`, the events and matchers of `assistants()`, run with
    `python3 <script>`. Every other hook is kept as it is, and an entry of ours that points anywhere is replaced.
    A settings file that does not read is never changed. Returns the assistants it wrote to, by name. Raises
    RegisterError: `none` when no assistant has a folder, `script` when the hook file is not there, `read` when a
    settings file does not read or its hooks are not in the shape the assistant keeps them, `write` when one cannot be written."""
    home = home or os.path.expanduser("~")
    found = [a for a in assistants(home) if os.path.isdir(a[1])]
    if not found:
        raise RegisterError("none", "no Claude Code or Codex folder in %s" % home)
    if install and not os.path.isfile(script):
        raise RegisterError("script", "%s is not there" % script)
    command = "python3 %s" % shlex.quote(script)
    plans = []
    for name, folder, settings, wants in found:
        path = os.path.join(folder, settings)
        try:
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
        except FileNotFoundError:
            if not install:
                continue                # nothing to take out of a file that is not there
            data = {}
        except (OSError, ValueError) as exc:
            raise RegisterError("read", "%s does not read: %s" % (path, exc))
        if not isinstance(data, dict) or not isinstance(data.get("hooks", {}), dict):
            raise RegisterError("read", "%s has a hooks block that is not an object" % path)
        table = data.setdefault("hooks", {})
        for event, matcher, _ in wants:
            entries = table.get(event, [])
            if not isinstance(entries, list):
                raise RegisterError("read", "%s has hooks.%s that is not a list" % (path, event))
            keep = []
            for entry in entries:
                if isinstance(entry, dict) and isinstance(entry.get("hooks"), list):
                    rest = [h for h in entry["hooks"] if not _runs_us(h)]
                    if len(rest) != len(entry["hooks"]):
                        if rest:
                            keep.append(dict(entry, hooks=rest))
                        continue
                keep.append(entry)
            if install:
                entry = {"hooks": [{"type": "command", "command": command, "timeout": 5}]}
                if matcher:
                    entry = dict(entry, matcher=matcher)
                keep.append(entry)
            if keep:
                table[event] = keep
            else:
                table.pop(event, None)
        if not table:
            data.pop("hooks", None)
        plans.append((name, path, data))
    done = []
    for name, path, data in plans:
        try:
            target = os.path.realpath(path)             # a settings file linked into a dotfiles folder stays a link
            os.makedirs(os.path.dirname(target), exist_ok=True)
            temporary = "%s.%d.tmp" % (target, os.getpid())
            with open(temporary, "w", encoding="utf-8") as fh:
                json.dump(data, fh, indent=2)
                fh.write("\n")
            try:
                shutil.copymode(target, temporary)      # and keeps the mode it had
            except OSError:
                pass
            os.replace(temporary, target)
        except OSError as exc:
            raise RegisterError("write", "%s could not be written: %s" % (path, exc))
        done.append(name)
    return done


def check():
    lines, ok = check_lines()
    for line in lines or ["Neither Claude Code nor Codex is set up for this user, so the read guard runs nowhere."]:
        print(line)
    return 0 if ok and lines else 1


if __name__ == "__main__":
    sys.exit(main())
