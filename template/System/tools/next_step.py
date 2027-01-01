#!/usr/bin/env python3
"""A thread's next step, and the tag that marks it on the zone's list (#1082).

The user has one list, `Todo.md`. A thread's next step is one of its lines there, marked with the tag `#next`, or a step that is
on no list, in the Next action row of its Resume here block. This module is the one place that says what the mark is, what the row
says, and which of the two is the step. `work.py` (`Owners`) says whose line a line is.

The tag
- `#next`, exactly, with a space or an end on each side. `#Next`, `#nextweek`, `#next/x` and `#next,` are the user's own words.
- It marks a line of `Todo.md` that is open, that nobody else is to act on (no `#waiting`, not under `## Waiting on`), and that belongs to
  one note. Anywhere else it says nothing, and `check.py` names it.
- A thread has one. With two, by hand, the thread has no next step until one is chosen: nobody can say which of them it is.
- It stands before the priority and the dates, as every tag does.

The row
- `To-do: <the line's words>`, then, where it helps, `. Start: <the small first step>`: written by the tools, beside a marked line.
- Anything else but `none` is a plain step, which is on no list.
- The marked line wins, whatever the row says. A `To-do:` row with no marked line says that no step is chosen.

The record of keys
- A tool finds a line by a hash of its text (`key()`), so a line whose tag comes or goes has a new one. `record()` writes the old and the
  new one to the zone's `.todo-seen.json`, under `moved`, for an open line and for a ticked one, and `follow()` leads from one to the other,
  until the line is archived or its words change: an act on the old words is never done to the new ones. A tag that leaves an open line
  starts the line's expiry period on that day, and one that leaves a ticked line starts it when the line is open again.

Writing
- `put_all()` writes the list, the note and the ledger together: each is checked against what was read, and a failure puts all back.
- `zone_lock()` is the lock that the page's executor takes, for a tool that a session runs beside it, and for the wrap (#1089).

Pure text, but for those two, `read_ledger()`, `write_ledger()` and `record()`. Standard library only, Python 3.9.
"""
from __future__ import annotations

import contextlib
import datetime as dt
import errno
import hashlib
import json
import os
import re
import shutil
import sys
import time
import unicodedata
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Optional, Tuple

try:
    import fcntl
except ImportError:                                  # no such lock on this system: the check of what was read is what is left
    fcntl = None

# The one form that counts. garrick_lib.py, todo.py and extras/status/todo_lines.py hold the same expression, and tests/test_next_step.py
# holds the copies equal.
NEXT = re.compile(r"(?<!\S)#next(?!\S)")
TAG = "#next"
FIELDS = re.compile(r"(?:\s*(?:[🔺⏫🔼🔽⏬]️?|(?:📅|📆|🗓|⏳|⌛|🛫|➕|✅|❌)️? *\d{4}-\d{2}-\d{2}))+\s*$")
ANY_FIELD = re.compile(r" *(?:[🔺⏫🔼🔽⏬]️?|(?:📅|📆|🗓|⏳|⌛|🛫|➕|✅|❌)️? *\d{4}-\d{2}-\d{2})")
OPENING = re.compile(r"^(?:\[\[[^\]\n]*\]\]:?|⚠️ thread\?:)\s*")
ALSO = re.compile(r"\s*·?\s*\(also in (?:(?:[^()]|\([^()]*\))*)\)")
SOURCE = re.compile(r"\s*·\s*\[[^\]]*\]\([^)\s]*\)")
MDLINK = re.compile(r"!?\[([^\]]*)\]\([^)\s]*\)")
TAGS = re.compile(r"(?<!\S)#(?!\d+(?![\w/-]))[^\s#]+")
WAITS = re.compile(r"(?<!\S)#waiting")
TODO_ROW = re.compile(r"^To-do: \s*")                 # as the tools write it; `Todo:` and `TO-DO:` are the user's own words
START = re.compile(r"(?:^|(?<=\s))Start:\s*")
NOTHING = frozenset({"", "none", "nothing", "not given", "not yet", "n/a", "no", "-", "–", "—"})
PLACEHOLDER = re.compile(r"^<[^>]*>$")
LEDGER = ".todo-seen.json"
MOVED = "moved"
NOT_CHOSEN = "No next step chosen"
WAITING_ON = "Waiting on"
KINDS = ("todo", "start", "plain", "none")


