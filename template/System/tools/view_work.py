#!/usr/bin/env python3
"""view_work.py: Your work and the threads by zone, as one document the core builds and the App only draws (0.90.0, L1).

The Overview opens on two lists. Your work lists each live piece of work with its next step, who it waits on, its open actions
and a way to resume it. The Threads card lists every live thread by zone, a project's threads folding under it, with Park and Wake.
Until 0.89.1 `status.py` worked these out for itself while it built the page (`works()`, `thread_actions()`, `work_state()`,
`waiting_on()`, `short_names()`, `thread_card()`). This module is the one reader. It reads the notes through
`view.build(root, only=("work", "todo", "example"))` and `view_todo.tab()`, writes nothing, starts no process and opens no socket.
What only the App knows (which sessions are open) is given as an argument.

    document(root, today, sessions=None, desk=False, model=None) -> WORK

    sessions   {resolved folder: "idle" | "working"} as `view_sessions.normalise` has it, or None (no cmux extra)
    desk       the desk can act here: a row then carries what the desk opens

The document (every field name is stable; `tests/test_contract_work.py` holds each one)

    WORK  {"api": 1,
           "today": "2026-11-22",
           "marks": true,                   # these tools can mark a line as a thread's next step (#1082)
           "rows": [ROW, ...],              # Your work: every live piece, most recent first
           "zones": [ZONE, ...],            # the Threads card: one column per zone, in the view model's order
           "left": ["check chips"]}         # what the page still reads for a thread's row, by name

    ROW   {"id": "pw-cedar-fence-3f2a1c",    # the row's own name, the same on every build
           "name": "Cedar, Fence", "zone": "Work", "project": "Cedar", "thread": "Fence", "example": false,
           "note": "Zones/Work/Cedar/Threads/Fence/Fence.md", "hub": "Zones/Work/Cedar/Cedar.md" | null, "rel": "...", "key": "Work/...",
           "folder": "/w/Zones/Work/Cedar/Threads/Fence",         # as the host opens it
           "said": "Send the plan" | null,   # the next step as the row says it: the first letter capitalised, a path in backticks as its file name
           "why": "Waiting on Theo Marsh" | "",   # what the row says under its state: who it waits on, or what it asks of the user
           "next": "Send the plan" | null,   # the step's words, the owner taken off; null where none is chosen
           "step": STEP,
           "waiting": "Theo Marsh" | null, "mine": false, "ask": "",   # who it waits on; whether that is the user; what they ask of them
           "moved": "2026-11-20" | null,     # the later of `updated:` and an unwrapped checkpoint's day
           "state": "late" | "act" | "wait" | "look" | "good",
           "late": false,                    # its own next action is late
           "chip": CHIP | null,              # the `todo N` chip, for a row with open actions
           "actions": [ACTION, ...],         # its open lines, late first
           "desk": ["Work", "Cedar", "Fence"]}   # what the desk opens; "" in place of the thread for a project's hub

    STEP   {"kind": "todo" | "start" | "plain" | "none",      # the thread's marked line; that line and its small first step; the row's own words; none
            "said": "Send the plan",         # as `said`: "No next step chosen" for none
            "start": "Open the draft" | "", "key": "0f3a..." | "", "file": "Todo.md" | ""}      # next_step.step()

    CHIP   {"n": 2, "late": 1, "tip": "1 of 2 open actions late: ..."}      # `tip` as the page's title says it

    ACTION {"file": "Todo.md", "key": "0f3a...", "zone": "Work", "text": "...", "waiting": false, "late": false, "when": "2026-11-25" | null,
            "field": "2026-11-25" | "", "label": "Fence" | null, "also": 0, "in_note": false, "said": "was due Wed 25 Nov" | "",
            "marked": false, "markable": true}      # view_todo's

    ZONE  {"zone": "Work", "linked": false, "live": 3, "late": 1, "done": 1,     # `late`: rows whose own action is late
           "units": [UNIT, ...],             # live work, a unit for each project, by name
           "parked": [UNIT, ...]}            # parked work, the same

    UNIT  {"project": "Cedar", "own": false,  # `own`: the project is its own single thread, one row and no fold
           "say": "Cedar" | "",              # the name to say for the project; "" when saying it alone would be ambiguous
           "held": false, "hub": "Zones/..." | null, "note": "...", "folder": "...", "session": null | "idle" | "working",
           "newest": 3 | null,               # days since its newest thread's note moved
           "late": 1, "bare": 0,             # threads whose own action is late; threads with no resume block
           "verbs": ["park", ...] ,          # what Park acts on: the hub, with every thread under it
           "threads": [TROW, ...]}

    TROW  {"thread": "Fence", "project": "Cedar", "zone": "Work", "say": "Fence", "state": "live" | "parked", "held": false,
           "note": "...", "rel": "...", "folder": "...", "days": 4 | null, "touched": "2026-11-20" | null,
           "resume": true, "resumed": "2026-11-02" | null, "late": false, "urgent": false, "chip": CHIP | null,
           "checkpoint": {"said": "09:30", "full": "...", "stale": false} | null,
           "session": null | "idle" | "working", "desk": [...], "party": ["cedar"], "verbs": ["park", "rename", ...], "step": STEP,
           "pa": ["Work", "Cedar/Threads/Fence/Fence.md"] | null}      # what Park and Wake send: zone and file from the zone

The page also marks a thread's row with `check` where the kept check found an error it can explain and fix: that is the page's
(`left`), not this reader's. A parked row has no chip and no bar, as the page draws it.

Walls. A zone's rows come from that zone's own notes and open actions. A zone folder that is a link has none. A session in a
folder of another zone never shows on a row of this one.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import importlib.util
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

sys.dont_write_bytecode = True

API = 1
LEFT = ("check chips",)

_TICKED = re.compile(r"`([^`\n]+)`")
_LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")


def _words(text: str) -> str:
    """A line of Markdown as the words a person reads: a link keeps its text, bold and italic marks go."""
    text = _LINK.sub(r"\1", text)
    return re.sub(r"\*\*|__", "", text)


def _path_name(inner: str) -> str:
    name = inner.strip().rstrip("/").rsplit("/", 1)[-1]
    name = re.sub(r"\.[A-Za-z0-9]{1,5}$", "", name)
    name = re.sub(r"^\d{6}(?:\d{2})?\s*[-\u2013]\s*", "", name).strip()
    return name or inner.strip()


def next_said(text: str) -> str:
    """A next step as the Your work row says it (status.plain_next, as text): the first letter capitalised, a path in backticks as its
    file name. Other backticks keep their words."""
    text = text[:1].upper() + text[1:] if text else text
    out, pos = [], 0
    for m in _TICKED.finditer(text):
        inner = m.group(1)
        out.append(_words(text[pos:m.start()]))
        out.append(_path_name(inner) if "/" in inner or re.search(r"\.[A-Za-z0-9]{1,5}$", inner) else inner)
        pos = m.end()
    out.append(_words(text[pos:]))
    return "".join(out)


def why_said(waiting, mine: bool, ask: str) -> str:
    """What the row says under its state (status.work_why, as text): what the user is asked, or who it waits on up to the first colon
    or semicolon."""
    if not waiting:
        return ""
    if mine:
        return ask or ""
    lead = re.match(r"\s*\*\*[^*]+\*\*", waiting)
    start = lead.end() if lead else 0
    clause = waiting[:start] + re.split(r"[:;]", waiting[start:], maxsplit=1)[0]
    clause = clause.strip() or waiting
    return "Waiting on " + _words(clause).strip()


FIELDS = {
    "work": ("api", "today", "marks", "rows", "zones", "left"),
    "row": ("id", "name", "zone", "project", "thread", "example", "note", "hub", "rel", "key", "folder", "next", "waiting", "mine", "ask",
            "moved", "state", "late", "chip", "actions", "desk", "said", "why", "step"),
    "step": ("kind", "said", "start", "key", "file"),
    "chip": ("n", "late", "tip"),
    "action": ("file", "key", "zone", "text", "waiting", "late", "when", "field", "label", "also", "in_note", "said", "marked", "markable"),
    "zone": ("zone", "linked", "live", "late", "done", "units", "parked"),
    "unit": ("project", "own", "say", "held", "hub", "note", "folder", "session", "newest", "late", "bare", "verbs", "threads"),
    "trow": ("thread", "project", "zone", "say", "state", "held", "note", "rel", "folder", "days", "touched", "resume", "resumed", "late",
             "urgent", "chip", "checkpoint", "session", "desk", "party", "verbs", "pa", "step"),
}

NOBODY = {"", "nobody", "no one", "noone", "none", "nothing", "-", "—", "n/a", "no"}
OWNER_TAIL = re.compile(r"[;,]\s*(?:the\s+)?[A-Z]?[\w.-]+(?:\s+[\w.-]+){0,2}[’']s\s*\.?\s*$")
OWNER_HEAD = re.compile(r"^\s*(?P<who>(?:[Tt]he\s+[\w.-]+|[A-Z][\w.-]*(?:\s+[A-Z][\w.-]*){0,2}))(?P<poss>[’']s)?:\s+(?=\S)")

_MODS: dict = {}


def _sibling(name: str, key: str):
    if key not in _MODS:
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
        _MODS[key] = mod
    return _MODS[key]


def _view():
    return _sibling("view.py", "garrick_view_for_work")


def _steps():
    return _sibling("next_step.py", "next_step")


def _sessions():
    return _sibling("view_sessions.py", "garrick_view_sessions_for_work")


# --------------------------------------------------------------------------- who, and how a line reads

def user_name(root: Path) -> str:
    """The user's own name, as System/context.md's *Me* section opens: "Jo Example. Independent advisor." gives "Jo Example". Two
    to four words with capitals, before the first full stop or comma; "" otherwise."""
    try:
        text = (Path(root) / "System" / "context.md").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    m = re.search(r"(?m)^##\s+Me\s*$\n+\s*(\S[^\n]*)", text)
    if not m:
        return ""
    name = re.match(r"([A-Z][\w'’-]+(?:\s+[A-Z][\w'’-]+){1,3})\s*[.,]", m.group(1).replace("**", ""))
    return name.group(1) if name else ""


def known_owners(ctx: Optional[dict], me: str = "") -> set:
    """The names a bare "Name:" head may be: the people and parties of System/context.md (full name and first name) and the
    user's own name, lower case."""
    names = set()
    for person in (ctx or {}).get("people") or []:
        full = str(person.get("name") or "").strip()
        if full:
            names.update((full.casefold(), full.split()[0].casefold()))
    for party in ((ctx or {}).get("parties") or {}).values():
        full = str((party or {}).get("party") or "").strip()
        if full:
            names.add(full.casefold())
    if (me or "").strip():
        names.update((me.strip().casefold(), me.split()[0].casefold()))
    return names


