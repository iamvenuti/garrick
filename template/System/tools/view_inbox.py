#!/usr/bin/env python3
"""view_inbox.py: the inbox rows, as one document the core builds and the App only draws (0.90.0, L1).

The files waiting to be sorted sit in each zone's `Inbox/` and in the Meetings wiki's `raw/inbox/`. Until 0.89.1 `status.py` counted
them (`inboxes()`), read the last background run (`inbox_state()`) and wrote its sentence and button (`inbox_said()`,
`inbox_act()`) into one row of Waiting on you now. This module is the one reader. It reads notes, folders and one kept file,
starts nothing and writes nothing.

    document(root, now, jobs=None, model=None, running=None) -> INBOX

What the caller gives:

    now      the helper's local time; a kept run older than a day is not shown
    jobs     the jobs folder, where the run's lock lives; None reads this Mac's default as `status.jobs_dir()` does
    running  whether a background run holds its lock now; None asks the lock (a shared lock attempt on a file that already exists:
             nothing is created or changed). A test gives it.

The document (every field name is stable; `tests/test_contract_inbox.py` holds each one)

    INBOX {"api": 1,
           "count": 3,                        # files waiting, in every place
           "places": [PLACE, ...],            # the places that hold files, in the view model's order (zones, then Meetings)
           "text": "3 items waiting in the inboxes" | "",
           "zones": "Work, Meetings",         # the places that hold files, as the row names them
           "act": "start" | "wait" | "visible" | "none",
           "button": "Process the Inbox" | "Processing…" | "Process it with my assistant" | "",
           "phrase": "process the inbox",     # what the visible session is handed
           "said": "Work: 2 filed",           # the last run's sentence, for the places that hold files; "" for none
           "run": null | {"state": "running" | "done" | "failed", "at": "2026-11-22T08:55:00"}}

    PLACE {"place": "Work", "kind": "zone" | "wiki", "folder": "Zones/Work/Inbox", "count": 2}

The rule for the button is the page's: a run going shows *Processing*; no run, or one that is done with nothing that needs you,
offers *Process the Inbox*; a run that failed, or one that left an item that needs you, offers the visible session instead.

Walls. A count is of one place; nothing adds one zone to another's files except the total the lead sentence says, as the page's
`waiting` did. A zone folder that is a link, or an Inbox that resolves outside its zone, has no row (the view model leaves it out).
"""
from __future__ import annotations

import datetime as dt
import importlib.util
import os
import sys
from pathlib import Path
from typing import Optional

sys.dont_write_bytecode = True

API = 1
PHRASE = "process the inbox"
SAY_KEPT = "Something changed that the run may not change, so nothing was committed or put back in %s. Those files are left as they are."
LOCK = "inbox-run.lock"

FIELDS = {
    "inbox": ("api", "count", "places", "text", "zones", "act", "button", "phrase", "said", "run"),
    "place": ("place", "kind", "folder", "count"),
    "run": ("state", "at"),
}

_MODS: dict = {}


def _sibling(name: str, key: str):
    if key not in _MODS:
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
    return _sibling("view.py", "garrick_view_for_inbox")


def _app():
    return _view().app_reader()


def jobs_dir(given=None) -> Path:
    """The jobs folder as `status.jobs_dir()` finds it: the one given, else GARRICK_JOBS_DIR, else this Mac's default."""
    if given:
        return Path(given)
    set_to = os.environ.get("GARRICK_JOBS_DIR")
    if set_to:
        return Path(set_to).expanduser()
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Logs" / "garrick-jobs"
    return Path.home() / ".local" / "state" / "garrick-jobs"


def lock_held(folder: Path) -> bool:
    """Whether a process holds the run's lock. A lock file that is not there, or cannot be opened, is a run that is not going."""
    try:
        import fcntl
        fd = os.open(str(Path(folder) / LOCK), os.O_RDWR)
    except (OSError, ImportError):
        return False
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return False                      # nobody holds it: the run is not going
    except OSError:
        return True
    finally:
        os.close(fd)


def state(root, now: dt.datetime, jobs=None, running: Optional[bool] = None) -> Optional[dict]:
    """What the last background run of Process the Inbox left (#634): `running`, `done` or `failed`, with its one sentence and its
    figures for each place. None for none, for one over a day old, and for a `running` that no process holds the lock for."""
    data = _app().inbox_run(Path(root))
    try:
        at = dt.datetime.fromisoformat(str(data.get("at")))
    except (ValueError, AttributeError, TypeError):
        return None
    if data.get("state") not in ("running", "done", "failed") or abs((now - at).total_seconds()) > 86400:
        return None
    if data["state"] == "running":
        held = lock_held(jobs_dir(jobs)) if running is None else running
        if not held:
            return None
    return data


def sentence(st: dict, only=None) -> str:
    """The run's result sentence for the places in `only` alone: the row lists some places, and shows nothing of another. A state
    from before the sentence was kept by place gives its own, which names none."""
    lines = st.get("lines")
    if not isinstance(lines, dict):
        return str(st.get("say") or "")
    keys = sorted(k for k in lines if only is None or k in only)
    out = "; ".join("%s: %s" % (k, lines[k]) for k in keys)
    tail = str(st.get("tail") or "")
    if tail:
        out = (out + ". " if out else "") + tail
    kept = [k for k in st.get("kept") or [] if only is None or k in only]
    if kept:
        out = (out + " " if out else "") + SAY_KEPT % ", ".join(kept)
    if not out and st.get("state") == "done" and only is None:
        out = "Nothing was filed."
    return out


def act(st: Optional[dict], only=None):
    """(which button, the result sentence) for Process the Inbox: `wait` while a run goes, `start` for the background run,
    `visible` for the session the user sees, when a run failed or an item needs them."""
    if st and st["state"] == "running":
        return "wait", "Processing the inbox…"
    if st is None:
        return "start", ""
    said = sentence(st, only)
    if st["state"] == "failed":
        return "visible", said
    needs = sum(int(v.get("needs") or 0) for v in (st.get("places") or {}).values() if isinstance(v, dict))
    return ("visible" if needs else "start"), said


def document(root, now: Optional[dt.datetime] = None, jobs=None, model: Optional[dict] = None, running: Optional[bool] = None) -> dict:
    """INBOX for the workspace at `root`. Reads; never writes. See the module's text."""
    root = Path(root)
    now = now or dt.datetime.now()
    model = model or _view().build(root, only=("inbox",))
    places = [dict(q) for q in model["queues"]["inbox"]]
    full = [q["place"] for q in places if q["count"]]
    total = sum(q["count"] for q in places)
    st = state(root, now, jobs, running) if total else None
    which, said = act(st, full) if total else ("none", "")
    return {"api": API, "count": total, "places": [{k: q[k] for k in FIELDS["place"]} for q in places],
            "text": "%d item%s waiting in the inboxes" % (total, "" if total == 1 else "s") if total else "",
            "zones": ", ".join(full), "act": which,
            "button": {"start": "Process the Inbox", "wait": "Processing…", "visible": "Process it with my assistant", "none": ""}[which],
            "phrase": PHRASE, "said": said,
            "run": {"state": st["state"], "at": str(st.get("at"))} if st else None}
