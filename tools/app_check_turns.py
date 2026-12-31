"""App cases of 0.112.0's sessions that Garrick drives (work-01120, #1018): the action that waits for a yes, in the Ask box, and the switch on a connection's card.

tools/app_check.py attaches them: `attach(names)` hands this file its helpers and adds the cases to CASES. The Ask box is made and never shown, no pointer and no key is
posted, and no session runs: what waits is fed as page_action.py says it, or comes from a stand-in hold.py in the fixture. With GARRICK_TURNS_SHOTS set to a folder, each
state is drawn there, light and dark, for the design gate.
"""
import importlib.util
import json
import os
import time
from pathlib import Path

import app_check_nopage as N
import app_check_settings as S

A = None          # tools/app_check.py, as the run loaded it


def attach(names):
    global A
    A = N._Names(names)
    names["CASES"].extend((name, case) for name, case in CASES)


def waits(n, exact, what="run a command on the Mac", why="", minutes=14, means="Garrick cannot tell what this command does. It may delete, change or send things."):
    return {"session": "%016x" % n, "approval": "%012x" % n, "digest": "%064x" % n, "name": "Acme notes", "zone": "Work", "what": what, "exact": exact, "why": why, "means": means,
            "way": "outside", "made": n, "minutes": minutes}


SHORT = waits(1, "rm notes/old.md", means="It can delete or replace files, and Garrick may not be able to put them back. Garrick cannot tell what else this command does.")
LONG = waits(2, "\n".join("python3 build.py --part %d --out Deliverables/part-%d.html" % (n, n) for n in range(1, 41)), why="It is too long for a message, so only the Mac shows it whole.")
CODEX = dict(waits(4, "rm notes/old.md"), name="Acme notes (Codex)")          # as turn_record.named gives it
OTHER = waits(3, "touch notes/new.txt", minutes=1)


def shoot(d, name):
    folder = os.environ.get("GARRICK_TURNS_SHOTS")
    if not folder:
        return
    os.makedirs(folder, exist_ok=True)
    d.wait(lambda: (lambda s: s["ready"] or not s["count"])(d.ask("approvals")), 10, "the buttons, before the picture")
    for width in (560, 900):
        for dark in (False, True):
            d.ask("approvals", shot=os.path.join(folder, "%s-%d-%s.png" % (name, width, "dark" if dark else "light")), width=width, dark=dark)


def approvals_sent(d):
    return [m["act"] for m in d.ask("bridge", clear=True)["messages"] if isinstance(m.get("act"), dict) and m["act"].get("verb") == "remote"]


