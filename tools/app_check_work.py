"""App cases of the Overview's Your work and Threads rows (0.91.1): the fold under a project's row, the todo chip, the card a click opens, the button and its menu.

tools/app_check.py attaches them: `attach(module)` hands this file its helpers and adds the cases to CASES. Each case feeds the app a `work` document
of its own (as the helper would send it, invented names only), so what a row shows does not depend on the fixture's notes, and reads what the window's
accessibility tree and the app's own state say.
"""
import json
import plistlib
import re
import shutil
import tempfile
import time
from pathlib import Path

A = None          # tools/app_check.py, as the run loaded it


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


# ---- the document the app is fed ----------------------------------------------------------------------------------

def chip(n, late=0, tip=""):
    return {"n": n, "late": late, "tip": tip or ("%d open action%s, none late" % (n, "" if n == 1 else "s"))}


def action(text, key="k1", zone="Work", file="Todo.md", late=False, when=None, said=""):
    return {"file": file, "key": key, "zone": zone, "text": text, "waiting": False, "late": late, "when": when, "field": when or "", "label": None,
            "also": 0, "in_note": False, "said": said}


def trow(thread, project, zone="Work", state="live", days=3, **kw):
    note = "Zones/%s/%s/Threads/%s/%s.md" % (zone, project, thread, thread)
    row = {"thread": thread, "project": project, "zone": zone, "say": thread, "state": state, "held": False, "note": note,
           "rel": "%s/Threads/%s/%s.md" % (project, thread, thread), "folder": "/w/" + note.rsplit("/", 1)[0], "days": days, "touched": None,
           "resume": True, "resumed": "2026-12-01", "late": False, "urgent": False, "chip": None, "checkpoint": None, "session": None, "desk": None,
           "party": ["acme"], "verbs": ["park", "rename"], "pa": [zone, "%s/Threads/%s/%s.md" % (project, thread, thread)]}
    row.update(kw)
    return row


def unit(project, threads, zone="Work", own=False, **kw):
    note = "Zones/%s/%s/%s.md" % (zone, project, project)
    out = {"project": project, "own": own, "say": project, "held": False, "hub": note, "note": note, "folder": "/w/" + note.rsplit("/", 1)[0],
           "session": None, "newest": 3, "late": 0, "bare": 0, "verbs": ["park"], "threads": threads}
    out.update(kw)
    return out


def work_row(name, project, thread, zone="Work", state="good", chip=None, actions=(), **kw):
    note = "Zones/%s/%s/Threads/%s/%s.md" % (zone, project, thread, thread)
    row = {"id": "pw-" + name.lower().replace(" ", "-"), "name": name, "zone": zone, "project": project, "thread": thread, "example": False,
           "note": note, "hub": None, "rel": "%s/Threads/%s/%s.md" % (project, thread, thread), "key": "%s/%s" % (zone, note),
           "folder": "/w/" + note.rsplit("/", 1)[0], "said": "Send the plan", "next": "send the plan", "why": "", "waiting": None, "mine": False, "ask": "",
           "moved": "2026-12-04", "state": state, "late": False, "chip": chip, "actions": list(actions), "desk": None}
    row.update(kw)
    return row


def feed(d, rows=(), units=(), parked=(), zone="Work"):
    doc = {"api": 1, "today": "2026-12-05", "rows": list(rows), "left": ["check chips"],
           "zones": [{"zone": zone, "linked": False, "live": sum(len(u["threads"]) for u in units), "late": 0, "done": 0, "units": list(units), "parked": list(parked)}]}
    d.ask("worklistfeed", doc=doc)
    return doc


def frames(d, present=(), absent=(), what="the rows to be drawn"):
    """Wait until the Overview reports each name in `present` and none in `absent`, and give back what it reports."""
    def ok():
        t = ax(d)
        return all(n in t for n in present) and not any(n in t for n in absent)
    d.wait(ok, 10, what + " (%s)" % sorted(ax(d))[:30])
    return ax(d)


def ax(d):
    """What the Overview has drawn, by name: the frames its views report (the accessibility tree does not show a hosted scroll area's views), as
    {name: frame}, for each view that has a size."""
    return {e["ident"]: e for e in d.ask("overview").get("frames") or [] if e.get("width", 0) > 0.5 and e.get("height", 0) > 0.5}


def ready(d):
    A.overview_ready(d)


def clean_folds(d):
    """The page's default for every fold the cases use (folded, no key kept): a case starts and ends from it, so none depends on another."""
    for project in ("Acme Rollout", "Birch Fence", "Old Barn"):
        for held in (False, True):
            d.ask("rowact", do="foldset", zone="Work", project=project, held=held)
    clean_zones(d)          # a zone's fold, too: one left folded would take every later Threads case's rows


def settled(d, test, what, seconds=5):
    """Wait on the app's own state, never on a stretch of time: a polled test with a limit."""
    d.wait(test, seconds, what)


# ---- C6: a project's threads fold under its row ---------------------------------------------------------------------

FOLD = "threads-fold-sub-work-acme-rollout"


def fold_units():
    return [unit("Acme Rollout", [trow("Plan", "Acme Rollout"), trow("Launch", "Acme Rollout")]),
            unit("Solo Job", [trow("Solo Job", "Solo Job")], own=True)]


