"""App cases of the Todo tab (0.91.2, 0.94.0): a flat list (a heading for each project, a smaller one for each thread, one line for each action, no card), the room
a line takes, the untriaged lines shown once, the date only when there is one, and the fold a project keeps.

tools/app_check.py attaches them: `attach(module)` hands this file its helpers and adds the cases to CASES. Each case feeds the app a `todo` document of its own
(as the helper would send it, invented names only) and reads what the window's accessibility tree says: where each heading and each line is drawn.
"""
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

A = None          # tools/app_check.py, as the run loaded it
ZONE = "Work"
PROJECT = "Acme Rollout"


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


def scrub_defaults():
    """The scratch app's saved view, filter and fold of the Todo tab taken away, for a case whose second launch could not be made: no later case starts from them."""
    for key in ("todo.view", "todo.filter", "garrick-todo-fold-%s-%s" % (ZONE, PROJECT)):
        subprocess.run(["defaults", "delete", "local.garrick.status.scratch", key], capture_output=True)


# ---- the document the app is fed ----------------------------------------------------------------------------------

def line(n, text, thread="", project=PROJECT, section="Next", source="", **kw):
    """One action as the helper sends it: `source` is the trailing `· [[Name]]` the tab takes off the text and shows on the line's second line."""
    row = {"file": "Todo.md", "key": "%016x" % n, "section": section, "text": text + (" · [[%s]]" % source if source else ""), "label": thread or None,
           "project": project, "tname": thread, "unsure": False, "note": None, "when": None, "late": False, "done": False, "waiting": section == "Waiting on",
           "priority": None, "also": []}
    row.update(kw)
    return row


def doc(rows, zone=ZONE, done=()):
    return {"today": "2026-12-05", "zones": [{"zone": zone, "file": "Todo.md", "groups": [{"name": "Next", "rows": list(rows)}], "done": list(done),
                                               "open": len(rows), "late": sum(1 for r in rows if r["late"]), "undated": sum(1 for r in rows if not r["when"])}]}


def two_threads():
    """A project with two threads and no lines of its own: three lines under each thread, one of them waiting on someone, one named by another source."""
    return [line(1, "Draft the notice", "Plan", source="Plan"), line(2, "Book the room", "Plan", source="Plan"),
            line(3, "Ask Birch for the figures", "Plan", section="Waiting on", source="Plan"),
            line(4, "Send the invitations", "Launch", source="Plan"), line(5, "Order the banners", "Launch", source="Launch"),
            line(6, "Check the stock", "Launch", late=True, when="2026-12-01", source="Launch")]


def doc_groups(groups, zone=ZONE, done=()):
    """A document whose lines are in several groups, the helper's way: `groups` is [(name, rows)]."""
    rows = [r for _, g in groups for r in g]
    return {"today": "2026-12-05", "zones": [{"zone": zone, "file": "Todo.md", "groups": [{"name": n, "rows": list(g)} for n, g in groups], "done": list(done),
                                               "open": len(rows), "late": sum(1 for r in rows if r["late"]), "undated": sum(1 for r in rows if not r["when"])}]}


def open_tab(d, document, view):
    """The Todo tab, in the Flat or the Threaded view, on a document of the case's own."""
    A.native_ready(d)
    d.ask("todofold", do=view)
    d.ask("todofeed", doc=document)
    d.ask("todoact", do="zone", zone=ZONE)
    d.ask("todoact", do="tab", tab="todo")
    d.wait(lambda: d.ask("todo")["paneShown"] and d.ask("todo")["selected"] == "todo", 20, "the Todo tab")


def open_threaded(d, rows, done=()):
    """The Todo tab, Threaded view, on a document of the case's own."""
    A.native_ready(d)
    d.ask("todofold", do="threaded")
    d.ask("todofeed", doc=doc(rows, done=done))
    d.ask("todoact", do="zone", zone=ZONE)
    d.ask("todoact", do="tab", tab="todo")
    d.wait(lambda: d.ask("todo")["paneShown"] and d.ask("todo")["selected"] == "todo", 20, "the Todo tab")


