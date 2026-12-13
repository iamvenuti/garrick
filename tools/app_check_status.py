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


def doc(failed=1, check=None, repos=None, wikis=None, jobs=None, drift=None, **over):
    garrick = [job("brief", garrick=True), job("digest", garrick=True, cells=("good", "warning", "good"))]
    yours = jobs if jobs is not None else [job("acme-export", ok=False, word="Act now", pill="act", say="failed (exit 1)", tip="Failed (exit 1) at 06:00", cells=("good", "critical", "critical"), took=44),
                                           job("birch-sync", run=False, schedule="hourly")]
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
            "drift": drift if drift is not None else [{"text": "Acme Review: 261007 - Business case.xlsx: the shared copy changed on 30 Oct, after the copy here (7 Oct)",
                                                       "reveal": {"zone": "Work", "project": "Acme Review", "thread": "", "file": "261007 - Business case.xlsx"}},
                                                      {"text": "Acme Review, Pricing: Rates.csv is missing", "reveal": None}],
            "left": ["release notice"]}
    body.update(over)
    return body


# ---- what a person does ---------------------------------------------------------------------------------------------------

def feed(d, body, context_tab=None, **kw):
    """The status document as the helper would send it. The helper's own is passed over while a case runs, so a case's stays. `context_tab` says whether the page has a Context
    tab, which decides whether the tab draws the check: False seeds a page with none (the Checks card and *Fix* are drawn), True one with it, None leaves it to the window."""
    A.native_ready(d)
    if context_tab is not None:
        kw["contextTab"] = context_tab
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


def controls(d):
    """The Status pane's controls as the accessibility tree has them, by identifier."""
    got = d.ask("statusax")
    assert got.get("trusted"), "no accessibility trust for the scratch app: %s" % {k: v for k, v in got.items() if k != "items"}
    return {i["ident"]: i for i in got["items"]}


def press(d, ident):
    """The press a screen reader sends to the control with this identifier: the control's own action, not the model."""
    got = d.ask("statuspress", ident=ident)
    assert got.get("pressed") == 0, "the press on %s did not land: %s" % (ident, got)
    time.sleep(0.3)


def acts(d, verb):
    """What the bridge was asked to send since the last read, for one verb."""
    return [m["act"] for m in d.ask("bridge", clear=True)["messages"] if isinstance(m.get("act"), dict) and m["act"].get("verb") == verb]


