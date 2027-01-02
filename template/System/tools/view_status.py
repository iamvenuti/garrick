#!/usr/bin/env python3
"""view_status.py: which scheduled job is late or failed, and whether the Status tab carries its red dot (#650).

Until 0.88.0 the page (`extras/status/status.py`) judged each job itself while it built the Scheduled jobs card, and the
Status warning came from that judgement, `view_menu.status_warning()` taking rows already judged. The App's menu needs the same
verdict without the page. This module is the one rule: the helper calls it to judge each heartbeat and to send the verdict in
the `status` document (no page is built since 0.98.0). It reads the jobs folder, the launchd agents folder, the check's kept result and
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

The Status document (0.93.1, T1): `document(...)` is what the app draws the Status tab from, in the page's own words. It reads the same
things the page's Status tab reads for itself, now in the core: the jobs (`job_rows`), the check's kept result and the findings the page can
explain (`check_card`), the assistant's calls from the effort ledger (`calls_card`), the repositories and the wikis from the view model
(`repo_rows`, `wiki_rows`). The jobs extra's `agent` module, the finding's explanation and the title's plain words are arguments, never
imported here. Nothing is written.

    document(root, folder, now, agents, ...) -> {"api": 1, "readable": true, "now": ISO, "warning": WARNING, "jobs": JOBS, "calls": CALLS | null,
                                                "check": CHECK | null, "repos": [REPO, ...], "wikis": [WIKI, ...], "look": LOOK, "left": [...]}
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
        words = entry["schedule"] if entry else "started by fetch" if hb.get("started_by") == "fetch" else "started by a session"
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


def yours(root: Path, facts: Optional[dict]) -> Optional[dict]:
    """The check's result with only what needs the user in its counts (#970): while Garrick tidies by itself, a finding that Context keeps in
    its closed line, or that a tidy-up is for, is in no count that says so. A wall, a check that stopped before its end, and
    anything the core has no words for, counts; and with the setting `tidy` on `ask`, or no list of findings, the counts are the check's own."""
    found = (facts or {}).get("findings")
    if not isinstance(found, list):
        return facts
    try:
        if _sibling("view_settings.py", "garrick_view_settings").tidy(Path(root)) != "auto":
            return facts
        table, less = _sibling("finding_kinds.py", "garrick_finding_kinds"), {"error": 0, "warning": 0}
        for f in found:
            item = dict(f, kind="judgment") if isinstance(f, dict) else {}
            if item.get("severity") in less and table.known(item) and not table.asked(item) and not table.said_of(item).startswith(table.STOPPED):
                less[item["severity"]] += 1
        return dict(facts, errors=max(int(facts.get("errors") or 0) - less["error"], 0), warnings=max(int(facts.get("warnings") or 0) - less["warning"], 0))
    except Exception:
        return facts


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
    return warning(rows, yours(root, check_facts(Path(root), now)), refused_today(Path(folder), now) if ledger else 0)


# --------------------------------------------------------------------------- the Status document (0.93.1, T1)

DAYS = 14                     # the days a job's strip and the cost chart show
GARRICK_LABELS = ("garrick.", "gr-")
GARRICK_PREFIX = "gr-"
STALE_CHANGES = dt.timedelta(hours=24)       # uncommitted for longer than this is raised
REPO_LIST_CAP = 30            # paths shown per kind; the count above stays exact
CHANGE_KINDS = (("conflicted", "conflicted"), ("staged", "staged"), ("unstaged", "not staged"), ("untracked", "untracked"))
# Status in words (#551): the only five the page says, by the state they stand for.
PILL_WORDS = {"good": "Fine", "look": "Look soon", "late": "Late", "act": "Act now", "wait": "Waiting"}
STATE_PILL = {"good": "good", "warning": "look", "critical": "act", "none": "wait"}
LEFT = ("release notice",)    # what the page's Status tab shows that this document does not carry: the newer-Garrick notice (a drifted file is in `drift`)


def garrick_job(label: Optional[str], name: Optional[str] = None) -> bool:
    """Whether a job is one of those Garrick ships: its launchd label starts with one of GARRICK_LABELS; a job with no plist is Garrick's only when
    its name has Garrick's prefix."""
    if label:
        return str(label).startswith(GARRICK_LABELS)
    return bool(name) and str(name).startswith(GARRICK_PREFIX)


def job_title(name: str, hb: dict, env: Optional[dict] = None) -> str:
    """A job's plain name: the `title` job.py wrote into the heartbeat, else the plist's GARRICK_JOB_TITLE, else the name without `gr-`."""
    import re
    for given in ((hb or {}).get("title"), (env or {}).get("GARRICK_JOB_TITLE")):
        if isinstance(given, str) and given.strip():
            return given.strip()[:60]
    base = name[3:] if name.startswith("gr-") and len(name) > 3 else name
    base = re.sub(r"[-_]+", " ", base).strip()
    return base[:1].upper() + base[1:] if base else name


