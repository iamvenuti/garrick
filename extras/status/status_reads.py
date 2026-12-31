#!/usr/bin/env python3
"""status_reads.py: what the status extra reads, as data (0.98.0, P7i). No page is drawn here.

Until 0.98.0 these readers lived in `status.py`, beside the page that drew them, and the read helper (`live.py`), Explore's writer
(`explore.py`) and the Context queue (`finding_queue.py`) loaded the whole page builder to call them. They read the workspace's notes
through the core's view model, the jobs folder and its ledger, the check's kept result, the zones' Todo lists, the threads and the
launchers this Mac has. They write nothing but what they always wrote: the check's kept result (`check`), a file put in place whole
(`write_page`). Loaded beside this file, never run. Standard library only, Python 3.9 or later.
"""

from __future__ import annotations

import contextlib
import datetime as dt
import hashlib
import html
import importlib.util
import json
import os
import plistlib
import re
import shlex
import subprocess
import sys
import tempfile
import time
import urllib.parse
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

try:
    import fcntl
except ImportError:       # no file locks here: files are still renamed whole
    fcntl = None

sys.dont_write_bytecode = True

E = html.escape


E = html.escape


DAYS = 14


_FIND = None


def finder():
    """workspace_find.py, beside this file: where the workspace is, and the zone folders in it. It runs before any view model
    exists and must work when the workspace's own tools are older than this page, so it is this extra's, not the core's
    (#650): it ships in the same folder as this file and updates with it, and loads nothing from a folder before that
    folder is known to be a workspace."""
    global _FIND
    if _FIND is None:
        spec = importlib.util.spec_from_file_location("garrick_workspace_find", str(Path(__file__).with_name("workspace_find.py")))
        _FIND = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(_FIND)
    return _FIND


def load_agent(ws: Path):
    """The jobs extra's agent module, for the ledger and the caps, if it is installed."""
    here = Path(__file__).resolve().parent
    for folder in (ws / "System" / "jobs", here.parent / "jobs"):
        if (folder / "agent.py").is_file():
            sys.path.insert(0, str(folder))
            try:
                import agent  # noqa: F401
                try:
                    import job  # noqa: F401  (its lock rule, for "running now")
                except Exception:
                    pass
                return agent
            except Exception:
                return None
    return None


# The cmux extra's library, beside this folder as System/cmux/ is beside
# System/status/. With it, the page shows which projects and threads have a
# session open, and in the app offers Open and Close session, which the desk
# carries out. Without it, none of that is drawn.
CMUXLIB = Path(__file__).resolve().parent.parent / "cmux" / "cmuxlib.py"


def cmux_extra(lib: Optional[Path] = None):
    """The cmux extra's library, loaded; None when it is not here or does not load."""
    lib = lib or CMUXLIB
    if not lib.is_file():
        return None
    try:
        spec = importlib.util.spec_from_file_location("garrick_cmuxlib", str(lib))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    except Exception:
        return False


def sessions(ws: Path, lib: Optional[Path] = None) -> Optional[Dict[str, str]]:
    """Resolved folder -> "idle" or "working", for every session the cmux
    extra knows is open; None when the extra is not installed. A library that
    fails to load or answer counts as installed with nothing open."""
    mod = cmux_extra(lib)
    if mod is None:
        return None
    try:
        found = mod.sessions_by_folder(ws)
    except Exception:
        return {}
    return {os.path.realpath(str(k)): v for k, v in (found or {}).items() if v in ("idle", "working")}


def desk_ready(lib: Optional[Path] = None) -> bool:
    """Whether the desk can act here: the cmux extra is installed and finds
    cmux (its installed(); a library without that check is taken at its word)."""
    mod = cmux_extra(lib)
    if not mod:
        return False
    try:
        check = getattr(mod, "installed", None)
        return bool(check()) if callable(check) else True
    except Exception:
        return False


def session_in(open_: Optional[Dict[str, str]], folder: Path) -> Optional[str]:
    """The state of the sessions open in a folder or below it: working when
    any is, idle when all are, None when there are none."""
    if not open_:
        return None
    root = os.path.realpath(str(folder))
    found = [v for k, v in open_.items() if k == root or k.startswith(root + os.sep)]
    return ("working" if "working" in found else "idle") if found else None


def jobs_dir(agent) -> Path:
    if agent is not None:
        return agent.jobs_dir()
    set_to = os.environ.get("GARRICK_JOBS_DIR")
    if set_to:
        return Path(set_to).expanduser()
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Logs" / "garrick-jobs"
    return Path.home() / ".local" / "state" / "garrick-jobs"


_LIBS: Dict[Path, object] = {}


def workspace_lib(ws: Optional[Path]):
    """The workspace's own garrick_lib, from System/tools, when it is there:
    the parser check.py uses, so the page reads a note the way the check does."""
    if ws is None:
        return None
    if ws not in _LIBS:
        mod, src = None, ws / "System" / "tools" / "garrick_lib.py"
        if src.is_file():
            try:
                spec = importlib.util.spec_from_file_location("garrick_status_lib", str(src))
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
                if not callable(getattr(mod, "parse_frontmatter", None)):
                    mod = None
            except Exception:
                mod = None
        _LIBS[ws] = mod
    return _LIBS[ws]


# `behind`, a copy the share's colleagues have moved on from, is what the
# ledger expects of a `share` row, so the page leaves it out: Nurture lists it.
DRIFT_SAY = {"drifted": "has drifted from its shared copy", "missing": "is missing, here or on the share",
             "unread": "has a row in published.md that does not read",
             "conflict": "is a copy a sync conflict left on the share"}


def row_anchor(zone: str, project: str, thread: str = "") -> str:
    """The id of a project's or a thread's row on the Threads card, which a
    Needs attention row links (#323): "row-work-acme-review-pricing"."""
    return "row-" + re.sub(r"[^a-z0-9]+", "-", "/".join(x for x in (zone, project, thread) if x).lower()).strip("-")


def drift_day(iso: object) -> str:
    """"30 Oct", from the date drift.py recorded; "" for none."""
    d = as_date(iso)
    return "%d %s" % (d.day, d.strftime("%b")) if d else ""


def drifted(ws: Path) -> List[dict]:
    """What drift.py last found worth a look, from System/generated/drift.json,
    which it writes when run from a session or the app: a launchd job may
    not read a cloud folder, so the page never compares anything itself.
    Each with the sentence its Needs attention row says, which copy changed
    and when for one that drifted, and where its row leads: the thread's row
    on the Threads card for a file in a thread, else the project's (#323).
    `both` says drift.json names the two copies, for Show both."""
    mod = app_reader()
    data = mod.drift(ws) if mod is not None else {}       # the core reads the file (view_app.drift, #650)
    out = []
    for f in data.get("files", []):
        if not (isinstance(f, dict) and f.get("state") in DRIFT_SAY):
            continue
        project, name = str(f.get("project") or "?"), str(f.get("file") or "")
        thread = str(f.get("thread") or "")
        parts = name.split("/")
        if not thread and len(parts) > 2 and parts[0] == "Threads":
            thread = parts[1]                       # kept in a thread's folder, named from the project's
        where = project + (", " + thread if thread else "")
        here, shared = drift_day(f.get("here_changed")), drift_day(f.get("shared_changed"))
        if f["state"] == "drifted" and here and shared and f.get("newer") in ("here", "shared"):
            first, then = ("the shared copy", "the copy here") if f["newer"] == "shared" else ("the copy here", "the shared copy")
            said = "%s: %s: %s changed on %s, after %s (%s)" % (
                where, parts[-1], first, shared if f["newer"] == "shared" else here, then, here if f["newer"] == "shared" else shared)
        else:
            said = "%s: %s %s" % (where, name or "published.md", DRIFT_SAY[f["state"]])
        out.append({"text": said, "zone": str(f.get("zone") or ""), "project": project, "thread": thread,
                    "ledger": str(f.get("thread") or ""), "file": name,
                    "both": f["state"] == "drifted" and bool(f.get("here")) and bool(f.get("shared"))})
    return out


def workspace_context(ws: Path) -> dict:
    """System/context.md as the workspace's own garrick_lib reads it, or {}."""
    lib = workspace_lib(ws)
    try:
        return lib.load_context(ws) if lib is not None and callable(getattr(lib, "load_context", None)) else {}
    except Exception:
        return {}


def release_notice(ws: Path) -> Optional[Tuple[str, str]]:
    """With the release notice switched on, the newer Garrick the last question
    to GitHub found, as (line, link to its release notes); else None. Reads
    the answer kept in System/generated/, through the workspace's own
    garrick_lib, and never asks: release_ask() does, in the background."""
    lib = workspace_lib(ws)
    on, newer, say = (getattr(lib, n, None) for n in ("release_notice_on", "newer_release", "say_newer_release"))
    if not (callable(on) and callable(newer) and callable(say)):
        return None
    try:
        found = newer(ws) if on(ws) else None
        return (say(ws), found["url"]) if found else None
    except Exception:
        return None


def as_text(value) -> str:
    """A frontmatter value as one string: a list joined, nothing as ''."""
    if value is None:
        return ""
    if isinstance(value, list):
        return ", ".join(str(v) for v in value)
    return str(value)


def as_date(value) -> Optional[dt.date]:
    try:
        return dt.date.fromisoformat(as_text(value).strip()[:10])
    except ValueError:
        return None


def work_reader(ws: Path):
    """work.py, the one reader of the piece of work: the workspace's own copy in System/tools, else the one beside this
    extra (an installed System/status sits next to System/tools), else the clone's template."""
    for tools in (ws / "System" / "tools", Path(__file__).resolve().parent.parent / "tools",
                  Path(__file__).resolve().parent.parent.parent / "template" / "System" / "tools"):
        src = tools / "work.py"
        if src.is_file():
            if src not in _WORKS:
                spec = importlib.util.spec_from_file_location("garrick_work_status", str(src))
                _WORKS[src] = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(_WORKS[src])
            return _WORKS[src]
    raise FileNotFoundError("System/tools/work.py")


_WORKS: dict = {}


def view_reader(ws: Optional[Path] = None, need: str = ""):
    """view.py, the view model (#650): the workspace's own copy in System/tools, else the one beside this extra (an
    installed System/status sits next to System/tools), else the clone's template. `need` names a function the copy must
    have, so a workspace's older copy that lacks it is passed over."""
    homes = ([ws / "System" / "tools"] if ws is not None else []) + [
        Path(__file__).resolve().parent.parent / "tools", Path(__file__).resolve().parent.parent.parent / "template" / "System" / "tools"]
    for tools in homes:
        src = tools / "view.py"
        if src.is_file():
            if src not in _VIEWS:
                spec = importlib.util.spec_from_file_location("garrick_view_status", str(src))
                _VIEWS[src] = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(_VIEWS[src])
            if not need or callable(getattr(_VIEWS[src], need, None)):
                return _VIEWS[src]
    raise FileNotFoundError("System/tools/view.py")


_VIEWS: dict = {}


def piece_day(text) -> Optional[dt.date]:
    return dt.date.fromisoformat(text) if text else None


def piece_row(ws: Path, p: dict) -> dict:
    """One piece of the view model as the Threads card's row has it: paths and dates restored."""
    note = ws / p["note"]
    hub = ws / p["hub"] if p["hub"] else None
    if p["shown"] == "done":
        return {"zone": p["zone"], "project": p["project"], "thread": p["thread"], "note": note, "hub": hub, "status": "done",
                "party": list(p["party"]), "updated": piece_day(p["updated"]), "spoken": p["spoken"]}
    read, mark = p["read"], p["checkpoint"]
    row = {"zone": p["zone"], "project": p["project"], "thread": p["thread"], "note": note, "rel": p["rel"], "hub": hub,
           "party": list(p["party"]), "updated": piece_day(p["updated"]), "status": p["state"],
           "resume": p["resume"], "resumed": piece_day(p["resumed"]),
           "checkpoint": dict(mark, at=dt.datetime.fromisoformat(mark["at"]) if mark["at"] else None) if mark else None,
           "touched": piece_day(p["touched"]), "spoken": p["spoken"],
           "read": dict(read, date=piece_day(read["date"]), rows=dict(read["rows"]),
                        entry=(piece_day(read["entry"][0]), read["entry"][1]) if read["entry"] else None),
           "heading": p["heading"]}
    if "files" in p:
        row["files"], row["open"] = p["files"], p["open"]
    if p["held"]:
        row["held"] = True
    return row


def view_model(ws: Path, only=None, today: Optional[dt.date] = None) -> Optional[dict]:
    """The view model of the workspace, built once for a page (#650); None while the workspace has no view.py yet.
    `only` names the parts to build (view.PARTS), for a caller that needs one; `today` is the day it counts as ticked."""
    try:
        work_reader(ws)                  # the reader the view model builds on must be there too: 0.76.0's rule, kept
        mod = view_reader(ws)
        if not hasattr(mod, "PARTS") or not hasattr(mod, "jobs_reader") or not hasattr(mod, "app_reader"):    # a view.py from before 0.81.0, kept by an update that stopped half way
            raise FileNotFoundError("System/tools/view.py")
        mod.app_reader()
        mod.jobs_reader()                # a reader beside it that an update has not brought yet counts the same
        return mod.build(ws, only=only, today=today)
    except FileNotFoundError:
        return None


def threads(ws: Path, model: Optional[dict] = None) -> Dict[str, dict]:
    """Per zone, what the Threads card and Your work draw: every live thread's project, name, party and the date its
    note was last updated; whether the note has a Resume here block, with that block's own date, and its unwrapped
    checkpoint, with `touched`, the later of `updated:` and that checkpoint's day (#650: all of it decided by the
    view model, System/tools/view.py, which reads the notes; this page only draws it). A project with no thread note
    is its own single thread, read from its hub. A project whose hub says parked holds every live thread in it
    parked too, each marked `held`; `held` per zone names those projects.

    For the Threads card's search (#140), names only: `finished` per zone, the threads `done` counts, and
    `projects`, each project by name with its hub's status (live, parked or done), its spoken form and whether it is
    its own single thread (`own`). Nothing of a note's body is read here."""
    model = model or view_model(ws, ("work",))
    if model is None:
        # A half-finished update: this page is new and System/tools has no view.py or work.py yet. The page builds and says so.
        return {zone.name: {"rows": [], "parked": [], "done": 0, "folder": zone, "held": [], "finished": [], "projects": {},
                            "hubs": [], "needs_update": True} for zone in finder().zone_folders(ws)}
    out = {}
    for z in model["zones"]:
        work = z["work"]
        out[z["name"]] = {"rows": [piece_row(ws, p) for p in work if p["shown"] == "row"],
                          "parked": [piece_row(ws, p) for p in work if p["shown"] == "parked"],
                          "done": z["done"], "folder": finder().zone_folder(ws, z["name"]), "held": list(z["held"]),
                          "finished": [piece_row(ws, p) for p in work if p["shown"] == "done"],
                          "projects": {name: dict(v, hub=ws / v["hub"] if v["hub"] else None, party=list(v["party"]))
                                       for name, v in z["projects"].items()},
                          "open_links": [list(x) for x in z["open_links"]],
                          "hubs": [piece_row(ws, p) for p in work if p["shown"] == "hub"]}
    return out


