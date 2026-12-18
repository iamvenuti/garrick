"""App cases of 0.99.0's app-0990 branch: the graph that follows the zone opened on the Threads card (T2), the card's three levels, its two buttons and its
wrench (T1), a refusal of cmux (T7) and the Ask window that stays on the screen (T3).

tools/app_check.py attaches them: `attach(names)` hands this file its helpers and adds the cases to CASES. Each reads what the app says it holds (the drive's
answers) and its accessibility tree. No case here posts a pointer or a key.
"""
import json
import time

import app_check_settings as S
import app_check_work as W

A = None          # tools/app_check.py, as the run loaded it


def attach(names):
    global A
    A = W._Names(names)
    W.A = A if W.A is None else W.A
    S.A = A if S.A is None else S.A
    names["CASES"].extend((name, case) for name, case in CASES)


# ---- T2: the graph follows the zone opened on the Threads card ------------------------------------------------------------------

def graph_place(d):
    return A.card_js(d, "window.GarrickGraph&&window.GarrickGraph.place?window.GarrickGraph.place():''")


def open_zone(d, zone):
    """The zone folded, then opened, as two clicks on its heading do."""
    d.ask("rowact", do="zonefold", zone=zone, value=True)
    d.ask("rowact", do="zonefold", zone=zone)


def follow_box(d, want):
    """Settings › Look's box, pressed through the accessibility tree until it says `want`."""
    S.need_screen()
    try:
        d.ask("settingsact", do="open", text="look")
        S.ax_wait(d, "set-graph-follow")
        if S.state(d)["follows"] is not want:
            S.press(d, "set-graph-follow")
        d.wait(lambda: S.state(d)["follows"] is want, 10, "the box to say %s" % want)
    finally:
        d.ask("settingsact", do="close")


def case_the_graph_follows_the_zone_opened_on_the_threads_card_while_the_setting_is_on(d, fx, base):
    """A zone opened on the Threads card is the zone the graph's card shows, and folding it asks nothing; with the box off the graph stays where it is. Fails on
    v0.98.0, where nothing told the graph (`followed` stays empty)."""
    A.set_graph_place(d, fx, "on")
    try:
        A.overview_ready(d)
        d.wait(lambda: d.ask("overview")["graphLoads"] >= 1, 60, "the graph's page to load in the card")
        d.wait(lambda: d.ask("cardjs", code="1").get("ready") is True, 60, "the card's page to say it is up")
        zones = ["Work", "Birch"]
        first, other = zones if graph_place(d) != zones[0] else zones[::-1]
        before = len(d.ask("explorestate")["followed"])
        open_zone(d, first)
        assert d.ask("explorestate")["followed"][before:] == [first], "opening %s told the graph %s" % (first, d.ask("explorestate")["followed"][before:])
        d.wait(lambda: graph_place(d) == first, 10, "the graph to show %s (it shows %s)" % (first, graph_place(d)))
        follow_box(d, False)
        told = len(d.ask("explorestate")["followed"])
        open_zone(d, other)
        assert len(d.ask("explorestate")["followed"]) == told, "with the box off the graph was told %s" % d.ask("explorestate")["followed"][told:]
        assert graph_place(d) == first, "with the box off the graph moved to %s" % graph_place(d)
    finally:
        try:
            follow_box(d, True)
            W.clean_zones(d)
        finally:
            A.set_graph_place(d, fx, None)


case_the_graph_follows_the_zone_opened_on_the_threads_card_while_the_setting_is_on.seed = "overview"

CASES = [("the graph follows the zone opened on the Threads card while the setting is on", case_the_graph_follows_the_zone_opened_on_the_threads_card_while_the_setting_is_on)]