def job_say(state: str, status: str, code) -> Tuple[str, str]:
    """What a job's status cell says beside its pill, and its tooltip (#565): a fine job says nothing; a failure says its reason once."""
    if state == "good":
        if status == "ok":
            return "", ""
        if status.startswith("ok, exit "):
            return "", "Exit %d counts as fine for this job." % code
        if status == "ok, called no assistant":
            return "", "It called no assistant: there was nothing to do."
    prefix = "exit %d: " % code if isinstance(code, int) else None
    if state == "critical" and prefix and status.startswith(prefix):
        reason = status[len(prefix):]
        if reason in ("it exited with code %d" % code, "failed"):
            return "exit %d" % code, ""
        return reason, "Exit %d" % code
    return status, ""


def day_cells(runs: list, now: dt.datetime, quiet: Tuple[int, ...] = ()) -> List[Tuple[str, str]]:
    """One cell per day, oldest first, coloured by how the day ended: red when its last run failed or most runs did, amber when it failed and
    recovered. A run that exited with one of the job's quiet codes counts as fine."""
    fine = set(OK_EXITS) | set(quiet)

    def ok(r):
        return r[1] in fine or (len(r) > 2 and bool(r[2]))
    out = []
    for i in range(DAYS - 1, -1, -1):
        day = (now - dt.timedelta(days=i)).date()
        rs = sorted((r for r in runs if r[0].date() == day), key=lambda r: r[0])
        bad = [r for r in rs if not ok(r)]
        if not rs:
            out.append(("none", "%s \u00b7 no run" % day.strftime("%a %d %b")))
            continue
        ended_bad = not ok(rs[-1])
        state = "critical" if ended_bad or len(bad) * 2 > len(rs) else "warning" if bad else "good"
        tip = "%s \u00b7 %d run%s" % (day.strftime("%a %d %b"), len(rs), "" if len(rs) == 1 else "s")
        if bad:
            codes = sorted({r[1] for r in bad})
            tip += " \u00b7 %d failed (exit %s)%s" % (len(bad), ", ".join(map(str, codes)), "" if ended_bad else " \u00b7 recovered")
        else:
            held = sorted({r[1] for r in rs if ok(r) and r[1] not in OK_EXITS})
            tip += " \u00b7 all ok" + (" (exit %s is quiet)" % ", ".join(map(str, held)) if held else "")
        out.append((state, tip))
    return out


def history(folder: Path, name: str, now: dt.datetime, earlier: Tuple[Tuple[str, float], ...] = ()) -> List[Tuple[dt.datetime, int, bool]]:
    """(when, exit, quiet) for each run the job's logs record in the last DAYS days, and those of the names it ran under before."""
    since = (now - dt.timedelta(days=DAYS)).isoformat()
    return [(dt.datetime.strptime(w, "%Y-%m-%d %H:%M:%S"), c, q) for w, c, q in _jobs().runs(Path(folder), name, since, earlier)]


def _panel(row: dict, folder: Path, olds, runs: list) -> dict:
    """What a job's name opens below its row: what it does, its schedule, its label, whether it calls the assistant, its last runs, the steps of
    its last run and the end of its log."""
    facts = [["Schedule", row["schedule"]]]
    if row.get("label"):
        facts.append(["Label", row["label"]])
    if row.get("agent") is not None:
        facts.append(["Assistant", "calls it" if row["agent"] else "not called"])
    quiet = tuple(row["quiet_codes"])
    last = []
    for w, c, q in sorted(runs, key=lambda r: r[0], reverse=True)[:5]:
        last.append([w.strftime("%a %d %b %H:%M"), "ok" if c == 0 else "skipped" if c == 75 else "exit %d, quiet" % c if q or c in quiet else "exit %d" % c])
    steps = [[str(x.get("step")), "skipped: %s" % x["skipped"] if x.get("skipped") else "ok" if x.get("exit") == 0 else "exit %s" % x.get("exit")]
             for x in row.get("steps") or [] if isinstance(x, dict)]
    log = Path(folder) / _jobs().log_name(Path(folder), row["name"], olds)
    return {"about": row.get("about") or "", "facts": facts, "steps": steps, "runs": last, "log": _jobs().log_tail(log), "log_file": str(log), "days": DAYS}


