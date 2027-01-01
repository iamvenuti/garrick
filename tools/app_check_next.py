#!/usr/bin/env python3
"""
The app cases of a thread's next step (0.117.0, #1082): *Mark as next* and *Not next* in a line's menu, the word *Next* on the marked line, and a thread's row with its next step or
"No next step chosen". Each case feeds the app a document as the helper of 0.117.0 sends it (invented names only), and one as an older helper does.
"""

import copy
import datetime as dt
import os
import subprocess
import time
from pathlib import Path

import app_check_todo as T

FENCE, HALL = "Zones/Work/Acme Rollout/Threads/Fence/Fence.md", "Zones/Work/Acme Rollout/Threads/Hall/Hall.md"


def attach(names):
    names["CASES"].extend(CASES)


def key(n):
    return "%016x" % n


def rows(**over):
    """Lines of two threads, one of them marked, and each line that can be no next step: one that waits, one in a note, one with no thread, one whose thread cannot be told."""
    out = [T.line(1, "Send the plan", "Fence", marked=True, markable=True, belongs=FENCE, tags=["#next"]),
           T.line(2, "Order the posts", "Fence", marked=False, markable=True, belongs=FENCE, tags=[]),
           T.line(3, "Book the hall", "Hall", marked=False, markable=True, belongs=HALL, tags=[]),
           T.line(4, "Chase Dana for the sheet", "Fence", section="Waiting on", marked=False, markable=False, belongs=FENCE, tags=["#waiting", "#next"]),
           T.line(5, "Print the badges", "Fence", file="Acme Rollout/Threads/Fence/Fence.md", marked=False, markable=False, belongs=FENCE, tags=[]),
           T.line(6, "Buy stamps", project="", marked=False, markable=False, belongs=None, tags=[]),
           T.line(7, "Send the terms", project="", unsure=True, target="Pricing", marked=False, markable=False, belongs=None, tags=[])]
    for n, values in over.items():
        out[int(n[1:]) - 1].update(values)
    return out


def doc(lines, marks=True, done=()):
    return dict(T.doc(lines, done=done), **({"marks": True} if marks else {}))


def show(d, document):
    d.ask("todofeed", doc=document)
    return d.ask("todo", next=True)["next"]


def requests(d):
    got = [m["act"] for m in d.ask("bridge", clear=True)["messages"] if "act" in m]
    return [{k: v for k, v in q.items() if k != "op"} for q in got if str(q.get("verb", "")).startswith("todo-")]


def pictures(d, name):
    """The window as it is now, light and dark, at the least width and at 1280, when NEXT_SHOTS names a folder."""
    shots = os.environ.get("NEXT_SHOTS")
    if not shots:
        return
    Path(shots).mkdir(parents=True, exist_ok=True)
    try:
        for width in (T.A.WIDTH_LEAST, 1280):
            for dark in (False, True):
                d.ask("size", width=width, height=800, dark=dark)
                time.sleep(1)
                assert d.ask("snapshot", path=str(Path(shots) / ("%s - %s - %d.png" % (name, "dark" if dark else "light", width)))).get("ok"), "no picture of the window"
    finally:
        d.ask("size", width=1280, height=800, dark=False)


def case_a_line_is_marked_as_next_from_its_menu(d, fx, base):
    """The menu's item on each open line that can be a next step, *Not next* on the marked one, and none on a line that waits, stands in a note, has no thread, or whose thread cannot be
    told; nor on a ticked one. The words *Next step* are on the marked line alone. The press sends one request, with the line's one key, through the app's one owner of requests."""
    try:
        done = [T.line(8, "Sent the quote", "Fence", done=True, marked=False, markable=False, belongs=FENCE, tags=["#next"])]
        T.open_tab(d, doc(rows(), done=done), "flat")
        got = d.ask("todo", next=True).get("next")
        assert got is not None, "the app says nothing of a thread's next step"
        assert got == {key(1): ["Next step", "Not next"], key(2): ["", "Mark as next"], key(3): ["", "Mark as next"], key(4): ["", ""], key(5): ["", ""], key(6): ["", ""], key(7): ["", ""],
                       key(8): ["", ""]}, got
        tree = T.wait_drawn(d, "todo-line-", 7, "the lines")
        words = {n: tree["todo-line-" + key(n)]["text"].split("·") for n in (1, 2, 4, 7)}
        assert "Next step" in [w.strip() for w in words[1]] and not any("Next step" in [w.strip() for w in words[n]] for n in (2, 4, 7)), words
        assert any("thread?" in w for w in words[7]), words
        pictures(d, "Todo, a marked line")
        requests(d)
        d.ask("todoact", do="next", key=key(4))
        d.ask("todoact", do="next", key=key(6))
        assert requests(d) == [], "a line that cannot be a next step was sent"
        d.ask("todoact", do="next", key=key(3))
        assert requests(d) == [{"verb": "todo-next", "zone": "Work", "file": "Todo.md", "key": key(3)}]
    finally:
        d.ask("size", width=1280, height=800, dark=False)
        T.clean(d)


