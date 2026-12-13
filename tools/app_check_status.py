"""App cases of the Status tab the app draws (0.93.1, T2): the jobs, the assistant's calls, the check with its *Fix*, the repositories and the wikis, read from the helper's
`status` document, and the request each button sends.

tools/app_check.py attaches them: `attach(names)` hands this file its helpers and adds the cases to CASES. Each case feeds the app a `status` document of its own (the shape
of the core's `view_status.document`, which tests/test_contract_status.py holds to the page's own Status tab value by value; invented names only), chooses the tab, and reads
what the app says it holds (the drive's `status`) and where each named view is drawn (`statusmarks`): no accessibility read and no pointer, so a case needs only a window. A
press is the one a click sends: the request goes through the one owner of what is in flight, and the bridge records it as the page's own would have sent it.

Every case runs at the window's least width and at 1280, light and dark. With APP_CHECK_STATUS_SHOTS set to a folder, the first case saves "Status - <theme> - 1280.png" there.
"""
import json
import os
import re
import time
from pathlib import Path

A = None          # tools/app_check.py, as the run loaded it
LEAST = 840       # windowWidthLeast in StatusApp.swift
SIZES = (LEAST, 1280)
SHOTS = {"dir": os.environ.get("APP_CHECK_STATUS_SHOTS")}
NOW = "2026-12-05T10:00:00"


class _Names:
    """The names of tools/app_check.py, read as attributes whichever way the file was loaded."""

    def __init__(self, names):
        self._names = names

    def __getattr__(self, name):
        try:
            return self._names[name]
        except KeyError:
            raise AttributeError(name)


def attach(names):
    global A
    A = _Names(names)
    names["CASES"].extend((name, case) for name, case in CASES)


def need_screen():
    """A window is judged only with the lid open: a case that cannot be judged says so and counts as run, never as a pass."""
    import subprocess
    try:
        out = subprocess.run("ioreg -r -k AppleClamshellState -d 4 | grep AppleClamshellState", shell=True, capture_output=True, text=True, timeout=20).stdout
    except (OSError, subprocess.SubprocessError):
        return
    if "Yes" in out:
        raise A.Cannot("not run: lid closed (a window is not judged with the lid shut)")


# ---- the document the app is fed ----------------------------------------------------------------------------------------

def strip(*states):
    """Fourteen cells, oldest first: the states given are the last ones, the rest are days with no run."""
    cells = [{"state": "none", "tip": "day %d · no run" % i} for i in range(14 - len(states))]
    return cells + [{"state": s, "tip": "day %d · %s" % (14 - len(states) + i, "1 run · all ok" if s == "good" else "1 run · 1 failed (exit 1)")} for i, s in enumerate(states)]


def job(name, garrick=False, ok=True, word="Fine", pill="good", say="", tip="", last="3 h ago", took=12, run=True, schedule="daily 06:00", cells=("good", "good", "good")):
    return {"name": name, "title": name.title(), "garrick": garrick, "about": "", "schedule": schedule, "state": "good" if ok else "critical", "pill": pill, "word": word,
            "status": say or "ok", "say": say, "tip": tip, "last": last, "when": NOW, "took": took, "running": False, "ok": ok, "idle": False, "strip": strip(*cells),
            "run": {"verb": "run", "job": name} if run else None,
            "panel": {"about": "Sends the morning note to Acme.", "facts": [["Schedule", schedule], ["Command", "System/tools/%s.py" % name]], "steps": [],
                      "runs": [["Fri 04 Dec 06:00", "ok"]], "log": ["===== 2026-12-04 06:00:00  %s  exit 0  (12s)" % name], "days": 14}}