_PREFS = None


def prefs():
    """prefs.py, beside this file: the one way to the choices the page keeps."""
    global _PREFS
    if _PREFS is None:
        spec = importlib.util.spec_from_file_location("garrick_prefs", str(Path(__file__).with_name("prefs.py")))
        _PREFS = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(_PREFS)
    return _PREFS


_OUTBOX = None


def outbox_mod():
    """outbox.py, beside this file: the roaming machine's queue of Todo actions (#612). None where it does not load."""
    global _OUTBOX
    if _OUTBOX is None:
        try:
            spec = importlib.util.spec_from_file_location("garrick_status_outbox", str(Path(__file__).with_name("outbox.py")))
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            _OUTBOX = mod
        except Exception:
            _OUTBOX = False
    return _OUTBOX or None


def machine_role(ws: Path) -> str:
    """This machine's role, solo where there is no machine.json (#612)."""
    box = outbox_mod()
    try:
        return box.role(ws) if box else "solo"
    except Exception:
        return "solo"


def machine_said(ws: Path) -> str:
    """The header's words for a machine that is not solo: its role and its name. "" for solo, which shows nothing."""
    role = machine_role(ws)
    if role == "solo":
        return ""
    name = outbox_mod().machine_name(ws)
    return "%s%s" % (role.capitalize(), " · " + name if name else "")


def todo_list(ws: Path, link: "Links", today: dt.date, model: Optional[dict] = None) -> List[dict]:
    """Preview: each zone's open actions, never written. Per zone: the lines of Todo.md grouped under its `## `
    headings in their order, then the lines that sit in thread notes ("In thread notes"), then what was ticked today,
    with counts of the open, the late and the undated. An empty section is left out, but an empty Inbox is said. A
    label names a note in the zone or, failing that, a project in System/. The view model reads the notes
    (view.zone_todo) and decides which note each line names; this decides what late means and how a row is sorted."""
    model = model or view_model(ws, ("todo",), today)
    out = []
    role = machine_role(ws)
    for z in (model or {}).get("zones", []):
        if "todo" not in z:
            continue
        data = z["todo"]
        zname = z["name"]
        todo_md = ws / data["file"] if data["file"] else None
        waits = outbox_mod().pending_marks(ws, zname) if role == "roaming" else {}
        held = [dict(h, role=role) for h in outbox_mod().held_requests(ws, zname)] if role in ("server", "roaming") else []

        def row(t, done=False):
            field = t["scheduled"] if t["waiting"] else t["due"]
            try:
                when = dt.date.fromisoformat(field) if field else None
            except ValueError:
                when = None
            late = bool(when and (when <= today if t["waiting"] else when < today)) and not done
            note = ws / t["note"] if t["note"] else None
            thread = t["label"]
            plain = {k: v for k, v in t.items() if k != "note"}
            plain["also"] = [tuple(a) for a in t["also"]]
            return dict(plain, when=when, late=late, done=done, field=field if when else "", label=thread, waits=waits.get(t["key"], ""),
                        project=t["project"], tname=t["tname"],
                        link=link.attrs(note) if note else "", zone=zname,
                        alpha=("%s\u0001%s" % (thread or ("￿" if t["unsure"] else ""), plain_text(t["text"]))).casefold())

        rows = [row(t) for t in data["tasks"]]
        if not rows and not todo_md:
            continue
        groups = []
        for name in data["order"]:
            if name in (g for g, _ in groups):
                continue
            items = [r for r in rows if r["file"] == "Todo.md" and r["section"] == name]
            if items or name == "Inbox":
                groups.append((name, sorted(items, key=lambda r: r["alpha"])))
        loose = [r for r in rows if r["file"] == "Todo.md" and r["section"] not in data["order"]]
        if loose:
            groups.append(("Not under a heading", sorted(loose, key=lambda r: r["alpha"])))
        elsewhere = [r for r in rows if r["file"] != "Todo.md"]
        if elsewhere:
            groups.append(("In thread notes", sorted(elsewhere, key=lambda r: (r["file"].lower(), r["alpha"]))))
        done = [row(t, done=True) for t in data["done"]]
        out.append(dict({"zone": zname, "file": todo_md, "groups": groups,
                         "done": sorted(done, key=lambda r: r["alpha"]), "open": len(rows),
                         "late": sum(1 for r in rows if r["late"]), "undated": sum(1 for r in rows if r["when"] is None)},
                        **({"held": held} if held else {})))
    return out


def todo_lists(ws: Path, link: "Links", today: dt.date, model: Optional[dict] = None) -> List[dict]:
    """The Todo tab's lists from the core's reader (`view_todo.tab`, #650): the same lists todo_list() draws, with the page's own
    parts put back (the link of a note, what the outbox holds, the row order). A workspace whose tools have no reader, or a
    reader that fails, gets todo_list() as before."""
    try:
        reader = view_reader(ws)._todo()
        if not callable(getattr(reader, "tab", None)):
            return todo_list(ws, link, today, model)
        doc = reader.tab(ws, today=today, model=model)
        role = machine_role(ws)
        out = []
        for z in doc["zones"]:
            zname = z["zone"]
            waits = outbox_mod().pending_marks(ws, zname) if role == "roaming" else {}
            nexts = outbox_mod().pending_next(ws, zname) if role == "roaming" else {}
            held = [dict(h, role=role) for h in outbox_mod().held_requests(ws, zname)] if role in ("server", "roaming") else []

            def row(t):
                note = ws / t["note"] if t["note"] else None
                plain = {k: v for k, v in t.items() if k not in ("note", "when", "api")}
                plain["also"] = [tuple(a) for a in t["also"]]
                when = dt.date.fromisoformat(t["when"]) if t["when"] else None
                return dict(plain, when=when, label=t["label"], waits=waits.get(t["key"], ""), waitsNext=nexts.get(t["key"], ""),
                            link=link.attrs(note) if note else "", zone=zname,
                            alpha=("%s\u0001%s" % (t["label"] or ("￿" if t["unsure"] else ""), plain_text(t["text"]))).casefold())

            groups = []
            for g in z["groups"]:
                rows = [row(t) for t in g["rows"]]
                key = (lambda r: (r["file"].lower(), r["alpha"])) if g["name"] == "In thread notes" else (lambda r: r["alpha"])
                groups.append((g["name"], sorted(rows, key=key)))
            out.append(dict({"zone": zname, "file": ws / z["file"] if z["file"] else None, "groups": groups,
                             "done": sorted((row(t) for t in z["done"]), key=lambda r: r["alpha"]), "open": z["open"],
                             "late": z["late"], "undated": z["undated"]}, **({"held": held} if held else {})))
        return out
    except Exception:
        return todo_list(ws, link, today, model)


SECTION_TAGS = ("Inbox", "Waiting on")       # what a line in the threaded view says of the section it sits in (#596)


TRAILING_SOURCE = re.compile(r"\s+·\s+(\[[^\[\]]*\]\([^()\s]*\)|\[\[[^\[\]]*\]\])\s*$")


def todo_place(r: dict) -> Tuple[str, str]:
    """The name column of a line (#756), as Your work draws it: the thread in bold with `Zone / Project` under it; a line that
    names a project and no thread has the project in bold and the zone alone under it. A line with no place has none. An
    unsure line says `thread?` and nothing under it."""
    zone, project, thread = r["zone"], r.get("project") or "", r.get("tname") or ""
    if r["unsure"] and not r["label"]:
        return "thread?", ""
    if thread:
        return thread, "%s / %s" % (zone, project) if project else zone
    if project:
        return project, zone
    return (r["label"] or ""), (zone if r["label"] else "")


def explained_errors(C: Optional[dict]) -> Dict[str, List[dict]]:
    """Only errors the check chip can explain, grouped by the file named in the kept check."""
    flags: Dict[str, List[dict]] = {}
    for f in (C or {}).get("findings") or []:
        if not isinstance(f, dict) or f.get("severity") != "error":
            continue
        path = re.sub(r":\d+$", "", str(f.get("path") or ""))
        said = explained(f)
        if path and said:
            flags.setdefault(path, []).append(dict(said, path=path, finding=f))
    return flags


def errors_in(flags: dict, here: str, hub_own: bool):
    """A hub leaves its threads’ files to their own rows."""
    for path in sorted(p for p in flags if p.startswith(here) and not (hub_own and p[len(here):].startswith("Threads/"))):
        yield from flags[path]


def thread_actions(T: Dict[str, dict], lists: List[dict], C: Optional[dict], ws: Path) -> None:
    """Hang what a thread owes on each of its rows: `actions`, its open task
    lines, the late ones first; `next`, the first of them; `late`, whether
    one of them is late; `checks`, the error findings
    against a file in its folder that the page can explain and fix
    (explained(), with Nurture's mechanical fix where it has one), and
    `flagged`, how many; and `urgent`, late or flagged.

    The actions are the zone's own task lines, the ones the Todo tab shows: a
    line in `Todo.md` that belongs to the thread's note (`belongs`, which
    work.py decides: a name two notes share is neither's), and any line in the
    thread's own folder. Urgency is the action's and never the row's age. A
    thread nobody has touched for seven weeks is often simply slow, or
    waiting on somebody; a thread with nothing open at all is not urgent
    either. A warning never marks a row, nor an error the page cannot say
    in plain words with its fix (#179): both stay on the Checks card and in
    Nurture, where the user goes to tidy up on purpose."""
    flags = explained_errors(C)
    per_zone = {z["zone"]: [r for _, rows in z["groups"] for r in rows] for z in lists}
    for zone, data in T.items():
        labels: Dict[str, List[dict]] = {}
        folders: Dict[str, List[dict]] = {}
        for a in per_zone.get(zone, []):
            if a["file"] != "Todo.md":
                folders.setdefault(Path(a["file"]).parent.as_posix(), []).append(a)
            elif a["belongs"]:
                labels.setdefault(a["belongs"], []).append(a)
        for r in data["rows"] + data["parked"] + data.get("hubs", []):
            mine, seen = [], set()
            for a in labels.get(r["note"].relative_to(ws).as_posix(), []) + folders.get(Path(r["rel"]).parent.as_posix(), []):
                if (a["file"], a["key"]) not in seen:
                    seen.add((a["file"], a["key"]))
                    mine.append(a)
            mine.sort(key=lambda a: (0 if a["late"] else 1, a["when"] or dt.date.max, a["alpha"]))
            here = r["note"].parent.relative_to(ws).as_posix() + "/"
            r["actions"] = mine
            r["next"] = mine[0] if mine else None
            r["late"] = any(a["late"] for a in mine)
            r["checks"] = []
            hub_own = r["note"] == r.get("hub")           # a hub's own row leaves its threads' files to their rows
            for x in errors_in(flags, here, hub_own):
                if "fixed_by" not in x:
                    x["fixed_by"] = nurture_fix(ws, x["finding"])
                r["checks"].append(dict(x, shown=x["path"][len(here):]))
            r["flagged"] = len(r["checks"])
            r["urgent"] = bool(r["late"] or r["flagged"])


# The check chip (#179). An error finding marks a thread's row only where the
# page can say what is wrong in plain words and what fixes it. Each entry is
# the checks it is for, a pattern for check.py's message, what is wrong, what
# fixes it, and the request to copy for the assistant, said with the thread's
# name: `nurture`, `wrap` or `finish`. A message no entry matches leaves the
# row as it is. A wall finding is said without its material: no party, file
# content or words that matched, which the Checks card and Nurture name.
CHECK_SAID = (
    (("threads", "projects"), r"`status` is (?P<v>.+?), should be ",
     "Its status says {v}, a word no tool reads: a thread is active, parked or done.",
     "Set `status:` to whichever of the three it is.", "nurture"),
    (("threads", "projects"), r"frontmatter `type` is (?P<v>.+?), should be (?P<want>\w+)$",
     "It is not marked as a {want}, so the tools do not read it as one.",
     "Set `type: {want}` in its frontmatter.", "nurture"),
    (("projects",), r"frontmatter `zone` is (?P<v>.+?) but the project sits in (?P<zone>.+)$",
     "It names the zone {v}, but the project sits in {zone}.",
     "Set `zone: {zone}` in its frontmatter.", "nurture"),
    (("threads", "projects"), r"`(?P<key>created|updated)` is (?P<v>.+?), should be a date written YYYY-MM-DD$",
     "Its `{key}:` date, {v}, is not one the tools can read.",
     "Write it as the year, month and day, YYYY-MM-DD.", "nurture"),
    (("threads",), r"status is done but there is no `### Outcome` block$",
     "It says done, but has no Outcome block saying what was delivered or decided.",
     "Finish it: the threads skill writes the Outcome where the resume point was.", "finish"),
    (("threads",), r"`### Outcome` sits outside `## State of play`$",
     "Its Outcome block sits outside State of play, where the tools look for it.",
     "Move `### Outcome` under `## State of play`.", "nurture"),
    (("threads",), r"no `## State of play` section$",
     "It has no State of play section, where its resume point lives.",
     "Wrap it: a wrap writes the section and its Resume here block.", "wrap"),
    (("threads",), r"no `### Resume here` block$",
     "It has no Resume here block, so nobody can pick it up cold.",
     "Wrap it: a wrap writes the block.", "wrap"),
    (("threads",), r"`### Resume here` sits outside `## State of play`$",
     "Its Resume here block sits outside State of play, where the tools look for it.",
     "Move `### Resume here` under `## State of play`.", "nurture"),
    (("threads", "projects"), r"`party` (?P<v>\S+) is not a tag in the Parties table$",
     "It names the party {v}, which is not in the Parties table, so no wall can be checked for it.",
     "Correct the tag, or add the party to the Parties table first.", "nurture"),
    (("links",), r"links (?P<v>.+), in the (?P<zone>.+) zone; zones never reference each other unless asked$",
     "It links into the {zone} zone, and zones never link to each other.",
     "Take the link out, or keep what it points at in this zone.", "nurture"),
    # The names keep their code spans and no quotes (`key` is not quoted), so a note that keeps these words is not read as
    # unfinished (#875). The second row is K1's warning (0.97.0): a placeholder in the body of a note of the person's own.
    (("placeholders",), r"unfilled (?P<key>.+); the install did not finish$",
     "It still holds {key}, which the installer should have filled in.",
     "Fill each one in, or take it out.", "nurture"),
    (("placeholders",), r"holds (?:an installer placeholder|installer placeholders) \((?P<key>.+)\) in a note of yours; ",
     "A note of yours holds {key}, a mark the installer fills in with a value.",
     "If you quoted it, put it in backticks. If not, fill it in or take it out.", "nurture"),
    (("walls",), r"",
     "It names, links or quotes something from the far side of a wall, so its zone will not commit it.",
     "Take that material out. Nurture names the file and the wall, and takes it out only on your yes.", "nurture"),
)