def without_owner(text: Optional[str], owners: Optional[set] = None) -> Optional[str]:
    """A next action without the whose-it-is the Resume block adds, at its tail or at its head. A possessive head is always
    removed; a bare "Name:" only when Name is in `owners`."""
    if not text:
        return text
    said = OWNER_TAIL.sub("", text).rstrip() or text
    head = OWNER_HEAD.match(said)
    if head and (head.group("poss") or head.group("who").casefold() in (owners or set())):
        return said[head.end():].strip() or said
    return said


def waiting_on(text: str) -> Optional[str]:
    """Who a piece of work waits on, from its Waiting on row: None where the row says nobody, is empty, or is the template's
    placeholder."""
    said = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]", r"\1", _view().filled(text)).strip().rstrip(".")
    if said.casefold() in NOBODY or re.match(r"(?i)^(nobody|no one|none)\b", said):
        return None
    return said


def _user_form(waiting: str, name: str):
    forms = [name, name.split()[0], "me", "you", "the user"]
    for f in forms:
        m = re.match(r"(?i)%s(?:\s*(?:$|[,:;])|['’]s\b)" % re.escape(f), waiting)
        if m:
            return m
    return None


def waits_on_user(waiting: Optional[str], name: str) -> bool:
    """Whether a Waiting on row opens with the user: their full name, their first name alone, "me", "you" or "the user", then the
    end of the text, a comma, a colon, a semicolon or a possessive. With no name, nothing is the user's."""
    name = (name or "").strip()
    if not waiting or not name:
        return False
    return _user_form(waiting, name) is not None