def job_rows(folder: Path, now: dt.datetime, sched: Dict[str, dict], running: Optional[Callable] = None) -> List[dict]:
    """One JOB row for each job, as the page's Scheduled jobs card draws it: its name, schedule, last run, status word and one cell per day.

        JOB  {"name": "brief", "title": "Brief", "garrick": true, "about": "", "schedule": "daily 06:00", "state": "good" | ..., "pill": "good" | "look" | "late" | "act" | "wait",
              "word": "Fine", "status": "ok", "say": "", "tip": "", "last": "2 h ago" | "never", "when": ISO | null, "took": 3 | null, "running": false,
              "ok": true, "strip": [{"state": "good", "tip": "Sat 12 Dec \u00b7 1 run \u00b7 all ok"}, ...], "run": {"verb": "run", "job": "brief"} | null,
              "panel": {"about": "", "facts": [[k, v]], "steps": [[step, said]], "runs": [[when, said]], "log": [line], "log_file": "/path/to/brief.log", "days": 14}}"""
    folder = Path(folder)
    out = []
    for r in judged(folder, now, sched, running):
        name, hb, when, olds, state, status = r["name"], r["hb"], r["when"], r["olds"], r["state"], r["status"]
        entry = sched.get(name)
        facts = {"label": (entry or {}).get("label"), "about": (entry or {}).get("about", ""), "agent": (entry or {}).get("agent")}
        if not r["heartbeat"]:
            say, tip, code, seconds, title = status, "", None, None, job_title(name, {}, (entry or {}).get("env", {}))
        else:
            code, env = r["code"], (entry or {}).get("env", {})
            say, tip = job_say(state, status, code)
            seconds, title = hb.get("seconds"), job_title(name, hb, env)
        runs = history(folder, name, now, olds)
        base = {"name": name, "schedule": r["words"], "label": facts["label"], "agent": facts["agent"], "about": facts["about"], "steps": r["steps"],
                "quiet_codes": list(r["quiet"])}
        word_key = "late" if status.startswith("late") else STATE_PILL.get(state, state)
        said = "running now" if r["running"] else say
        shown_tip = "Last run: " + status if r["running"] else ("%s (%s)" % (say, tip) if tip and len(say) > 28 else say if len(say) > 28 else tip)
        out.append({"name": name, "title": title, "garrick": garrick_job(facts["label"], name), "about": facts["about"], "schedule": r["words"],
                    "state": state, "pill": word_key, "word": PILL_WORDS[word_key], "status": status, "say": said, "tip": shown_tip,
                    "last": age(when, now) if when else "never", "when": when.isoformat(timespec="seconds") if when else None,
                    "took": seconds if isinstance(seconds, (int, float)) and not isinstance(seconds, bool) else None, "running": bool(r["running"]),
                    "ok": state in ("good", "none"), "idle": bool(r["heartbeat"] and state == "warning" and status.startswith("idle")),
                    "strip": [{"state": st, "tip": t} for st, t in day_cells(runs, now, tuple(r["quiet"]))],
                    "run": {"verb": "run", "job": name} if name in sched and not r["running"] else None,
                    "panel": _panel(base, folder, olds, runs)})
    return sorted(out, key=lambda j: j["name"].casefold())


# What the Scheduled jobs card says where Garrick's backup or nightly job is not there (#1057): information, with no colour, badge or notice.
ADD_JOBS = 'say "set up scheduled jobs" to your assistant.'
JOBS_MISSING = {
    (True, True): "Garrick runs no backup and no nightly check on this Mac. Both are optional. To add them, " + ADD_JOBS,
    (True, False): "Garrick runs no backup on this Mac. It is optional. To add it, " + ADD_JOBS,
    (False, True): "Garrick runs no nightly check on this Mac. It is optional. To add it, " + ADD_JOBS,
}
NO_JOBS = "No scheduled jobs found."
NO_JOBS_HIDDEN = "No scheduled jobs"        # after *Not now*, which hides both forms of the text for good