def _body_case_a_projects_threads_fold_under_its_row_and_the_fold_is_kept(d, fx, base):
    """A project with threads has a chevron and starts folded; a click on it opens its threads and a click on the name folds them again; Resume and More
    do not fold it; a project that is its own one thread has none; the fold is kept across a launch."""
    feed(d, units=fold_units())
    tree = frames(d, present=[FOLD])
    assert FOLD in tree, "no chevron on a project with threads: %s" % sorted(k for k in tree if k.startswith("threads-"))
    assert not [k for k in tree if k.startswith("threads-fold-") and "solo" in k], "a project that is its own thread has a chevron"
    assert "threads-resume-Plan" not in tree and "threads-resume-Launch" not in tree, "the threads show before the project is opened"
    assert d.ask("worklist")["folds"] == [], d.ask("worklist")["folds"]
    d.ask("rowact", do="fold", zone="Work", project="Acme Rollout")                  # a click on the chevron or on the name
    tree = frames(d, present=["threads-resume-Plan", "threads-resume-Launch"])
    assert "threads-resume-Plan" in tree and "threads-resume-Launch" in tree, "the threads did not show after a click: %s" % sorted(tree)[:40]
    assert d.ask("worklist")["folds"] == ["sub-work-acme-rollout"]
    assert d.js("localStorage.getItem('garrick-fold-sub-work-acme-rollout')") is None, "the page's storage was written"
    # a launch again keeps it open
    d.close()
    d2 = A.Drive(d.app, fx, fx.base / "app-fold-restart.log")
    try:
        A.native_ready(d2)
        A.wait_helper(d2, "work")
        d2.ask("todoact", do="tab", tab="overview")
        d2.wait(lambda: d2.ask("overview")["shown"], 60, "the Overview after the restart")
        feed(d2, units=fold_units())
        frames(d2, present=[FOLD])
        assert d2.ask("worklist")["folds"] == ["sub-work-acme-rollout"], d2.ask("worklist")["folds"]
        assert "threads-resume-Plan" in ax(d2), "the fold was not kept across a launch"
        d2.ask("rowact", do="fold", zone="Work", project="Acme Rollout")             # a click again folds it
        frames(d2, absent=["threads-resume-Plan"])
        assert d2.ask("worklist")["folds"] == []
    finally:
        try:
            clean_folds(d2)
        finally:
            d2.close()


def case_a_projects_threads_fold_under_its_row_and_the_fold_is_kept(d, fx, base):
    try:
        ready(d)
        clean_folds(d)
        _body_case_a_projects_threads_fold_under_its_row_and_the_fold_is_kept(d, fx, base)
    finally:
        try:
            clean_folds(d)
        except Exception:
            pass


case_a_projects_threads_fold_under_its_row_and_the_fold_is_kept.seed = "overview"


# ---- C4: the todo chip is a control ---------------------------------------------------------------------------------

LATE_TIP = "1 of 2 open actions late: Send the plan, was due Wed 2 Dec. Click to list them"


def chip_rows():
    acts = [action("Send the plan", key="k-late", late=True, said="was due Wed 2 Dec"), action("Call Dana about dates", key="k-open", when="2026-12-09")]
    return [work_row("Plan", "Acme Rollout", "Plan", state="late", chip=chip(2, 1, LATE_TIP[:-len(". Click to list them")]), actions=acts),
            work_row("Launch", "Acme Rollout", "Launch", chip=chip(1), actions=[action("Book the room", key="k-room", when="2026-12-20")])]


def _body_case_the_todo_chip_is_a_button_that_lists_its_lines_and_ticks_them(d, fx, base):
    """On Your work the `todo N` chip is its own control: red when a line is late, with its own words, and a click lists the piece's open lines with
    their boxes; a tick goes through the Todo tab's verb. The same chip on the Threads card's rows."""
    units = [unit("Acme Rollout", [trow("Plan", "Acme Rollout", chip=chip(2, 1, LATE_TIP), note="Zones/Work/Acme Rollout/Threads/Plan/Plan.md"),
                                  trow("Launch", "Acme Rollout", chip=chip(1))])]
    rows = chip_rows()
    for r, t in zip(rows, ("Plan", "Launch")):
        r["note"] = "Zones/Work/Acme Rollout/Threads/%s/%s.md" % (t, t)
    feed(d, rows=rows, units=units)
    d.ask("rowact", do="fold", zone="Work", project="Acme Rollout")
    tree = frames(d, present=["todo-chip-pw-plan", "todo-chip-pw-launch", "threads-resume-Plan"])
    assert not [k for k in tree if k.startswith("todo-label-")], "a chip with lines to list is drawn as a plain label: %s" % sorted(tree)
    assert "todo-chip-pw-plan" in tree and "todo-chip-pw-launch" in tree, "no chip button on a piece: %s" % sorted(k for k in tree if k.startswith("todo-"))
    said = d.ask("rowact", do="list", row="pw-plan")
    assert said["tip"] == LATE_TIP[:-len(". Click to list them")] and said["late"] == 1, said
    assert said["head"] == "2 open \u00b7 1 late", said
    assert [(l["text"], l["meta"], l["late"]) for l in said["lines"]] == [("Send the plan", "was due Wed 2 Dec", True), ("Call Dana about dates", "Due Wed 9 Dec", False)], said["lines"]
    # the same chip on the Threads card's rows: a button, with the same lines behind it
    assert [k for k in tree if k.startswith("todo-chip-thread-")], "the Threads card's rows have no chip button: %s" % sorted(k for k in tree if "chip" in k)
    # a tick is the Todo tab's verb
    d.ask("todoact", do="tab", tab="overview")
    d.ask("rowact", do="tick", text="Send the plan")
    d.wait(lambda: any(m.get("act", {}).get("verb") == "todo-done" for m in d.bridge()), 15, "the tick to be sent")
    sent = [m["act"] for m in d.bridge() if m.get("act", {}).get("verb") == "todo-done"]
    assert sent[-1].get("zone") == "Work" and sent[-1].get("keys") == ["k-late"] and sent[-1].get("file") == "Todo.md", sent
    assert d.ask("rowact", do="list", row="pw-plan")["lines"][0]["done"] is True, "the box is not ticked"
    # a refused tick puts the box back and the list says why
    d.ask("reply", request=sent[-1], said={"ok": False, "say": "Not now."})
    d.wait(lambda: d.ask("rowact", do="list", row="pw-plan")["said"] == "Not now.", 10, "the refusal's sentence in the list")
    assert d.ask("rowact", do="list", row="pw-plan")["lines"][0]["done"] is False, "the refused box stayed ticked"


def case_the_todo_chip_is_a_button_that_lists_its_lines_and_ticks_them(d, fx, base):
    try:
        ready(d)
        clean_folds(d)
        _body_case_the_todo_chip_is_a_button_that_lists_its_lines_and_ticks_them(d, fx, base)
    finally:
        try:
            clean_folds(d)
        except Exception:
            pass


case_the_todo_chip_is_a_button_that_lists_its_lines_and_ticks_them.seed = "overview"


# ---- T1: a click opens the card ---------------------------------------------------------------------------------------------