def case_not_next_takes_the_mark_off(d, fx, base):
    """*Not next* on the marked line sends its own verb, with the line's key. (A press of its own: the zone is busy after another's.)"""
    d1 = T.A.Drive(d.app, fx, fx.base / "app-next.log")
    try:
        T.open_tab(d1, doc(rows()), "flat")
        requests(d1)
        d1.ask("todoact", do="next", key=key(1))
        assert requests(d1) == [{"verb": "todo-not-next", "zone": "Work", "file": "Todo.md", "key": key(1)}]
    finally:
        T.clean(d1)
        d1.close()


def case_a_mark_that_waits_for_the_server_shows_as_asked(d, fx, base):
    """A roaming Mac: a mark that waits is drawn at once, and the thread's other line loses its word meanwhile; another thread keeps its own. A mark whose taking off waits is not drawn.
    One that is refused later comes back as it was. The grey words say that it waits."""
    try:
        T.open_tab(d, doc(rows()), "flat")
        other = {"_3": {"marked": True}}
        got = show(d, doc(rows(_2={"waitsNext": "todo-next"}, **other)))
        assert [got[key(n)][0] for n in (1, 2, 3)] == ["", "Next step", "Next step"], got
        assert got[key(1)][1] == "Mark as next" and got[key(2)][1] == "Not next", got
        T.wait_drawn(d, "todo-line-", 7, "the lines")
        time.sleep(0.5)
        text = T.drawn(d)["todo-line-" + key(2)]["text"]
        assert "marked, waits for the server" in text, text
        got = show(d, doc(rows(_1={"waitsNext": "todo-not-next"}, **other)))
        assert [got[key(n)][0] for n in (1, 2, 3)] == ["", "", "Next step"], got
        got = show(d, doc(rows(_1={"waitsNext": ""}, _2={"waitsNext": ""}, **other)))
        assert [got[key(n)][0] for n in (1, 2, 3)] == ["Next step", "", "Next step"], got
    finally:
        T.clean(d)


def case_with_older_tools_there_is_no_mark(d, fx, base):
    """The tools beside the app are from before 0.117.0: no menu item, though a line has the tag, and the lines are drawn as they were."""
    try:
        older = [{k: v for k, v in r.items() if k not in ("marked", "markable", "belongs")} for r in rows()]
        T.open_tab(d, doc(older, marks=False), "flat")
        assert set(map(tuple, d.ask("todo", next=True)["next"].values())) == {("", "")}, d.ask("todo", next=True)["next"]
        got = show(d, doc(rows(), marks=False))
        assert all(v[1] == "" for v in got.values()), "a menu item with tools that do not mark: %s" % got
    finally:
        T.clean(d)


STEPS = {"todo": ({"kind": "todo", "said": "Send the plan", "start": "", "key": key(1), "file": "Todo.md"}, "Send the plan"),
         "start": ({"kind": "start", "said": "Send the plan", "start": "Open the draft", "key": key(1), "file": "Todo.md"}, "Send the plan. First: Open the draft"),
         "plain": ({"kind": "plain", "said": "Compare the two offers", "start": "", "key": "", "file": ""}, "Compare the two offers"),
         "none": ({"kind": "none", "said": "No next step chosen", "start": "", "key": "", "file": ""}, "No next step chosen")}


