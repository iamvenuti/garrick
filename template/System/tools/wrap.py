#!/usr/bin/env python3
"""The wrap, as one command: the assistant writes the judgment, this does the transaction.

    python3 System/tools/wrap.py < Zones/Work/Acme/Threads/Pricing/.wrap-<eight random letters and digits>.json
    python3 System/tools/wrap.py --json --input wrap.json

The threads skill's *Wrap* gathers what the session did and decided, runs the
wall check's questions with the user, and writes the words. This tool takes
those words as one JSON object and does every step that needs no judgment, in
this order: its turn in the zone, the lock (`wrap_lock.py`), the Todo ticks, the new lines and the mark
of the next step, the Resume here block, the dated entry, `updated:`, the
checkpoint folded in, the history mover, the Todo archive, staging by literal path, one commit through the zone's
own hooks, the finish record, and the lock's end.

The input, one JSON object on standard input. A request file, `.wrap-<eight random letters and digits>.json`
in the folder of the note that is wrapped, is removed as soon as it is read,
whatever the outcome; one older than ten minutes, anywhere else, in the folder of
other work than the one it names, or with a name that two sessions could choose at
once fails the wrap (`wrap_lock.py`, take_request), with `--input` too. Any other
file, a pipe and a here-document are only read. A key not listed here, or a required key missing,
fails the wrap with nothing written.

    zone      the zone's folder name                                     required
    project   the project's folder name                                  required
    thread    the thread's folder name; leave it out for a project that
              keeps its resume point in its hub                          optional
    resume    {"stands": "<two or three sentences>",                      required
               "rows": {"Live artifact": "", "Rebuild with": "",
                        "Next action": "", "Keep in mind": "",
                        "Waiting on": "", "Deadline": ""}}
              all six rows, each one line, none empty (with `next`, no Next action)
    entry     the dated entry's text, without its date; the tool puts     required
              today's date in front
    message   the commit message: what changed, one line                 required
    next      the thread's next step, when it is a to-do: the words of an    optional
              open line of this thread, or of one `todo` adds. The tool marks the line
              (`#next`), and writes the Next action row itself, so leave that row out,
              or give `Start: <the small first step>` in it. Without `next` the row is a
              plain step, on no list, and the thread's lines lose the mark
    todo      {"add": ["<action line>", ...], "tick": ["<words of an open line>", ...]}
              a line to tick must be the only open line that says it
    checkpoint  "folded", once the note's `### Checkpoint` block has been read and folded into
              the words above; a note that holds one and a wrap that does not say so fail
    memory    {"path": "<an entry file of the assistant's memory folder>"}
              the tool writes the pointer's words itself, from the zone, project, thread
              and the note's path, with no status. The path, once resolved, must be a
              .md file directly in `~/.claude/projects/<folder>/memory/`, never
              MEMORY.md and never a link; a file already there that is not this
              tool's pointer for this note is never rewritten (the wrap fails)
    lock      "take" (the default), or "held" when the band or the request has taken the lock

What it writes, and nothing else: the thread note (or the hub, for a project
that keeps its resume point there), its zone's `Todo.md` and `archive/` lines,
the `history/` files beside the note, the records in `System/generated/`, and
the named memory pointer. It stages those files by literal path, never `-A`,
and commits in the zone's repository only, so a repository it did not change
gets no commit. The wall check runs as the hook of that repository, as it
runs for any commit.

The receipt is one of four, in this tool's words, as one plain sentence or, with
`--json`, as an object with `outcome`, `say`, `commit`, `files` and `notes`:

    saved     the commit was made, or there was nothing to commit
    refused   the zone's hook refused the commit; its sentence is the reason
    conflict  another session moved the repository, or the note, while this ran
    failed    anything else, with the reason in plain words

A session in a walled zone wraps that zone's work alone, whatever form the input
has: the current folder says which zone it is in (`wrap_lock.py`, crossing).

The wrap is one turn in its zone (#1089). It takes the lock of the app's actions
(`next_step.py`, zone_lock) before it reads the note and the list, and holds it
until its commit has ended or its files are back. It waits 45 seconds for it, then
fails with nothing written. A note that changed during the wait is a *conflict*: the
words may rest on the older text. Its commit gets five minutes, as the app's do, and
the command six and a half, so a hook that hangs holds the zone no longer than that.
A process that died holds nothing. Where the lock's folder cannot be used at all, as
in some sandboxes, the wrap runs without the lock and its receipt says so.

Exit 0 only for *saved*. Only *saved* writes the finish record
(`wrap_lock.py end`); every other outcome releases the lock with
`end --abandon`, and puts back every file this run wrote, so a second run
starts from the note as it was. A wrap killed between its writes and its
commit leaves the lock, which counts as gone after ten minutes, and the files
it wrote, which `git status` shows. Standard library only.
"""

from __future__ import annotations

import argparse
import datetime
import importlib.util
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import garrick_lib as gl  # noqa: E402
import history as hist  # noqa: E402
import wrap_lock as wl  # noqa: E402
try:
    import next_step as ns  # noqa: E402
    import work  # noqa: E402
except ImportError:  # a tools folder an update left half copied: every wrap fails, nothing written
    work = None

OUTCOMES = ("saved", "refused", "conflict", "failed")
ROWS = ("Live artifact", "Rebuild with", "Next action", "Keep in mind", "Waiting on", "Deadline")
NEXT_ROW = "Next action"
REQUIRED = ("zone", "project", "resume", "entry", "message")
ALLOWED = REQUIRED + ("thread", "next", "todo", "checkpoint", "memory", "lock")
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December")
ZONE_WAIT = 45                  # seconds a wrap waits for its turn in the zone, as an action of the app does (page_action.py's LOCK_WAIT)
COMMIT_LIMIT = 300              # seconds its commit and the hooks may take, as the app's (operations.py's COMMIT_TIMEOUT): the zone waits for it
RUN_LIMIT = 390                 # seconds the whole command may take, the wait and the commit included: under the limits of those who start it
MAX_LINE = 200                  # the length check.py warns about for a Todo line
EXAMPLE_LINE = "- [ ] [[<Thread>]]:"
# Words git itself uses when a commit fails for a reason that is not a hook's refusal.
GIT_OWN = ("author identity unknown", "please tell me who you are", "unable to auto-detect", "index.lock",
           "nothing to commit", "unable to create", "cannot lock", "not a git repository", "bad object",
           "could not read", "unable to write")


class Stop(Exception):
    """A wrap that ends here, with the outcome it ends in and its reason in plain words."""

    def __init__(self, outcome: str, why: str):
        super().__init__(why)
        self.outcome, self.why = outcome, why


def failed(why: str) -> Stop:
    return Stop("failed", why)


def lock_or(said: str, otherwise: str) -> str:
    """The lock's sentence alone when git said it could not take the zone's index.lock (its own line carries the
    workspace's path, so it is never passed on); else `otherwise`. The sentence is scaffold.py's."""
    import scaffold
    return scaffold.lock_sentence() if scaffold.lock_said(said) else otherwise


# ---------------------------------------------------------------------------
# The input


