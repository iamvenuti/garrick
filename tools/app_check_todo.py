"""App cases of the Todo tab's Threaded view (0.91.2): one list with heading rows and no box, the room a line takes, and the fold a project keeps.

tools/app_check.py attaches them: `attach(module)` hands this file its helpers and adds the cases to CASES. Each case feeds the app a `todo` document of its own
(as the helper would send it, invented names only) and reads what the window's accessibility tree says: where each heading and each line is drawn.
"""
import subprocess
import time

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
    """A project with two threads and no lines of its own: one project heading, two thread headings, each thread indented under the project and its lines under it,
    flush with the add line (no box padding around them), and no line says its thread's name again."""
    try:
        open_threaded(d, two_threads(), done=[line(9, "Sent the minutes", "Plan", done=True), line(10, "Paid the hall", "Launch", done=True)])
        tree = wait_drawn(d, "todo-line-", 6, "the six lines")
        projects = [k for k in tree if k.startswith("todo-project-") and k != "todo-project-Done today"]
        threads = [k for k in tree if k.startswith("todo-thread-")]
        assert projects == ["todo-project-" + PROJECT], "one project heading wanted, drawn: %s" % projects
        assert sorted(threads) == ["todo-thread-Launch", "todo-thread-Plan"], "two thread headings wanted, drawn: %s" % threads
        head = tree["todo-project-" + PROJECT]
        add = tree["todo-add"]
        # the page's card: its edge is the add line's, its heading one step (16 points) in, a thread's heading one more, a line's box inside its card
        assert abs(head["left"] - (add["left"] + 16)) < 1.5, "the project heading is not one step in from the add line's edge (%s, %s)" % (head["left"], add["left"])
        for name in ("Plan", "Launch"):
            th = tree["todo-thread-" + name]
            assert th["left"] >= head["left"] + 6, "thread %s does not start one indent step right of its project's heading (%s, %s)" % (name, th["left"], head["left"])
            assert th["top"] > head["top"], "thread %s is above its project" % name
        lefts = {round(tree["todo-line-%016x" % key]["left"]) for key in (1, 2, 3, 4, 5, 6)}
        assert len(lefts) == 1, "the lines of one level are not at one x: %s" % lefts
        assert min(lefts) > add["left"] + 8, "a line is not inside its card (%s, %s)" % (lefts, add["left"])
        # the second line says only what the heading does not: no thread name, no leading "·", the section as a chip
        metas = {k: v["text"] for k, v in tree.items() if k.startswith("todo-meta-")}
        for key, label in metas.items():
            assert "·" not in label, "a second line starts with a dot: %r" % label
        words = " ".join(metas.values())
        assert metas.get("todo-meta-%016x" % 3, "").split() == ["Waiting", "on"], "the waiting line's second line is not its chip alone: %s" % metas
        assert "Plan" in metas.get("todo-meta-%016x" % 4, ""), "a line whose source is not its heading does not name it: %s" % metas
        assert "todo-meta-%016x" % 1 not in metas and "todo-meta-%016x" % 5 not in metas, "a line that has nothing to say has a second line: %s" % metas
        assert "Launch" not in words, "a line repeats its thread's name: %s" % metas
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
        assert d.js("localStorage.getItem('garrick-todo-fold-%s-%s')" % (ZONE, PROJECT)) is None, "the page's storage was written"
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


CASES = [("the threaded todo view is one list with headings and no box", case_the_threaded_todo_view_is_one_list_with_headings_and_no_box),
         ("a tall window shows at least twelve one-line actions in the threaded todo view", case_a_tall_window_shows_at_least_twelve_one_line_actions_in_the_threaded_todo_view),
         ("a project's fold in the threaded todo view survives a relaunch", case_a_projects_fold_in_the_threaded_todo_view_survives_a_relaunch),
         ("the todo tab has one zone control at twenty zones", case_the_todo_tab_has_one_zone_control_at_twenty_zones),
         ("every line's date is at the end of its line, wrapped or not", case_every_lines_date_is_at_the_end_of_its_line_wrapped_or_not)]