def user_ask(waiting: Optional[str], name: str) -> str:
    """What a row that waits on the user asks of them, after their name; "" when nothing follows."""
    name = (name or "").strip()
    m = _user_form(waiting or "", name) if waiting and name else None
    if not m:
        return ""
    rest = waiting[m.end():].strip(" \t,:;")
    return re.sub(r"^[\"“‘']+|[\"”’']+$", "", rest).strip()


def plain_text(s: str) -> str:
    """A line of Markdown as a reader hears it, for a sort key: a link's text and never its address."""
    s = re.sub(r"`([^`]*)`", r"\1", s)
    s = re.sub(r"!\[([^\]]*)\]\([^)]*\)", r"\1", s)
    s = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", s)
    s = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]", lambda m: m.group(1).rsplit("/", 1)[-1], s)
    s = re.sub(r"\*\*(.+?)\*\*", r"\1", s)
    s = re.sub(r"\*(.+?)\*", r"\1", s)
    return re.sub(r"[*_`]", "", s)


def day_said(when: dt.date, today: dt.date) -> str:
    """A date as the Todo tab says it: today, tomorrow, or Wed 18 Mar."""
    return "today" if when == today else "tomorrow" if (when - today).days == 1 else "%s %d %s" % (when.strftime("%a"), when.day, when.strftime("%b"))