LINE_ENDS = "\r\x0b\x0c\x1c\x1d\x1e\x85\u2028\u2029"     # what str.splitlines() reads as a line end besides "\n"


def one_line(value, field: str, limit: int = 2000) -> str:
    if not isinstance(value, str) or not value.strip():
        raise failed("%s is empty or is not text" % field)
    if "\n" in value or any(c in value for c in LINE_ENDS) or len(value.splitlines()) > 1:
        raise failed("%s must be one line" % field)
    if len(value) > limit:
        raise failed("%s is too long" % field)
    return value.strip()


def prose(value, field: str, limit: int = 6000) -> str:
    """Text for the note's body: no line may be a heading, a rule, a table row or a marker, which would
    change the note's structure."""
    if not isinstance(value, str) or not value.strip():
        raise failed("%s is empty or is not text" % field)
    if len(value) > limit or any(c in value for c in LINE_ENDS):
        raise failed("%s is too long, or has a line end other than a new line" % field)
    for line in value.splitlines():
        flat = line.strip()
        if re.match(r"^(#{1,6}\s|---+\s*$|\||<!--)", flat):
            raise failed("%s has a line that would change the note's layout" % field)
    return value.strip()


def cell(value: str) -> str:
    return value.replace("|", "\\|")


def check_input(data) -> dict:
    if not isinstance(data, dict):
        raise failed("the input is not one JSON object")
    unknown = sorted(set(data) - set(ALLOWED))
    if unknown:
        raise failed("the input has a key the wrap does not take: %s" % ", ".join(unknown))
    missing = [k for k in REQUIRED if k not in data]
    if missing:
        raise failed("the input is missing: %s" % ", ".join(missing))
    out = {}
    for name in ("zone", "project", "thread"):
        if name == "thread" and data.get("thread") in (None, ""):
            continue
        value = data[name]
        if (not isinstance(value, str) or not value or value in (".", "..") or "/" in value or "\\" in value
                or "\x00" in value or value.startswith(("_", "."))):
            raise failed("%s is not the name of a folder in the workspace" % name)
        out[name] = value
    resume = data["resume"]
    if not isinstance(resume, dict) or set(resume) != {"stands", "rows"} or not isinstance(resume["rows"], dict):
        raise failed("resume must hold stands and rows, and nothing else")
    out["next"] = one_line(data["next"], "next", MAX_LINE) if data.get("next") is not None else ""
    given = dict(resume["rows"])
    if out["next"] and (given.get(NEXT_ROW) is None or not str(given[NEXT_ROW]).strip()):
        given[NEXT_ROW] = "To-do: " + out["next"]                  # the tool writes this row, from the line itself (settle())
    if set(given) != set(ROWS):
        raise failed("resume rows must be exactly: %s" % ", ".join(ROWS))
    out["stands"] = prose(resume["stands"], "resume stands")
    out["rows"] = {k: one_line(given[k], "the %s row" % k) for k in ROWS}
    out["entry"] = prose(data["entry"], "entry")
    out["message"] = one_line(data["message"], "message", 300)
    todo = data.get("todo") or {}
    if not isinstance(todo, dict) or set(todo) - {"add", "tick"}:
        raise failed("todo takes add and tick, and nothing else")
    out["add"], out["tick"] = [], []
    for kind in ("add", "tick"):
        lines = todo.get(kind) or []
        if not isinstance(lines, list):
            raise failed("todo %s must be a list" % kind)
        for line in lines:
            line = one_line(line, "a todo %s line" % kind, MAX_LINE)
            out[kind].append(line)
    if data.get("checkpoint") not in (None, "folded"):
        raise failed("checkpoint is either left out or \"folded\"")
    out["folded"] = data.get("checkpoint") == "folded"
    if data.get("lock", "take") not in ("take", "held"):
        raise failed("lock is either \"take\" or \"held\"")
    out["lock"] = data.get("lock", "take")
    memory = data.get("memory")
    if memory is not None:
        if not isinstance(memory, dict) or set(memory) != {"path"}:
            raise failed("memory takes a path, and nothing else: the tool writes the pointer's words itself")
        out["memory"] = one_line(memory["path"], "the memory path", 1000)
    return out


# ---------------------------------------------------------------------------
# Where the resume point is


MIXED = "the tools of this workspace are from two versions of Garrick (System/tools/%s is the older one); finish the update, then wrap again"
NO_READER = "the reader of the pieces of work (System/tools/work.py, next_step.py) is missing; update Garrick, then wrap again"


def has_resume(text: str) -> bool:
    return any(l.strip().lower() == gl.RESUME_HEADING.lower() for l in text.splitlines())


def resume_note(root: Path, zone: str, project: str, thread: Optional[str]) -> Optional[Path]:
    """The note that holds the Resume here block of what is being wrapped: the thread's own note, or the hub of
    a project that keeps its resume point there. The one place this tool decides it, and it asks the one reader of the
    piece of work (`work.py`), so a change to the unit of work is made there."""
    if work is None:
        raise failed(NO_READER)
    found = [w for w in work.pieces(root, zone=zone) if w.project == project and w.kind == "piece"]
    if thread:
        for w in found:
            if w.thread == thread and has_resume(w.note.read_text(encoding="utf-8", errors="replace")):
                return w.note
    for w in found:
        if w.thread is None and w.keeps_resume:
            return w.note
    return None


# ---------------------------------------------------------------------------
# The note's new text


def human(day: datetime.date) -> str:
    return "%d %s %d" % (day.day, MONTHS[day.month - 1], day.year)


def block_lines(job: dict, today: datetime.date) -> List[str]:
    out = [gl.RESUME_HEADING, "", "**Where it stands, %s.** %s" % (human(today), job["stands"]), "", "| | |", "|---|---|"]
    out += ["| %s | %s |" % (k, cell(job["rows"][k])) for k in ROWS]
    return out


def without_checkpoint(text: str, folded: bool) -> str:
    found = gl.checkpoint_span(text)
    if found is None:
        return text
    start, end = found
    if end is None:
        raise failed("the note has a checkpoint block that is not closed, which is never rewritten")
    if not folded:
        raise failed("the note holds a checkpoint that has not been folded in: read it, fold it into the words, and send checkpoint folded")
    head = text[:start].rstrip()
    if head.endswith(gl.CHECKPOINT_HEADING):
        head = head[: -len(gl.CHECKPOINT_HEADING)].rstrip("\n") + "\n"
    else:
        head = text[:start]
    return head + "\n" + text[end:].lstrip("\n") if text[end:].strip() else head


def set_updated(text: str, today: datetime.date) -> str:
    lines = text.split("\n")
    if not lines or lines[0].strip() != "---":
        raise failed("the note has no frontmatter, so its updated date cannot be set")
    close = next((i for i in range(1, len(lines)) if lines[i].strip() == "---"), -1)
    if close < 0:
        raise failed("the note's frontmatter is not closed")
    for i in range(1, close):
        if re.match(r"^updated:", lines[i]):
            lines[i] = "updated: %s" % today.isoformat()
            return "\n".join(lines)
    lines.insert(close, "updated: %s" % today.isoformat())
    return "\n".join(lines)