def drawn(d):
    """What the Todo tab's Threaded view has drawn, by name: {ident: {top, left, width, height, text}} in the window, from the view's own geometry (the drive's
    `todomarks`; the accessibility tree does not show a hosted scroll area's views)."""
    return {e["ident"]: e for e in d.ask("todomarks").get("marks") or []}


def wait_drawn(d, ident_prefix, count, what):
    d.wait(lambda: len([k for k in drawn(d) if k.startswith(ident_prefix)]) >= count, 15, what)
    return drawn(d)


def clean(d):
    """The view as a case finds it: flat, the project open and no key kept."""
    d.ask("todofold", do="clear", zone=ZONE, project=PROJECT)
    d.ask("todofold", do="show", value="all")
    d.ask("todofold", do="flat")


# ---- the Threaded view is one list ---------------------------------------------------------------------------------

def case_the_threaded_todo_view_is_one_list_with_headings_and_no_box(d, fx, base):
    """A project with two threads and no lines of its own: one project heading, two thread headings, each thread one step in from its project and its lines one more,
    one x for the lines of a level, no box around anything (the heading is one step in from the add line's edge, not a card's two), and each line says in grey after its
    words only what its heading does not."""
    try:
        open_threaded(d, two_threads(), done=[line(9, "Sent the minutes", "Plan", done=True), line(10, "Paid the hall", "Launch", done=True)])
        tree = wait_drawn(d, "todo-line-", 6, "the six lines")
        projects = [k for k in tree if k.startswith("todo-project-") and k != "todo-project-Done today"]
        threads = [k for k in tree if k.startswith("todo-thread-")]
        assert projects == ["todo-project-" + PROJECT], "one project heading wanted, drawn: %s" % projects
        assert sorted(threads) == ["todo-thread-Launch", "todo-thread-Plan"], "two thread headings wanted, drawn: %s" % threads
        head = tree["todo-project-" + PROJECT]
        add = tree["todo-add"]
        # no card: the project's heading sits inside the list's own edge by one line's padding (8 points), where a card would have put it 16 in
        assert abs(head["left"] - (add["left"] + 8)) < 1.5, "the project heading is not at the list's edge plus a line's padding, as a heading with no card is (%s, %s)" % (head["left"], add["left"])
        for name in ("Plan", "Launch"):
            th = tree["todo-thread-" + name]
            assert abs(th["left"] - (head["left"] + 20)) < 1.5, "thread %s is not one step (20 points) in from its project's heading (%s, %s)" % (name, th["left"], head["left"])
            assert th["top"] > head["top"], "thread %s is above its project" % name
            assert th["height"] < head["height"] + 1, "thread %s is a bigger heading than its project's" % name
        lefts = {round(tree["todo-line-%016x" % key]["left"]) for key in (1, 2, 3, 4, 5, 6)}
        assert len(lefts) == 1, "the lines of one level are not at one x: %s" % lefts
        assert min(lefts) >= round(tree["todo-thread-Plan"]["left"]) + 8, "a line is not one step in from its thread's heading (%s, %s)" % (lefts, tree["todo-thread-Plan"]["left"])
        # one line says in grey after its words only what its heading does not: the section as words, a source that is not the heading's; nothing when there is nothing to say
        said = {key: tree["todo-line-%016x" % key]["text"] for key in (1, 2, 3, 4, 5, 6)}
        assert said[1] == "Draft the notice" and said[2] == "Book the room", "a line whose source is its heading's says more than its words: %s" % said
        assert said[3].endswith("·  waiting on") and "Plan" not in said[3], "the waiting line does not say so after its words, or says its thread again: %r" % said[3]
        assert said[4] == "Send the invitations   ·  Plan", "a line whose source is not its heading does not name it: %r" % said[4]
        assert said[5] == "Order the banners" and said[6] == "Check the stock", "a line repeats its thread's name: %s" % said
        assert not any("Inbox" in v for v in said.values()), "a line says Inbox: %s" % said
        assert tree["todo-project-Done today"]["text"] == "Done today 2", "Done today does not count its lines: %s" % tree["todo-project-Done today"]
        # Show: Late keeps only the headings that have a line under them, and Done today counts what it lists
        d.ask("todofold", do="show", value="late")
        d.wait(lambda: len([k for k in drawn(d) if k.startswith("todo-line-")]) == 1, 15, "only the late line")
        tree = drawn(d)
        heads = sorted(k for k in tree if (k.startswith("todo-project-") or k.startswith("todo-thread-")))
        assert heads == ["todo-project-" + PROJECT, "todo-thread-Launch"], "a heading with nothing under it is drawn under Show: Late: %s" % heads
        assert tree["todo-project-" + PROJECT]["text"] == "%s 1 1 late" % PROJECT, tree["todo-project-" + PROJECT]
    finally:
        clean(d)


