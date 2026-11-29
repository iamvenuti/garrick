#!/usr/bin/env python3
"""view_menu.py: the menu's facts, as one document the core builds and the App only draws (#650).

The App's menu bar icon lists, per zone, its live projects by name, each with its live threads by name, and says whether the
Status tab carries its red dot. Until 0.87.0 `status.py` worked these out for itself while it built the page (`menu_data()`,
`short_names()`, `session_in()`, the `trouble` flag, and the launchers it offers). This module is the one reader. It reads the
notes through `view.build(root, only=("work", "inbox"))`, writes nothing, starts no process and opens no socket, and it never reads this Mac:
what only the App knows is given as arguments, never read here.

    menu(root, sessions=None, launchers=(), drive=False, warning=None, model=None) -> MENU

What the caller gives, because only the App knows it:

    sessions   {resolved folder: "idle" | "working"} for each session the cmux extra says is open, or None (no cmux extra)
    launchers  the keys of the apps that will work on this Mac, in the order the page offers them, as launchers_installed() says
    drive      the desk can act here: a row then also says what the desk opens
    warning    status_warning()'s answer (the Status tab's red dot), or None for no dot
    model      view.build(root, only=("work", "inbox"))'s document, when the caller has one; None builds it

The document (every field name is stable; `tests/test_contract_menu.py` holds each one)

    MENU    {"api": 1,
             "trouble": WARNING,                      # whether the Status tab carries its red dot, and why
             "launchers": {"installed": ["finder", "cmux"],   # the apps that will work, as given
                           "folders": true,           # at least one is: a row then carries its folder
                           "drive": false},           # the desk can act: a row then carries what the desk opens
             "intake": {"count": 3, "by": [["Work", 2], ["Meetings", 1]]},   # files waiting, where; Meetings is a wiki
             "zones": [ZONE, ...]}                    # in the order the view model gives them

    WARNING {"on": false, "why": []}                  # why: "job-critical", "check-errors", "check-failed", "refused-today"

    ZONE    {"zone": "Work",
             "linked": false,                         # the folder is a link, so it is no zone: no projects
             "projects": [PROJECT, ...]}              # live ones by name, case blind

    PROJECT {"name": "Acme", "say": "Acme",           # `say`: the name to say; "" when saying it alone would be ambiguous
             "own": false,                            # the project has no thread notes: it is its own single thread
             "note": "Zones/Work/Acme/Acme.md",       # from the workspace: the hub, or the thread's note where it is its own thread
             "folder": "/w/Zones/Work/Acme",          # as the host opens it, absolute
             "session": "idle" | "working" | null,    # a session open in the folder or below it; a project counts its threads'
             "desk": ["Work", "Acme", ""],            # what the desk opens: zone, project, thread or ""
             "threads": [THREAD, ...]}                # [] for a project that is its own thread

    THREAD  {"name": "Pricing", "say": "Pricing", "note": "Zones/Work/Acme/Threads/Pricing/Pricing.md",
             "folder": "...", "session": null, "desk": ["Work", "Acme", "Pricing"]}

Mapping to the page's own `menu_data()` (what the host's script reads, `id="menu-data"`), which `to_menu_data()` makes
and the contract test holds equal to `status.menu_data()` on every fixture:

    zone      -> {"z": zone, "p": [project...]}              project -> {"n": name, "w": say, "u": link(note), "f": folder (with
    thread    -> {"n": name, "w": say, "u": link(note), ...}              launchers), "dk": desk (with drive), "s": session
    trouble   -> "trouble": warning["on"]                                 (when open), "t": [thread...]}
    drive     -> "dk": 1 on the whole menu

Walls. A zone's rows come from that zone's own notes. A zone folder that is a link has no projects. Nothing here adds one zone
to another: the intake count is per place, as `view.build` counts it. `sessions` is matched against the folders of the rows
given, so a session in a folder of another zone never shows on a row of this one.
"""
from __future__ import annotations