def new_note_text(text: str, job: dict, today: datetime.date) -> str:
    if "\r" in text:
        raise failed("the note has carriage returns, which a wrap does not rewrite")
    text = without_checkpoint(text, job["folded"])
    lines = text.split("\n")
    start = next((i for i, l in enumerate(lines) if l.strip().lower() == gl.RESUME_HEADING.lower()), -1)
    if start < 0:
        raise failed("the note has no Resume here block")
    end = next((i for i in range(start + 1, len(lines)) if gl.RESUME_STOP_RE.match(lines[i].strip())), len(lines))
    new_block = block_lines(job, today) + [""]
    has_rule = end < len(lines) and lines[end].strip() == "---"
    lines[start:end] = new_block + ([] if has_rule else ["---", ""])
    rule = start + len(new_block)
    entry = "**%s.** %s" % (human(today), job["entry"])
    tail = lines[rule + 1:]
    if not tail or tail[0].strip():
        tail = [""] + tail
    lines = lines[: rule + 1] + ["", entry] + tail
    return set_updated("\n".join(lines), today)


# ---------------------------------------------------------------------------
# The Todo list


def todo_ticks_after(text: str, job: dict, today: datetime.date) -> str:
    """Todo.md with this wrap's ticks."""
    lines = text.split("\n")
    for want in job["tick"]:
        norm = gl.same_action(want)
        open_ = [i for i, l in enumerate(lines) if l.startswith("- [ ] ")]
        hit = [i for i in open_ if gl.same_action(lines[i]) == norm] or [i for i in open_ if norm and norm in gl.same_action(lines[i])]
        if not hit:
            raise failed("no open line in Todo.md says: %s" % want[:80])
        if len(hit) > 1:
            raise failed("%d open lines in Todo.md say that: %s" % (len(hit), want[:80]))
        lines[hit[0]] = "- [x] " + lines[hit[0]][6:].rstrip() + " ✅ " + today.isoformat()
    return "\n".join(lines)


def settle(root: Path, zone: Path, job: dict, note: Path, today: datetime.date) -> None:
    """The next step this wrap leaves, found and checked before anything is written (#1082): `job["next"]` becomes the words of the one
    line it names, among the thread's open lines after this wrap's ticks and the lines it adds, and the row says that line. A row that
    says something else is refused, because the note and the list would then disagree. With no `next` the row is a plain step. One that an
    older chat copied from the note, `To-do: <words>`, stays as it is and chooses nothing: the mark stays if it is on that very line, and
    otherwise no next step is chosen, since the line was ticked, unmarked or passed over after the row was written."""
    todo_md = zone / "Todo.md"
    row = job["rows"][NEXT_ROW]
    if not todo_md.is_file():
        if job["next"]:
            raise failed("the %s zone has no Todo.md, so next names no line" % job["zone"])
        return
    lines = todo_ticks_after(todo_md.read_text(encoding="utf-8"), job, today).split("\n")
    owners = work.Owners(root, zone)
    mine = [l for i, l in enumerate(lines) if ns.is_open(l) and owners.of_line(l) == note and not ns.waiting(lines, i)]
    held = [l for i, l in enumerate(lines) if ns.is_open(l) and owners.of_line(l) == note and ns.waiting(lines, i)]
    new = [l if l.startswith("- [ ] ") else "- [ ] " + l for l in (ns.untagged(a) for a in job["add"])]
    new = [l for l in new if owners.of_line(l) == note]
    held += [l for l in new if ns.WAITS.search(l)]
    for l in new:                                                 # an added line that is open already merges into it: one line, not two
        if not ns.WAITS.search(l) and not any(ns.same(ns.words(l), ns.words(m)) for m in mine):
            mine.append(l)

    def named(words: str, among: List[str]) -> List[str]:
        """The lines `words` name: the one that says exactly that, else each that starts with it."""
        words = ns.words(words if words.startswith("- [") else "- [ ] " + words)
        flat = lambda t: re.sub(r"\s+", " ", t).strip().rstrip(" .!;,").casefold()      # noqa: E731
        starts = re.compile(re.escape(flat(words)) + r"(?!\w)")
        return [ns.words(l) for l in among if ns.same(ns.words(l), words)] or \
            [ns.words(l) for l in among if flat(words) and starts.match(flat(ns.words(l)))]
    if not job["next"]:
        if ns.is_todo_row(row):
            line = next((ns.words(l) for l in mine if ns.tagged(l) and ns.start_after(row, ns.words(l)) is not None), "")
            if line and len(ns.marked_lines(lines, owners, note)) == 1:
                job["next"] = line
        if not job["next"]:
            return
    want = job["next"]
    if any(gl.same_action("- [ ] " + ns.words(t)) == gl.same_action("- [ ] " + ns.words(want)) for t in job["tick"]):
        raise failed("next names a line this wrap ticks: %s. Name the line that comes after it, or leave next out" % want[:80])
    hit = named(want, mine)
    if not hit:
        inside = [ns.words(l) for l in mine if ns.words("- [ ] " + want).casefold() in ns.words(l).casefold()]
        if inside:
            raise failed("next is only a part of an open line, which may say another thing: %s. Give the line's words from its start, or add "
                         "a line of its own under todo" % inside[0][:80])
        if named(want, held):
            raise failed("next names a line you are waiting on: %s. What somebody else is to do is never your next step: name a line of yours, or "
                         "leave next out and write the step in the Next action row" % want[:80])
        raise failed("no open line of %s in Todo.md says what next names: %s. Give the words of one of its lines, or add the line under todo"
                     % (name_of(job), want[:80]))
    if len(hit) > 1:
        raise failed("%d open lines of %s say what next names: %s. Give more of the line" % (len(hit), name_of(job), want[:80]))
    body = ns.TODO_ROW.sub("", row, count=1).strip()
    start = body[len("Start:"):].strip() if body.startswith("Start:") else ns.start_after(row, hit[0])
    if start is None:
        start = ns.start_after(row, ns.words("- [ ] " + want))
    if start is None:
        raise failed("the Next action row says something other than next. Leave the row out, or write only Start: and the small first step in it")
    job["next"] = hit[0]
    job["rows"][NEXT_ROW] = one_line(ns.row_for(hit[0], start), "the %s row" % NEXT_ROW)


def mark(root: Path, zone: Path, job: dict, note: Path, today: datetime.date) -> List[str]:
    """`mark_once()`, and once more on the list as it is then when another session saved it meanwhile."""
    for _ in range(2):
        try:
            return mark_once(root, zone, job, note, today)
        except ns.Edited:
            pass
    raise Stop("conflict", "Todo.md was saved by another session while the wrap ran")


