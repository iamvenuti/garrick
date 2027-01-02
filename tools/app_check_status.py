"""App cases of the Status tab the app draws (0.93.1, T2): the jobs, the assistant's calls, the check with its *Fix*, the repositories and the wikis, read from the helper's
`status` document, and the request each button sends.

tools/app_check.py attaches them: `attach(names)` hands this file its helpers and adds the cases to CASES. Each case feeds the app a `status` document of its own (the shape
of the core's `view_status.document`, which tests/test_contract_status.py holds to the page's own Status tab value by value; invented names only), chooses the tab, and reads
what the app says it holds (the drive's `status`) and where each named view is drawn (`statusmarks`): no accessibility read and no pointer, so a case needs only a window. A
press is the one a click sends: the request goes through the one owner of what is in flight, and the bridge records it as the page's own would have sent it.

Every case runs at the window's least width and at 1280, light and dark. With APP_CHECK_STATUS_SHOTS set to a folder, the case of the icons, tiles and card order (0.94.0, #846) saves
"Status - <theme> - 1280.png" there.

A press is made through the control's own accessibility action, so a run needs accessibility trust for the scratch app: without it the cases that press say so and fail, and the cases that only
read where a view is drawn (the icons, the tiles, the order, the words of a check that did not run) run as they are.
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


STATUS_PY = Path(__file__).resolve().parent.parent / "extras" / "status" / "status.py"
# The page's rule as status.py last held it (v0.97.0), kept here since no build draws the page any more (0.98.0, P7j).
PAGE_RULE_0970 = ('machinery = [c for c in (jobs_card, calls_card, None if on_context else checks_card, repos_card, wikis_card) if c]\n'
                  '"".join(machinery[0::2]) "".join(machinery[1::2])')


def page_rule(src=None):
    """The page's own order of the Status cards, read from status.py's source (0.95.0, L10): the cards in `machinery`, and the two slices its two
    columns take. One source: a change to the page's order changes the cases' order with it, and a rule this cannot read stops the case."""
    src = src if src is not None else PAGE_RULE_0970
    m = re.search(r"machinery = \[c for c in \(([^)]*)\) if c\]", src)
    cols = re.findall(r'"".join\(machinery\[(\d)::(\d)\]\)', src)
    if not m or not cols:
        raise AssertionError("status.py's order of the Status cards could not be read")
    names = [re.sub(r"^None if on_context else ", "", part.strip())[:-len("_card")] for part in m.group(1).split(",")]
    return names, [(int(a), int(b)) for a, b in cols]


def page_order(calls=True, checks=True):
    """The cards in the page's order: status.py puts `machinery` (jobs, calls, checks, repositories, wikis, the ones it has) in two columns, the first, third and fifth cards on the left and the
    second and fourth on the right, so one column of them reads the left column, then the right. Read from status.py itself (`page_rule`), never a copy."""
    names, cols = page_rule()
    every = [n for n in names if (n != "calls" or calls) and (n != "checks" or checks)]
    return [c for start, step in cols for c in every[start::step]]


# ---- the document the app is fed ----------------------------------------------------------------------------------------

def strip(*states):
    """Fourteen cells, oldest first: the states given are the last ones, the rest are days with no run."""
    cells = [{"state": "none", "tip": "day %d · no run" % i} for i in range(14 - len(states))]
    return cells + [{"state": s, "tip": "day %d · %s" % (14 - len(states) + i, "1 run · all ok" if s == "good" else "1 run · 1 failed (exit 1)")} for i, s in enumerate(states)]


def job(name, garrick=False, ok=True, word="Fine", pill="good", say="", tip="", last="3 h ago", took=12, run=True, schedule="daily 06:00", cells=("good", "good", "good"), state=None):
    return {"name": name, "title": name.title(), "garrick": garrick, "about": "", "schedule": schedule, "state": state or ("good" if ok else "critical"), "pill": pill, "word": word,
            "status": say or "ok", "say": say, "tip": tip, "last": last, "when": NOW, "took": took, "running": False, "ok": ok, "idle": False, "strip": strip(*cells),
            "run": {"verb": "run", "job": name} if run else None,
            "panel": {"about": "Sends the morning note to Acme.", "facts": [["Schedule", schedule], ["Command", "System/tools/%s.py" % name]], "steps": [],
                      "runs": [["Fri 04 Dec 06:00", "ok"]], "log": ["===== 2026-12-04 06:00:00  %s  exit 0  (12s)" % name], "log_file": "/jobs-folder/%s.log" % name, "days": 14}}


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
            "wikis": wikis if wikis is not None else [{"name": "Meetings", "newest": "18 Nov 2026 · Acme kick-off", "when": "2026-11-18", "title": "Acme kick-off",
                                                       "log": "Wikis/Meetings/wiki/log.md", "page": "Wikis/Meetings/wiki/sources/acme-kick-off.md"},
                                                      {"name": "Knowledge", "newest": "nothing logged yet", "when": None, "title": "", "log": "Wikis/Knowledge/wiki/log.md", "page": ""}],
            "drift": drift if drift is not None else [{"text": "Acme Review: 261007 - Business case.xlsx: the shared copy changed on 30 Oct, after the copy here (7 Oct)",
                                                       "reveal": {"zone": "Work", "project": "Acme Review", "thread": "", "file": "261007 - Business case.xlsx"}},
                                                      {"text": "Acme Review, Pricing: Rates.csv is missing", "reveal": None}],
            "left": ["release notice"]}
    body.update(over)
    return body


def quiet(lines=(), failed=0, **over):
    """A workspace with nothing wrong, as the helper of 0.116.0 sends it: every row fine, and `look`, which says when Garrick looked and what it cannot tell."""
    fine = {"present": True, "state": "clear", "errors": 0, "warnings": 0, "meta": "", "kept": "", "words": "", "findings": []}
    used = dict(calls(), meters=[dict(m, kind="") for m in calls()["meters"]], rows=[dict(r, ok=True) for r in calls()["rows"]])
    body = doc(failed=failed, check=fine, drift=[], jobs=[job("birch-sync", schedule="hourly")],
               repos=[dict(r, ok=True, pill="good", word="Fine", said="all committed", dirty=0, groups=[]) for r in doc()["repos"]],
               wikis=[dict(w, ok=True) for w in doc()["wikis"]], calls=used)
    body["look"] = {"at": NOW, "lines": [{"id": i, "text": t} for i, t in lines]}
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
            assert state(d)["shown"], "the Status tab is not shown at %d (%s): %s" % (width, "dark" if dark else "light", state(d))
            check(m, got)
            held_inside(m, got, width)
            if shot and SHOTS["dir"] and width == 1280:
                shoot(d, dark)
    size(d, 1280, False)


def held_inside(m, got, width):
    """No named view draws past the pane's sides. A job's title takes one line, or two in a narrow window; a name in the calls table takes one."""
    out = [(i, round(v["left"]), round(v["width"])) for i, v in m.items() if v["width"] > 0 and (v["left"] < -1 or v["left"] + v["width"] > got["width"] + 1)]
    assert not out, "views outside the Status tab at %d: %s" % (width, out[:6])
    wrapped = [(i, round(v["height"])) for i, v in m.items() if (i.startswith("job-") and not i.startswith(("job-pill-", "job-schedule-"))) and v["height"] > (26 if width >= 1280 else 44)]
    assert not wrapped, "a job title takes too many lines at %d: %s" % (width, wrapped)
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
    end = time.time() + 15
    while not got.get("items") and time.time() < end:
        time.sleep(0.5)
        got = d.ask("statusax")
    assert got.get("trusted"), "no accessibility trust for the scratch app: %s" % {k: v for k, v in got.items() if k != "items"}
    return {i["ident"]: i for i in got["items"]}


def press(d, ident):
    """The press a screen reader sends to the control with this identifier: the control's own action, not the model."""
    got = d.ask("statuspress", ident=ident)
    end = time.time() + 15
    while got.get("error") == "no such element" and time.time() < end:          # the accessibility tree of a pane just drawn takes a few seconds to come
        time.sleep(0.5)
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