def key(line: str) -> str:
    """The key every tool gives a line: todo.py's, todo_lines.py's and view_todo.py's."""
    return hashlib.sha1(line.rstrip().encode("utf-8")).hexdigest()[:16]


def is_open(line: str) -> bool:
    return line.startswith("- [ ] ")


def is_task(line: str) -> bool:
    return line.startswith(("- [ ] ", "- [x] "))


def reopened(line: str) -> str:
    """A ticked line as it was open, which is what its key is made from."""
    return re.sub(r" ✅️? *\d{4}-\d{2}-\d{2}", "", "- [ ] " + line[6:]).rstrip() if line.startswith("- [x] ") else line.rstrip()


# ---- the tag

def tagged(line: str) -> bool:
    return is_task(line) and bool(NEXT.search(line))


def tag_on(line: str) -> str:
    """The line with the tag, before its priority and dates. A line that has it is as it was."""
    if tagged(line):
        return line
    line = line.rstrip()
    m = FIELDS.search(line)
    at = m.start() if m else len(line)
    return line[:at].rstrip() + " " + TAG + (" " + line[at:].lstrip() if m else "")


def tag_off(line: str) -> str:
    """The line without the tag, and nothing else changed: tag_on() and then this gives the line back."""
    return re.sub(r"\s*" + NEXT.pattern, "", line).rstrip() if tagged(line) else line


def untagged(text: str) -> str:
    """Words somebody typed or an assistant wrote, without the tag: marking is an act of its own, never a word in a line."""
    return re.sub(r"\s*" + NEXT.pattern, "", str(text))


def waiting(lines: List[str], i: int) -> bool:
    """Whether line `i` waits on somebody: its tag, or its place under `## Waiting on`."""
    if WAITS.search(lines[i]):
        return True
    for j in range(i, -1, -1):
        if lines[j].startswith("## "):
            return lines[j][3:].strip() == WAITING_ON
    return False


def tagged_lines(lines: List[str], owners, note: Path) -> List[int]:
    """Every line of `note` that holds the tag, open or ticked, waiting or not: what a tool that takes the tag off goes over."""
    return [i for i, l in enumerate(lines) if tagged(l) and owners.of_line(l) == note]


def marked_lines(lines: List[str], owners, note: Path) -> List[int]:
    """The open lines of `note` that are marked as its next step. One is the step; none or two is no step."""
    return [i for i in tagged_lines(lines, owners, note) if is_open(lines[i]) and not waiting(lines, i)]


def take_off(lines: List[str], owners, note: Path, keep: Optional[int] = None) -> List[Tuple[str, str]]:
    """Take the tag off every line of `note`, open or ticked, but line `keep`, in `lines` itself. Returns (before, after) for each."""
    changed = []
    for i in tagged_lines(lines, owners, note):
        if i != keep:
            changed.append((lines[i], tag_off(lines[i])))
            lines[i] = changed[-1][1]
    return changed


def choose(lines: List[str], owners, note: Path, i: int) -> List[Tuple[str, str]]:
    """Mark line `i` as the next step of `note`, and take the tag off its other lines. Returns (before, after) for each line changed."""
    changed = take_off(lines, owners, note, keep=i)
    if not tagged(lines[i]):
        changed.append((lines[i], tag_on(lines[i])))
        lines[i] = changed[-1][1]
    return changed


# ---- the words

def words(line: str) -> str:
    """A task line's words as written: no box, thread link, source, tag, priority or date. An address in a link goes and its text stays,
    because it leads from the list and not from the note."""
    text = line[6:] if is_task(line) else line
    text = OPENING.sub("", text.strip(), count=1)
    text = ANY_FIELD.sub("", ALSO.sub("", SOURCE.sub("", text)))
    text = TAGS.sub("", MDLINK.sub(r"\1", text))
    return re.sub(r"\s+", " ", text).strip()


