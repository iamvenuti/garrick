#!/usr/bin/env python3
"""todo_lines.py: read and edit the action lines in a zone's notes, for the
status page's Todo list. Standard library only.

A line is an Obsidian Tasks line: `- [ ]`, optionally opening with
`[[Thread]]: `, then the text, `#tags`, `· [src](…)`, any `(also in …)`, and
the Tasks fields last: priority, `📅` due, `⏳` scheduled (on a `#waiting`
line, the day to chase). The fields stay at the end, because Tasks reads them
nowhere else.

The tasks that count are every top-level `- [ ]` line in the zone's notes,
outside code fences and not under an `## Active threads` heading, whose lines
are workstreams, not actions. The zone's notes are what the check reads as
its notes, through the workspace's own `garrick_lib.live_files()`: no
archive, build output, hidden or template folder, no installed package or
cache (`node_modules/`, `.venv/`, `dist/`), and nothing in a repository of
its own or a Garrick checkout kept inside a project. Of those, a note the
vault's Obsidian excludes (`userIgnoreFilters` in `.obsidian/app.json`) is
left out too, as the page's graph leaves it out; the zone's `Todo.md` always
counts.

A line is addressed by its file and `key()`, a hash of its exact text. An
edit made from a page built before the line last changed finds no match and
is refused, rather than landing on a different line. The editing functions
are here for the page's actions, a preview feature; the page itself only reads.
"""
import datetime as dt
import hashlib
import importlib.util
import json
import os
import re
from pathlib import Path

PRIORITY = re.compile(r" *([🔺⏫🔼🔽⏬])️?")
DATE = re.compile(r" *((?:📅|📆|🗓|⏳|⌛|🛫|➕|✅|❌)️? *\d{4}-\d{2}-\d{2})")
DUE = re.compile(r"(?:📅|📆|🗓)️? *(\d{4}-\d{2}-\d{2})")
SCHEDULED = re.compile(r"(?:⏳|⌛)️? *(\d{4}-\d{2}-\d{2})")
LABEL = re.compile(r"^\[\[([^\]]*)\]\]:\s*")
UNSURE = re.compile(r"^⚠️ thread\?:\s*")
SRC = re.compile(r"\s*·\s*\[src\]\(([^)\s]*)\)")
ALSO = re.compile(r"\s*\(also in ((?:[^()]|\([^()]*\))*)\)")
MDLINK = re.compile(r"\[([^\]]*)\]\(([^)\s]*)\)")
# A tag holds a character that is not a digit, as in Obsidian: `#351` and `#351,` are text.
TAG = re.compile(r"(?<!\S)#(?!\d+(?![\w/-]))[^\s#]+")
# The mark of a thread's next step (#1082): System/tools/next_step.py's expression, held equal by a test. Any other form is the user's own tag.
NEXT = re.compile(r"(?<!\S)#next(?!\S)")
MARKED = "to mark a line as the next step, use Mark as next: #next is not written with a line's words"
# What the walk leaves out when no garrick_lib with live_files() can be found:
# the folders this file skipped before the check's walk was shared with it.
SKIP_DIRS = {"archive", "_template", ".obsidian", ".git", ".trash"}
HERE = Path(__file__).resolve().parent
LEDGER = ".todo-seen.json"
MOVED = "moved"            # in it, the keys a line had before a mark came or went, as next_step.py writes them
SECTIONS = ("Inbox", "This week", "Waiting on", "Soon", "Someday")


def key(line):
    """The same key in every tool that addresses a line."""
    return hashlib.sha1(line.rstrip().encode("utf-8")).hexdigest()[:16]