def calls(zero=True):
    days = [{"date": "2026-11-%02d" % (22 + i), "day": "d%d" % i, "n": 2 + i % 3, "cost": 0.3 + i / 10, "tip": "day %d · %d calls · $%.2f" % (i, 2 + i % 3, 0.3 + i / 10),
             "height": 20 + (i * 5) % 70, "label": "$%.2f" % (0.3 + i / 10) if i == 13 else "", "tick": "%02d" % (i + 1)} for i in range(14)]
    return {"meters": [{"label": "Job calls, last 24 h", "right": "9 / 48", "pct": 18.8, "kind": "", "tip": "Caps from the launchd plists of brief; where they differ, the lowest."},
                       {"label": "Job calls, last hour", "right": "2 / 12", "pct": 16.7, "kind": "", "tip": ""},
                       {"label": "Job cost, last 24 h", "right": "$18.40 / $20", "pct": 92.0, "kind": "warning", "tip": ""},
                       {"label": "Ask, last hour", "right": "1 / 12", "pct": 8.3, "kind": "", "tip": ""}],
            "per_call": "$5 max", "chart": {"title": "Cost per day, last 14 days", "enough": True, "since": "from the first call", "days": days},
            "rows": [{"job": "acme-export", "calls": "6", "cost": "$12.10", "failed": "3", "ok": False},
                     {"job": "birch-and-co-weekly-digest", "calls": "3", "cost": "$6.30", "failed": "–" if zero else "0", "ok": True},
                     {"job": "brief", "calls": "–" if zero else "0", "cost": "unknown", "failed": "–", "ok": True}], "empty": False}


def finding(path, fixable=True):
    zone, rest = path.split("/", 2)[1], path.split("/", 2)[2]
    return {"path": path, "shown": rest.rsplit("/", 1)[-1], "what": "The thread is done but its note has no Outcome block.",
            "fix": "Move the block under State of play." if fixable else "Add an Outcome block by hand.", "say": "wrap", "fixed_by": "Move it." if fixable else None, "zone": zone, "file": rest,
            "request": {"verb": "fix", "zone": zone, "file": rest} if fixable else None}


def doc(failed=1, check=None, repos=None, wikis=None, jobs=None, **over):
    garrick = [job("brief", garrick=True), job("digest", garrick=True, cells=("good", "warning", "good"))]
    yours = jobs if jobs is not None else [job("acme-export", ok=False, word="Act now", pill="act", say="failed (exit 1)", tip="Failed (exit 1) at 06:00", cells=("good", "critical", "critical"), took=44)]
    body = {"api": 1, "readable": True, "now": NOW, "warning": {"on": bool(failed), "why": ["job-critical"] if failed else []},
            "jobs": {"present": True, "failed": failed, "late": 0, "garrick": garrick, "yours": yours},
            "calls": calls(),
            "check": check if check is not None else {"present": True, "state": "found", "errors": 2, "warnings": 1, "meta": "2 errors · 1 warning",
                                                      "kept": "As the check found it 20 days ago; a build by hand or on schedule runs it again.", "words": "",
                                                      "findings": [finding("Zones/Work/Acme Review/Threads/Pricing/Pricing.md"), finding("Zones/Work/Birch Entry/Birch Entry.md", fixable=False)]},
            "repos": repos if repos is not None else [{"name": "Work", "ok": False, "pill": "look", "word": "Look soon", "said": "3 changed files", "tip": "last commit 30 h ago", "dirty": 3,
                                                       "groups": [{"label": "Staged", "n": 2, "paths": ["Todo.md", "Acme Review/Acme Review.md"], "more": 0}, {"label": "Untracked", "n": 1, "paths": ["notes.md"], "more": 0}],
                                                       "folder": "Zones/Work"},
                                                      {"name": "Personal", "ok": True, "pill": "good", "word": "Fine", "said": "all committed", "tip": "last commit 2 h ago", "dirty": 0, "groups": [], "folder": "Zones/Personal"}],
            "wikis": wikis if wikis is not None else [{"name": "Meetings", "newest": "18 Nov 2026 · Acme kick-off", "when": "2026-11-18", "title": "Acme kick-off"},
                                                      {"name": "Knowledge", "newest": "nothing logged yet", "when": None, "title": ""}],
            "left": ["notices"]}
    body.update(over)
    return body


