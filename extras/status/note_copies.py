"""note_copies.py: a note's draft copy, as every part of Garrick reads it (#994).

A remote connection may copy a note and change the copy, and the owner settles it at the Mac: *Replace the original*, or *Discard the copy*.
Here is what page_action.py, live.py and the remote extra must say alike:

    note()       the note at a path of a zone, or `No` with why it may not be copied, edited or written over: an allow list, by what
                 the file is (its place, its spelling on the disk, its links, its frontmatter and headings) and not only by its name
    copies()     the open copies of a zone, by the `revises:` that Garrick writes in each
    draft()      the text of a new copy;   settled()  the text of the original once a copy replaced it
    edited()     a note's text with one passage, or all its words, put in place of others
    differences()   the two texts, as rows that say what was taken out and what was put in

The mark and the `revises:` in a file say what the file says of itself: they are shown, and they prove nothing. Whether a connection made a
note is the remote extra's own record (extras/remote/tools/made.py). Nothing here writes. Standard library only, 3.9 or later.

    python3 note_copies.py          the remote extra asks this way, as it loads none of the workspace's code into the service: {"zone": the
                                    zone's folder, "file": the path from it} as JSON on stdin, and facts() as JSON on stdout; or
                                    {"workspace", "paths"}, and linked() of each
"""

from __future__ import annotations

import datetime
import difflib
import hashlib
import json
import os
import re
import stat
import subprocess
import sys
import unicodedata
from pathlib import Path
from typing import Dict, List, NamedTuple, Optional, Tuple

MOST = 20000                    # characters a note may have to be copied, and an edited one may have: what can be copied can be rewritten whole
MOST_SHOWN = 200000             # characters of a text the settle screen compares
MOST_ROWS = 400                 # rows of differences it shows
AROUND = 1                      # unchanged paragraphs shown beside a change
COPY_NAME = re.compile(r"(.+)-v([1-9]\d{0,3})\.md\Z", re.S)
SHA = re.compile(r"[0-9a-f]{64}\Z")
MARK = re.compile(r"> Written remotely by [^\n]*(?:\n|\Z)")           # marks.WRITTEN's line, as intake.note_text writes it
DAY = re.compile(r" on \d{4}-\d\d-\d\d(?=\.)")
STATE = re.compile(r"(?mi)^[ \t]{0,3}#{1,6}[ \t]+(?:State of play|Resume here)\b")
INSTRUCTIONS = re.compile(r"(?:(?:agents|claude|gemini)(?:[.\-_ ].*)?|(?:rules|copilot-instructions|skill|context|names)(?:\..*)?)\.md\Z", re.I)
OWN_KEYS = ("kind", "via", "created", "revises", "revises_text", "review", "aliases", "from-owner", "destination", "revised")
HELD_TYPES = ("project", "thread", "zone", "hub", "question", "area")

THREAD_NOTE = "That is the note of a thread or a project. A checkpoint adds to it, and a wrap changes its Resume here block."
TODO = "That is the Todo list. todo-edit changes a line of it."
RULES = "That file holds instructions for an assistant. The owner changes it at the Mac."
RAW = "That is a record, kept as it came. Add a note with what is to be corrected."
SOURCES = "That is material the project received, kept as it came. Add a note about it instead."
DELIVERABLES = "That is finished work of the project. The owner changes it at the Mac. Add a note with the change instead."
WIKI = "That page is not a note of a zone. A connection cannot write there."
KIND = "Only a note in Markdown can be copied or edited."
PLACE = "A file in that place cannot be copied or edited from here."
LINK = "That file is a link, or is reached through one, so it cannot be copied or edited."
GONE = "That note is not there any more."
BROKEN = "That note's text cannot be read as it is, so it cannot be copied or edited."
NAMED = "That note's name cannot be written in a draft, so it cannot be copied. The owner can rename it at the Mac."
LONG = "That note is longer than %d characters, so it cannot be copied. Add a note with the change instead." % MOST

PLACES = {"raw": RAW, "sources": SOURCES, "deliverables": DELIVERABLES}
CLOSED = ("archive", "inbox", "files", "templates", "generated", "questions")


class No(Exception):
    """Why a file is not one of these notes, in words for the person who asked."""


class Note(NamedTuple):
    path: Path
    rel: str                    # from the zone
    data: bytes
    front: Optional[str]        # the lines between the two ---, or None when the note has none
    body: str                   # all that follows them

    @property
    def sha(self) -> str:
        return digest(self.data)