def case_a_threads_row_has_its_next_step_or_that_none_is_chosen(d, fx, base):
    """The row of Your work and the thread's card say the step the document has: the marked line, with a small first step where there is one, a plain step, or "No next step chosen", which alone is quiet on the card. A
    document from older tools has no `step`: the row then says what it said before."""
    T.A.native_ready(d)
    d.wait(lambda: d.ask("worklist").get("enabled"), 60, "the app to draw Your work")
    held = d.ask("todo", docname="work")["doc"]
    assert held and held.get("rows"), "the fixture has no work document"
    st = d.ask("live")
    gen = [10 ** 6 + int(time.time()) % 10 ** 5]

    def feed(body):
        gen[0] += 1
        d.ask("livefeed", message={"type": "doc", "name": "work", "identity": st.get("identity"), "generation": gen[0], "body": body})
        time.sleep(0.4)
        return d.ask("worklist", rows=True)["rows"]
    try:
        for kind, (step, want) in STEPS.items():
            body = copy.deepcopy(held)
            row = body["rows"][0]
            row.update(step=step, said=step["said"], next=None if kind == "none" else step["said"])
            for z in body["zones"]:
                for u in z["units"]:
                    for t in u["threads"]:
                        if t["note"] == row["note"]:
                            t["step"] = step
            out = feed(body)
            assert any(" | %s | " % want in l for l in out), (kind, [l for l in out if l.startswith("  row")][:2])
            card = d.ask("rowact", do="menu", work=row["id"])
            assert (card.get("step"), card.get("stepNone")) == (want if kind == "none" else "Next: " + want, kind == "none"), (kind, card.get("step"), card.get("stepNone"))
            pictures(d, "Your work, " + kind)
        for said, want in (("Send the plan", "Send the plan"), (None, "No next step written yet")):
            body = copy.deepcopy(held)
            body["rows"][0].pop("step", None)
            body["rows"][0].update(said=said, next=said)
            assert any(" | %s | " % want in l for l in feed(body)), want
    finally:
        feed(held)


JOIN_SAYS = "The project\u2019s Resume here block then says which thread to open. Each thread keeps its own next step:"


def case_a_join_says_which_thread_the_project_opens(d, fx, base):
    """The Join's plan says that the project's block names a thread to open and that each thread keeps its own step. The list under it has each thread's step, or that none is chosen, and
    the look alone was sent."""
    plan, was = T.A.LAYOUT_PLAN, dict(T.A.LAYOUT_PLAN)               # the stand-in writes what it holds now
    plan.update({"what": "Join the threads into one job", "moves": [], "left": [], "threads": ["Fence", "Hall"], "resume_block": False, "opens_resume": True,
                       "next_actions": [["Fence", "Send the plan"], ["Hall", ""]], "resume_from": "Fence"})
    try:
        restore, log = T.A.layout_stand_in(fx)
    finally:
        plan.update(was)
    try:
        T.A.native_ready(d)
        mg, way = T.A.layout_card(d)
        T.A.dialog(d, "open", kind="layout", zone=mg[0], project=mg[1], layout=way)
        d.wait(lambda: d.ask("dialog", do="state")["stage"] == "plan", 60, "the plan")
        rows = d.ask("dialog", do="state")["rows"]
        at = rows.index("  plan: " + JOIN_SAYS) if "  plan: " + JOIN_SAYS in rows else None
        assert at is not None, rows
        assert rows[at + 1:at + 3] == ["  item: Fence: Send the plan", "  item: Hall: No next step chosen"], rows
        assert not any("Next action of one thread" in r for r in rows), rows
        T.A.dialog(d, "cancel")
        assert [q.get("check") for q in T.A.requests_of(log)] == [True], "the plan sent a change"
    finally:
        restore()


case_a_join_says_which_thread_the_project_opens.live = True