def same_action(line):
    """What `add()` compares to refuse a line the list already holds: the
    label and the tags, since a line against another thread or carrying
    another tag is another action; and the text, read as it would be heard:
    one space between words, no case, no trailing stop. The Tasks fields are
    left out, because a date says when to do a thing and not what to do, so
    is the tag `#next`, which says the same of a line, and so are the
    `· [src]` and `(also in …)` the todo skill writes, which say where it
    came from. The todo skill's rule is that two lines are the same
    action when they share the thread, the person and the thing to deliver,
    whatever the wording; this is as near to that as a comparison gets."""
    body = line[6:] if line.startswith(("- [ ] ", "- [x] ")) else line
    body = ALSO.sub("", SRC.sub("", body))
    body = NEXT.sub("", DATE.sub("", PRIORITY.sub("", body)))
    return re.sub(r"\s+", " ", body).strip().rstrip(".!").casefold()


def fields_last(line):
    """Priority and date fields to the end, in their order, priority first."""
    prio = [m.group(1) for m in PRIORITY.finditer(line)]
    dates = [m.group(1) for m in DATE.finditer(line)]
    if not prio and not dates:
        return line
    return " ".join([DATE.sub("", PRIORITY.sub("", line)).rstrip()] + prio + dates)


def parse(line):
    """The parts of a task line the page shows."""
    body = line[6:].rstrip()
    label = unsure = None
    m = LABEL.match(body)
    if m:
        label = m.group(1)
        body = body[m.end():]
    elif UNSURE.match(body):
        unsure = True
        body = UNSURE.sub("", body)
    src = SRC.search(body)
    also = [(t, u) for part in ALSO.findall(body) for t, u in MDLINK.findall(part)]
    due, sch = DUE.search(body), SCHEDULED.search(body)
    prio = PRIORITY.search(body)
    tags = TAG.findall(body)
    text = ALSO.sub("", SRC.sub("", body))
    text = DATE.sub("", PRIORITY.sub("", text))
    text = TAG.sub("", text)
    text = re.sub(r"\s{2,}", " ", text).strip()
    thread = None
    if label:
        target, _, alias = label.partition("|")
        thread = (alias or target.split("#", 1)[0].rsplit("/", 1)[-1]).strip()
    return {"thread": thread, "target": label.partition("|")[0].split("#", 1)[0] if label else None,
            "unsure": bool(unsure), "text": text, "src": src.group(1) if src else None, "also": also,
            "due": due.group(1) if due else None, "scheduled": sch.group(1) if sch else None,
            "priority": prio.group(1) if prio else None, "tags": tags,
            "waiting": any(t.startswith("#waiting") for t in tags)}


_LIBS = {}


def _lib_places(ws):
    """Where a garrick_lib.py may be, as prefs.py looks: the workspace's own,
    the one beside this folder (an extra sits in System/, a step from
    System/tools/), then a Garrick clone's template/, as the tests run."""
    if ws is not None:
        yield ws / "System" / "tools" / "garrick_lib.py"
    yield HERE.parent / "tools" / "garrick_lib.py"
    yield HERE.parent.parent / "template" / "System" / "tools" / "garrick_lib.py"


def walk_lib(ws):
    """The first garrick_lib with live_files() in it, or None: one older than
    the shared walk has none, and the walk below falls back to SKIP_DIRS."""
    if ws not in _LIBS:
        found = None
        for src in _lib_places(ws):
            if not src.is_file():
                continue
            try:
                spec = importlib.util.spec_from_file_location("garrick_todo_walk_lib", str(src))
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
            except Exception:
                continue
            if callable(getattr(mod, "live_files", None)):
                found = mod
                break
        _LIBS[ws] = found
    return _LIBS[ws]


def vault_of(top, folder):
    """The Obsidian vault a folder's notes belong to: the nearest folder at or
    above it, up to `top` (the workspace root), that holds a .obsidian folder."""
    folder, top = Path(folder), Path(top)
    for f in (folder, *folder.parents):
        if (f / ".obsidian").is_dir():
            return f
        if f == top or f == f.parent:
            return None
    return None