def explained(f: dict) -> Optional[dict]:
    """What the page says of an error finding: `what` is wrong and what `fix`es
    it, in plain words, and `say`, the request to copy; None for a finding no
    entry of CHECK_SAID covers, which then marks no row."""
    check, message = str(f.get("check") or ""), str(f.get("message") or "")
    for checks, pattern, what, fix, say in CHECK_SAID:
        m = re.match(pattern, message) if check in checks else None
        if m:
            words = {k: (v if k in ("key", "want", "zone") else "“%s”" % v.strip("'\"")) for k, v in m.groupdict().items()}
            return {"check": check, "what": what.format(**words), "fix": fix.format(**words), "say": say}
    return None


_NURTURE: Dict[Path, object] = {}


def nurture_lib(ws: Path):
    """The workspace's own System/tools/nurture.py and a context for it, once
    per workspace, or None: the page asks it which findings it has a
    mechanical fix for, so a Fix button stands exactly where `nurture.py fix`
    would apply one. What it imports leaves sys.modules and sys.path as they
    were; the module keeps its own references."""
    if ws not in _NURTURE:
        lib, src = None, ws / "System" / "tools" / "nurture.py"
        if src.is_file():
            path, before, name = list(sys.path), set(sys.modules), "garrick_status_nurture"
            try:
                spec = importlib.util.spec_from_file_location(name, str(src))
                mod = importlib.util.module_from_spec(spec)
                sys.modules[name] = mod                 # its dataclasses look their module up by name
                spec.loader.exec_module(mod)
                if callable(getattr(mod, "claim_mechanical", None)):
                    lib = (mod, mod.Ctx(ws, headless=True))
            except Exception:
                lib = None
            finally:
                sys.path[:] = path
                for k in set(sys.modules) - before:
                    sys.modules.pop(k, None)
        _NURTURE[ws] = lib
    return _NURTURE[ws]


def nurture_fix(ws: Path, f: dict) -> Optional[str]:
    """Nurture's mechanical fix for a finding, in words, or None where it has
    none: claimed as `nurture.py` claims it, so the page never offers a Fix
    the tool would hold or decline."""
    lib = nurture_lib(ws)
    if lib is None:
        return None
    N, ctx = lib
    try:
        item = N.Item("check", str(f.get("check") or ""), N.strip_line(str(f.get("path") or "")),
                      str(f.get("message") or ""), str(f.get("ear") or ""), str(f.get("severity") or "warning"))
        if not N.claim_mechanical(ctx, item) or not item.fix:
            return None
        if item.fix.get("op") == "status":
            return "Change it to `%s`, the word every tool reads." % item.fix.get("to")
        said = N.say_mechanical(item)
    except Exception:
        return None
    said = said[len(item.path) + 2:] if said.startswith(item.path + ": ") else said
    return said[:1].upper() + said[1:] + "."


# Context debt (#69), beside the check's findings: what Nurture left, weighed
# by kind, as the workspace's own nurture.py keeps it in each day's record.
# The page reads the records through that module and runs nothing. No record
# of the whole workspace yet, or a nurture.py older than the debt, shows
# nothing: a zero would look measured.
DEBT_DAYS = 30


def debt_history(ws: Path, today: dt.date) -> Tuple[List[Tuple[dt.date, dict]], Callable[[str], Tuple[str, str]]]:
    """(day, debt) for the last DEBT_DAYS days that have a record of the
    whole workspace, oldest first, and how nurture.py names a scope and the
    request that nurtures it; [] without a record, or without a nurture.py
    that keeps them."""
    lib = nurture_lib(ws)
    N = lib[0] if lib is not None else None
    if N is None or not callable(getattr(N, "debt_history", None)) or not callable(getattr(N, "scope_said", None)):
        return [], lambda scope: (scope, "")
    try:
        return [(d, x) for d, x in N.debt_history(ws, today, DEBT_DAYS) if isinstance(x, dict)], N.scope_said
    except Exception:
        return [], N.scope_said


def coverage(ws: Path, today: dt.date) -> dict:
    """What the latest Nurture record looked at, and what *Look now*'s run is doing, as nurture.py's coverage() and
    look_state() read them; a nurture.py older than both says "whole" where it keeps a whole record, else "none"."""
    lib = nurture_lib(ws)
    N = lib[0] if lib is not None else None
    out = {"state": "none", "missing": [], "day": None, "debt": {}, "failed": False, "look": ""}
    if N is not None and callable(getattr(N, "coverage", None)) and callable(getattr(N, "look_state", None)):
        try:
            out.update(N.coverage(ws, today, DEBT_DAYS), look=N.look_state(ws))
        except Exception:
            out["state"] = "fault"
        return out
    history, _ = debt_history(ws, today)
    if history:
        out.update(state="whole", day=history[-1][0], debt=history[-1][1])
    try:
        mark = json.loads((ws / "System" / "generated" / "nurture" / "look.state").read_text(encoding="utf-8")).get("state")
    except (OSError, ValueError, AttributeError):
        mark = ""
    if mark == "failed":          # *Look now* was refused: this nurture.py cannot look (page_action.look_now)
        out.update(state="partial", look="failed")
    return out


def debt_points(n):
    return int(n) if float(n).is_integer() else round(n, 2)


def nurture_outcome(ws: Path, day: dt.date) -> Optional[dict]:
    """What Nurture's record for `day` says it fixed, was answered and left,
    as nurture.py's day_outcome() reads it; None without one."""
    lib = nurture_lib(ws)
    N = lib[0] if lib is not None else None
    if N is None or not callable(getattr(N, "day_outcome", None)):
        return None
    try:
        return N.day_outcome(ws, day)
    except Exception:
        return None


def noun(n: int, one: str, many: str = "") -> str:
    """The noun that agrees with a count: "error" for 1, "errors" for any other. Every place the page joins a count to a
    noun goes through here (or counted(), or the script's pl()), so none reads "1 errors"."""
    return one if n == 1 else (many or one + "s")


def counted(n: int, one: str, many: str = "") -> str:
    return "%d %s" % (n, noun(n, one, many))


# What the Context card says (#530, #542): which scopes need the user, and for how long, from the one-pass forecast (the
# latest Nurture record's standing findings by scope), and one word for the trend over the last TREND_DAYS nights.
# The minutes are a fixed cost per kind, summed and rounded up to five; never a range.
MINUTES_WALL, MINUTES_CALL, MINUTES_STEP = 2, 1, 5


