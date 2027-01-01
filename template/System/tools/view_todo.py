#!/usr/bin/env python3
"""The Todo reader of the view model (#650): each zone's open action lines, as the Todo tab draws them.

`view.py` loads this module for its `todo` part. It reads the notes of one zone and writes nothing. The App's own
`todo_lines.py` keeps the editing half and a copy of this reading half, because an extra updates on its own; a test holds
the two to the same answer, line for line.

A line is an Obsidian Tasks line: `- [ ]`, optionally opening with `[[Thread]]: `, then the text, `#tags`, `· [src](...)`,
any `(also in ...)`, and the Tasks fields last: priority, `📅` due, `⏳` scheduled (on a `#waiting` line, the day to
chase). The tasks that count are every top-level `- [ ]` line in the zone's notes, outside code fences and not under an
`## Active threads` heading. The zone's notes are what the check reads as its notes, `garrick_lib.live_files()`; of
those, a note the vault's Obsidian excludes (`userIgnoreFilters` in `.obsidian/app.json`) is left out too, and the
zone's `Todo.md` always counts.

`tab()` is the Todo tab's document: the same lines, with what the tab decides about each (the day it counts, whether it is late,
which group it sits in) and the counts the tab shows. Its fields are held by `tests/test_contract_todo.py`.

Walls. A note that is a link whose real path is in another place of the workspace (another zone, a wiki) is no note of
the zone, so a line of another zone never shows through a link; a link to a file outside the workspace is read as it was. A task carries its zone's name only through the zone record it sits in.
"""
import datetime as dt
import functools
import hashlib
import importlib.util
import json
import os
import re
import sys
from pathlib import Path
from typing import Callable, Dict, List, Optional

PRIORITY = re.compile(r" *([🔺⏫🔼🔽⏬])️?")
DATE = re.compile(r" *((?:📅|📆|🗓|⏳|⌛|🛫|➕|✅|❌)️? *\d{4}-\d{2}-\d{2})")
DUE = re.compile(r"(?:📅|📆|🗓)️? *(\d{4}-\d{2}-\d{2})")
SCHEDULED = re.compile(r"(?:⏳|⌛)️? *(\d{4}-\d{2}-\d{2})")
LABEL = re.compile(r"^\[\[([^\]]*)\]\]:\s*")
# The example a list starts with, which is no line of the user's: `<action>` where the words begin.
EXAMPLE = re.compile(r"^(?:- \[.\] )?(?:\[\[[^\]]*\]\]: )?<action>")
UNSURE = re.compile(r"^⚠️ thread\?:\s*")
SRC = re.compile(r"\s*·\s*\[src\]\(([^)\s]*)\)")
ALSO = re.compile(r"\s*\(also in ((?:[^()]|\([^()]*\))*)\)")
MDLINK = re.compile(r"\[([^\]]*)\]\(([^)\s]*)\)")
# A tag holds a character that is not a digit, as in Obsidian: `#351` and `#351,` are text.
TAG = re.compile(r"(?<!\S)#(?!\d+(?![\w/-]))[^\s#]+")


def key(line: str) -> str:
    """The same key in every tool that addresses a line."""
    return hashlib.sha1(line.rstrip().encode("utf-8")).hexdigest()[:16]


def parse(line: str) -> dict:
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
    also = [[t, u] for part in ALSO.findall(body) for t, u in MDLINK.findall(part)]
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


def _reopened(line: str) -> str:
    return re.sub(r" ✅️? *\d{4}-\d{2}-\d{2}", "", "- [ ] " + line[6:]).rstrip()


def vault_of(top, folder) -> Optional[Path]:
    """The Obsidian vault a folder's notes belong to: the nearest folder at or above it, up to `top` (the workspace
    root), that holds a .obsidian folder."""
    folder, top = Path(folder), Path(top)
    for f in (folder, *folder.parents):
        if (f / ".obsidian").is_dir():
            return f
        if f == top or f == f.parent:
            return None
    return None


def ignore_filters(vault) -> list:
    """The vault's Excluded files (.obsidian/app.json, `userIgnoreFilters`): a path prefix or a /regex/ each. Empty when
    there are none or they do not read."""
    out: list = []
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


def ignored(rel: str, filters: list) -> bool:
    """Whether a path inside the vault, `/`-separated, is one Obsidian excludes."""
    return any(f.search(rel) if hasattr(f, "search") else rel.startswith(f) for f in filters)