def card_units():
    plan = trow("Plan", "Acme Rollout", resumed="2026-12-01", session="idle")
    return [unit("Acme Rollout", [plan, trow("Launch", "Acme Rollout", resume=False)], session="working", newest=1),
            unit("Birch Fence", [trow("Survey", "Birch Fence"), trow("Quote", "Birch Fence")])]


def opens(d):
    return d.ask("worklist")["cardOpen"]


def click(d, ident):
    """A real click, through the window's event queue, on the view the Overview reports under `ident`."""
    d.ask("rowact", do="click", ident=ident)


def _body_case_a_click_opens_a_rows_card_and_hover_only_lights_it(d, fx, base):
    """The pointer rests on a row for a second and no card opens; a click on the row opens its card and a second click closes it; a click on its button,
    its chevron or a click elsewhere never opens one; a click on another row moves the card; Space or Return opens it and Escape closes it. The card says what
    the page's does, in its order."""
    d.ask("back")
    feed(d, units=card_units())
    d.ask("focus")                       # the window takes the clicks as the key window does
    d.ask("rowact", do="offers", zone="Work", project="Acme Rollout", value=["split"])
    d.ask("rowact", do="offers", zone="Work", project="Birch Fence", value=["join"])
    d.ask("rowact", do="fold", zone="Work", project="Acme Rollout")
    frames(d, present=["threads-menu-Acme Rollout", "threads-name-Acme Rollout", "threads-name-Plan", "threads-name-Birch Fence", "threads-resume-Plan", "threads-find"])
    assert opens(d) is None and d.ask("worklist")["cardOpened"] == 0
    # the pointer rests on a project row and on a thread row for a second: nothing opens (a stretch of time is the point: the old card opened after 150 ms)
    for args in (dict(project="Acme Rollout"), dict(project="Acme Rollout", thread="Plan")):
        d.ask("rowact", do="hover", zone="Work", **args)
        time.sleep(1.0)
        st = d.ask("worklist")
        assert st["cardOpen"] is None and st["cardOpened"] == 0, "the pointer resting on %s opened a card: %s" % (args, st["cardOpen"])
        assert st["lit"] is not None, "the row under the pointer is not lit"
        d.ask("rowact", do="unhover", zone="Work", **args)
    # a click on the project's name opens its card, a second click closes it
    click(d, "threads-name-Acme Rollout")
    d.wait(lambda: opens(d) is not None, 5, "the card to open on a click")
    card = d.ask("worklist")["card"]
    assert card[0] == "Acme Rollout" and card[1] == "project \u00b7 Work", card
    assert card[2] == "chips: acme | Active | One job", card
    assert card[3] == "Touched yesterday" and card[4] == "Session open in cmux, working", card
    assert card[-1] == "menu: Park | New thread here | Rename\u2026 | Split into separate jobs\u2026 | Delete\u2026", card
    assert card[-2].startswith("ways: "), card
    click(d, "threads-name-Acme Rollout")
    d.wait(lambda: opens(d) is None, 5, "the card to close on a second click")
    # a thread row, then another row: the card moves
    click(d, "threads-name-Plan")
    d.wait(lambda: opens(d) is not None, 5, "the thread's card")
    card = d.ask("worklist")["card"]
    assert card[0] == "Plan" and card[1] == "thread \u00b7 Work \u00b7 Acme Rollout", card
    assert "Touched 3 days ago \u00b7 Resume point dated 4 days ago" in card, card
    assert "Session open in cmux, idle" in card and card[-1] == "menu: Park | Rename\u2026 | Move\u2026 | Delete\u2026", card
    click(d, "threads-name-Birch Fence")
    d.wait(lambda: "Birch Fence" in (opens(d) or "") and "Plan" not in (opens(d) or ""), 5, "the card to move to the other row")
    assert d.ask("worklist")["card"][0] == "Birch Fence" and "Separate jobs" in d.ask("worklist")["card"][2], d.ask("worklist")["card"]
    # Escape, as a key press through the window, closes the card the click opened
    d.ask("rowact", do="escapekey")
    d.wait(lambda: opens(d) is None, 5, "a real Escape key to close the card")
    # a click on a row's button acts and opens no card; the chevron folds and opens none
    before = d.ask("worklist")["cardOpened"]
    sent = d.ask("worklist")["threadsOpened"]
    click(d, "threads-resume-Plan")
    d.wait(lambda: d.ask("worklist")["threadsOpened"] == sent + 1, 5, "the button to take the click")
    click(d, "threads-fold-sub-work-acme-rollout")
    d.wait(lambda: d.ask("worklist")["folds"] == [], 5, "the chevron to fold the project")
    time.sleep(0.5)
    assert opens(d) is None and d.ask("worklist")["cardOpened"] == before, "a click on a button or the chevron opened a card"
    # a click outside the card and its row closes a card a real click opened
    click(d, "threads-name-Birch Fence")
    d.wait(lambda: opens(d) is not None, 5, "a real click to open a card before the click outside")
    click(d, "threads-find")
    d.wait(lambda: opens(d) is None, 5, "the card to close on a real click outside")
    # the keyboard opens it, Escape closes it
    d.ask("rowact", do="fold", zone="Work", project="Acme Rollout")
    frames(d, present=["threads-name-Plan"])
    d.ask("rowact", do="focus", zone="Work", project="Acme Rollout", thread="Plan")
    d.wait(lambda: opens(d) is not None and "Plan" in opens(d), 5, "the card to open on the focused row (open: %s)" % opens(d))
    d.wait(lambda: "_NSPopoverWindow" in d.ask("rowact", do="taps")["windows"], 5, "the card to be drawn before the key")
    d.ask("rowact", do="escapekey")
    d.wait(lambda: opens(d) is None, 5, "a real Escape key to close the card the keyboard opened")
    # a row of Your work (new in 0.91.1) opens the same card
    rows = [work_row("Plan", "Acme Rollout", "Plan")]
    rows[0]["note"] = "Zones/Work/Acme Rollout/Threads/Plan/Plan.md"
    feed(d, rows=rows, units=card_units())
    d.ask("rowact", do="tap", work="pw-plan")
    d.wait(lambda: opens(d) is not None, 5, "the Your work row's card")
    card = d.ask("worklist")["card"]
    assert card[0] == "Plan" and "Resume point dated 4 days ago" in card[3], card
    d.ask("rowact", do="tap", work="pw-plan")
    assert opens(d) is None


