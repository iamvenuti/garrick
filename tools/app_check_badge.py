#!/usr/bin/env python3
"""
The cases of the number on the Dock icon (0.117.0, #1085). The number is read from the scratch app's own state (`NSApp.dockTile.badgeLabel`, by the drive's `dock`): a scratch app
has no icon, so no case shows one, and none reads or changes the installed Garrick's. The day is the drive's: no case waits for midnight or changes this Mac's clock.
"""

import copy
import datetime as dt
import time

import app_check_settings as S
import app_check_todo as T

TODAY, NEXT = "2026-12-05", "2026-12-06"
ROW, CHOICES = "set-dock-number", ("set-dock-counts", "set-dock-counts-today", "set-dock-counts-every", "set-dock-zones", "set-dock-keep")


def attach(names):
    S.A = S.A or S._Names(names)
    names["CASES"].extend((name, S.traced(case)) for name, case in CASES)


def a_line(n, text, when, today=TODAY, waiting=False, done=False, **kw):
    """A line as the helper sends it, with the counts it is in: the rule of view_todo.dock_sums, which test_contract_todo holds."""
    counts = (["today"] if when and when <= today else []) + ([] if waiting else ["every"])
    return T.line(n, text, when=when, late=bool(when and when < today), waiting=waiting, done=done, badge=counts, **kw)


def zone(name, rows, done=()):
    return dict(T.doc(rows, zone=name, done=done)["zones"][0])


def lines(today=TODAY):
    """The four of the issue: one late, one due today, one chase day reached, one due tomorrow."""
    return [a_line(1, "Pay the invoice", "2026-12-01", today), a_line(2, "Send the plan", TODAY, today), a_line(3, "Chase Dana", TODAY, today, waiting=True), a_line(4, "Book the room", NEXT, today)]


def document(work=None, home=None, today=TODAY, done=(), **badge):
    """The `todo` document of two zones, its `badge` made from the lines as view_todo.with_dock_counts makes it; a keyword puts another value for a zone."""
    zones = [zone("Home", home if home is not None else [a_line(9, "Order posts", None, today)]), zone("Work", lines(today) if work is None else work, done)]
    doc = {"api": 1, "today": today, "zones": zones}
    doc["badge"] = {z["zone"]: {k: sum(1 for g in z["groups"] for r in g["rows"] if k in r["badge"]) for k in ("today", "every")} for z in zones}
    doc["badge"].update(badge)
    return doc


def show(d, doc, **kw):
    """The document on show, on its own day, and what the icon says then."""
    d.ask("todofeed", doc=doc)
    return d.ask("dock", **dict({"answered": True, "day": doc["today"]}, **kw))


def settle(d, want, seconds=6):
    end = time.time() + seconds
    while time.time() < end:
        got = d.ask("dock")
        if got["badge"] == want:
            return got
        time.sleep(0.2)
    raise AssertionError("the icon says %r, not %r (%s)" % (got["badge"], want, got["says"]))


def begin(d):
    S.A.native_ready(d)
    got = d.ask("dock", clear=True)
    assert "badge" in got, "the app has no number for its Dock icon: %r" % got
    return got


def end(d):
    d.ask("dock", clear=True)
    S.clean(d)


def case_the_row_and_its_choices(d, fx, base):
    """Off at first, with one row and no choices; on, what it counts, one box for each zone, all ticked, and *Keep Garrick in the Dock*, not ticked. The box says the number and what it
    means. A zone left out changes the number at once and is left out after a restart; a zone that comes later is counted. Nothing is sent to page_action.py."""
    S.need_screen()
    d2 = None
    try:
        begin(d)
        S.feed(d, S.seed(fx), folds=[])
        show(d, document())

        def off(items):
            assert S.val(items, ROW) == "0" and not [i for i in items if i in CHOICES or i.startswith("set-dock-zone-")], "the choices show before the row is on"
            assert items["set-label-menu-login"]["y"] < items["set-label-dock-number"]["y"] < items["set-fold-more-launchers"]["y"], "the row is not after what is there and before More choices"
        S.each_view(d, "launchers", off, shot="Opening work, the number off")
        S.sent(d)
        assert d.ask("dock")["badge"] == "", "a number with the row off"
        S.press(d, ROW)
        assert settle(d, "3")["counts"] == "today"

        def on(items):
            assert S.on(items, ROW) and all(i in items for i in CHOICES), sorted(i for i in items if "dock" in i)
            assert S.on(items, "set-dock-counts-today") and not S.on(items, "set-dock-counts-every") and not S.on(items, "set-dock-keep")
            assert S.on(items, "set-dock-zone-Home") and S.on(items, "set-dock-zone-Work")
            assert S.items_label(items, ROW) == "Show a number on the Dock icon. Now 3: late or due today, or a chase day that has come.", S.items_label(items, ROW)
            assert "when you close the window" in S.items_label(items, "set-dock-keep")
        S.each_view(d, "launchers", on, shot="Opening work, the number on")
        S.press(d, "set-dock-counts-every")
        settle(d, "4")                         # Work's three with nobody to wait for, and Home's one
        S.press(d, "set-dock-zone-Home")
        settle(d, "3")
        S.press(d, "set-dock-zone-Work")
        assert "No zone is ticked." in settle(d, "")["says"]
        S.press(d, "set-dock-zone-Home")
        assert settle(d, "1")["out"] == ["Work"]
        S.each_view(d, "launchers", lambda items: S.on(items, "set-dock-zone-Home") and not S.on(items, "set-dock-zone-Work"), shot="Opening work, a zone left out")
        assert S.sent(d) == [], "a choice of the app's own was sent"
        d2 = S.A.Drive(d.app, fx, d.log.name + ".dock")
        S.A.native_ready(d2)
        later = document()
        later["zones"].append(zone("Garden", [a_line(20, "Buy seeds", None)]))
        later["badge"]["Garden"] = {"today": 0, "every": 1}
        got = show(d2, later)
        assert (got["on"], got["counts"], got["out"], got["badge"]) == (True, "every", ["Work"], "2"), "after a restart: %s" % got
    finally:
        if d2:
            d2.close()
        end(d)