def notes(zone_dir, live_files: Callable, within: Callable) -> List[str]:
    """Every Markdown note of the zone, as the module's docstring says: through `live_files`, leaving out a vault's
    excluded notes and any note that is a link into another place (`within(path, inside)` is False)."""
    zone = Path(os.path.abspath(str(zone_dir)))
    ws = zone.parent.parent if zone.parent.name == "Zones" else None
    vault = vault_of(ws or zone, zone)
    filters = ignore_filters(vault)
    inside = zone.resolve()
    out = []
    for path in (str(p) for p in live_files(zone_dir)):
        if not path.endswith(".md"):
            continue
        if os.path.islink(path) and not within(Path(path), inside):
            continue
        if filters and os.path.relpath(path, str(zone_dir)) != "Todo.md":
            rel = Path(os.path.abspath(path)).relative_to(vault).as_posix()
            if ignored(rel, filters):
                continue
        out.append(path)
    return out


def scan(zone_dir, paths: List[str]):
    """(relative file, `## ` section, line) for every top-level task line in the notes, open or ticked, outside code
    fences and `Active threads`."""
    for path in paths:
        rel = os.path.relpath(path, str(zone_dir))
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


def tasks(zone_dir, paths: List[str]) -> List[dict]:
    """Every open task in a zone: dicts with file (relative), section (the `## ` heading it sits under, in Todo.md),
    line, key, and parse()."""
    return [dict(parse(line), file=rel, section=sec, line=line, key=key(line))
            for rel, sec, line in scan(zone_dir, paths) if line.startswith("- [ ] ")]


def done_on(zone_dir, paths: List[str], day) -> List[dict]:
    """Lines ticked on `day` and still in the zone's notes (Todo.md keeps them until they are archived). Keyed as the
    open line was, so an undo finds them."""
    stamp = re.compile(r"✅️? *" + day.isoformat())
    return [dict(parse(_reopened(line)), file=rel, section=sec, line=line, key=key(_reopened(line)))
            for rel, sec, line in scan(zone_dir, paths) if line.startswith("- [x] ") and stamp.search(line)]


def is_open(t: dict) -> bool:
    return t["line"].startswith("- [ ] ")


def line_place(parts) -> tuple:
    """The project and the thread a line belongs to, from the note it points at or sits in (#596), given the note's
    path from its zone as parts: a thread's note, or any file in its folder, gives both; a project's hub, or a file in the
    project and not in a thread, gives the project alone. A note outside the zone's projects, or not placed, gives
    neither."""
    parts = tuple(parts)
    if len(parts) >= 4 and parts[1] == "Threads":
        return parts[0], parts[2]
    if len(parts) >= 2 and parts[0] not in ("Inbox", "archive") and not parts[0].startswith("."):
        return parts[0], ""
    return "", ""