# ---- what nobody has triaged is shown once ------------------------------------------------------------------------------

def swept():
    """Three lines the sweep brought in (in the Inbox, in two projects) and two that were triaged: the Inbox group is first in the helper's document."""
    inbox = [line(21, "Send Dana the revised price sheet", "Pricing", project="Acme Corp", section="Inbox", source="Dana on the pricing call"),
             line(22, "Check the volume tiers with Birch & Co", "Pricing", project="Acme Corp", section="Inbox"),
             line(23, "Book the venue", "", project="Launch Plan", section="Inbox", source="Standup")]
    triaged = [line(24, "Review the draft contract", "Pricing", project="Acme Corp", source="Pricing"),
               line(25, "Order the banners", "", project="Launch Plan", when="2026-12-09")]
    return inbox, triaged


def case_the_untriaged_lines_are_one_group_and_no_line_carries_a_chip_for_it(d, fx, base):
    """The lines the sweep brought in are one group named *Not sorted yet* with their count, in the Flat view and at the top of the Threaded one, and no line
    of either view carries the word Inbox; in the Threaded view the group leaves the projects' own counts."""
    inbox, triaged = swept()
    document = doc_groups([("Inbox", inbox), ("Next", triaged)])
    try:
        open_tab(d, document, "threaded")
        tree = wait_drawn(d, "todo-line-", 5, "the five lines")
        assert tree["todo-project-Acme Corp"]["text"] == "Acme Corp 1", "a project counts a line the group already shows: %r" % tree["todo-project-Acme Corp"]["text"]
        group = tree.get("todo-project-Not sorted yet")
        assert group and group["text"] == "Not sorted yet 3", "the untriaged group does not say what it is and how many: %r" % group
        others = [v for k, v in tree.items() if k.startswith("todo-project-") and k != "todo-project-Not sorted yet"]
        assert others and all(group["top"] < v["top"] for v in others), "the untriaged group is not the first heading: %s" % sorted((v["top"], v["text"]) for v in others + [group])
        words = [v["text"] for k, v in tree.items() if k.startswith("todo-line-")]
        assert not any("Inbox" in w or "inbox" in w for w in words), "a line says Inbox: %s" % words
        sweep_line = tree["todo-line-%016x" % 21]["text"]
        assert sweep_line == "Send Dana the revised price sheet   ·  Dana on the pricing call  ·  Pricing in Acme Corp", "a line of the group does not say its source and its thread with its project after its words: %r" % sweep_line
        d.ask("todofold", do="flat")
        d.wait(lambda: "todo-group-Inbox" in drawn(d) and "todo-project-Not sorted yet" not in drawn(d), 15, "the Flat view")
        tree = wait_drawn(d, "todo-line-", 5, "the five lines of the Flat view")
        assert tree["todo-group-Inbox"]["text"] == "Not sorted yet 3", "the Flat view's group is named %r" % tree["todo-group-Inbox"]["text"]
        assert tree["todo-group-Inbox"]["top"] < tree["todo-group-Next"]["top"], "the untriaged group is not above the others"
        words = [v["text"] for k, v in tree.items() if k.startswith("todo-line-")]
        assert not any("Inbox" in w or "inbox" in w for w in words), "a line of the Flat view says Inbox: %s" % words
        assert tree["todo-line-%016x" % 22]["text"] == "Check the volume tiers with Birch & Co   ·  Pricing in Acme Corp", "a Flat line does not say its thread with its project after its words: %r" % tree["todo-line-%016x" % 22]["text"]
    finally:
        clean(d)


