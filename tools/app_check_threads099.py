"""App cases of 0.99.0's app-0990 branch: the graph that follows the zone opened on the Threads card (T2), the card's three levels, its two buttons and its
wrench (T1), a refusal of cmux (T7) and the Ask window that stays on the screen (T3).

tools/app_check.py attaches them: `attach(names)` hands this file its helpers and adds the cases to CASES. Each reads what the app says it holds (the drive's
answers) and its accessibility tree. No case here posts a pointer or a key.
"""
import os
import shutil
import sys
import time
from pathlib import Path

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
        d.ask("settingsact", do="open", text="graph-follow")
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
    def holds(text, why=""):
        d.wait(lambda: A.shared(d)["find"]["q"] == text, 10, "the find field to hold %r%s" % (text, why))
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
            said = d.ask("rowact", do=how)
            assert said.get("ok"), "%s: %s" % (how, said)
            holds("", " after %s (%s)" % (how, said))
            W.frames(d, present=["threads-zone-work"], absent=["threads-find-clear"], what="the zones to come back after " + how)
    finally:
        d.ask("rowact", do="findclear")
        W.clean_folds(d)


case_the_find_fields_cross_and_escape_empty_it.seed = "overview"


# ---- T7: cmux does not let the app in ----------------------------------------------------------------------------------------------

REPO = Path(__file__).resolve().parent.parent
MARKER = "marker-7Qz-app-case"
STANDIN = """#!%s
import os, sys
if sys.argv[1:3] == ["sessions", "list"]:
    print('{"sessions": []}')
    sys.exit(0)
kind = open(%r).read().strip()
given = os.environ.get("CMUX_SOCKET_PASSWORD", "")
if kind == "ok":
    print("{}")
    sys.exit(0)
sys.stderr.write("Error: ERROR: " + {"closed": "Access denied - only processes started inside cmux can connect", "wrong": "Invalid password " + given}[kind] + "\\n")
sys.exit(1)
"""