def case_the_number_is_the_total_or_none(d, fx, base):
    """The four lines of the issue give 3 both ways. At zero, no badge. No number where the helper has not answered, a chosen zone cannot be read, the tools beside the app are older, or
    the list is another day's; a zone that cannot be read and is not chosen takes nothing away."""
    try:
        begin(d)
        work = document(home=[])
        assert show(d, work, set={"docknumber": True})["badge"] == "3"
        assert show(d, work, set={"dockcounts": "every"})["badge"] == "3"
        got = show(d, work, set={"dockcounts": "today"})
        assert got["badge"] == "3"
        nothing = show(d, document(work=[lines()[3]], home=[]))
        assert nothing["badge"] == "" and nothing["says"] == "Nothing to count now, so there is no number.", nothing
        older = copy.deepcopy(work)
        del older["badge"]
        for doc, kw, why in ((work, {"answered": False}, "Garrick has not read your to-dos yet."), (document(Work=None), {}, "Garrick cannot read all of Work."),
                             (dict(document(Work=None), unread={"Work": ""}), {}, "Garrick cannot read all of Work."),
                             (dict(document(Work=None), unread={"Work": "Todo.md"}), {}, "Garrick cannot read the to-do list of Work."),
                             (dict(document(Work=None), unread={"Work": "Acme/Acme.md"}), {}, "Garrick cannot read the note Acme in Work."),
                             (dict(document(Work=None), unread={"Work": "Acme/Threads/Fence/Fence v1.2.md"}), {}, "Garrick cannot read the note Fence v1.2 in Work."),
                             (dict(document(Work=None), unread={"Work": "Acme/Threads"}), {}, "Garrick cannot read a folder in Work."),
                             (older, {}, "Update this workspace to get the number."), (work, {"day": NEXT}, "Garrick is reading your to-dos for today.")):
            got = show(d, doc, **kw)
            assert got["badge"] == "" and got["says"] == why + " There is no number now.", (why, got)
            assert got.get("fault") == why.startswith("Garrick cannot read"), ("a place that cannot be read is a fault, and nothing else is", why, got)
            got = show(d, work)
            assert got["badge"] == "3" and not got["fault"], "the number does not come back after: " + why
        got = show(d, document(Home=None), set={"dockzone": "Home", "on": False})
        assert got["badge"] == "3", got
        # a zone left out is forgotten once the helper's own list has it no more, and not before: no answer, no counts and no zone say nothing of it
        silent = dict(document(home=[]), badge={})
        for doc, kw in ((older, {}), (silent, {}), (document(home=[]), {"answered": False}), (document(Home=None), {})):
            assert show(d, doc, **kw)["out"] == ["Home"], (kw, doc.get("badge"))
        gone = document()
        gone["zones"], gone["badge"] = [z for z in gone["zones"] if z["zone"] == "Work"], {"Work": gone["badge"]["Work"]}
        assert show(d, gone)["out"] == [], "a zone that is there no more is still left out"
        d.ask("dock", set={"dockcounts": "every"})
        assert show(d, document())["badge"] == "4", "a later zone of the same name is not counted"
        assert d.ask("dock", set={"docknumber": False})["badge"] == "", "the number stays when the choice goes off"
    finally:
        end(d)


def case_a_tick_changes_the_number_at_once(d, fx, base):
    """The box as clicked is the number: gone with the tick, back when it is refused. A tick that waits for the server (a roaming Mac) is out of the count, an untick that waits is in
    it, and a line reopened counts again. The last counted line ticked takes the badge away."""
    try:
        begin(d)
        one = document(work=[lines()[0], lines()[3]], home=[])
        assert show(d, one, set={"docknumber": True})["badge"] == "1"
        restore, _ = S.A.recording_stand_in(fx, {"ok": False, "say": "That line is not as it was."}, 2.0)
        try:
            d.ask("todoact", do="tick", key="%016x" % 1)
            assert d.ask("dock")["badge"] == "", "a ticked line is still counted"
            settle(d, "1", 40)                 # refused: it comes back
        finally:
            restore()
        waits = [dict(lines()[0], waits="todo-done"), lines()[1]]
        assert show(d, document(work=waits, home=[]))["badge"] == "1", "a tick that waits for the server is counted"
        assert show(d, document(work=[dict(r, waits="") for r in waits], home=[]))["badge"] == "2", "a tick that was refused later is not counted"
        done = [a_line(7, "Sent the quote", "2026-12-02", done=True)]
        assert show(d, document(work=[], home=[], done=done))["badge"] == ""
        assert show(d, document(work=[], home=[], done=[dict(done[0], waits="todo-undo")]))["badge"] == "1", "a line reopened is not counted"
    finally:
        end(d)