def case_a_lines_date_shows_only_when_it_is_set_and_to_the_pointer_the_choice_and_the_keyboard(d, fx, base):
    """A line with a date shows it at its end; a line without one has its *＋ date* hidden until the line is chosen. The control is there all the time."""
    rows = [line(31, "Pay the invoice", "Plan", source="Plan", when="2026-12-09"), line(32, "Phone the printer", "Plan", source="Plan"), line(33, "Missed one", "Plan", source="Plan", late=True, when="2026-12-01")]
    try:
        open_threaded(d, rows)
        tree = wait_drawn(d, "todo-date-", 3, "the three dates")
        assert tree["todo-date-%016x" % 31]["text"] == "Due Wed 9 Dec", "a set date is not shown: %r" % tree["todo-date-%016x" % 31]["text"]
        assert tree["todo-date-%016x" % 33]["text"] == "Due Tue 1 Dec", "a late date is not shown: %r" % tree["todo-date-%016x" % 33]["text"]
        assert tree["todo-date-%016x" % 32]["text"] == "", "a line with no date shows ＋ date all the time: %r" % tree["todo-date-%016x" % 32]["text"]
        edges = {round(v["left"] + v["width"]) for k, v in tree.items() if k.startswith("todo-date-")}
        assert len(edges) == 1, "a hidden date moves the others: %s" % sorted(edges)
        d.ask("todoact", do="select", key="%016x" % 32)
        d.wait(lambda: drawn(d).get("todo-date-%016x" % 32, {}).get("text") == "＋ date", 10, "＋ date on the chosen line")
    finally:
        d.ask("todoact", do="select", key="")
        clean(d)


# ---- the room a line takes -------------------------------------------------------------------------------------------

def case_a_tall_window_shows_at_least_twelve_one_line_actions_in_the_threaded_todo_view(d, fx, base):
    """A window 1,400 points high shows at least twelve one-line actions, each about 40 points, in a list the window's whole width between the page's 30-point margins."""
    rows = [line(n, "Action number %d" % n, "Plan" if n % 2 else "Launch", source="Plan" if n % 2 else "Launch") for n in range(1, 21)]
    try:
        open_threaded(d, rows)
        got = d.ask("size", width=1280, height=1400, dark=False)
        assert got["height"] >= 1390, "the window is %r high, not 1400" % got.get("height")
        tree = wait_drawn(d, "todo-line-", 12, "twelve lines")
        tree = drawn(d)
        view = tree["todo-scroll"]
        lines = [v for k, v in tree.items() if k.startswith("todo-line-")]
        shown = [l for l in lines if l["top"] >= view["top"] and l["top"] + l["height"] <= view["top"] + view["height"]]
        assert len(shown) >= 12, "%d lines fit a list %d high, not twelve" % (len(shown), view["height"])
        tall = [l["height"] for l in lines if l["height"] > 44]
        assert not tall, "a one-line action takes more than 44 points: %s" % tall
        add = tree["todo-add"]
        column = tree["todo-column"]
        assert abs(column["width"] - got["width"]) < 18, "the list column is %d wide in a window %d wide" % (column["width"], got["width"])
        assert abs(add["left"] - 30) < 2 and add["width"] > got["width"] * 0.5, "the add field does not start at the 30-point margin and take the line's room beside its two menus: %s, window %s" % (add, got["width"])
    finally:
        d.ask("size", width=1280, height=800, dark=False)
        clean(d)


# ---- the fold ----------------------------------------------------------------------------------------------------------