def digest(data: bytes) -> str:
    """What identifies a text: the hash of the file as it is on disk."""
    return hashlib.sha256(data).hexdigest()


def fold(name: str) -> str:
    return unicodedata.normalize("NFC", name).casefold()


def split(text: str) -> Tuple[Optional[str], str]:
    """(the frontmatter's lines, what follows). Raises No for frontmatter that opens and does not close."""
    m = re.match(r"---[ \t]*\r?\n", text)
    if not m:
        return None, text
    end = re.compile(r"(?m)^---[ \t]*(?:\r?\n|\Z)").search(text, m.end())
    if not end:
        raise No(BROKEN)
    return text[m.end():end.start()], text[end.end():]


def join(front: Optional[str], body: str) -> str:
    if front is None:
        return body
    return "---\n%s%s---\n%s" % (front, "" if not front or front.endswith("\n") else "\n", body)


ESCAPED = re.compile(r"\\(?:u([0-9a-fA-F]{4})|(.))", re.S)


def plain(m) -> str:
    """What one escape of a quoted value stands for: a character by its number, or the character after the backslash."""
    return chr(int(m.group(1), 16)) if m.group(1) else m.group(2)


def keys(front: Optional[str]) -> Dict[str, str]:
    """The one-line values of the frontmatter's top keys, without their quotes. A key written twice has no value: it is not to be believed."""
    out: Dict[str, str] = {}
    twice = set()
    for line in (front or "").splitlines():
        m = re.match(r"[\"']?([A-Za-z][\w -]*?)[\"']?[ \t]*:(?:[ \t]+(.*))?$", line)
        if not m:
            continue
        key, value = m.group(1).casefold(), (m.group(2) or "").strip()
        if key in out:
            twice.add(key)
        if len(value) > 1 and value[0] == value[-1] and value[0] in "\"'":
            value = ESCAPED.sub(plain, value[1:-1]) if value[0] == '"' else value[1:-1].replace("''", "'")
        out[key] = value
    for key in twice:
        out[key] = ""
    return out


def without(front: Optional[str], names) -> str:
    """The frontmatter's lines without these keys, each with the lines that belong to it."""
    out, dropping = [], False
    for line in (front or "").splitlines():
        m = re.match(r"[\"']?([A-Za-z][\w -]*?)[\"']?[ \t]*:(?:[ \t]|$)", line)
        if m:
            dropping = m.group(1).casefold() in names
        elif line and not line[0].isspace() and not line.startswith(("-", "#")):
            dropping = False
        if not dropping:
            out.append(line)
    return "".join(line + "\n" for line in out)


def quoted(value: str) -> str:
    return '"%s"' % " ".join(str(value).split()).replace("\\", "\\\\").replace('"', '\\"')


def exactly(name: str) -> str:
    """A file's name as a quoted value that reads back as the same name: every space stays, and what would end the line or be lost in it (a tab,
    a control character, a line separator) is written by its number."""
    return '"%s"' % "".join("\\u%04x" % ord(c) if unicodedata.category(c) in ("Cc", "Zl", "Zp") else "\\" + c if c in '\\"' else c for c in name)


# ---- what the file is -------------------------------------------------------------------------------------------------

def walked(zone: Path, rel: str) -> Path:
    """The file at `rel`, its every step a real folder and spelled as the disk spells it. Raises No."""
    if not isinstance(rel, str) or not rel or len(rel) > 1000 or "\\" in rel or "\0" in rel or "\n" in rel or rel.startswith("/"):
        raise No(PLACE)
    parts = rel.split("/")
    if any(p in ("", ".", "..") for p in parts):
        raise No(PLACE)
    here = Path(zone)
    for n, part in enumerate(parts):
        try:
            names = os.listdir(str(here))
        except OSError:
            raise No(GONE)
        if part not in names:                       # another case, another form of an accent: not the file's name
            raise No(GONE)
        here = here / part
        try:
            st = os.lstat(str(here))
        except OSError:
            raise No(GONE)
        if stat.S_ISLNK(st.st_mode):
            raise No(LINK)
        if n < len(parts) - 1 and not stat.S_ISDIR(st.st_mode):
            raise No(GONE)
    if not stat.S_ISREG(st.st_mode):
        raise No(PLACE)
    if st.st_nlink != 1:
        raise No(LINK)
    return here