def ignore_filters(vault):
    """The vault's Excluded files (.obsidian/app.json, `userIgnoreFilters`): a
    path prefix or a /regex/ each. Empty when there are none or they do not read."""
    out = []
    if vault is None:
        return out
    try:
        with open(os.path.join(str(vault), ".obsidian", "app.json"), encoding="utf-8") as f:
            data = json.load(f)
        for flt in data.get("userIgnoreFilters") or []:
            if not isinstance(flt, str) or not flt:
                continue
            try:
                out.append(re.compile(flt[1:-1]) if len(flt) > 2 and flt.startswith("/") and flt.endswith("/") else flt)
            except re.error:
                continue
    except (OSError, ValueError, AttributeError, TypeError):
        return []
    return out


def ignored(rel, filters):
    """Whether a path inside the vault, `/`-separated, is one Obsidian excludes."""
    return any(f.search(rel) if hasattr(f, "search") else rel.startswith(f) for f in filters)


def _old_walk(zone_dir):
    for d, dirs, files in os.walk(zone_dir):
        dirs[:] = sorted(x for x in dirs if x not in SKIP_DIRS)
        for f in sorted(files):
            yield os.path.join(d, f)


def notes(zone_dir):
    """Every Markdown note of the zone, as the module's docstring says."""
    zone = Path(os.path.abspath(str(zone_dir)))
    ws = zone.parent.parent if zone.parent.name == "Zones" else None
    lib = walk_lib(ws)
    files = (str(p) for p in lib.live_files(zone_dir)) if lib is not None else _old_walk(zone_dir)
    vault = vault_of(ws or zone, zone)
    filters = ignore_filters(vault)
    for path in files:
        if not path.endswith(".md"):
            continue
        if filters and os.path.relpath(path, str(zone_dir)) != "Todo.md":
            rel = Path(os.path.abspath(path)).relative_to(vault).as_posix()
            if ignored(rel, filters):
                continue
        yield path


def _scan(zone_dir):
    """(relative file, `## ` section, line) for every top-level task line in the
    zone's live notes, open or ticked, outside code fences and `Active threads`."""
    for path in notes(zone_dir):
        rel = os.path.relpath(path, zone_dir)
        heading, section, fence = "", None, False
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                lines = f.read().split("\n")
        except OSError:
            continue
        for line in lines:
            if line.startswith("```"):
                fence = not fence
                continue
            if fence:
                continue
            if re.match(r"#{1,6} ", line):
                heading = line
                if line.startswith("## "):
                    section = line[3:].strip()
                continue
            if line.startswith(("- [ ] ", "- [x] ")) and "Active threads" not in heading:
                yield rel, section if rel == "Todo.md" else None, line


def tasks(zone_dir):
    """Every open task in a zone: dicts with file (relative), section (the
    `## ` heading it sits under, in Todo.md), line, key, and parse()."""
    return [dict(parse(line), file=rel, section=sec, line=line, key=key(line))
            for rel, sec, line in _scan(zone_dir) if line.startswith("- [ ] ")]


def done_on(zone_dir, day):
    """Lines ticked on `day` and still in the zone's notes (Todo.md keeps them
    until they are archived). Keyed as the open line was, so an undo finds
    them."""
    stamp = re.compile(r"✅\uFE0F? *" + day.isoformat())
    return [dict(parse(_reopened(line)), file=rel, section=sec, line=line, key=key(_reopened(line)))
            for rel, sec, line in _scan(zone_dir) if line.startswith("- [x] ") and stamp.search(line)]


# ------------------------------------------------------------------- editing
class NotFound(Exception):
    pass


def _load(path):
    with open(path, encoding="utf-8") as f:
        return f.read().split("\n")


def _save(path, lines):
    tmp = path + ".new"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    os.replace(tmp, path)


def moved(zone_dir):
    """Old key -> new key, for the lines of Todo.md whose mark came or went, until each is archived."""
    try:
        with open(os.path.join(zone_dir, LEDGER), encoding="utf-8") as f:
            found = json.load(f).get(MOVED)
    except (OSError, ValueError, AttributeError):
        return {}
    return {a: b for a, b in found.items() if isinstance(a, str) and isinstance(b, str)} if isinstance(found, dict) else {}