def mark_once(root: Path, zone: Path, job: dict, note: Path, today: datetime.date) -> List[str]:
    """The mark on the line `settle()` found, and off every other line of the thread, in Todo.md as this wrap has just written it. With a
    `To-do:` row that an older chat copied and no `next`, the thread's marks stay as they are."""
    path = zone / "Todo.md"
    before = path.read_bytes()
    lines = before.decode("utf-8").split("\n")
    owners = work.Owners(root, zone)
    if job["next"]:
        hit = [i for i, l in enumerate(lines) if ns.is_open(l) and owners.of_line(l) == note and not ns.waiting(lines, i)
               and ns.same(ns.words(l), job["next"])]
        if not hit:
            raise failed("the line next names is not on the list: %s. It was done, expired or retired lately; write it as a new line that starts "
                         "with again after, or leave next out" % job["next"][:80])
        changed = ns.choose(lines, owners, note, hit[0])
    elif ns.is_todo_row(job["rows"][NEXT_ROW]):
        stays = ns.marked_lines(lines, owners, note)
        return ["The Next action row names a to-do that is not marked as next, so %s." % (
            "%s is still the next step" % ns.words(lines[stays[0]])[:80] if stays else "no next step is chosen")]
    else:
        changed = ns.take_off(lines, owners, note)
    if not changed:
        return []
    ns.put_all([(path, before, "\n".join(lines).encode("utf-8"))] + ns.ledger_file(zone, changed, today))
    lost = [ns.words(b) for b, a in changed if ns.is_open(a) and ns.tagged(b) and not ns.tagged(a)]
    return ["No longer marked as next, and still on the list: %s." % "; ".join(w[:80] for w in lost)] if lost else []


def full_links(root: Path, zone: Path, job: dict, note: Path) -> None:
    """Each line to add whose thread's name fits two notes gets the whole path of its own (#1082): this wrap's, where its name is the one
    meant; one that fits only others is refused with the links to choose from, since a line that belongs to nobody is lost to its thread."""
    owners = work.Owners(root, zone)
    for i, line in enumerate(job["add"]):
        m = THREAD_LINK.match(line)
        fits = owners.fits(m.group(1)) if m else []
        if len(fits) < 2:
            continue
        if note not in fits:
            raise failed("[[%s]] fits %d notes, so nobody can tell whose this line is: write it as %s" % (
                m.group(1), len(fits), " or ".join("[[%s]]" % owners.link_for(n) for n in fits)))
        job["add"][i] = line[:m.start(1)] + owners.link_for(note) + line[m.end(1):]


THREAD_LINK = re.compile(r"^(?:- \[ \] )?\[\[([^\]]*)\]\]:")
PARTY_LINE = re.compile(r"^(?:- \[ \] )?([^:\[\]]{1,60}):(?= )")


def add_todo_lines(root: Path, zone: Path, job: dict, today: datetime.date, todo) -> List[str]:
    """This wrap's new lines, added by the todo skill's Distil, so one piece of code decides what is new, what merges
    and when a thread is over its cap (#939). What Distil says of them is returned."""
    if not job["add"]:
        return []
    if not any(l.strip() == "## Inbox" for l in (zone / "Todo.md").read_text(encoding="utf-8").split("\n")):
        raise failed("Todo.md has no Inbox section to add a line to")
    older = "System/skills/todo/todo.py is older than this wrap, so its lines were not added and nothing was saved: merge the " \
            "todo.py.new beside it (ask your assistant to merge the update), then wrap again"
    if todo is None or not callable(getattr(todo, "distil", None)):
        raise failed(older)
    groups: List[Tuple[Tuple[str, str], List[str]]] = []           # lines beside each other with one thread or party: the order stays
    for want in job["add"]:
        m = THREAD_LINK.match(want)
        who = None if m else PARTY_LINE.match(want)
        whose = (m.group(1) if m else "", who.group(1) if who else "")
        if not groups or groups[-1][0] != whose:
            groups.append((whose, []))
        groups[-1][1].append(want)
    notes: List[str] = []
    for (label, party), lines in groups:
        # "line" is the line as written; "text" is its words after the thread or the party, the one form an older todo.py reads.
        plan = {"new": [{"line": l, "text": (THREAD_LINK if label else PARTY_LINE).sub("", l, count=1).strip() if label or party else l}
                        for l in lines]}
        if label:
            plan["thread"] = label
        elif party:
            plan["party"] = party
        try:
            got = todo.distil(root, zone, plan, today)
        except SystemExit as exc:                        # the script's own way to say that it cannot run here
            raise failed(str(exc).replace("todo: ", "", 1))
        lately = sum(1 for n in got["notes"] if "was not added again" in n)         # done, expired or retired lately: said, and not added
        if got["counts"]["added"] + got["counts"]["merged"] + lately < len(lines):    # nothing is half written: transact puts it all back
            raise failed(older)
        notes += got["notes"]
    return notes


def todo_module(root: Path):
    for tool in (root / "System" / "skills" / "todo" / "todo.py", HERE.parent / "skills" / "todo" / "todo.py"):
        if tool.is_file():
            spec = importlib.util.spec_from_file_location("garrick_wrap_todo", str(tool))
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            return mod
    return None


# ---------------------------------------------------------------------------
# The memory pointer


def pointer_text(job: dict, rel: str) -> str:
    """The words of the memory pointer: where the resume point is, and nothing else. Built here from the names and the
    note's path, so no word of the assistant's reaches a folder every zone's sessions load."""
    return "%s (%s zone). Resume from %s, the Resume here block. Read it before anything else in the thread." % (
        name_of(job), job["zone"], rel)


def pointer_file(text: str, rel: str, today: datetime.date) -> str:
    return "---\nsource: file:%s\ncreated: %s\n---\n%s\n" % (rel, today.isoformat(), text)


def memory_target(root: Path, path: str, job: dict, rel: str) -> Path:
    """The memory file this wrap may write, or a failure. It is a file of the assistant's own memory folder,
    `~/.claude/projects/<folder>/memory/<name>.md`, by its resolved path: the folder may be a link, the file may not.
    Codex documents no memory folder here, so none is allowed. An existing file is accepted only if it is the pointer this
    tool writes for this note; any other is never rewritten."""
    given = Path(path)
    if not given.is_absolute() or given.is_symlink():
        raise failed("the memory path is not an entry file of the assistant's memory folder")
    where = given.resolve()
    if where.suffix != ".md" or where.name.lower() == "memory.md":
        raise failed("the memory path is not an entry file of the assistant's memory folder")
    base = (Path.home() / ".claude" / "projects").resolve()
    try:
        parts = where.relative_to(base).parts
    except ValueError:
        parts = ()
    if len(parts) != 3 or parts[1] != "memory" or root in where.parents:
        raise failed("the memory path is not in the assistant's own memory folder")
    if not where.parent.is_dir():
        raise failed("the memory folder is not there")
    if where.exists():
        old = where.read_text(encoding="utf-8", errors="replace")
        match = re.match(r"---\nsource: file:(.*)\ncreated: \d{4}-\d{2}-\d{2}\n---\n(.*)\n\Z", old, re.S)
        if not (match and match.group(1) == rel and match.group(2) == pointer_text(job, rel)):
            raise failed("a file is already there that is not this wrap's pointer, and it is never rewritten")
    return where