def case_a_projects_fold_in_the_threaded_todo_view_survives_a_relaunch(d, fx, base):
    """A click on a project's heading folds it, its lines and threads leave the list, and its count stays; after a launch again it is still folded; a click opens it."""
    rows = two_threads()
    d2 = None
    try:
        open_threaded(d, rows)
        wait_drawn(d, "todo-line-", 6, "the lines")
        assert d.ask("todo")["folds"] == [], d.ask("todo")["folds"]
        d.ask("todofold", do="toggle", zone=ZONE, project=PROJECT)
        d.wait(lambda: not [k for k in drawn(d) if k.startswith("todo-line-") or k.startswith("todo-thread-")], 10, "the project's lines and threads to leave")
        assert "todo-project-" + PROJECT in drawn(d), "the folded project has no heading"
        assert d.ask("todo")["folds"] == ["%s-%s" % (ZONE, PROJECT)], d.ask("todo")["folds"]
        assert drawn(d)["todo-project-" + PROJECT]["text"] == "%s 6 1 late" % PROJECT, "a folded project lost its counts: %s" % drawn(d)["todo-project-" + PROJECT]
        d.close()
        d2 = A.Drive(d.app, fx, fx.base / "app-todo-fold-restart.log")
        A.native_ready(d2)
        d2.ask("todofold", do="threaded")          # native_ready puts the Flat view back, as every other case wants it
        d2.ask("todofeed", doc=doc(rows))
        d2.ask("todoact", do="zone", zone=ZONE)
        d2.ask("todoact", do="tab", tab="todo")
        d2.wait(lambda: d2.ask("todo")["paneShown"], 20, "the Todo tab after the launch")
        time.sleep(0.5)
        assert d2.ask("todo")["folds"] == ["%s-%s" % (ZONE, PROJECT)], "the fold was not kept across a launch: %s" % d2.ask("todo")["folds"]
        d2.wait(lambda: "todo-project-" + PROJECT in drawn(d2), 15, "the project's heading")
        assert not [k for k in drawn(d2) if k.startswith("todo-line-")], "the project is open after a launch"
        d2.ask("todofold", do="toggle", zone=ZONE, project=PROJECT)
        d2.wait(lambda: len([k for k in drawn(d2) if k.startswith("todo-line-")]) == 6, 15, "the lines to come back")
        assert d2.ask("todo")["folds"] == []
    finally:
        for drive in (d2, d):
            if drive:
                try:
                    clean(drive)
                except Exception:
                    pass
        if d2:
            d2.close()
        else:
            scrub_defaults()


# ---- the page's Todo tab (0.93.1, #844) -----------------------------------------------------------------------------------

def many_zones(n):
    """n zones, each with one line: the document of a workspace with that many."""
    zones = []
    for i in range(n):
        name = "Zone %02d" % i
        row = line(100 + i, "Action in %s" % name, project="")
        zones.append({"zone": name, "file": "Todo.md", "groups": [{"name": "Next", "rows": [row]}], "done": [], "open": 1, "late": 0, "undated": 1})
    return {"today": "2026-12-05", "zones": zones}


def case_the_todo_tab_has_one_zone_control_at_twenty_zones(d, fx, base):
    """Twenty zones are one control: a menu button that says the chosen zone, never a button or a segment for each."""
    try:
        A.native_ready(d)
        d.ask("todofold", do="flat")
        d.ask("todofeed", doc=many_zones(20))
        d.ask("todoact", do="tab", tab="todo")
        d.wait(lambda: d.ask("todo")["paneShown"] and d.ask("todo")["selected"] == "todo", 20, "the Todo tab")
        d.ask("todoact", do="zone", zone="Zone 07")
        d.wait(lambda: d.ask("todo")["zone"] == "Zone 07", 10, "the zone to be chosen")
        time.sleep(0.5)
        items = d.ask("todoax").get("items") or []
        zone = [i for i in items if i["ident"].startswith("todo-zone")]
        # one control: the menu button and the element inside it share one identifier; a button or a segment for each zone would bring twenty
        assert zone and {i["ident"] for i in zone} == {"todo-zone"} and len(zone) <= 2, "the zone control is not one control: %s" % [(i["ident"], i["role"]) for i in zone]
        assert zone[0]["value"] == "Zone 07", "the zone control does not say the chosen zone: %s" % zone[0]
        assert len([i for i in zone if i["role"] == "AXMenuButton"]) <= 2 and not [i for i in items if i["role"] in ("AXRadioButton", "AXPopUpButton") and i["ident"].startswith("todo-zone")], items
    finally:
        d.ask("todoact", do="zone", zone=ZONE)
        clean(d)