def live_key(zone_dir, rel, k, reopen=False):
    """`k` itself if a line in the note still has that key, or None: the
    precheck operations.py declares for the Todo verbs, answered with the
    same hash and the same reading of the file as the edits below make, so a
    request that passes it cannot then land on another line."""
    try:
        _find(_load(os.path.join(zone_dir, rel)), k, reopen)
    except (NotFound, OSError):
        return None
    return k


def _find(lines, k, reopen=False):
    for i, l in enumerate(lines):
        if not reopen and l.startswith("- [ ] ") and key(l) == k:
            return i
        if reopen and l.startswith("- [x] ") and key(_reopened(l)) == k:
            return i
    raise NotFound


def _reopened(line):
    return re.sub(r" ✅️? *\d{4}-\d{2}-\d{2}", "", "- [ ] " + line[6:]).rstrip()


def _rekey(zone_dir, old, new, day=None, same=True):
    """Carry a line's first-seen date to its new text, so an edit made from
    the page does not restart its 14 days in the Inbox. `day` starts them on
    that day instead: the line lost its `#next`, which kept it from expiring.
    With other words (`same` false) no older key leads to the line any more:
    a tick of the old words is never a tick of the new ones."""
    ledger = os.path.join(zone_dir, LEDGER)
    try:
        with open(ledger) as f:
            seen = json.load(f)
    except (OSError, ValueError):
        return
    led = seen.get(MOVED) if isinstance(seen.get(MOVED), dict) else {}
    if old in seen or day or old in led.values():
        first = seen.pop(old, None)
        if day or first:
            seen[new] = day or first
        if not same:
            gone, more = {old}, True
            while more:
                more = {a for a, b in led.items() if b in gone} - gone
                gone |= more
            seen.pop(MOVED, None)
            led = {a: b for a, b in led.items() if a not in gone}
            if led:
                seen[MOVED] = led
        elif day or old in led.values():                # the way from a key it had before the mark came or went goes on to the new one
            seen[MOVED] = dict({a: b for a, b in led.items() if a != new}, **{old: new})
        with open(ledger + ".new", "w") as f:
            json.dump(dict(sorted(seen.items())), f, indent=0)
        os.replace(ledger + ".new", ledger)


def done(zone_dir, rel, k, today=None):
    """Tick a line as Tasks does: `- [x]` and a `✅` date at the end."""
    today = today or dt.date.today()
    path = os.path.join(zone_dir, rel)
    lines = _load(path)
    i = _find(lines, k)
    text = parse(lines[i])["text"]
    lines[i] = "- [x] " + lines[i][6:].rstrip() + f" ✅ {today.isoformat()}"
    _save(path, lines)
    return text


def undo(zone_dir, rel, k):
    """Untick a line ticked from the page, until it is archived."""
    path = os.path.join(zone_dir, rel)
    lines = _load(path)
    i = _find(lines, k, reopen=True)
    lines[i] = _reopened(lines[i])
    _save(path, lines)
    return parse(lines[i])["text"]


# A source a line carries after its words: `· [title](link)`.
SOURCE = re.compile(r"\s*·\s*\[[^\]]*\]\([^)\s]*\)")


def _shown(line):
    """A line's words without its thread, sources, tags and fields."""
    return re.sub(r"\s+", " ", ALSO.sub("", SOURCE.sub("", parse(line)["text"]))).strip()


def _same(line):
    """The thread and the words of an open line, read as it would be heard, whatever sources it carries."""
    m = LABEL.match(line[6:])
    return ((m.group(1) if m else "") + "|" + _shown(line)).rstrip(".!").casefold()