def minutes_for(walls: int, calls: int) -> int:
    """About how long a scope takes: two minutes a wall finding and one a judgment call, rounded up to a multiple
    of five, so at least five."""
    raw = walls * MINUTES_WALL + calls * MINUTES_CALL
    return max(MINUTES_STEP, -(-raw // MINUTES_STEP) * MINUTES_STEP)


def scope_order(scope: str) -> Tuple[int, str]:
    """Zones first, by name, then the wikis, then System."""
    return (0 if scope.startswith("Zones/") else 1 if scope.startswith("Wikis/") else 2, scope.casefold())


def needing_you(scopes: Dict[str, Dict[str, int]]) -> List[dict]:
    """One entry for each scope whose standing findings need the user: `walls`, and `calls`, every kind that is
    neither a wall nor mechanical. A scope with only mechanical findings has none."""
    out = []
    for scope in sorted(scopes, key=scope_order):
        kinds = scopes[scope]
        walls = int(kinds.get("wall", 0))
        calls = sum(int(n) for k, n in kinds.items() if k not in ("wall", "mechanical"))
        if walls or calls:
            out.append({"scope": scope, "walls": walls, "calls": calls, "minutes": minutes_for(walls, calls)})
    return out


def need_said(n: dict) -> str:
    parts = [p for p in (counted(n["walls"], "wall finding") if n["walls"] else "",
                         counted(n["calls"], "judgment call") if n["calls"] else "") if p]
    return "%s, about %s" % (" and ".join(parts), counted(n["minutes"], "minute"))


_FQ = None


def queue_mod():
    """finding_queue.py, beside this file: the plain wording of a finding and the answers to it (#535)."""
    global _FQ
    if _FQ is None:
        spec = importlib.util.spec_from_file_location("garrick_finding_queue", str(Path(__file__).with_name("finding_queue.py")))
        _FQ = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(_FQ)
    return _FQ


def forecast_items(ws: Path, day: dt.date) -> List[dict]:
    """The standing findings of the Nurture record of `day` that weigh anything, each with its scope: the one-pass
    forecast, as nurture.py's day_outcome() counts it. The list the card's lines and the queue are both made from, so
    a line's number and its queue's are one. [] without a record or a nurture.py that keeps them."""
    lib = nurture_lib(ws)
    N = lib[0] if lib is not None else None
    if N is None or not getattr(N, "REPORTS", None) or not callable(getattr(N, "debt_settings", None)) or not callable(getattr(N, "debt_scope", None)):
        return []
    try:
        mod = app_reader()
        rec = mod.nurture_report(ws, N.REPORTS, day) if mod is not None else None     # the core reads the record (view_app.nurture_report, #650)
        if rec is None:
            return []
        weights, _ = N.debt_settings(Path(ws))
    except (OSError, ValueError):
        return []
    out = []
    for f in rec.get("standing") or []:
        kind = str(f.get("kind", "")) if isinstance(f, dict) else ""
        # a wall is on the card whatever its weight: the weight sets the debt figure, not whether a wall shows
        if kind and (kind == "wall" or weights.get(kind, getattr(N, "UNKNOWN_WEIGHT", 1))):
            path = re.sub(r":\d+$", "", str(f.get("path", "")))
            out.append({"kind": kind, "path": path, "line": str(f.get("line") or ""), "check": str(f.get("check") or ""),
                        "scope": N.debt_scope(path)})
    return out


def quick_messages(ws: Path, C: Optional[dict]) -> Dict[Tuple[str, str], str]:
    """The quick check's own text for each finding, by (path, check), a wall's by (path, "wall"): what the queue's
    Details and its figures use where the card has them. Nothing run: the card's check result, as it is."""
    out: Dict[Tuple[str, str], str] = {}
    lib = nurture_lib(ws)
    words = tuple(getattr(lib[0], "WALL_WORDS", ())) if lib is not None else ()
    for f in (C or {}).get("findings", []) if C and not C.get("failed") and not C.get("pending") else []:
        path, message, check = re.sub(r":\d+$", "", str(f.get("path") or "")), str(f.get("message") or ""), str(f.get("check") or "")
        wall = check == "walls" or any(w in message for w in words)
        out.setdefault((path, "wall" if wall else check), message)
    return out


def quick_needs(ws: Path, C: Optional[dict], covered: Dict[str, List[dict]]) -> List[dict]:
    """The quick check's wall findings and errors in a scope no question covers (#535): items for the queue, built
    from the card's own check result, so a wall or an error the check lists is never behind "Nothing needs you."
    A wall is listed, with the check's text, as a record's wall is; any other error is a finding of its own kind."""
    lib = nurture_lib(ws)
    N = lib[0] if lib is not None else None
    if N is None or not callable(getattr(N, "debt_scope", None)) or not C or C.get("failed") or C.get("pending"):
        return []
    words = tuple(getattr(N, "WALL_WORDS", ()))
    out, seen = [], set()
    for f in C.get("findings", []):
        path, message, check = re.sub(r":\d+$", "", str(f.get("path") or "")), str(f.get("message") or ""), str(f.get("check") or "")
        wall = check == "walls" or any(w in message for w in words)
        if not wall and str(f.get("severity") or "") != "error":
            continue
        scope = N.debt_scope(path)
        if covered.get(scope) or (path, wall, message) in seen:
            continue
        seen.add((path, wall, message))
        out.append({"kind": "wall" if wall else "judgment", "check": "" if wall else check, "path": path, "scope": scope,
                    "line": "%s: %s" % (path, message) if path else message, "message": message, "listed": True,
                    "title": check.capitalize() if check else "Check finding"})
    return out


def finding_queues(ws: Path, history: List[Tuple[dt.date, dict]], C: Optional[dict], today: dt.date,
                   said: Callable[[str], Tuple[str, str]], kept_out: Optional[list] = None,
                   tidy_items: Optional[list] = None) -> Optional[Dict[str, List[dict]]]:
    """{scope: its questions} for every scope that needs the user, from the forecast's findings, each enriched with
    the quick check's text where it has the same path and check (a wall: the same path); None when this page has no
    queue to build, and the card then keeps its Nurture button. Built for every scope at page build, as the findings
    list was: it shows no more than that list did."""
    if not history:
        return {}
    try:
        fq = queue_mod()
        items = forecast_items(ws, history[-1][0])
        quick = quick_messages(ws, C)
        if C and not C.get("failed") and not C.get("pending"):
            # the quick check is current: a finding it no longer lists is gone now (an answer applied since the record
            # was written), so it is not asked again. A wall is never dropped this way.
            items = [it for it in items if it["kind"] == "wall" or (it["path"], it["check"]) in quick]
        for it in items:
            plain = fq.plain_kind(it)
            message = quick.get((it["path"], "wall" if it["kind"] == "wall" else it["check"]))
            it["ask"] = said(it["scope"])[1]
            if it["kind"] == "wall":
                it["listed"] = message is not None
            if message:
                it["message"] = message
            elif plain in fq.PLAIN_KINDS and it["kind"] != "wall":
                it["message"] = it["line"][len(it["path"]) + 2:] if it["line"].startswith(it["path"] + ": ") else it["line"]
        if tidy_items is not None:
            tidy_items.extend(items)       # what Garrick may tidy up itself after this build (#763)
        hidden = fq.later_hidden(ws, today)
        planner = fq.Planner(ws)           # one plan budget for the whole build
        kept = fq.kept_hashes(ws)
        if kept_out is None:
            kept_out = []
        queues = fq.forecast_questions(items, hidden, ws, planner, kept, kept_out)
        extra = quick_needs(ws, C, queues)
        kept_paths = {str(r.get("path")) for r in kept_out}
        extra = [it for it in extra if str(it.get("path")) not in kept_paths]       # a kept finding is never added back as an extra
        for it in extra:
            it["ask"] = said(it["scope"])[1]
        for scope, qs in fq.forecast_questions(extra, hidden, ws, planner, kept, kept_out).items():
            queues.setdefault(scope, qs)
        return queues
    except Exception:
        return None


def scope_title(scope: str, said: Callable[[str], Tuple[str, str]]) -> str:
    """A place as the card's line and the queue's bar name it: a zone by its name, a wiki as "The Meetings wiki"."""
    name = said(scope)[0]
    if name == scope:
        name = scope.split("/", 1)[-1]
    return name[:1].upper() + name[1:]


def work_place(scope: str, said: Callable[[str], Tuple[str, str]]) -> str:
    """A place as the request "work in the answers in <place>" names it: a zone by its name, a wiki as "the Knowledge wiki"."""
    place = said(scope)[0]
    return scope.split("/", 1)[-1] if place == scope else place


def answered_in(qdata: Optional[dict], scope: str) -> int:
    """How many answers wait to be worked in for one place: a zone's own, or the Knowledge wiki's; 0 for any other, and
    never the sum of two."""
    if not qdata:
        return 0
    if scope == "Wikis/Knowledge":
        return int(qdata.get("knowledge_answered") or 0)
    if scope.startswith("Zones/"):
        return int(((qdata.get("buckets") or {}).get(scope.split("/", 1)[1]) or {}).get("answered") or 0)
    return 0


def override_times(ws: Path) -> List[str]:
    """When each wall override of the last 30 days fell, from garrick_lib's read of the refusal record; [] when
    this workspace's library has no such read."""
    read = getattr(workspace_lib(ws), "refusal_override_times", None)
    try:
        return list(read(ws)) if read else []
    except Exception:
        return []


def wall_place(queues: Optional[Dict[str, List[dict]]]) -> str:
    """The scope whose queue holds the most wall findings, the first by scope_order on a tie; "" with none or no
    queue. A name the page already carries for its queues, never a count of two places."""
    best, most = "", 0
    for scope in sorted(queues or {}, key=scope_order):
        n = sum(1 for q in queues[scope] if q.get("id") == "wall")
        if n > most:
            best, most = scope, n
    return best


def add_projects(T: Dict[str, dict]) -> Dict[str, List[dict]]:
    """Per zone, the projects the + dialog offers, each with the threads that
    have notes of their own. A project is parked when all its threads are."""
    out: Dict[str, List[dict]] = {}
    for zone, data in T.items():
        groups: Dict[str, list] = {}
        for r in data["rows"] + data["parked"]:
            groups.setdefault(r["project"], []).append(r)
        out[zone] = [{"name": p, "parked": all(r["status"] == "parked" for r in rs),
                      "subs": [{"name": r["thread"], "parked": r["status"] == "parked"}
                               for r in sorted(rs, key=lambda r: r["thread"].casefold()) if r["note"] != r["hub"]]}
                     for p, rs in groups.items()]
    return out


_GD = None


def guide_mod():
    """guide.py, beside this file: the Markdown renderer, and the Guide tab's pages."""
    global _GD
    if _GD is None:
        spec = importlib.util.spec_from_file_location("garrick_guide", str(Path(__file__).with_name("guide.py")))
        _GD = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(_GD)
    return _GD


def inboxes(ws: Path, model: Optional[dict] = None) -> List[Tuple[str, Path, int]]:
    """Files waiting to be filed: each zone's Inbox and the Meetings inbox, as the view model counts them (#650): one
    zone or one wiki per row, and none for a zone that is a link or an Inbox that leads out of its zone."""
    model = model or view_model(ws, ("inbox",))
    if model is None:
        return []                 # a half-finished update: the Threads card says so
    return [(q["place"], ws / q["folder"], q["count"]) for q in model["queues"]["inbox"]]


def check_file(out: Path) -> Path:
    """Where the check's last result for the page at `out` is kept: beside it, never committed."""
    return out.with_name(out.stem + ".check.json")


def kept_check(store: Path, ws: Path, now: dt.datetime) -> Optional[dict]:
    """The result a build kept in `store` for this workspace, of whatever age,
    marked `kept` and carrying `at`, when the check ran; None when there is
    none, or it cannot be read (#382)."""
    mod = app_reader()
    data = mod.kept_check(store) if mod is not None else None    # the core reads the kept file (view_app.kept_check, #650); this page writes it
    if data is None:
        return None
    try:
        at, result = float(data["at"]), data["result"]
    except (ValueError, KeyError, TypeError):
        return None
    if data.get("workspace") != str(ws) or not isinstance(result, dict) or result.get("failed"):
        return None
    if now.timestamp() < at:
        return None                           # from the future: not a result to trust
    return dict(result, at=at, kept=True)


def kept_said(C: Optional[dict], now: dt.datetime) -> str:
    """How old a kept check result is, in the Checks card's words, for every
    place that shows its counts (#298): "" when this build ran the check."""
    if not (C and C.get("kept")):
        return ""
    return "As the check found it %s" % age(dt.datetime.fromtimestamp(C["at"]), now)


def check(ws: Path, store: Optional[Path] = None, reuse: Optional[float] = None,
          now: Optional[dt.datetime] = None) -> Optional[dict]:
    """check.py's findings, run as the page is built. With `--quick`, where the
    workspace's check.py has it: every check but the comparison of wording
    with the meetings, which on a large workspace is most of a full run's
    time, and which the commit hook and a scheduled full check still make.

    With `store`, a result is kept there for the next build, and with `reuse`
    as well, the one kept there is shown, whatever its age, and the check is
    never run: what scaffold.py's and correct.py's rebuilds ask for (#260,
    #382), so a thread a session made reaches the page in seconds. The
    builds that run the check keep it fresh. With no result kept, such a
    build says there is none yet (`pending`) rather than claim a pass. A
    check that did not run is never kept."""
    tool = ws / "System" / "tools" / "check.py"
    if not tool.is_file():
        return None
    now = now or dt.datetime.now()
    if store is not None and reuse:
        kept = kept_check(store, ws, now)
        return kept if kept is not None else {"failed": True, "pending": True}
    try:
        quick = ["--quick"] if "--quick" in tool.read_text(encoding="utf-8") else []
    except OSError:
        quick = []
    try:
        proc = subprocess.run([sys.executable, str(tool), "--root", str(ws), "--json"] + quick,
                              capture_output=True, text=True, timeout=300)
        data = json.loads(proc.stdout)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return {"failed": True}
    titles = {}
    try:
        src = tool.read_text(encoding="utf-8")
        titles = dict(re.findall(r'\(\s*"([a-z-]+)",\s*"([^"]+)"\s*\)', src.split("EAR_GROUP")[0]))
    except OSError:
        pass
    data["titles"] = titles
    if store is not None:
        try:
            write_page(store, json.dumps({"workspace": str(ws), "at": now.timestamp(), "result": data}, ensure_ascii=False) + "\n")
        except OSError:
            pass                              # the next build runs the check again
    return data


def repos(ws: Path, model: Optional[dict] = None) -> List[dict]:
    """The root, each zone, and the wikis: the installer makes one repository at Wikis/ for both. A wiki with a repository
    of its own is listed too. When git fails or runs out of time, the repository is `unread`, never clean: an empty answer
    is not a count of nothing. The view model asks git (view.repo_records); this gives each a folder and its times."""
    model = model or view_model(ws, ("repos",))
    day = lambda x: dt.datetime.fromisoformat(x) if x else None  # noqa: E731
    return [{"name": r["name"], "folder": ws / r["folder"], "dirty": r["dirty"],
             "changes": [(p, tuple(k)) for p, k in r["changes"]], "unread": r["unread"], "since": day(r["since"]),
             "last": day(r["last"])} for r in (model or {}).get("repos", [])]


STALE_CHANGES = dt.timedelta(hours=24)   # uncommitted for longer than this is raised


def say_files(n: int) -> str:
    return "1 changed file" if n == 1 else "%d changed files" % n


def plain_title(title: str) -> str:
    """A log line's title as plain words, or "an entry" where it has none."""
    return plain_text(title).strip(" .,:") or "an entry"


# What a note is, in the order the legend shows them. Colours are fixed so a
# kind looks the same in every workspace; none is amber or red, which the
# rings use for threads gone quiet. Threads take the brand blue, the light
# theme's accent, which also draws the lines of a selected note. A mail page
# (`type: email` in the Meetings wiki) has its own kind beside meetings.
KINDS = [("project", "project", "#e07b39"), ("thread", "thread", "#3d73e0"),
         ("note", "other notes", "#9aa0a6"), ("meeting", "meeting", "#7a5af8"), ("mail", "mail", "#c94f9c"),
         ("person", "person", "#13a38a"), ("source", "source", "#7c9a2d"), ("concept", "concept", "#8c6d1f"),
         ("entity", "entity", "#4b6584"), ("decision", "decision", "#0b7f97")]


# Each place's kinds come from Garrick's own model of it first: a page whose
# type names a kind of the model's wikis takes it in any wiki, so a Meetings
# page of `type: entity` is an entity. A type the model does not know, shared
# by at least KIND_FROM_PAGES pages of one wiki, is a kind of its own, named
# from the type (`domain`, Domains), coloured from PAGE_COLOURS (#250). Any
# other page is drawn as other notes. A place's hubs are what its core view
# joins: a zone's projects and threads, the people and entities in Meetings
# (#320), the concepts and entities in any other wiki. A place opens on its
# hubs, but Meetings on its people (OPENS): entities are in the legend there,
# off until turned on.
WIKI_KINDS = ("meeting", "mail", "person", "source", "concept", "entity", "decision")
HUBS = {"": ("project", "thread"), "Meetings": ("person", "entity"), "*": ("concept", "entity")}
OPENS = {"Meetings": ("person",)}
# Two hubs are joined only through a page that records something that happened (0.91.0): a meeting or a mail in Meetings, a source in Knowledge or any other
# wiki. A catalogue page, one that lists or counts the hubs (an index of domains or entities, log.md, a lint report, a domain page), joins nothing: one such
# page links every hub, and joining through it would draw every pair.
RECORDS = {"Meetings": ("meeting", "mail"), "*": ("source",)}
KIND_FROM_PAGES = 3
# Colours for the kinds found from pages, after KINDS's: none near a shipped
# kind's, amber, red or another of these, and each at least 2.9 to 1 against
# the card in both themes. A type keeps the colour its name hashes to, or the
# next one free, so a kind does not change colour when another one comes.
PAGE_COLOURS = ("#0099b8", "#a83fbf", "#2f9e44", "#a14a6b", "#6b8fcf", "#9b5d3a")
# How the legend names each kind: plural, as a filter reads (#250).
KIND_SAID = {"project": "Projects", "thread": "Threads", "note": "Other notes", "meeting": "Meetings", "mail": "Mail",
             "person": "People", "source": "Sources", "concept": "Concepts", "entity": "Entities", "decision": "Decisions"}
WIKI_LABEL = 40          # characters of a wiki page's title drawn on the graph; the card has it whole


# The longest name a kind found from pages takes: page_action.py's GRAPH_FOUND
# holds a kind Settings › Graph colours saves to the same shape (#291).
FOUND_KIND_MAX = 60


def found_kind(typed: str) -> str:
    """A page's `type:`, lower case, as the kind it would found (#250): its
    letters, digits, spaces, hyphens and underscores, with no space, hyphen or
    underscore at either end, cut to FOUND_KIND_MAX. Every name this gives is
    one Settings › Graph colours can save (#291). "" for none."""
    word = re.sub(r"[^\w -]+", "", typed).strip(" _-")
    return word[:FOUND_KIND_MAX].rstrip(" _-")


def wiki_kind(wiki: str, kind: str, parts: tuple, source_type: str = "source") -> str:
    if wiki == "Meetings":
        return kind if kind in WIKI_KINDS else "note"
    if kind in (source_type, "source") and (not parts or parts[0] == "sources"):
        return "source"
    if kind == "concept" or (parts and parts[0] == "concepts" and kind in ("", "concept")):
        return "concept"
    if kind == "entity" or (parts and parts[0] == "entities" and kind in ("", "entity")):
        return "entity"
    return kind if kind in ("meeting", "mail", "person") else "note"


def plural(word: str) -> str:
    """A kind as the legend says it: `domain` reads "Domains", `case study` "Case studies"."""
    w = KIND_SAID.get(word)
    if w:
        return w
    w = word[:-1] + "ies" if re.search(r"[^aeiou]y$", word) else word + "es" if re.search(r"(s|x|z|ch|sh)$", word) else word + "s"
    return w[:1].upper() + w[1:]


def page_kinds(found: Dict[str, Dict[str, int]]) -> List[Tuple[str, str, str]]:
    """The kinds found from pages (#250): each type no model kind takes that
    KIND_FROM_PAGES pages of one wiki share, by name, as KINDS lists them."""
    types = sorted({t for counts in found.values() for t, c in counts.items() if c >= KIND_FROM_PAGES})
    taken: Dict[int, str] = {}
    out = []
    for t in types:
        at = int(hashlib.sha1(t.encode("utf-8")).hexdigest(), 16) % len(PAGE_COLOURS)
        free = [(at + i) % len(PAGE_COLOURS) for i in range(len(PAGE_COLOURS)) if (at + i) % len(PAGE_COLOURS) not in taken]
        slot = free[0] if free else at            # more kinds than colours: two share one
        taken[slot] = t
        out.append((t, t, PAGE_COLOURS[slot]))
    return out


def short_label(title: str, limit: int = WIKI_LABEL) -> str:
    """A title cut at a word to about `limit` characters, with an ellipsis."""
    if len(title) <= limit:
        return title
    cut = title[:limit].rsplit(" ", 1)[0].rstrip(" ,;:-–—")
    return (cut or title[:limit]) + "…"


def graph(ws: Path, T: Dict[str, dict], link: "Links", now: dt.datetime, cmux: bool = False, actions: bool = False,
          desk: Optional[Dict[str, str]] = None, drive: bool = False, urgent: Optional[set] = None,
          model: Optional[dict] = None) -> dict:
    """Every note in the zones and the wikis, and the [[links]] between them.
    From a note it keeps its title, kind, place, party tags and, for a thread,
    how long since it moved; from its body only the targets of its links.
    Instructions (AGENTS.md and AGENTS.local.md) are not notes, and each zone's Todo.md has the
    Todo card, so neither is drawn. A parked thread, with the notes in
    its folder, and a project with no live thread left, with everything in it,
    are marked `s` and drawn only when the page is asked to show them.

    Every note is coloured by its kind, in every place, whether or not it
    sits inside an Obsidian vault (#292). A vault's ignore filters
    (.obsidian/app.json) leave notes out, as Obsidian's graph does: a filter
    for what to draw, not a colour. Every note in a project carries the
    folder an app opens it in (`f`), its thread's or else its project's,
    where an app can open one. A thread whose own next action is late, named by zone,
    project and thread in `urgent`, is marked `lt` and draws the one ring the
    graph has: age alone never marks a note. Every note carries its path from
    its place's folder, without `.md` (`m`), and `pr` maps each place to that
    folder from the workspace's, so Preview can name the note it reads (#206)."""
    # The notes and the links between them are the view model's (view.graph_records); this draws a node for each.
    model = model or view_model(ws, ("graph",))
    found_g = (model or {}).get("graph") or {"places": [], "notes": [], "edges": []}
    places = [(p["name"], ws / p["folder"]) for p in found_g["places"]]
    roots = dict(places)
    notes = [(n["place"], roots[n["place"]], ws / n["path"], n) for n in found_g["notes"]]
    names = short_names(T)
    held = {(r["zone"], r["project"], r["thread"]) for z in T.values() for r in z["parked"]}
    hubs_parked = {zone: set(data.get("held", ())) for zone, data in T.items()}
    awake = {(r["zone"], r["project"]) for z in T.values() for r in z["rows"]}
    asleep = {(zone, project) for zone, project, _ in held} - awake
    nodes = []
    kinds = [k for k, _, _ in KINDS]
    found: Dict[str, Dict[str, int]] = {}             # wiki -> type no model kind takes -> its pages (#250)
    typed_at: List[Tuple[int, str, str]] = []
    lib, source_type = workspace_lib(ws), "source"
    try:
        if lib is not None and callable(getattr(lib, "knowledge_schema", None)):
            source_type = lib.knowledge_schema(ws)[0]["source"]["type"]     # a wiki that names its sources otherwise
    except Exception:
        pass
    projects = [(place, path.parent.name) for place, root, path, _ in notes
                if root.parent.name == "Zones" and path.parent.parent == root and path.stem == path.parent.name]
    threads_said = {t.casefold() for z in T.values() for r in z["rows"] + z["parked"] for t in [r["thread"]]}
    for place, root, path, rec in notes:
        parts = path.relative_to(root).parts
        kind = rec["type"]
        kind = "mail" if kind in ("email", "mail") else kind
        in_zone = root.parent.name == "Zones"
        project = parts[0] if len(parts) > 1 and in_zone else ""
        wiki = root.parent.name if not in_zone else ""
        typed = kind
        if wiki:
            kind = wiki_kind(wiki, kind, parts, source_type)
        elif kind == "project" or (len(parts) == 2 and parts[1] == parts[0] + ".md"):
            kind = "project"
        elif kind not in ("project", "thread"):
            kind = "note"
        thread = parts[2] if kind == "thread" and len(parts) > 3 else ""
        state = rec["status"]
        moving = kind == "thread" and state != "done"
        updated = as_date(rec["updated"])
        days = (now.date() - updated).days if moving and updated else None
        party = list(rec["party"])
        folder_thread = parts[2] if in_zone and len(parts) > 3 and parts[1] == "Threads" else ""
        parked = (place, project) in asleep or (place, project, folder_thread) in held
        say = names.get((place, project, thread), "") if thread else ""
        project_said = project if project and project.casefold() not in threads_said \
            and sum(1 for _, p in projects if p.casefold() == project.casefold()) == 1 else ""
        if kind == "project" and project_said:
            say = project        # "open Acme Review": the threads skill resolves a project name too
        # Short keys keep the page small. The layout adds x, y, vx, vy, ax, ay, r,
        # i, adj, deg, lp and tw to each node in the browser, so none of those is used here.
        # tw holds a name's widths; it was lw, which a note in a project carries for what an app
        # resumes, so such a note was never named once zoomed in (#252).
        title = rec["title"] or path.stem
        hub = kind in HUBS.get(wiki, HUBS["*"]) if wiki else kind in HUBS[""]
        typed = found_kind(typed) if wiki and kind == "note" else ""
        if typed and typed not in kinds:
            seen = found.setdefault(wiki, {})
            seen[typed] = seen.get(typed, 0) + 1
            typed_at.append((len(nodes), wiki, typed))      # a kind of its own once enough pages share it (#250)
        nodes.append({"n": short_label(title) if wiki or kind == "note" else title, "k": kinds.index(kind), "z": place, "p": project,
                      "t": party, "d": days, "s": 1 if parked else 0,
                      "c": 1 if hub else 0, "h": 1 if kind == "project" else 0,
                      "w": say, "u": link(path), "m": path.relative_to(root).as_posix()[:-3]})
        if link.place(path):
            nodes[-1]["pl"] = link.place(path)       # a hub or a thread's note: a double-click opens it as its row (#318)
        if moving and urgent and (place, project, folder_thread) in urgent:
            nodes[-1]["lt"] = 1                  # its next action is late
        if (wiki or kind == "note") and nodes[-1]["n"] != title:
            nodes[-1]["N"] = title                   # the whole title, for the card and the tooltip
        if in_zone and project:
            home = root / project / "Threads" / folder_thread if folder_thread else root / project
            if cmux:
                nodes[-1]["f"] = str(home)          # where the apps a card offers open it
                if not say:                          # what they resume there
                    lw = names.get((place, project, folder_thread), "") if folder_thread else project_said
                    if lw:
                        nodes[-1]["lw"] = lw
            if drive:
                nodes[-1]["dk"] = [place, project, folder_thread]     # what the desk opens and closes
            live = session_in(desk, home) if kind in ("project", "thread") else None
            if live:
                nodes[-1]["live"] = live
        if kind == "project" and in_zone and project:
            nodes[-1]["hp"] = 1 if project in hubs_parked.get(place, ()) else 0
            if actions:
                nodes[-1]["pp"] = [place, project]                          # Park and Wake for all of it
        if kind == "thread" and in_zone and project in hubs_parked.get(place, ()):
            nodes[-1]["held"] = 1                                           # woken with its project
        elif actions and kind == "thread" and in_zone and folder_thread:
            nodes[-1]["pa"] = [place, path.relative_to(root).as_posix()]   # what Park and Wake act on
        if actions and kind == "thread" and in_zone and folder_thread and path.name == folder_thread + ".md":
            nodes[-1]["oc"] = [place, path.relative_to(root).as_posix()]   # what Open in Claude continues (#180)
    every = KINDS + page_kinds(found)
    keys = [k for k, _, _ in every]
    for i, wiki, typed in typed_at:
        if found[wiki][typed] >= KIND_FROM_PAGES:
            nodes[i]["k"] = keys.index(typed)
    edges = {tuple(e) for e in found_g["edges"]}
    # A note in a project that no link joins gets one faint line to its thread's note, else its project's, so a zone's graph has no note adrift (0.91.0, E4).
    linked = {i for e in edges for i in e}
    homes: Dict[tuple, int] = {}
    for i, (place, root, path, _) in enumerate(notes):
        parts = path.relative_to(root).parts
        if root.parent.name == "Zones" and len(parts) > 1 and path.stem == parts[0] and len(parts) == 2:
            homes[(place, parts[0], "")] = i
        elif root.parent.name == "Zones" and len(parts) > 3 and parts[1] == "Threads" and path.stem == parts[2] and len(parts) == 4:
            homes[(place, parts[0], parts[2])] = i
    faint = set()
    for i, (place, root, path, _) in enumerate(notes):
        parts = path.relative_to(root).parts
        if i in linked or root.parent.name != "Zones" or len(parts) < 2 or nodes[i]["k"] != kinds.index("note"):
            continue
        home = homes.get((place, parts[0], parts[2])) if len(parts) > 3 and parts[1] == "Threads" else None
        if home is None:
            home = homes.get((place, parts[0], ""))
        if home is not None and home != i:
            faint.add((min(i, home), max(i, home)))
    used = sorted({n["k"] for n in nodes})        # each kind the legend offers as a filter (#250)
    # In a wiki's core view the hubs are joined when one page links both: two
    # people in the same meeting, a person and the entity met in it (#320),
    # two concepts cited by the same source. The third number is how many
    # pages do. A page that joins is one that records something that
    # happened (RECORDS); a catalogue page joins nothing.
    wikis = {place for place, root, _, _ in notes if root.parent.name != "Zones"}
    opens = {place: {keys.index(k) for k in OPENS[place] if k in keys} for place in wikis if place in OPENS}
    records = {place: {keys.index(k) for k in RECORDS.get(place, RECORDS["*"]) if k in keys} for place in wikis}
    neighbours: Dict[int, set] = {}
    for a, b in edges:
        neighbours.setdefault(a, set()).add(b)
        neighbours.setdefault(b, set()).add(a)
    co: Dict[Tuple[int, int], int] = {}
    for i, n in enumerate(nodes):
        if n["z"] not in wikis or n["k"] not in records[n["z"]]:
            continue
        hubs = sorted(j for j in neighbours.get(i, ()) if j != i and nodes[j]["c"] and nodes[j]["z"] == n["z"])
        for x in range(len(hubs)):
            for y in range(x + 1, len(hubs)):
                co[(hubs[x], hubs[y])] = co.get((hubs[x], hubs[y]), 0) + 1
    counts: Dict[str, int] = {}
    for n in nodes:
        counts[n["z"]] = counts.get(n["z"], 0) + 1
    return {"nodes": nodes, "edges": sorted(edges), "colors": [c for _, _, c in every],
            "kinds": [[i, every[i][1]] for i in used], "keys": keys, "known": len(KINDS),
            "mode": "all" if len(nodes) <= 150 else "core",
            "modes": {z: "all" if c <= 150 else "core" for z, c in counts.items()},
            "pr": {place: root.relative_to(ws).as_posix() for place, root in places},
            "ce": [[a, b, w] for (a, b), w in sorted(co.items())],
            "fe": [list(e) for e in sorted(faint)],
            "op": {place: sorted(ks) for place, ks in opens.items()}}


_SAID: set = set()


def say_once(reader: str, error: Exception) -> None:
    """One line on stderr, once per build per reader, when a core reader cannot be used for a reason other than a missing file:
    a fixed sentence and the error's class, never a path or the error's own words. The page is unchanged."""
    if reader not in _SAID:
        _SAID.add(reader)
        print("status: the %s reader of the core could not be used (%s); its cards are empty." % (reader, type(error).__name__), file=sys.stderr)


def jobs_reader():
    """view_jobs.py, the core's reader of the jobs folder and the launchd agents (#650), through view.py; None while the
    workspace has no copy of it (a half-finished update: the page then says it needs updating, and these cards are empty)."""
    try:
        return view_reader(None, "jobs_reader").jobs_reader()
    except FileNotFoundError:
        return None                          # not there yet: the page says it needs updating
    except Exception as e:
        say_once("jobs", e)
        return None


def status_reader():
    """view_status.py, the core's one rule for which job is late or failed and for the Status warning (#650), through view.py;
    None while the workspace has no copy of it (a half-finished update: the jobs card is then empty)."""
    try:
        return view_reader(None, "status_reader").status_reader()
    except FileNotFoundError:
        return None
    except Exception as e:
        say_once("status", e)
        return None


def app_reader():
    """view_app.py, the core's reader of the files the App keeps under System/ and of the check's kept result (#650), through
    view.py; None while the workspace has no copy of it (a half-finished update: the page then says it needs updating)."""
    try:
        return view_reader(None, "app_reader").app_reader()
    except FileNotFoundError:
        return None                          # not there yet: the page says it needs updating
    except Exception as e:
        say_once("app", e)
        return None


def launch_agents() -> Path:
    return Path.home() / "Library" / "LaunchAgents"


# The label prefixes of the plists Garrick ships: `garrick.`, which every one
# has carried, and `gr-`, the prefix of the jobs' own names since #275.
GARRICK_LABELS = ("garrick.", "gr-")
GARRICK_PREFIX = "gr-"


def garrick_job(label: Optional[str], name: Optional[str] = None) -> bool:
    """Whether a job is one of those Garrick ships, rather than one the user
    added: its launchd label starts with one of GARRICK_LABELS. A job with no
    plist has no label, and is Garrick's only when its name has Garrick's
    prefix, as a renamed job's does before its new plist is loaded."""
    if label:
        return str(label).startswith(GARRICK_LABELS)
    return bool(name) and str(name).startswith(GARRICK_PREFIX)


def superseded(folder: Path, sched: Dict[str, dict]) -> Tuple[Dict[str, List[Tuple[str, float]]], set]:
    """Garrick's jobs that run under a new name now (#275): new name -> [(old name, cutoff)], the old names whose runs from
    before `cutoff` (epoch seconds) are read under the new one, and the old names no longer shown as a row of their own.
    The core reads the jobs folder (view_jobs.superseded, #650), and says what it decides there; with no core reader, none."""
    mod = jobs_reader()
    return mod.superseded(folder, sched) if mod is not None else ({}, set())


def launchd_jobs(folder: Optional[Path] = None) -> Dict[str, dict]:
    """Job name -> what its launchd plist says: the schedule in words, how
    long before a missing run is late, whether it calls the assistant
    (--agent), the environment it runs with, its label, and the line its
    GARRICK_ABOUT gives, empty when it gives none. Only plists that run job.py;
    anything else in the folder, or a plist that does not read, is passed
    over. Elsewhere than macOS there are none, and schedules are unknown.
    The core reads the plists (view_jobs.agents, #650); what the schedule says in words and how long
    before a run is late are this page's."""
    mod = status_reader()
    if mod is None or jobs_reader() is None:
        return {}
    return {name: dict(e, plist=Path(e["plist"])) for name, e in mod.launchd(folder or launch_agents()).items()}


def history(folder: Path, name: str, now: dt.datetime,
            earlier: Tuple[Tuple[str, float], ...] = ()) -> List[Tuple[dt.datetime, int, bool]]:
    """(when, exit, quiet) for each run the job's logs record in the last DAYS
    days, and those the logs of the names it ran under before record from
    before each one's cutoff (superseded()). The core reads the logs (view_jobs.runs)."""
    mod = jobs_reader()
    if mod is None:
        return []
    since = (now - dt.timedelta(days=DAYS)).isoformat()
    return [(dt.datetime.strptime(w, "%Y-%m-%d %H:%M:%S"), c, q) for w, c, q in mod.runs(folder, name, since, earlier)]


def pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except (PermissionError, OSError):
        return True                           # there, but another user's
    return True


def lock_held(lock: Path, now: dt.datetime) -> bool:
    """Whether a run holds the job's lock now. With the jobs extra loaded,
    job.py's own rule decides: a run whose job.py lives holds its lock
    whatever the time on it says, since that time runs on while a Mac
    sleeps. Without it, the record in `until`, "<until> <pid> [<started>]",
    holds until that time while its process lives, and a lock without a
    record counts for three hours. The core reads the lock (view_jobs.lock)."""
    mod = jobs_reader()
    seen = mod.lock(lock) if mod is not None else {"dir": False}
    if not seen["dir"]:
        return False
    job = sys.modules.get("job")
    if job is not None and hasattr(job, "holder"):
        try:
            return bool(job.holder(lock, 3 * 3600)[0])
        except Exception:
            pass
    try:
        if seen["until"] is None:
            raise OSError
        words = seen["until"].split()
        if now.timestamp() >= float(words[0]):
            return False
        return pid_alive(int(words[1])) if len(words) > 1 and words[1].isdigit() else True
    except (OSError, ValueError, IndexError):
        return seen["mtime"] is not None and now.timestamp() - seen["mtime"] < 3 * 3600


def job_say(state: str, status: str, code: int) -> Tuple[str, str]:
    """What a job's status cell says beside its pill, and its tooltip (#565). The pill already says
    Fine, so a fine job says nothing: a quiet exit and a run that called no assistant go to the
    tooltip. A failure says its reason once; a reason that only restates the code is `exit N`."""
    if state == "good":
        if status == "ok":
            return "", ""
        if status.startswith("ok, exit "):
            return "", "Exit %d counts as fine for this job." % code
        if status == "ok, called no assistant":
            return "", "It called no assistant: there was nothing to do."
    prefix = "exit %d: " % code
    if state == "critical" and status.startswith(prefix):
        reason = status[len(prefix):]
        if reason in ("it exited with code %d" % code, "failed"):
            return "exit %d" % code, ""
        return reason, "Exit %d" % code
    return status, ""


def jobs(folder: Path, now: dt.datetime, sched: Optional[Dict[str, dict]] = None) -> List[dict]:
    """One row per heartbeat in the jobs folder. A run whose exit job.py
    calls fine (the heartbeat's `ok` or `quiet`), or whose code the plist
    lists in GARRICK_QUIET_EXITS, is fine; a failure is said in the
    heartbeat's own `reason` when it has one. An idle job (the heartbeat's
    `idle`; from an older job.py, `idle_days` past the plist's
    GARRICK_IDLE_DAYS, 7) is a warning. A job whose lock is held is running now.
    A job whose plist runs job.py but which has no heartbeat yet, never run or
    not since its plist was added, gets a row too: neutral, "not run yet",
    with the schedule its plist gives. A heartbeat with no plist is a job a
    hook or a session starts: "started by a session", and the user's. Each
    row carries its plist's label, GARRICK_ABOUT and --agent, and whether it
    is Garrick's (garrick_job). A job of Garrick's that ran under an older
    name is one row under its new name, with the older runs in its strip
    (superseded())."""
    sched = launchd_jobs() if sched is None else sched
    mod = status_reader()
    if mod is None or jobs_reader() is None:
        return []                              # not there yet: the page says it needs updating
    out = []
    for r in mod.judged(folder, now, {n: dict(e, plist=str(e["plist"])) for n, e in sched.items()}, lambda lock, at: lock_held(lock, at)):
        name, hb, when, olds, state, status = r["name"], r["hb"], r["when"], r["olds"], r["state"], r["status"]
        if not r["heartbeat"]:
            plist = sched[name]
            out.append({"name": name, "when": None, "seconds": None, "state": state, "status": status,
                        "say": status, "tip": "",
                        "title": job_title(name, {}, plist.get("env", {})), "code": None, "since": None, "reason": "",
                        "schedule": plist["schedule"], "runs": history(folder, name, now, olds),
                        "log": job_log(folder, name, olds),
                        "quiet": r["quiet"], "running": r["running"],
                        "idle": False, "steps": r["steps"], **plist_facts(plist, name)})
            continue
        code, env = r["code"], sched[name].get("env", {}) if name in sched else {}
        say, tip = job_say(state, status, code)
        out.append({"name": name, "when": when, "seconds": hb.get("seconds"), "state": state, "status": status,
                    "say": say, "tip": tip,
                    "title": job_title(name, hb, env), "code": code, "since": failing_since(hb, when),
                    "reason": hb["reason"] if isinstance(hb.get("title"), str) and isinstance(hb.get("reason"), str) else "",
                    "schedule": r["words"], "runs": history(folder, name, now, olds), "log": job_log(folder, name, olds),
                    "quiet": r["quiet"], "running": r["running"],
                    "idle": state == "warning" and status.startswith("idle"), "steps": r["steps"],
                    **plist_facts(sched.get(name), name)})
    return sorted(out, key=lambda j: j["name"].casefold())


def job_title(name: str, hb: dict, env: Optional[dict] = None) -> str:
    """A job's plain name for the Overview (#559): the `title` job.py wrote into the heartbeat, else the plist's
    GARRICK_JOB_TITLE, else the name without its `gr-` prefix, hyphens as spaces, first letter capitalised."""
    for given in ((hb or {}).get("title"), (env or {}).get("GARRICK_JOB_TITLE")):
        if isinstance(given, str) and given.strip():
            return given.strip()[:60]
    base = name[3:] if name.startswith("gr-") and len(name) > 3 else name
    base = re.sub(r"[-_]+", " ", base).strip()
    return base[:1].upper() + base[1:] if base else name


def failing_since(hb: dict, when: Optional[dt.datetime]) -> Optional[dt.date]:
    """The day a job began to fail, from its heartbeat's `failing_since`, else the day its last run finished."""
    try:
        return dt.datetime.strptime(str(hb.get("failing_since"))[:19].replace("T", " "), "%Y-%m-%d %H:%M:%S").date()
    except ValueError:
        return when.date() if when else None


def step_reason(steps: Optional[List[dict]]) -> str:
    """The first step that failed, as job.py words it: "Recall timed out", "Effort failed"; "" when none did."""
    for x in steps or []:
        if isinstance(x.get("exit"), int) and x["exit"] != 0:
            name = re.sub(r"[-_]+", " ", str(x.get("step"))).strip()
            return "%s %s" % ((name[:1].upper() + name[1:])[:40], "timed out" if x["exit"] == 124 else "failed")
    return ""


def job_log(folder: Path, name: str, earlier: Tuple[Tuple[str, float], ...] = ()) -> Path:
    """The job's log; before a renamed job's first run under its new name,
    the log it left under the newest of its old ones (view_jobs.log_name)."""
    mod = jobs_reader()
    return folder / (mod.log_name(folder, name, earlier) if mod is not None else name + ".log")


def plist_facts(plist: Optional[dict], name: Optional[str] = None) -> dict:
    """What a job's row takes from its plist: the label, the line it gives in
    GARRICK_ABOUT, whether it calls the assistant (None with no plist), and
    whether it is Garrick's."""
    plist = plist or {}
    label = plist.get("label")
    return {"label": label, "about": plist.get("about", ""), "agent": plist.get("agent"),
            "garrick": garrick_job(label, name)}


CAP_VARS = (("calls_day", "GARRICK_CAP_CALLS_DAY"), ("calls_hour", "GARRICK_CAP_CALLS_HOUR"), ("cost_day", "GARRICK_CAP_COST_DAY"))


def caps_in_use(agent, sched: Dict[str, dict]) -> Tuple[Dict[str, float], str]:
    """The caps the assistant's calls run under, and where the page read them.
    agent.py takes its caps from the environment of the job that calls it, so
    a scheduled job's caps are the ones in its launchd plist, and a cap the
    plist leaves out is agent.py's default. Where jobs set different caps the
    lowest is shown: it is the first to stop a call. With no plist for a job
    that calls the assistant, the caps are this environment's."""
    defaults = dict(getattr(agent, "DEFAULT_CAPS", None) or {"calls_day": 48, "calls_hour": 12, "cost_day": 20.0})

    def read(env) -> Dict[str, float]:
        out = {}
        for key, var in CAP_VARS:
            try:
                out[key] = float(env.get(var, defaults[key]))
            except (TypeError, ValueError):
                out[key] = float(defaults[key])
        return out
    calling = sorted(name for name, j in sched.items() if j.get("agent"))
    if calling:
        each = [read(sched[name]["env"]) for name in calling]
        caps = {key: min([c[key] for c in each if c[key]] or [0.0]) for key, _ in CAP_VARS}
        if len(calling) == 1:
            return caps, "Caps from the launchd plist of %s." % calling[0]
        return caps, "Caps from the launchd plists of %s; where they differ, the lowest." % (
            ", ".join(calling[:-1]) + " and " + calling[-1])
    if any(var in os.environ for _, var in CAP_VARS):
        return agent.caps(), "Caps from the GARRICK_CAP_* settings the page was built with; a scheduled job may run under others."
    return agent.caps(), "Caps are agent.py's defaults; a job that sets GARRICK_CAP_* runs under its own."


def call_budget(agent, sched: Dict[str, dict]) -> float:
    """What one Claude call may spend before it is stopped: GARRICK_MAX_CALL_USD
    in the plists of the jobs that call the assistant, the lowest where they
    differ, or agent.py's default. 0 means no budget."""
    default = float(getattr(agent, "DEFAULT_MAX_CALL_USD", 5.0))
    calling = [j for j in sched.values() if j.get("agent")]
    envs = [j.get("env") or {} for j in calling] or [os.environ]
    found = []
    for env in envs:
        try:
            found.append(float(env.get("GARRICK_MAX_CALL_USD", default)))
        except (TypeError, ValueError):
            found.append(default)
    return min([b for b in found if b > 0] or [0.0])


def deny_list(agent) -> Optional[set]:
    """The tools a headless call may never use: the deny list in the jobs
    extra's headless-settings.json, beside agent.py. None when it is missing,
    does not read or has lost one of the entries every profile must hold
    (agent.py's own test), which agent.py refuses to run without."""
    profile = getattr(agent, "PROFILE", None)
    problem = getattr(agent, "profile_problem", None)
    try:
        if problem is not None and problem(Path(profile)):
            return None
    except Exception:
        return None
    try:
        data = json.loads(Path(profile).read_text(encoding="utf-8"))
        deny = data["permissions"]["deny"]
    except (TypeError, OSError, ValueError, KeyError):
        return None
    return {str(t) for t in deny} if isinstance(deny, list) else None


def denied_by_list(tool: str, deny: Optional[set]) -> bool:
    """A refused tool the deny list names: by its name, or by its server for
    a connector's tool (`mcp__server` covers `mcp__server__tool`). A tool
    refused only because no allow rule named it is not on the list."""
    if not deny:
        return False
    return tool in deny or any("(" not in d and tool.startswith(d + "__") for d in deny)


def ledger(agent, folder: Path, now: dt.datetime, sched: Optional[Dict[str, dict]] = None) -> Optional[dict]:
    path = folder / "ledger.jsonl"
    if agent is None or not path.is_file():
        return None
    entries = agent.read_ledger(path, now.timestamp(), DAYS * 24)
    sched = launchd_jobs() if sched is None else sched
    caps, caps_from = caps_in_use(agent, sched)
    calls = [e for e in entries if not e.get("refused")]
    # Ask's calls count against Ask's own caps (#282), so the jobs' meters
    # count the jobs' calls alone. An agent.py from before that has one
    # budget for every call, and the meters count them all, as it does.
    ask = getattr(agent, "ASK", None) if hasattr(agent, "cap_reached") else None
    jobs = [e for e in calls if ask is None or e.get("job") != ask]
    day = [e for e in jobs if now.timestamp() - e["ts"] < 86400]
    hour = [e for e in jobs if now.timestamp() - e["ts"] < 3600]
    earlier, _ = superseded(folder, sched)
    was = {old: (new, cut) for new, olds in earlier.items() for old, cut in olds}   # a renamed job's calls from before its cutoff

    def whose(e: dict) -> str:
        name = e.get("job", "?")
        new, cut = was.get(name, (None, 0))
        return new if new and e["ts"] < cut else name
    by = {}
    for e in entries:
        j = by.setdefault(whose(e), {"calls": 0, "cost": 0.0, "failed": 0, "refused": 0, "denied": set(), "denied_n": {}, "turns": [],
                                              "unknown": 0, "estimated": 0})
        if e.get("refused"):
            j["refused"] += 1
            continue
        j["calls"] += 1
        j["cost"] += float(e.get("cost_usd") or 0)
        j["unknown"] += 1 if e.get("cost_usd") is None else 0      # no cost recorded: not $0.00 (#566)
        j["estimated"] += 1 if e.get("estimated") and e.get("cost_usd") is not None else 0
        # A request ended with Ask's Stop is billed with exit 1, but it did not fail (#294).
        j["failed"] += 1 if e.get("exit") and e.get("subtype") != "stopped" else 0
        j["denied"] |= set(e.get("denied") or [])
        for t in set(e.get("denied") or []):           # in how many of the job's calls each tool was refused (#568)
            j["denied_n"][t] = j["denied_n"].get(t, 0) + 1
        if isinstance(e.get("turns"), (int, float)):
            j["turns"].append(e["turns"])
    per_day: Dict[dt.date, list] = {}
    for e in calls:
        d = dt.datetime.fromtimestamp(e["ts"]).date()
        c = per_day.setdefault(d, [0, 0.0])
        c[0] += 1
        c[1] += float(e.get("cost_usd") or 0)
    days = [(now.date() - dt.timedelta(days=i)) for i in range(DAYS - 1, -1, -1)]
    return {"caps": caps, "caps_from": caps_from, "day": len(day), "hour": len(hour),
            "cost_day": sum(float(e.get("cost_usd") or 0) for e in day),
            "by": by, "refused_today": [e for e in entries if e.get("refused") and now.timestamp() - e["ts"] < 86400],
            "per_day": [(d,) + tuple(per_day.get(d, (0, 0.0))) for d in days],
            "began": dt.datetime.fromtimestamp(entries[0]["ts"]) if entries else None,
            "over_budget": [e for e in calls if now.timestamp() - e["ts"] < 86400 and e.get("subtype") == "error_max_budget_usd"],
            "budget": call_budget(agent, sched), "deny": deny_list(agent), "ask_job": ask,
            "ask": ask_calls(agent, calls, now) if ask and any(e.get("job") == ask for e in entries) else None}


# Which of Ask's own caps refused a call, from the reason agent.py wrote for
# it, in the words the box uses (ask.capped()): the first that the reason
# holds. A cap set below zero is named by its variable.
ASK_CAP_WORDS = (("in the last hour", "requests an hour"), ("_ASK_HOUR", "requests an hour"),
                 ("spent in", "spending a day"), ("_ASK_COST_DAY", "spending a day"),
                 ("in the last 24 hours", "requests a day"), ("_ASK_DAY", "requests a day"))


def ask_cap(reason) -> str:
    """Which of Ask's caps refused a call, said as the box says it, or ""."""
    return next((said for key, said in ASK_CAP_WORDS if key in str(reason)), "")


def ask_cap_stopped(cap: str, n: int) -> str:
    """The Needs attention line for Ask's calls a cap of its own refused: which
    cap, never "the spending cap" when it was the requests an hour (#294)."""
    times = "" if n == 1 else " %d times in 24 hours" % n
    return "Ask's limit on %s stopped it%s" % (cap, times) if cap else "One of Ask's limits stopped it%s" % times


def ask_calls(agent, calls: List[dict], now: dt.datetime) -> dict:
    """The ask box's calls against its own caps (#282), shown once the
    ledger holds a line of Ask's. Ask runs in the Garrick App's environment,
    not a launchd plist's, so its caps are the GARRICK_CAP_ASK_* this page
    was built with, or agent.py's defaults."""
    mine = [e for e in calls if e.get("job") == agent.ASK]
    day = [e for e in mine if now.timestamp() - e["ts"] < 86400]
    hour = [e for e in mine if now.timestamp() - e["ts"] < 3600]
    named = any(var in os.environ for var in agent.CAP_VARS[agent.ASK].values())
    return {"caps": agent.caps(agent.ASK), "day": len(day), "hour": len(hour),
            "cost_day": sum(float(e.get("cost_usd") or 0) for e in day),
            "caps_from": "Ask's own caps, from the GARRICK_CAP_ASK_* settings the page was built with; the app may run under others."
                         if named else "Ask's own caps, agent.py's defaults; GARRICK_CAP_ASK_* in the app's environment changes them."}


def age(t: dt.datetime, now: dt.datetime) -> str:
    s = (now - t).total_seconds()
    if s < 3600:
        return "%d min ago" % max(1, s // 60)
    if s < 86400 * 2:
        return "%d h ago" % round(s / 3600)
    return "%d days ago" % round(s / 86400)


# ---- what this machine has. Obsidian and cmux are both optional, so every
# build asks, and the page offers only what will work on it.
MAC_APPS = (Path("/Applications"), Path.home() / "Applications")


def mac_app(name: str, apps: Optional[List[Path]] = None) -> Optional[Path]:
    for folder in (MAC_APPS if apps is None else apps):
        app = Path(folder) / (name + ".app")
        if app.is_dir():
            return app
    return None


# The apps a project or thread can be opened in, in the order the page offers
# them: key, label, bundle id, the names its .app may carry. The page offers
# the ones installed here, Settings chooses among those, and only Garrick's
# Status.app can open them. Claude and
# Codex have one row each (#682): a new session in the app's own window, in the
# work's folder, with "open <name>" typed in and not sent (#652). It needs no
# command-line tool, only an app that takes its URL scheme.
LAUNCHERS = (("finder", "Finder", "com.apple.finder", ()),
             ("cmux", "cmux", "com.cmuxterm.app", ("cmux",)),
             ("codex", "Codex", "com.openai.codex", ("Codex", "ChatGPT")),
             ("claude", "Claude", "com.anthropic.claudefordesktop", ("Claude",)))


# The two that open a new session through the app's URL scheme (#652), and the scheme each app must register.
NEW_SESSION = {"claude": ("claude", "Claude"), "codex": ("codex", "Codex")}


def url_schemes(app: Path) -> Tuple[str, ...]:
    """The URL schemes an app's Info.plist registers (CFBundleURLTypes), lower case; none when it does not read.
    The build never opens the app to ask: a version that does not register the scheme cannot open a session."""
    try:
        with (app / "Contents" / "Info.plist").open("rb") as f:
            types = plistlib.load(f).get("CFBundleURLTypes")
    except (OSError, ValueError, plistlib.InvalidFileException):
        return ()
    out: List[str] = []
    for t in types if isinstance(types, list) else []:
        for scheme in (t.get("CFBundleURLSchemes") if isinstance(t, dict) else None) or []:
            if isinstance(scheme, str):
                out.append(scheme.lower())
    return tuple(out)


def bundle_id(app: Path) -> Optional[str]:
    try:
        with (app / "Contents" / "Info.plist").open("rb") as f:
            return plistlib.load(f).get("CFBundleIdentifier")
    except (OSError, ValueError, plistlib.InvalidFileException):
        return None


# A launcher that cannot work is disabled with its reason on it, rather than
# offered and refused after the click.
NOT_ON_A_MAC = "Opening an app is a Mac's own; this page was built elsewhere"
NOT_INSTALLED = "Not installed on this computer"
NO_NEW_SESSION = "Installed, but this version cannot open a new session: update the %s app"


def launcher_state(apps: Optional[List[Path]] = None) -> Dict[str, Optional[str]]:
    """Every launcher of LAUNCHERS, to None where it will work on this Mac or
    to why it will not. An app is known by its bundle id, so the ChatGPT app is
    not taken for Codex; one with no readable Info.plist is taken at its name.
    Settings puts the reason on the row it greys out, and the page offers only
    the ones with none."""
    if sys.platform != "darwin":
        return {key: NOT_ON_A_MAC for key, _, _, _ in LAUNCHERS}
    state: Dict[str, Optional[str]] = {}
    for key, _, bundle, names in LAUNCHERS:
        if key == "finder":
            state[key] = None                   # every Mac has it
            continue
        app = next((a for a in (mac_app(name, apps) for name in names)
                    if a is not None and bundle_id(a) in (bundle, None)), None)
        if app is None:
            state[key] = NOT_INSTALLED
        elif key in NEW_SESSION and NEW_SESSION[key][0] not in url_schemes(app):
            state[key] = NO_NEW_SESSION % NEW_SESSION[key][1]
        else:
            state[key] = None
    return state


def launchers_installed(apps: Optional[List[Path]] = None) -> Tuple[str, ...]:
    """Which of LAUNCHERS will work on this Mac: the ones launcher_state()
    found nothing wrong with, in the order the page offers them."""
    state = launcher_state(apps)
    return tuple(key for key, _, _, _ in LAUNCHERS if state[key] is None)


class Links:
    """Every link the page makes to a file or a folder (#318): a file:// URL
    to the path as it stands in the workspace, never resolved, so a link that
    is itself a symlink stays one and Garrick.app refuses it, as it refuses a
    cited record that is. Nothing here asks Obsidian, or any other app, where
    a note should open: Garrick.app opens a hub or a thread's note as its row
    does and anything else in the app macOS opens it in, and a link to a web page is the app's to open."""

    def __init__(self, ws: Path):
        self.ws = ws

    def __call__(self, path: Path) -> str:
        return Path(os.path.abspath(str(path))).as_uri()

    def place(self, path: Path) -> Optional[str]:
        """The folder of the project or thread whose note `path` is: a hub,
        `Zones/<zone>/<project>/<project>.md` or `System/<project>/<project>.md`,
        or a thread's note, `.../Threads/<thread>/<thread>.md`. None for any
        other file, which opens as itself."""
        p = Path(os.path.abspath(str(path)))
        try:
            parts = p.relative_to(Path(os.path.abspath(str(self.ws)))).parts
        except ValueError:
            return None
        if p.suffix != ".md" or len(parts) < 3 or p.stem != p.parent.name:
            return None
        hub = (parts[0] == "Zones" and len(parts) == 4) or (parts[0] == "System" and len(parts) == 3)
        thread = len(parts) >= 5 and parts[-3] == "Threads" and parts[0] in ("Zones", "System")
        return str(p.parent) if hub or thread else None

    def attrs(self, path: Path) -> str:
        """An <a>'s href to `path`, and where it is a hub or a thread's note,
        its place, `data-place`: the page hands such a link to the host, which
        opens it as the row of that project or thread opens (#318)."""
        place = self.place(path)
        return 'href="%s"%s' % (E(self(path)), ' data-place="%s"' % E(place) if place else "")


def short_names(T: Dict[str, dict]) -> Dict[Tuple[str, str, str], str]:
    """The name to say for each thread, as the threads skill says it: the
    thread alone when no other thread has that name, else "project, thread",
    and the zone first as well, "zone, project, thread", when two projects
    of that name, in two zones, both have the thread. Keyed by zone, project
    and thread."""
    every = [(r["zone"], r["project"], r["thread"]) for z in T.values() for r in z["rows"] + z["parked"]]
    threads_n: Dict[str, int] = {}
    pairs_n: Dict[Tuple[str, str], int] = {}
    for _, p, t in every:
        threads_n[t.lower()] = threads_n.get(t.lower(), 0) + 1
        pairs_n[(p.lower(), t.lower())] = pairs_n.get((p.lower(), t.lower()), 0) + 1
    out = {(z, p, t): (t if threads_n[t.lower()] == 1 else "%s, %s" % (p, t) if pairs_n[(p.lower(), t.lower())] == 1
                       else "%s, %s, %s" % (z, p, t)) for z, p, t in every}
    # A hub that keeps its own resume point beside its threads is a row of Your work only: it says the project's
    # name, and it takes no part in how the threads are named.
    for z, data in T.items():
        for r in data.get("hubs", []):
            out.setdefault((r["zone"], r["project"], r["thread"]), r["project"])
    return out


def find_items(T: Dict[str, dict], link: "Links", folders: bool, today: dt.date) -> List[dict]:
    """What the Threads card's search box looks through (#140): every project
    and thread in every zone, live, parked and finished, by its name, its
    project's and its zone's, and the `spoken:` forms of the first two. Names
    only, never a note's body. A finished thread, or a project with no row of its
    own, carries its card as `c`: the note to open, and nothing that changes it.
    The read helper's Find (its `manage` names) and the page's search box both read it."""
    items = []
    for zone, data in T.items():
        P = data.get("projects", {})
        on_card = {r["project"] for r in data["rows"] + data["parked"]}
        for project, p in sorted(P.items(), key=lambda kv: kv[0].casefold()):
            if p["own"]:                        # its own single thread: listed once, as the thread
                continue
            it = {"k": "p", "z": zone, "n": project, "s": p["status"]}
            if p["spoken"]:
                it["sp"] = p["spoken"]
            if project not in on_card and p["hub"]:
                c = {"n": project, "kl": "project", "z": zone, "p": "", "t": p["party"], "d": None, "h": 1,
                     "s": 1 if p["status"] == "parked" else 0, "u": link(p["hub"])}
                if p["status"] == "done":
                    c["fin"] = 1
                if folders:
                    c["f"] = str(p["hub"].parent)
                it["c"] = c
            items.append(it)
        for state, rs in (("live", data["rows"]), ("parked", data["parked"]), ("done", data.get("finished", []))):
            for r in rs:
                it = {"k": "t", "z": zone, "p": r["project"], "n": r["thread"], "s": state}
                if r.get("spoken"):
                    it["sp"] = r["spoken"]
                spoken = P.get(r["project"], {}).get("spoken")
                if spoken and r["note"] != r["hub"]:
                    it["psp"] = spoken
                if state == "done":
                    c = {"n": r["thread"], "kl": "thread", "z": zone, "p": r["project"], "t": r["party"],
                         "d": (today - r["updated"]).days if r["updated"] else None, "s": 0, "fin": 1, "h": 0, "u": link(r["note"])}
                    if folders:
                        c["f"] = str(r["note"].parent)
                    it["c"] = c
                items.append(it)
    return items


def manage_data(T: Dict[str, dict], ctx: dict, acting: bool) -> dict:
    """For the New project and New thread dialogs: each zone's projects and
    the parties a project there can be for; and whether the app acts, or the
    page only copies the phrase to say."""
    zones = {}
    for zone, data in T.items():
        P = data.get("projects", {})
        projects = sorted({r["project"] for r in data["rows"] + data["parked"] if r.get("hub")}
                          | {n for n, v in P.items() if v.get("heading") and v.get("hub") and v["status"] != "done"}, key=str.casefold)
        headings = sorted((n for n in projects if P.get(n, {}).get("heading")), key=str.casefold)
        parties = sorted([[tag, p.get("party") or tag] for tag, p in ctx.get("parties", {}).items()
                          if (p.get("zone") or "").strip().lower() in ("", zone.lower())], key=lambda x: x[1].casefold())
        zones[zone] = {"projects": projects, "parties": parties, "headings": headings}
        # `folder`: the zone's folder, where a request the layout dialog hands to the assistant starts (#604). Only a
        # page that acts carries it, and only for a zone with a layout offer: a project with a hub that is not a
        # heading offers its change to one (layout_offers()). No other page data holds a zone's absolute folder.
        if acting and data.get("folder") and any(v.get("hub") and not v.get("heading") for v in P.values()):
            zones[zone]["folder"] = str(data["folder"])
    return {"zones": zones, "acting": acting}


def plain_text(s: str) -> str:
    """A line of Markdown as a reader hears it, for a label or a sort key: a
    link's text and never its address, so a Todo line's source, whatever its
    form, is its title (#318)."""
    return re.sub(r"[*_`]", "", guide_mod().plain(s))


def md_inline(s: str) -> str:
    """A line of Markdown, through guide.py's renderer: a link keeps its text, since the page links only to Garrick."""
    return guide_mod().inline(s)


# Explore's Preview (#219, NOTE_JS) is switched on and off beside them, in the
# same section and the same saved choice, though it opens nothing: it reads the
# note over the graph. It is never what clicking a thread does.
LAUNCH_KEYS = ("note", "preview") + tuple(k for k, _, _, _ in LAUNCHERS)


def shared_launchers(ws: Path) -> Optional[dict]:
    """The launcher settings saved for every viewer of the page, in the
    workspace's own settings file (prefs.FILE, committed with it):
    {"launchers": the ways to open a thread that cards offer, as {name: true
    or false} or a list of the names switched on, "default": what clicking a
    thread does}. The page carries them as a list. The
    app's Settings writes them, through page_action.py; inside the app they
    come before what a window remembers. None when there are none, or they do
    not read; an unknown key is dropped."""
    data = prefs().read(ws)
    merge = getattr(prefs(), "launchers_merged", None)
    on, given = merge(data.get("launchers"), data.get("default")) if merge else (data.get("launchers"), data.get("default"))
    data = dict(data, default=given)          # 0.79.0's two rows for an app read as one (#682)
    if isinstance(on, dict):                  # {"note": true, "cmux": false, ...}: a key left out is on
        chosen = [k for k in LAUNCH_KEYS if on.get(k, True) is True]
    elif isinstance(on, list):                # the names of those switched on
        chosen = [k for k in LAUNCH_KEYS if k in on]
    else:
        return None
    default = data.get("default") if data.get("default") in LAUNCH_KEYS and data.get("default") != "preview" else "note"
    return {"launchers": chosen, "default": default}


# A colour and an icon for each zone, chosen in Settings › Zones and saved
# beside the launchers, in the workspace's own settings file:
# {"zones": {"Work": {"color": "Teal", "icon": "briefcase"}}}.
# The colours are cmux's sixteen named workspace colours, so a zone's labels
# here and its workspace in cmux agree. Each has an ink for a label's text on
# each ground: on light, cmux's own default value, at 4.9 to 1 or more against
# the page; on dark, the same hue lightened to 4.8 to 1 or more, the darker of
# cmux's colours staying the darker, so neighbours such as Red and Crimson
# stay apart.
ZONE_COLOURS = {
    "Red": ("#C0392B", "#E9A39B"), "Crimson": ("#922B21", "#E1857C"), "Orange": ("#A04000", "#ED9960"),
    "Amber": ("#7D6608", "#D6B018"), "Olive": ("#4A5C18", "#8EB12E"), "Green": ("#196F3D", "#2DC86E"),
    "Teal": ("#006B6B", "#15C1C1"), "Aqua": ("#0E6B8C", "#3FBDEA"), "Blue": ("#1565C0", "#82B6F1"),
    "Navy": ("#1A5276", "#50A3D9"), "Indigo": ("#283593", "#7380D9"), "Purple": ("#6A1B9A", "#BB74E7"),
    "Magenta": ("#AD1457", "#F187B6"), "Rose": ("#880E4F", "#ED5CA9"), "Brown": ("#7B3F00", "#E6851F"),
    "Charcoal": ("#3E4B5E", "#8798B0"),
}


# The icons a zone may name: the keys of explore_page.ZONE_ICONS, which draws them (0.98.0, P7i: the reader needs only their names).
ZONE_ICON_NAMES = ("briefcase", "house", "flask", "rocket", "book", "globe", "heart", "star", "leaf", "wrench", "chart", "shield")


def zone_styles(ws: Path) -> Dict[str, dict]:
    """Settings › Zones, as saved in the workspace's own settings file
    (prefs.FILE): per zone, {"color": one of cmux's names, "icon": one of
    ZONE_ICON_NAMES}. A colour is matched whatever its case; an unknown colour or
    icon is dropped, and a zone left with neither is left out, so it looks as
    it always has."""
    zones = prefs().read(ws).get("zones")
    if not isinstance(zones, dict):
        return {}
    named = {k.lower(): k for k in ZONE_COLOURS}
    out = {}
    for zone, given in zones.items():
        if not isinstance(given, dict):
            continue
        colour = named.get(given["color"].lower()) if isinstance(given.get("color"), str) else None
        icon = given.get("icon") if given.get("icon") in ZONE_ICON_NAMES else None
        style = {k: v for k, v in (("color", colour), ("icon", icon)) if v}
        if style:
            out[zone] = style
    return out


# Settings › Graph colours (#291): a colour for each kind of note Explore
# draws, from the zones' sixteen less the three that read as the graph's ring
# for a late next action (--critical) and the page's warnings, so no kind
# looks like one; KINDS keeps clear of them for the same reason. Saved beside the zones, in the workspace's own
# settings file: {"graph": {"project": "Teal", "thread": "Indigo"}}. A kind
# left out keeps its shipped colour (KINDS, PAGE_COLOURS); a chosen one is
# drawn in its light ink in the light theme and its dark ink in the dark.
GRAPH_OFF = ("Red", "Crimson", "Amber")
GRAPH_COLOURS = tuple(k for k in ZONE_COLOURS if k not in GRAPH_OFF)


def graph_styles(ws: Path) -> Dict[str, str]:
    """Settings › Graph colours as saved: {kind: one of GRAPH_COLOURS}. A
    colour is matched whatever its case; one the graph does not offer, or a
    value that is not a name, is dropped, and its kind keeps its default."""
    given = prefs().read(ws).get("graph")
    if not isinstance(given, dict):
        return {}
    named = {k.lower(): k for k in GRAPH_COLOURS}
    return {k: named[c.lower()] for k, c in given.items()
            if isinstance(k, str) and isinstance(c, str) and c.lower() in named}


def graph_colours(keys: List[str], shipped: List[str], chosen: Dict[str, str]) -> List[str]:
    """Each kind's colour as the page draws it: a chosen colour as the page's
    variable for it (zone_css()), which holds a shade for each theme, else
    the kind's shipped colour. The canvas reads the variable (GRAPH_JS)."""
    return ["var(--zc-%s)" % chosen[k].lower() if k in chosen else c for k, c in zip(keys, shipped)]


def day_said(when: dt.date, today: dt.date) -> str:
    """A date as the Todo tab says it: today, tomorrow, or Wed 18 Mar."""
    return "today" if when == today else "tomorrow" if (when - today).days == 1 else \
        "%s %d %s" % (when.strftime("%a"), when.day, when.strftime("%b"))


def late_said(a: dict, today: dt.date) -> str:
    """What makes a line late, and since when: a due date that has passed, or
    a `#waiting` line's chase date that has come."""
    return ("to chase since %s" if a["waiting"] else "was due %s") % day_said(a["when"], today)


# ---- the wikis' questions (#224, #542): what they may show is questions_panel.py's -------------
_QP = None


def questions_mod():
    """questions_panel.py, beside this file: what the wikis' questions may show,
    placed by the walls, the tab's button and the user's allowances."""
    global _QP
    if _QP is None:
        spec = importlib.util.spec_from_file_location("garrick_status_questions", str(Path(__file__).with_name("questions_panel.py")))
        _QP = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(_QP)
    return _QP


def questions_data(ws: Path, C: Optional[dict], today: dt.date, link: "Links") -> Optional[dict]:
    """What the Context card asks of the wikis, or None: no tab. Any fault leaves it out
    rather than a page that shows what it could not place."""
    try:
        return questions_mod().build(ws, C, today, link)
    except Exception:
        return None


def allowed_data(ws: Path, link: "Links") -> list:
    """What the user allowed once, for the Context card's Kept by you; none on any fault."""
    try:
        return questions_mod().read_allowed(ws, link)
    except Exception:
        return []


def write_page(out: Path, text: str) -> None:
    """Put the page in place whole. Each build writes a temporary file of its
    own beside it and renames that over the page, so builds that overlap never
    share one: the last to finish wins, and none fails on another's rename. A
    write that fails takes its temporary file away with it."""
    fd, tmp = tempfile.mkstemp(dir=str(out.parent), prefix=out.name + ".")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        mask = os.umask(0o022)
        os.umask(mask)
        os.chmod(tmp, 0o666 & ~mask)         # as a plain write would leave it, not mkstemp's owner-only
        os.replace(tmp, str(out))
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise


def flags_file(out: Path) -> Path:
    """Where the flags of the page at `out` are kept: beside it, never committed."""
    return out.with_name(out.stem + ".flags.json")


def stored_words(path: Path) -> List[str]:
    """The page flags the last build stored, or [] where none did or the file
    is not one a build wrote."""
    try:
        words = json.loads(path.read_text(encoding="utf-8")).get("args")
    except (OSError, ValueError, AttributeError):
        return []
    return words if isinstance(words, list) and all(isinstance(w, str) for w in words) else []


def mixed_papers(project: Path) -> bool:
    """Is this one-job project mixed (view.mixed_papers): a thread holds papers of its own, and the threads do not look
    like separate jobs. check.py's keeps_papers names this function: it applies the same test."""
    return view_reader().mixed_papers(project)


_TL = None


def todo_lines():
    """todo_lines.py, beside this file: the reader for action lines."""
    global _TL
    if _TL is None:
        spec = importlib.util.spec_from_file_location("garrick_todo_lines", str(Path(__file__).with_name("todo_lines.py")))
        _TL = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(_TL)
    return _TL


# The page's small readers and constants that the frozen shadow tests (tests/old_status_reads*.py, test_view_rest) borrow, and the
# job card's rules: out of status.py with the page (0.98.0, P7j). No markup.

EXIT = {0: "ok", 3: "answer incomplete", 4: "could not sign in", 6: "missing connector", 8: "spending cap",
        64: "bad arguments", 75: "skipped, still running", 124: "timed out", 127: "command not found"}

OK_EXITS = (0, 75)

# job.py's end-of-run line; a quiet exit ends with "  quiet" before the rule.
LOGLINE = re.compile(r"^===== (\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)  (\S+)  (?:exit (-?\d+)  \((\d+)s\)(  quiet)?|skipped)")

DRIFT = ("System", "generated", "drift.json")

DONE = {"done", "closed", "archived", "complete", "completed"}

PARKED = {"parked", "dormant", "paused", "on-hold"}

PLACEHOLDER = re.compile(r"^<[^>]*>$")

INBOX_STATE = ("System", "generated", "status-inbox.json")

# Garrick's jobs by the names they ran under before #275 and #276, and the
# names they run under now: agent.py's RENAMED and RETIRED, kept here too so
# the page reads the jobs folder without the jobs extra; a test holds them
# equal. A renamed job's old heartbeat and logs are read under its new name;
# a retired job's are not, and its row only goes once the nightly is there.
RENAMED_JOBS = {"backup": "gr-backup", "nurture": "gr-nightly", "reading-sweep": "gr-reading-sweep",
                "todo-sweep": "gr-todo-sweep", "whats-open": "gr-whats-open"}

# The changelog the workspace was installed with: install.py copies the
# release's CHANGELOG.md here, so the page knows the release it runs, for
# About Garrick and the Guide's links, without fetching anything.
CHANGELOG = ("System", "garrick-changelog.md")

def frontmatter(path: Path, ws: Optional[Path] = None) -> dict:
    """The note's frontmatter: the workspace's own parser (garrick_lib in System/tools) when it is there, a small one
    otherwise. The core reads the note (view.frontmatter, #650); no code of the page calls this, the frozen shadow tests
    borrow it."""
    return view_reader(ws).frontmatter(path, workspace_lib(ws))


def tags(value) -> List[str]:
    """Party tags from `acme`, `[acme, birch]`, `#acme` or a block list."""
    items = value if isinstance(value, list) else re.split(r"[,\[\]]", as_text(value))
    out = []
    for t in items:
        t = re.sub(r"\s+#.*$", "", as_text(t)).strip().strip("[]\"'").lstrip("#").strip()
        if t and t not in out:
            out.append(t)
    return out


def resume_point(note: Path) -> Tuple[bool, Optional[dt.date]]:
    """Whether a thread note has its `### Resume here` block, as the threads skill writes it, and the date the block
    gives itself. Read by the view model (view.resume_read); nothing of the block reaches the page from here."""
    found = view_reader().resume_read(note)
    return found["block"], found["date"]


CHANGE_KINDS = (("conflicted", "conflicted"), ("staged", "staged"), ("unstaged", "not staged"), ("untracked", "untracked"))


def changed_files(porcelain: str) -> List[Tuple[str, Tuple[str, ...]]]:
    """(path, kinds) for every file `git status --porcelain -z` lists (view.changed_files, which the view model counts
    them with)."""
    return view_reader().changed_files(porcelain)


def say_kinds(changes) -> str:
    """"2 staged, 5 not staged, 5 untracked": what a repository's changed files are."""
    counts = [(sum(1 for _, ks in changes if k in ks), label) for k, label in CHANGE_KINDS]
    return ", ".join("%d %s" % (n, label) for n, label in counts if n)


def when(p: dict) -> Tuple[str, Optional[dt.timedelta]]:
    """A launchd job's schedule in words, and how long before a missing run is late (view_status.schedule, #650)."""
    return status_reader().schedule(p)


def steps_now(folder: Path, name: str) -> Optional[List[dict]]:
    """The steps a run still going has reported so far (job.py's
    `<name>.steps.json`, which the nightly job writes after each step), or
    None. The nightly rebuilds this page as its last step, before its
    heartbeat is written, so this is how a step that failed tonight shows.
    The core reads it (view_jobs.steps_now)."""
    mod = jobs_reader()
    return mod.steps_now(folder, name) if mod is not None else None


def log_tail(path: Path, lines: int = 30, width: int = 300) -> List[str]:
    """The last lines of a job's log, read from its end, each cut to `width`
    characters; none when there is no log (view_jobs.log_tail)."""
    mod = jobs_reader()
    return mod.log_tail(path, lines, width) if mod is not None else []



def workspace_stamp(ws: Path) -> dict:
    """The installer's stamp, System/garrick-version.json, or {}."""
    mod = app_reader()
    return mod.version_stamp(ws) if mod is not None else {}      # the core reads it (view_app.version_stamp, #650)


RETIRED_JOBS = {"status": "gr-nightly"}

RENAMED_FROM = "GARRICK_RENAMED_FROM"     # set in a renamed plist by update.py's commands: the old name