def case_a_click_opens_a_rows_card_and_hover_only_lights_it(d, fx, base):
    try:
        ready(d)
        clean_folds(d)
        _body_case_a_click_opens_a_rows_card_and_hover_only_lights_it(d, fx, base)
    finally:
        try:
            d.ask("rowact", do="escape")
            clean_folds(d)
        except Exception:
            pass


case_a_click_opens_a_rows_card_and_hover_only_lights_it.seed = "overview"


# ---- T1, on the page: the same rule in the page's own Threads card --------------------------------------------------------

PAGE_ROW = "document.querySelector('.thread:not(.proj)[data-card]')"
PAGE_CARD = "(function(){var c=document.getElementById('tcard');return!c||c.hidden})()"          # the card is made when a first row opens it


def page_event(d, code):
    d.js("(function(){var r=%s;%s;return 0})()" % (PAGE_ROW, code))


def case_on_the_page_a_click_opens_a_rows_card_and_resting_the_pointer_opens_none(d, fx, base):
    """The page's own card: the pointer rests on a row for a second and no card opens; a click opens it and a second click closes it; a click outside the
    card and its row, and Escape, close it; a click on another row moves the card there."""
    d.wait(lambda: d.js("!!" + PAGE_ROW), 60, "the page's Threads card")
    try:
        page_event(d, "r.dispatchEvent(new MouseEvent('mouseenter',{bubbles:false}))")
        time.sleep(1.0)
        assert d.js(PAGE_CARD) is True, "the pointer resting on a row opened its card"
        page_event(d, "r.dispatchEvent(new MouseEvent('click',{bubbles:true}))")
        assert d.js(PAGE_CARD) is False and d.js("%s.classList.contains('on')" % PAGE_ROW) is True, "a click on the row did not open its card"
        page_event(d, "r.dispatchEvent(new MouseEvent('click',{bubbles:true}))")
        assert d.js(PAGE_CARD) is True, "a second click did not close the card"
        page_event(d, "r.dispatchEvent(new MouseEvent('click',{bubbles:true}))")
        d.js("(function(){document.body.dispatchEvent(new MouseEvent('click',{bubbles:true}));return 0})()")
        assert d.js(PAGE_CARD) is True, "a click outside the card and its row did not close it"
        page_event(d, "r.dispatchEvent(new MouseEvent('click',{bubbles:true}))")
        d.js("(function(){document.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}));return 0})()")
        assert d.js(PAGE_CARD) is True, "Escape did not close the card"
        # Space on the focused row opens it
        page_event(d, "r.focus();r.dispatchEvent(new KeyboardEvent('keydown',{key:' ',bubbles:true,cancelable:true}))")
        assert d.js(PAGE_CARD) is False, "Space on the row did not open its card"
        # a click on another row moves the card
        d.js("(function(){var rs=document.querySelectorAll('.thread:not(.proj)[data-card]');rs[rs.length-1].dispatchEvent(new MouseEvent('click',{bubbles:true}));return 0})()")
        assert d.js(PAGE_CARD) is False and d.js("%s.classList.contains('on')" % PAGE_ROW) is False, "a click on another row did not move the card"
    finally:
        d.js("(function(){document.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}));return 0})()")


def case_on_the_page_a_one_job_projects_row_has_the_button(d, fx, base):
    """The page's project row of a project set to one job has a button named after the default way, Reveal, Resume or Open, that opens no card; a project set
    to separate jobs, and a thread, have none; a click on the project's name opens its card."""
    d.wait(lambda: d.js("!!document.querySelector('.thread.proj[data-card]')"), 60, "the page's project rows")
    kept = d.js("localStorage.getItem('garrick-default')")
    try:
        found = d.js("JSON.stringify([].map.call(document.querySelectorAll('.thread.proj'),function(r){var b=r.querySelector('.rbtn');return[r.querySelector('.t>a').textContent,b?b.textContent:null]}))")
        rows = json.loads(found)
        with_button = [r for r in rows if r[1]]
        assert with_button, "no project row of the page has the button (rows: %s)" % rows
        assert not d.js("!!document.querySelector('.thread:not(.proj) .rbtn')"), "a thread's row has the button"
        for way, word in (("finder", "Reveal"), ("cmux", "Resume"), ("note", "Open")):
            d.js("localStorage.setItem('garrick-default',%s);0" % json.dumps(way))
            d.js("(function(){var r=document.querySelector('.thread.proj .rbtn').closest('.thread');r.dispatchEvent(new MouseEvent('mouseenter',{bubbles:false}));return 0})()")
            got = d.js("document.querySelector('.thread.proj .rbtn').textContent")
            if way == "cmux" and got == "Open":
                continue          # the page has cmux only where it is installed; the word then follows the note
            assert got == word, "with %s as the default the button says %r, not %r" % (way, got, word)
        d.js("(function(){document.querySelector('.thread.proj .rbtn').dispatchEvent(new MouseEvent('click',{bubbles:true,cancelable:true}));return 0})()")
        assert d.js(PAGE_CARD) is True, "the button opened the card"
        d.js("(function(){var rs=[].slice.call(document.querySelectorAll('.thread.proj .rbtn')).map(function(b){return b.closest('.thread')}),r=rs.filter(function(r){var t=r.getBoundingClientRect().top;return t>=0&&t<innerHeight-60})[0]||rs[0];r.id='t0912';r.style.cssText='position:fixed;top:20px;left:20px;width:600px;background:#fff;z-index:50';return 0})()")
        d.js("(function(){document.getElementById('t0912').querySelector('.t>a').dispatchEvent(new MouseEvent('click',{bubbles:true,cancelable:true}));return 0})()")
        assert d.js(PAGE_CARD) is False, "a click on the project's name did not open its card (%s)" % d.js("(function(){var r=document.getElementById('t0912'),b=r.getBoundingClientRect(),c=document.getElementById('tcard');return JSON.stringify({top:b.top,bottom:b.bottom,h:innerHeight,on:r.classList.contains('on'),card:c?c.getAttribute('aria-label'):null,listing:!!r.querySelector('.tpop:not([hidden])'),name:r.querySelector('.t>a').textContent})})()")
    finally:
        d.js("(function(){document.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}));var k=%s;if(k===null)localStorage.removeItem('garrick-default');else localStorage.setItem('garrick-default',k);return 0})()" % json.dumps(kept))