def reword(zone_dir, rel, k, text):
    """Give an open line new words and keep the rest of it: its thread link,
    its tags, its sources (`· [title](…)` and `(also in …)`) and its fields.
    Where the new text carries a source, a date or a tag of its own, the new
    text wins and the old one of that kind is left off. The line stays where it
    is, open. A line another open line already says is refused, as add() does.
    `text` is the whole description after the thread link: a party opening a line
    (`Acme Corp: `) is part of it. Returns (the old words, the new words, the
    line's new key), the words without sources or fields."""
    path = os.path.join(zone_dir, rel)
    lines = _load(path)
    i = _find(lines, k)
    old = lines[i].rstrip()
    new_text = re.sub(r"\s+", " ", text or "").strip()
    new_text = re.sub(r"^-\s*\[[ xX]\]\s*", "", new_text)
    if not new_text:
        raise ValueError("there is no text")
    body = old[6:]
    m = LABEL.match(body) or UNSURE.match(body)
    prefix = body[:m.end()] if m else ""
    rest = body[len(prefix):]
    carried = LABEL.match(new_text)
    if carried:                                         # the thread stays the line's own
        new_text = new_text[carried.end():]
    sources = [x.group(0).strip() for x in SOURCE.finditer(rest)]
    also = [x.group(0).strip() for x in ALSO.finditer(rest)]
    tags = TAG.findall(rest)
    dates = [x.group(1) for x in DATE.finditer(rest)]
    prio = [x.group(1) for x in PRIORITY.finditer(rest)]
    was_next = bool(NEXT.search(rest))
    if NEXT.search(new_text) and not was_next:
        raise ValueError(MARKED)                        # a mark is one per thread, and the note's row goes with it
    keep = []
    if not SOURCE.search(new_text):
        keep += sources
    elif sources:                                       # the old sources stay, the new text's own first
        keep += [x for x in sources if x not in new_text]
    if not ALSO.search(new_text):
        keep += also
    keep += [t for t in tags if (not NEXT.search(new_text) if t == "#next" else t not in new_text)]
    fields = ([] if PRIORITY.search(new_text) else prio) + ([] if DATE.search(new_text) else dates)
    new = "- [ ] " + prefix + " ".join([new_text] + keep + fields)
    new = fields_last(re.sub(r"\s+$", "", new))
    if was_next and parse(new)["waiting"]:              # what somebody else is to do is never the next step
        new = re.sub(r"\s*" + NEXT.pattern, "", new).rstrip()
    if new == old:
        raise ValueError("the line already says that")
    mine = _same(new)
    if any(j != i and l.startswith("- [ ] ") and _same(l) == mine for j, l in enumerate(lines)):
        raise ValueError("that line is already in the list")
    lines[i] = new
    _save(path, lines)
    _rekey(zone_dir, k, key(new), dt.date.today().isoformat() if was_next and not NEXT.search(new) else None,
           same=_same(old) == mine)
    return _shown(old), _shown(new), key(new)


def take(zone_dir, rel, k):
    """Take an open line out of the note, with the indented lines under it, and
    return them as written (the caller puts them somewhere): the line is not
    deleted, it moves. Returns (the lines, the line's words)."""
    path = os.path.join(zone_dir, rel)
    lines = _load(path)
    i = _find(lines, k)
    j = i + 1
    while j < len(lines) and lines[j][:1] in (" ", "\t") and lines[j].strip():
        j += 1
    moved = lines[i:j]
    del lines[i:j]
    _save(path, lines)
    return moved, parse(moved[0])["text"]


def _section_bounds(lines, name):
    start = next((i for i, l in enumerate(lines) if l.strip() == f"## {name}"), None)
    if start is None:
        return None, None
    end = next((j for j in range(start + 1, len(lines)) if lines[j].startswith("## ")), len(lines))
    return start, end