# ---- what a person does ---------------------------------------------------------------------------------------------------

def feed(d, body, **kw):
    """The status document as the helper would send it. The helper's own is passed over while a case runs, so a case's stays."""
    A.native_ready(d)
    d.ask("statusfeed", frozen=True, forced=False, doc=body, **kw)
    d.ask("statusact", do="tab")


def state(d):
    return d.ask("status")


def marks(d):
    got = d.ask("statusmarks")
    assert "marks" in got, "the app drew no Status tab: %s" % got
    return {m["ident"]: m for m in got["marks"]}, got


def size(d, width, dark):
    d.ask("size", width=1280, height=800, dark=False)       # always from the wide window, as a window pulled narrower comes to it
    d.ask("size", width=width, height=800, dark=dark)
    time.sleep(0.8)


def at_each_size(d, check, shot=None):
    """`check(marks, got)` at the least width and at 1280, light and dark."""
    for width in SIZES:
        for dark in (False, True):
            size(d, width, dark)
            end = time.time() + 10
            while time.time() < end and not state(d)["shown"]:
                time.sleep(0.2)
            m, got = marks(d)
            assert state(d)["shown"], "the Status tab is not shown at %d (%s)" % (width, "dark" if dark else "light")
            check(m, got)
            held_inside(m, got, width)
            if shot and SHOTS["dir"] and width == 1280:
                shoot(d, dark)
    size(d, 1280, False)


def held_inside(m, got, width):
    """No named view draws past the pane's sides, and no job name or schedule is taller than one line."""
    out = [(i, round(v["left"]), round(v["width"])) for i, v in m.items() if v["width"] > 0 and (v["left"] < -1 or v["left"] + v["width"] > got["width"] + 1)]
    assert not out, "views outside the Status tab at %d: %s" % (width, out[:6])
    wrapped = [(i, round(v["height"])) for i, v in m.items() if (i.startswith("job-") and not i.startswith(("job-pill-", "job-schedule-"))) and v["height"] > 26]
    assert not wrapped, "a job name wraps at %d: %s" % (width, wrapped)
    wrapped = [(i, round(v["height"])) for i, v in m.items() if i.startswith("calls-job-") and v["height"] > 26]
    assert not wrapped, "a job name in the calls table wraps at %d: %s" % (width, wrapped)


def shoot(d, dark):
    folder = Path(SHOTS["dir"])
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / ("Status - %s - 1280.png" % ("dark" if dark else "light"))
    got = d.ask("snapshot", path=str(path))
    assert got.get("ok"), "no picture of the Status tab: %s" % got


def acts(d, verb):
    """What the bridge was asked to send since the last read, for one verb."""
    return [m["act"] for m in d.ask("bridge", clear=True)["messages"] if isinstance(m.get("act"), dict) and m["act"].get("verb") == verb]


def clean(d):
    try:
        d.ask("statusfeed", frozen=False, forced=False, off=True, clear=True)
        d.ask("bridge", clear=True)
    except Exception:
        pass


# ---- the cases ------------------------------------------------------------------------------------------------------------

def case_status_is_drawn_by_the_app_and_the_pages_own_tab_is_hidden(d, fx, base):
    """The tab is drawn from the document: every card, in the page's order, and the page's own Status tab is hidden beside it. Without a readable document (the helper gone, or the
    app told not to draw it) the page's tab is the page's again."""
    need_screen()
    try:
        feed(d, doc())
        st = state(d)
        assert st["enabled"] and st["shown"] and st["readable"], st
        assert d.js("document.documentElement.classList.contains('appstatus')") is True, "the page was not told the app draws Status"
        assert d.js("getComputedStyle(document.getElementById('tab-status')).display") == "none", "the page's own Status tab is not hidden"
        assert st["jobs"] == ["brief", "digest", "acme-export"] and st["repos"] == ["Work", "Personal"] and st["wikis"] == ["Meetings", "Knowledge"], st

        def check(m, got):
            for card in ("jobs", "calls", "checks", "repos", "wikis"):
                assert "card-" + card in m, "no %s card (it has %s)" % (card, sorted(k for k in m if k.startswith("card-")))
            order = [m["card-" + c]["top"] for c in ("jobs", "calls", "checks", "repos", "wikis")]
            assert order == sorted(order), "the cards are not in the page's order: %s" % order
        at_each_size(d, check, shot="Status")
        d.ask("statusfeed", off=True)
        st = state(d)
        assert not st["enabled"] and not st["shown"], "the helper is gone and the app still draws Status: %s" % st
        assert d.js("document.documentElement.classList.contains('appstatus')") is False
        assert d.js("getComputedStyle(document.getElementById('tab-status')).display") != "none" or d.js("document.documentElement.dataset.tab") != "status", "the page's tab did not come back"
    finally:
        clean(d)