def zone_todo(zone: Path, root: Path, today, system: Dict[str, str], live_files: Callable, within: Callable) -> dict:
    """One zone's Todo record: where its `Todo.md` is, its `## ` headings in order, its open actions and what was
    ticked `today`. Each action carries the note its line names or sits in (`note`, from the workspace), the name the
    page shows (`label`), and the project and thread of that note. `system` maps a lower-cased link target to a note of a
    project kept in System/ (from the workspace).

    Whose line it is comes from work.py's `Owners`, the one answer (#1082): `belongs` is that note, or None. A name that fits two
    notes belongs to neither, so the line reads as one whose thread is not known (`unsure`, with no label). `marked` says that the
    line is its thread's next step (next_step.py), and `markable` that it could be."""
    zone = Path(zone)
    inside = zone.resolve()
    todo_md = zone / "Todo.md"
    has_todo = todo_md.is_file() and within(todo_md, inside)
    paths = notes(zone, live_files, within)
    known: Dict[str, str] = {}
    for n in paths:
        rel = Path(n).relative_to(zone).with_suffix("").as_posix()
        known.setdefault(rel.lower(), Path(n).relative_to(root).as_posix())
        known.setdefault(Path(n).stem.lower(), Path(n).relative_to(root).as_posix())
    for name, n in system.items():
        known.setdefault(name, n)
    work, steps = _sibling("work.py", "work"), _sibling("next_step.py", "next_step")
    owners = work.Owners(root, zone)
    shown = set(system.values())
    finished: Dict[Path, bool] = {}

    def is_finished(note: Path) -> bool:
        if note not in finished:
            finished[note] = str(work._lib().parse_frontmatter(note).get("status") or "").strip().lower() == "done"
        return finished[note]

    def place(t: dict) -> dict:
        t = dict(t, belongs=None, marked=False, markable=False)
        if t["file"] != "Todo.md":
            label, note = Path(t["file"]).stem, (zone / t["file"]).relative_to(root).as_posix()
            mine = owners.of_file(t["file"])
            t["belongs"] = mine.relative_to(root).as_posix() if mine else None
        elif t["unsure"]:
            label, note = None, None
        else:
            why, mine = owners.look_line("- [ ] " + t["line"][6:])
            if why == work.TWO:
                label, note, t["unsure"] = None, None, True
            elif mine is not None and (zone in mine.parents or mine.relative_to(root).as_posix() in shown):
                label, note = t["thread"] or mine.stem, mine.relative_to(root).as_posix()
                t["belongs"] = note
                if zone in mine.parents and is_open(t) and not t["waiting"] and t["section"] != steps.WAITING_ON:
                    t["marked"], t["markable"] = steps.tagged(t["line"]), not is_finished(mine)
            elif t["target"]:
                label = t["thread"]                                   # a note that is no piece of work, or none: the line is no thread's
                note = known.get(t["target"].lower()) or known.get(t["target"].rsplit("/", 1)[-1].lower())
                if note and root / note in owners.places:              # a path that leads nowhere is not tried again by its name
                    note = None
            else:
                label, note = None, None
        project, tname = "", ""
        if note and not t["unsure"]:
            try:
                project, tname = line_place(Path(os.path.abspath(str(root / note))).relative_to(os.path.abspath(str(zone))).parts)
            except ValueError:
                pass
        return dict(t, note=note, label=label, project=project, tname=tname)

    open_ = [place(t) for t in tasks(zone, paths) if t["text"] and not EXAMPLE.search(t["text"])]
    done = [place(t) for t in done_on(zone, paths, today) if t["text"] and not EXAMPLE.search(t["text"])]
    order: List[str] = []
    if has_todo:
        try:
            order = [l[3:].strip() for l in todo_md.read_text(encoding="utf-8", errors="replace").splitlines() if l.startswith("## ")]
        except OSError:
            order = []
    return {"file": todo_md.relative_to(root).as_posix() if has_todo else None, "order": order, "tasks": open_, "done": done}


# ---- the Todo tab's document (0.87.0) ---------------------------------------------------------------------------------------

API = 1
# The tab's fields, by record, as the contract test freezes them: a field added or removed fails it.
FIELDS = {
    "tab": ("api", "today", "marks", "zones"),
    "zone": ("zone", "file", "groups", "done", "open", "late", "undated", "follow_ups", "chase_days"),
    "group": ("name", "rows"),
    "row": ("file", "section", "line", "key", "text", "thread", "target", "unsure", "src", "also", "due", "scheduled", "priority",
            "tags", "waiting", "note", "label", "project", "tname", "belongs", "marked", "markable", "when", "field", "late", "done"),
    "follow_up": ("key", "record", "source"),
}
FIELDS["tab"] += ("badge", "unread")       # what the Dock icon's number is made of, and the place that takes it away (0.117.0, #1085): with_dock_counts()
FIELDS["row"] += ("badge",)                 # the counts the line is in while it is open: dock_sums()
NOT_UNDER_A_HEADING = "Not under a heading"
IN_THREAD_NOTES = "In thread notes"
CHASE_DAYS = 7

_SIBLINGS: dict = {}


def _sibling(name: str, key: str):
    if key not in _SIBLINGS:
        mod = sys.modules.get(key)
        if mod is None:
            spec = importlib.util.spec_from_file_location(key, str(Path(__file__).with_name(name)))
            mod = importlib.util.module_from_spec(spec)
            sys.modules[key] = mod
            try:
                spec.loader.exec_module(mod)
            except BaseException:
                sys.modules.pop(key, None)
                raise
        _SIBLINGS[key] = mod
    return _SIBLINGS[key]


def chase_days(settings: dict, zone: str) -> int:
    """The days *Still waiting* and *Give it a week* move a chase day on: `todo-chase-days` of the check settings (a number,
    or one number per zone), a week when it is 0, not a whole number or not set, so a button always moves the day."""
    value = (settings or {}).get("todo-chase-days")
    value = value.get(zone) if isinstance(value, dict) else value
    return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else CHASE_DAYS


def _day(field) -> Optional[dt.date]:
    try:
        return dt.date.fromisoformat(field) if field else None
    except (TypeError, ValueError):
        return None