def _insert_top(lines, name, line):
    """Put a line at the top of a section, under its description, newest first."""
    start, end = _section_bounds(lines, name)
    if start is None:
        raise NotFound
    body = [l for l in lines[start + 1:end] if l.strip() != "*Nothing recorded yet.*"]
    j = 0
    while j < len(body) and not body[j].strip():
        j += 1
    k = j
    while k < len(body) and body[k].strip() and not body[k].startswith("- ["):
        k += 1                                   # the description paragraph
    desc, rest = body[j:k], body[k:]
    while rest and not rest[0].strip():
        rest.pop(0)
    new = [""] + (desc + [""] if desc else []) + [line] + rest
    if new[-1].strip():
        new.append("")                           # a blank line before the next heading
    lines[start + 1:end] = new


def set_date(zone_dir, rel, k, date, today=None):
    """Set or clear a line's date: `⏳` on a `#waiting` line (the day to chase),
    `📅` on any other. A date counts as triage: in Todo.md an Inbox line that
    gets one leaves the Inbox, for This week when it is due within seven days,
    Soon when later, Waiting on when it is a chase. Returns (text, where it
    went or None, the line's new key)."""
    today = today or dt.date.today()
    path = os.path.join(zone_dir, rel)
    lines = _load(path)
    i = _find(lines, k)
    line = lines[i].rstrip()
    p = parse(line)
    field, rx = ("⏳", SCHEDULED) if p["waiting"] else ("📅", DUE)
    new = re.sub(r" *" + rx.pattern, "", line).rstrip()
    if date:
        new = fields_last(f"{new} {field} {date.isoformat()}")
    moved = None
    section = None
    if rel == "Todo.md":
        for j in range(i, -1, -1):
            if lines[j].startswith("## "):
                section = lines[j][3:].strip()
                break
    if section == "Inbox" and date:
        moved = section_for(date, p["waiting"], today)
        del lines[i]
        try:
            _insert_top(lines, moved, new)
        except NotFound:
            lines.insert(i, new)
            moved = None
    else:
        lines[i] = new
    _save(path, lines)
    _rekey(zone_dir, k, key(new))
    return p["text"], moved, key(new)


def section_for(date, waiting, today=None):
    """Where a dated line goes in Todo.md: This week when due within seven
    days, Soon when later, Waiting on when it is a chase. Must match set_date."""
    today = today or dt.date.today()
    return "Waiting on" if waiting else "This week" if (date - today).days <= 7 else "Soon"


def add(zone_dir, text, label=None, date=None, today=None):
    """A new open line in the zone's Todo.md: `- [ ] [[label]]: text`, with
    `📅` for its date, or `⏳` on a `#waiting` line. With no date it goes to
    the top of the Inbox; with one, where set_date would send it, so a dated
    line is triaged already. A line the list already holds is refused rather
    than written twice: `same_action()` says which those are, so a repeat
    worded again, with another date, another spacing or another case, is refused
    as the same line, and not only one typed out character for character.
    Returns (the line, its section, its key)."""
    text = re.sub(r"\s+", " ", text or "").strip()
    text = re.sub(r"^-\s*\[[ xX]\]\s*", "", text)
    if not text:
        raise ValueError("there is no text")
    if NEXT.search(text):
        raise ValueError(MARKED)
    line = "- [ ] " + ("[[%s]]: " % label if label else "") + text
    waiting = parse(line)["waiting"]
    if date:
        line = fields_last("%s %s %s" % (line, "⏳" if waiting else "📅", date.isoformat()))
    path = os.path.join(zone_dir, "Todo.md")
    try:
        lines = _load(path)
    except OSError:
        raise NotFound
    mine = same_action(line)
    if any(l.startswith("- [ ] ") and same_action(l) == mine for l in lines):
        raise ValueError("that line is already in the list")
    section = section_for(date, waiting, today) if date else "Inbox"
    try:
        _insert_top(lines, section, line)
    except NotFound:
        if section == "Inbox":
            raise
        section = "Inbox"
        _insert_top(lines, section, line)
    _save(path, lines)
    return line, section, key(line)