def clean(d):
    try:
        d.ask("statusfeed", frozen=False, forced=False, off=True, clear=True)       # clear also puts the attention switch, the open panels and the Context tab override back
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
        assert st["jobs"] == ["brief", "digest", "acme-export", "birch-sync"] and st["repos"] == ["Work", "Personal"] and st["wikis"] == ["Meetings", "Knowledge"], st
        cards = ["jobs", "calls"] + ([] if st["contextTab"] else ["checks"]) + ["repos", "wikis"]       # the findings are on the Context tab when the page has one

        def check(m, got):
            for card in cards:
                assert "card-" + card in m, "no %s card (it has %s)" % (card, sorted(k for k in m if k.startswith("card-")))
            assert ("card-checks" in m) != st["contextTab"], "the Checks card is drawn %s a Context tab" % ("beside" if st["contextTab"] else "with no")
            order = [m["card-" + c]["top"] for c in cards]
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
    ({"verb":"run","job":name}) once: a second press with no answer sends nothing. All of it is pressed through the control, as a screen reader presses it. A job with no
    *Run now* in the document has no button, and the drive refuses to run it."""
    need_screen()
    try:
        feed(d, doc(), context_tab=False)

        def check(m, got):
            assert "job-acme-export" in m and "job-pill-acme-export" in m, "the failed job is not drawn: %s" % sorted(m)[:12]
            assert m["job-pill-acme-export"]["text"] == "Act now", m["job-pill-acme-export"]
            assert m["job-acme-export"]["text"] == "acme-export"
        at_each_size(d, check)
        st = state(d)
        assert st["failed"] == 1 and st["late"] == 0, st
        c = controls(d)
        assert c["status-run-acme-export"]["role"] == "AXButton" and c["status-run-acme-export"]["enabled"], "no live Run now on the failed job: %s" % c.get("status-run-acme-export")
        assert "status-run-birch-sync" not in c, "a job with no Run now in the document has the button"
        got = d.ask("statusact", do="run", text="birch-sync")
        assert got.get("error") == "no Run now", "the drive ran a job the document gives no Run now: %s" % got
        d.ask("bridge", clear=True)
        press(d, "status-run-acme-export")
        asked = acts(d, "run")
        assert asked == [{"verb": "run", "job": "acme-export"}], "Run now did not send the page's request once: %s" % asked
        assert state(d)["busy"] == ["run:acme-export"], state(d)
        assert not controls(d)["status-run-acme-export"]["enabled"], "Run now stays pressable while its request has no answer"
        d.ask("statuspress", ident="status-run-acme-export")          # a press of a button with no answer: nothing more is sent
        assert acts(d, "run") == [], "a second press sent a second request"
        d.ask("statusact", do="answer", request={"verb": "run", "job": "acme-export"}, reply={"ok": True})
        assert state(d)["busy"] == [], "the reply did not free the button"
        assert controls(d)["status-run-acme-export"]["enabled"]
        press(d, "status-job-acme-export")
        assert state(d)["open"] == ["acme-export"], "a press on the name did not open the panel"
        assert controls(d)["status-job-acme-export"]["value"] in ("1", "true"), "the name does not say its panel is open"
        press(d, "status-job-acme-export")
        assert state(d)["open"] == []
        # the attention switch: the jobs that are fine go, the one that failed stays, and the switch put back brings them again
        press(d, "status-only")
        assert state(d)["attention"] is True, "a press on the switch did not turn it on"
        time.sleep(0.5)
        m, got = marks(d)
        assert "job-acme-export" in m and "job-brief" not in m and "job-digest" not in m, "the fine jobs are still drawn beside the switch: %s" % sorted(k for k in m if k.startswith("job-") and "-" not in k[4:])
        press(d, "status-only")
        assert state(d)["attention"] is False
        time.sleep(0.5)
        assert "job-brief" in marks(d)[0], "the fine jobs did not come back"
    finally:
        clean(d)


def case_status_an_old_check_result_says_how_old_it_is(d, fx, base):
    """A check result kept twenty days ago says so in the card, beside the counts the page gives (the age line is read from the accessibility tree); no result yet and a
    check that did not run say the page's words; a page with a Context tab leaves the findings to that tab and draws no Checks card."""
    need_screen()
    try:
        feed(d, doc(), context_tab=False)
        st = state(d)
        assert st["check"] == "2 errors \u00b7 1 warning", st
        assert st["kept"].startswith("As the check found it 20 days ago"), st
        said = controls(d).get("status-kept")
        assert said is not None and "20 days ago" in (said["value"] or said["label"]), "the age line is not drawn: %s" % said

        def check(m, got):
            assert "card-checks" in m, "the Checks card is not drawn with no Context tab"
        at_each_size(d, check)
        for words, meta in (("No check result yet. A build by hand, on schedule or by the app runs the check and keeps it.", "no result yet"),
                            ("The check did not run. Run python3 System/tools/check.py to see why.", "did not run")):
            d.ask("statusfeed", frozen=True, doc=doc(check={"present": True, "state": "pending", "errors": 0, "warnings": 0, "meta": meta, "kept": "", "words": words, "findings": []}))
            assert state(d)["check"] == meta and state(d)["findings"] == [], state(d)
            assert "card-checks" in marks(d)[0] and "status-kept" not in controls(d), "the card is missing, or says an age for a check that kept no result"
        d.ask("statusfeed", frozen=True, doc=doc())
    finally:
        clean(d)