import importlib.util
import os
import sys
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

sys.dont_write_bytecode = True

API = 1

# The documents' fields, by record, as the contract test freezes them: a field added or removed fails it.
FIELDS = {
    "menu": ("api", "trouble", "launchers", "intake", "zones"),
    "warning": ("on", "why"),
    "launchers": ("installed", "folders", "drive"),
    "intake": ("count", "by"),
    "zone": ("zone", "linked", "projects"),
    "project": ("name", "say", "own", "note", "folder", "session", "desk", "threads"),
    "thread": ("name", "say", "note", "folder", "session", "desk"),
}
# The reasons a Status warning gives, in the order they are said.
WHY = ("job-critical", "check-errors", "check-failed", "refused-today")

_VIEW = None


def _view():
    """view.py, beside this file, loaded once."""
    global _VIEW
    if _VIEW is None:
        key = "garrick_view_for_menu"
        spec = importlib.util.spec_from_file_location(key, str(Path(__file__).with_name("view.py")))
        mod = importlib.util.module_from_spec(spec)
        sys.modules[key] = mod
        try:
            spec.loader.exec_module(mod)
        except BaseException:
            sys.modules.pop(key, None)
            raise
        _VIEW = mod
    return _VIEW


def status_warning(jobs=(), check: Optional[dict] = None, ledger: Optional[dict] = None) -> dict:
    """WARNING: whether the Status tab carries its red dot, and why. The page's own rule, as it was: a job is critical, or the
    kept check found errors or failed (and is not still pending), or the ledger refused a call today.

    `jobs` are the page's rows of the jobs folder (each a dict with a `state`); `check` is the check's result, as the page
    holds it (`errors`, `failed`, `pending`); `ledger` is the effort ledger's reading (`refused_today`). Each is None or empty
    for none."""
    why = []
    if any(isinstance(j, dict) and j.get("state") == "critical" for j in (jobs or ())):
        why.append("job-critical")
    if check:
        if check.get("errors"):
            why.append("check-errors")
        if check.get("failed") and not check.get("pending"):
            why.append("check-failed")
    if ledger and ledger.get("refused_today"):
        why.append("refused-today")
    return {"on": bool(why), "why": why}


def session_in(sessions: Optional[Dict[str, str]], folder) -> Optional[str]:
    """The state of the sessions open in a folder or below it: "working" when any is, "idle" when all are, None when there
    are none. `sessions` is {resolved folder: state}."""
    if not sessions:
        return None
    root = os.path.realpath(str(folder))
    found = [v for k, v in sessions.items() if k == root or k.startswith(root + os.sep)]
    return ("working" if "working" in found else "idle") if found else None


def short_names(zones: Dict[str, dict]) -> Dict[Tuple[str, str, str], str]:
    """The name to say for each live or parked thread, as the threads skill says it: the thread alone when no other thread
    has that name, else "project, thread", and "zone, project, thread" when two projects of that name in two zones both have
    the thread. `zones` is {zone: {"rows": [piece...], "parked": [piece...]}}, each piece with `zone`, `project`, `thread`."""
    every = [(r["zone"], r["project"], r["thread"]) for z in zones.values() for r in z["rows"] + z["parked"]]
    threads_n: Dict[str, int] = {}
    pairs_n: Dict[Tuple[str, str], int] = {}
    for _, p, t in every:
        threads_n[t.lower()] = threads_n.get(t.lower(), 0) + 1
        pairs_n[(p.lower(), t.lower())] = pairs_n.get((p.lower(), t.lower()), 0) + 1
    return {(z, p, t): (t if threads_n[t.lower()] == 1 else "%s, %s" % (p, t) if pairs_n[(p.lower(), t.lower())] == 1
                        else "%s, %s, %s" % (z, p, t)) for z, p, t in every}


