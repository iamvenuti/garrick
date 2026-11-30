#!/usr/bin/env python3
"""view_status.py: which scheduled job is late or failed, and whether the Status tab carries its red dot (#650).

Until 0.88.0 the page (`extras/status/status.py`) judged each job itself while it built the Scheduled jobs card, and the
Status warning came from that judgement, `view_menu.status_warning()` taking rows already judged. The App's menu needs the same
verdict without the page. This module is the one rule: the page calls it to judge each heartbeat, and the helper calls it to
send the verdict in the `status` document. It reads the jobs folder, the launchd agents folder, the check's kept result and
the effort ledger, writes nothing, starts no process and opens no socket. It never imports the jobs extra.

    schedule(timing)                    -> (words, late)    a plist's schedule in words, and how long before a missing run is late
    launchd(agents_folder)              -> {job: SCHED}     the plists that run job.py, with what judging needs of each
    judged(folder, now, sched, running) -> [JUDGED, ...]    one row per heartbeat, and one per plist with no heartbeat yet
    check_facts(root, now)              -> dict | None      the check's kept result as the page holds it (errors, failed, pending)
    refused_today(folder, now)          -> int              the calls the assistant refused in the last day
    verdict(root, folder, now, agents)  -> WARNING          the dot and why: `view_menu.status_warning` over the above

    SCHED   {"schedule": "daily 06:00", "late": timedelta | None, "agent": false, "env": {...}, "plist": "/path",
             "label": "garrick.brief", "about": ""}
    JUDGED  {"name": "brief", "hb": {...}, "when": datetime | None, "olds": [...], "code": 0, "quiet": [...], "words": "daily 06:00",
             "state": "good" | "warning" | "critical" | "none", "status": "ok", "running": false, "steps": [...] | None,
             "heartbeat": true}

Which time it is, which jobs the plists name and where the files are, are arguments: nothing here reads this Mac by itself.
"""
from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

sys.dont_write_bytecode = True

API = 1

EXIT = {0: "ok", 3: "answer incomplete", 4: "could not sign in", 6: "missing connector", 8: "spending cap",
        64: "bad arguments", 75: "skipped, still running", 124: "timed out", 127: "command not found"}
OK_EXITS = (0, 75)
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
# How often a calendar entry fires, by the largest unit it names, and how long without a run before the job counts as late.
PERIODS = (("Month", "yearly", dt.timedelta(days=367)), ("Day", "monthly", dt.timedelta(days=32)),
           ("Weekday", "weekly", dt.timedelta(days=8)), ("Hour", "daily", dt.timedelta(days=2)),
           ("Minute", "hourly", dt.timedelta(hours=3)))

_JOBS = None
_VIEW = None


def _sibling(name: str, key: str):
    import importlib.util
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
    return mod


def _jobs():
    global _JOBS
    if _JOBS is None:
        _JOBS = _sibling("view_jobs.py", "garrick_view_jobs")
    return _JOBS


def _int(entry: dict, key: str) -> Optional[int]:
    try:
        return int(entry[key]) if key in entry else None
    except (TypeError, ValueError):
        return None


def _noun(n: int, one: str) -> str:
    return one if n == 1 else one + "s"


