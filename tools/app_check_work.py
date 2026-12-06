"""App cases of the Overview's Your work and Threads rows (0.91.1): the fold under a project's row, the todo chip, the hover card, the menus.

tools/app_check.py attaches them: `attach(module)` hands this file its helpers and adds the cases to CASES. Each case feeds the app a `work` document
of its own (as the helper would send it, invented names only), so what a row shows does not depend on the fixture's notes, and reads what the window's
accessibility tree and the app's own state say.
"""
import json
import time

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


# ---- C7: the hover card ----------------------------------------------------------------------------------------------

def card_units():
    plan = trow("Plan", "Acme Rollout", resumed="2026-12-01", session="idle")
    return [unit("Acme Rollout", [plan, trow("Launch", "Acme Rollout", resume=False)], session="working", newest=1),
            unit("Birch Fence", [trow("Survey", "Birch Fence"), trow("Quote", "Birch Fence")])]


def _body_case_hovering_a_row_opens_its_card_with_the_pages_content(d, fx, base):
    """A project row and a thread row open a card after 150 ms on the pointer, or at once on the keyboard's focus, and close 220 ms after the pointer
    leaves; the card says what the page's does, in its order, and its actions are the row's."""
    feed(d, units=card_units())
    d.ask("rowact", do="offers", zone="Work", project="Acme Rollout", value=["split"])
    d.ask("rowact", do="offers", zone="Work", project="Birch Fence", value=["join"])
    d.ask("rowact", do="fold", zone="Work", project="Acme Rollout")
    frames(d, present=["threads-more-Acme Rollout"])
    st = d.ask("worklist")
    assert st["cardOpen"] is None and st["cardOpened"] == 0, st["cardOpen"]
    # a project: the pointer arrives; the card opens once the delay the timer ran has passed (measured by the app, not by this case's own clock)
    d.ask("rowact", do="hover", zone="Work", project="Acme Rollout")
    d.wait(lambda: d.ask("worklist")["cardOpen"] is not None, 5, "the project's card")
    assert 0.14 <= d.ask("worklist")["openAfter"] < 1.0, d.ask("worklist")["openAfter"]
    card = d.ask("worklist")["card"]
    assert card[0] == "Acme Rollout" and card[1] == "project \u00b7 Work", card
    assert card[2] == "chips: acme | Active | One job", card
    assert card[3] == "Touched yesterday" and card[4] == "Session open in cmux, working", card
    assert card[-1] == "menu: Park | New thread here | Rename\u2026 | Split into separate jobs\u2026 | Delete\u2026", card
    assert card[-2].startswith("ways: "), card
    # the pointer moves onto the card: it stays past the closing delay; off it, it goes
    d.ask("rowact", do="unhover", zone="Work", project="Acme Rollout")
    assert d.ask("worklist")["closing"] is True, "the pointer left the row and no closing was waiting"
    d.ask("rowact", do="cardhover")
    assert d.ask("worklist")["closing"] is False and d.ask("worklist")["cardOpen"] is not None, "the pointer on the card did not hold it open"
    d.ask("rowact", do="cardleave")
    d.wait(lambda: d.ask("worklist")["cardOpen"] is None, 5, "the card to close")
    assert 0.21 <= d.ask("worklist")["closeAfter"] < 1.5, d.ask("worklist")["closeAfter"]
    # the other kind of project, and a thread
    d.ask("rowact", do="focus", zone="Work", project="Birch Fence")             # the keyboard: at once
    assert "Separate jobs" in d.ask("worklist")["card"][2], d.ask("worklist")["card"]
    assert d.ask("worklist")["card"][-1] == "menu: Park | New thread here | Rename\u2026 | Join into one job\u2026 | Delete\u2026", d.ask("worklist")["card"]
    d.ask("rowact", do="unhover", zone="Work", project="Birch Fence")
    d.wait(lambda: d.ask("worklist")["cardOpen"] is None, 5, "the card to close")
    d.ask("rowact", do="hover", zone="Work", project="Acme Rollout", thread="Plan")
    d.wait(lambda: d.ask("worklist")["cardOpen"] is not None, 5, "the thread's card")
    card = d.ask("worklist")["card"]
    assert card[0] == "Plan" and card[1] == "thread \u00b7 Work \u00b7 Acme Rollout", card
    assert "Touched 3 days ago \u00b7 Resume point dated 4 days ago" in card, card
    assert "Session open in cmux, idle" in card and card[-1] == "menu: Park | Rename\u2026 | Move\u2026 | Delete\u2026", card
    d.ask("rowact", do="unhover", zone="Work", project="Acme Rollout", thread="Plan")
    d.wait(lambda: d.ask("worklist")["cardOpen"] is None, 5, "the card to close")
    d.ask("rowact", do="hover", zone="Work", project="Acme Rollout", thread="Launch")
    d.wait(lambda: d.ask("worklist")["cardOpen"] is not None, 5, "the second thread's card")
    assert "Touched 3 days ago \u00b7 No resume block" in d.ask("worklist")["card"], d.ask("worklist")["card"]
    d.ask("rowact", do="unhover", zone="Work", project="Acme Rollout", thread="Launch")
    d.wait(lambda: d.ask("worklist")["cardOpen"] is None, 5, "the card to close")
    d.ask("rowact", do="fold", zone="Work", project="Acme Rollout")             # as a first launch has it
    # a row of Your work (new in 0.91.1) opens the same card
    rows = [work_row("Plan", "Acme Rollout", "Plan")]
    rows[0]["note"] = "Zones/Work/Acme Rollout/Threads/Plan/Plan.md"
    feed(d, rows=rows, units=card_units())
    d.ask("rowact", do="hover", work="pw-plan")
    d.wait(lambda: d.ask("worklist")["cardOpen"] is not None, 5, "the Your work row's card")
    card = d.ask("worklist")["card"]
    assert card[0] == "Plan" and "Resume point dated 4 days ago" in card[3], card
    d.ask("rowact", do="unhover", work="pw-plan")