case_a_tick_changes_the_number_at_once.live = True        # the tick reaches the stand-in for page_action.py (--worklive)


def case_the_day_changes_the_number(d, fx, base):
    """After midnight the old day's number goes at once, and the helper's list of the new day brings the line that was due tomorrow, with nobody touching the app."""
    try:
        begin(d)
        assert show(d, document(home=[]), set={"docknumber": True})["badge"] == "3"
        got = d.ask("dock", day=NEXT, changed=True)
        assert got["badge"] == "", "the number of yesterday stays: %s" % got
        assert show(d, document(home=[], today=NEXT))["badge"] == "4"
        told = d.ask("dock", set={"docknumber": False})["daysTold"]
        assert told > 0 and d.ask("dock", day=TODAY, changed=True)["daysTold"] == told, "with the number off a change of day still does something"
    finally:
        end(d)


def case_the_number_agrees_with_the_helper_and_the_file(d, fx, base):
    """With the real helper and the file: the icon says what the Todo tab's reader counts, and a line added and one ticked in the file change it, with nobody touching the app."""
    path = next(z for z in sorted((fx.ws / "Zones").iterdir()) if (z / "Todo.md").is_file()) / "Todo.md"
    was = path.read_bytes()
    try:
        begin(d)
        import view_todo
        want = lambda: str(sum(z["today"] for z in view_todo.tab(fx.ws, dt.date.today())["badge"].values()) or "")
        d.ask("dock", set={"docknumber": True})
        d.ask("liverefresh")
        before = want()
        settle(d, before, 30)
        line = "- [ ] Pay the invoice 📅 %s\n" % (dt.date.today() - dt.timedelta(days=2)).isoformat()
        path.write_text(was.decode("utf-8").rstrip("\n") + "\n" + line, encoding="utf-8")
        assert want() == str(int(before or 0) + 1), (before, want())
        settle(d, want(), 30)
        path.write_text(path.read_text(encoding="utf-8").replace(line, line.replace("[ ]", "[x]")), encoding="utf-8")
        settle(d, before, 30)
    finally:
        path.write_bytes(was)
        end(d)


def case_keep_in_the_dock_changes_only_a_closed_window(d, fx, base):
    """What the app does with its icon, by its own rules. Off: as in 0.116.0, the icon goes with the window where the menu or the panel stays, and the app quits where neither does. On:
    the icon stays both times, a start at login leaves the window shut, and a click on the icon opens the main window also when another is up. Without the number, *Keep* does nothing."""
    before = {"menu": {"quits": False, "iconGoes": True, "staysShut": True}, "nomenu": {"quits": True, "iconGoes": False, "staysShut": False}}
    keeps = {"menu": {"quits": False, "iconGoes": False, "staysShut": True}, "nomenu": {"quits": False, "iconGoes": False, "staysShut": True}}
    try:
        got = begin(d)
        assert got["rules"] == before and got["opens"] == {"none": True, "other": False, "main": False}, got
        assert d.ask("dock", set={"dockkeep": True})["rules"] == before, "Keep works without the number"
        assert d.ask("dock", set={"docknumber": True, "dockkeep": False})["rules"] == before, "the number alone changes the icon"
        show(d, document(home=[]))
        got = d.ask("dock", set={"dockkeep": True})
        assert got["rules"] == keeps and got["opens"] == {"none": True, "other": True, "main": False}, got
        got = d.ask("dock", close=True)
        assert got["badge"] == "3" and got["windowShown"] is False, "closing the window took the number away, or the next start at login would open it: %s" % got
        assert d.ask("dock", set={"docknumber": False})["rules"] == before
    finally:
        S.subprocess.run(["defaults", "delete", S.SCRATCH, "windowShown"], capture_output=True)
        end(d)


CASES = [
    ("Dock icon: the row and its choices in Settings", case_the_row_and_its_choices),
    ("Dock icon: the number is the total, or none", case_the_number_is_the_total_or_none),
    ("Dock icon: a tick changes the number at once", case_a_tick_changes_the_number_at_once),
    ("Dock icon: the day changes the number", case_the_day_changes_the_number),
    ("Dock icon: the number agrees with the helper and the file", case_the_number_agrees_with_the_helper_and_the_file),
    ("Dock icon: Keep Garrick in the Dock changes only a closed window", case_keep_in_the_dock_changes_only_a_closed_window),
]