def age(t: dt.datetime, now: dt.datetime) -> str:
    s = (now - t).total_seconds()
    if s < 3600:
        return "%d min ago" % max(1, s // 60)
    if s < 86400 * 2:
        return "%d h ago" % round(s / 3600)
    return "%d days ago" % round(s / 86400)


def schedule(p: dict) -> Tuple[str, Optional[dt.timedelta]]:
    """A launchd job's schedule in words, and how long before a missing run is late: the shortest wait any of its calendar
    entries allows."""
    if "StartInterval" in p:
        secs = _int(p, "StartInterval")
        if not secs or secs <= 0:
            return "schedule not read", None
        m = secs // 60
        return ("every %d min" % m if m < 120 else "every %d h" % (m // 60)), dt.timedelta(seconds=3 * secs)
    cal = p.get("StartCalendarInterval")
    cal = [c for c in (cal if isinstance(cal, list) else [cal]) if isinstance(c, dict)]
    if not cal:
        return "no schedule in its plist", None
    days = "Sun Mon Tue Wed Thu Fri Sat".split()
    words, kinds, late = [], [], None
    for c in cal:
        kind, wait = next(((k, w) for key, k, w in PERIODS if key in c), ("every minute", dt.timedelta(minutes=3)))
        hour, minute = _int(c, "Hour"), _int(c, "Minute") or 0
        clock = "%02d:%02d" % (hour, minute) if hour is not None else "at :%02d" % minute
        day, weekday, month = _int(c, "Day"), _int(c, "Weekday"), _int(c, "Month")
        lead = ("%d %s " % (day or 1, MONTHS[(month - 1) % 12]) if month else "day %d, " % day if day
                else days[weekday % 7] + " " if weekday is not None else "")
        words.append(lead + clock)
        kinds.append(kind)
        late = wait if late is None else min(late, wait)
    prefix = kinds[0] + " " if len(set(kinds)) == 1 else ""
    return prefix + ", ".join(words), late


def launchd(folder: Path) -> Dict[str, dict]:
    """SCHED for each plist in `folder` that runs job.py."""
    out: Dict[str, dict] = {}
    for name, a in _jobs().agents(Path(folder)).items():
        words, late = schedule(a["timing"])
        out[name] = {"schedule": words, "late": late, "agent": a["agent"], "env": a["env"], "plist": a["plist"],
                     "label": a["label"], "about": a["about"]}
    return out


def quiet_exits(env: dict) -> Tuple[int, ...]:
    """Exit codes a job's plist marks as quiet in GARRICK_QUIET_EXITS, comma or space separated."""
    import re
    raw = str((env or {}).get("GARRICK_QUIET_EXITS") or "")
    return tuple(int(w) for w in re.split(r"[\s,]+", raw) if re.fullmatch(r"-?\d+", w))


def idle_limit(env: dict) -> float:
    """The days of idling a job's plist allows (GARRICK_IDLE_DAYS), or job.py's 7."""
    try:
        value = float((env or {}).get("GARRICK_IDLE_DAYS", 7))
    except (TypeError, ValueError):
        return 7.0
    return value if value >= 0 else 7.0


def failed_steps(steps: Optional[List[dict]]) -> str:
    """The steps that failed, in words, as job.py says them: `effort (exit 1)`."""
    return ", ".join("%s (exit %s)" % (x.get("step"), x.get("exit")) for x in steps or []
                     if isinstance(x.get("exit"), int) and x["exit"] != 0)


def lock_held(lock: Path, now: dt.datetime, holder: Optional[Callable] = None) -> bool:
    """Whether a run holds the job's lock now. `holder` is the jobs extra's own rule (`job.holder`), which a caller that has it
    loaded passes: a run whose job.py lives holds its lock whatever the time on it says. Without it, the record in `until`,
    "<until> <pid> [<started>]", holds until that time while its process lives, and a lock without a record counts for three
    hours."""
    import os
    seen = _jobs().lock(Path(lock))
    if not seen["dir"]:
        return False
    if holder is not None:
        try:
            return bool(holder(lock, 3 * 3600)[0])
        except Exception:
            pass
    try:
        if seen["until"] is None:
            raise OSError
        words = seen["until"].split()
        if now.timestamp() >= float(words[0]):
            return False
        if len(words) > 1 and words[1].isdigit():
            try:
                os.kill(int(words[1]), 0)
            except ProcessLookupError:
                return False
            except (PermissionError, OSError):
                return True
        return True
    except (OSError, ValueError, IndexError):
        return seen["mtime"] is not None and now.timestamp() - seen["mtime"] < 3 * 3600


def _beat_state(hb: dict, when: Optional[dt.datetime], now: dt.datetime, sched: Optional[dict]) -> Tuple[str, str, int, set]:
    code = int(hb.get("exit", -1)) if str(hb.get("exit", "")).lstrip("-").isdigit() else -1
    env = sched.get("env", {}) if sched else {}
    # job.py says itself whether the exit was fine (`ok`, `quiet`); an older heartbeat leaves it to the codes and the plist's
    # GARRICK_QUIET_EXITS.
    quiet = set(quiet_exits(env)) | ({code} if hb.get("quiet") is True or (hb.get("ok") is True and code not in OK_EXITS) else set())
    limit = sched["late"] if sched else None
    try:
        idle = int(hb.get("idle_days") or 0)
    except (TypeError, ValueError):
        idle = 0
    if when and limit and now - when > limit:
        state, status = "critical", "late: last ran %s" % age(when, now)
    elif code not in OK_EXITS and code not in quiet:
        reason = hb.get("reason") if isinstance(hb.get("reason"), str) and hb.get("reason") else EXIT.get(code, "failed")
        state, status = "critical", "exit %d: %s" % (code, reason)
    elif (hb["idle"] is True) if isinstance(hb.get("idle"), bool) else (idle and idle >= idle_limit(env)):
        state, status = "warning", "idle %s" % ("%d %s" % (idle, _noun(idle, "day")))
    elif code in OK_EXITS and hb.get("agent") is True and isinstance(hb.get("reason"), str) and hb["reason"]:
        state, status = "warning", hb["reason"]               # exit 0, but the assistant was refused a tool (#567)
    elif code in quiet and code not in OK_EXITS:
        state, status = "good", "ok, exit %d is quiet" % code
    elif hb.get("no_call") is True:
        state, status = "good", "ok, called no assistant"   # fine when there was nothing to do
    else:
        state, status = "good", "ok"
    return state, status, code, quiet


def judged(folder: Path, now: dt.datetime, sched: Dict[str, dict], running: Optional[Callable] = None) -> List[dict]:
    """JUDGED for each heartbeat in the jobs folder, and for each plist with no heartbeat yet, by name. A run whose exit job.py
    calls fine, or whose code the plist lists in GARRICK_QUIET_EXITS, is fine; an idle job is a warning; a job past the time its
    plist allows, or one whose last run failed, or whose run under way has a failed step, is critical. A job of Garrick's that
    ran under an older name is one row under its new name. `running(lock, now)` says whether a run holds a job's lock: the caller's own
    rule (the page's, which has the jobs extra's loaded or not), else `lock_held` with no extra."""
    folder = Path(folder)
    running = running or (lambda lock, at: lock_held(lock, at))
    jobs = _jobs()
    earlier, hidden = jobs.superseded(folder, sched) if folder.is_dir() else ({}, set())
    beats: Dict[str, Tuple[dict, Optional[dt.datetime]]] = {}
    for found in jobs.heartbeats(folder):
        hb, name = found["heartbeat"], found["name"]
        when = None
        try:
            when = dt.datetime.strptime(str(hb.get("finished"))[:19].replace("T", " "), "%Y-%m-%d %H:%M:%S")
        except ValueError:
            pass
        beats[name] = (hb, when)
    for new, olds in earlier.items():             # the newest heartbeat of a renamed job, under its new name
        got = ([beats[new]] if new in beats else []) + [beats[o] for o, cut in olds if o in beats and o in hidden]
        if got:
            beats[new] = max(got, key=lambda b: b[1] or dt.datetime.min)
    out = []
    for name, (hb, when) in sorted(beats.items()):
        if name in hidden:
            continue
        olds = tuple(earlier.get(name, ()))
        entry = sched.get(name)
        state, status, code, quiet = _beat_state(hb, when, now, entry)
        words = entry["schedule"] if entry else "started by a session"
        held = running(folder / (name + ".lock"), now)
        steps = hb["steps"] if isinstance(hb.get("steps"), list) else None
        unrun = [x for x in steps or [] if isinstance(x, dict) and str(x.get("skipped") or "").startswith("not executable")]
        if unrun and state == "good":             # the job is fine, but a step of yours never runs (#276)
            state, status = "warning", "%s skipped: %s" % (unrun[0].get("step"), unrun[0]["skipped"])
        live = jobs.steps_now(folder, name) if held else None
        if live is not None:                      # the nightly building this page mid-run says what failed so far
            steps = live
            if failed_steps(live):
                state, status = "critical", "%s failed in the run under way" % failed_steps(live)
        out.append({"name": name, "hb": hb, "when": when, "olds": olds, "code": code, "quiet": tuple(sorted(quiet)),
                    "words": words, "state": state, "status": status, "running": held, "steps": steps, "heartbeat": True})
    beaten = {j["name"] for j in out}
    for name, plist in sched.items():
        if name not in beaten:
            olds = tuple(earlier.get(name, ()))
            held = running(folder / (name + ".lock"), now)
            live = jobs.steps_now(folder, name) if held else None
            state, status = ("critical", "%s failed in the run under way" % failed_steps(live)) if failed_steps(live) \
                else ("none", "not run yet")
            out.append({"name": name, "hb": {}, "when": None, "olds": olds, "code": None,
                        "quiet": quiet_exits(plist.get("env", {})), "words": plist["schedule"], "state": state,
                        "status": status, "running": held, "steps": live, "heartbeat": False})
    return out


def check_facts(root: Path, now: dt.datetime, store: Optional[Path] = None) -> Optional[dict]:
    """The check's result as the page holds it, from the file a build kept (`System/generated/status.check.json`, or `store`):
    its counts, marked `kept`. None where the workspace has no check.py. Where the file is missing, or is not this workspace's, or
    is from the future, or records a check that did not run, `{"failed": True, "pending": True}`: no result yet, which is no
    warning."""
    root = Path(root)
    if not (root / "System" / "tools" / "check.py").is_file():
        return None
    store = Path(store) if store is not None else root / "System" / "generated" / "status.check.json"
    try:
        data = json.loads(store.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = None
    pending = {"failed": True, "pending": True}
    if not isinstance(data, dict):
        return pending
    try:
        at, result = float(data["at"]), data["result"]
    except (ValueError, KeyError, TypeError):
        return pending
    mine = {str(root)}
    try:
        mine.add(str(root.resolve()))          # the page names the folder it was given, resolved: a link in the path is the same workspace
    except OSError:
        pass
    if data.get("workspace") not in mine or not isinstance(result, dict) or result.get("failed"):
        return pending
    if now.timestamp() < at:
        return pending
    return dict(result, at=at, kept=True)


def refused_today(folder: Path, now: dt.datetime) -> int:
    """How many calls the assistant refused in the last day, from the effort ledger the jobs extra keeps in the jobs folder
    (`ledger.jsonl`). A line that does not read is passed over; none when there is no ledger."""
    path = Path(folder) / "ledger.jsonl"
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return 0
    since = now.timestamp() - 86400
    n = 0
    for line in text.splitlines():
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if isinstance(e, dict) and isinstance(e.get("ts"), (int, float)) and e["ts"] >= since and e.get("refused") \
                and now.timestamp() - e["ts"] < 86400:
            n += 1
    return n


def warning(rows=(), check: Optional[dict] = None, refused: int = 0) -> dict:
    """WARNING: the dot and why. The one rule: a job is critical, or the kept check found errors or failed (and is not still
    pending), or the assistant refused a call today. `rows` are JUDGED rows, or any dicts with a `state`."""
    why = []
    if any(isinstance(j, dict) and j.get("state") == "critical" for j in (rows or ())):
        why.append("job-critical")
    if check:
        if check.get("errors"):
            why.append("check-errors")
        if check.get("failed") and not check.get("pending"):
            why.append("check-failed")
    if refused:
        why.append("refused-today")
    return {"on": bool(why), "why": why}


def verdict(root: Path, folder: Path, now: dt.datetime, agents: Path, holder: Optional[Callable] = None, ledger: bool = False) -> dict:
    """WARNING for a workspace, from the files. `agents` is the launchd agents folder; `holder` the jobs extra's lock rule, where loaded. `ledger` says the jobs extra is
    installed: the effort ledger is read only then, as the page's always was, so a ledger left behind by a removed extra gives no dot."""
    sched = launchd(Path(agents))
    rows = judged(Path(folder), now, sched, lambda lock, at: lock_held(lock, at, holder))
    return warning(rows, check_facts(Path(root), now), refused_today(Path(folder), now) if ledger else 0)