def case_the_mark_agrees_with_the_helper_and_the_file(d, fx, base):
    """With the real tools and the file, no fixture: the app offers the mark on the lines view_todo says can have it, the workspace's own page_action.py applies what it sends (told that the scratch app is the page), and the words *Next step*
    and the thread's row in Your work follow. A mark on the thread's other line moves it, and *Not next* leaves "No next step chosen" or the note's own words."""
    import view_todo
    import view_work
    today = dt.date.today()

    def listed():
        return {r["key"]: r for z in view_todo.tab(fx.ws, today)["zones"] for g in z["groups"] for r in g["rows"]}

    def wants():
        return {k: ["Next step" if r["marked"] else "", ("Not next" if r["marked"] else "Mark as next") if r["markable"] else ""] for k, r in listed().items() if r["file"].startswith("Todo.md")}

    def agrees(what):
        def same():
            got, want = d.ask("todo", next=True)["next"], wants()
            shown = {k: got[k] for k in want if k in got}
            return shown and shown == {k: want[k] for k in shown} and any(v[0] for v in shown.values()) == any(v[0] for v in want.values())
        d.wait(same, 60, what)

    def press(text):
        row = next(r for r in listed().values() if r["text"] == text)
        said = len(commits())
        d.ask("todoact", do="next", key=row["key"])
        d.wait(lambda: len(commits()) > said, 60, "the mark on %r to be committed" % text)

    def commits():
        return subprocess.run(["git", "-C", str(folder), "rev-list", "HEAD"], capture_output=True, text=True, check=True).stdout.split()

    def step():
        return next(r["step"] for r in view_work.document(fx.ws, today=today)["rows"] if r["note"] == note)

    def row_says(what):
        want = step()["said"]
        d.wait(lambda: any(" | %s" % want in l for l in d.ask("worklist", rows=True)["rows"]), 60, "the row of Your work to say %r (%s)" % (want, what))

    first = next(r for r in listed().values() if r["markable"] and not r["marked"])
    note, zone = first["belongs"], first["belongs"].split("/")[1]
    folder = fx.ws / "Zones" / zone
    head = subprocess.run(["git", "-C", str(folder), "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
    kept = {p: p.read_bytes() for p in (folder / "Todo.md", fx.ws / note)}
    other = "Check the stand's lamps"
    script = fx.ws / "System" / "status" / "page_action.py"
    real, starts = script.read_text(encoding="utf-8"), 'if __name__ == "__main__":\n'
    assert real.count(starts) == 1
    try:
        script.write_text(real.replace(starts, starts + "    page_route = lambda ws: True          # a case's: the scratch app stands for the installed one\n"), encoding="utf-8")
        T.A.native_ready(d)
        (folder / "Todo.md").write_text(kept[folder / "Todo.md"].decode("utf-8").replace(first["line"], first["line"] + "\n- [ ] [[%s]]: %s" % (note[len("Zones/%s/" % zone):-3], other), 1), encoding="utf-8")
        subprocess.run(["git", "-C", str(folder), "commit", "-qam", "A second line", "--no-verify"], check=True, env=fx.env)
        d.ask("todofold", do="flat")
        d.ask("todoact", do="zone", zone=zone)
        d.ask("todoact", do="tab", tab="todo")
        d.ask("liverefresh")
        d.wait(lambda: any(r["text"] == other for z in (d.ask("todo", docname="todo")["doc"] or {}).get("zones", []) for g in z["groups"] for r in g["rows"]), 60, "the helper's own document")
        agrees("the offers, as the helper has them")
        for text in (first["text"], other):
            press(text)
            assert [r["text"] for r in listed().values() if r["marked"] and r["belongs"] == note] == [text]
            agrees("the word Next on %s" % text)
            assert step()["kind"] in ("todo", "start"), step()
            row_says(text)
        press(other)
        agrees("no mark")
        assert step()["kind"] in ("plain", "none"), step()
        row_says("not next")
    finally:
        end = time.time() + 60
        while time.time() < end and subprocess.run(["pgrep", "-f", str(script)], capture_output=True).returncode == 0:
            time.sleep(1)
        script.write_text(real, encoding="utf-8")
        subprocess.run(["git", "-C", str(folder), "reset", "-q", "--hard", head], check=True)
        for p, was in kept.items():
            p.write_bytes(was)
        d.ask("liverefresh")


case_the_mark_agrees_with_the_helper_and_the_file.live = True


CASES = [
    ("Next: a line is marked as next from its menu", case_a_line_is_marked_as_next_from_its_menu),
    ("Next: Not next takes the mark off", case_not_next_takes_the_mark_off),
    ("Next: a mark that waits for the server shows as asked", case_a_mark_that_waits_for_the_server_shows_as_asked),
    ("Next: with older tools there is no mark", case_with_older_tools_there_is_no_mark),
    ("Next: a thread's row has its next step, or that none is chosen", case_a_threads_row_has_its_next_step_or_that_none_is_chosen),
    ("Next: a Join says which thread the project opens", case_a_join_says_which_thread_the_project_opens),
    ("Next: the mark agrees with the helper and the file", case_the_mark_agrees_with_the_helper_and_the_file),
]