# ---- T2: one button named after the default way, and one menu ---------------------------------------------------------

def one_job_units():
    """A one-job project with two threads, a separate-jobs project with two, and a project that is its own one thread."""
    return [unit("Acme Rollout", [trow("Plan", "Acme Rollout"), trow("Launch", "Acme Rollout")], newest=7),
            unit("Birch Fence", [trow("Survey", "Birch Fence"), trow("Quote", "Birch Fence")]),
            unit("Solo Job", [trow("Solo Job", "Solo Job")], own=True)]


def set_offers(d):
    d.ask("rowact", do="offers", zone="Work", project="Acme Rollout", value=["split"])          # one job
    d.ask("rowact", do="offers", zone="Work", project="Birch Fence", value=["join"])            # separate jobs
    d.ask("rowact", do="offers", zone="Work", project="Solo Job", value=["split"])


def set_default(d, way):
    d.js("localStorage.setItem('garrick-default',%s);document.dispatchEvent(new Event('change',{bubbles:true}));0" % json.dumps(way))
    d.wait(lambda: d.ask("worklist")["default"] == way, 10, "the default way to be " + way)


def _body_case_the_rows_button_is_named_after_the_default_way_and_has_one_menu(d, fx, base):
    """Finder as the default: every row's button says Reveal; cmux: Resume; the note: Open; the tooltip names the app. The chevron opens one menu that lists the
    ways and then what the card lists, in the same order, for a thread, a one-job project and a separate-jobs project; Delete is last and set apart. No row has
    More and the card has no Checks button."""
    d.wait(lambda: d.ask("worklist").get("enabled"), 90, "the app to draw its lists")
    d.wait(lambda: d.ask("worklist")["launchers"], 30, "the page's launchers to reach the list")
    kept = d.js("localStorage.getItem('garrick-launchers')")
    d.js("localStorage.setItem('garrick-launchers',JSON.stringify({cmux:true,claude:true,codex:true}));document.dispatchEvent(new Event('change',{bubbles:true}));0")
    apps = Path(tempfile.mkdtemp(prefix="garrick-apps-"))
    try:
        d.ask("launcherfolders", folders=[str(apps)])
        d.wait(lambda: d.ask("worklist")["launchers"] == ["finder"], 15, "only Finder with no app installed (now %s)" % d.ask("worklist")["launchers"])
        for name, bundle, scheme in (("cmux", "com.cmuxterm.app", None), ("Claude", "com.anthropic.claudefordesktop", "claude")):
            info = apps / (name + ".app") / "Contents"
            info.mkdir(parents=True)
            plist = {"CFBundleIdentifier": bundle}
            if scheme:
                plist["CFBundleURLTypes"] = [{"CFBundleURLSchemes": [scheme]}]
            with (info / "Info.plist").open("wb") as f:
                plistlib.dump(plist, f)
        d.ask("launcherfolders", folders=[str(apps)])
        d.wait(lambda: d.ask("worklist")["launchers"] == ["finder", "cmux", "claude"], 15, "the installed apps to reach the list (now %s)" % d.ask("worklist")["launchers"])
        feed(d, units=one_job_units())
        set_offers(d)
        d.ask("rowact", do="fold", zone="Work", project="Acme Rollout")
        d.ask("rowact", do="fold", zone="Work", project="Birch Fence")
        frames(d, present=["threads-resume-Plan", "threads-resume-Survey", "threads-resume-Solo Job"])
        # the button's word follows the default way, on every row
        for way, word, tip in (("finder", "Reveal", "Reveal in Finder"), ("cmux", "Resume", "Resume in cmux"), ("note", "Open", None)):
            set_default(d, way)
            labels = d.ask("rowact", do="buttons", zone="Work")["buttons"]
            rows = {k: v for k, v in labels.items() if "/" in k}
            assert rows and set(rows.values()) == {word}, "with %s as the default the buttons say %s" % (way, rows)
            frames(d, present=["threads-resume-" + name for name in ("Plan", "Survey", "Solo Job")])          # the button is drawn on those rows
            menu = d.ask("rowact", do="menu", zone="Work", project="Acme Rollout", thread="Plan")
            assert menu["button"] == word, menu
            if tip:
                assert menu["help"] == tip, menu["help"]
            else:
                assert menu["help"].startswith("Open the note"), menu["help"]
        # one menu: the ways, the default marked, then what the card lists; Delete last behind a divider
        set_default(d, "finder")
        for kind, args in (("a thread", dict(project="Acme Rollout", thread="Plan")), ("a one-job project", dict(project="Acme Rollout")),
                           ("a separate-jobs project", dict(project="Birch Fence"))):
            menu = d.ask("rowact", do="menu", zone="Work", **args)
            entries = menu["entries"]
            assert entries[-1] == "Delete\u2026" and entries[-2] == "-", "Delete is not set apart at the end of the menu of %s: %s" % (kind, entries)
            assert any(e.endswith(" (default)") for e in entries[:3]), "no way is marked default in the menu of %s: %s" % (kind, entries)
            assert "Reveal in Finder (default)" in entries, entries
            assert entries.index("Park") > entries.index("Reveal in Finder (default)"), entries
            d.ask("rowact", do="tap", zone="Work", **args)
            d.wait(lambda: d.ask("worklist")["cardOpen"] is not None, 5, "the card of " + kind)
            assert d.ask("worklist")["cardEntries"] == entries, "the card of %s lists %s, the menu %s" % (kind, d.ask("worklist")["cardEntries"], entries)
            d.ask("rowact", do="tap", zone="Work", **args)
            d.wait(lambda: d.ask("worklist")["cardOpen"] is None, 5, "the card of %s to close" % kind)
        # no More on any row, no Checks in the card, a menu on every row
        tree = ax(d)
        assert not [k for k in tree if k.startswith("threads-more-")], "a row has More: %s" % sorted(k for k in tree if "more" in k)
        assert "threads-menu-Plan" in tree and "threads-menu-Acme Rollout" in tree and "threads-menu-Birch Fence" in tree, sorted(tree)[:50]
    finally:
        try:
            d.js("localStorage.removeItem('garrick-default');localStorage.%s;document.dispatchEvent(new Event('change',{bubbles:true}));0"
                 % ("removeItem('garrick-launchers')" if kept is None else "setItem('garrick-launchers'," + json.dumps(kept) + ")"))
        finally:
            d.ask("launcherfolders", folders=None)
            shutil.rmtree(apps, ignore_errors=True)