def late_said(a: dict, today: dt.date) -> str:
    """What makes a line late, and since when."""
    return ("to chase since %s" if a["waiting"] else "was due %s") % day_said(a["when"], today)


def work_id(name: str, key: str) -> str:
    """The id of a piece of work's row: its name and its note's key, "<Zone>/<note from the zone>"."""
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:40]
    return "pw-%s-%s" % (slug, hashlib.sha1(key.encode("utf-8")).hexdigest()[:6])


# --------------------------------------------------------------------------- the lines a thread owes

def _day(text) -> Optional[dt.date]:
    try:
        return dt.date.fromisoformat(text) if text else None
    except ValueError:
        return None


def _action(t: dict, zone: str) -> dict:
    """One open line as the page's rows hold it: with the day it counts and whether it is late."""
    return dict(t, zone=zone, when=_day(t["when"]), alpha=("%s\u0001%s" % (t["label"] or ("￿" if t["unsure"] else ""), plain_text(t["text"]))).casefold())


def hang_actions(zones: List[dict], tab: dict, root: Path) -> None:
    """Hang what a thread owes on each piece of the view model: `actions`, its open task lines, the late ones first; `marked`, those
    marked as its next step; `late`, whether one is late. The zone's own lines only: a line in `Todo.md` that belongs to the piece's
    note (`belongs`, work.py's one answer: a name that two notes share is neither's), and any line in the thread's own folder."""
    per_zone = {z["zone"]: [_action(t, z["zone"]) for g in z["groups"] for t in g["rows"]] for z in tab["zones"]}
    for z in zones:
        owned: Dict[str, List[dict]] = {}
        folders: Dict[str, List[dict]] = {}
        for a in per_zone.get(z["name"], []):
            if a["file"] != "Todo.md":
                folders.setdefault(Path(a["file"]).parent.as_posix(), []).append(a)
            elif a["belongs"]:
                owned.setdefault(a["belongs"], []).append(a)
        for p in z.get("work", []):
            if p["shown"] not in ("row", "parked", "hub"):
                continue
            mine, seen = [], set()
            for a in owned.get(p["note"], []) + folders.get(Path(p["rel"]).parent.as_posix(), []):
                if (a["file"], a["key"]) not in seen:
                    seen.add((a["file"], a["key"]))
                    mine.append(a)
            mine.sort(key=lambda a: (0 if a["late"] else 1, a["when"] or dt.date.max, a["alpha"]))
            p["_actions"] = mine
            p["_marked"] = [a["line"] for a in mine if a["marked"]]
            p["_late"] = any(a["late"] for a in mine)