def case_every_lines_date_is_at_the_end_of_its_line_wrapped_or_not(d, fx, base):
    """One right edge for the date chip of every line of the Flat and the Threaded view, whether the line's words wrap or not."""
    long = "Send the board the full account of the quarter with every figure the committee asked for and the note on each variance, and ask them to read it before the meeting on Thursday morning"
    rows = [line(1, "Short", "Plan", source="Plan"), line(2, long, "Plan", source="Plan"), line(3, "Another", "Launch", source="Launch", when="2026-12-09")]
    try:
        for view in ("flat", "threaded"):
            A.native_ready(d)
            d.ask("todofold", do=view)
            d.ask("todofeed", doc=doc(rows))
            d.ask("todoact", do="zone", zone=ZONE)
            d.ask("todoact", do="tab", tab="todo")
            d.wait(lambda: d.ask("todo")["paneShown"] and d.ask("todo")["selected"] == "todo", 20, "the Todo tab")
            d.ask("size", width=900, height=900, dark=False)
            tree = wait_drawn(d, "todo-date-", 3, "the three dates")
            edges = {round(v["left"] + v["width"]) for k, v in tree.items() if k.startswith("todo-date-")}
            assert len(edges) == 1, "the dates of the %s view do not end at one x: %s" % (view, sorted(edges))
    finally:
        d.ask("size", width=1280, height=800, dark=False)
        clean(d)


# ---- the list at the least width and at 1280, light and dark (0.94.0, #851) -----------------------------------------------

WIDTH_LEAST = 840          # tools/app_check.py's WIDTH_LEAST: the window's least width
SHOTS = "GARRICK_LOOK_SHOTS"     # a folder: the case saves the tab's pictures there ("Todo - <theme> - <width>.png"), and says so


def shot_rows():
    """Invented lines for a picture: two projects, a thread in each, a late line, a dated one, a waiting one, and what the sweep brought in."""
    inbox = [line(41, "Send Dana the revised price sheet", "Pricing", project="Acme Corp", section="Inbox", source="Dana on the pricing call"),
             line(42, "Check the volume tiers with Birch & Co", "Pricing", project="Acme Corp", section="Inbox"),
             line(43, "Book the venue", "Launch", project="Harbour Fair", section="Inbox", source="Standup")]
    rest = [line(44, "Review the draft contract", "Pricing", project="Acme Corp", source="Pricing", when="2026-12-11"),
            line(45, "Agree the support terms", "Contract", project="Acme Corp", source="Birch call", late=True, when="2026-12-02"),
            line(46, "Wait for the signed copy", "Contract", project="Acme Corp", section="Waiting on", source="Contract"),
            line(47, "Order the banners", "Launch", project="Harbour Fair", source="Launch"),
            line(48, "Confirm the stalls with the market office and ask them to send the floor plan before the end of the week so the layout can be signed off, and tell the printer which of the two banner sizes the stalls will take, because the order cannot go out until both are agreed in writing", "Launch", project="Harbour Fair", source="Launch", when="2026-12-18"),
            line(49, "Pick up the keys", "", project="Harbour Fair")]
    return doc_groups([("Inbox", inbox), ("Next", rest)], done=[line(50, "Paid the deposit", "Launch", project="Harbour Fair", done=True)])