def case_the_rows_button_is_named_after_the_default_way_and_has_one_menu(d, fx, base):
    try:
        ready(d)
        clean_folds(d)
        _body_case_the_rows_button_is_named_after_the_default_way_and_has_one_menu(d, fx, base)
    finally:
        try:
            clean_folds(d)
        except Exception:
            pass


case_the_rows_button_is_named_after_the_default_way_and_has_one_menu.seed = "overview"


def _body_case_the_menu_leads_with_the_ways_and_resume_shows_the_apps_icons(d, fx, base):
    """A row has no Park button: Park is the first thing of its menu after the ways (Wake on a parked row); a way that opens in an app has that app's icon, one
    that opens in none has none, and the default keeps its words."""
    feed(d, units=card_units(), parked=[unit("Old Barn", [trow("Roof", "Old Barn", state="parked")])])
    d.ask("rowact", do="fold", zone="Work", project="Acme Rollout")
    tree = frames(d, present=["threads-resume-Plan", "threads-menu-Plan", "threads-menu-Acme Rollout"])
    assert not [k for k in tree if "park" in k.lower() or "wake" in k.lower()], "a Park or Wake button is drawn on a row: %s" % sorted(tree)
    d.ask("rowact", do="offers", zone="Work", project="Acme Rollout", value=[])
    project = d.ask("rowact", do="menu", zone="Work", project="Acme Rollout")["entries"]
    thread = d.ask("rowact", do="menu", zone="Work", project="Acme Rollout", thread="Plan")["entries"]
    assert [e for e in project if e not in ("-",) and not e.endswith(")") and "Open" not in e and "Reveal" not in e][0] == "Park", project
    assert thread[thread.index("Park") + 1:thread.index("Park") + 3] == ["-", "Rename\u2026"], thread
    ways = d.ask("rowact", do="ways", zone="Work", project="Acme Rollout", thread="Plan")["ways"]
    assert ways, "the menu has no way: the fixture has no launcher on"
    assert sum(1 for w in ways if w["default"]) == 1 and all(w["title"].endswith(" (default)") == w["default"] for w in ways), ways
    for w in ways:
        if w["k"] == "finder":
            assert w["app"] and w["app"].endswith("Finder.app"), "Reveal in Finder has no Finder icon: %s" % w
        assert (w["app"] is None) == (not w["app"]), w
    assert any(w["app"] for w in ways), "no way carries an app's icon: %s" % ways
    d.ask("rowact", do="fold", zone="Work", project="Acme Rollout")


def case_the_menu_leads_with_the_ways_and_resume_shows_the_apps_icons(d, fx, base):
    try:
        ready(d)
        clean_folds(d)
        _body_case_the_menu_leads_with_the_ways_and_resume_shows_the_apps_icons(d, fx, base)
    finally:
        try:
            clean_folds(d)
        except Exception:
            pass


case_the_menu_leads_with_the_ways_and_resume_shows_the_apps_icons.seed = "overview"

# ---- T5: the graph card's details panel -------------------------------------------------------------------------------------

PANEL_FILL = ("var p=d.getElementById('gpop');p.hidden=false;p.innerHTML='<h4>Many links</h4><div class=\"glinks\">'+"
              "Array.apply(null,Array(90)).map(function(_,i){return '<button type=\"button\"><i></i><span>note '+i+'</span></button>'}).join('')+'</div>';")


def panel_in_frame(d, width, height):
    """The card's own page in a frame of `width` x `height`, a node's panel filled with many links: where the panel sits against the graph (`gwrap`)."""
    A.card_js(d, "(function(){var old=document.getElementById('t5');if(old)old.remove();var f=document.createElement('iframe');f.id='t5';"
               "f.style.cssText='position:fixed;left:0;top:0;border:0;z-index:99;width:%dpx;height:%dpx';"
               "document.body.appendChild(f);var c=f.contentDocument;c.open();c.write(document.documentElement.outerHTML.replace(/<script[\\s\\S]*?<\\/script>/g,''));c.close();return 0})()" % (width, height))
    d.wait(lambda: A.card_js(d, "(function(){var f=document.getElementById('t5');return !!f.contentDocument&&f.contentDocument.readyState==='complete'&&!!f.contentDocument.getElementById('gpop')})()") is True,
           20, "the frame's page")
    return json.loads(A.card_js(d, "(function(){var f=document.getElementById('t5'),d=f.contentDocument;" + PANEL_FILL +
                             "var w=d.querySelector('.gwrap').getBoundingClientRect(),r=p.getBoundingClientRect();"
                             "return JSON.stringify({gw:w.width,gh:w.height,gl:w.left,gt:w.top,pl:r.left-w.left,pt:r.top-w.top,pw:r.width,ph:r.height,scrolls:p.scrollHeight>p.clientHeight,"
                             "excard:d.documentElement.classList.contains('excard')})})()"))