def write_memory(where: Path, job: dict, rel: str, today: datetime.date) -> str:
    """Create the pointer; leave the one that is there. A note for the reply."""
    if not where.exists():
        where.write_text(pointer_file(pointer_text(job, rel), rel, today), encoding="utf-8")
    return ""


# ---------------------------------------------------------------------------
# Git


def git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git"] + list(args), cwd=str(repo), env=gl.own_repo_env(), capture_output=True, text=True)


def end_group(p: subprocess.Popen) -> None:
    """End what a stopped command left behind in its own process group: a hook's child that does not hear TERM. The group keeps its number as
    long as one of it lives, so only when no process has that number now is it still the group of `p`, and not a stranger's."""
    try:
        if p.poll() is not None:
            try:
                os.getpgid(p.pid)
                return                                 # the number is another process's by now
            except ProcessLookupError:
                pass
        os.killpg(p.pid, signal.SIGKILL)
    except OSError:                                    # nothing is left
        pass


def git_within(repo: Path, limit: float, *args: str) -> Tuple[Optional[int], str]:
    """One git command with its hooks, in a process group of its own: (its exit code, what it said), None for one stopped at `limit`.
    Stopped, or this run with it, it is asked first, so that git takes away its own lock file, and ended after five seconds, with all that its hooks started in that group. What it says
    goes to a file: a process that a hook leaves behind holds no pipe that this would wait for."""
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        p = subprocess.Popen(["git"] + list(args), cwd=str(repo), env=gl.own_repo_env(), stdin=subprocess.DEVNULL, stdout=out, stderr=err,
                             start_new_session=True)
        late = False
        try:
            p.wait(timeout=limit)
        except BaseException as exc:
            for sig in (signal.SIGTERM, signal.SIGKILL):
                try:
                    os.killpg(p.pid, sig)
                    p.wait(timeout=5)
                    break
                except (OSError, subprocess.TimeoutExpired):
                    continue
            end_group(p)
            if not isinstance(exc, subprocess.TimeoutExpired):
                raise
            late = p.returncode != 0
        said = []
        for f in (err, out):
            f.seek(0)
            said.append(f.read().decode("utf-8", "replace"))
    return None if late else p.returncode, "\n".join(said)


def commit_trailers() -> List[str]:
    """`-m <trailers>` for a commit made on behalf of a recorded action: the operation's id and payload hash, which the
    status page's page_action.py hands over in GARRICK_COMMIT_TRAILERS (#716), so that git's history says whether the
    wrap was committed. Only that exact shape is taken; anything else is left out, as scaffold.py does."""
    text = os.environ.get("GARRICK_COMMIT_TRAILERS", "")
    if re.fullmatch(r"Garrick-Op: [0-9a-f]{8,32}\nGarrick-Payload: [0-9a-f]{64}", text):
        return ["-m", text]
    return []


def literal(path: str) -> str:
    return ":(literal)" + path


def head_of(repo: Path) -> str:
    r = git(repo, "rev-parse", "--verify", "-q", "HEAD")
    return r.stdout.strip() if r.returncode == 0 else ""


def staged_now(repo: Path) -> List[str]:
    return [p for p in git(repo, "diff", "--cached", "--no-renames", "--name-only", "-z").stdout.split("\0") if p]


def staged_entries(repo: Path, files: List[str]) -> Dict[str, str]:
    """{file: its entry as `update-index --cacheinfo` takes it, or "" for one staged as removed}, for those of `files` staged already."""
    held = {f: "" for f in staged_now(repo) if f in files}
    for row in git(repo, "ls-files", "-s", "-z", "--", *[literal(f) for f in held]).stdout.split("\0") if held else []:
        meta, _, name = row.partition("\t")
        if name in held:
            mode, sha, _stage = meta.split()
            held[name] = "%s,%s,%s" % (mode, sha, name)
    return held


def unstage(repo: Path, files: List[str], held: Dict[str, str], wait: float = 10) -> bool:
    """`files` as they were in the index before this wrap staged them, and nothing else. The app's own commit may hold the index for a
    moment, so this waits for it. False when it could not be done."""
    steps = [["reset", "-q", "--"] + [literal(f) for f in files if f not in held]] if any(f not in held for f in files) else []
    steps += [["update-index", "--add", "--cacheinfo", entry] if entry else ["update-index", "--force-remove", "--", f] for f, entry in held.items()]
    until = time.time() + wait
    for step in steps:
        while git(repo, *step).returncode != 0:
            if time.time() > until:
                return False
            time.sleep(0.1)
    return True


def changed_among(repo: Path, places: List[str]) -> List[str]:
    """The files git reports as changed or new under `places` (zone-relative paths, files or folders), by name."""
    r = git(repo, "status", "--porcelain=v1", "-z", "--untracked-files=all", "--", *[literal(p) for p in places])
    if r.returncode != 0:
        raise failed("git could not list what changed: %s" % " ".join(r.stderr.split())[:200])
    out, parts = [], [p for p in r.stdout.split("\0") if p]
    skip = False
    for entry in parts:
        if skip:
            skip = False
            continue
        code, name = entry[:2], entry[3:]
        if "R" in code or "C" in code:
            skip = True
        out.append(name)
    return out


def in_a_merge(repo: Path) -> bool:
    """Whether git is in the middle of a merge or a cherry-pick, where it takes no commit of named files."""
    return any(git(repo, "rev-parse", "-q", "--verify", name).returncode == 0 for name in ("MERGE_HEAD", "CHERRY_PICK_HEAD"))


def landed(repo: Path, head0: str, message: str) -> bool:
    """Whether the commit was made all the same, by a git that was stopped at its very end: the one after `head0`, with this message."""
    now = head_of(repo)
    if not now or now == head0:
        return False
    parents, _, said = git(repo, "log", "-1", "--format=%P%x00%B", now).stdout.partition("\0")
    return parents.split()[:1] == ([head0] if head0 else []) and " ".join(said.split()).startswith(" ".join(message.split()))


def hook_sentence(text: str) -> str:
    lines = [" ".join(l.split()) for l in text.splitlines() if l.strip()]
    return " ".join(lines)[:600]