def case_an_action_that_waits_is_drawn_whole_in_ask(d, fx, base):
    """#1018: the oldest action shows with its exact text whole; Yes sends that action's own digest, once; a second click after the next one took its place sends nothing;
    one that ended says so. Fails on v0.111.0, whose app has no such part."""
    got = d.ask("approvals")
    assert got["hidden"], "with nothing waiting the part shows: %s" % got
    shoot(d, "nothing waits")
    got = d.ask("approvals", feed=[SHORT])
    assert not got["hidden"] and got["what"] == "Acme notes in Work wants to run a command on the Mac." and got["exact"] == SHORT["exact"], got
    assert got["minutes"] == "With no answer it does not run. 14 minutes left." and got["ready"] and not got["more"], got
    shoot(d, "a short one")
    assert got["means"] == SHORT["means"] and not got["scroll"], "it does not say what the action means, or says that more follows: %s" % got
    small = got["height"]
    got = d.ask("approvals", feed=[LONG])
    assert got["exact"] == LONG["exact"] and got["why"] == LONG["why"], got
    d.wait(lambda: d.ask("approvals", width=560)["scroll"] == "40 lines. Scroll to read them all.", 10, "the line that says how much there is to read")
    assert got["height"] < small + 260, "a long one pushes the Ask box off the screen: %s" % got["height"]
    shoot(d, "a long one")
    d.wait(lambda: d.ask("approvals")["ready"], 10, "the buttons after the action changed")
    d.ask("approvals", feed=[SHORT, OTHER])
    d.wait(lambda: d.ask("approvals")["ready"], 10, "the buttons for the first of two")
    got = d.ask("approvals")
    assert got["exact"] == SHORT["exact"] and got["more"] == "1 more waits after this one.", got
    shoot(d, "two at once")
    approvals_sent(d)
    d.ask("approvals", press="yes")
    d.ask("approvals", press="yes")
    sent = [r for r in approvals_sent(d) if r["action"] == "approval"]
    assert sent == [{"verb": "remote", "action": "approval", "session": SHORT["session"], "approval": SHORT["approval"], "digest": SHORT["digest"], "on": True}], sent
    d.ask("approvals", answered=True, feed=[OTHER], say="Yes. The session goes on with that one action.")
    got = d.ask("approvals")
    assert got["said"] == "The one before, Acme notes in Work: Yes. The session goes on with that one action.", got
    assert got["exact"] == OTHER["exact"] and not got["ready"], "the next action can be let through by the click meant for the one before: %s" % got
    d.ask("approvals", press="yes")
    assert not [r for r in approvals_sent(d) if r["action"] == "approval"]
    d.wait(lambda: d.ask("approvals")["ready"], 10, "the buttons of the second")
    late = "nobody answered in time. Nothing was done."
    got = d.ask("approvals", feed=[], ended={"approval": OTHER["approval"], "say": late})
    assert not got["hidden"] and got["count"] == 0 and got["said"] == "Acme notes in Work: " + late, got
    shoot(d, "one that has just ended")
    got = d.ask("approvals", feed=[CODEX])
    assert got["what"] == "Acme notes (Codex) in Work wants to run a command on the Mac.", got
    shoot(d, "one of Codex")
    d.ask("approvals", feed=[SHORT])
    got = d.ask("approvals", feed=[], ended={"approval": OTHER["approval"], "say": late})
    assert got["said"] == "Acme notes in Work: Garrick does not know whether it ran.", "the end of another action is told for this one: %s" % got


STAND_IN = '''

def approvals(ws):
    if (ws / "System" / "generated" / "case-answer.json").exists():
        return []
    return [json.loads((ws / "System" / "generated" / "case-waits.json").read_text(encoding="utf-8"))]


def answer_approval(ws, session, approval, digest, yes, by, message_id=0):
    (ws / "System" / "generated" / "case-answer.json").write_text(json.dumps([session, approval, digest, yes, by]), encoding="utf-8")
    return "No. That action does not run."


def approval_outcome(ws, session, approval, digest):
    return "answered No in Telegram. Nothing was done."
'''


def case_a_no_at_the_mac_reaches_the_hold_through_page_action(d, fx, base):
    """#1018: the app reads what waits, and sends the answer, through page_action.py: the hold gets the action's digest, a no, and "mac"."""
    status, made = fx.ws / "System" / "status", fx.ws / "System" / "generated"
    hold = status / "hold.py"
    was, undo = hold.read_text(encoding="utf-8"), N.page_route_on(fx)
    try:
        hold.write_text(was + STAND_IN, encoding="utf-8")
        (made / "case-waits.json").write_text(json.dumps(SHORT), encoding="utf-8")
        d.ask("approvals")
        d.ask("approvals", read=True)
        d.wait(lambda: d.ask("approvals")["exact"] == SHORT["exact"], 30, "what waits, read through page_action.py")
        d.wait(lambda: d.ask("approvals")["ready"], 10, "the buttons")
        d.ask("approvals", press="no")
        d.wait(lambda: d.ask("approvals")["said"] == "Acme notes in Work: No. That action does not run.", 30, "the answer")
        got = d.ask("approvals")
        assert got["count"] == 0, got
        assert json.loads((made / "case-answer.json").read_text(encoding="utf-8")) == [SHORT["session"], SHORT["approval"], SHORT["digest"], False, "mac"]
        (made / "case-answer.json").unlink()
        d.ask("approvals", read=True)
        d.wait(lambda: d.ask("approvals")["count"] == 1, 30, "the action, read again")
        (made / "case-answer.json").write_text("[]", encoding="utf-8")                # it ends elsewhere, while the box has it on show
        d.ask("approvals", read=True)
        d.wait(lambda: d.ask("approvals")["said"] == "Acme notes in Work: answered No in Telegram. Nothing was done.", 30, "what became of it")
        log = fx.home / "jobs" / "page-actions.log"
        assert "approvals" not in (log.read_text(encoding="utf-8") if log.exists() else "")
    finally:
        hold.write_text(was, encoding="utf-8")
        undo()
        for name in ("case-waits.json", "case-answer.json"):
            (made / name).unlink(missing_ok=True)