def case_the_graph_cards_details_panel_leaves_at_least_half_the_graph_visible(d, fx, base):
    """#806: a node's panel sits at the right, at most 264 points and half the graph's width, as high as the graph less its margins, and scrolls inside; where the
    graph is under about 520 points wide it is a bottom sheet at most 45% high. The card's own page is drawn at 700 x 440 and at 400 wide in a frame; the
    card in the window is read as it stands."""
    A.set_graph_place(d, fx, "on")
    try:
        A.overview_ready(d)
        d.wait(lambda: "graph" in d.ask("overview")["visible"], 60, "the graph card")
        d.wait(lambda: d.ask("cardjs", code="document.readyState").get("result") == "complete", 30, "the card's page")
        d.ask("size", width=1200, height=800, dark=False)
        time.sleep(A.SETTLE + 1)
        got = json.loads(A.card_js(d, "(function(){var d=document;" + PANEL_FILL + "var w=d.querySelector('.gwrap').getBoundingClientRect(),r=p.getBoundingClientRect();"
                                    "return JSON.stringify({gw:w.width,gh:w.height,pl:r.left-w.left,pw:r.width,ph:r.height,scrolls:p.scrollHeight>p.clientHeight})})()"))
        assert got["pw"] <= 264.5 and got["pw"] <= got["gw"] / 2 + 0.5, "the panel in the card is %s wide on a graph %s wide" % (got["pw"], got["gw"])
        assert got["pl"] + got["pw"] >= got["gw"] - 12, "the panel is not at the right of the graph: %s" % got
        assert got["ph"] <= got["gh"] - 19, "the panel is taller than the graph less its margins: %s" % got
        assert got["scrolls"] is True, "the panel does not scroll inside: %s" % got
        assert (got["gw"] - got["pw"]) * got["gh"] >= got["gw"] * got["gh"] / 2, "the panel covers more than half the graph: %s" % got
        wide = panel_in_frame(d, 700, 440)
        assert wide["excard"] is True, wide
        assert wide["pw"] <= 264.5 and wide["pw"] <= wide["gw"] / 2 + 0.5 and wide["gw"] - wide["pw"] >= wide["gw"] / 2, "at 700 x 440 the panel is %s on a graph %s wide" % (wide["pw"], wide["gw"])
        assert wide["pl"] + wide["pw"] >= wide["gw"] - 12 and wide["ph"] <= wide["gh"] - 19 and wide["scrolls"], wide
        narrow = panel_in_frame(d, 400, 440)
        assert narrow["ph"] <= narrow["gh"] * 0.45 + 0.5, "at 400 wide the sheet is %s of %s high" % (narrow["ph"], narrow["gh"])
        assert narrow["pt"] + narrow["ph"] >= narrow["gh"] - 12, "at 400 wide the panel is not a bottom sheet: %s" % narrow
        assert narrow["scrolls"] is True, narrow
    finally:
        try:
            A.card_js(d, "(function(){var f=document.getElementById('t5');if(f)f.remove();return 0})()")
        finally:
            d.ask("size", width=1200, height=800, dark=False)
            A.set_graph_place(d, fx, None)


# ---- T3: a project set to one job has the button ----------------------------------------------------------------------------

def _body_case_a_one_job_project_has_the_button_and_a_separate_jobs_project_has_none(d, fx, base):
    """A project set to one job, with threads, has the button and its day count on its row, and a press opens the hub's resume point; a project set to
    separate jobs has the chevron menu and no button."""
    d.ask("back")
    feed(d, units=one_job_units())
    d.ask("focus")
    set_offers(d)
    frames(d, present=["threads-menu-Birch Fence", "threads-resume-Acme Rollout", "threads-resume-Solo Job"], what="the one-job project's button")
    tree = ax(d)
    assert "threads-resume-Birch Fence" not in tree, "a project set to separate jobs has a button: %s" % sorted(k for k in tree if "Birch" in k)
    assert "threads-menu-Birch Fence" in tree, "a project set to separate jobs has no menu"
    labels = d.ask("rowact", do="buttons", zone="Work")["buttons"]
    assert labels["Acme Rollout"] and labels["Acme Rollout"] == labels["Acme Rollout/Plan"], labels
    assert labels["Birch Fence"] == "", labels
    # the days since its newest change stand on the one-job row, as on a thread's
    said = d.ask("rowact", do="buttons", zone="Work")["days"]
    assert said.get("Acme Rollout") == "7d" and "Birch Fence" not in said, "the day count of the one-job project's row (its newest change is 7 days; a separate-jobs project has none): %s" % said
    # a press opens the hub, not a thread's note
    sent = d.ask("worklist")["threadsOpened"]
    click(d, "threads-resume-Acme Rollout")
    d.wait(lambda: d.ask("worklist")["threadsOpened"] == sent + 1, 5, "the button to take the click")
    opened = d.ask("worklist")["threadsOpenedLast"]
    assert opened["note"].endswith("/Zones/Work/Acme Rollout/Acme Rollout.md") and opened["name"] == "Acme Rollout", opened
    # the page's switch decides: with the project changed to separate jobs the button goes, and back
    d.ask("rowact", do="offers", zone="Work", project="Acme Rollout", value=["join"])
    frames(d, absent=["threads-resume-Acme Rollout"], what="the button to go when the project is separate jobs")
    d.ask("rowact", do="offers", zone="Work", project="Acme Rollout", value=["split"])
    frames(d, present=["threads-resume-Acme Rollout"], what="the button to come back")


def case_a_one_job_project_has_the_button_and_a_separate_jobs_project_has_none(d, fx, base):
    try:
        ready(d)
        clean_folds(d)
        _body_case_a_one_job_project_has_the_button_and_a_separate_jobs_project_has_none(d, fx, base)
    finally:
        try:
            clean_folds(d)
        except Exception:
            pass


case_a_one_job_project_has_the_button_and_a_separate_jobs_project_has_none.seed = "overview"


# ---- T4: a zone folds from its heading --------------------------------------------------------------------------------------

def zone_units():
    late = trow("Late One", "Acme Rollout", late=True)
    return [unit("Acme Rollout", [trow("Plan", "Acme Rollout"), late]), unit("Birch Fence", [trow("Survey", "Birch Fence")])]


def clean_zones(d):
    d.ask("rowact", do="zonefold", zone="Work", value=False)