def case_status_a_failed_job_says_so_and_run_now_sends_the_pages_request(d, fx, base):
    """A failed job is red with its word and its line, its meta says how many failed, a press on its name opens its panel, and *Run now* sends the page's request
    ({"verb":"run","job":name}) once: a second press with no answer sends nothing. A job that is running has no button."""
    need_screen()
    try:
        feed(d, doc())

        def check(m, got):
            assert "job-acme-export" in m and "job-pill-acme-export" in m, "the failed job is not drawn: %s" % sorted(m)[:12]
            assert m["job-pill-acme-export"]["text"] == "Act now", m["job-pill-acme-export"]
            assert m["job-acme-export"]["text"] == "acme-export"
        at_each_size(d, check)
        st = state(d)
        assert st["failed"] == 1 and st["late"] == 0, st
        d.ask("bridge", clear=True)
        d.ask("statusact", do="run", text="acme-export")
        d.ask("statusact", do="run", text="acme-export")       # no answer yet: nothing more is sent
        asked = acts(d, "run")
        assert asked == [{"verb": "run", "job": "acme-export"}], "Run now did not send the page's request once: %s" % asked
        assert state(d)["busy"] == ["run:acme-export"], state(d)
        d.ask("statusact", do="answer", request={"verb": "run", "job": "acme-export"}, reply={"ok": True})
        assert state(d)["busy"] == [], "the reply did not free the button"
        d.ask("statusact", do="open", text="acme-export")
        assert state(d)["open"] == ["acme-export"], "a press on the name did not open the panel"
        d.ask("statusact", do="open", text="acme-export")
        assert state(d)["open"] == []
        d.ask("statusact", do="only", on=True)
        assert state(d)["attention"] is True
        d.ask("statusact", do="only", on=False)
    finally:
        clean(d)


def case_status_an_old_check_result_says_how_old_it_is(d, fx, base):
    """A check result kept twenty days ago says so in the card, beside the counts the page gives; no result yet and a check that did not run say the page's words; a page with a
    Context tab leaves the findings to that tab and draws no Checks card."""
    need_screen()
    try:
        feed(d, doc())
        st = state(d)
        assert st["check"] == "2 errors · 1 warning", st
        assert st["kept"].startswith("As the check found it 20 days ago"), st

        def check(m, got):
            assert ("card-checks" in m) != state(d)["contextTab"], "the Checks card is drawn %s a Context tab" % ("beside" if state(d)["contextTab"] else "with no")
        at_each_size(d, check)
        for words, meta in (("No check result yet. A build by hand, on schedule or by the app runs the check and keeps it.", "no result yet"),
                            ("The check did not run. Run python3 System/tools/check.py to see why.", "did not run")):
            d.ask("statusfeed", frozen=True, doc=doc(check={"present": True, "state": "pending", "errors": 0, "warnings": 0, "meta": meta, "kept": "", "words": words, "findings": []}))
            assert state(d)["check"] == meta and state(d)["findings"] == [], state(d)
            assert ("card-checks" in marks(d)[0]) != state(d)["contextTab"]
        d.ask("statusfeed", frozen=True, doc=doc())
        assert state(d)["contextTab"] == ("questions" in d.ask("todo").get("tabs", [])), "the card does not follow the page's tab row"
    finally:
        clean(d)


