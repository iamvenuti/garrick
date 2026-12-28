#!/usr/bin/env python3
"""server_sign.py: the home server's sign of life, and what a laptop copy says when it stops (#931).

    python3 System/tools/server_sign.py            what this computer knows of the home server, one line
    python3 System/tools/server_sign.py --json     the same, for a program

A workspace on two computers has a home server, which is always on and runs the nightly jobs, and a laptop copy, which
only receives (docs/machines.md). When the server stops, everything that would say so stops with it. So the server
leaves a sign, and the laptop reads how old it is.

**The sign** is one small file, `System/generated/server-sign.json`, which the sync carries to the laptop as it carries
`server-path.json`. `job.py` writes it on the home server, and on no other computer, each time the nightly job or the
backup ends, whatever its exit:

    {"server": "mini", "at": "2026-11-04T04:16:20Z", "job": "gr-nightly"}

The server's name, the time in UTC and the job that ended: no path, no zone, no party, no content. `System/generated/`
is never committed, so the backup does not commit it. It is written whole: a temporary file beside it, then a rename.

**One reader**, `read()`, for `check.py`, the status page and the notice, so that all three say the same. Its `state`:

    ""           this computer is not a laptop copy: nothing is read
    "never"      no sign has ever come (an older server, or a setup with no sync of System/generated/): nothing warns
    "fresh"      the last sign is no older than the limit
    "old"        it is older: `said()` gives the words
    "silenced"   it is older, and the owner asked for silence until a day that has not come yet
    "unreadable" the file is there and is not a sign; `future` a time more than a few minutes ahead of this computer's
                 clock. Both mean unknown: check.py says so, and it is no alarm

The words are "No sign of the home server since <time>", in this computer's own time. Never that the server is down: a
sync that stopped looks the same from here.

**The limit** (26 hours) and the day of silence are this computer's own, in ~/.config/garrick/machine.json:

    python3 System/tools/machine.py set --role roaming --server-limit 48
    python3 System/tools/machine.py set --role roaming --server-silent-until 2026-12-01

**The notice**, `tell()`, goes with the duties the Garrick app runs on the laptop (extras/status/duties.py): at its
start, at Refresh and each hour. Once when the limit is passed, once a day after that, and once when the server is back. A
laptop that slept wakes with an old copy, before its sync has run, and an old sign then says nothing about the server. So a
warning needs WAIT awake: a sign still old at a look WAIT or more after the wake is told. A laptop never awake that long is told at
its third time awake with the same old sign, a day or so after the first. The page and check.py show what they read at once. What was told is kept outside the workspace, which a laptop copy only receives: in
`server-sign.json` in the jobs folder.

Standard library only, Python 3.9 or later.
"""

from __future__ import annotations

import argparse
import datetime as dt
import importlib.util
import json
import os
import re
import sys
import time
from pathlib import Path
from typing import Callable, Dict, Optional

sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parent
FILE = ("System", "generated", "server-sign.json")
JOBS = ("gr-nightly", "gr-backup")      # the jobs whose end is a sign
STAMP = "%Y-%m-%dT%H:%M:%SZ"
STAMP_RE = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z")
LARGEST = 4096                          # bytes: a sign is about a hundred
AHEAD = 5 * 60                          # seconds a sign may be ahead of this computer's clock
STATE = "server-sign.json"              # in the jobs folder: what was told, and when
DAY = 24 * 3600
GAP = 90 * 60                           # seconds between two looks that mean the laptop slept, or the app was closed
WAIT = 45 * 60                          # seconds the sync has after such a gap, before an old sign is told
LATEST, WAKES = 20 * 3600, 3            # one old sign seen for this long, at this many times awake, is told however short each was
EVENT = "home-server"                   # notifications.py's event
TITLE = "Home server"
DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def _machine():
    """machine.py beside this file."""
    spec = importlib.util.spec_from_file_location("garrick_sign_machine", str(HERE / "machine.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _epoch(now) -> float:
    """`now` as seconds: None for this moment, a datetime (one with no zone is this computer's time), or seconds."""
    if now is None:
        return time.time()
    return now.timestamp() if isinstance(now, dt.datetime) else float(now)


def _put(path: Path, data: dict) -> None:
    """The file written whole: a temporary file beside it, renamed over it. Raises OSError; the temporary file never stays."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(".%s.%d.tmp" % (path.name, os.getpid()))
    try:
        tmp.write_text(json.dumps(data) + "\n", encoding="utf-8")
        os.replace(str(tmp), str(path))
    except BaseException:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise


# --------------------------------------------------------------------------- the server

def write(root, job: str, now=None) -> bool:
    """The sign, on the home server alone, when `job` is one of JOBS. True when it was written. Raises OSError when it could not be."""
    if job not in JOBS:
        return False
    mine = _machine().read()
    if mine["role"] != "server":
        return False
    at = dt.datetime.fromtimestamp(_epoch(now), dt.timezone.utc).strftime(STAMP)
    _put(Path(root).joinpath(*FILE), {"server": mine["name"], "at": at, "job": job})
    return True


# --------------------------------------------------------------------------- the laptop copy

def read(root, now=None) -> Dict[str, object]:
    """What this computer knows of the home server: `state` (above), `at` (seconds, or None), `server` and `job` as the sign names them,
    `limit` in hours and `until`, the day silence ends ("" for none). Never raises, and writes nothing."""
    out: Dict[str, object] = {"state": "", "at": None, "server": "", "job": "", "limit": None, "until": ""}
    mach = _machine()
    mine = mach.read()
    if mine["role"] != "roaming":
        return out
    out["limit"], out["until"] = mach.server_limit(mine), mach.server_silent_until(mine)
    try:
        with Path(root).joinpath(*FILE).open("rb") as f:
            raw = f.read(LARGEST + 1)
    except FileNotFoundError:
        out["state"] = "never"
        return out
    except OSError:
        out["state"] = "unreadable"
        return out
    try:
        data = json.loads(raw.decode("utf-8")) if len(raw) <= LARGEST else None
        if not STAMP_RE.fullmatch(data["at"]):
            raise ValueError("not a time")
        at = dt.datetime.strptime(data["at"], STAMP).replace(tzinfo=dt.timezone.utc).timestamp()
        if at <= 0:
            raise ValueError("before any clock")
        dt.datetime.fromtimestamp(at)                       # a time this computer's clock cannot show, such as the last day of 9999
    except (ValueError, KeyError, TypeError, OverflowError, OSError, RecursionError):
        out["state"] = "unreadable"
        return out
    moment = _epoch(now)
    out["at"] = at
    for key in ("server", "job"):
        if isinstance(data.get(key), str):
            out[key] = data[key][:80]
    if at - moment > AHEAD:
        out["state"] = "future"
    elif moment - at <= float(out["limit"]) * 3600:
        out["state"] = "fresh"
    else:
        today = dt.datetime.fromtimestamp(moment).date().isoformat()
        out["state"] = "silenced" if out["until"] and today < str(out["until"]) else "old"
    return out


def when(at: float, now=None) -> str:
    """A time in this computer's own time: "Sat 26 Dec at 02:31", with the year when it is not this one."""
    t, today = dt.datetime.fromtimestamp(at), dt.datetime.fromtimestamp(_epoch(now))
    return "%s %d %s%s at %02d:%02d" % (DAYS[t.weekday()], t.day, MONTHS[t.month - 1], "" if t.year == today.year else " %d" % t.year,
                                       t.hour, t.minute)


def said(sign: dict, now=None) -> str:
    """The words for a sign that is old: the one sentence of the status page, the notice and check.py. "" for any other state."""
    return "No sign of the home server since %s" % when(sign["at"], now) if sign["state"] == "old" else ""


def unknown(sign: dict, now=None) -> str:
    """The words for a sign that says nothing: one that cannot be read, or whose time has not come. "" for any other state."""
    if sign["state"] == "unreadable":
        return "The home server's last sign cannot be read"
    if sign["state"] == "future":
        return "The home server's last sign is dated %s, which is still to come" % when(sign["at"], now)
    return ""


def hours(n) -> str:
    return "%g hour%s" % (n, "" if n == 1 else "s")


# --------------------------------------------------------------------------- the notice

def jobs_dir() -> Path:
    """The jobs folder, as every tool finds it: GARRICK_JOBS_DIR, else this system's default. Outside the workspace."""
    given = os.environ.get("GARRICK_JOBS_DIR")
    if given:
        return Path(given).expanduser()
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Logs" / "garrick-jobs"
    return Path.home() / ".local" / "state" / "garrick-jobs"


def _kept(path: Path) -> Dict[str, Optional[float]]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    data = data if isinstance(data, dict) else {}
    return {k: float(data[k]) if isinstance(data.get(k), (int, float)) and not isinstance(data.get(k), bool) else None
            for k in ("looked", "woke", "told", "sign", "since", "wakes")}


def tell(root, send: Callable[[str, str, str], bool], folder: Optional[Path] = None, now=None) -> dict:
    """One look, on a laptop copy: send the notice that is due, if one is. `send(event, title, message)` answers whether it went; one that did
    not (quiet hours, notices switched off, a Mac that said no) is not counted as told, and the next look tries again. Answers the
    state and what was sent: "old", "back" or "". Nothing is sent while what was told cannot be kept, so it is never sent each hour."""
    moment, path = _epoch(now), Path(folder or jobs_dir()) / STATE
    sign = read(root, moment)
    state, out = sign["state"], {"state": sign["state"], "sent": ""}
    if not state:
        return out
    kept = _kept(path)
    within = lambda key, most: kept[key] is not None and 0 <= moment - kept[key] < most       # noqa: E731
    woke_now = not within("looked", GAP) or kept["woke"] is None                               # asleep, or closed, until now
    kept["looked"] = moment
    if woke_now:
        kept["woke"] = moment
    if state != "old":
        kept["sign"] = kept["since"] = kept["wakes"] = None
    elif kept["sign"] != sign["at"] or kept["since"] is None or kept["since"] > moment:
        kept["sign"], kept["since"], kept["wakes"] = sign["at"], moment, 1                      # a sign that moved on: the sync runs
    elif woke_now:
        kept["wakes"] = (kept["wakes"] or 0) + 1
    try:
        _put(path, kept)
    except OSError:
        return dict(out, kept=False)
    if state == "old" and not within("told", DAY):
        if not within("woke", WAIT) or (moment - kept["since"] >= LATEST and (kept["wakes"] or 0) >= WAKES):
            if send(EVENT, TITLE, said(sign, moment) + ". The server may have stopped, or the sync may have."):
                kept["told"], out["sent"] = moment, "old"
    elif state == "fresh" and kept["told"] is not None:
        if send(EVENT, TITLE, "The home server is back. Its last sign came %s." % when(sign["at"], moment)):
            kept["told"], out["sent"] = None, "back"
    try:
        _put(path, kept)
    except OSError:
        pass
    return out


def main(argv: Optional[list] = None) -> int:
    ap = argparse.ArgumentParser(description="What this computer knows of the home server's last sign of life.")
    ap.add_argument("--root", help="the workspace (default: the one this script sits in)")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    sign = read(Path(args.root).expanduser() if args.root else HERE.parent.parent)
    if args.json:
        print(json.dumps(sign))
        return 0
    state = sign["state"]
    print({"": "This computer is not a laptop copy, so it watches no home server.",
           "never": "No sign of a home server has come here yet, so nothing warns when it stops."}.get(state)
          or (said(sign) or unknown(sign) or
              ("The home server's last sign came %s." % when(sign["at"]) if state == "fresh" else
               "The home server's last sign came %s. The warning is silent until %s." % (when(sign["at"]), sign["until"]))).rstrip(".") + ".")
    return 0


if __name__ == "__main__":
    sys.exit(main())