case_a_no_at_the_mac_reaches_the_hold_through_page_action.live = True


def work_words(kind, key="work"):
    spec = importlib.util.spec_from_file_location("app_check_turn_switches", str(Path(__file__).resolve().parent.parent / "extras" / "remote" / "switches.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return dict(mod.words(mod.row(key), kind), key=key, on=False, says=mod.row(key)["says"], cannot="" if kind == "write" else mod.not_for(mod.row(key)))


def case_the_card_has_the_switches_for_work(d, fx, base):
    """#1018: one switch for Claude Code and one for Codex, which only turn on by themselves. Each is on the connection's card by its row, off until pressed, with what it gives away in short under its title, at the least width too, and the whole of it before Turn on (#1072); a connection that only reads
    cannot have it."""
    S.need_screen()
    folder = os.environ.get("GARRICK_TURNS_SHOTS")
    try:
        S.shut_folds(d)
        for name, kind, was in (("switch off", "", False), ("switch on", "", True), ("reader", "reader", False)):
            lines = [dict(work_words(kind or "write"), on=was), dict(work_words(kind or "write", "codex"), on=False)]
            S.feed(d, S.seed(fx, remote=S.zones_view({"Home": (True, not kind), "Work": (True, False)}, kind, lines)))
            S.view(d, "remote", 1280, 1400, False)
            S.open_reach(d)
            for width in S.CARD_SIZES:
                for dark in (False, True):
                    d.ask("settingsact", do="size", width=width, height=1400, dark=dark)
                    time.sleep(0.5)
                    items = S.ax_wait(d, "set-remote-switch-g1-work")
                    S.held_inside(items, width)
                    for line in lines:
                        at = "set-remote-switch-g1-" + line["key"]
                        assert S.on(items, at) == line["on"] and items[at]["enabled"] == (not kind) and items[at]["label"] == line["title"], (name, line["key"])
                        assert S.val(items, at + "-says") == (line["cannot"] or line["says"]), (name, line["key"])
                    if not kind:                                     # what a switch gives away stands nearer to its own box than to the one before
                        own = S.gap(items, "set-remote-switch-g1-codex", "set-remote-switch-g1-codex-says")
                        group = S.gap(items, "set-remote-switch-g1-work-says", "set-remote-switch-g1-codex")
                        assert group >= own + 4, (name, width, own, group)
                    if folder:
                        os.makedirs(folder, exist_ok=True)
                        d.ask("settingsshot", path=os.path.join(folder, "card, %s-%d-%s.png" % (name, width, "dark" if dark else "light")))
            S.sent(d)
            if not kind:
                if was:
                    S.press(d, "set-remote-switch-g1-work")
                    assert S.sent(d) == [{"verb": "remote", "action": "switch", "grant": "g1", "name": "work", "on": False}]
                else:
                    S.turned_on(d, "remote-switch-g1-work", lines[0]["detail"], {"verb": "remote", "action": "switch", "grant": "g1", "name": "work"})
                S.turned_on(d, "remote-switch-g1-codex", lines[1]["detail"], {"verb": "remote", "action": "switch", "grant": "g1", "name": "codex"})
    finally:
        S.shut_folds(d)
        S.clean(d)


CASES = [
    ("sessions: an action that waits is drawn whole in Ask", case_an_action_that_waits_is_drawn_whole_in_ask),
    ("sessions: a no at the Mac reaches the hold through page_action.py", case_a_no_at_the_mac_reaches_the_hold_through_page_action),
    ("sessions: the card has the switch for work", case_the_card_has_the_switches_for_work),
]