def case_the_flat_todo_list_holds_one_line_for_each_action_at_the_least_width_and_at_1280_light_and_dark(d, fx, base):
    """At 840 points and at 1280, in light and dark: an action with a short text is one line (under 40 points), a long one wraps under its box, the dates end at one x, the
    list has no left edge but one for each level, and a long grey line never pushes the date off. With GARRICK_LOOK_SHOTS set the tab is saved as a picture each time."""
    out = Path(os.environ[SHOTS]) if os.environ.get(SHOTS) else None
    try:
        open_tab(d, shot_rows(), "threaded")
        for width in (WIDTH_LEAST, 1280):
            for dark in (False, True):
                d.ask("size", width=width, height=900, dark=dark)
                tree = wait_drawn(d, "todo-line-", 9, "the nine lines")
                time.sleep(1)
                tree = drawn(d)
                short = {k: v for k, v in tree.items() if k.startswith("todo-line-") and k != "todo-line-%016x" % 48}
                tall = {k: v["height"] for k, v in short.items() if v["height"] > 40}
                assert not tall, "an action with a short text takes more than one line at %d points (%s): %s" % (width, "dark" if dark else "light", tall)
                longer = tree["todo-line-%016x" % 48]["height"]
                assert longer > min(v["height"] for v in short.values()), "the long action does not wrap at %d points" % width
                edges = {round(v["left"] + v["width"]) for k, v in tree.items() if k.startswith("todo-date-")}
                assert len(edges) == 1, "the dates do not end at one x at %d points: %s" % (width, sorted(edges))
                rights = {round(v["left"] + v["width"]) for k, v in tree.items() if k.startswith("todo-line-")}
                assert len(rights) == 1 and max(rights) <= tree["todo-column"]["left"] + tree["todo-column"]["width"] + 1, "a line runs past the column at %d points: %s" % (width, rights)
                if out:
                    out.mkdir(parents=True, exist_ok=True)
                    path = out / ("Todo - %s - %d.png" % ("dark" if dark else "light", width))
                    assert d.ask("todoshot", path=str(path)).get("ok"), "no picture of the tab"
                    print("shot  %s" % path)
        if out:
            # the Flat view too, for the look check: the sweep's group first, then the sections as the document gives them
            d.ask("todofold", do="flat")
            for width in (WIDTH_LEAST, 1280):
                for dark in (False, True):
                    d.ask("size", width=width, height=900, dark=dark)
                    wait_drawn(d, "todo-line-", 9, "the nine lines of the Flat view")
                    time.sleep(1)
                    path = out / ("Todo (flat view) - %s - %d.png" % ("dark" if dark else "light", width))
                    assert d.ask("todoshot", path=str(path)).get("ok"), "no picture of the tab"
                    print("shot  %s" % path)
    finally:
        d.ask("size", width=1280, height=800, dark=False)
        clean(d)


# ---- a tick that waits (0.118.0, #1089) ----------------------------------------------------------------------------------

