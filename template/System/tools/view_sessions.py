#!/usr/bin/env python3
"""view_sessions.py: which sessions are open in which folders, as one document the core builds and the App only draws (0.90.0, L1).

The cmux extra knows which sessions are open. Until 0.89.1 `status.py` asked it while it built the page (`sessions()`,
`session_in()`, `desk_ready()`) and wrote the answer into each row. This module is the one reader that turns that answer into
the rows' session marks. It never runs cmux, never reads this Mac and never writes a file: the App, which can see what is open,
gives the list as an argument, and a test gives a fake one.

    normalise(found)                       -> {resolved folder: "idle" | "working"} or None
    session_in(open_, folder)              -> "working" | "idle" | None
    document(root, open_, desk, model)     -> SESSIONS

What the caller gives, because only the App knows it:

    open_   {folder: "idle" | "working"} for each session the cmux extra says is open, or None when there is no cmux extra
    desk    the desk can act here (a row then also says what the desk opens)

The document (every field name is stable; `tests/test_contract_sessions.py` holds each one)

    SESSIONS {"api": 1,
              "cmux": true,                       # the cmux extra is here: `open_` was given
              "desk": false,                      # the desk can act
              "open": [[folder, state], ...],     # each open session, by folder; what was given, resolved, sorted
              "rows": {PLACE: state, ...}}        # a project or a thread of a live or parked piece, by its place: "Zone/Project"
                                                  # or "Zone/Project/Thread"; only the places with a session in their folder or below it

A place is a thread (its note's folder), or a project (its hub's folder, or its note's where it has no hub), as the page's rows
mark them. A project with several threads says "working" when any is.

Walls. A session in a folder of one zone never shows on a row of another: the match is by folder, and a folder is in one zone. A
zone folder that is a link has no rows (the view model gives it none).
"""
from __future__ import annotations

import importlib.util
import os
import sys
from pathlib import Path
from typing import Dict, Optional

sys.dont_write_bytecode = True

API = 1
STATES = ("idle", "working")

FIELDS = {
    "sessions": ("api", "cmux", "desk", "open", "rows"),
}

_VIEW = None


def _view():
    """view.py, beside this file, loaded once."""
    global _VIEW
    if _VIEW is None:
        key = "garrick_view_for_sessions"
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


def normalise(found) -> Optional[Dict[str, str]]:
    """The sessions as the page held them: resolved folder to "idle" or "working"; None for no cmux extra. A state that is
    neither is dropped, as the page dropped it."""
    if found is None:
        return None
    return {os.path.realpath(str(k)): v for k, v in dict(found).items() if v in STATES}


def session_in(open_: Optional[Dict[str, str]], folder) -> Optional[str]:
    """The state of the sessions open in a folder or below it: "working" when any is, "idle" when all are, None when there
    are none."""
    if not open_:
        return None
    root = os.path.realpath(str(folder))
    found = [v for k, v in open_.items() if k == root or k.startswith(root + os.sep)]
    return ("working" if "working" in found else "idle") if found else None


def place(piece: dict) -> str:
    """A piece's place, as a row names it: "Zone/Project" for a project's hub, "Zone/Project/Thread" for a thread."""
    return "/".join(x for x in (piece["zone"], piece["project"], "" if piece["note"] == piece["hub"] else piece["thread"]) if x)


def _under(root: Path, folder: str) -> bool:
    """Whether a session's folder is the workspace's own or inside it: the document names no folder outside the workspace."""
    base = os.path.realpath(str(root))
    return folder == base or folder.startswith(base + os.sep)


def document(root, open_: Optional[Dict[str, str]] = None, desk: bool = False, model: Optional[dict] = None) -> dict:
    """SESSIONS for the workspace at `root`. Reads the notes through the view model; never writes. See the module's text."""
    root = Path(root)
    sessions = normalise(open_)
    rows: Dict[str, str] = {}
    if sessions:
        model = model or _view().build(root, only=("work",))
        for z in model["zones"]:
            for p in z.get("work", []):
                if p["shown"] not in ("row", "parked", "hub"):
                    continue
                note = root / p["note"]
                folders = [note.parent]
                if p["hub"]:
                    folders.append((root / p["hub"]).parent)     # the project's own row marks the hub's folder
                for folder in folders:
                    state = session_in(sessions, folder)
                    if state:
                        at = place(p) if folder == note.parent else "/".join((p["zone"], p["project"]))
                        rows[at] = "working" if "working" in (state, rows.get(at)) else "idle"
    return {"api": API, "cmux": sessions is not None, "desk": bool(desk),
            "open": [[k, v] for k, v in sorted((sessions or {}).items()) if _under(root, k)], "rows": dict(sorted(rows.items()))}