def jobs_note(root: Path, sched: Dict[str, dict]) -> dict:
    """What the card says beside its rows: {"note": the text, or "", "offer": whether *Not now* goes with it, "empty": the line of a card with no
    job}. The backup and the nightly job are the two that count, as launchd holds them (a plist of Garrick's in the agents folder); the user's
    own jobs never do. A laptop copy says nothing of it, since no job may run there."""
    quiet = {"note": "", "offer": False, "empty": NO_JOBS}
    try:
        if _sibling("machine.py", "garrick_view_machine").role() == "roaming":
            return quiet
    except Exception:
        return quiet
    try:
        settings = json.loads(Path(root).joinpath("System", "garrick-settings.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        settings = {}
    except (OSError, ValueError):
        return quiet
    if not isinstance(settings, dict):
        return quiet
    if settings.get("jobs-note") == "hidden":
        return {"note": "", "offer": False, "empty": NO_JOBS_HIDDEN}
    old = _jobs().RENAMED_JOBS          # a job still under its name from before 0.49.0 runs all the same
    there = {old.get(name, name) for name, entry in sched.items() if garrick_job(entry.get("label"), name)}
    text = JOBS_MISSING.get(("gr-backup" not in there, "gr-nightly" not in there), "")
    return {"note": text, "offer": bool(text), "empty": NO_JOBS}


def jobs_card(rows: List[dict]) -> dict:
    """The jobs for the card: Garrick's and the user's, and the figure in its heading (`failed`, `late`: a job critical and not late is failed)."""
    behind = sum(1 for j in rows if j["state"] == "critical" and j["status"].startswith("late"))
    failed = sum(1 for j in rows if j["state"] == "critical") - behind
    return {"present": bool(rows), "failed": failed, "late": behind, "garrick": [j for j in rows if j["garrick"]], "yours": [j for j in rows if not j["garrick"]]}


def kept_said(check: Optional[dict], now: dt.datetime) -> str:
    """How old a kept check result is, in the card's words: "" where the build ran the check."""
    if not (check and check.get("kept")):
        return ""
    return "As the check found it %s" % age(dt.datetime.fromtimestamp(check["at"]), now)


def _counted(n: int, one: str) -> str:
    return "%d %s" % (n, _noun(n, one))


def plain_md(s: str) -> str:
    """A line of the page's Markdown as a reader sees it: a code span, bold and italic marks, and a link or a wiki link as their text."""
    import re
    s = re.sub(r"`+([^`]*)`+", r"\1", s)
    s = re.sub(r"!\[([^\]]*)\]\([^)]*\)", r"\1", s)
    s = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", s)
    s = re.sub(r"\[\[([^\]|]*\|)?([^\]]*)\]\]", lambda m: m.group(2).rsplit("/", 1)[-1], s)
    s = re.sub(r"\*\*([^*]+)\*\*", r"\1", s)
    return re.sub(r"(?<![\w*])\*([^*\n]+)\*(?![\w*])", r"\1", s)


def check_card(root: Path, now: dt.datetime, explain: Optional[Callable] = None, found: Optional[list] = None) -> Optional[dict]:
    """The check's card: its counts, the kept result's age, and the errors the page can explain, each with its Fix where there is one.

        CHECK  {"present": true, "state": "found" | "clear" | "pending" | "failed", "errors": 0, "warnings": 0, "meta": "2 errors \u00b7 1 warning", "kept": "" | "As the check found it 3 h ago", "at": null | 1.7e9 (when the kept result was made),
                "words": "" | "No check result yet. ..." | "The check did not run. ...", "findings": [FINDING, ...]}
        FINDING {"path": "Zones/Work/Acme/Acme.md", "shown": "Acme.md", "what": "...", "fix": "...", "say": "wrap", "fixed_by": "..." | null, "zone": "Work" | null, "file": "Acme/Acme.md" | null,
                 "request": {"verb": "fix", "zone": "Work", "file": "Acme/Acme.md"} | null}

    `explain(finding) -> {"what", "fix", "say", "fixed_by"} | None` is the page's own explanation of an error finding (its table and Nurture's mechanical fix): where
    it is not given, no finding is listed. `found`, where given, replaces the findings of the kept result."""
    import re
    facts = check_facts(Path(root), now)
    if facts is None:
        return None
    errors, warnings = int(facts.get("errors") or 0), int(facts.get("warnings") or 0)
    pending, failed = bool(facts.get("pending")), bool(facts.get("failed"))
    meta = " \u00b7 ".join(_counted(n, w) for n, w in ((errors, "error"), (warnings, "warning")) if n)
    if failed and not pending:
        state, words, meta = "failed", "The check did not run. Run python3 System/tools/check.py to see why.", "did not run"
    elif pending:
        state, words, meta = "pending", "No check result yet. A build by hand, on schedule or by the app runs the check and keeps it.", "no result yet"
    else:
        state, words = ("found" if meta else "clear"), ""
    said = kept_said(facts, now)
    said = said + "; a build by hand or on schedule runs it again." if said else ""
    listed = []
    if explain is not None and state in ("found", "clear"):
        for f in (found if found is not None else facts.get("findings")) or []:
            if not isinstance(f, dict) or f.get("severity") != "error":
                continue
            path = re.sub(r":\d+$", "", str(f.get("path") or ""))
            got = explain(f)
            if not path or not got:
                continue
            zone = re.match(r"Zones/([^/]+)/(.+)$", path)
            fixed = got.get("fixed_by")
            listed.append({"path": path, "shown": got.get("shown") or path, "what": plain_md(got["what"]), "fix": plain_md(fixed if fixed and zone else got["fix"]),
                           "say": got.get("say") or "", "fixed_by": plain_md(fixed) if fixed else None, "zone": zone.group(1) if zone else None, "file": zone.group(2) if zone else None,
                           "request": {"verb": "fix", "zone": zone.group(1), "file": zone.group(2)} if fixed and zone else None})
    return {"present": True, "state": state, "errors": errors, "warnings": warnings, "meta": meta, "kept": said, "at": facts.get("at") if facts.get("kept") else None,
            "words": words, "findings": listed[:60]}


def _read_caps(agent, sched: Dict[str, dict]):
    defaults = dict(getattr(agent, "DEFAULT_CAPS", None) or {"calls_day": 48, "calls_hour": 12, "cost_day": 20.0})
    keys = (("calls_day", "GARRICK_CAP_CALLS_DAY"), ("calls_hour", "GARRICK_CAP_CALLS_HOUR"), ("cost_day", "GARRICK_CAP_COST_DAY"))

    def read(env):
        out = {}
        for key, var in keys:
            try:
                out[key] = float(env.get(var, defaults[key]))
            except (TypeError, ValueError):
                out[key] = float(defaults[key])
        return out
    return keys, read


def caps_in_use(agent, sched: Dict[str, dict]) -> Tuple[Dict[str, float], str]:
    """The caps the assistant's calls run under, and where they were read: the lowest of the plists of the jobs that call the assistant, else agent.py's."""
    import os
    keys, read = _read_caps(agent, sched)
    calling = sorted(name for name, j in sched.items() if j.get("agent"))
    if calling:
        each = [read(sched[name]["env"]) for name in calling]
        caps = {key: min([c[key] for c in each if c[key]] or [0.0]) for key, _ in keys}
        if len(calling) == 1:
            return caps, "Caps from the launchd plist of %s." % calling[0]
        return caps, "Caps from the launchd plists of %s; where they differ, the lowest." % (", ".join(calling[:-1]) + " and " + calling[-1])
    if any(var in os.environ for _, var in keys):
        return agent.caps(), "Caps from the GARRICK_CAP_* settings the page was built with; a scheduled job may run under others."
    return agent.caps(), "Caps are agent.py's defaults; a job that sets GARRICK_CAP_* runs under its own."


def call_budget(agent, sched: Dict[str, dict]) -> float:
    """What one Claude call may spend before it is stopped (GARRICK_MAX_CALL_USD, the lowest of the calling jobs' plists, or agent.py's default); 0 is no budget."""
    import os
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


def call_cost(d: dict) -> str:
    """A job's Cost cell: its spend, never $0.00 for calls that recorded none; a spend that holds an estimate carries a tilde."""
    if d["unknown"] and d["unknown"] == d["calls"]:
        return "unknown"
    text = "%s$%.2f" % ("~" if d["estimated"] else "", d["cost"])
    return text + " + %d unknown" % d["unknown"] if d["unknown"] else text


def _meter(value: float, cap: float, label: str, right: str, tip: str = "") -> dict:
    pct = 0 if not cap else min(100.0, value / cap * 100)
    return {"label": label, "right": right, "pct": round(pct, 1), "kind": "critical" if pct >= 90 else "warning" if pct >= 70 else "", "tip": tip}


def _dash(n) -> str:
    """A count, or an en dash for zero, so the one row that is not 0 stands out (#755)."""
    return str(n) if n else "\u2013"


def calls_card(agent, folder: Path, now: dt.datetime, sched: Dict[str, dict]) -> Optional[dict]:
    """The Assistant calls card as 0.89.0 cut it down (#755): the meters, the cost chart, and one line for each job with its calls, cost and failed runs.
    No refused tools, no turns, no capped column. None where there is no jobs extra or no ledger.

        CALLS  {"meters": [METER], "per_call": "$5 max" | "no cap", "chart": CHART, "rows": [ROW], "empty": false}
        METER  {"label": "Job calls, last 24 h", "right": "3 / 48", "pct": 6.3, "kind": "" | "warning" | "critical", "tip": "..."}
        CHART  {"title": "Cost per day, last 14 days", "enough": true, "since": "since 3 Dec", "days": [{"date": ISO, "day": "Sat 12 Dec", "n": 2, "cost": 0.4, "tip": "...", "height": 12.5, "label": "$0.40" | ""}]}
        ROW    {"job": "brief", "calls": "3" | "\u2013", "cost": "$0.20", "failed": "\u2013", "ok": true}"""
    folder = Path(folder)
    path = folder / "ledger.jsonl"
    if agent is None or not path.is_file():
        return None
    entries = agent.read_ledger(path, now.timestamp(), DAYS * 24)
    caps, caps_from = caps_in_use(agent, sched)
    calls = [e for e in entries if not e.get("refused")]
    ask = getattr(agent, "ASK", None) if hasattr(agent, "cap_reached") else None
    jobs = [e for e in calls if ask is None or e.get("job") != ask]
    day = [e for e in jobs if now.timestamp() - e["ts"] < 86400]
    hour = [e for e in jobs if now.timestamp() - e["ts"] < 3600]
    earlier, _ = _jobs().superseded(folder, sched)
    was = {old: (new, cut) for new, olds in earlier.items() for old, cut in olds}

    def whose(e: dict) -> str:
        name = e.get("job", "?")
        new, cut = was.get(name, (None, 0))
        return new if new and e["ts"] < cut else name
    by: Dict[str, dict] = {}
    for e in entries:
        j = by.setdefault(whose(e), {"calls": 0, "cost": 0.0, "failed": 0, "refused": 0, "denied": set(), "unknown": 0, "estimated": 0})
        if e.get("refused"):
            j["refused"] += 1
            continue
        j["calls"] += 1
        j["cost"] += float(e.get("cost_usd") or 0)
        j["unknown"] += 1 if e.get("cost_usd") is None else 0
        j["estimated"] += 1 if e.get("estimated") and e.get("cost_usd") is not None else 0
        j["failed"] += 1 if e.get("exit") and e.get("subtype") != "stopped" else 0
        j["denied"] |= set(e.get("denied") or [])
    per_day: Dict[dt.date, list] = {}
    for e in calls:
        d = dt.datetime.fromtimestamp(e["ts"]).date()
        c = per_day.setdefault(d, [0, 0.0])
        c[0] += 1
        c[1] += float(e.get("cost_usd") or 0)
    days = [(now.date() - dt.timedelta(days=i)) for i in range(DAYS - 1, -1, -1)]
    series = [(d,) + tuple(per_day.get(d, (0, 0.0))) for d in days]

    def against(text, cap, unit=""):
        return "%s / %s%g" % (text, unit, cap) if cap else "%s, no cap" % text
    cost_day = sum(float(e.get("cost_usd") or 0) for e in day)
    jobs_word = "Job calls" if ask else "Calls"
    meters = [_meter(len(day), caps["calls_day"], jobs_word + ", last 24 h", against("%d" % len(day), caps["calls_day"]), caps_from),
              _meter(len(hour), caps["calls_hour"], jobs_word + ", last hour", against("%d" % len(hour), caps["calls_hour"]), caps_from),
              _meter(cost_day, caps["cost_day"], ("Job cost" if ask else "Cost") + ", last 24 h", against("$%.2f" % cost_day, caps["cost_day"], "$"), caps_from)]
    if ask and any(e.get("job") == ask for e in entries):
        mine = [e for e in calls if e.get("job") == ask]
        a_day = [e for e in mine if now.timestamp() - e["ts"] < 86400]
        a_hour = [e for e in mine if now.timestamp() - e["ts"] < 3600]
        a_cost = sum(float(e.get("cost_usd") or 0) for e in a_day)
        k = agent.caps(ask)
        import os
        named = any(var in os.environ for var in agent.CAP_VARS[ask].values())
        a_from = ("Ask's own caps, from the GARRICK_CAP_ASK_* settings the page was built with; the app may run under others." if named
                  else "Ask's own caps, agent.py's defaults; GARRICK_CAP_ASK_* in the app's environment changes them.")
        meters += [_meter(len(a_hour), k["calls_hour"], "Ask, last hour", against("%d" % len(a_hour), k["calls_hour"]), a_from),
                   _meter(len(a_day), k["calls_day"], "Ask, last 24 h", against("%d" % len(a_day), k["calls_day"]), a_from),
                   _meter(a_cost, k["cost_day"], "Ask cost, last 24 h", against("$%.2f" % a_cost, k["cost_day"], "$"), a_from)]
    budget = call_budget(agent, sched)
    enough = sum(1 for _, n, _ in series if n) >= 3
    if enough:
        top = max(c for _, _, c in series) or 1.0
        last = max(i for i, (_, n, _) in enumerate(series) if n)
        cols = [{"date": d.isoformat(), "day": d.strftime("%a %d %b"), "n": n, "cost": round(c, 4),
                 "tip": "%s \u00b7 %d call%s \u00b7 $%.2f" % (d.strftime("%a %d %b"), n, "" if n == 1 else "s", c), "height": round(c / top * 100, 1),
                 "label": "$%.2f" % c if i == last else "", "tick": d.strftime("%d")} for i, (d, n, c) in enumerate(series)]
        began = None
    else:
        began = dt.datetime.fromtimestamp(entries[0]["ts"]) if entries else None
        cols = []
    since = ("since %s" % began.strftime("%d %b").lstrip("0")) if began else "from the first call"
    rows = [{"job": job, "calls": _dash(d["calls"]), "cost": call_cost(d), "failed": _dash(d["failed"]),
             "ok": not (d["denied"] or d["failed"] or d["refused"])} for job, d in sorted(by.items(), key=lambda kv: (-kv[1]["cost"], kv[0]))]
    return {"meters": meters, "per_call": "$%g max" % budget if budget else "no cap",
            "chart": {"title": "Cost per day, last %d days" % DAYS, "enough": enough, "since": since, "days": cols},
            "rows": rows, "empty": not rows}


def say_files(n: int) -> str:
    return "1 changed file" if n == 1 else "%d changed files" % n


def say_kinds(changes) -> str:
    """"2 staged, 5 not staged, 5 untracked": what a repository's changed files are."""
    counts = [(sum(1 for _, ks in changes if k in ks), label) for k, label in CHANGE_KINDS]
    return ", ".join("%d %s" % (n, label) for n, label in counts if n)


def repo_rows(model: Optional[dict], now: dt.datetime) -> List[dict]:
    """The Repositories card's rows from the view model's `repos` part: each repository's name, whether it needs a look, what changed and when.

        REPO  {"name": "Work", "ok": true, "pill": "good" | "look" | "wait", "word": "Fine", "said": "all committed" | "3 changed files" | "could not be read", "tip": "last commit 2 h ago; ...",
               "dirty": 3, "groups": [{"label": "Staged", "n": 2, "paths": [...], "more": 0}], "folder": "Zones/Work"}"""
    out = []
    for r in (model or {}).get("repos", []):
        day = lambda x: dt.datetime.fromisoformat(x) if x else None  # noqa: E731
        since, last = day(r.get("since")), day(r.get("last"))
        changes = [(p, tuple(k)) for p, k in r.get("changes", [])]
        long_wait = bool(r["dirty"] and since and now - since > STALE_CHANGES)
        warn = bool(r.get("unread") or long_wait)
        pill = "look" if warn else "good" if not r["dirty"] else "wait"
        tip = ("git status failed or took over 30 seconds, so its changes are not known" if r.get("unread") else
               "; ".join(x for x in ("last commit " + (age(last, now) if last else "never"), say_kinds(changes),
                                     "the oldest change made " + age(since, now) if r["dirty"] and since else "") if x))
        groups = []
        for kind, label in CHANGE_KINDS:
            paths = [path for path, ks in changes if kind in ks]
            if paths:
                groups.append({"label": label[:1].upper() + label[1:], "n": len(paths), "paths": paths[:REPO_LIST_CAP], "more": max(0, len(paths) - REPO_LIST_CAP)})
        out.append({"name": r["name"], "ok": not warn, "pill": pill, "word": PILL_WORDS[pill],
                    "said": "could not be read" if r.get("unread") else say_files(r["dirty"]) if r["dirty"] else "all committed",
                    "tip": tip, "dirty": r["dirty"], "groups": groups, "folder": r.get("folder") or ""})
    return out


def wiki_rows(model: Optional[dict], plain: Optional[Callable] = None) -> List[dict]:
    """The Wikis card's rows from the view model's `wikis` part: each wiki's name and its newest entry in words.

        WIKI  {"name": "Meetings", "newest": "12 Nov 2026 \u00b7 Weekly review" | "nothing logged yet" | "log not read", "when": ISO | null, "title": "Weekly review",
               "log": "Wikis/Meetings/wiki/log.md" | "", "page": "Wikis/Meetings/wiki/sources/review.md" | "", "ok": false where the log does not read}     # the two links the page's card has, as paths in the workspace"""
    out = []
    for w in (model or {}).get("wikis", []):
        log = str(w.get("log") or "")
        if not w.get("when"):
            out.append({"name": w["name"], "newest": "log not read" if w.get("unread") else "nothing logged yet", "when": None, "title": "", "log": log, "page": "",
                        "ok": not w.get("unread")})
            continue
        title = (plain(w["title"]) if plain is not None and w.get("markdown") else w["title"])
        title = title[:100] + ("\u2026" if len(title) > 100 else "")
        try:
            day = dt.date.fromisoformat(str(w["when"])[:10])
        except ValueError:
            day = None
        said = ("%d %s %d" % (day.day, day.strftime("%b"), day.year)) if day else ""
        page = "/".join(str(x) for x in (w.get("folder"), w.get("page")) if x) if w.get("page") else ""        # the page's own: folder and page, from the workspace
        out.append({"name": w["name"], "newest": "%s \u00b7 %s" % (said, title), "when": day.isoformat() if day else None, "title": title, "log": log, "page": page, "ok": True})
    return out


# What stops the tab from saying "All good." beside the cards (#1074): what Garrick could not read, or cannot know from this computer.
CHECK_OLD = dt.timedelta(hours=26)      # the app runs the check each hour and the nightly job each night: an older result is no word on today
LOOK_LAPTOP = "This computer is a laptop copy. The scheduled jobs run on the home server, so Garrick cannot tell from here how they went."
LOOK_ROLE = "Garrick could not read this computer's role, so it cannot tell where the scheduled jobs run."


def _unread_jobs(folder: Path, agents: Path) -> int:
    """How many job records and schedules are there and do not read: the reader of the rows passes over each of them, so no row says it."""
    import plistlib
    n = 0
    for place, pattern in ((Path(folder), "*.heartbeat.json"), (Path(agents), "*.plist")):
        try:
            files = sorted(place.glob(pattern)) if place.is_dir() else []
        except OSError:
            n += 1
            continue
        for f in files:
            if pattern == "*.plist" and not f.name.startswith(GARRICK_LABELS):
                continue                                    # another program's own schedule is not Garrick's to read
            try:
                got = plistlib.loads(f.read_bytes()) if pattern == "*.plist" else json.loads(f.read_text(encoding="utf-8"))
                n += 0 if isinstance(got, dict) else 1
            except Exception:
                n += 1
    return n


def look(root: Path, folder: Path, now: dt.datetime, agents: Path, check: Optional[dict], errors: bool, model: Optional[dict]) -> dict:
    """What the tab needs before it may say "All good." (#1074): when Garrick looked, and a line for each thing it cannot tell.

        LOOK  {"at": ISO, "lines": [{"id": "laptop" | "role" | "records" | "repos" | "wikis" | "check" | "check-old" | "check-errors", "text": "..."}, ...]}

    The rows that need attention are on their cards and in no line. A `check` line is for a tab with no Checks card. The app says "All good." only
    beside a LOOK with no line, so a document without one (an older core's) never does."""
    lines = []

    def say(key, text):
        lines.append({"id": key, "text": text})
    try:
        if _sibling("machine.py", "garrick_view_machine").role() == "roaming":
            say("laptop", LOOK_LAPTOP)
    except Exception:
        say("role", LOOK_ROLE)
    unread = _unread_jobs(folder, agents)
    if unread:
        say("records", "Garrick could not read the record of %s, so it cannot tell how %s went." % (_counted(unread, "job"), "it" if unread == 1 else "they"))
    for part, name in (("repos", "repositories"), ("wikis", "wikis")):
        if not isinstance((model or {}).get(part), list):
            say(part, "Garrick could not read the %s." % name)
    if check is None:
        say("check", "This workspace has no check, so Garrick cannot tell if something in it is wrong.")
    elif check["state"] in ("pending", "failed"):
        say("check", check["words"])
    else:
        if errors:
            say("check-errors", "The check found errors. They are on the Context tab.")
        if check.get("at") is not None and now - dt.datetime.fromtimestamp(check["at"]) > CHECK_OLD:
            say("check-old", "The check last ran %s, so Garrick cannot tell what changed since." % age(dt.datetime.fromtimestamp(check["at"]), now))
    return {"at": now.isoformat(timespec="seconds"), "lines": lines}


def drift_rows(found: Optional[List[dict]]) -> List[dict]:
    """The drifted published files the page lists above its Repositories card, from the page's own `drifted()` rows: each one's sentence and, when drift.json names both
    copies, the four names Show both sends (the page's `reveal`). Only those fields, only text.

        DRIFT  {"text": "Acme Review: Offer.docx: the shared copy changed on 3 Nov, after the copy here (1 Nov)", "reveal": {"zone", "project", "thread", "file"} | null}"""
    out = []
    for f in found or []:
        if not isinstance(f, dict) or not isinstance(f.get("text"), str):
            continue
        reveal = {k: str(f.get(k) or "") for k in ("zone", "project", "ledger", "file")} if f.get("both") else None
        out.append({"text": f["text"], "reveal": {"zone": reveal["zone"], "project": reveal["project"], "thread": reveal["ledger"], "file": reveal["file"]} if reveal else None})
    return out


def document(root: Path, folder: Path, now: dt.datetime, agents: Path, holder: Optional[Callable] = None, agent=None, model: Optional[dict] = None,
             explain: Optional[Callable] = None, plain: Optional[Callable] = None, ledger: Optional[bool] = None, drifted: Optional[List[dict]] = None,
             fresh: Optional[Callable] = None) -> dict:
    """The Status document: what the app draws the Status tab from. `agents` is the launchd agents folder; `holder` the jobs extra's lock rule; `agent` the jobs
    extra's agent module (the caps and the ledger's reader), None without the extra; `model` the view model's `repos` and `wikis` parts; `explain` the page's
    explanation of an error finding; `plain` the page's plain words for a Markdown title; `drifted` the page's `drifted()` rows, for the published files that differ from their shared copy. A part that cannot be read is empty, never made up.

    `fresh()`, where given, is called once before anything is read: the reader drops what `explain` kept from an earlier build (what Nurture knows is read again, so *Fix* is offered
    from what it knows now). A fault anywhere in the build is the document that says it cannot be read (`readable: false`, the page's tab comes back), never the last good one
    left on screen as the current one: the fault is written to the error stream, once, with its traceback."""
    if fresh is not None:
        try:
            fresh()
        except Exception:
            pass
    try:
        return _document(root, folder, now, agents, holder, agent, model, explain, plain, ledger, drifted)
    except Exception:
        import sys
        import traceback
        traceback.print_exc(file=sys.stderr)
        return {"api": API, "readable": False, "left": ["jobs", "calls", "check", "repositories", "wikis"]}


def release_from(root: Path, now: dt.datetime) -> str:
    """The day an old installed release is from while nobody looks for newer ones, else "" (view_settings.old_since, #1081)."""
    try:
        return _sibling("view_settings.py", "garrick_view_settings_for_status").release_from(root, now.date())
    except Exception:
        return ""


def _document(root: Path, folder: Path, now: dt.datetime, agents: Path, holder: Optional[Callable], agent, model: Optional[dict], explain: Optional[Callable],
              plain: Optional[Callable], ledger: Optional[bool], drifted: Optional[List[dict]]) -> dict:
    root, folder = Path(root), Path(folder)
    sched = launchd(Path(agents))
    rows = job_rows(folder, now, sched, lambda lock, at: lock_held(lock, at, holder))
    check = check_card(root, now, explain)
    refused = refused_today(folder, now) if (agent is not None if ledger is None else ledger) else 0
    warn = warning(rows, yours(root, check_facts(root, now)), refused)
    return {"api": API, "readable": True, "now": now.isoformat(timespec="seconds"),
            "warning": warn, "look": look(root, folder, now, agents, check, "check-errors" in warn["why"], model), "jobs": dict(jobs_card(rows), **jobs_note(root, sched)),
            "calls": calls_card(agent, folder, now, sched) if agent is not None else None, "check": check,
            "repos": repo_rows(model, now), "wikis": wiki_rows(model, plain), "drift": drift_rows(drifted), "left": list(LEFT),
            "from": release_from(root, now)}