def words_look(d, n, folder):
    """How the words of a line are drawn, from the window's own picture: whether a line strikes them through, and their contrast against the ground."""
    status = sys.modules["app_check_status"]
    marks = d.ask("todomarks")
    mark = next(m for m in marks["marks"] if m["ident"] == "todo-line-%016x" % n)
    shot, crop = Path(folder) / "window.png", Path(folder) / "words.png"
    assert d.ask("snapshot", path=str(shot)).get("ok"), "no picture of the window"
    size = subprocess.run(["sips", "-g", "pixelWidth", "-g", "pixelHeight", str(shot)], capture_output=True, text=True).stdout.split()
    wide, high = int(size[size.index("pixelWidth:") + 1]), int(size[size.index("pixelHeight:") + 1])
    scale = wide / marks["width"]
    top = high / scale - marks["height"] + mark["top"]                     # the picture has the title bar too
    x, y, w, h = (int(v * scale) for v in (mark["left"] + 36, top + 2, 180, mark["height"] - 4))      # past the box, before the date
    done = subprocess.run(["sips", "--cropOffset", str(y), str(x), "-c", str(h), str(w), str(shot), "--out", str(crop)], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr[-200:]
    _, _, rows = status.png_pixels(crop)
    flat = [p for row in rows for p in row]
    ground = max(set(flat), key=flat.count)
    far = lambda p: sum((a - b) ** 2 for a, b in zip(p, ground))      # noqa: E731
    run = longest = 0
    for row in rows:
        run = 0
        for p in row:
            run = run + 1 if far(p) > 900 else 0
            longest = max(longest, run)
    settings = sys.modules["app_check_settings"]
    return {"struck": longest > 100 * scale, "ink": round(settings.contrast(ground, max(flat, key=far)), 1), "run": round(longest / scale)}


def case_a_tick_that_waits_keeps_its_box_and_is_not_drawn_as_done_until_it_is_saved(d, fx, base):
    """A tick is drawn as done at once and stays so while it is sent, as before. Once it takes longer than a quick save (a wrap holds the zone, #1089) the box stays ticked and the words are
    drawn as an open line's; a line ticked behind it waits the same way, and a line nobody ticked does not change. Saved, it is a done line; refused, the box is empty again."""
    texts = {71: "Send the plan to Birch & Co today", 72: "Book the large room for Monday", 73: "Order the posts for the garden"}
    rows = [line(n, t) for n, t in texts.items()]
    sent = lambda: [m["act"] for m in d.ask("bridge")["messages"] if m.get("act", {}).get("verb") == "todo-done"]      # noqa: E731
    ticked = lambda: sorted(k.split("\x01")[-1] for k, v in (d.ask("todo")["overrides"] or {}).items() if v)      # noqa: E731
    try:
        open_tab(d, doc(rows), "flat")
        d.ask("size", width=1280, height=800, dark=False)
        wait_drawn(d, "todo-line-", 3, "the three lines")
        time.sleep(1)
        d.ask("bridge", clear=True)
        with tempfile.TemporaryDirectory() as tmp:
            plain = words_look(d, 71, tmp)
            assert not plain["struck"], plain
            d.ask("todoact", do="tick", key="%016x" % 71)
            time.sleep(0.3)
            done = words_look(d, 71, tmp)
            assert done["struck"] and done["ink"] < plain["ink"], ("a tick is not drawn as done at once", plain, done)
            d.wait(lambda: d.ask("todo")["busy"] == [ZONE], 10, "the zone to say that it is working")
            quick = words_look(d, 71, tmp)
            assert quick["struck"], ("a quick save does not look as before", quick)
            time.sleep(6)
            waits = words_look(d, 71, tmp)
            assert waits == plain, ("the line that waits is drawn as a finished one", plain, waits)
            assert ticked() == ["%016x" % 71], "the box of the line that waits is not ticked"
            d.ask("todoact", do="tick", key="%016x" % 72)
            time.sleep(0.3)
            assert not words_look(d, 72, tmp)["struck"] and "%016x" % 72 in ticked(), "a line ticked behind it is drawn as finished"
            assert not words_look(d, 73, tmp)["struck"]
            first = sent()
            assert len(first) == 1, first
            d.ask("reply", request=first[0], said={"ok": True, "outcome": "saved", "say": "Saved."})
            time.sleep(0.3)
            assert words_look(d, 71, tmp)["struck"], "a line that is saved is not drawn as done"
            d.ask("todofeed", doc=doc(rows[1:], done=[dict(rows[0], done=True)]))
            d.wait(lambda: len(sent()) == 2, 10, "the second tick to go")
            time.sleep(6)
            assert not words_look(d, 72, tmp)["struck"]
            d.ask("reply", request=sent()[1], said={"ok": False, "outcome": "refused", "say": "A wrap is running in Work, and nothing was changed; try again in a moment."})
            d.wait(lambda: not ticked(), 10, "the box put back")
            time.sleep(0.3)
            assert not words_look(d, 72, tmp)["struck"]
    finally:
        for q in sent():                                        # nothing stays on its way for the next case
            d.ask("reply", request=q, said={"ok": False, "outcome": "refused", "say": "Ended by the case."})
        clean(d)


CASES = [("a tick that waits keeps its box and is not drawn as done until it is saved", case_a_tick_that_waits_keeps_its_box_and_is_not_drawn_as_done_until_it_is_saved),
         ("the threaded todo view is one list with headings and no box", case_the_threaded_todo_view_is_one_list_with_headings_and_no_box),
         ("the untriaged lines are one group and no line carries a chip for it", case_the_untriaged_lines_are_one_group_and_no_line_carries_a_chip_for_it),
         ("a line's date shows only when it is set, and to the pointer, the choice and the keyboard", case_a_lines_date_shows_only_when_it_is_set_and_to_the_pointer_the_choice_and_the_keyboard),
         ("the flat todo list holds one line for each action at the least width and at 1280, light and dark", case_the_flat_todo_list_holds_one_line_for_each_action_at_the_least_width_and_at_1280_light_and_dark),
         ("a tall window shows at least twelve one-line actions in the threaded todo view", case_a_tall_window_shows_at_least_twelve_one_line_actions_in_the_threaded_todo_view),
         ("a project's fold in the threaded todo view survives a relaunch", case_a_projects_fold_in_the_threaded_todo_view_survives_a_relaunch),
         ("the todo tab has one zone control at twenty zones", case_the_todo_tab_has_one_zone_control_at_twenty_zones),
         ("every line's date is at the end of its line, wrapped or not", case_every_lines_date_is_at_the_end_of_its_line_wrapped_or_not)]