def _body_case_a_zone_folds_from_its_heading_and_the_fold_is_kept(d, fx, base):
    """Each zone's heading has a chevron: a click on it folds or opens the zone, its Parked fold with it; a folded zone keeps its live and late counts; the
    fold is kept across a launch, starts open, and Reset view opens it again."""
    d.ask("back")
    stored = d.js("localStorage.getItem('garrick-fold-zone-work')")
    feed(d, units=zone_units(), parked=[unit("Old Barn", [trow("Roof", "Old Barn", state="parked")])])
    d.ask("focus")
    tree = frames(d, present=["threads-zone-work", "threads-name-Acme Rollout"])
    assert d.ask("worklist")["zoneFolds"] == [] and "threads-name-Birch Fence" in tree, "a zone does not start open"
    assert d.ask("worklist")["zoneSaid"]["Work"] == "3 live · 1 late", d.ask("worklist")["zoneSaid"]
    click(d, "threads-zone-work")                                  # a click on the heading folds the zone
    tree = frames(d, absent=["threads-name-Acme Rollout", "threads-name-Birch Fence"], what="the zone's rows to go")
    assert "threads-zone-work" in tree and d.ask("worklist")["zoneFolds"] == ["zone-work"], d.ask("worklist")["zoneFolds"]
    assert d.ask("worklist")["zoneSaid"]["Work"] == "3 live · 1 late", "a folded zone lost its counts"
    assert d.js("localStorage.getItem('garrick-fold-zone-work')") == stored, "the page's storage was written"
    # a launch again keeps it folded
    d.close()
    d2 = A.Drive(d.app, fx, fx.base / "app-zone-restart.log")
    try:
        A.native_ready(d2)
        A.wait_helper(d2, "work")
        d2.ask("todoact", do="tab", tab="overview")
        d2.wait(lambda: d2.ask("overview")["shown"], 60, "the Overview after the restart")
        feed(d2, units=zone_units())
        frames(d2, present=["threads-zone-work"])
        assert d2.ask("worklist")["zoneFolds"] == ["zone-work"], "the fold was not kept across a launch: %s" % d2.ask("worklist")["zoneFolds"]
        assert "threads-name-Acme Rollout" not in ax(d2), "the zone shows its rows after a launch"
        d2.ask("rowact", do="zonefold", zone="Work")                # a click again opens it
        frames(d2, present=["threads-name-Acme Rollout"])
        assert d2.ask("worklist")["zoneFolds"] == []
        # Reset view opens a folded zone
        d2.ask("rowact", do="zonefold", zone="Work", value=True)
        frames(d2, absent=["threads-name-Acme Rollout"])
        d2.js("window.webkit.messageHandlers.garrick.postMessage({resetOverview:true});0")
        d2.wait(lambda: d2.ask("worklist")["zoneFolds"] == [], 10, "Reset view to open the zone")
        frames(d2, present=["threads-name-Acme Rollout"])
    finally:
        try:
            d2.ask("rowact", do="zonefold", zone="Work", value=False)
            clean_folds(d2)
        finally:
            d2.close()


def case_a_zone_folds_from_its_heading_and_the_fold_is_kept(d, fx, base):
    try:
        ready(d)
        clean_folds(d)
        clean_zones(d)
        _body_case_a_zone_folds_from_its_heading_and_the_fold_is_kept(d, fx, base)
    finally:
        try:
            clean_zones(d)
            clean_folds(d)
        except Exception:
            pass


case_a_zone_folds_from_its_heading_and_the_fold_is_kept.seed = "overview"


def _body_case_one_click_on_a_rows_chip_acts_while_its_card_is_open(d, fx, base):
    """The first click on a row's todo chip acts while the row's card is open: the card does not take it. A real mouse-down and mouse-up go through the
    window's event queue, as the mouse sends them, because a transient popover closes on the first press outside it and the app never sees that press."""
    d.ask("back")
    rows = chip_rows()
    feed(d, rows=rows, units=card_units())
    frames(d, present=["todo-chip-pw-plan"])
    d.ask("focus")
    key = d.ask("state")["key"]
    d.ask("rowact", do="tap", work="pw-plan")
    d.wait(lambda: d.ask("worklist")["cardOpen"] is not None, 5, "the Your work row's card")
    try:
        d.wait(lambda: d.ask("rowact", do="taps")["windows"], 5, "the card to be drawn on the screen")
    except AssertionError:
        raise AssertionError("no card on the screen: %s" % d.ask("rowact", do="taps")["all"])
    assert d.ask("state")["key"] == key, "the card took the key window from the window it opened over"
    before = d.ask("rowact", do="taps")["taps"]
    d.ask("rowact", do="click", ident="todo-chip-pw-plan")
    try:
        d.wait(lambda: d.ask("rowact", do="taps")["taps"] > before, 5, "the chip to take the click")
    except AssertionError:
        raise AssertionError("the first click on the chip did not reach it while the card was open (taps %s, windows %s)" % (before, d.ask("rowact", do="taps")["windows"]))
    assert d.ask("rowact", do="taps")["taps"] == before + 1, "one click, not more, reached the chip"
    d.ask("rowact", do="escape")
    d.wait(lambda: d.ask("worklist")["cardOpen"] is None, 5, "the card to close")


def case_one_click_on_a_rows_chip_acts_while_its_card_is_open(d, fx, base):
    try:
        ready(d)
        clean_folds(d)
        _body_case_one_click_on_a_rows_chip_acts_while_its_card_is_open(d, fx, base)
    finally:
        try:
            d.ask("rowact", do="escape")
            clean_folds(d)
        except Exception:
            pass


case_one_click_on_a_rows_chip_acts_while_its_card_is_open.seed = "overview"

CASES = [("a project's threads fold under its row and the fold is kept", case_a_projects_threads_fold_under_its_row_and_the_fold_is_kept),
         ("the todo chip is a button that lists its lines and ticks them", case_the_todo_chip_is_a_button_that_lists_its_lines_and_ticks_them),
         ("a click opens a row's card and hover only lights it", case_a_click_opens_a_rows_card_and_hover_only_lights_it),
         ("on the page a click opens a row's card and resting the pointer opens none", case_on_the_page_a_click_opens_a_rows_card_and_resting_the_pointer_opens_none),
         ("on the page a one-job project's row has the button", case_on_the_page_a_one_job_projects_row_has_the_button),
         ("one click on a row's chip acts while its card is open", case_one_click_on_a_rows_chip_acts_while_its_card_is_open),
         ("the graph card's details panel leaves at least half the graph visible", case_the_graph_cards_details_panel_leaves_at_least_half_the_graph_visible),
         ("a one-job project has the button and a separate-jobs project has none", case_a_one_job_project_has_the_button_and_a_separate_jobs_project_has_none),
         ("a zone folds from its heading and the fold is kept", case_a_zone_folds_from_its_heading_and_the_fold_is_kept),
         ("the row's button is named after the default way and has one menu", case_the_rows_button_is_named_after_the_default_way_and_has_one_menu),
         ("the menu leads with the ways and Resume shows the apps' icons", case_the_menu_leads_with_the_ways_and_resume_shows_the_apps_icons)]
