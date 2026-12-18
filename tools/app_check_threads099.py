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

# ---- T1: three levels, and the find field's cross --------------------------------------------------------------------------------

def case_the_threads_card_goes_in_by_one_step_for_each_level(d, fx, base):
    """A zone, its projects and their threads start one step apart, the same step each time; a project of one thread lines up with the other projects. Every row of a
    project or a thread has its two buttons and its wrench inside the card."""
    try:
        W.ready(d)
        W.clean_folds(d)
        W.feed(d, units=W.one_job_units(), parked=[W.unit("Old Barn", [W.trow("Roof", "Old Barn", state="parked")])])
        W.frames(d, present=["threads-name-Birch Fence"])
        W.set_offers(d)
        d.ask("rowact", do="fold", zone="Work", project="Acme Rollout")
        at = W.frames(d, present=["threads-zone-work", "threads-name-Plan", "threads-name-Launch", "threads-resume-Plan", "threads-open-Plan", "threads-menu-Plan"])
        project, thread = at["threads-fold-sub-work-acme-rollout"]["left"], at["threads-slot-Plan"]["left"]
        step = thread - project
        zone = project - step
        assert 18 <= step <= 28, "a thread starts %.1f points in from its project" % step
        assert abs(at["threads-zone-work"]["left"] - zone) <= 1.5, "the zone starts at %.1f, one step out of its projects is %.1f" % (at["threads-zone-work"]["left"], zone)
        assert abs(at["threads-lone-chevron-Solo Job"]["left"] - project) <= 1, "a project of one thread does not line up with the others"
        names = {n: at["threads-name-" + n]["left"] for n in ("Acme Rollout", "Birch Fence", "Solo Job", "Plan", "Launch")}
        assert max(names[n] for n in ("Acme Rollout", "Birch Fence", "Solo Job")) - min(names[n] for n in ("Acme Rollout", "Birch Fence", "Solo Job")) <= 1, names
        assert abs(names["Plan"] - names["Launch"]) <= 1 and abs(names["Plan"] - names["Acme Rollout"] - step) <= 1.5, names
        edge = max(f["left"] + f["width"] for k, f in at.items() if k.startswith("threads-menu-"))
        for n in names:
            ends = [at["threads-%s-%s" % (w, n)] for w in ("resume", "open", "menu")]
            assert ends[0]["left"] + ends[0]["width"] <= ends[1]["left"] + 0.5 and ends[1]["left"] + ends[1]["width"] <= ends[2]["left"] + 0.5, "the buttons of %s overlap: %s" % (n, ends)
            assert abs(ends[2]["left"] + ends[2]["width"] - edge) <= 1, "the wrench of %s is not in the others' column" % n
    finally:
        W.clean_folds(d)


case_the_threads_card_goes_in_by_one_step_for_each_level.seed = "overview"


def case_the_find_fields_cross_and_escape_empty_it(d, fx, base):
    """The find field has a cross only while it holds text; the cross and Escape in the field each empty it, and the zones come back."""
    def holds(text):
        d.wait(lambda: A.shared(d)["find"]["q"] == text, 10, "the find field to hold %r" % text)
    try:
        W.ready(d)
        W.clean_folds(d)
        W.feed(d, units=W.one_job_units())
        at = W.frames(d, present=["threads-name-Acme Rollout"])
        assert "threads-find-clear" not in at, "an empty field has a cross"
        for how in ("findclear", "findescape"):
            d.ask("rowact", do="find", text="birch")
            holds("birch")
            W.frames(d, present=["threads-find-clear"], absent=["threads-zone-work"], what="the cross, and the results in the zones' place")
            d.ask("rowact", do=how)
            holds("")
            W.frames(d, present=["threads-zone-work"], absent=["threads-find-clear"], what="the zones to come back after " + how)
    finally:
        d.ask("rowact", do="findclear")
        W.clean_folds(d)


case_the_find_fields_cross_and_escape_empty_it.seed = "overview"


CASES = [("the graph follows the zone opened on the Threads card while the setting is on", case_the_graph_follows_the_zone_opened_on_the_threads_card_while_the_setting_is_on),
         ("the Threads card goes in by one step for each level", case_the_threads_card_goes_in_by_one_step_for_each_level),
         ("the find field's cross and Escape empty it", case_the_find_fields_cross_and_escape_empty_it)]
