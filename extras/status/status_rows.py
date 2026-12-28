#!/usr/bin/env python3
"""status_rows.py: *Waiting on you now*, row by row, as data (0.98.0, P7i).

What needs attention (`attention`) and what waits on the user (`needs_you`, `question_needs`): a failed job, an error the check found,
each zone's late actions and follow-ups, a question a wiki asks, the inboxes, files not committed, a newer Garrick, a published file
that drifted. Each row is a dict; its buttons (`buttons`) and its parts (`parts`: late lines, follow-ups) are data too, so the read
helper sends them as they are (`row_said`) and reads no HTML. Until 0.98.0 these were `status.py`'s, and the helper read each row back
from the HTML the page drew. Reads only; writes nothing.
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


def _beside(name: str):
    """A module beside this file, loaded once for this folder. The module that loads this one may hand its own copy in first (status.py
    does, `_GIVEN`), so one load of the extra shares one copy of each reader and of what it keeps."""
    given = globals().get("_GIVEN") or {}
    if name in given:
        return given[name]
    here = Path(__file__).resolve().parent
    key = "garrick_beside_%s_%s" % (name, hashlib.sha1(str(here).encode("utf-8")).hexdigest()[:12])
    mod = sys.modules.get(key)
    if mod is None:
        spec = importlib.util.spec_from_file_location(key, str(here / (name + ".py")))
        mod = importlib.util.module_from_spec(spec)
        sys.modules[key] = mod
        try:
            spec.loader.exec_module(mod)
        except BaseException:
            sys.modules.pop(key, None)
            raise
    return mod


def _take(mod) -> None:
    """Every name of `mod` as a name of this module, so the code moved here from status.py reads as it did there."""
    globals().update({k: v for k, v in vars(mod).items() if not k.startswith("__") and k not in ("_beside", "_take", "_GIVEN")})


if not globals().get("_INCLUDED"):        # status.py runs this file in its own namespace, where these names already are
    _take(_beside("status_reads"))


def inbox_state(ws: Path, now: dt.datetime, folder: Optional[Path] = None) -> Optional[dict]:
    """What the last background run of Process the Inbox left for the page (#634): `running`, `done` or `failed`, with its one
    sentence and its figures for each place, never over two. None for none, for one over a day old, and for a `running` that no
    process holds the run's lock for any more (a run that died)."""
    mod = app_reader()
    data = mod.inbox_run(ws) if mod is not None else None     # the core reads the file (view_app.inbox_run, #650)
    try:
        at = dt.datetime.fromisoformat(str(data.get("at")))
    except (ValueError, AttributeError, TypeError):
        return None
    if data.get("state") not in ("running", "done", "failed") or abs((now - at).total_seconds()) > 86400:
        return None
    if data["state"] == "running":
        try:
            import fcntl
            fd = os.open(str((folder or jobs_dir(None)) / "inbox-run.lock"), os.O_RDWR)
        except (OSError, ImportError):
            return None
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return None                 # nobody holds it: the run is not going
        except OSError:
            pass
        finally:
            os.close(fd)
    return data


def inbox_said(state: dict, only=None) -> str:
    """The run's result sentence for the places in `only` alone (W4): the row lists some places, and shows nothing of another. A
    state from before the sentence was kept by place gives its own, which names none."""
    try:
        import inbox_run
        return inbox_run.sentence(state, None if only is None else set(only))
    except Exception:
        return str(state.get("say") or "")


def inbox_act(state: Optional[dict], ws: Path, only=None) -> Tuple[List[dict], str]:
    """(the row's buttons, its result sentence) for Process the Inbox (#634). The main button starts the background run in the
    Mac app (`inbox-run`); the request button beside it, for a browser only (`webonly`), carries the folder and the phrase for the visible session the app opens when no background assistant is there. While a run
    goes the button waits; a run that failed, or an item that no zone may hold a question about, offers the visible session. Each
    button is data (`BUTTON`), never HTML (0.98.0, P7i)."""
    visible = [{"do": "request", "label": "Process it with my assistant", "phrase": "process the inbox", "folder": str(ws), "cls": "act"}]
    if state and state["state"] == "running":
        return [{"do": "disabled", "label": "Processing\u2026", "cls": "act"}], "Processing the inbox\u2026"
    start = [{"do": "act", "req": {"verb": "inbox-run"}, "label": "Process the Inbox", "say": "Processing the inbox\u2026", "cls": "act apponly"},
             {"do": "request", "label": "Process the Inbox", "phrase": "process the inbox", "folder": str(ws), "cls": "act webonly"}]
    if state is None:
        return start, ""
    said = inbox_said(state, only)
    if state["state"] == "failed":
        return visible, said
    needs = sum(int(v.get("needs") or 0) for v in (state.get("places") or {}).values() if isinstance(v, dict))
    return (visible if needs else start), said       # the sentence already says "1 item needs you", place by place


def attn_need(level: str, line: str, href, **over) -> dict:
    """One line of the attention list, as one thing that waits. A published file that drifted names its own row.
    `over` is what the page knows beyond the line (#559): its kind, its figure, the zone it belongs to, the day it
    began and the button's words. A critical line is Broken; a warning is To do. The button says where it goes."""
    link = href["href"] if isinstance(href, dict) else href
    need = {"kind": "problem" if level == "critical" else "other", "group": "broken" if level == "critical" else "todo",
            "level": level, "zone": "", "text": line, "late": "", "href": link, "tz": "", "count": 1,
            "blank": link.startswith("https://"), "label": "See the details", "go": "See the details"}
    need.update(over)
    if "go" not in over:
        need["go"] = need["label"]
    return need


LATE_LINES = 8        # the late lines one row shows; the rest are on the list its link opens


def due_followups(z: dict) -> List[dict]:
    """The lines of one zone's Todo.md that a follow-up is about: open, waiting on somebody, and their chase day is today or
    past. They show in the Follow-ups row (#603), so Late actions leaves them out and no line shows twice. A due waiting
    line in a thread note stays in Late actions: a follow-up looks at Todo.md alone."""
    return [r for _, rows in z["groups"] for r in rows if r["waiting"] and r["late"] and not r.get("done") and r.get("file") == "Todo.md"]


def late_actions(z: dict) -> List[dict]:
    """The late lines of one zone that Late actions shows: every late line but the ones due_followups() takes."""
    own = {id(r) for r in due_followups(z)}
    return [r for _, rows in z["groups"] for r in rows if r["late"] and id(r) not in own]


def late_need(z: dict, today: dt.date, actions: bool = False) -> dict:
    """One zone's late actions, as one thing that waits: its count, and since when the oldest has been late. It
    belongs to that zone only; nothing here adds one zone to another. With `actions`, the late lines themselves, each
    with its tick and its date (#595), the oldest first, at most LATE_LINES of them. The Waiting on lines whose chase
    day has come are the Follow-ups row's (#603)."""
    mine = late_actions(z)
    oldest = None
    for r in mine:
        if r["when"] is not None and (oldest is None or r["when"] < oldest["when"]):
            oldest = r
    n = len(mine)
    shown = sorted(mine, key=lambda r: (r["when"] or dt.date.max, r["alpha"]))[:LATE_LINES] if actions else []
    return {"kind": "late", "group": "todo", "level": "late", "zone": z["zone"], "count": n,
            "parts": [{"kind": "line", "row": r, "today": today} for r in shown],
            "text": "%d late action%s" % (n, "" if n == 1 else "s"),
            "late": late_said(oldest, today).replace("was due", "oldest was due").replace("to chase", "oldest to chase") if oldest else "",
            "href": "#todolist", "tz": z["zone"], "label": "Open the list", "go": "Open the late actions"}


def short_day(day) -> str:
    """A day as 18 Nov; "" for what is not one."""
    try:
        d = dt.date.fromisoformat(str(day)[:10])
    except ValueError:
        return ""
    return "%d %s" % (d.day, d.strftime("%b"))


def followup_records(z: dict) -> Dict[str, dict]:
    """The zone's follow-up records by line key; {} when there are none or the file does not read."""
    folder = Path(z["file"]).parent if z.get("file") else None
    mod = app_reader()
    found = mod.follow_ups(folder) if folder and mod is not None else {}      # the core reads the file (view_app.follow_ups, #650)
    return {k: v for k, v in found.items() if isinstance(v, dict)}


def chase_days_of(ws: Path, zone: str) -> int:
    """Days *Still waiting* and *Give it a week* move a chase day on: `todo-chase-days` of the check settings, a week
    when it is 0 or not set, so a button always moves the day."""
    mod = app_reader()
    value = (mod.check_settings(ws) if mod is not None else {}).get("todo-chase-days")      # the core reads it (view_app.check_settings, #650)
    value = value.get(zone) if isinstance(value, dict) else value
    return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else 7


def followup_entries(ws: Path, lists: List[dict], link: "Links", today: dt.date) -> Dict[str, List[dict]]:
    """For each zone with a due waiting line, its lines with what a follow-up found: {zone: [{"r": the row, "rec": the
    record, "to": the link to the source's page ("" for none), "href": the page's attributes of that link, "days": days a button
    moves the day on}]}. A record counts only when it is for this very line, which its key says."""
    out: Dict[str, List[dict]] = {}
    for z in lists:
        due = due_followups(z)
        if not due:
            continue
        records = followup_records(z)
        days = chase_days_of(ws, z["zone"])
        entries = []
        for r in sorted(due, key=lambda r: (r["when"] or dt.date.max, r["alpha"])):
            rec = records.get(r["key"]) or {}
            src = rec.get("source") if isinstance(rec.get("source"), str) else ""
            page = Path(os.path.abspath(str(ws / src))) if src and not src.startswith(("/", "..")) and ".." not in Path(src).parts else None
            ok = page is not None and (page == Path(os.path.abspath(str(ws))) or Path(os.path.abspath(str(ws))) in page.parents)
            entries.append({"r": r, "rec": rec, "to": link(page) if ok else "", "href": link.attrs(page) if ok else "", "days": days})
        out[z["zone"]] = entries
    return out


def followup_said(e: dict) -> Tuple[str, str]:
    """(the sentence, the state) of one follow-up line, the state one of delivered, part, none and unlooked."""
    r, rec = e["r"], e["rec"]
    name = (str(rec.get("person") or "").split() or [""])[0]
    line = plain_text(r["text"])
    result = rec.get("result")
    if result in ("delivered", "in part") and rec.get("title"):
        src = "%s, %s" % (rec["title"], short_day(rec.get("date"))) if short_day(rec.get("date")) else str(rec["title"])
        who = name or "They"
        return ("%s %s: \u201c%s\u201d, %s." % (who, "sent it" if result == "delivered" else "sent part of it", line, src),
                "delivered" if result == "delivered" else "part")
    if result == "no sign":
        since = short_day(rec.get("since"))
        return ("No reply%s%s: \u201c%s\u201d." % (" from " + name if name else "", " since " + since if since else "", line), "none")
    when = short_day(r["field"])
    return ("\u201c%s\u201d: chase day %s." % (line, when) if when else "\u201c%s\u201d." % line, "unlooked")


FOLLOW_BUTTONS = {
    "delivered": (("todo-done", "Tick it", True), ("todo-date", "Still waiting", False), ("show", "Show me", False)),
    "part": (("chase", "Chase", True), ("show", "Show me", False), ("todo-date", "Still waiting", False), ("todo-done", "Tick it", False)),
    "none": (("chase", "Chase", True), ("todo-date", "Give it a week", False), ("todo-done", "Tick it", False)),
    "unlooked": (("todo-done", "Tick it", True), ("todo-date", "Give it a week", False)),
}


def followup_need(z: dict, entries: List[dict], today: dt.date) -> dict:
    """One zone's Follow-ups, as one thing that waits: how many lines are due, since when the oldest has been, and the
    lines themselves with their buttons. It belongs to that zone only."""
    n = len(entries)
    oldest = min((e["r"]["when"] for e in entries if e["r"]["when"]), default=None)
    return {"kind": "followups", "group": "todo", "level": "late", "zone": z["zone"], "count": n,
            "parts": [{"kind": "followup", "entry": e, "today": today} for e in entries],
            "text": "%d follow-up%s" % (n, "" if n == 1 else "s"),
            "late": "oldest chase day was %s" % day_said(oldest, today) if oldest else "",
            "href": "#todolist", "tz": z["zone"], "label": "Open the list", "go": "Open the follow-ups"}


def needs_you(attn: List[tuple], lists: List[dict], today: dt.date, detail: Optional[Dict[str, dict]] = None,
              actions: bool = False, followups: Optional[Dict[str, List[dict]]] = None) -> List[dict]:
    """What waits on the user, apart from the sessions that wait for an answer (the card draws those live):
    what failed first, then each zone's late actions, then the warnings. The lead sentence counts these and the
    sessions; the card lists them, in the same order, so the two always agree. `detail` is what the build knows
    of a line beyond its text (job_need, the inbox count, a repository's files), keyed by that text."""
    detail = detail or {}
    out = [attn_need(k, t, h, **detail.get(t, {})) for k, t, h in attn if k == "critical"]
    followups = followups or {}
    for z in lists:
        if late_actions(z):
            out.append(late_need(z, today, actions))
        if followups.get(z["zone"]):
            out.append(followup_need(z, followups[z["zone"]], today))      # each zone's Follow-ups row follows its Late actions (#603)
    # The Context queue owns the check's warnings, one finding at a time (#595): they are no row here. An error stays.
    out += [attn_need(k, t, h, **detail.get(t, {})) for k, t, h in attn if k != "critical" and detail.get(t, {}).get("kind") != "warnings"]
    return out


def day_name(d: dt.date) -> str:
    """A date as a day: Fri 13 Nov."""
    return "%s %d %s" % (d.strftime("%a"), d.day, d.strftime("%b"))


UPDATE_JOBS = ("gr-update",)
TRY_AGAIN = {"do": "try-update", "label": "Try again", "cls": "act apponly"}       # runs the update again: Settings' update section (#595)


COMMIT_AGE = dt.timedelta(days=30)     # changes older than this are never committed from the page (#595)
COMMIT_MOST = 50                       # the most files one commit from the page may name


def bounded_ready(ws: Optional[Path] = None) -> bool:
    """Whether the engine beside this file has the bounded commit page_action.py's `commit-files` calls (#592). A cheap
    look at its text, with nothing imported: without it the row keeps its link as its only button."""
    try:
        text = Path(__file__).with_name("engine.py").read_text(encoding="utf-8")
    except OSError:
        return False
    return "def run_bounded(" in text and "def undo_bounded(" in text


def commit_row(ws: Path, r: dict, now: dt.datetime) -> dict:
    """What the row of a repository with changes not committed adds (#595). A zone's repository, whose files are all
    changed, not in conflict, no more than COMMIT_MOST of them and none of them changed longer ago than COMMIT_AGE, gets
    *Commit them*, which names the files and the zone and nothing else. A change older than that says the files may
    belong in .gitignore and offers *Show me* first. Any other repository (the workspace's, the wikis') keeps its link."""
    folder = Path(r["folder"])
    if not (folder.parent.name == "Zones" and folder.parent.parent == ws):
        return {}
    since = r.get("since")
    if since and now - since > COMMIT_AGE:
        return {"label": "Show me", "text": "%d file%s not committed; they may belong in .gitignore" % (r["dirty"], "" if r["dirty"] == 1 else "s")}
    files = [path for path, kinds in r["changes"]]
    where = folder.relative_to(ws).as_posix()        # `commit-files` takes workspace-relative paths, the zone's folder first
    named = ["%s/%s" % (where, f) for f in files]
    if not files or len(files) > COMMIT_MOST or any("conflicted" in kinds for _, kinds in r["changes"]) or not bounded_ready(ws):
        return {}
    return {"buttons": [{"do": "commit", "label": "Commit them", "cls": "act apponly", "zone": r["name"], "files": named}]}


def job_need(j: dict) -> dict:
    """A failed job, in plain words (#559): its title, why in a few words, and the day it began to fail. The button
    goes to the log. A job that did not run on time says so and since when it last ran."""
    since = "since %s" % day_name(j["since"]) if j.get("since") else ""
    again = [TRY_AGAIN] if j.get("garrick") and str(j.get("name")) in UPDATE_JOBS else []     # Garrick's own update job, and nothing else (#595)
    if str(j["status"]).startswith("late"):
        return {"kind": "job", "text": "%s did not run on time" % j["title"],
                "late": "last ran %s" % day_name(j["when"].date()) if j.get("when") else "", "label": "See the log"}
    why = step_reason(j.get("steps")) if "failed in the run under way" in str(j["status"]) else ""
    why = why or j.get("reason") or ("it exited with code %d" % j["code"] if isinstance(j.get("code"), int) and j["code"] > 0 else "it did not finish")
    return dict({"kind": "job", "text": "%s failed: %s" % (j["title"], why), "late": since, "label": "See the log"}, **({"buttons": again} if again else {}))


# ---- Waiting on you now > questions (#503) ----------------------------------------------
# A question Garrick asked is a file in the `Needs you` folder of the work it blocks. It is a row of Waiting on you now in
# its own zone, with a button for each answer and *Not now*; both go through page_action.py's `answer` and `later`. Each
# row is one zone's, and nothing here adds one zone to another.
QUESTION_ASK = 200


def question_need(q: dict, today: dt.date) -> dict:
    """One question as one thing that waits: what it asks, one button for each answer it lists, *Not now*, and a link to
    the threads. An answer in the user's own words is the assistant's: the row offers the listed answers only."""
    own = q["own"].casefold()
    ask = q["ask"] if len(q["ask"]) <= QUESTION_ASK else q["ask"][:QUESTION_ASK - 1].rstrip() + "\u2026"
    attrs = [["data-q", q["file"]], ["data-qz", q["zone"]]]

    def act(req, label, say):
        return {"do": "act", "req": req, "label": label, "say": say, "cls": "act apponly", "attrs": attrs}
    if q.get("intake"):                     # a question an unattended inbox run asked, in the zone's own Needs you folder (#634)
        buttons = [act({"verb": "intake-answer", "zone": q["zone"], "file": q["file"], "label": label}, label, "Filing it\u2026")
                   for label in q["options"] if label.casefold() != own]
        buttons.append(act({"verb": "intake-answer", "zone": q["zone"], "file": q["file"], "label": "Not now"}, "Not now",
                           "Putting it off until tomorrow\u2026"))
    else:
        buttons = [act({"verb": "answer", "zone": q["zone"], "file": q["file"], "label": label}, label, "Noting: %s\u2026" % label)
                   for label in q["options"] if label.casefold() != own]
        buttons.append(act({"verb": "later", "zone": q["zone"], "file": q["file"]}, "Not now", "Putting it off until tomorrow\u2026"))
    return {"kind": "question", "group": "todo", "level": "warning", "zone": q["zone"], "count": 1,
            "text": ask if q.get("intake") else "%s: %s" % (q["work"], ask), "late": "asked %s" % day_said(q["asked"], today) if q["asked"] else "",
            "href": "#threads", "tz": "", "label": "Open the threads", "go": "Open the threads", "buttons": buttons, "q": q["file"]}


def question_needs(ws: Path, today: dt.date, model: Optional[dict] = None) -> List[dict]:
    """Every zone's open questions as rows, oldest first within the zone, zones in their order. The view model finds
    the questions (view.zone_questions); this draws each as a row."""
    model = model or view_model(ws, ("questions",), today)
    out: List[dict] = []
    for z in (model or {}).get("zones", []):
        out += [question_need(dict(q, asked=as_date(q["asked"])), today) for q in z.get("questions", [])]
    return out


def server_said(ws: Path, now: dt.datetime) -> str:
    """On a laptop copy, the words for a home server that left no sign of life for longer than the limit (#931), by the workspace's
    server_sign.py, as check.py and the notice say them; "" on any other computer, for any other state, and on any fault."""
    src = ws / "System" / "tools" / "server_sign.py"
    try:
        if not src.is_file():
            return ""
        spec = importlib.util.spec_from_file_location("garrick_status_server_sign", str(src))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod.said(mod.read(ws, now), now)
    except Exception:
        return ""


# What to do about an old sign, under its row; finding_kinds.py says the same in Context's closed line.
SERVER_TODO = ("The server may have stopped, or the sync may have. Look at the server first, then at the sync.",
               "For a planned stop, ask your assistant to keep this quiet until a day you name.")


def attention(ws: Path, now: dt.datetime, C: Optional[dict], J: List[dict], L: Optional[dict], IB, R: List[dict], link: "Links") -> Tuple[List[tuple], Dict[str, dict]]:
    """What needs attention, worst first: the attention list (level, line, link) and what the Overview's rows know of each line beyond its
    text (#559), by that text. Moved out of build() (0.96.0, P6a) so the read helper builds *Waiting on you now* with the page's own code:
    the page and the helper cannot give different rows."""
    mine = getattr(status_reader(), "yours", None)
    C = mine(ws, C) if mine is not None else C      # what stands in Context's closed line is in no count of what needs the user (#970)
    attn = []
    detail: Dict[str, dict] = {}               # what the Overview's rows know of a line beyond its text (#559), by that text
    check_age = kept_said(C, now)              # a kept result's counts say how old they are, wherever they show (#298)
    of_kept = " (%s)" % (check_age[:1].lower() + check_age[1:]) if check_age else ""
    if C and C.get("pending"):
        attn.append(("warning", "No check result yet", "#checks"))
        detail["No check result yet"] = {"label": "See the check"}
    elif C and C.get("failed"):
        attn.append(("critical", "The check did not run", "#checks"))
        detail["The check did not run"] = {"label": "See the check"}
    elif C and C.get("errors"):
        said_errors = "The check found %d error%s%s" % (C["errors"], "" if C["errors"] == 1 else "s", of_kept)
        attn.append(("critical", said_errors, "#checks"))
        detail[said_errors] = {"kind": "errors", "count": C["errors"], "label": "See the errors"}
    for j in J:
        if j["state"] == "critical":
            line = "%s: %s" % (j["name"], j["status"])
            attn.append(("critical", line, "#jobs"))
            detail[line] = job_need(j)
    server = server_said(ws, now)
    if server:
        attn.append(("warning", server, "#waiting-now"))    # amber: the server may run and the sync have stopped
        # No link: the check's finding is in Context's closed line, which says that nothing needs the user. The row says what to do itself.
        detail[server] = {"label": "", "parts": [{"kind": "note", "text": t} for t in SERVER_TODO]}
    if L:
        stopped: Dict[str, int] = {}          # one line per job, however many calls it lost
        capped_ask: Dict[str, int] = {}       # and one per cap of Ask's own, named (#294)
        for e in L["refused_today"]:
            job = str(e.get("job") or "a job")
            if L.get("ask_job") and job == L["ask_job"]:
                cap = ask_cap(e.get("refused"))
                capped_ask[cap] = capped_ask.get(cap, 0) + 1
                continue
            stopped[job] = stopped.get(job, 0) + 1
        for job, n in stopped.items():
            attn.append(("critical", "The spending cap stopped %s%s" % (job, "" if n == 1 else " %d times in 24 hours" % n), "#calls"))
        for cap, n in capped_ask.items():
            attn.append(("critical", ask_cap_stopped(cap, n), "#calls"))
        for tk, tt, th in attn:
            if th == "#calls" and tt not in detail:
                detail[tt] = {"label": "See the calls"}
        over: Dict[str, int] = {}
        for e in L["over_budget"]:
            over[str(e.get("job") or "a job")] = over.get(str(e.get("job") or "a job"), 0) + 1
        for job, n in over.items():
            attn.append(("critical", "A call by %s stopped at its per-call budget%s" % (job, "" if n == 1 else ", %d times in 24 hours" % n), "#calls"))
        if L["deny"] is None:
            attn.append(("critical", "The deny list for scheduled calls, headless-settings.json, is missing, does not read or has lost a core entry", "#calls"))
        for job, d in sorted(L["by"].items()):
            hit = sorted(t for t in d["denied"] if denied_by_list(t, L["deny"]))
            if hit:
                attn.append(("critical", "%s tried a tool the deny list forbids: %s" % (job, ", ".join(hit)), "#calls"))
    waiting = sum(n for _, _, n in IB)
    if waiting:
        # One row in Waiting on you now (#593): the zones whose inbox holds items in its zone column, Process the Inbox as
        # its button, a link to the first of those inboxes beside it. The count is the whole-workspace figure the lead shows.
        said_inbox = "%d item%s waiting in the inboxes" % (waiting, "" if waiting == 1 else "s")
        full = [(name, f) for name, f, n in IB if n]
        # A row that names several zones links each one's own inbox, read from the row's own list of zones, so no link points at a
        # zone the row does not name (W4). With one zone the link is that inbox, as it was; with several, the attention list's own
        # link is the card, since no single inbox is the row.
        attn.append(("warning", said_inbox, link(full[0][1]) if len(full) == 1 else "#waiting-now"))
        inbox_buttons, inbox_said_text = inbox_act(inbox_state(ws, now), ws, [name for name, _ in full])
        detail[said_inbox] = {"kind": "inbox", "count": waiting, "label": "Open the inbox", "zone": ", ".join(name for name, _ in full),
                              "buttons": inbox_buttons, "late": inbox_said_text,
                              "links": [(name, link(f)) for name, f in full] if len(full) > 1 else []}
    if C and C.get("warnings"):
        said_warn = "The check found %d warning%s%s" % (C["warnings"], "" if C["warnings"] == 1 else "s", of_kept)
        attn.append(("warning", said_warn, "#checks"))
        detail[said_warn] = {"kind": "warnings", "count": C["warnings"], "label": "See the warnings"}
    for j in J:
        if j["idle"]:
            line = "%s: %s" % (j["name"], j["status"])
            attn.append(("warning", line, "#jobs"))
            detail[line] = {"text": "%s has done nothing for a while" % j["title"], "label": "See the log"}
    for r in R:
        if r["dirty"] and r.get("since") and now - r["since"] > STALE_CHANGES:
            line = "%s: %s, the oldest changed %s" % (r["name"], say_files(r["dirty"]), age(r["since"], now))
            attn.append(("warning", line, "#repos"))
            # the zone in its column, never in the sentence (#559)
            detail[line] = {"kind": "files", "count": r["dirty"], "zone": r["name"], "tz": "", "label": "See the changes",
                            "text": "%d file%s not committed" % (r["dirty"], "" if r["dirty"] == 1 else "s"),
                            "late": "oldest changed %s" % age(r["since"], now)}
            detail[line].update(commit_row(ws, r, now))
    notice = release_notice(ws)
    if notice:
        attn.append(("warning", notice[0], notice[1]))
        detail[notice[0]] = {"label": "See the release notes"}
    for f in drifted(ws):
        # a drift row leads to the row of its project, or of the thread the file is in, and offers Show both (#323)
        go = {"row": row_anchor(f["zone"], f["project"], f["thread"]), "up": row_anchor(f["zone"], f["project"])}
        attn.append(("warning", f["text"], {"href": "#" + go["row"], "go": go,
                                            "reveal": {"zone": f["zone"], "project": f["project"], "thread": f["ledger"],
                                                       "file": f["file"]} if f["both"] else None}))
        detail[f["text"]] = {"label": "See the file"}
    attn.sort(key=lambda a: a[0] != "critical")
    return attn, detail


# ---- the rows as the app reads them (0.98.0, P7i) ---------------------------------------
# What the read helper sends for each row of *Waiting on you now*: its group, level, words, zone, how late, its parts (late lines,
# follow-ups) and its buttons, each with what it does. Until 0.98.0 the helper drew each row with the page's `need_row` and read the
# HTML back (`live.read_need`); now it reads the row's data, and the words and requests are the same. A button for a browser only
# (`webonly`) is no button here, as the app never showed one.
#
#     BUTTON  {"do": "act", "req": {...}, "say": "...", "label", "cls", "attrs": [[name, value], ...]}   a request for page_action.py
#             {"do": "commit", "zone", "files", "label", "cls"}            Commit them: page_action.py's commit-files
#             {"do": "try-update", "label", "cls"}                          Try again: Settings' update section
#             {"do": "request", "phrase", "folder", "label", "cls"}         hands a request to the assistant (the inbox row)
#             {"do": "disabled", "label", "cls"}                            a button that waits
#     PART    {"kind": "line", "row": a Todo line, "today"}  |  {"kind": "followup", "entry": a follow-up entry, "today"}
#             {"kind": "note", "text"}                                      words under the row, in the app's main text colour
NEED_LEVEL = {"critical": "crit", "warning": "warn", "late": "crit"}       # the icon's class each level draws with
FOLLOW_SAY = {"chase": "Preparing the follow-up\u2026", "todo-done": "Ticking it\u2026", "todo-date": "Moving the day on\u2026"}


def said(s: str) -> str:
    """Words as the app gives them: one space between words, none before a stop or a closing quote, none after an opening one."""
    s = re.sub(r"\s+", " ", str(s or ""))
    s = re.sub(r" ([,.;:!?)\u201d]|['\u2019]s\b)", r"\1", s)
    s = re.sub(r"([(\u201c\u2018]) ", r"\1", s)
    return s.strip()


def md_words(text: str) -> List[str]:
    """The words a line of Markdown shows, piece by piece, as guide.py renders it (`md_inline`): a link's text, never its address."""
    from html.parser import HTMLParser
    out: List[str] = []

    class Words(HTMLParser):
        def handle_data(self, data):
            out.append(data)
    p = Words(convert_charrefs=True)
    p.feed(md_inline(text))
    p.close()
    return out


def line_said(r: dict, today: dt.date) -> str:
    """One late line of a row, in words: its thread, its text, and what the page said under it (priority, also in, in the thread
    note, how late, waiting for the server). Its tick and its date are the line's own controls, not buttons of the row."""
    name = r["label"] or ("thread?" if r["unsure"] else "")
    words = [name] + md_words(r["text"])
    if r["priority"] in ("\U0001f53a", "\u23eb"):
        words.append("%s priority" % ("highest" if r["priority"] == "\U0001f53a" else "high"))
    if r["also"]:
        words.append("also in %d more" % len(r["also"]))
    if r["file"] != "Todo.md":
        words.append("in the thread note")
    if r["late"] and r["when"] is not None:
        words.append(late_said(r, today))
    waits = r.get("waits") or ""
    if waits:
        words.append("%s, waits for the server" % ("reopened" if waits == "todo-undo" else "ticked"))
    return said(" ".join(w for w in words if w.strip()))


def button_said(b: dict, kind: str) -> Optional[dict]:
    """One button, as the app reads it: its label, whether it is a lesser one (`alt`), and what it does. None for a browser's own."""
    cls = str(b.get("cls") or "").split()
    if "webonly" in cls:
        return None
    out = {"label": said(b["label"]), "alt": "alt" in cls}
    do = b.get("do")
    if kind == "inbox":
        out["inbox"] = True                       # the app's Process the Inbox, whatever the button
    elif do == "act":
        out.update(req=json.loads(json.dumps(b["req"])), say=b.get("say", ""))
    elif do == "commit":
        if b.get("files"):
            out.update(req={"verb": "commit-files", "zone": b["zone"], "files": list(b["files"])}, say="Committing\u2026")
    elif do == "try-update":
        out["settings"] = "about"
    return out


def part_said(p: dict) -> dict:
    """One part of a row: a note or a late line (no button of its own), or a follow-up, with the buttons its state offers."""
    if p["kind"] == "note":
        return {"kind": "note", "text": said(p["text"]), "buttons": []}
    if p["kind"] == "line":
        return {"kind": "line", "text": line_said(p["row"], p["today"]), "buttons": []}
    e, today = p["entry"], p["today"]
    r = e["r"]
    text, state = followup_said(e)
    moved = (today + dt.timedelta(days=e["days"])).isoformat()
    buttons = []
    for verb, label, main in FOLLOW_BUTTONS[state]:
        if verb == "show":
            if e.get("to"):
                buttons.append({"label": label, "alt": True, "nav": True, "href": e["to"]})
            continue
        req = {"verb": verb, "zone": r["zone"], "file": r["file"], "key": r["key"]}
        if verb == "todo-date":
            req["date"] = moved
        buttons.append({"label": label, "alt": not main, "req": req, "say": FOLLOW_SAY[verb]})
    return {"kind": "followup", "text": said(text), "buttons": buttons}


def row_said(n: dict, zones=()) -> dict:
    """One thing that waits, as the app reads it: `kind`, `group` (broken or todo), `level` (the icon's class), `text`, `zone`, `late`,
    `nz` (the zone whose view shows it, "" for every view), `parts` and `buttons`: the row's own buttons first, then its links (one
    for each inbox a row of several names, else the one to where the item lives, a lesser one when the row has buttons or parts; none
    for a row with an empty `label`)."""
    kind = n.get("kind", "")
    zone = n.get("zone") or ""
    buttons = [x for x in (button_said(b, kind) for b in n.get("buttons") or []) if x is not None]
    links = n.get("links") or []
    if len(links) > 1:
        gos = [("Open the %s inbox" % name, href, True, "") for name, href in links]
    elif not n["label"]:
        gos = []                                  # a row that says all there is to say links nowhere
    else:
        gos = [(n["label"], n["href"], bool(n.get("buttons") or n.get("parts")), n.get("tz") or "")]
    for label, href, alt, tz in gos:
        buttons.append(dict({"label": said(label), "alt": alt, "nav": True, "href": href}, **({"tz": tz} if tz else {})))
    return {"kind": kind, "group": "broken" if n.get("group") == "broken" else "todo", "level": NEED_LEVEL[n["level"]],
            "text": said(n["text"]), "zone": said(zone), "late": said(n["late"]), "nz": zone if zone in zones else "",
            "parts": [part_said(p) for p in n.get("parts") or []], "buttons": buttons}