def spelled(zone: Path, rel: str) -> str:
    """A path that git gave, as the disk spells it: git on a Mac writes an accent as one character, and the disk keeps the form the file was made with."""
    here, out = Path(zone), []
    for part in rel.split("/"):
        try:
            names = os.listdir(str(here))
        except OSError:
            names = []
        nfc = unicodedata.normalize("NFC", part)
        out.append(part if part in names else next((n for n in names if unicodedata.normalize("NFC", n) == nfc), part))
        here = here / out[-1]
    return "/".join(out)


def placed(rel: str) -> None:
    """Raises No for a path whose place or name says that it is no plain note of a project or a thread."""
    parts = rel.split("/")
    low = [fold(p) for p in parts]
    if low[-1] == "todo.md":
        raise No(TODO)
    for p in low[:-1]:
        if p in PLACES:
            raise No(PLACES[p])
    if not parts[-1].endswith(".md"):
        raise No(KIND)
    if INSTRUCTIONS.match(low[-1]):
        raise No(RULES)
    if len(parts) < 2 or any(p.startswith((".", "_")) for p in parts) or any(p in CLOSED for p in low[:-1]):
        raise No(PLACE)
    if low[-1] == low[-2] + ".md":
        raise No(THREAD_NOTE)


def is_thread_note(front: Optional[str], body: str) -> bool:
    """A hub or a thread's note, by what it holds, whatever its name."""
    return keys(front).get("type", "").casefold() in HELD_TYPES or bool(STATE.search(body))