def case_status_with_a_context_tab_there_is_no_checks_card(d, fx, base):
    """The findings are on the Context tab when the page has one: the Status tab draws every other card, and no Checks card, no age line and no *Fix*."""
    need_screen()
    try:
        feed(d, doc(), context_tab=True)
        assert state(d)["contextTab"] is True, state(d)

        def check(m, got):
            assert "card-checks" not in m and "card-jobs" in m and "card-repos" in m, "the cards are not the ones a page with a Context tab has: %s" % sorted(k for k in m if k.startswith("card-"))
        at_each_size(d, check)
        c = controls(d)
        assert not [i for i in c if i.startswith(("status-fix-", "status-finding-", "status-kept"))], "the check is drawn beside a Context tab: %s" % sorted(c)
    finally:
        clean(d)


def case_status_fix_sends_the_pages_request(d, fx, base):
    """*Fix* is drawn for an error the check's table explains and the Nurture fix can mend, and sends the page's own request, pressed through the control: {"verb":"fix",
    "zone":Z,"file":F}, the one the page's check chip builds. An error with no mechanical fix has no button."""
    need_screen()
    try:
        feed(d, doc(), context_tab=False)
        st = state(d)
        assert [f["shown"] for f in st["findings"]] == ["Pricing.md", "Birch Entry.md"], st["findings"]
        assert st["findings"][0]["request"] == {"verb": "fix", "zone": "Work", "file": "Acme Review/Threads/Pricing/Pricing.md"}, st["findings"][0]
        assert st["findings"][1]["request"] is None, st["findings"][1]
        c = controls(d)
        assert c["status-fix-0"]["role"] == "AXButton" and c["status-fix-0"]["enabled"], "no live Fix on the finding that can be mended: %s" % c.get("status-fix-0")
        assert "status-fix-1" not in c, "a finding with no fix has a Fix"
        d.ask("bridge", clear=True)
        press(d, "status-fix-0")
        asked = acts(d, "fix")
        want = json.loads(json.dumps({"verb": "fix", "zone": "Work", "file": "Acme Review/Threads/Pricing/Pricing.md"}))      # as status.py's check chip says it
        assert [A.without_op(q) for q in asked] == [want], "Fix did not send the page's request once: %s" % asked
        assert "op" in asked[0], "the request carries no operation id: %s" % asked
        assert not controls(d)["status-fix-0"]["enabled"], "Fix stays pressable while its request has no answer"
        d.ask("statuspress", ident="status-fix-0")
        assert acts(d, "fix") == [], "a second press sent a second request"
        got = d.ask("statusact", do="fix", text="1")
        assert got.get("error") == "no Fix", "a finding with no fix has a Fix: %s" % got
        d.ask("statusact", do="answer", request=want, reply={"ok": True})
        assert state(d)["busy"] == []
        assert controls(d)["status-fix-0"]["enabled"]
    finally:
        clean(d)


def case_status_show_both_is_drawn_for_a_drifted_file_and_asks_for_the_pages_reveal(d, fx, base):
    """A published file that differs from its shared copy is listed above the repositories, as the page lists it, with *Show both* when the document names both copies. A press
    on it asks for the page's own reveal ({zone, project, thread, file}); a row with no pair has no button. The case opens no Finder window."""
    need_screen()
    try:
        feed(d, doc(), context_tab=False)
        st = state(d)
        assert st["drift"] == ["Acme Review: 261007 - Business case.xlsx: the shared copy changed on 30 Oct, after the copy here (7 Oct)", "Acme Review, Pricing: Rates.csv is missing"], st["drift"]

        def check(m, got):
            assert "drift-0" in m and "drift-1" in m, "a drifted file is not listed: %s" % sorted(k for k in m if k.startswith("drift"))
            assert m["card-repos"]["top"] < m["drift-0"]["top"] < m["drift-1"]["top"], "the list is not in the Repositories card, in the document's order"
        at_each_size(d, check)
        c = controls(d)
        assert c["status-showboth-0"]["role"] == "AXButton", "no Show both on the drifted file: %s" % c.get("status-showboth-0")
        assert "status-showboth-1" not in c, "a file with no pair of copies has Show both"
        press(d, "status-showboth-0")
        got = state(d)["revealed"]
        assert got == [{"zone": "Work", "project": "Acme Review", "thread": "", "file": "261007 - Business case.xlsx"}], "Show both did not ask for the page's reveal: %s" % got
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