def menu(root, sessions: Optional[Dict[str, str]] = None, launchers=(), drive: bool = False,
         warning: Optional[dict] = None, model: Optional[dict] = None) -> dict:
    """MENU: what the menu bar icon lists, for the workspace at `root`. Reads; never writes. See the module's own text."""
    root = Path(root)
    model = model or _view().build(root, only=("work", "inbox"))
    zones: Dict[str, dict] = {}
    for z in model["zones"]:
        work = z.get("work", [])
        zones[z["name"]] = {"linked": bool(z.get("linked")),
                            "rows": [p for p in work if p["shown"] == "row"],
                            "parked": [p for p in work if p["shown"] == "parked"]}
    names = short_names(zones)
    said = {r["thread"].casefold() for z in zones.values() for r in z["rows"] + z["parked"]}
    project_n: Dict[str, int] = {}
    for data in zones.values():
        for p in {r["project"] for r in data["rows"] + data["parked"]}:
            project_n[p.casefold()] = project_n.get(p.casefold(), 0) + 1

    def entry(name: str, say: str, note: str, desk: List[str]) -> dict:
        folder = (root / note).parent
        return {"name": name, "say": say, "note": note, "folder": str(folder), "session": session_in(sessions, folder),
                "desk": desk}

    out_zones = []
    for zone, data in zones.items():
        groups: Dict[str, list] = {}
        for r in data["rows"]:
            groups.setdefault(r["project"], []).append(r)
        projects = []
        for project, rs in sorted(groups.items(), key=lambda kv: kv[0].casefold()):
            if len(rs) == 1 and rs[0]["note"] == rs[0]["hub"]:          # its own thread
                projects.append(dict(entry(project, names[(zone, project, project)], rs[0]["note"], [zone, project, ""]),
                                     own=True, threads=[]))
                continue
            hub = rs[0]["hub"] or rs[0]["note"]
            say = project if project.casefold() not in said and project_n.get(project.casefold()) == 1 else ""
            threads = [entry(r["thread"], names[(zone, project, r["thread"])], r["note"], [zone, project, r["thread"]])
                       for r in sorted(rs, key=lambda r: r["thread"].casefold())]
            projects.append(dict(entry(project, say, hub, [zone, project, ""]), own=False, threads=threads))
        out_zones.append({"zone": zone, "linked": data["linked"], "projects": projects})
    inbox = [(q["place"], q["count"]) for q in model.get("queues", {}).get("inbox", [])]
    installed = [str(k) for k in launchers or ()]
    return {"api": API,
            "trouble": warning if warning is not None else {"on": False, "why": []},
            "launchers": {"installed": installed, "folders": bool(installed), "drive": bool(drive)},
            "intake": {"count": sum(n for _, n in inbox), "by": [[name, n] for name, n in inbox if n]},
            "zones": out_zones}


def to_menu_data(doc: dict, link: Optional[Callable] = None) -> dict:
    """The page's own `menu_data()` shape, from a MENU: the mapping the module's text gives. `link` is the page's link maker,
    called with a note's path from the workspace (the string a row carries as `note`); the caller makes the address."""
    if link is None:
        raise ValueError("to_menu_data needs the page's link maker")
    folders, drive = doc["launchers"]["folders"], doc["launchers"]["drive"]

    def one(e: dict) -> dict:
        out = {"n": e["name"], "w": e["say"], "u": link(e["note"])}
        if drive:
            out["dk"] = list(e["desk"])
        if folders:
            out["f"] = e["folder"]
        if e["session"]:
            out["s"] = e["session"]
        return out

    zones = []
    for z in doc["zones"]:
        projects = []
        for p in z["projects"]:
            projects.append(dict(one(p), t=[one(t) for t in p["threads"]]))
        zones.append({"z": z["zone"], "p": projects})
    out = {"trouble": doc["trouble"]["on"], "zones": zones}
    if drive:
        out["dk"] = 1
    return out