class Snapshot:
    """What the files this wrap may write held before it wrote them, so that every outcome but *saved* can put
    them back. A folder is kept by its files: a file made since is removed."""

    def __init__(self):
        self.files: Dict[Path, Optional[bytes]] = {}
        self.folders: List[Path] = []
        self.existed: Dict[Path, bool] = {}
        self.wrote: Dict[Path, Optional[bytes]] = {}       # the note, the list and its ledger, as this run last wrote them
        self.ours: Dict[Path, List[bytes]] = {}            # what else this run may have put there: each step of the note
        self.note: Optional[Tuple[Path, Path, str]] = None     # the note, its history folder, and the entry this run wrote in it
        self.archive: Optional[Path] = None                # where this run moved done lines of the list to
        self.commit: Optional[str] = None                  # the commit, once it is made: from then on nothing is put back

    def written(self, *paths: Path) -> None:
        """These files hold what this run wrote. One that holds something else at the end was saved by another session, and stays."""
        for path in paths:
            self.wrote[path] = path.read_bytes() if path.is_file() else None

    def take(self, path: Path) -> None:
        if path not in self.files:
            self.files[path] = path.read_bytes() if path.is_file() else None

    def take_folder(self, folder: Path) -> None:
        self.folders.append(folder)
        self.existed[folder] = folder.is_dir()
        if folder.is_dir():
            for p in folder.rglob("*"):
                if p.is_file():
                    self.take(p)

    def changed(self) -> List[Path]:
        """The files of the kept folders that this run made or changed, and no other: another session's file there is
        none of them."""
        out = []
        for folder in self.folders:
            if folder.is_dir():
                for p in sorted(folder.rglob("*")):
                    if p.is_file() and (p not in self.files or self.files[p] != p.read_bytes()):
                        out.append(p)
        return out

    def saved_since(self, path: Path) -> bool:
        if path not in self.wrote:
            return False
        now = path.read_bytes() if path.is_file() else None
        return now != self.wrote[path] and now not in self.ours.get(path, ())

    def staying(self, todo: Path) -> List[str]:
        """The words of the lines this run wrote that stand on a list another session saved since, so that `restore()` leaves them there."""
        if not self.wrote.get(todo) or not self.saved_since(todo) or not todo.is_file():
            return []
        had, wrote, now = [set(data.decode("utf-8", "replace").split("\n")) for data in (self.files.get(todo) or b"", self.wrote[todo], todo.read_bytes())]
        out = []
        for line in self.wrote[todo].decode("utf-8", "replace").split("\n"):
            if line.startswith("- [") and line in now and line in wrote - had:
                out.append(ns.words(line)[:80] + (" (done)" if not ns.is_open(line) else " (marked as next)" if ns.tagged(line) else ""))
        return out

    def note_stays(self) -> str:
        """What to say of a note somebody edited after this run wrote it: `restore()` leaves it as it is. "" for one that goes back."""
        if self.note is None or not self.saved_since(self.note[0]):
            return ""
        path, _, entry = self.note
        ours = path.is_file() and entry in path.read_text(encoding="utf-8", errors="replace")
        return "The note was edited meanwhile, so it was left as it is" + (
            ", with this wrap's entry in it: take that out before you wrap again" if ours else "")

    def restore(self) -> None:
        kept = [self.archive] if self.archive is not None and self.saved_since(self.archive.parent / "Todo.md") else []
        if self.note is not None and self.saved_since(self.note[0]):
            kept.append(self.note[1])                       # the entries that left the note are in its history, and nowhere else
        for folder in self.folders:
            if folder.is_dir():
                for p in sorted(folder.rglob("*")):
                    if p.is_file() and p not in self.files:
                        self.files[p] = None
        for path, data in self.files.items():
            try:
                if self.saved_since(path) or any(k in path.parents for k in kept):    # what moved off a file that stays: it stays too
                    continue
                if data is None:
                    if path.is_file():
                        path.unlink()
                elif not path.is_file() or path.read_bytes() != data:
                    path.write_bytes(data)
            except OSError:
                pass
        for folder, there in self.existed.items():          # a folder this run made, and nothing now in it
            try:
                if not there and folder.is_dir() and not any(folder.iterdir()):
                    folder.rmdir()
            except OSError:
                pass


# ---------------------------------------------------------------------------
# The wrap


def receipt(outcome: str, say: str, commit: str = "", files=(), notes=()) -> dict:
    return {"outcome": outcome, "say": say, "commit": commit, "files": list(files), "notes": [n for n in notes if n]}


def name_of(job: dict) -> str:
    return "%s, %s" % (job["project"], job["thread"]) if job.get("thread") else job["project"]


def note_now(root: Path, job: dict) -> Optional[Tuple[Path, bytes]]:
    """The note this wrap is about, and what it holds now: what the words of the wrap may rest on. None where it cannot be read yet."""
    try:
        note = resume_note(root, job["zone"], job["project"], job.get("thread"))
        return None if note is None else (note, note.read_bytes())
    except (Stop, OSError, ValueError):
        return None


def run(root, data, today: Optional[datetime.date] = None, before_commit: Optional[Callable[[], None]] = None,
        wait: Optional[float] = None) -> dict:
    """Wrap one thread from `data`; returns the receipt. `before_commit` is a seam for tests: it runs after the
    files are written and before the commit, where another session could move the repository.

    The whole wrap is one turn in its zone (#1089): it takes the lock of the app's actions before it reads the note and the
    list, and gives it back when its commit has ended, or the files are back, and its own lock is gone. The zone's lock comes first;
    the wrap's own never waits, so the two cannot block each other. `wait` is how long it waits for its turn."""
    root = Path(root).resolve()
    today = today or datetime.date.today()
    try:
        job = check_input(data)
        if work is None:
            raise failed(NO_READER)
        for tool, needs in ((ns, "open_lock"), (wl, "has_turn")):       # an update that stopped half way, or a file it left as it was
            if not hasattr(tool, needs):
                raise failed(MIXED % (tool.__name__ + ".py"))
        zone = root / "Zones" / job["zone"]
        base = zone / job["project"]
        if not zone.is_dir() or not base.is_dir() or zone.resolve().parent != (root / "Zones").resolve() \
                or base.resolve().parent != zone.resolve():
            raise failed("that zone or project is not in this workspace")
        if job.get("thread") and not (base / "Threads" / job["thread"]).is_dir():
            raise failed("that thread is not in this project")
        first = note_now(root, job)
        if first is not None and job["lock"] == "take" and wl.running(wl.lock_path(root, first[0].relative_to(root).as_posix())):
            return receipt("failed", "Failed: a wrap of %s is already running." % name_of(job))
    except Stop as stop:
        release_held(root, data)
        return receipt(stop.outcome, say_for(stop.outcome, stop.why, data))
    except (OSError, ValueError) as exc:
        release_held(root, data)
        return receipt("failed", say_for("failed", "a file could not be read: %s" % exc, data))
    began = False
    try:
        with ns.zone_lock(zone, ZONE_WAIT if wait is None else wait, strict=False) as held:
            began = True
            out = in_turn(root, data, job, zone, first, today, before_commit)
    except ns.Busy:
        who = wl.busy_words(zone).replace(", and nothing was changed", "")
        return receipt("failed", say_for("failed", "%s, and nothing was written. Wait until it has ended, then run the wrap again" % who, data))
    except Stop as stop:                               # the limit of the whole run, met while it waited
        return receipt(stop.outcome, say_for(stop.outcome, stop.why, data))
    finally:
        if not began:                                  # it never had its turn, or was stopped while it waited
            release_held(root, data)
    if not held:
        out["notes"].append("Garrick's folder for locks could not be used, so a change in the app at the same moment was not held back.")
    return out