def case_status_fix_sends_the_pages_request(d, fx, base):
    """*Fix* is drawn for an error the check's table explains and the Nurture fix can mend, and sends the page's own request: {"verb":"fix","zone":Z,"file":F}, the one the page's
    check chip builds. An error with no mechanical fix has no button."""
    need_screen()
    try:
        feed(d, doc())
        st = state(d)
        assert [f["shown"] for f in st["findings"]] == ["Pricing.md", "Birch Entry.md"], st["findings"]
        assert st["findings"][0]["request"] == {"verb": "fix", "zone": "Work", "file": "Acme Review/Threads/Pricing/Pricing.md"}, st["findings"][0]
        assert st["findings"][1]["request"] is None, st["findings"][1]
        d.ask("bridge", clear=True)
        d.ask("statusact", do="fix", text="0")
        d.ask("statusact", do="fix", text="0")
        asked = acts(d, "fix")
        want = json.loads(json.dumps({"verb": "fix", "zone": "Work", "file": "Acme Review/Threads/Pricing/Pricing.md"}))      # as status.py's check chip says it
        assert asked == [want], "Fix did not send the page's request once: %s" % asked
        got = d.ask("statusact", do="fix", text="1")
        assert got.get("error") == "no Fix", "a finding with no fix has a Fix: %s" % got
        d.ask("statusact", do="answer", request=want, reply={"ok": True})
        assert state(d)["busy"] == []
    finally:
        clean(d)


def case_status_the_calls_card_is_the_cut_down_one(d, fx, base):
    """The Assistant calls card as 0.89.0 cut it down: the meters, the cost chart, and one line for each job with its calls, cost and failed runs. A zero shows as an en dash, a job name
    does not wrap (the long name keeps one line at the least width), and the words Refused tools, Turns and Capped are nowhere."""
    need_screen()
    try:
        feed(d, doc())
        st = state(d)
        assert st["calls"] == ["acme-export", "birch-and-co-weekly-digest", "brief"] and st["meters"] == 4, st

        def check(m, got):
            assert "card-calls" in m
            assert "calls-job-birch-and-co-weekly-digest" in m, "the long job name is not drawn: %s" % sorted(k for k in m if k.startswith("calls-"))
            assert m["calls-job-birch-and-co-weekly-digest"]["text"] == "birch-and-co-weekly-digest"
        at_each_size(d, check)
        m, got = marks(d)
        heads = [m["calls-head-" + k]["text"] for k in ("job", "calls", "cost", "failed")]
        assert heads == ["Job", "Calls", "Cost", "Failed"], "the table's columns are not the cut-down four: %s" % heads
        assert not [k for k in m if re.search(r"refused|turns|capped", k)], "a column the card dropped is back: %s" % sorted(m)
        assert m["calls-calls-brief"]["text"] == "\u2013" and m["calls-failed-brief"]["text"] == "\u2013", "a zero does not show as a dash"
        assert m["calls-failed-birch-and-co-weekly-digest"]["text"] == "\u2013", "a zero does not show as a dash"
        assert m["calls-failed-acme-export"]["text"] == "3", "a count that is not zero shows as a dash"
        assert not [k for k, v in m.items() if k.startswith("calls-") and v["text"] == "0"], "a zero shows as 0"
    finally:
        clean(d)


CASES = [
    ("Status is drawn by the app and the page's own tab is hidden", case_status_is_drawn_by_the_app_and_the_pages_own_tab_is_hidden),
    ("Status, a failed job says so and Run now sends the page's request", case_status_a_failed_job_says_so_and_run_now_sends_the_pages_request),
    ("Status, an old check result says how old it is", case_status_an_old_check_result_says_how_old_it_is),
    ("Status, Fix sends the page's request", case_status_fix_sends_the_pages_request),
    ("Status, the calls card is the cut-down one", case_status_the_calls_card_is_the_cut_down_one),
]