def action_json(a: dict, today: dt.date) -> dict:
    return {"file": a["file"], "key": a["key"], "zone": a["zone"], "text": a["text"], "waiting": bool(a["waiting"]), "late": bool(a["late"]),
            "when": a["when"].isoformat() if a["when"] else None, "field": a["field"] if a["when"] else "", "label": a["label"],
            "also": len(a["also"]), "in_note": a["file"] != "Todo.md", "said": late_said(a, today) if a["late"] and a["when"] else "",
            "marked": a["marked"], "markable": a["markable"]}


def step_of(p: dict, owners: Optional[set] = None) -> Tuple[Optional[str], dict]:
    """(the step's words or None, STEP) of a piece: its marked line, else its row's plain step, else none (next_step.step). The first open
    line is never taken for the step: only a person chooses it."""
    got = _steps().step(_view().filled(((p.get("read") or {}).get("rows") or {}).get("Next action")), p.get("_marked") or [])
    if got["kind"] == "none":
        nxt = None
    else:
        nxt = without_owner(got["said"], owners) if got["kind"] == "plain" else got["said"]
    return nxt, {"kind": got["kind"], "said": next_said(nxt) if nxt else got["said"], "start": got["start"], "key": got["key"],
                 "file": "Todo.md" if got["key"] else ""}


def chip_json(mine: List[dict], today: dt.date) -> Optional[dict]:
    """The `todo N` chip of a thread with open actions: its count, how many are late, and the title it carries."""
    if not mine:
        return None
    late = [a for a in mine if a["late"]]
    n = len(mine)
    if late:
        tip = "%d of %d open action%s late: %s" % (len(late), n, "" if n == 1 else "s", "; ".join(
            "%s, %s" % (re.sub(r"[*_`\[\]]", "", a["text"])[:60], late_said(a, today)) for a in late[:3])) + \
            ("; and %d more" % (len(late) - 3) if len(late) > 3 else "")
    else:
        tip = "%d open action%s, none late" % (n, "" if n == 1 else "s")
    return {"n": n, "late": len(late), "tip": tip}


# --------------------------------------------------------------------------- the rows

def work_name_for(root: Path, p: dict) -> str:
    """The name the home gives a thread: its project's where the project is one thread, "Project, Thread" where it has more."""
    if p["note"] == p["hub"]:
        return p["project"]
    note = root / p["note"]
    project = note.parents[2]
    work = _view()._work()
    found = work.project_pieces(project.parent.parent.parent, project.parent, project)
    if len([x for x in found if x.thread]) <= 1 and not any(x.beside for x in found):
        return p["project"]
    return "%s, %s" % (p["project"], p["thread"])


def work_state(late: bool, waiting: Optional[str], mine: bool, nxt: Optional[str], moved: Optional[dt.date], today: dt.date) -> str:
    """A piece of work's state as one word: Late when its next action or one of its lines is late, Act now when it waits on the
    user, Waiting when it waits on somebody else, Look soon when it has no next step or has not moved for two weeks, and Fine
    otherwise."""
    if late:
        return "late"
    if waiting and mine:
        return "act"
    if waiting:
        return "wait"
    if not nxt or (moved and (today - moved).days > 14):
        return "look"
    return "good"