def case_hovering_a_row_opens_its_card_with_the_pages_content(d, fx, base):
    try:
        ready(d)
        clean_folds(d)
        _body_case_hovering_a_row_opens_its_card_with_the_pages_content(d, fx, base)
    finally:
        try:
            clean_folds(d)
        except Exception:
            pass


case_hovering_a_row_opens_its_card_with_the_pages_content.seed = "overview"


# ---- C5: Park and Wake live in More, and Resume shows each app's icon ---------------------------------------------------

def _body_case_park_is_the_first_item_of_more_and_resume_shows_the_apps_icons(d, fx, base):
    """A row has no Park button: Park is the first item of its More menu (Wake on a parked row); a way of the Resume menu that opens in an app has that
    app's icon, one that opens in none has none, and the default keeps its words."""
    feed(d, units=card_units(), parked=[unit("Old Barn", [trow("Roof", "Old Barn", state="parked")])])
    d.ask("rowact", do="fold", zone="Work", project="Acme Rollout")
    tree = frames(d, present=["threads-resume-Plan", "threads-more-Plan", "threads-more-Acme Rollout"])
    assert "threads-resume-Plan" in tree and "threads-more-Plan" in tree and "threads-more-Acme Rollout" in tree, sorted(tree)[:40]
    assert not [k for k in tree if "park" in k.lower() or "wake" in k.lower()], "a Park or Wake button is drawn on a row: %s" % sorted(tree)
    d.ask("rowact", do="offers", zone="Work", project="Acme Rollout", value=[])
    assert d.ask("rowact", do="more", zone="Work", project="Acme Rollout")["items"][0] == "Park", "Park is not first in the project's More"
    assert d.ask("rowact", do="more", zone="Work", project="Acme Rollout", thread="Plan")["items"][:2] == ["Park", "Rename\u2026"]
    ways = d.ask("rowact", do="ways", zone="Work", project="Acme Rollout", thread="Plan")["ways"]
    assert ways, "the Resume menu has no way: the fixture has no launcher on"
    assert sum(1 for w in ways if w["default"]) == 1 and all(w["title"].endswith(" (default)") == w["default"] for w in ways), ways
    for w in ways:
        if w["k"] == "finder":
            assert w["app"] and w["app"].endswith("Finder.app"), "Reveal in Finder has no Finder icon: %s" % w
        assert (w["app"] is None) == (not w["app"]), w
    assert any(w["app"] for w in ways), "no way carries an app's icon: %s" % ways
    d.ask("rowact", do="fold", zone="Work", project="Acme Rollout")


def case_park_is_the_first_item_of_more_and_resume_shows_the_apps_icons(d, fx, base):
    try:
        ready(d)
        clean_folds(d)
        _body_case_park_is_the_first_item_of_more_and_resume_shows_the_apps_icons(d, fx, base)
    finally:
        try:
            clean_folds(d)
        except Exception:
            pass


case_park_is_the_first_item_of_more_and_resume_shows_the_apps_icons.seed = "overview"

def _body_case_one_click_on_a_rows_chip_acts_while_its_card_is_open(d, fx, base):
    """The first click on a row's todo chip acts while the row's card is open: the card does not take it. A real mouse-down and mouse-up go through the
    window's event queue, as the mouse sends them, because a transient popover closes on the first press outside it and the app never sees that press."""
    d.ask("back")
    rows = chip_rows()
    feed(d, rows=rows, units=card_units())
    frames(d, present=["todo-chip-pw-plan"])
    d.ask("focus")
    key = d.ask("state")["key"]
    d.ask("rowact", do="hover", work="pw-plan")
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
    d.ask("rowact", do="unhover", work="pw-plan")
    d.wait(lambda: d.ask("worklist")["cardOpen"] is None, 5, "the card to close")


def case_one_click_on_a_rows_chip_acts_while_its_card_is_open(d, fx, base):
    try:
        ready(d)
        clean_folds(d)
        _body_case_one_click_on_a_rows_chip_acts_while_its_card_is_open(d, fx, base)
    finally:
        try:
            d.ask("rowact", do="unhover", work="pw-plan")
            clean_folds(d)
        except Exception:
            pass


case_one_click_on_a_rows_chip_acts_while_its_card_is_open.seed = "overview"

CASES = [("a project's threads fold under its row and the fold is kept", case_a_projects_threads_fold_under_its_row_and_the_fold_is_kept),
         ("the todo chip is a button that lists its lines and ticks them", case_the_todo_chip_is_a_button_that_lists_its_lines_and_ticks_them),
         ("hovering a row opens its card with the page's content", case_hovering_a_row_opens_its_card_with_the_pages_content),
         ("one click on a row's chip acts while its card is open", case_one_click_on_a_rows_chip_acts_while_its_card_is_open),
         ("Park is the first item of More and Resume shows the apps' icons", case_park_is_the_first_item_of_more_and_resume_shows_the_apps_icons)]