def case_status_job_rows_keep_one_column_each(d, fx, base):
    """The page's `.jobs .row` grid: the strip, the age, the pill and *Run now* each start at one x on every job row, whatever the pill's word and whether the job has *Run now*;
    the columns' widths are the page's (180, 86), the cards have equal margins left and right, and a card's heading is the page's size (17 pt)."""
    need_screen()
    try:
        feed(d, doc(), context_tab=False)

        def check(m, got):
            left = m["card-jobs"]["left"]
            right = got["width"] - (m["card-jobs"]["left"] + m["card-jobs"]["width"])
            # the pane's right edge is the scroller's: the cards stop the page's 30 before it (the legacy scroller, up to 18 points wide, is beside them)
            assert round(left) == 30 and 29.5 <= right <= 30 + 18, "the margins are not the page's 30 left and right: left %.1f, right %.1f (pane %.0f)" % (left, right, got["width"])
            names = ("brief", "digest", "acme-export", "birch-sync")
            for kind in ("strip", "age", "pill"):
                xs = {n: round(m["job-%s-%s" % (kind, n)]["left"]) for n in names}
                assert len(set(xs.values())) == 1, "the %s starts at more than one x: %s" % (kind, xs)
            runs = {n: round(m["job-run-" + n]["left"]) for n in names}
            assert len(set(runs.values())) == 1, "Run now starts at more than one x: %s" % runs
            assert round(m["job-strip-brief"]["width"]) == 180 and round(m["job-age-brief"]["width"]) == 86, "the strip or the age is not the page's column: %s %s" % (m["job-strip-brief"], m["job-age-brief"])
        at_each_size(d, check)
    finally:
        clean(d)


def case_status_stays_chosen_after_run_now_and_a_page_rebuild(d, fx, base):
    """*Run now* (and *Show both*) make the helper build the page again. The page that loads says its saved tab, and the app's Status tab must still be the one chosen and shown:
    the pane drawn, the page's web view hidden behind it, the tab row on Status."""
    need_screen()
    try:
        feed(d, doc(), context_tab=False)
        d.ask("todoact", do="tab", tab="status")
        end = time.time() + 10
        while time.time() < end and not state(d)["shown"]:
            time.sleep(0.2)
        assert state(d)["shown"], "the Status tab is not shown before the rebuild"
        d.bridge(clear=True)
        press(d, "status-run-acme-export")
        d.ask("statusact", do="answer", request={"verb": "run", "job": "acme-export"}, reply={"ok": True})
        mark = "rebuilt-after-run"
        A.load_page_as(d, fx, base, mark, lambda t: t, hello=False)
        for _ in range(3):
            time.sleep(1.5)
            st, tab = state(d), d.ask("todo")
            assert tab["selected"] == "status", "a page rebuild sent the window to the %s tab" % tab["selected"]
            assert st["shown"] and tab["paneShown"] is not None and tab["webShown"] is False, "Status is hidden after a page rebuild: %s %s" % (st["shown"], tab["webShown"])
    finally:
        clean(d)


CASES = [
    ("Status is drawn by the app and the page's own tab is hidden", case_status_is_drawn_by_the_app_and_the_pages_own_tab_is_hidden),
    ("Status, a failed job says so and Run now sends the page's request", case_status_a_failed_job_says_so_and_run_now_sends_the_pages_request),
    ("Status, an old check result says how old it is", case_status_an_old_check_result_says_how_old_it_is),
    ("Status, with a Context tab there is no Checks card", case_status_with_a_context_tab_there_is_no_checks_card),
    ("Status, Fix sends the page's request", case_status_fix_sends_the_pages_request),
    ("Status, Show both is drawn for a drifted file and asks for the page's reveal", case_status_show_both_is_drawn_for_a_drifted_file_and_asks_for_the_pages_reveal),
    ("Status, the calls card is the cut-down one", case_status_the_calls_card_is_the_cut_down_one),
    ("Status, the job rows keep one column each and the cards equal margins", case_status_job_rows_keep_one_column_each),
    ("Status, stays chosen after Run now and a page rebuild", case_status_stays_chosen_after_run_now_and_a_page_rebuild),
]