def _moved(p: dict) -> Optional[dt.date]:
    return _day(p.get("touched") or p.get("updated"))


def short_names(zones: Dict[str, dict]) -> Dict[Tuple[str, str, str], str]:
    """The name to say for each live or parked thread (view_menu.short_names)."""
    return _sibling("view_menu.py", "garrick_view_menu_for_work").short_names(zones)


def rows_of(root: Path, model: dict, today: dt.date, example: Optional[str]) -> List[dict]:
    """Your work: every live piece of work, most recent first."""
    me, owners = user_name(root), owners_of(root)
    out = []
    for z in model["zones"]:
        for p in z.get("work", []):
            if p["shown"] not in ("row", "hub"):
                continue
            read = p.get("read") or {}
            rows = read.get("rows") or {}
            nxt, step = step_of(p, owners)
            waiting = waiting_on(rows.get("Waiting on", ""))
            mine = p.get("_actions") or []
            moved = _moved(p)
            name = work_name_for(root, p)
            key = "%s/%s" % (z["name"], p["rel"])
            is_mine = waits_on_user(waiting, me)
            folder = (root / p["note"]).parent
            out.append({
                "id": work_id(name, key), "name": name, "zone": z["name"], "project": p["project"], "thread": p["thread"],
                "example": z["name"] == example, "note": p["note"], "hub": p["hub"], "rel": p["rel"], "key": key, "folder": str(folder),
                "next": nxt, "waiting": waiting, "mine": is_mine, "ask": user_ask(waiting, me),
                "said": step["said"], "step": step, "why": why_said(waiting, is_mine, user_ask(waiting, me)),
                "moved": moved.isoformat() if moved else None,
                "state": work_state(bool(p.get("_late")) or any(a["late"] for a in mine), waiting, is_mine, nxt, moved, today),
                "late": bool(p.get("_late")), "chip": chip_json(mine, today), "actions": [action_json(a, today) for a in mine],
                "desk": [z["name"], p["project"], "" if p["note"] == p["hub"] else p["thread"]],
                "_sort": (-(moved or dt.date.min).toordinal(), name.casefold())})
    out.sort(key=lambda r: r["_sort"])
    for r in out:
        del r["_sort"]
    return out


def owners_of(root: Path) -> set:
    try:
        ctx = _view()._lib().load_context(root)
    except Exception:
        ctx = {}
    return known_owners(ctx, user_name(root))