def dock_sums(when: Optional[dt.date], waiting: bool, today: dt.date) -> List[str]:
    """The numbers of the Dock icon (#1085) an open line is in: `today`, what needs you today (a line that is late or due today, or one
    that waits and whose chase day has come: for both, the day it counts is today or before); `every`, every line that waits on nobody."""
    return (["today"] if when and when <= today else []) + ([] if waiting else ["every"])


def unread(zone, lib) -> Optional[str]:
    """The first place of the zone that cannot be read, from the zone's top (`""` for the zone itself), or None: a `Todo.md` that is there
    and is no file (a link whose target is gone, a folder), a folder its notes are looked for in, or a note, also one that is a link with no
    target. The list leaves such a place out without a word, and a count without it would be too small. It looks where `live_files()` does,
    and opens nothing. An editor's lock beside a note (`.#Name.md`, a link to nowhere by design) is no note."""
    todo, bad = os.path.join(str(zone), "Todo.md"), []
    if os.path.lexists(todo) and not os.path.isfile(todo):
        return "Todo.md"

    def said(path) -> str:
        rel = os.path.relpath(str(path), str(zone))
        return "" if rel == "." else Path(rel).as_posix()
    for folder, names, files in os.walk(str(zone), onerror=bad.append):
        if bad:
            break
        names[:] = sorted(n for n in names if n not in lib.SKIP_DIRS and not lib.NOT_LIVE_DIR_RE.match(n)
                          and not os.path.lexists(os.path.join(folder, n, ".git")) and not lib.is_checkout(Path(folder) / n))
        for path in (os.path.join(folder, f) for f in sorted(files) if f.endswith(".md") and not f.startswith(".#")):
            if os.path.lexists(path) and not os.access(path, os.R_OK):
                return said(path)
    return said(getattr(bad[0], "filename", None) or zone) if bad else None


def with_dock_counts(read: Callable) -> Callable:
    """`tab()` with `badge` added to its document, the Dock icon's number zone by zone (#1085): for every zone that is no link, also one
    with no list yet, how many of the open lines of the Todo tab are in each count of `dock_sums()`, or None for a zone that cannot be
    read whole, whose first such place `unread` names. A line ticked today is in none. The app adds up the zones its owner chose; no figure
    here is of two zones."""
    @functools.wraps(read)
    def tab(root, today: Optional[dt.date] = None, model: Optional[dict] = None) -> dict:
        doc = read(root, today, model)
        view, lib = _sibling("view.py", "garrick_view_for_todo"), _sibling("garrick_lib.py", "garrick_lib_for_todo")
        names = [z.name for z in view._work().zones(root)] if model is None else [z["name"] for z in model.get("zones", []) if "todo" in z]
        rows = {z["zone"]: [r for g in z["groups"] for r in g["rows"]] for z in doc["zones"]}
        places = {n: unread(Path(root) / "Zones" / n, lib) for n in names}
        doc["badge"] = {n: None if places[n] is not None else {k: sum(1 for r in rows.get(n, []) if k in r["badge"]) for k in ("today", "every")}
                        for n in names}
        doc["unread"] = {n: p for n, p in places.items() if p is not None}
        return doc
    return tab


def _row(t: dict, today: dt.date, done: bool) -> dict:
    """One line as the tab has it: the view model's task, plus the day it counts (a `#waiting` line's chase day, else its due
    day), and whether that day has come (a chase day counts the day it is, a due day the day after)."""
    field = t["scheduled"] if t["waiting"] else t["due"]
    when = _day(field)
    late = bool(when and (when <= today if t["waiting"] else when < today)) and not done
    out = {k: t[k] for k in ("file", "section", "line", "key", "text", "thread", "target", "unsure", "src", "also", "due",
                             "scheduled", "priority", "tags", "waiting", "note", "label", "project", "tname", "belongs", "marked", "markable")}
    out["also"] = [list(a) for a in t["also"]]
    out.update({"when": when.isoformat() if when else None, "field": field if when else "", "late": late, "done": done})
    waits = t["waiting"] or t["section"] == _sibling("next_step.py", "next_step").WAITING_ON      # the heading says it too (#1082); the tab's own facts go by the tag
    # Under that heading with no tag, the earlier of the chase day and the due day counts: the tab shows such a line as late by its due day, and the icon never says less.
    if waits and not t["waiting"]:
        day = min((d for d in (_day(t["scheduled"]), _day(t["due"])) if d), default=None)
    else:
        day = _day(t["scheduled"] if waits else t["due"])
    out["badge"] = dock_sums(day, waits, today)
    return out