def case_a_cmux_that_refuses_says_what_to_do_and_the_message_stays(d, fx, base):
    """Resume in a cmux that lets in only what it started: the sentence of #901 stands under the head with *Show me how*, through another reply, until it is closed;
    *Show me how* opens the Guide at the socket password's steps; a wrong password and a file others can read have their own sentences; Settings says it beside cmux, and
    stops once cmux answers. The cmux is a stand-in script, and the password it is given is in no message, log or record. Fails on v0.98.0: "This did not finish."."""
    S.need_screen()
    base7 = fx.base / "refusing-cmux"
    shutil.rmtree(base7, ignore_errors=True)
    base7.mkdir()
    kind, secret, exe = base7 / "kind", base7 / "password", base7 / "cmux"
    kind.write_text("closed")
    exe.write_text(STANDIN % (sys.executable, str(kind)))
    exe.chmod(0o755)
    S.fake_apps(base7 / "apps", "cmux")
    (base7 / "bin").mkdir()                              # the desk asks for an assistant before it asks cmux: one that does nothing, and is never started
    (base7 / "bin" / "claude").write_text("#!/bin/sh\nexit 0\n")
    (base7 / "bin" / "claude").chmod(0o755)
    extra, docs = fx.ws / "System" / "cmux", fx.ws / "System" / "garrick-docs"
    had_extra, had_docs = extra.exists(), docs.exists()
    extra.mkdir(exist_ok=True)
    # Each file that is not there: another case leaves the folder with the library alone, and Resume needs the desk too.
    lent = [extra / f.name for f in (REPO / "extras" / "cmux").glob("*.py") if not (extra / f.name).exists()]
    for f in lent:
        shutil.copy(REPO / "extras" / "cmux" / f.name, f)
    if not had_docs:
        (docs / "extras").mkdir(parents=True)
        shutil.copy(REPO / "docs" / "extras" / "cmux.md", docs / "extras" / "cmux.md")
    env = dict(fx.env)
    d.close()
    fx.env.update(GARRICK_CMUX=str(exe), GARRICK_CMUX_PASSWORD_FILE=str(secret), PATH=str(base7 / "bin") + os.pathsep + fx.env["PATH"])
    log = fx.base / "app-refusing.log"
    d2 = None
    folder = next(p.parent for p in sorted((fx.ws / "Zones").glob("*/*/Threads/*/*.md")) if p.stem == p.parent.name)

    def resume():
        since = time.time()
        d2.ask("act", request={"verb": "open", "folder": str(folder), "prompt": "open it"})
        got = d2.event(lambda m: m.get("acted") == "open", 60, after=since)
        assert got, "no reply to Resume"
        return got

    def line():
        n = d2.ask("notice")
        said = d2.ask("sharedlines")["menu"]
        assert "error" not in n, "the app has no message that stays; its line says %s" % said
        return n

    def laid(tall):
        # The line's height is set with it and holds from the window's next layout, a moment later: it is waited for.
        d2.wait(lambda: (line()["height"] > 20) == tall and (tall or line()["height"] < 1), 10, "the line to be laid out, %s (%s)" % ("shown" if tall else "gone", line()))
        return line()
    try:
        d2 = A.Drive(d.app, fx, log)
        A.native_ready(d2)
        assert resume()["ok"] is False
        n = laid(True)
        assert n["sentence"] == "cmux does not let Garrick open tabs yet." and n["shown"], n
        # another message does not take it away: only its cross does, or a tab that opens
        d2.ask("reply", request={"verb": "park"}, said={"ok": True, "say": "Parked."})
        assert line()["sentence"] == "cmux does not let Garrick open tabs yet.", line()
        d2.ask("noticeact", do="how")
        d2.wait(lambda: d2.ask("guide").get("at") == "guide-extras-cmux--the-socket-password", 60, "the Guide to open at the steps (%s)" % d2.ask("guide"))
        assert line()["shown"], "Show me how closed the message"
        d2.ask("noticeact", do="close")
        assert not laid(False)["shown"], line()
        # a wrong password, and a file others can read
        secret.write_text(MARKER + "\n")
        for how, mode, want in (("wrong", 0o600, "cmux did not accept the password Garrick has for it."),
                                ("wrong", 0o644, "Other people on this Mac can read the file with cmux's password, so Garrick did not use it.")):
            kind.write_text(how)
            secret.chmod(mode)
            resume()
            assert line()["sentence"] == want, line()
        # Settings says it beside cmux
        secret.chmod(0o600)
        kind.write_text("closed")
        d2.ask("launcherfolders", folders=[str(base7 / "apps")])
        doc = S.seed(fx)
        doc["launchers"] = dict(doc["launchers"], cmux=True)
        S.feed(d2, doc)
        S.view(d2, "launchers")
        d2.wait(lambda: d2.ask("notice")["reach"] == "cmux-closed", 30, "Settings to hear that cmux refuses (%s)" % d2.ask("notice"))
        items = S.ax_wait(d2, "set-label-cmux-reach")
        assert S.txt(items["set-label-cmux-reach"]) == "cmux does not let Garrick open tabs yet.", items["set-label-cmux-reach"]
        assert "set-cmux-how" in items, sorted(k for k in items if "cmux" in k)
        kind.write_text("ok")
        d2.ask("settingsact", do="close")
        S.view(d2, "launchers")
        d2.wait(lambda: d2.ask("notice")["reach"] == "ok", 30, "Settings to hear that cmux answers")
        assert "set-label-cmux-reach" not in S.ax(d2), "the warning stands with cmux open to the app"
        # the password is nowhere but in its own file
        told = repr(d2.events) + repr(d2.ask("notice")) + repr(d2.ask("sharedlines"))
        assert MARKER not in told, "the password is in what the app said"
        for root in (fx.ws, fx.home, fx.base / "app-refusing.log"):
            for p in ([root] if root.is_file() else root.rglob("*")):
                if p.is_file() and not p.is_symlink() and p.stat().st_size < 4_000_000:
                    assert MARKER.encode() not in p.read_bytes(), "the password is in %s" % p
    finally:
        try:
            if d2 is not None:
                d2.ask("launcherfolders", folders=None)
                d2.ask("settingsact", do="close")
        finally:
            if d2 is not None:
                d2.close()
            fx.env.clear()
            fx.env.update(env)
            shutil.rmtree(base7, ignore_errors=True)
            if not had_extra:
                shutil.rmtree(extra, ignore_errors=True)
            for f in lent:
                f.unlink(missing_ok=True)
            if not had_docs:
                shutil.rmtree(docs, ignore_errors=True)


case_a_cmux_that_refuses_says_what_to_do_and_the_message_stays.seed = "overview"


# ---- T3: the Ask window stays on its screen ----------------------------------------------------------------------------------------

def inside(r, room):
    return r[0] >= room[0] - 0.5 and r[1] >= room[1] - 0.5 and r[0] + r[2] <= room[0] + room[2] + 0.5 and r[1] + r[3] <= room[1] + room[3] + 0.5