def zones_of(root: Path, model: dict, today: dt.date, open_: Optional[Dict[str, str]]) -> List[dict]:
    """The Threads card: a column for each zone, a unit for each project, its threads under it."""
    owners = owners_of(root)
    sess = _sessions()
    zmap = {z["name"]: {"rows": [p for p in z.get("work", []) if p["shown"] == "row"],
                        "parked": [p for p in z.get("work", []) if p["shown"] == "parked"]} for z in model["zones"] if not z.get("linked")}
    names = short_names(zmap)
    said = {r["thread"].casefold() for z in zmap.values() for r in z["rows"] + z["parked"]}
    project_n: Dict[str, int] = {}
    for data in zmap.values():
        for pr in {r["project"] for r in data["rows"] + data["parked"]}:
            project_n[pr.casefold()] = project_n.get(pr.casefold(), 0) + 1
    out = []
    for z in model["zones"]:
        if z.get("linked"):
            out.append({"zone": z["name"], "linked": True, "live": 0, "late": 0, "done": 0, "units": [], "parked": []})
            continue

        def trow(p: dict, parked: bool) -> dict:
            note = root / p["note"]
            upd = _day(p.get("updated"))
            days = (today - upd).days if upd else None
            mine = p.get("_actions") or []
            mark = p.get("checkpoint")
            return {"thread": p["thread"], "project": p["project"], "zone": z["name"], "say": names[(z["name"], p["project"], p["thread"])],
                    "state": "parked" if parked else "live", "held": bool(p.get("held")), "note": p["note"], "rel": p["rel"],
                    "folder": str(note.parent), "days": days, "touched": p.get("touched"), "resume": bool(p.get("resume")),
                    "resumed": p.get("resumed"), "late": bool(p.get("_late")), "urgent": bool(p.get("_late")),
                    "chip": None if parked else chip_json(mine, today),
                    "checkpoint": None if parked or not mark else {"said": mark["said"], "full": mark["full"], "stale": bool(mark["stale"])},
                    "session": sess.session_in(open_, note.parent), "desk": [z["name"], p["project"], "" if p["note"] == p["hub"] else p["thread"]],
                    "party": list(p["party"]), "verbs": list(p["actions"]),
                    "pa": None if p.get("held") else [z["name"], p["rel"]], "step": step_of(p, owners)[1]}

        def units(pieces: List[dict], parked: bool) -> List[dict]:
            groups: Dict[str, list] = {}
            for p in pieces:
                groups.setdefault(p["project"], []).append(p)
            res = []
            for project, items in sorted(groups.items(), key=lambda kv: kv[0].casefold()):
                alone = len(items) == 1 and items[0]["note"] == items[0]["hub"]
                hub = items[0]["hub"]
                subs = sorted(items, key=lambda r: r["thread"].casefold())
                newest = None
                for r in items:
                    upd = _day(r.get("updated"))
                    d = (today - upd).days if upd else None
                    newest = d if newest is None or (d is not None and d < newest) else newest
                kept = model["zones"][[x["name"] for x in model["zones"]].index(z["name"])]["projects"].get(project, {})
                where = root / (hub or items[0]["note"])
                res.append({"project": project, "own": alone,
                            "say": project if project.casefold() not in said and project_n.get(project.casefold()) == 1 else "",
                            "held": project in z.get("held", ()), "hub": hub, "note": hub or items[0]["note"], "folder": str(where.parent),
                            "session": sess.session_in(open_, where.parent), "newest": newest,
                            "late": 0 if parked else sum(1 for r in items if r.get("_late")),
                            "bare": 0 if parked else sum(1 for r in items if not r.get("resume")),
                            "verbs": ["wake" if parked else "park"] if hub and kept else [],
                            "threads": [trow(r, parked) for r in subs]})
            return res

        rows = [p for p in z["work"] if p["shown"] == "row"]
        parked = [p for p in z["work"] if p["shown"] == "parked"]
        out.append({"zone": z["name"], "linked": False, "live": len(rows), "late": sum(1 for r in rows if r.get("_late")), "done": z["done"],
                    "units": units(rows, False), "parked": units(parked, True)})
    return out


def document(root, today: Optional[dt.date] = None, sessions: Optional[Dict[str, str]] = None, desk: bool = False,
             model: Optional[dict] = None) -> dict:
    """WORK for the workspace at `root`. Reads; never writes. See the module's own text."""
    root = Path(root)
    today = today or dt.date.today()
    view = _view()
    model = model or view.build(root, only=("work", "todo", "example"), today=today)
    tab = view._todo().tab(root, today=today, model=model)
    hang_actions(model["zones"], tab, root)
    open_ = _sessions().normalise(sessions)
    doc = {"api": API, "today": today.isoformat(), "marks": True, "rows": rows_of(root, model, today, model.get("example")),
           "zones": zones_of(root, model, today, open_), "left": list(LEFT)}
    if not desk:
        for r in doc["rows"]:
            r["desk"] = None
        for z in doc["zones"]:
            for u in z["units"] + z["parked"]:
                for t in u["threads"]:
                    t["desk"] = None
    return doc