@with_dock_counts
def tab(root, today: Optional[dt.date] = None, model: Optional[dict] = None) -> dict:
    """TAB: the Todo tab's document for the workspace at `root`, counting from `today` (the day it is, by default).

        {"api": 1, "today": "2026-11-22", "marks": true, "zones": [ZONE, ...]}      # a zone with a Todo list, in the view model's order;
                                                                     # `marks`: these tools can mark a line as the next step (#1082)

        ZONE   {"zone": "Work", "file": "Zones/Work/Todo.md" | None,
                "groups": [{"name": "Inbox", "rows": [ROW, ...]}, ...],    # the `## ` headings in order (an empty one is left
                                                                           # out, but an empty Inbox is said), then
                                                                           # "Not under a heading", then "In thread notes"
                "done": [ROW, ...],               # ticked today
                "open": 4, "late": 1, "undated": 2,
                "follow_ups": [{"key": "0f3a...", "record": {...}, "source": "Zones/Work/Acme/x.md" | ""}, ...],
                "chase_days": 7}

        ROW    the view model's TASK fields, and "when": "2026-11-25" | None, "field": the same or "", "late": false, "done": false

    `badge` is the Dock icon's number (#1085, `with_dock_counts()`): `{"Work": {"today": 3, "every": 9}, "Home": None}`; a row's own
    `badge` names the counts it is in while it is open. `unread` names, for each zone with no count, the first place Garrick cannot read
    there: `{"Home": "Todo.md"}`.

    A row is in the order the zone's notes give it: how a row is sorted inside its group, and the outbox's marks and held
    requests of a roaming machine, stay with the page (the sort needs `guide.py`'s reader of Markdown, which is an extra's;
    the outbox is this Mac's). `follow_ups` are the lines of the zone's own `Todo.md` that wait on somebody and whose chase
    day has come, each with what a follow-up found for that very line (the zone's `.todo-followups.json`, as written) and the
    note it names when that note is inside the workspace; the order the page shows them in is the page's.

    A zone that is a link has no list and is left out, as the view model leaves it; a zone with neither lines nor a `Todo.md`
    is left out. Nothing of one zone is read for another. Reads; never writes."""
    root = Path(root)
    today = today or dt.date.today()
    if model is None:
        model = _sibling("view.py", "garrick_view_for_todo").build(root, only=("todo",), today=today)
    app = _sibling("view_app.py", "garrick_view_app_for_todo")
    settings = app.check_settings(root)
    zones = []
    for z in model.get("zones", []):
        if "todo" not in z:
            continue
        data = z["todo"]
        rows = [_row(t, today, False) for t in data["tasks"]]
        if not rows and not data["file"]:
            continue
        groups = []
        for name in data["order"]:
            if name in (g["name"] for g in groups):
                continue
            items = [r for r in rows if r["file"] == "Todo.md" and r["section"] == name]
            if items or name == "Inbox":
                groups.append({"name": name, "rows": items})
        loose = [r for r in rows if r["file"] == "Todo.md" and r["section"] not in data["order"]]
        if loose:
            groups.append({"name": NOT_UNDER_A_HEADING, "rows": loose})
        elsewhere = [r for r in rows if r["file"] != "Todo.md"]
        if elsewhere:
            groups.append({"name": IN_THREAD_NOTES, "rows": elsewhere})
        folder = (root / data["file"]).parent if data["file"] else None
        records = {k: v for k, v in (app.follow_ups(folder) if folder else {}).items() if isinstance(v, dict)}
        follow = []
        for r in (r for g in groups for r in g["rows"]):
            if r["waiting"] and r["late"] and r["file"] == "Todo.md":
                rec = records.get(r["key"]) or {}
                src = rec.get("source") if isinstance(rec.get("source"), str) else ""
                ok = bool(src) and not src.startswith(("/", "..")) and ".." not in Path(src).parts
                follow.append({"key": r["key"], "record": rec, "source": src if ok else ""})
        zones.append({"zone": z["name"], "file": data["file"], "groups": groups,
                      "done": [_row(t, today, True) for t in data["done"]], "open": len(rows),
                      "late": sum(1 for r in rows if r["late"]), "undated": sum(1 for r in rows if r["when"] is None),
                      "follow_ups": follow, "chase_days": chase_days(settings, z["name"])})
    return {"api": API, "today": today.isoformat(), "marks": True, "zones": zones}