def case_status_is_drawn_by_the_app_from_the_document(d, fx, base):
    """The tab is drawn from the document: every card, in the page's order (0.94.0: the page's two columns read one after the other). Without a readable
    document (the helper gone, or the app told not to draw it) the app draws no Status. (Until 0.97.0 the page's own tab was held hidden beside it, and came
    back; there is no page now, P7e.)"""
    need_screen()
    try:
        feed(d, doc())
        st = state(d)
        assert st["enabled"] and st["shown"] and st["readable"], st
        assert st["jobs"] == ["brief", "digest", "acme-export", "birch-sync"] and st["repos"] == ["Work", "Personal"] and st["wikis"] == ["Meetings", "Knowledge"], st
        cards = page_order(calls=True, checks=not st["contextTab"])       # the findings are on the Context tab when the page has one

        def check(m, got):
            for card in cards:
                assert "card-" + card in m, "no %s card (it has %s)" % (card, sorted(k for k in m if k.startswith("card-")))
            assert ("card-checks" in m) != st["contextTab"], "the Checks card is drawn %s a Context tab" % ("beside" if st["contextTab"] else "with no")
            order = [m["card-" + c]["top"] for c in cards]
            assert order == sorted(order), "the cards are not in the page's order: %s" % order
        at_each_size(d, check)
        d.ask("statusfeed", off=True)
        st = state(d)
        assert not st["enabled"] and not st["shown"], "the helper is gone and the app still draws Status: %s" % st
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
            assert m["job-acme-export"]["text"] == "Acme-Export"      # the title, not the name (#992)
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


def case_status_stays_chosen_after_run_now(d, fx, base):
    """After *Run now* and its answer the app's Status tab is still the one chosen and shown: the pane drawn, the tab row on Status. (Until 0.97.0 a page
    built again after the run said its own saved tab; no page is built or loaded now, P7a and P7b.)"""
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
        for _ in range(3):
            time.sleep(1.5)
            st, tab = state(d), d.ask("todo")
            assert tab["selected"] == "status", "the run sent the window to the %s tab" % tab["selected"]
            assert st["shown"] and tab["paneShown"] is not None, "Status is hidden after the run: %s" % st["shown"]
        assert not fx.page.exists(), "the run built a page"
    finally:
        clean(d)


# ---- the page's icons, tiles and card order (0.94.0, #846) -------------------------------------------------------------------

TALL = 1700          # a window tall enough to hold every card, so each icon is drawn and can be read from the picture

# the page's colours (status.py CSS), by theme: --good, --warning, --critical, --muted (the ring of a job that has not run) and --ink2 (the waiting pill's word)
INK = {False: {"good": (29, 122, 58), "warning": (154, 91, 0), "critical": (180, 47, 47), "none": (107, 105, 99), "idle": (69, 68, 63)},
       True: {"good": (111, 207, 138), "warning": (232, 169, 58), "critical": (240, 138, 138), "none": (162, 159, 151), "idle": (207, 204, 196)}}
PILL_ICON = {"good": "check", "look": "clock", "late": "late", "act": "alert", "wait": "pause"}
PILL_INK = {"good": "good", "look": "warning", "late": "critical", "act": "critical", "wait": "idle"}


def rich_doc(**over):
    """Every state the page draws: a job that is fine, one to look at, one that is late, one that failed and one that has not run; repositories fine, to look at and waiting."""
    garrick = [job("brief", garrick=True), job("digest", garrick=True, ok=False, state="warning", word="Look soon", pill="look", say="idle for 3 days", cells=("good", "warning", "warning"))]
    yours = [job("acme-export", ok=False, word="Late", pill="late", say="late: not run since 4 Dec", cells=("good", "critical", "critical")),
             job("birch-sync", ok=False, word="Act now", pill="act", say="failed (exit 1)", cells=("good", "critical", "critical")),
             job("harbour-clean", ok=True, state="none", word="Waiting", pill="wait", run=False, schedule="weekly", cells=())]
    repos = [{"name": "Work", "ok": False, "pill": "look", "word": "Look soon", "said": "3 changed files", "tip": "last commit 30 h ago", "dirty": 3, "folder": "Zones/Work",
              "groups": [{"label": "Staged", "n": 2, "paths": ["Todo.md", "Acme Review/Acme Review.md"], "more": 0}, {"label": "Untracked", "n": 1, "paths": ["notes.md"], "more": 0}]},
             {"name": "Personal", "ok": True, "pill": "good", "word": "Fine", "said": "all committed", "tip": "last commit 2 h ago", "dirty": 0, "groups": [], "folder": "Zones/Personal"},
             {"name": "Projects", "ok": True, "pill": "wait", "word": "Waiting", "said": "1 changed file", "tip": "last commit 5 h ago", "dirty": 1, "folder": "Zones/Projects",
              "groups": [{"label": "Unstaged", "n": 1, "paths": ["Birch Plan/Birch Plan.md"], "more": 0}]},
             {"name": "Wikis, the whole of the shared knowledge folder", "ok": True, "pill": "good", "word": "Fine", "said": "all committed", "tip": "", "dirty": 0, "groups": [], "folder": "Wikis"},
             {"name": "System", "ok": True, "pill": "good", "word": "Fine", "said": "all committed", "tip": "", "dirty": 0, "groups": [], "folder": ""}]
    body = doc(failed=2, jobs=yours, repos=repos, **over)
    body["jobs"] = dict(body["jobs"], garrick=garrick)
    return body