def in_turn(root: Path, data, job: dict, zone: Path, first, today: datetime.date, before_commit) -> dict:
    """The wrap itself, in its turn. `first` is the note as it was before the wait."""
    try:
        note = resume_note(root, job["zone"], job["project"], job.get("thread"))
        if note is None:
            raise failed("no Resume here block was found for it: not in the thread's note, and the project's hub keeps none")
        if zone.resolve() not in note.resolve().parents:
            raise failed("the note is not inside its zone")
        text = note.read_text(encoding="utf-8")
        if first is not None and first != (note, text.encode("utf-8")):
            raise Stop("conflict", "%s changed while the wrap waited for its turn" % name_of(job))
        status = str(gl.parse_frontmatter_text(text).get("status") or "active").lower()
        if status in ("done", "parked"):
            raise failed("%s is %s, so it is not wrapped; open or wake it first" % (name_of(job), status))
        rel = note.relative_to(root).as_posix()
        in_zone = note.relative_to(zone).as_posix()
        problem = gl.wall_hook_problem(zone)
        if problem:
            raise failed(problem)
        new_text = new_note_text(text, job, today)
        memory = memory_target(root, job["memory"], job, rel) if job.get("memory") else None
        todo_path = zone / "Todo.md"
        for place in (todo_path, zone / "archive", note.parent / hist.FOLDER):     # a link that leaves the zone is never written through
            if (place.exists() or place.is_symlink()) and zone.resolve() not in (place.resolve(), *place.resolve().parents):
                raise failed("%s leads out of the %s zone, so nothing was written" % (place.name, job["zone"]))
        if (job["add"] or job["tick"]) and not todo_path.is_file():
            raise failed("the %s zone has no Todo.md" % job["zone"])
        full_links(root, zone, job, note)
        settle(root, zone, job, note, today)
        new_text = new_note_text(text, job, today)
        todo = todo_module(root) if todo_path.is_file() else None
        if todo_path.is_file() and todo is None:
            raise failed("the todo skill is not here, so the list cannot be archived")
    except Stop as stop:
        release_held(root, data)
        return receipt(stop.outcome, say_for(stop.outcome, stop.why, data))
    except (OSError, ValueError) as exc:
        release_held(root, data)
        return receipt("failed", say_for("failed", "a file could not be read: %s" % exc, data))

    locked = False
    if job["lock"] == "take":
        try:
            if not wl.start(root, rel):
                return receipt("failed", "Failed: a wrap of %s is already running." % name_of(job))
        except (ValueError, OSError) as exc:
            return receipt("failed", "Failed: the wrap could not take its lock: %s." % exc)
        locked = True
    saved = False
    snap = Snapshot()
    try:
        wl.has_turn(root, rel)                         # also in a lock the band took: from now on it is a wrap that runs
        out = transact(root, zone, job, note, in_zone, rel, text, new_text, todo, today, snap, before_commit, memory)
        saved = out["outcome"] == "saved"
        return out
    except BaseException as exc:                       # a wrap that ends here, an interrupt, or a fault: put the files back, release the lock
        if snap.commit is not None:                    # it came after the commit: the wrap is saved, and stays
            saved = True
            if isinstance(exc, (KeyboardInterrupt, SystemExit)):
                raise
            return receipt("saved", "Saved: %s is wrapped." % name_of(job), snap.commit)
        stay = snap.staying(zone / "Todo.md"), snap.note_stays()
        snap.restore()
        if isinstance(exc, (KeyboardInterrupt, SystemExit)):
            raise
        if isinstance(exc, Stop):
            return receipt(exc.outcome, say_for(exc.outcome, exc.why, job, stay))
        if isinstance(exc, OSError):
            return receipt("failed", say_for("failed", "a file could not be read or written: %s" % (exc.strerror or exc), job, stay))
        return receipt("failed", "Failed: %s: %s." % (type(exc).__name__, exc))
    finally:
        if saved:
            wl.end(root, rel)
        else:
            wl.end(root, rel, abandon=True)


def release_held(root: Path, data) -> None:
    """A lock the band took stays the wrap's to release even when the wrap fails before it starts. The input may be what
    failed, so only a request that says `held` and names its folders plainly is read; the lock is the one of the thread's
    note or of the hub, whichever the band took."""
    if not isinstance(data, dict) or data.get("lock") != "held":
        return
    names = [data.get(k) for k in ("zone", "project")] + ([data["thread"]] if data.get("thread") else [])
    if not all(isinstance(n, str) and n and "/" not in n and "\\" not in n and n not in (".", "..") for n in names):
        return
    zone, project = names[0], names[1]
    notes = ["Zones/%s/%s/%s.md" % (zone, project, project)]
    if len(names) == 3:
        notes.insert(0, "Zones/%s/%s/Threads/%s/%s.md" % (zone, project, names[2], names[2]))
    for rel in notes:
        try:
            wl.end(root, rel, abandon=True)
        except (ValueError, OSError):
            pass


def say_for(outcome: str, why: str, job, stay=((), "")) -> str:
    """The receipt's sentence. `stay` is what `Snapshot.staying()` found, lines of this wrap that are on the list all the same, and
    what `Snapshot.note_stays()` says of a note that was edited."""
    lines, note = stay
    left = " ".join((["Still on the list, because it was saved meanwhile: %s." % "; ".join(lines)] if lines else []) + ([note + "."] if note else []))
    if outcome == "refused":
        return ("Refused: %s %s" % (why, left)).rstrip()          # the hook's own sentence, as it said it
    why = why.rstrip(".")
    if outcome == "conflict":
        return "Conflict: %s. %s; run the wrap again." % (why, left[:-1] if left else "Nothing was saved")
    return ("Failed: %s. %s" % (why, left)).rstrip()