def same(a: str, b: str) -> bool:
    """Whether two texts are the same words, as they would be heard."""
    def flat(t):
        return re.sub(r"\s+", " ", unicodedata.normalize("NFC", t)).strip().rstrip(" .!;,").casefold()
    return flat(a) == flat(b)


def is_nothing(text: Optional[str]) -> bool:
    """Whether a row says that there is nothing: empty, the template's `<placeholder>`, `none` and its like."""
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    return bool(PLACEHOLDER.match(text)) or text.rstrip(".").casefold() in NOTHING


def is_todo_row(text: Optional[str]) -> bool:
    return bool(TODO_ROW.match(str(text or "")))


def start_after(text: str, line_words: str) -> Optional[str]:
    """What a row says after a line's words: its small first step, "" for none, or None when the row does not say those words."""
    body = TODO_ROW.sub("", str(text or ""), count=1).strip()
    if same(body, line_words):
        return ""
    for m in START.finditer(body):
        if same(body[:m.start()], line_words) and body[m.end():].strip():
            return body[m.end():].strip()
    return None


def row_for(line_words: str, start: str = "") -> str:
    """The Next action row of a marked line."""
    said = "To-do: " + line_words.strip()
    return said if not start.strip() else said.rstrip(" .!;,") + ". Start: " + start.strip()


def step(row: Optional[str], marked: List[str]) -> dict:
    """A thread's next step, from its Next action row (as read: `\\|` is `|`) and its marked lines:
    {"kind": "todo" | "start" | "plain" | "none", "said", "start", "key", "line"}. `said` is the step's words, NOT_CHOSEN for none."""
    out = {"kind": "none", "said": NOT_CHOSEN, "start": "", "key": "", "line": ""}
    if len(marked) == 1:
        said = words(marked[0])
        start = start_after(row or "", said) or ""
        return dict(out, kind="start" if start else "todo", said=said, start=start, key=key(marked[0]), line=marked[0].rstrip())
    if marked or is_todo_row(row) or is_nothing(row):
        return out
    return dict(out, kind="plain", said=str(row).strip())


# ---- the record of keys, in the zone's .todo-seen.json

