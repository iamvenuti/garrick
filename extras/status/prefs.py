#!/usr/bin/env python3
"""prefs.py: the choices the page keeps, read and written in one place.

Each zone's colour and icon, and Settings > Opening a thread, are choices a
user makes once and expects to keep, so they live in the workspace's own
settings file, `System/garrick-settings.json`, and are committed with it.
`garrick_lib.py`, in the workspace's `System/tools/`, is the accessor:
`preferences()`, `save_preferences()` and `migrate_shared_settings()`. It
belongs to the workspace, not to this extra, so the cmux desk and anything
else reads the same choices without the page being installed.

This file only finds that accessor, so `status.py`, `page_action.py` and
`ask.py` have one way to the choices and none of their own: the workspace's
own copy of `garrick_lib.py` first, then the one beside this folder (an extra
sits in `System/`, a step from `System/tools/`), then a Garrick clone's
`template/`, which is what the tests run against. Standard library only.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Dict, List, Optional

HERE = Path(__file__).resolve().parent
# What the page tells the user, and what the Mac app reads in Swift. The
# accessor owns it; a test keeps the three in step.
FILE = "System/garrick-settings.json"


class NoAccessor(Exception):
    """No garrick_lib.py to read the choices through."""


_LIBS: Dict[Optional[Path], object] = {}


def _places(ws: Optional[Path]):
    if ws is not None:
        yield Path(ws) / "System" / "tools" / "garrick_lib.py"       # the workspace's own
    yield HERE.parent / "tools" / "garrick_lib.py"                   # System/status/ beside System/tools/
    yield HERE.parent.parent / "template" / "System" / "tools" / "garrick_lib.py"


def lib(ws: Optional[Path] = None):
    """The first garrick_lib with the accessor in it, or None."""
    key = None if ws is None else Path(ws)
    if key not in _LIBS:
        found = None
        for src in _places(key):
            if not src.is_file():
                continue
            try:
                spec = importlib.util.spec_from_file_location("garrick_prefs_lib", str(src))
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
            except Exception:
                continue
            if callable(getattr(mod, "preferences", None)) and callable(getattr(mod, "save_preferences", None)):
                found = mod
                break
        _LIBS[key] = found
    return _LIBS[key]


def read(ws: Path) -> dict:
    """The choices as saved: {"zones": …, "launchers": …, "default": …}, each
    key left out when nothing is saved under it. {} when they cannot be read."""
    found = lib(ws)
    try:
        return found.preferences(ws) if found is not None else {}
    except Exception:
        return {}


# 0.79.0 kept two rows for each assistant app, Open in Claude and New session in Claude, and the same for Codex; 0.80.0
# keeps one row for each, under the app's own key, which opens a new session (#682). A settings file 0.79.0 wrote is read
# as one row: on when either old key is on, a Default of either old key the row's. Only a file that holds an old key is
# read this way, so a file 0.80.0 saved, which has none, keeps what it says. The old keys are dropped on the next save,
# when page_action.py writes the launchers it knows, and never before.
MERGED = (("claude", "claude-new"), ("codex", "codex-new"))


def launchers_merged(on, default=None):
    """(the launchers as saved, in the same form, a dict of {name: on} or a list of the names on, with each app's two
    0.79.0 rows read as one, and the default with an old key read as its app's)."""
    if isinstance(on, dict):
        on = dict(on)
        for key, old in MERGED:
            if old in on:
                was = on.pop(old)
                on[key] = on.get(key, True) is not False or was is not False
    elif isinstance(on, list):
        names = [k for k in on if k not in dict((o, k) for k, o in MERGED)]
        for key, old in MERGED:
            if old in on and key not in names:
                names.append(key)
        on = names
    default = dict((o, k) for k, o in MERGED).get(default, default) if isinstance(default, str) else default
    return on, default


def save(ws: Path, chosen: dict) -> dict:
    """Keep these choices, leaving the rest of the file as it is."""
    found = lib(ws)
    if found is None:
        raise NoAccessor("cannot find System/tools/garrick_lib.py, which keeps the settings")
    return found.save_preferences(ws, chosen)


# Where Explore's graph is drawn in the Mac app (0.91.0): on the Overview as a card, or in its own window. Kept in the same settings file, beside the choices
# above, under "graph-place". The accessor's list of kept choices does not name it, so it is read and written here, with the accessor's own file reader and
# writer; every other key of the file stays as it is.
GRAPH_PLACES = ("overview", "window")
GRAPH_PLACE = "graph-place"


def graph_place(ws: Path) -> str:
    """"overview" (the default), or "window"; any other value, or no file, is the default."""
    found = lib(ws)
    try:
        value = found.read_settings(ws).get(GRAPH_PLACE) if found is not None else None
    except Exception:
        value = None
    return value if value in GRAPH_PLACES else "overview"


def save_graph_place(ws: Path, value: str) -> str:
    """Keep where the graph is drawn, leaving the rest of the file as it is. Only a value of GRAPH_PLACES is written."""
    if value not in GRAPH_PLACES:
        raise ValueError("the graph is on the Overview or in its own window, not %r" % (value,))
    found = lib(ws)
    if found is None:
        raise NoAccessor("cannot find System/tools/garrick_lib.py, which keeps the settings")
    found.migrate_shared_settings(ws)
    saved = found.read_settings(ws)
    saved[GRAPH_PLACE] = value
    found._write_settings(Path(ws), saved)
    return value


TIDY_CHOICES = ("auto", "ask")      # `tidy` (#763): Garrick tidies by itself, or asks. Kept beside the graph's place for the same reason


def save_tidy(ws: Path, value: str) -> str:
    """Keep whether Garrick tidies by itself, leaving the rest of the file as it is. Only a value of TIDY_CHOICES is written."""
    if value not in TIDY_CHOICES:
        raise ValueError("Garrick tidies by itself (auto) or asks (ask), not %r" % (value,))
    found = lib(ws)
    if found is None:
        raise NoAccessor("cannot find System/tools/garrick_lib.py, which keeps the settings")
    found.migrate_shared_settings(ws)
    saved = found.read_settings(ws)
    saved["tidy"] = value
    found._write_settings(Path(ws), saved)
    return value


def save_rows(ws: Path, new: dict, drop=()) -> None:
    """Keep the keys of `new` and take the keys of `drop` away (#1072): a choice put back on Garrick's default is not stored, so that a
    later default reaches it. The rest of the file stays as it is. A file that cannot be read is never written over."""
    found = lib(ws)
    if found is None:
        raise NoAccessor("cannot find System/tools/garrick_lib.py, which keeps the settings")
    found.migrate_shared_settings(ws)
    saved = found.read_settings(ws)
    saved.update(new)
    for key in drop:
        saved.pop(key, None)
    found._write_settings(Path(ws), saved)


def migrate(ws: Path) -> List[str]:
    """Copy anything a Garrick before 0.25.0 left in
    System/generated/status-settings.json into the committed settings file,
    without replacing a newer choice. Best effort: a workspace that cannot be
    written to keeps reading what it has."""
    found = lib(ws)
    try:
        return found.migrate_shared_settings(ws) if found is not None else []
    except Exception:
        return []