# a picture of the pane, and the colour of one icon in it -----------------------------------------------------------------

def png_pixels(path):
    """(width, height, rows of (r, g, b)) of a small non-interlaced 8-bit PNG: the crop of one icon."""
    import struct
    import zlib
    data = Path(path).read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n", "not a PNG"
    pos, idat, w, h, depth, kind = 8, b"", 0, 0, 0, 0
    while pos < len(data):
        n, tag = struct.unpack(">I4s", data[pos:pos + 8])
        body = data[pos + 8:pos + 8 + n]
        pos += 12 + n
        if tag == b"IHDR":
            w, h, depth, kind = struct.unpack(">IIBB", body[:10])
        elif tag == b"IDAT":
            idat += body
    assert depth == 8 and kind in (2, 6), "a PNG of %d bits, colour type %d" % (depth, kind)
    bpp = 4 if kind == 6 else 3
    raw, stride, prev, rows, i = zlib.decompress(idat), w * bpp, bytearray(w * bpp), [], 0
    for _ in range(h):
        f, line, i = raw[i], bytearray(raw[i + 1:i + 1 + w * bpp]), i + 1 + stride
        for x in range(stride):
            a = line[x - bpp] if x >= bpp else 0
            b = prev[x]
            c = prev[x - bpp] if x >= bpp else 0
            if f == 1:
                line[x] = (line[x] + a) & 255
            elif f == 2:
                line[x] = (line[x] + b) & 255
            elif f == 3:
                line[x] = (line[x] + ((a + b) >> 1)) & 255
            elif f == 4:
                pa, pb, pc = abs(b - c), abs(a - c), abs(a + b - 2 * c)
                line[x] = (line[x] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        rows.append(line)
        prev = line
    return w, h, [[tuple(line[x * bpp:x * bpp + 3]) for x in range(w)] for line in rows]


def ink_of(d, picture, mark, scale):
    """The colour an icon is drawn in: the pixel of the icon's own rectangle that is farthest from the ground at its corner (the stroke's, or the filled shape's)."""
    import subprocess
    import tempfile
    x0, y0, w, h = int(mark["left"] * scale), int(mark["top"] * scale), max(2, int(mark["width"] * scale)), max(2, int(mark["height"] * scale))
    with tempfile.TemporaryDirectory() as tmp:
        crop = Path(tmp) / "icon.png"
        done = subprocess.run(["sips", "--cropOffset", str(y0), str(x0), "-c", str(h), str(w), str(picture), "--out", str(crop)], capture_output=True, text=True)
        assert done.returncode == 0 and crop.exists(), "sips could not crop the picture: %s" % done.stderr[-200:]
        cw, ch, rows = png_pixels(crop)
    ground = rows[0][0]
    far = lambda px: sum((a - b) ** 2 for a, b in zip(px, ground))      # noqa: E731
    return max((px for row in rows for px in row), key=far), ground


def close(got, want, slack=70):
    return sum((a - b) ** 2 for a, b in zip(got, want)) <= slack ** 2


def drawn_in_the_pages_colours(d, m, got, dark, picture):
    """Each job's state icon and each pill's icon, read from a picture of the pane, is the page's colour for it, in this theme."""
    shot = d.ask("statusshot", path=str(picture))
    assert shot.get("ok"), "no picture of the Status tab: %s" % shot
    scale = shot["pixels"] / shot["width"]
    states = {"brief": "good", "digest": "warning", "acme-export": "critical", "birch-sync": "critical", "harbour-clean": "none"}
    for name, state in states.items():
        ink, ground = ink_of(d, picture, m["job-icon-" + name], scale)
        want = INK[dark][state]
        assert close(ink, want), "the icon of %s (%s) is %s on %s, not the page's %s" % (name, state, ink, ground, want)
    pills = {"brief": "good", "digest": "look", "acme-export": "late", "birch-sync": "act", "harbour-clean": "wait"}
    for name, pill in pills.items():
        ink, ground = ink_of(d, picture, m["job-pillicon-" + name], scale)
        want = INK[dark][PILL_INK[pill]]
        assert close(ink, want), "the pill icon of %s (%s) is %s on %s, not the page's %s" % (name, pill, ink, ground, want)
    for name, pill in (("Work", "look"), ("Personal", "good"), ("Projects", "wait")):
        ink, ground = ink_of(d, picture, m["pillicon-repo-" + name], scale)
        assert close(ink, INK[dark][PILL_INK[pill]]), "the pill icon of the repository %s (%s) is %s on %s, not the page's %s" % (name, pill, ink, ground, INK[dark][PILL_INK[pill]])


def case_status_the_job_and_pill_icons_are_the_pages(d, fx, base):
    """The page's state icon before each job's name and its icon inside each pill (the five pills, and the repositories'), in the page's colours, light and dark. Read from the marks
    (which icon, where: one x for the state icons, before the name; a pill's icon inside its pill, before its word) and from a picture of the pane (what colour the icon is)."""
    need_screen()
    import tempfile
    try:
        feed(d, rich_doc(), context_tab=False)
        icons = {"brief": "good", "digest": "warning", "acme-export": "critical", "birch-sync": "critical", "harbour-clean": "none"}
        pills = {"brief": "good", "digest": "look", "acme-export": "late", "birch-sync": "act", "harbour-clean": "wait"}
        with tempfile.TemporaryDirectory() as tmp:
            for width in SIZES:
                for dark in (False, True):
                    d.ask("size", width=1280, height=800, dark=False)
                    d.ask("size", width=width, height=TALL, dark=dark)
                    time.sleep(1.0)
                    end = time.time() + 10
                    while time.time() < end and not state(d)["shown"]:
                        time.sleep(0.2)
                    m, got = marks(d)
                    where = "at %d points, %s" % (width, "dark" if dark else "light")
                    for name, kind in icons.items():
                        assert m["job-icon-" + name]["text"] == kind, "the state icon of %s is %r, not the page's %r %s" % (name, m["job-icon-" + name]["text"], kind, where)
                        assert m["job-icon-" + name]["left"] + m["job-icon-" + name]["width"] <= m["job-" + name]["left"] + 0.5, "the icon of %s is not before its name %s" % (name, where)
                        assert m["job-" + name]["top"] - 6 < m["job-icon-" + name]["top"] + m["job-icon-" + name]["height"], "the icon of %s is not in its row %s" % (name, where)
                        icon, pill = m["job-pillicon-" + name], m["job-pill-" + name]
                        assert icon["text"] == PILL_ICON[pills[name]], "the pill icon of %s is %r, not the page's %r %s" % (name, icon["text"], PILL_ICON[pills[name]], where)
                        assert pill["left"] - 0.5 <= icon["left"] and icon["left"] + icon["width"] <= pill["left"] + pill["width"] + 0.5, "the pill's icon is outside its pill %s: %s %s" % (where, icon, pill)
                        assert abs(icon["width"] - 15) < 1 and abs(icon["height"] - 15) < 1, "the pill's icon is not the page's 15 points %s: %s" % (where, icon)
                    xs = {round(m["job-icon-" + n]["left"]) for n in icons}
                    assert len(xs) == 1, "the state icons do not share one x %s: %s" % (where, sorted(xs))
                    assert all(abs(m["job-icon-" + n]["width"] - 16) < 1 for n in icons), "the state icon is not the page's 16 points %s" % where
                    for name, pill in (("Work", "look"), ("Personal", "good"), ("Projects", "wait")):
                        assert m["pillicon-repo-" + name]["text"] == PILL_ICON[pill], "the repository %s has pill icon %r, not the page's %r %s" % (name, m["pillicon-repo-" + name]["text"], PILL_ICON[pill], where)
                    held_inside(m, got, width)
                    picture = Path(tmp) / ("pane-%d-%s.png" % (width, "dark" if dark else "light"))
                    drawn_in_the_pages_colours(d, m, got, dark, picture)
                    if SHOTS["dir"] and width == 1280:
                        d.ask("size", width=1280, height=900, dark=dark)
                        time.sleep(1.0)
                        shoot(d, dark)
        size(d, 1280, False)
    finally:
        clean(d)
        d.ask("size", width=1280, height=800, dark=False)


def case_status_repositories_are_the_pages_tiles_two_to_a_row(d, fx, base):
    """Each repository is a tile with its name, its line and its pill at the right, two to a row at the least width and at 1280, the second tile one gap (8 points) from the first and level
    with it, the third under the first. The changed files of a repository with changes are in a fold of its own, shut until its line is pressed."""
    need_screen()
    try:
        feed(d, rich_doc(), context_tab=False)
        names = ["Work", "Personal", "Projects", "Wikis, the whole of the shared knowledge folder", "System"]
        st = state(d)
        assert st["repos"] == names, st["repos"]

        def check(m, got):
            t = [m["repo-" + n] for n in names]
            for a, b in ((0, 1), (2, 3)):
                assert abs(t[a]["top"] - t[b]["top"]) < 1.5, "tiles %d and %d are not level: %s %s" % (a, b, t[a], t[b])
                assert abs(t[b]["left"] - (t[a]["left"] + t[a]["width"] + 8)) < 1.5, "tile %d is not one gap (8) from tile %d: %s %s" % (b, a, t[a], t[b])
                assert abs(t[a]["width"] - t[b]["width"]) < 1.5, "two tiles in a row are not one width"
            assert t[2]["top"] > t[0]["top"] + t[0]["height"] and abs(t[2]["top"] - (t[0]["top"] + t[0]["height"] + 8)) < 1.5, "the third tile is not under the first, one gap down: %s %s" % (t[0], t[2])
            assert abs(t[2]["left"] - t[0]["left"]) < 1.5 and t[4]["top"] > t[2]["top"], "the fifth tile is not on the third row"
            for n in names:
                tile, pill = m["repo-" + n], m["pillicon-repo-" + n]
                assert pill["left"] > tile["left"] + tile["width"] / 2 - 20, "%s: the pill is not at the right of its tile" % n
                assert pill["left"] + pill["width"] < tile["left"] + tile["width"] - 30, "%s: the pill is outside its tile, or its word has no room" % n
                assert tile["height"] < 80, "%s: a tile is %d points high: its name or line wrapped" % (n, tile["height"])
            assert m["card-repos"]["left"] < t[0]["left"] and t[1]["left"] + t[1]["width"] < m["card-repos"]["left"] + m["card-repos"]["width"], "the tiles are not inside the card"
        for width in SIZES:
            for dark in (False, True):
                d.ask("size", width=1280, height=800, dark=False)
                d.ask("size", width=width, height=TALL, dark=dark)
                time.sleep(0.8)
                m, got = marks(d)
                check(m, got)
        d.ask("size", width=1280, height=800, dark=False)
        assert state(d)["changes"] == [], "the changed files of a repository are listed before the line is opened: %s" % state(d)["changes"]
    finally:
        clean(d)


def case_status_the_cards_come_in_the_pages_order(d, fx, base):
    """The page puts the cards in two columns, the first, third and fifth on the left and the second and fourth on the right; one column of them reads the left column, then the right. A card
    the document has none of (no calls, no check beside a Context tab) leaves the others to take its place. Four combinations, each read from where the cards are drawn."""
    need_screen()
    try:
        for calls, context in ((True, False), (True, True), (False, True), (False, False)):
            body = doc(calls=None if not calls else calls_of())
            feed(d, body, context_tab=context)
            want = page_order(calls=calls, checks=not context)

            def check(m, got):
                drawn = sorted((v["top"], k[len("card-"):]) for k, v in m.items() if k.startswith("card-"))
                assert [n for _, n in drawn] == want, "calls %s, Context tab %s: the cards are %s, the page's order is %s" % (calls, context, [n for _, n in drawn], want)
            at_each_size(d, check)
            assert state(d)["cards"] == want, state(d)["cards"]
        assert page_order(calls=False, checks=False) == ["jobs", "wikis", "repos"], "the order the issue names: Scheduled jobs, then Wikis, then Repositories"
    finally:
        clean(d)


def calls_of():
    return calls()


def case_status_a_check_that_did_not_run_is_said_in_the_pages_words(d, fx, base):
    """The duty that runs the check answers that it ran and kept no result: the card says "The check did not run. Run python3 System/tools/check.py to see why." under its figures, in the
    page's words, until a run keeps a result. A duty held by another runner, and no word of the check, say nothing. With a Context tab there is no card, so no line."""
    need_screen()
    words = "The check did not run. Run python3 System/tools/check.py to see why."
    try:
        feed(d, doc(), context_tab=False)
        assert state(d)["notRun"] is False and "status-notrun" not in controls_or_none(d), "the card says the check did not run before any duty did"
        d.ask("statusfeed", duties={"outbox": {"role": "none"}, "release": {"started": False}})
        d.ask("statusfeed", duties={"check": {"busy": True}})
        assert state(d)["notRun"] is False, "a duty held by another runner says the check did not run"
        d.ask("statusfeed", duties={"check": {"ran": True, "kept": False}})
        assert state(d)["notRun"] is True, "the check ran and kept no result, and the tab does not say so"
        drawn_line(d, "status-notrun", words)
        m, got = marks(d)
        assert "card-checks" in m
        d.ask("statusfeed", duties={"check": {"ran": True, "kept": True}})
        assert state(d)["notRun"] is False, "a run that kept a result leaves the line up"
        d.ask("statusfeed", duties={"check": {"failed": True}})
        assert state(d)["notRun"] is True, "a duty that failed outright says nothing"
        checked = {"present": True, "state": "clear", "errors": 0, "warnings": 0, "meta": "", "kept": "", "words": "", "findings": [], "at": 5.0}
        feed(d, doc(check=dict(checked, at=5.0)), context_tab=False)
        d.ask("statusfeed", duties={"check": {"failed": True}})
        assert state(d)["notRun"] is True
        feed(d, doc(check=dict(checked, at=5.0)), context_tab=False)
        assert state(d)["notRun"] is True, "a document whose check is no newer than the one the line went up on takes the line away"
        feed(d, doc(check=dict(checked, at=9.0)), context_tab=False)
        assert state(d)["notRun"] is False, "a later run kept a result and the line stays up (M1)"
        d.ask("statusfeed", duties={"check": {"failed": True}})
        d.ask("statusfeed", contextTab=True)
        # The tab is left and chosen again, so the pane is shown anew: with no web view in the window (0.97.0) a window the cases never bring
        # forward is not drawn again on a model change alone, and the marks stayed as they were with the model right (choosing the tab it
        # was on passed alone and failed in a group). In the app the switch comes with the tabs document, which redraws the tab row.
        d.ask("todoact", do="tab", tab="overview")
        d.ask("statusact", do="tab")
        # A window out of sight (a case before this one in the run left it so: log final-4 says visible False) is not drawn at all, so its
        # marks cannot say the view was drawn again: there the model's cards are held, and the run says so. In sight, the marks are held.
        if d.ask("state").get("visible"):
            try:
                d.wait(lambda: "card-checks" not in marks(d)[0], 5, "no Checks card beside a Context tab (the view is drawn again after the switch)")
            except AssertionError as e:
                raise AssertionError("%s: window %s, state %s, marks %s" % (e, d.ask("state"), state(d), sorted(marks(d)[0])))
        else:
            assert "checks" not in state(d)["cards"], "a Checks card beside a Context tab: %r" % state(d)["cards"]
            print("      the window is out of sight: the model's cards are held, not the drawn marks")
        assert state(d)["notRun"] is True
        drawn_line(d, "status-notrun", words)
        # N1: at the app's start no document is held. The check fails at once, and the first document carries the result kept before: it does not take the line away.
        d.ask("statusfeed", clear=True)
        d.ask("statusfeed", duties={"check": {"failed": True}})
        assert state(d)["notRun"] is True
        feed(d, doc(check=dict(checked, at=5.0)), context_tab=False)
        assert state(d)["notRun"] is True, "the first document after a start takes the line away (N1)"
        drawn_line(d, "status-notrun", words)
        feed(d, doc(check=dict(checked, at=5.0)), context_tab=False)
        assert state(d)["notRun"] is True, "a document no newer than the first takes the line away (N1)"
        feed(d, doc(check=dict(checked, at=9.0)), context_tab=False)
        assert state(d)["notRun"] is False, "a newer result does not take the line away (N1)"
    finally:
        clean(d)


def case_status_a_disk_without_locks_is_said_in_the_helpers_words(d, fx, base):
    """The helper says `no-lock` in an error line that is not fatal, and in each duty's answer: the tab says in one line, at the top, that no duty ran and why. A later answer from a duty that did run
    takes the line away."""
    need_screen()
    words = "No duty ran: this disk does not allow file locks."
    try:
        feed(d, doc(), context_tab=False)
        assert state(d)["noLock"] == "", "the tab says no duty ran before any did"
        d.ask("livefeed", message={"type": "error", "code": "no-lock", "message": words, "fatal": False})
        assert state(d)["noLock"] == words, "the helper's error line did not reach the tab: %s" % state(d)
        drawn_line(d, "status-nolock", words)
        d.ask("statusfeed", duties={"outbox": {"no-lock": True}, "check": {"no-lock": True}})
        assert state(d)["noLock"] == words
        d.ask("statusfeed", duties={"outbox": {"failed": True}, "check": {"failed": True}})
        assert state(d)["noLock"] == words, "an answer in which every duty failed says nothing about locks, and takes the line away (N3)"
        drawn_line(d, "status-nolock", words)
        d.ask("statusfeed", duties={"outbox": {"ran": True}})
        assert state(d)["noLock"] == "", "a duty that ran leaves the line up"
    finally:
        clean(d)


def drawn_line(d, ident, words):
    """The line `ident` is on screen with `words`. When the accessibility tree is readable, a line that is not drawn fails the case (N4); when it is not, the model's flag stands alone."""
    controls = controls_or_none(d)
    if not controls:
        return
    assert ident in controls, "the line %s is not drawn: %s" % (ident, sorted(controls))
    said = controls[ident]
    assert words in (said["value"] or said["label"]), "the line is not the page's words: %s" % said


def controls_or_none(d):
    got = d.ask("statusax")
    return {i["ident"]: i for i in got["items"]} if got.get("trusted") else {}


def case_status_a_job_panel_opens_its_log_a_wiki_its_log_and_page_and_a_repository_copies_its_folder(d, fx, base):
    """Pressed through the controls: *Open log* in a job's panel asks to open the job's log (the file the document names); a wiki's name opens its log and its newest entry's title its page,
    and a wiki with no page has no link on it; a repository's line opens its changed files, and *Copy the folder's path* copies the folder's full path. Nothing is opened and the clipboard is
    never touched: the app records what it was asked."""
    need_screen()
    try:
        feed(d, doc(), context_tab=False)
        press(d, "status-job-acme-export")
        assert state(d)["open"] == ["acme-export"]
        press(d, "status-openlog-acme-export")
        press(d, "status-wikilog-Meetings")
        press(d, "status-wikipage-Meetings")
        got = state(d)["opened"]
        assert got == ["/jobs-folder/acme-export.log", "Wikis/Meetings/wiki/log.md", "Wikis/Meetings/wiki/sources/acme-kick-off.md"], "the links did not ask for the document's files: %s" % got
        c = controls(d)
        assert "status-wikilog-Knowledge" in c and "status-wikipage-Knowledge" not in c, "a wiki with nothing logged has a page to open: %s" % sorted(k for k in c if "wiki" in k)
        assert state(d)["changes"] == []
        press(d, "status-changes-Work")
        assert state(d)["changes"] == ["Work"], "the fold did not open: %s" % state(d)["changes"]
        press(d, "status-copy-Work")
        copied = state(d)["clipboard"]
        assert len(copied) == 1 and copied[0].startswith("/") and copied[0].endswith("/Zones/Work"), "Copy the folder's path did not copy the repository's folder: %s" % copied
    finally:
        clean(d)
        d.ask("size", width=1280, height=800, dark=False)


def case_status_a_healthy_workspace_shows_one_line(d, fx, base):
    """#1074: with nothing wrong the tab says "All good." and when Garrick looked, the document's own time, with *Show everything* under it and no card. A press on the switch
    draws every card and row as before, and the line stays; a second press takes them away again. A helper that sends no `look` draws every card and has no switch."""
    need_screen()
    try:
        feed(d, quiet(), context_tab=False, badge="")

        def check(m, got):
            assert m["allgood"]["text"] == "All good." and m["looked"]["text"] == "Garrick last looked on 5 Dec at 10:00.", {k: v["text"] for k, v in m.items()}
            assert not [k for k in m if k.startswith(("card-", "look-", "elsewhere"))], "more than the line is drawn: %s" % sorted(m)
            assert m["allgood"]["top"] < m["looked"]["top"] < m["everything"]["top"], "the switch is not under the line"
        at_each_size(d, check)
        press(d, "status-everything")
        st = state(d)
        assert st["everything"] is True and st["drawn"] == page_order(), st
        m = marks(d)[0]
        for ident in ("allgood", "card-jobs", "card-calls", "card-checks", "card-repos", "card-wikis", "job-brief", "job-birch-sync", "calls-job-brief"):          # the tiles are drawn as they are scrolled to
            assert ident in m, "%s is not drawn with Show everything on: %s" % (ident, sorted(m))
        press(d, "status-everything")
        assert state(d)["drawn"] == [] and state(d)["everything"] is False, state(d)
        older = quiet()
        del older["look"]
        d.ask("statusfeed", frozen=True, doc=older)
        st, c = state(d), controls(d)
        assert st["drawn"] == page_order() and not st["allGood"] and "status-everything" not in c, "an older helper's document: %s" % st
    finally:
        clean(d)


def case_status_what_is_wrong_shows_with_show_everything_off(d, fx, base):
    """#1074: a failed job, one that never ran, an old uncommitted change, a wiki log that does not read, a call that failed, the text on no backup, a check that did not run, a
    laptop copy, a disk without locks and a number that counts something no card draws: each is on the tab with the switch off, alone, and none is "All good."."""
    need_screen()
    never = job("acme-export", state="none", word="Waiting", pill="wait", say="not run yet", last="never")
    failed = job("acme-export", ok=False, word="Act now", pill="act", say="failed (exit 1)")
    fine = quiet()
    pending = {"present": True, "state": "failed", "errors": 0, "warnings": 0, "meta": "did not run", "kept": "", "findings": [],
               "words": "The check did not run. Run python3 System/tools/check.py to see why."}
    laptop = "This computer is a laptop copy. The scheduled jobs run on the home server, so Garrick cannot tell from here how they went."
    jobs = lambda row, **kw: dict(fine["jobs"], yours=[job("birch-sync"), row], **kw)  # noqa: E731
    seen = [
        ("a failed job", quiet(failed=1, jobs=jobs(failed, failed=1)), ["jobs"], "job-acme-export", "job-birch-sync"),
        ("a job that never ran", quiet(jobs=jobs(never)), ["jobs"], "job-acme-export", "job-birch-sync"),
        ("an old uncommitted change", quiet(repos=[doc()["repos"][0], fine["repos"][1]]), ["repos"], "repo-Work", "repo-Personal"),
        ("a repository that does not read", quiet(repos=[dict(fine["repos"][0], ok=False, pill="look", word="Look soon", said="could not be read"), fine["repos"][1]]), ["repos"], "repo-Work", "repo-Personal"),
        ("a published file that differs", quiet(drift=doc()["drift"]), ["repos"], "drift-0", "repo-Work"),
        ("a wiki log that does not read", quiet(wikis=[dict(fine["wikis"][0], ok=False, newest="log not read"), fine["wikis"][1]]), ["wikis"], "card-wikis", "job-brief"),
        ("a call that failed", quiet(calls=dict(fine["calls"], rows=calls()["rows"])), ["calls"], "calls-job-acme-export", "calls-job-brief"),
        ("no backup", quiet(jobs=dict(fine["jobs"], note="Garrick runs no backup on this Mac.", offer=True, empty="")), ["jobs"], "jobs-note", "job-brief"),
        ("a check that did not run", quiet(check=pending, lines=[("check", pending["words"])]), ["checks"], "card-checks", "look-check"),
        ("a laptop copy", quiet(lines=[("laptop", laptop)]), [], "look-laptop", "card-jobs"),
    ]
    try:
        for name, body, cards, there, gone in seen:
            feed(d, body, context_tab=False, badge="")
            time.sleep(0.4)
            st, m = state(d), marks(d)[0]
            assert not st["allGood"] and "allgood" not in m, "%s is called good: %s" % (name, st)
            assert st["drawn"] == cards and there in m and gone not in m, "%s: %s is drawn, with %s" % (name, st["drawn"], sorted(m))
        # beside a Context tab there is no Checks card: the tab says it itself
        feed(d, quiet(check=pending, lines=[("check", pending["words"])]), context_tab=True, badge="")
        time.sleep(0.4)
        assert marks(d)[0]["look-check"]["text"] == pending["words"] and not state(d)["allGood"], state(d)
        feed(d, quiet(), context_tab=True, badge="", duties={"check": {"ran": True, "kept": False}})
        assert not state(d)["allGood"], "a check that kept no result is called good"
        d.ask("statusfeed", clear=True)
        feed(d, quiet(), context_tab=True, badge="", duties={"check": {"no-lock": True}})
        assert not state(d)["allGood"], "a disk without locks is called good"
        d.ask("statusfeed", clear=True)
        feed(d, quiet(), context_tab=True, badge="1 thing needs attention")
        time.sleep(0.4)
        assert marks(d)[0]["elsewhere"]["text"] == "1 thing needs attention. The Overview says what." and not state(d)["allGood"], state(d)
    finally:
        clean(d)


def case_status_a_link_shows_a_card_that_is_left_out(d, fx, base):
    """#1074: a row elsewhere that leads to a card of this tab draws the card whole, with *Show everything* off, and the tab goes to it. When the tab is left the card goes again."""
    need_screen()
    try:
        feed(d, quiet(), context_tab=False, badge="")
        assert state(d)["drawn"] == [], state(d)
        d.ask("statusact", do="lead", text="repos")
        time.sleep(0.8)
        st, m = state(d), marks(d)[0]
        assert st["drawn"] == ["repos"] and "repo-Work" in m and "repo-Personal" in m and st["everything"] is False, st
        assert st["scrolledTo"][-1:] == ["repos"], st["scrolledTo"]
        d.ask("statusact", do="leave")
        d.ask("statusact", do="tab")
        assert state(d)["drawn"] == [], "the card stays after the tab was left"
    finally:
        clean(d)


def case_status_show_everything_is_kept_across_a_start(d, fx, base):
    """*Show everything* is still on after the app is started again, and its key is taken away when it is turned off. The key of the switch it replaces is not read: a person who had
    "Only what needs attention" on, and one who never touched it, both open on what needs attention (the scratch app's settings are left as found)."""
    need_screen()
    import subprocess
    d2 = None
    try:
        feed(d, quiet(), context_tab=False, badge="")
        press(d, "status-everything")
        assert state(d)["everything"] is True
        d.close()
        d2 = A.Drive(d.app, fx, fx.base / "app-status-everything-restart.log")
        A.native_ready(d2)
        assert d2.ask("status")["everything"] is True, "the switch is not kept across a start"
        d2.ask("statusfeed", everything=False)
        d2.close()
        subprocess.run(["defaults", "write", "local.garrick.status.scratch", "status.only", "-bool", "true"], capture_output=True)
        d2 = A.Drive(d.app, fx, fx.base / "app-status-everything-restart2.log")
        A.native_ready(d2)
        assert d2.ask("status")["everything"] is False, "the switch comes back on after it was turned off, or the old key is read as a choice"
    finally:
        clean(d)
        if d2:
            d2.close()
        for key in ("status.everything", "status.only"):
            subprocess.run(["defaults", "delete", "local.garrick.status.scratch", key], capture_output=True)


def titled_jobs():
    """One of Garrick's, one of the user's with a title of its own, one with no title (as an older core sends it) and one that failed."""
    own = dict(job("gr-sessions", garrick=True), title="Session history")
    mine = dict(job("backup-photos"), title="Photo backup to the home disk")
    bare = job("acme-sync", run=False, schedule="hourly")
    del bare["title"]
    failed = dict(job("gr-fetch", ok=False, word="Act now", pill="act", say="failed (exit 1)", tip="Failed (exit 1) at 06:00", cells=("good", "critical", "critical")), title="Mail fetch")
    return dict(doc(), jobs={"present": True, "failed": 1, "late": 0, "garrick": [own], "yours": [mine, bare, failed]})


def case_status_the_list_of_jobs_shows_titles(d, fx, base):
    """#992: each row shows the job's title and its technical name in a smaller line under it; a row with no title shows its name. *Run now*, the log link and the
    panel still find the job by its technical name, and a screen reader reads the title."""
    need_screen()
    try:
        feed(d, titled_jobs(), context_tab=False)

        if SHOTS["dir"]:
            folder = Path(SHOTS["dir"])
            folder.mkdir(parents=True, exist_ok=True)
            for width in SIZES:
                for dark in (False, True):
                    size(d, width, dark)
                    assert d.ask("snapshot", path=str(folder / ("Status jobs - %s - %d.png" % ("dark" if dark else "light", width)))).get("ok")
            size(d, 1280, False)

        def check(m, got):
            for name, title in (("gr-sessions", "Session history"), ("backup-photos", "Photo backup to the home disk"), ("gr-fetch", "Mail fetch"), ("acme-sync", "acme-sync")):
                assert "job-" + name in m, "no row of %s; drawn: %s" % (name, sorted(k for k in m if k.startswith("job")))
                assert m["job-" + name]["text"] == title, "the row of %s says %r" % (name, m["job-" + name]["text"])
                under = m["job-schedule-" + name]["text"]
                assert under.startswith(name + " \u00b7 ") if title != name else under == "hourly", "the line under %s is %r" % (name, under)
        at_each_size(d, check)
        c = controls(d)
        assert "Photo backup to the home disk" in (c["status-job-backup-photos"].get("label") or ""), "a screen reader does not read the title: %s" % c["status-job-backup-photos"]
        d.ask("bridge", clear=True)
        press(d, "status-run-gr-fetch")
        asked = acts(d, "run")
        assert asked == [{"verb": "run", "job": "gr-fetch"}], "Run now did not send the technical name: %s" % asked
        press(d, "status-job-gr-fetch")
        assert "status-openlog-gr-fetch" in controls(d), "the panel has no log link"
    finally:
        clean(d)


NOTE_ALL = 'Garrick runs no backup and no nightly check on this Mac. Both are optional. To add them, say "set up scheduled jobs" to your assistant.'


def no_jobs(note="", offer=False, empty="No scheduled jobs found."):
    """The jobs part of a workspace with no job, as the helper says it (#1057); the three keys are left out for an older helper."""
    part = {"present": False, "failed": 0, "late": 0, "garrick": [], "yours": []}
    if note or offer or empty != "No scheduled jobs found.":
        part.update(note=note, offer=offer, empty=empty)
    return dict(doc(failed=0), jobs=part)


def case_status_the_text_on_no_backup_has_not_now_and_older_helpers_draw_as_before(d, fx, base):
    """#1057: the card says what a missing backup or nightly job means, with *Not now*, which sends one request; after it the card says
    "No scheduled jobs". A laptop copy and an older helper draw today's line and no button."""
    need_screen()
    try:
        feed(d, no_jobs(NOTE_ALL, True), context_tab=False)
        if SHOTS["dir"]:
            folder = Path(SHOTS["dir"])
            folder.mkdir(parents=True, exist_ok=True)
            for width in SIZES:
                for dark in (False, True):
                    size(d, width, dark)
                    assert d.ask("snapshot", path=str(folder / ("Status no jobs - %s - %d.png" % ("dark" if dark else "light", width)))).get("ok")
            size(d, 1280, False)

        def check(m, got):
            assert m["jobs-note"]["text"] == NOTE_ALL and "jobs-empty" not in m, m.get("jobs-note")
        at_each_size(d, check)
        d.ask("bridge", clear=True)
        press(d, "status-jobs-notnow")
        assert acts(d, "jobs-note-hide") == [{"verb": "jobs-note-hide"}], "Not now did not send its one request"
        d.ask("statusfeed", frozen=True, doc=no_jobs(empty="No scheduled jobs"))
        m = marks(d)[0]
        assert "jobs-note" not in m and m["jobs-empty"]["text"] == "No scheduled jobs" and "status-jobs-notnow" not in controls(d), m.get("jobs-empty")
        d.ask("statusfeed", frozen=True, doc=no_jobs())                       # a laptop copy, or an older helper
        m = marks(d)[0]
        assert "jobs-note" not in m and m["jobs-empty"]["text"] == "No scheduled jobs found." and "status-jobs-notnow" not in controls(d), m.get("jobs-empty")
        # one of the two is there: its row and the one line that names the other
        missing = 'Garrick runs no backup on this Mac. It is optional. To add it, say "set up scheduled jobs" to your assistant.'
        d.ask("statusfeed", frozen=True, doc=dict(doc(failed=0), jobs={"present": True, "failed": 0, "late": 0, "note": missing, "offer": True,
                                                                       "empty": "No scheduled jobs found.", "garrick": [job("gr-nightly", garrick=True)], "yours": []}))
        m = marks(d)[0]
        assert m["jobs-note"]["text"] == missing and "job-gr-nightly" in m, sorted(m)
    finally:
        clean(d)


CASES = [
    ("Status is drawn by the app from the document", case_status_is_drawn_by_the_app_from_the_document),
    ("Status, a failed job says so and Run now sends the page's request", case_status_a_failed_job_says_so_and_run_now_sends_the_pages_request),
    ("Status, an old check result says how old it is", case_status_an_old_check_result_says_how_old_it_is),
    ("Status, with a Context tab there is no Checks card", case_status_with_a_context_tab_there_is_no_checks_card),
    ("Status, Fix sends the page's request", case_status_fix_sends_the_pages_request),
    ("Status, Show both is drawn for a drifted file and asks for the page's reveal", case_status_show_both_is_drawn_for_a_drifted_file_and_asks_for_the_pages_reveal),
    ("Status, the calls card is the cut-down one", case_status_the_calls_card_is_the_cut_down_one),
    ("Status, the job rows keep one column each and the cards equal margins", case_status_job_rows_keep_one_column_each),
    ("Status, stays chosen after Run now", case_status_stays_chosen_after_run_now),
    ("Status, the job and pill icons are the page's", case_status_the_job_and_pill_icons_are_the_pages),
    ("Status, repositories are the page's tiles two to a row", case_status_repositories_are_the_pages_tiles_two_to_a_row),
    ("Status, the cards come in the page's order", case_status_the_cards_come_in_the_pages_order),
    ("Status, a check that did not run is said in the page's words", case_status_a_check_that_did_not_run_is_said_in_the_pages_words),
    ("Status, a disk without locks is said in the helper's words", case_status_a_disk_without_locks_is_said_in_the_helpers_words),
    ("Status, a job panel opens its log, a wiki its log and page, and a repository copies its folder", case_status_a_job_panel_opens_its_log_a_wiki_its_log_and_page_and_a_repository_copies_its_folder),
    ("Status, a healthy workspace shows one line", case_status_a_healthy_workspace_shows_one_line),
    ("Status, what is wrong shows with Show everything off", case_status_what_is_wrong_shows_with_show_everything_off),
    ("Status, a link shows a card that is left out", case_status_a_link_shows_a_card_that_is_left_out),
    ("Status, Show everything is kept across a start", case_status_show_everything_is_kept_across_a_start),
    ("Status, the list of jobs shows titles and keeps the technical name under them", case_status_the_list_of_jobs_shows_titles),
    ("Status, a missing backup or nightly job is said, with Not now", case_status_the_text_on_no_backup_has_not_now_and_older_helpers_draw_as_before),
]


def case_status_an_old_garrick_is_said_with_its_two_buttons(d, fx, base):
    """0.120.0 (A1, #1081): the Status tab says an old release by the day the document gives, with *Check now* and *Tell me when one is out*; no day, no line."""
    need_screen()
    try:
        feed(d, doc(**{"from": "7 November"}))
        c = controls(d)
        assert c["status-old-check"]["role"] == "AXLink" or c["status-old-check"]["role"] == "AXButton", c["status-old-check"]
        assert "status-old-tell" in c and "status-old-line" in c, sorted(c)[:30]
        feed(d, doc(**{"from": ""}))
        end = time.time() + 10
        while time.time() < end and "status-old-line" in controls(d):
            time.sleep(0.3)
        assert "status-old-line" not in controls(d), "a document with no day drew the line"
    finally:
        clean(d)


CASES.append(("A1: Status says an old Garrick with its two buttons", case_status_an_old_garrick_is_said_with_its_two_buttons))