def note(zone: Path, rel: str, most: Optional[int] = None) -> Note:
    """The note at `rel` of the zone. Raises No with why it is not one that can be copied, edited or written over."""
    zone = Path(zone)
    if not isinstance(rel, str):
        raise No(PLACE)
    placed(rel)
    path = walked(zone, rel)
    try:
        fd = os.open(str(path), os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
        with os.fdopen(fd, "rb") as f:
            st = os.fstat(f.fileno())
            if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1:
                raise No(LINK)
            data = f.read()
    except OSError:
        raise No(GONE)
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise No(BROKEN)
    if "\0" in text or text.startswith("\ufeff"):
        raise No(BROKEN)
    if most is not None and len(text) > most:
        raise No(LONG)
    front, body = split(text)
    if is_thread_note(front, body):
        raise No(THREAD_NOTE)
    return Note(path, rel, data, front, body)


# ---- the copies ---------------------------------------------------------------------------------------------------------

def revises(front: Optional[str]) -> str:
    """The file name a copy says it revises, or "": only a plain name, of a file beside it, in a note a remote connection wrote."""
    k = keys(front)
    name = k.get("revises", "")
    if not name.endswith(".md") or name.startswith((".", "_")) or any(c in name for c in "/\\\0") or not k.get("via", "").startswith("remote:"):
        return ""
    return name


def head_of(path: Path) -> Optional[str]:
    """The frontmatter of a file, read from its first part alone. None when it has none."""
    try:
        fd = os.open(str(path), os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
        with os.fdopen(fd, "rb") as f:
            if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):
                return None
            data = f.read(8192)
            try:
                return split(data.decode("utf-8", "replace"))[0]
            except No:                              # a long frontmatter: the rest of the file closes it, or nothing does
                return split((data + f.read()).decode("utf-8", "replace"))[0]
    except (OSError, No):
        return None


def copies_in(folder: Path) -> List[Tuple[str, str]]:
    """[(the copy's file name, the name of the note it revises)] of one folder, sorted. Only a file named as Garrick names a copy is opened."""
    out = []
    try:
        names = sorted(os.listdir(str(folder)))
    except OSError:
        return []
    for name in names:
        if COPY_NAME.match(name) and not name.startswith((".", "_")):
            of = revises(head_of(Path(folder) / name))
            if of and of != name:
                out.append((name, of))
    return out


def copies(zone: Path) -> List[Tuple[str, str]]:
    """[(the copy, the note it revises)] of a zone, as paths from the zone."""
    zone, out = Path(zone), []
    for here, dirs, files in os.walk(str(zone)):
        dirs[:] = sorted(d for d in dirs if not d.startswith((".", "_")) and fold(d) not in CLOSED and fold(d) not in PLACES)
        if any(COPY_NAME.match(f) for f in files):
            base = os.path.relpath(here, str(zone)).replace(os.sep, "/")
            for name, of in copies_in(Path(here)):
                out.append(("%s/%s" % (base, name), "%s/%s" % (base, of)))
    return [c for c in out if not c[0].startswith("./")]


def copy_of(note_path: Path) -> str:
    """The file name of the open copy of a note, or ""."""
    return next((c for c, of in copies_in(Path(note_path).parent) if of == Path(note_path).name), "")


DRAFT_OF = 'This is a draft that revises "%s". That note counts until the owner settles the draft at the Mac.'
HAS_DRAFT = 'A newer draft of this note exists: "%s". This note counts until the owner settles the draft at the Mac.'


def linked(ws: Path, path: str) -> str:
    """What a search result or a read says of a note that has an open draft, or that is one, or "". Both lie in one folder, so in one zone."""
    parts = str(path).split("/")
    if len(parts) < 4 or parts[0] != "Zones" or ".." in parts or not parts[-1].endswith(".md"):
        return ""
    full = Path(ws) / path
    of = revises(head_of(full)) if COPY_NAME.match(parts[-1]) else ""
    newer = "" if of else copy_of(full)
    return DRAFT_OF % " ".join(of[:-3].split())[:120] if of else HAS_DRAFT % " ".join(newer[:-3].split())[:120] if newer else ""


def free_name(note_path: Path) -> str:
    """`<name>-v2.md`, or the next number that is free in its folder."""
    m = COPY_NAME.match(note_path.name)
    stem, n = (m.group(1), int(m.group(2)) + 1) if m else (note_path.name[:-3], 2)
    taken = {fold(x) for x in os.listdir(str(note_path.parent))}
    while fold("%s-v%d.md" % (stem, n)) in taken:
        n += 1
    return "%s-v%d.md" % (stem, max(2, n))


def look(zone: Path, rel: str) -> dict:
    """An open copy and its original as they are now: {"copy": Note, "original": Note or None, "to": the original's path, "why": why
    there is no original that could be replaced, "changed": whether the original is another text than the one that was copied}. Raises No when
    `rel` is no open copy."""
    copy = note(zone, rel)
    of = revises(copy.front)
    if not of or not COPY_NAME.match(copy.path.name) or of == copy.path.name:
        raise No("That note is not a draft copy.")
    to = rel.rsplit("/", 1)[0] + "/" + of
    try:
        original, why = note(zone, to), ""
        if revises(original.front) == copy.path.name:
            raise No(PLACE)
    except No as e:
        original, why = None, str(e)
    base = keys(copy.front).get("revises_text", "")
    return {"copy": copy, "original": original, "to": to, "why": why, "changed": original is not None and original.sha != base}


def row(zone: Path, rel: str) -> dict:
    """One open copy as the Context tab lists it (view_context's COPY): names, its place, who made it and what became of the original."""
    got = look(zone, rel)
    parts = rel.split("/")[:-1]
    place = parts[:1] + ([parts[2]] if len(parts) > 2 and parts[1] == "Threads" else [])
    return {"zone": Path(zone).name, "file": rel, "name": got["copy"].path.stem, "original": Path(got["to"]).stem, "place": " \u00b7 ".join(place),
            "by": maker(got["copy"]), "state": "gone" if got["original"] is None else "changed" if got["changed"] else "same", "created": day_of(got["copy"])}


def day_of(copy: Note) -> str:
    """The day the draft was made, as its frontmatter records it, or "" when that is no date."""
    day = keys(copy.front).get("created", "")[:10]
    try:
        return day if re.fullmatch(r"\d{4}-\d\d-\d\d", day) and datetime.date.fromisoformat(day) else ""
    except ValueError:
        return ""


def maker(copy: Note) -> str:
    """The name of the connection that made a copy, as its frontmatter says it."""
    return keys(copy.front).get("via", "")[len("remote:"):].strip()


# ---- the zone's history ----------------------------------------------------------------------------------------------------

def git(zone: Path, *args, env=None) -> Optional[bytes]:
    """What one git command of the zone prints, as it prints it, or None when it fails. Paths are taken as they are, never as patterns."""
    if env is None:
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_") or k in ("GIT_CONFIG_GLOBAL", "GIT_CONFIG_NOSYSTEM")}
    try:
        done = subprocess.run(["git", "-C", str(zone), "--literal-pathspecs"] + list(args), env=env, stdin=subprocess.DEVNULL,
                              capture_output=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout if done.returncode == 0 else None


def saved(zone: Path, rel: str, env=None) -> bool:
    """Whether the zone's history holds the file, exactly as it is on disk. A git that cannot answer counts as a no."""
    return bool(git(zone, "ls-files", "--error-unmatch", "--", rel, env=env)) \
        and git(zone, "status", "--porcelain", "--ignored", "--", rel, env=env) == b""


def added_by(zone: Path, rel: str, env=None) -> str:
    """The commit that last put a file at this path, or "". A rename counts as one: what stands there came with it."""
    said = git(zone, "log", "-1", "--full-history", "--no-renames", "--diff-filter=A", "--format=%H", "--", rel, env=env)
    return (said or b"").decode("ascii", "replace").strip()


def facts(zone, rel, text=None, passage=None) -> dict:
    """What the remote extra needs to know of one file: {"why": why it is no note to copy or edit, or "", "sha", "long", "copy": whether it is
    a draft copy, "open": the file name of its open copy, "saved", "added", "created", "remote", "edit": why `text` could not be put in, or ""}."""
    try:
        n = note(Path(zone), rel)
    except No as e:
        return {"why": str(e)}
    k, edit = keys(n.front), ""
    if isinstance(text, str):
        try:
            edited(n, text, passage)
        except No as e:
            edit = str(e)
    return {"why": "", "sha": n.sha, "long": len(n.data.decode("utf-8")) > MOST, "copy": bool(revises(n.front)), "open": copy_of(n.path), "name": n.path.stem,
            "saved": saved(Path(zone), rel), "added": added_by(Path(zone), rel), "created": k.get("created", ""), "remote": k.get("via", "").startswith("remote:"), "edit": edit}


# ---- the texts -----------------------------------------------------------------------------------------------------------

def marks_of(body: str) -> Tuple[str, str]:
    """(the lines at the top that say a connection wrote the note, the words after them)."""
    at, last = 0, 0
    while True:
        m = re.compile(r"\n*").match(body, at)
        line = MARK.match(body, m.end())
        if not line:
            break
        last = at = line.end()
    rest = re.compile(r"\n*").match(body, last).end() if last else 0
    return body[:rest], body[rest:]


def with_mark(body: str, mark: str) -> str:
    """`body` with the line of a connection whose words need it, once."""
    line = "> " + " ".join(mark.split()) if mark else ""
    top, rest = marks_of(body)
    undated = [DAY.sub("", x) for x in top.splitlines()]
    if not line or DAY.sub("", line) in undated:
        return body
    return line + "\n\n" + (top + rest).lstrip("\n")


def draft(of: Note, via: str, created: str, mark: str = "") -> str:
    """A new copy: the note's own frontmatter and words, and Garrick's lines, which say what it revises, which text that was, and who asked."""
    own = ["kind: note", "via: " + quoted(via), "created: " + quoted(created), "revises: " + exactly(of.path.name), "revises_text: " + of.sha]
    if revises("\n".join(own)) != of.path.name:                       # a draft that names another file, or none, is never made
        raise No(NAMED)
    return join("".join(x + "\n" for x in own) + without(of.front, OWN_KEYS), with_mark(of.body, mark))


def settled(original: Note, copy: Note, day: str) -> str:
    """The original once the copy replaced it: its own frontmatter and the copy's words. `revised:` says who wrote them, for as long as
    the note lives."""
    who = keys(copy.front).get("via", "") or "remote: An assistant"
    return join(without(original.front, ("revised",)) + "revised: " + quoted("%s, %s" % (who, day)) + "\n", copy.body)


def seen_as(text: str) -> Tuple[str, List[int]]:
    """A text as `read` shows it, so that a passage of it is found: with one form for each character (NFKD here, of both sides) and without the
    characters that show nothing. And for each character of that, where it began."""
    out, at = [], []
    for n, ch in enumerate(text):
        got = "" if ch in HIDDEN else unicodedata.normalize("NFKD", ch)
        out.append(got)
        at += [n] * len(got)
    return "".join(out), at + [len(text)]


HIDDEN = set("\u00ad\u034f\u1160\u180e\u2060\u2061\u2062\u2063\u2064\ufeff") | {chr(c) for c in range(0x200B, 0x2010)}
NOT_FOUND = "Those words are not in the note. Read the note again, and give a passage as it stands."
MANY = "Those words are in the note more than once. Give a longer passage, which is there only once."
SAME = "The note already says that."
EMPTY = "That would leave the note with no words. The owner deletes a note at the Mac."
TOO_LONG = "The note would be longer than %d characters." % MOST
AS_THREAD = "That would make the note read as a thread's own note, with a State of play."


def edited(n: Note, text: str, passage: Optional[str] = None, mark: str = "") -> str:
    """The note's text with `passage` replaced by `text`, or with `text` for all its words. The frontmatter and the lines that say who wrote it are
    not among the words. Raises No."""
    top, words = marks_of(n.body)
    text = text.replace("\r\n", "\n")
    if passage is None:
        new = marks_of(text)[1].strip("\n") + "\n"
    else:
        shown, at = seen_as(words)
        want = seen_as(passage.replace("\r\n", "\n"))[0]
        first = shown.find(want) if want.strip() else -1
        if first < 0:
            raise No(NOT_FOUND)
        if shown.find(want, first + 1) >= 0:
            raise No(MANY)
        start, end = at[first], at[first + len(want)]
        if (first and at[first - 1] == start) or (end < len(words) and at[first + len(want) - 1] == end) \
                or unicodedata.combining((shown + " ")[first + len(want)]):
            raise No(NOT_FOUND)                     # it begins or ends inside one character of the file
        new = words[:start] + text + words[end:]
    if not new.strip():
        raise No(EMPTY)
    if len(new) > MOST:
        raise No(TOO_LONG)
    if new == words:
        raise No(SAME)
    body = with_mark(top + new, mark)
    if is_thread_note(n.front, body):
        raise No(AS_THREAD)
    out = join(n.front, body)
    return out


# ---- the differences ------------------------------------------------------------------------------------------------------

def words_of(line: str) -> List[str]:
    return re.findall(r"\s+|\w+|[^\w\s]", line)


def parts_of(old: str, new: str) -> Tuple[list, list]:
    """Two versions of one line as parts, [changed, text] each: what differs in it, word by word."""
    a, b = words_of(old), words_of(new)
    left, right = [], []

    def add(to, changed, text):
        if text:
            if to and to[-1][0] == changed:
                to[-1][1] += text
            else:
                to.append([changed, text])
    for op, i, j, k, m in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        add(left, op != "equal", "".join(a[i:j]))
        add(right, op != "equal", "".join(b[k:m]))
    return left, right


def differences(old: str, new: str) -> dict:
    """{"rows": [...], "more": rows left out, "out": lines taken out, "in": lines put in, "spacing": only empty lines differ}. A row is {"what": "same", "out", "in" or "skip",
    "parts": [[changed, text], ...], "count": lines a skip stands for}. "out" is in the original and not in the copy; "in" the other way."""
    a, b = old.strip("\n").splitlines(), new.strip("\n").splitlines()
    rows: List[dict] = []
    gone = put = 0

    def row(what, parts, count=0):
        rows.append({"what": what, "parts": parts, "count": count})
    ops = difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes()
    for n, (op, i, j, k, m) in enumerate(ops):
        if op == "equal":
            lines = a[i:j]
            first = [] if n == 0 else lines[:AROUND * 2]                         # a paragraph and the empty line beside it
            last = [] if n == len(ops) - 1 else lines[max(len(first), len(lines) - AROUND * 2):]
            hidden = lines[len(first):len(lines) - len(last)]
            for line in first:
                if line.strip():
                    row("same", [[False, line]])
            if any(x.strip() for x in hidden):
                row("skip", [], sum(1 for x in hidden if x.strip()))
            for line in last:
                if line.strip():
                    row("same", [[False, line]])
            continue
        olds, news = [x for x in a[i:j] if x.strip()], [x for x in b[k:m] if x.strip()]
        gone, put = gone + len(olds), put + len(news)
        if len(olds) == len(news):
            pairs = [parts_of(o, w) if len(o) + len(w) < 8000 else ([[True, o]], [[True, w]]) for o, w in zip(olds, news)]
            for left, right in pairs:
                row("out", left)
                row("in", right)
        else:
            for x in olds:
                row("out", [[True, x]])
            for x in news:
                row("in", [[True, x]])
    return {"rows": rows[:MOST_ROWS], "more": max(0, len(rows) - MOST_ROWS), "out": gone, "in": put,
            "spacing": not gone and not put and a != b}


if __name__ == "__main__":
    _ask = json.loads(sys.stdin.read())
    if "paths" in _ask:
        print(json.dumps([linked(Path(_ask["workspace"]), p) for p in _ask["paths"]]))
        sys.exit(0)
    print(json.dumps(facts(_ask["zone"], _ask["file"], _ask.get("text"), _ask.get("passage"))))