def read_ledger(zone: Path) -> dict:
    try:
        found = json.loads((Path(zone) / LEDGER).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return found if isinstance(found, dict) else {}


def _ledger_bytes(seen: dict) -> bytes:
    return (json.dumps(dict(sorted(seen.items())), indent=0) + "\n").encode("utf-8")


def write_ledger(zone: Path, seen: dict) -> None:
    path = Path(zone) / LEDGER
    tmp = path.with_name(LEDGER + ".new")
    tmp.write_bytes(_ledger_bytes(seen))
    os.replace(tmp, path)


def moved_in(seen: dict) -> Dict[str, str]:
    found = seen.get(MOVED)
    return {k: v for k, v in found.items() if isinstance(k, str) and isinstance(v, str)} if isinstance(found, dict) else {}


def follow(moved: Dict[str, str], k: str, live: Callable[[str], bool]) -> Optional[str]:
    """The key a line has now, from one it had: `k` itself while a line has it."""
    been = set()
    while k is not None and k not in been:
        if live(k):
            return k
        been.add(k)
        k = moved.get(k)
    return None


def kept_moves(moved: Dict[str, str], lines: Iterable[str]) -> Dict[str, str]:
    """The entries that still lead to a line of the list, open or ticked: an archived line's go."""
    have = {key(reopened(l)) for l in lines if is_task(l)}
    return {a: b for a, b in moved.items() if follow(moved, b, have.__contains__)}


def dead_ways(moved: Dict[str, str], k: str) -> Dict[str, str]:
    """The entries without those that lead to `k`, whose words are no longer what they were."""
    gone = {a for a in moved if follow(moved, a, lambda x: x == k)}
    return {a: b for a, b in moved.items() if a not in gone}


def moved_on(seen: dict, changed: Iterable[Tuple[str, str]], today: dt.date) -> dict:
    """The ledger after these lines were changed, (before, after) each: the old key leads to the new one while the words are the same. An
    open line that lost its tag was first seen today; a ticked one that lost it has no day, so its period starts when it is open again;
    any other keeps its day."""
    seen = dict(seen)
    moved = moved_in(seen)
    for before, after in changed:
        a, b = key(reopened(before)), key(reopened(after))
        if a == b:
            continue
        moved.pop(b, None)
        if same(words(before), words(after)):
            moved[a] = b
        else:
            moved = dead_ways(moved, a)
        if not is_open(after) and tagged(before) and not tagged(after):
            seen.pop(a, None)
            seen.pop(b, None)
        if is_open(after):
            first = seen.pop(a, None)
            if tagged(before) and not tagged(after):
                seen[b] = today.isoformat()
            elif first is not None:
                seen[b] = first
    seen.pop(MOVED, None)
    if moved:
        seen[MOVED] = moved
    return seen


def carried(seen: dict, before: str, after: str) -> dict:
    """The ledger after a line was changed in a way that is not the tag's: its day goes along, and so does the way to it from a key it had
    before, but only while its words are the same (a tick of the old words is not a tick of the new ones)."""
    seen, moved = dict(seen), moved_in(seen)
    a, b = key(before), key(after)
    if a != b and a in seen:
        seen[b] = seen.pop(a)
    if a != b and a in moved.values() and not same(words(before), words(after)):
        seen.pop(MOVED, None)
        moved = dead_ways(moved, a)
        if moved:
            seen[MOVED] = moved
    elif a != b and a in moved.values():
        moved.pop(b, None)
        moved[a] = b
        seen[MOVED] = moved
    return seen


def record(zone: Path, changed: List[Tuple[str, str]], today: Optional[dt.date] = None) -> None:
    if changed:
        write_ledger(zone, moved_on(read_ledger(zone), changed, today or dt.date.today()))


def ledger_file(zone: Path, changed: List[Tuple[str, str]], today: Optional[dt.date] = None) -> List[tuple]:
    """What `record()` would write, as a row for `put_all()`: [(the ledger, its bytes or None, the new bytes)], or [] for no change."""
    if not changed:
        return []
    path = Path(zone) / LEDGER
    return [(path, path.read_bytes() if path.is_file() else None,
             _ledger_bytes(moved_on(read_ledger(zone), changed, today or dt.date.today())))]


# ---- writing

class Edited(OSError):
    """A file no longer holds what was read: somebody saved it meanwhile, and nothing is written over that."""


def _swap(path: Path, data: bytes) -> None:
    real = Path(os.path.realpath(str(path)))
    tmp = real.with_name(".%s.%d.new" % (real.name.lstrip("."), os.getpid()))
    try:
        tmp.write_bytes(data)
        if real.exists():
            shutil.copymode(str(real), str(tmp))
        os.replace(str(tmp), str(real))
    finally:
        with contextlib.suppress(OSError):
            tmp.unlink()


def put_all(files: Iterable[Tuple[Path, Optional[bytes], bytes]]) -> None:
    """Write several files, or none: (the file, the bytes that were read from it or None for no file, the new bytes) each, through a file
    beside it, so that none is ever half written. One that holds something else by now raises Edited. On any failure those already written
    get back what they held, and the failure is raised."""
    files, done = [f for f in files if f[1] != f[2]], []

    def now(path):
        return path.read_bytes() if path.is_file() else None
    try:
        if any(now(path) != had for path, had, _ in files):
            raise Edited("a file was saved meanwhile")
        for path, had, data in files:
            if now(path) != had:
                raise Edited("a file was saved meanwhile")
            _swap(path, data)
            done.append((path, had, data))
    except BaseException:
        for path, had, data in done:
            with contextlib.suppress(OSError):
                if now(path) == data:
                    path.unlink() if had is None else _swap(path, had)
        raise


class Busy(Exception):
    """Another action in the zone is still running."""


HELD = (errno.EAGAIN, errno.EWOULDBLOCK, errno.EACCES)       # what flock() answers while somebody else has the lock


def busy(zone: Path, but=()) -> str:
    """Who has the zone, in words: wrap_lock.py knows a wrap by its own lock."""
    try:
        import wrap_lock
        return wrap_lock.busy_words(zone, but)
    except (ImportError, AttributeError, OSError):
        return "another action in %s is still running" % Path(zone).resolve().name


def open_lock(zone: Path) -> int:
    """The zone's lock file, open. Where it may not be written, as in a sandbox, it is opened to be read: that gives the same lock."""
    given = os.environ.get("GARRICK_JOBS_DIR")
    folder = Path(given).expanduser() if given else \
        Path.home() / ("Library/Logs/garrick-jobs" if sys.platform == "darwin" else ".local/state/garrick-jobs")
    path = str(folder / ("page-action-%s.lock" % Path(zone).resolve().name))
    try:
        folder.mkdir(parents=True, exist_ok=True)
        return os.open(path, os.O_RDWR | os.O_CREAT, 0o600)
    except OSError:
        with contextlib.suppress(OSError):
            return os.open(path, os.O_RDONLY)
        raise


@contextlib.contextmanager
def zone_lock(zone: Path, wait: float = 45, strict: bool = True):
    """The lock of extras/status/page_action.py's zone_lock(): one change to a zone at a time, from the reading to the writing. Yields
    whether it is held. Where there can be no lock at all (no such folder can be made, a disk that knows none), `strict` fails, and
    without it the block runs with none. A process that has it must not take it again: it would wait for itself."""
    if fcntl is None:
        yield False
        return
    try:
        fd = open_lock(zone)
    except (OSError, RuntimeError):                  # RuntimeError: there is no home folder to be found
        if strict:
            raise
        yield False
        return
    try:
        until, has = time.time() + wait, False
        while not has:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                has = True
            except OSError as e:
                if e.errno not in HELD and not strict:
                    break
                if time.time() >= until:
                    raise Busy(busy(zone))
                time.sleep(0.05)
        yield has
    finally:
        os.close(fd)                                 # and with it the lock, as when the process dies


def settle_said(lines: List[str], owners, note: Path, said: str, text: str) -> Tuple[str, List[Tuple[str, str]]]:
    """A next step that came as words, from an answer or a filed note, and is in the row of `text` already: (the note, the lines changed).
    Where the words are exactly those of one open line of the thread that nobody else is to act on, that line is marked and the row says
    it. Otherwise the step is a plain one, and the thread's mark goes. No line is ever added for it."""
    hit = [i for i, l in enumerate(lines) if is_open(l) and owners.of_line(l) == note and same(words(l), said) and not waiting(lines, i)]
    if len(hit) == 1 and words(lines[hit[0]]):
        now = with_row(text, row_for(words(lines[hit[0]])))
        if now is not None:
            return now, choose(lines, owners, note, hit[0])
    return text, take_off(lines, owners, note)


# ---- the row, in a note

RESUME = re.compile(r"^###\s+Resume here\s*$", re.I)
ROW = re.compile(r"^\|\s*Next action\s*\|(.*)\|\s*$", re.I)


def row_at(lines: List[str]) -> Optional[int]:
    """The line of the Next action row in a note's Resume here block, or None."""
    start = next((i for i, l in enumerate(lines) if RESUME.match(l.strip())), None)
    if start is None:
        return None
    for i in range(start + 1, len(lines)):
        if lines[i].startswith("#") or lines[i].strip() == "---":
            return None
        if ROW.match(lines[i].strip()):
            return i
    return None


def row_of(text: str) -> Optional[str]:
    """The Next action row's words, or None where the note has no such row."""
    lines = text.split("\n")
    i = row_at(lines)
    return None if i is None else ROW.match(lines[i].strip()).group(1).replace("\\|", "|").strip()


def with_row(text: str, said: str) -> Optional[str]:
    """The note with its Next action row saying `said`, and nothing else changed; None where it has no such row."""
    lines = text.split("\n")
    i = row_at(lines)
    if i is None:
        return None
    lines[i] = "| Next action | %s |" % " ".join(said.replace("\\|", "|").split()).replace("|", "\\|")
    return "\n".join(lines)