def transact(root, zone, job, note, in_zone, rel, text, new_text, todo, today, snap, before_commit, memory) -> dict:
    head0 = head_of(zone)
    notes: List[str] = []
    snap.take(note)
    original = note.read_bytes()
    if original != text.encode("utf-8"):
        raise Stop("conflict", "%s changed while the wrap was being written" % name_of(job))
    todo_path = zone / "Todo.md"
    archive_dir = zone / "archive"
    history_dir = note.parent / hist.FOLDER
    snap.take_folder(archive_dir)
    snap.take_folder(history_dir)
    snap.take(zone / ns.LEDGER)
    if todo_path.is_file():
        snap.take(todo_path)
    # 1. the Todo ticks, the new lines and the mark: the line the note will name is there before the note names it
    if todo is not None:
        before = todo_path.read_text(encoding="utf-8")
        changed = todo_ticks_after(before, job, today)
        if changed != before:
            todo_path.write_text(changed, encoding="utf-8")
        notes += add_todo_lines(root, zone, job, today, todo)
        snap.written(todo_path, zone / ns.LEDGER)
        notes += mark(root, zone, job, note, today)
        snap.written(todo_path, zone / ns.LEDGER)
    # 2. the note: written only if it is still what was read
    mine = new_text.encode("utf-8")
    snap.note = (note, history_dir, job["entry"])      # before each write, what it will put there: a stop at any moment can tell it from an edit
    snap.wrote[note], snap.ours[note] = mine, [original]
    if not gl.write_if_unchanged(note, new_text, original):
        raise Stop("conflict", "%s changed while the wrap was being written" % name_of(job))
    # 3. the history mover, on the note just written. An edit saved while it runs is none of the texts below, so it stays, and the
    # history with it; only one saved between the mover's last look at the note and its write, a moment later, is lost to the mover.
    snap.take(note.with_name(note.name + ".tmp-history"))
    snap.ours[note].append(hist.compute(root, note, today)[0].new_text.encode("utf-8"))
    moved = hist.apply(root, note, today)
    if moved.error:
        raise failed("the older entries could not be moved to history: %s" % moved.error)
    if moved.skipped:
        notes.append("History: %s" % moved.skipped)
    if snap.saved_since(note):
        raise Stop("conflict", "%s changed while the wrap ran" % name_of(job))
    after_history = note.read_bytes()
    # 4. the archive of what was ticked before today
    if todo is not None:
        archived = todo.archive(zone, today)
        snap.written(todo_path, zone / ns.LEDGER)
        snap.archive = archive_dir if archived else None
        if archived:
            notes.append("%d done line%s moved to the archive." % (archived, "" if archived == 1 else "s"))
    words = hist.resume_words(note.read_text(encoding="utf-8"))
    cap = hist.limits(root)["resume-max-words"]
    if words > cap:
        notes.append("The Resume block is %d words, over its %d. Want a shorter one?" % (words, cap))
    # 5. what changed, by name
    places = [in_zone, "Todo.md"] + [p.relative_to(zone).as_posix() for p in snap.changed()]       # the files it wrote, by name
    files = changed_among(zone, places)
    if before_commit is not None:
        before_commit()
    if head_of(zone) != head0:
        raise Stop("conflict", "another session committed in the %s zone while the wrap ran" % job["zone"])
    if note.read_bytes() != after_history:
        raise Stop("conflict", "%s changed while the wrap ran" % name_of(job))
    if not files:
        notes.append("There was nothing to commit: the note was already current.")
        commit = ""
    else:
        commit = commit_files(zone, job, files, head0, snap)
    if memory is not None:
        try:
            extra = write_memory(memory, job, rel, today)
            notes.append(extra)
        except OSError as exc:
            notes.append("The memory pointer was not written: %s." % exc)
    say = "Saved: %s is wrapped." % name_of(job)
    return receipt("saved", say, commit, files, notes)


def commit_files(zone: Path, job: dict, files: List[str], head0: str, snap: Snapshot) -> str:
    """One commit of these files and no other; its id. With no commit, the index is again as it was. The files are named to the commit
    too, not only staged: what another program stages meanwhile stays staged, and is none of this commit."""
    held, wait = staged_entries(zone, files), 10
    try:
        added = git(zone, "add", "--", *[literal(f) for f in files])
        if added.returncode != 0:                      # git may be held for good by a lock left behind: no wait then
            wait = 0
            raise failed(lock_or(added.stderr, "git could not stage the files: %s" % " ".join(added.stderr.split())[:200]))
        if set(staged_now(zone)) - set(files):
            raise failed("other files were already staged in the %s zone, so nothing was committed" % job["zone"])
        named = [] if in_a_merge(zone) else ["--"] + [literal(f) for f in files]
        code, said = git_within(zone, COMMIT_LIMIT, "commit", "-q", "-m", job["message"], *commit_trailers(), *named)
        if code != 0 and not landed(zone, head0, job["message"]):
            if code is None:
                raise failed("the wall check was still running after %d minutes and was stopped. Run the wrap again: a second check is often "
                             "shorter" % round(COMMIT_LIMIT / 60))
            if any(w in said.lower() for w in GIT_OWN):
                raise failed(lock_or(said, "git did not commit: %s" % hook_sentence(said)[:300]))
            raise Stop("refused", hook_sentence(said) or "the zone's hook refused the commit")
        if code != 0:
            unstage(zone, files, {}, wait)             # git was stopped before it wrote the index: as the commit has them
        snap.commit = git(zone, "rev-parse", "--short", "HEAD").stdout.strip()
        return snap.commit
    except BaseException as exc:
        if landed(zone, head0, job["message"]):        # stopped, but after the commit: the wrap is saved
            snap.commit = head_of(zone)[:12]
            unstage(zone, files, {}, wait)
            raise
        if not unstage(zone, files, held, wait) and wait and isinstance(exc, Stop):
            exc.why = "%s. The wrap's files are still staged, because another git command holds the zone" % exc.why.rstrip(".")
        raise


# ---------------------------------------------------------------------------
# The command line


STOPS = (signal.SIGTERM, signal.SIGINT, signal.SIGHUP, signal.SIGALRM)


def stopped(sig, _frame) -> None:
    """Asked to stop, or past RUN_LIMIT: the wrap ends here and puts its files back, and a second signal does not stop it in the middle of
    that. A handler that does nothing, and not SIG_IGN, which the git commands it still runs would inherit."""
    for s in STOPS:
        if signal.getsignal(s) != signal.SIG_IGN:
            signal.signal(s, lambda *_: None)
    if sig == signal.SIGALRM:
        raise failed("the wrap took longer than %d minutes and was stopped" % round(RUN_LIMIT / 60))
    raise KeyboardInterrupt() if sig == signal.SIGINT else SystemExit(128 + sig)


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Wrap one thread from the assistant's words: the transaction, with a receipt.")
    ap.add_argument("--input", default="-", help="the JSON file, or - for standard input")
    ap.add_argument("--json", action="store_true", help="print the receipt as JSON")
    ap.add_argument("--root", help="the workspace (default: the one this script sits in)")
    ap.add_argument("--today", help=argparse.SUPPRESS)
    try:
        args = ap.parse_args(argv)
    except SystemExit as exc:
        if exc.code:
            wl.drop_request(HERE.parents[1], sys.stdin)
        raise
    root = Path(args.root).resolve() if args.root else HERE.parents[1]
    for sig in STOPS:
        if signal.getsignal(sig) != signal.SIG_IGN:
            signal.signal(sig, stopped)
    signal.setitimer(signal.ITIMER_REAL, RUN_LIMIT)
    folder, why = None, ""
    try:
        if args.input == "-":
            raw, folder, why = wl.take_request(root, sys.stdin)
        else:
            with open(args.input, encoding="utf-8") as given:
                raw, folder, why = wl.take_request(root, given)
        try:
            data = json.loads(raw)
        except ValueError:
            if not why:
                raise
            data = None
    except (OSError, ValueError):
        out = receipt("failed", "Failed: the input is not readable JSON.")
    else:
        today = datetime.date.fromisoformat(args.today) if args.today else None
        if not why and isinstance(data, dict):
            why = wl.request_elsewhere(folder, (data.get("zone"), data.get("project"), data.get("thread")))
        crossed = wl.crossing(root, data.get("zone")) if isinstance(data, dict) else ""
        if crossed:                             # a lock on the other zone's note is not this session's to release
            out = receipt("failed", "Failed: %s." % crossed)
        elif why:
            release_held(root, data)
            out = receipt("failed", "Failed: %s." % why)
        else:
            out = run(root, data, today)
    if args.json:
        print(json.dumps(out, ensure_ascii=False))
    else:
        print("\n".join([out["say"]] + out["notes"]))
    return 0 if out["outcome"] == "saved" else 1


if __name__ == "__main__":
    sys.exit(main())