def case_the_ask_window_moves_up_to_stay_on_its_screen(d, fx, base):
    """#894: grown for an answer near the foot of the screen, the Ask window moves up, at the same height, until the whole of it is in the room over the Dock. The
    geometry is tried on a screen with a Dock, a small one and second screens with negative origins; then the real window is made, not shown, and fitted."""
    for name, room in (("a screen with a Dock", [0, 80, 1440, 795]), ("a small one", [0, 0, 1024, 700]), ("one to the left", [-1920, -120, 1920, 1055]), ("one underneath", [0, -900, 1440, 875])):
        x, y, w, h = room
        low = d.ask("askplace", frame=[x + 100, y - 300, 620, 600], visible=room)["placed"]
        assert low == [x + 100, y, 620, 600], "on %s a window under the foot goes to %s" % (name, low)
        fine = [x + 100, y + 40, 620, 600]
        assert d.ask("askplace", frame=fine, visible=room)["placed"] == fine, "on %s a window that fits was moved" % name
        out = d.ask("askplace", frame=[x + w - 100, y + h - 100, 620, 600], visible=room)["placed"]
        assert out == [x + w - 620, y + h - 600, 620, 600], "on %s a window over the corner goes to %s" % (name, out)
    # one screen under another: the window stays on the one it stands on, also when the frame it wants lies mostly on the one underneath
    upper, lower = [[0, 0, 1440, 900], [0, 0, 1440, 875]], [[0, -900, 1440, 900], [0, -820, 1440, 795]]
    for order in ([upper, lower], [lower, upper]):
        got = d.ask("askfit", stands=[400, 20, 620, 132], size=[620, 600], screens=order)["placed"]
        assert got == [400, 0, 620, 600], "low on the upper screen, the window grows to %s" % got
        got = d.ask("askfit", stands=[400, -700, 620, 132], size=[620, 600], screens=order)["placed"]
        assert got == [400, -820, 620, 600], "low on the screen underneath, the window grows to %s" % got
    got = d.ask("askwindow", height=420, turns=2, foot=10)
    assert not got["shown"], "the case showed the Ask window"
    assert got["frame"][3] >= 420, got
    assert inside(got["frame"], got["room"]) and inside(got["field"], got["room"]), "the window is at %s in a room of %s, its field at %s" % (got["frame"], got["room"], got["field"])


case_the_ask_window_moves_up_to_stay_on_its_screen.seed = "overview"


def case_an_ask_window_too_tall_for_its_screen_is_cut_and_the_exchange_scrolls(d, fx, base):
    """#894: a kept height taller than the screen is cut to the room there is: the field stays in view, the exchange scrolls in what is left, and the height a person
    dragged to is still the kept one, after the fit and after a drag that ends at the cut height."""
    for name, room in (("a small screen", [0, 60, 1024, 600]), ("a small second one", [-1024, -768, 1024, 740])):
        cut = d.ask("askplace", frame=[room[0] + 50, room[1] - 500, 620, 1200], visible=room)["placed"]
        assert cut == [room[0] + 50, room[1], 620, room[3]], "on %s a window of 1200 goes to %s" % (name, cut)
    for ended in (False, True):
        got = d.ask("askwindow", height=6000, turns=30, foot=200, ended=ended)
        assert inside(got["frame"], got["room"]) and inside(got["field"], got["room"]), "the window is at %s in a room of %s, its field at %s" % (got["frame"], got["room"], got["field"])
        assert abs(got["frame"][3] - got["room"][3]) <= 1, "cut to %s of %s" % (got["frame"][3], got["room"][3])
        assert got["log"] < got["text"], "the exchange (%s) does not scroll in %s" % (got["text"], got["log"])
        assert got["saved"] == 6000, "the kept height became %s%s" % (got["saved"], " after a drag" if ended else "")


case_an_ask_window_too_tall_for_its_screen_is_cut_and_the_exchange_scrolls.seed = "overview"


CASES = [("the graph follows the zone opened on the Threads card while the setting is on", case_the_graph_follows_the_zone_opened_on_the_threads_card_while_the_setting_is_on),
         ("the Threads card goes in by one step for each level", case_the_threads_card_goes_in_by_one_step_for_each_level),
         ("the find field's cross and Escape empty it", case_the_find_fields_cross_and_escape_empty_it),
         ("a cmux that refuses says what to do and the message stays", case_a_cmux_that_refuses_says_what_to_do_and_the_message_stays),
         ("the Ask window moves up to stay on its screen", case_the_ask_window_moves_up_to_stay_on_its_screen),
         ("an Ask window too tall for its screen is cut and the exchange scrolls", case_an_ask_window_too_tall_for_its_screen_is_cut_and_the_exchange_scrolls)]
