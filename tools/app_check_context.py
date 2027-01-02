"""App cases of the Context queue the app draws (0.92.0, C2): the questions, the answers in the page's order, the request each answer sends, the page-only answers
behind their gates, closing the queue, and the page's own queue hidden while the app draws it.

tools/app_check.py attaches them: `attach(names)` hands this file its helpers and adds the cases to CASES. Each case feeds the app a `context` document of its own
(as the helper would send it: built from the seeds of tests/context_seeds.py by the module's own `document()`, invented names only) and acts as a person does.
What each answer must send is read from the markup of the page's own queue (`question_html()`), the button's `data-fa`, so the case holds the app to what the page
sent at v0.91.2 and not to the document it was fed.
"""
import datetime
import html
import importlib.util
import json
import os
import re
import shutil
import sys
import time
from pathlib import Path

A = None          # tools/app_check.py, as the run loaded it
ROOT = Path(__file__).resolve().parent.parent
TODAY = "2026-12-05"
sys.path[:0] = [str(ROOT / "tests"), str(ROOT / "extras" / "status"), str(ROOT / "template" / "System" / "tools")]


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


def modules():
    """The status extra's queue module and the seeds, loaded as the contract test loads them; the core's reader beside them."""
    spec = importlib.util.spec_from_file_location("garrick_finding_queue_case", str(ROOT / "extras" / "status" / "finding_queue.py"))
    fq = importlib.util.module_from_spec(spec)
    sys.modules["garrick_finding_queue_case"] = fq
    spec.loader.exec_module(fq)
    import context_seeds
    import view_context
    return fq, context_seeds, view_context


# ---- the documents the app is fed ---------------------------------------------------------------------------------

def one_place(fq, vc, q, scope="Zones/Work", name="Work", work="Work"):
    """The helper's document for a queue of one question, as the core's reader hands it on."""
    body = fq.document({scope: [q]}, {scope: name}, {scope: work}, TODAY)
    return vc.normalise(body, TODAY)


def whole_queue(fq, seeds, vc):
    """Every seed in the queue of its place, in the page's own order."""
    queues = {sc: qs for sc, qs in seeds.queues(fq).items() if qs}
    return vc.normalise(fq.document(queues, {sc: sc.split("/")[-1] for sc in queues}, {sc: sc.split("/")[-1] for sc in queues}, TODAY), TODAY)


def markup_of(fq, q):
    """What the page's button of each answer carries and sends (`data-fa`), by answer id, and the ids of the answers it draws, in its order. An answer behind a gate, and
    the one that stands in for a refused answer, are told apart: the page hides them until the gate opens or the answer is refused."""
    page = fq.question_html(q)
    sends, order, gated = {}, [], []
    for m in re.finditer(r'<(?:button|div) class="opt([^"]*)"[^>]*? data-id="([^"]*)"([^>]*)>', page):
        rest = m.group(3)
        aid = html.unescape(m.group(2))
        fa = re.search(r' data-fa="([^"]*)"', rest)
        if fa:
            sends[aid] = json.loads(html.unescape(fa.group(1)))
        if " data-for=" in rest or "data-needlook" in rest or "data-needseen" in rest:
            gated.append(aid)
        else:
            order.append(aid)
    # the day's answer carries its request on the button inside it
    for m in re.finditer(r'<div class="opt later tacts" data-id="([^"]*)">.*?<button class="act" type="button" data-id="[^"]*" data-fa="([^"]*)"', page):
        sends[html.unescape(m.group(1))] = json.loads(html.unescape(m.group(2)))
    return sends, order, gated, page


# ---- what a person does -------------------------------------------------------------------------------------------

def feed(d, doc):
    """The queue's document as the helper would send it. The helper's own is passed over while a case runs, so a case's stays."""
    d.ask("contextfeed", frozen=True, forced=False, doc=doc)


def state(d):
    return d.ask("context")


def acts(d, clear=True):
    """The requests the app sent for the queue since the last read, in order (the app's own read of what is running is not one)."""
    got = d.ask("bridge", clear=clear)["messages"]
    return [m["act"] for m in got if isinstance(m.get("act"), dict) and m["act"].get("verb") != "operations"]


def open_scope(d, scope="Zones/Work"):
    d.ask("contextact", do="open", scope=scope)
    return state(d)


def press(d, answer):
    got = d.ask("contextact", do="press", answer=answer)
    assert "error" not in got, "the answer %r cannot be pressed: %s" % (answer, got)
    return got


def reply(d, request, **said):
    d.ask("reply", request=request, said=said)
    time.sleep(0.05)


def visible_ids(st):
    return [r["id"] for r in st["rows"] if r["visible"] and r["kind"] in ("answer", "fallback")]


def clean(d):
    """The queue as a case finds it: closed and forgotten, with the helper's own document allowed again."""
    try:
        d.ask("contextact", do="close")
        d.ask("contextact", do="reset")
        d.ask("contextfeed", frozen=False, forced=False, off=True)
        d.ask("bridge", clear=True)
    except Exception:
        pass


# ---- the queue is the app's ---------------------------------------------------------------------------------------

def case_the_app_draws_the_context_queue_place_by_place_from_the_helpers_document(d, fx, base):
    """A queue of every kind of question is drawn from the document: each place with its count and its minutes, the first question of a place with its
    sentence, its answers in the page's order and the recommended one marked; the pane sits on the Context tab, over the page, and on no other."""
    fq, seeds, vc = modules()
    doc = whole_queue(fq, seeds, vc)
    try:
        A.native_ready(d)
        names = d.ask("todo")["tabs"]
        assert "questions" in names, "the page has no Context tab, so the app draws none over it: %s" % names
        feed(d, doc)
        st = d.wait(lambda: state(d)["enabled"], 20, "the app to draw the queue") or state(d)
        st = state(d)
        want = [{"scope": s["scope"], "name": s["name"], "n": len(s["questions"])} for s in sorted(doc["scopes"], key=lambda s: ({"Zones": 0, "Wikis": 1}.get(s["scope"].split("/")[0], 2), s["scope"].lower()))]
        got = [{k: s[k] for k in ("scope", "name", "n")} for s in st["scopes"]]
        assert got == want, "the places are not the document's, in its order: %s, not %s" % (got, want)
        for s, doc_s in zip(st["scopes"], sorted(doc["scopes"], key=lambda s: ({"Zones": 0, "Wikis": 1}.get(s["scope"].split("/")[0], 2), s["scope"].lower()))):
            walls = sum(1 for q in doc_s["questions"] if q["kind"] == "wall")
            cards = len(doc_s["questions"]) - sum(len(g["members"]) - 1 for g in doc_s["groups"])          # a group is one card (0.99.0)
            assert s["cards"] == cards, "%s has %s cards, not %s" % (s["name"], s["cards"], cards)
            raw = walls * 2 + (cards - walls)
            assert s["minutes"] == max(5, -(-raw // 5) * 5), "%s says about %s minutes" % (s["name"], s["minutes"])
        d.ask("todoact", do="tab", tab="questions")
        d.wait(lambda: state(d)["paneShown"] and d.ask("todo")["selected"] == "questions", 15, "the queue on the Context tab")
        st = open_scope(d)
        first = [s for s in doc["scopes"] if s["scope"] == "Zones/Work"][0]["questions"][0]
        assert st["current"] == "Zones/Work" and st["question"] == first["gk"], "the first question is %r, not the document's %r" % (st["question"], first["gk"])
        # a wall finding the quick check does not list is first said to be checked again (#900); any other says the document's sentence
        loose = first["kind"] == "wall" and not first["wallfile"]
        assert (st["sentence"] == first["sentence"]) is not loose and ("checking" in st["sentence"]) is loose, "the sentence is %r" % st["sentence"]
        assert st["total"] == len([s for s in doc["scopes"] if s["scope"] == "Zones/Work"][0]["questions"]), "the place has %s questions to the app, %s in the document" % (st["total"], len([s for s in doc["scopes"] if s["scope"] == "Zones/Work"][0]["questions"]))
        d.ask("todoact", do="tab", tab="overview")
        d.wait(lambda: not state(d)["paneShown"], 15, "the queue to leave the other tabs")
    finally:
        clean(d)


def case_every_question_lists_its_answers_in_the_pages_order_with_the_recommended_one(d, fx, base):
    """Each seeded question, alone in its place: the answers drawn are the ones the page's button row draws, in its order (an answer behind a gate, and the one that
    stands in for a refused answer, wait), and the recommended one is the page's. Nothing is drawn that the page did not."""
    fq, seeds, vc = modules()
    faults = []
    try:
        A.native_ready(d)
        for name, q in seeds.seeds(fq):
            fq.settle({q.get("scope") or "Zones/Work": [q]})
            d.ask("contextact", do="reset")
            feed(d, one_place(fq, vc, q))
            st = open_scope(d)
            sends, order, gated, page = markup_of(fq, q)
            drawn = [r["id"] for r in st["rows"] if r["visible"] and r["kind"] == "answer"]
            if q["id"] == "wall" and not q.get("wallfile"):
                order = ["skip"]          # #900: checked again before anything is asked of it
            if drawn != order:
                faults.append("%s: draws %s, the page %s" % (name, drawn, order))
            rec = [r["id"] for r in st["rows"] if r["recommended"]]
            page_rec = re.findall(r'class="opt rec[^"]*" type="button" data-id="([^"]*)"', page)
            if rec != [html.unescape(x) for x in page_rec][:1] and not (not rec and not page_rec):
                faults.append("%s: recommended %s, the page %s" % (name, rec, page_rec))
            d.ask("contextact", do="close")
        assert not faults, "\n".join(faults[:12])
    finally:
        clean(d)


def case_each_answer_of_each_kind_sends_the_request_the_pages_button_sends(d, fx, base):
    """Every answer of every seeded kind, pressed: a request is exactly the page's button's `data-fa` request (with the words, the day or the file the page adds);
    an answer that hands a phrase to the assistant sends none and hands it over; one that opens sends each of its requests; reveal sends nothing. A second press
    of an answer still out sends nothing more."""
    fq, seeds, vc = modules()
    faults, tried = [], 0
    try:
        A.native_ready(d)
        for name, q in seeds.seeds(fq):
            fq.settle({q.get("scope") or "Zones/Work": [q]})
            sends, order, gated, page = markup_of(fq, q)
            for aid in order:
                data = sends[aid]
                if data["a"] in ("look", "allow"):
                    continue                                    # the wall's own two are held by the next case, behind their gates
                d.ask("contextact", do="reset")
                feed(d, one_place(fq, vc, q))
                open_scope(d)
                d.ask("bridge", clear=True)
                d.ask("contextact", do="field", text="Greta Hale in Sales")
                d.ask("contextact", do="day", text="2099-01-05")
                got = d.ask("contextact", do="press", answer=aid)
                if "error" in got:
                    faults.append("%s / %s: %s" % (name, aid, got))
                    continue
                tried += 1
                sent = acts(d)
                st = state(d)
                a = data["a"]
                req = dict(data.get("req") or {})
                if a == "words":
                    req["words"] = "Greta Hale in Sales"
                if a == "day":
                    req["until"] = "2099-01-05"
                if a == "handoff":
                    want = [req] if data.get("req") else []
                    if not data.get("req") and st["handedOver"][-1:] != [data["phrase"]]:
                        faults.append("%s / %s: the phrase was not handed over (%s)" % (name, aid, st["handedOver"]))
                elif a == "open":
                    want = data["reqs"]
                elif a == "reveal":
                    want = []
                else:
                    want = [req]
                if sent != want:
                    faults.append("%s / %s: sent %s, the page sends %s" % (name, aid, sent, want))
                # a second press while the first answer is out sends nothing more
                if a in ("run", "preview", "keep", "words", "day") and sent:
                    press(d, aid) if "error" not in d.ask("contextact", do="press", answer=aid) else None
                    if acts(d):
                        faults.append("%s / %s: a second press sent another request" % (name, aid))
                d.ask("contextact", do="close")
        assert tried > 60, "only %d answers were tried" % tried
        assert not faults, "\n".join(faults[:12])
    finally:
        clean(d)


# ---- the page-only answers ------------------------------------------------------------------------------------------

def case_the_walls_page_only_answers_wait_for_the_pages_gates_and_are_refused_without_them(d, fx, base):
    """A wall question draws Take it out only after the page's look names the file, and The words are mine only after both texts were shown. Pressed before, they
    are refused and send nothing; the look, the texts and the keep send the page's requests, in its order. The words of the files are held in the pane only while the
    question is up. A wall that names no file asks for its place first, as the page does."""
    fq, seeds, vc = modules()
    named = fq.question(seeds.wall(), "Zones/Work")
    loose = fq.question(seeds.item("wall", "", seeds.DECK, seeds.WALL_LINE), "Zones/Work")
    fq.settle({"Zones/Work": [named]})
    fq.settle({"Zones/Work": [loose]})
    deck = named["wallfile"]
    assert deck and not loose.get("wallfile"), "the two seeds are not a named wall and a loose one"
    try:
        A.native_ready(d)
        for q, first_look in ((named, {"verb": "walls-look", "place": "Zones/Work", "path": deck}), (loose, {"verb": "walls-look", "place": "Zones/Work"})):
            d.ask("contextact", do="reset")
            feed(d, one_place(fq, vc, q))
            st = open_scope(d)
            first = ["show-both"] if q.get("wallfile") else ["skip"]          # #900: no file is named, so Show me both texts would be sure to fail
            assert visible_ids(st) == first, "before the file is named, %s are drawn, not %s" % (visible_ids(st), first)
            got = acts(d)
            assert got == [first_look], "the question asks %s, the page asks %s" % (got, [first_look])
            for blocked in ("take-out", "keep"):
                refused = d.ask("contextact", do="press", answer=blocked)
                assert refused.get("error"), "%s was pressed behind its gate" % blocked
            assert not acts(d), "an answer behind its gate sent a request"
            finding = {"key": q["key"], "path": deck, "id": "f1", "rule": "wording", "sentence": "The words of this file repeat private ones.",
                       "why": "They match a walled file.", "details": "the shared words"}
            reply(d, first_look, ok=True, findings=[finding])
            st = state(d)
            assert visible_ids(st) == ["show-both", "take-out"], "after the file is named: %s" % visible_ids(st)
            assert st["sentence"] == "The words of this file repeat private ones.", "the question does not name its file: %r" % st["sentence"]
            press(d, "show-both")
            look = acts(d)
            assert look == [{"verb": "walls-look", "place": "Zones/Work", "path": deck, "id": "f1"}], look
            assert "keep" not in visible_ids(state(d)), "The words are mine is drawn before the texts were shown"
            reply(d, look[0], ok=True, a={"where": "Work", "before": "the plan: ", "run": "secret sauce recipe", "after": " ends"},
                  b={"where": "Personal", "before": "notes: ", "run": "secret sauce recipe", "after": " begin"}, blob="BLOB-1")
            st = state(d)
            assert len(st["texts"]) == 2 and st["texts"][0]["run"] == "secret sauce recipe", "the texts are not shown: %s" % st["texts"]
            assert "keep" in visible_ids(st), "The words are mine did not come after the texts: %s" % visible_ids(st)
            press(d, "keep")
            keep = acts(d)
            assert keep == [{"verb": "walls-allow", "path": deck, "id": "f1", "blob": "BLOB-1"}], keep
            reply(d, keep[0], ok=True, say="Kept.")
            st = state(d)
            assert st["tally"]["done"] == 1 and st["question"] is None, "the answered wall question is still up: %s" % st["question"]
            assert not st["texts"], "the words of the files stay after the question"
        # the words are dropped when the queue closes, too
        d.ask("contextact", do="reset")
        feed(d, one_place(fq, vc, named))
        open_scope(d)
        reply(d, acts(d)[0], ok=True, findings=[{"key": named["key"], "path": deck, "id": "f1", "rule": "wording"}])
        press(d, "show-both")
        reply(d, acts(d)[0], ok=True, a={"where": "Work", "before": "", "run": "x y z", "after": ""}, b={"where": "Personal", "before": "", "run": "x y z", "after": ""}, blob="B2")
        assert state(d)["texts"], "no texts to drop"
        d.ask("contextact", do="close")
        assert not state(d)["texts"], "the words of the files stay after the queue closed"
        # a check that finds nothing to take out says so and leaves no answer that would take anything out
        d.ask("contextact", do="reset")
        feed(d, one_place(fq, vc, named))
        open_scope(d)
        reply(d, acts(d)[0], ok=True, findings=[], say="The check finds nothing to take out in this file now.")
        st = state(d)
        assert "take-out" not in visible_ids(st) and "show-both" not in visible_ids(st), "an answer is drawn for a file with nothing in it: %s" % visible_ids(st)
        assert "nothing to take out" in " ".join(st["said"].values()), st["said"]
        assert visible_ids(st) == ["check-again", "skip"], "a wall question with nothing to act on offers %s" % visible_ids(st)
    finally:
        clean(d)


# ---- closing, refusals and background work -------------------------------------------------------------------------------

def case_closing_the_queue_works_in_the_answers_it_took_and_only_those(d, fx, base):
    """A wiki question answered in words is an answer the night works in: closing the queue hands the request that names its place to the assistant, once. A queue
    that took none sends none. Back to the overview does what Close does."""
    fq, seeds, vc = modules()
    q = fq.wiki_question(seeds.wiki_q())
    fq.settle({"Zones/Work": [q]})
    try:
        A.native_ready(d)
        feed(d, one_place(fq, vc, q))
        # On the Context tab, as a person answers: off it, show() closes a queue that holds answers (H2), and the read below would race it.
        d.ask("todoact", do="tab", tab="questions")
        d.wait(lambda: state(d)["paneShown"] and d.ask("todo")["selected"] == "questions", 15, "the queue on the Context tab")
        open_scope(d)
        d.ask("contextact", do="close")
        assert state(d)["handedOver"] == [], "a queue that took no answer handed something over: %s" % state(d)["handedOver"]
        open_scope(d)
        d.ask("contextact", do="field", text="Greta Hale")
        press(d, "decide")
        sent = acts(d)
        assert [s["verb"] for s in sent] == ["question-decide"] and sent[0]["words"] == "Greta Hale", sent
        reply(d, sent[0], ok=True, say="Decided.")
        st = state(d)
        assert st["tally"]["done"] == 1 and st["taken"] == {"Zones/Work": 1}, "the answer was not counted: %s" % st["tally"]
        assert st["question"] is None and st["summary"] == "1 done", "the place is not done: %s" % st["summary"]
        d.ask("contextact", do="close")
        assert state(d)["handedOver"] == ["work in the answers in Work"], "closing handed over %s" % state(d)["handedOver"]
        open_scope(d)
        d.ask("contextact", do="close")
        assert state(d)["handedOver"] == ["work in the answers in Work"], "a second close handed the request over again"
    finally:
        d.ask("todoact", do="tab", tab="overview")
        clean(d)


def case_a_refused_answer_stays_open_and_the_one_that_stands_in_for_it_takes_its_place(d, fx, base):
    """A refusal is said under the answers: the answer is disabled, Try with my assistant offers its phrase and Skip for now appears and moves on; a refusal that
    says nothing can move shows the answer that stands in for it, in its place, and pressing it sends what the page's button sends."""
    fq, seeds, vc = modules()
    plain = seeds.plain_item("note-long")
    q = fq.question(plain, "Zones/Work", seeds.PLAN_MOVES)
    q2 = fq.question(seeds.plain_item("fix-failed", "Zones/Work/Acme Review/One.md"), "Zones/Work")
    fq.settle({"Zones/Work": [q, q2]})
    sends, order, gated, page = markup_of(fq, q)
    sends2 = markup_of(fq, q2)[0]
    try:
        A.native_ready(d)
        body = fq.document({"Zones/Work": [q, q2]}, {"Zones/Work": "Work"}, {"Zones/Work": "Work"}, TODAY)
        feed(d, vc.normalise(body, TODAY))
        open_scope(d)
        press(d, "move-older")
        sent = acts(d)
        assert sent == [sends["move-older"]["req"]], sent
        reply(d, sent[0], ok=False, say="Nothing can move: every dated entry is newer than a week.")
        st = state(d)
        assert "Nothing can move" in st["refused"].get(st["question"], ""), "the refusal is not said: %s" % st["refused"]
        row = {r["id"]: r for r in st["rows"]}
        assert not row["move-older"]["visible"] and row["split"]["visible"], "the answer that stands in is not drawn: %s" % visible_ids(st)
        assert st["question"] in st["skipShown"], "Skip for now is not offered after a refusal"
        press(d, "split")
        stand_in = acts(d)
        want_in = sends["split"].get("req")
        assert stand_in == ([want_in] if want_in else []), "the answer in its place sends %s, the page's button %s" % (stand_in, want_in)
        if not want_in:
            assert state(d)["handedOver"][-1:] == [sends["split"]["phrase"]] and state(d)["tally"]["handed"] == 1, state(d)["handedOver"]
        if want_in:
            reply(d, stand_in[0], ok=True, say="Split it.")
            assert state(d)["tally"]["done"] == 1, "the stand-in's reply was not counted: %s" % state(d)["tally"]
        # another refusal, of an edit the engine ran: the answer is disabled, "Try with my assistant" offers the phrase, Skip for now moves on
        st = state(d)
        first = st["question"]
        assert first and first != q["gk"], "the next question is not up: %s" % first
        press(d, "fix-now")
        sent = acts(d)
        assert len(sent) == 1 and sent[0]["verb"] == "finding", sent
        assert first in state(d)["busy"], "the edit is not running in the background"
        reply(d, sent[0], ok=False, say="That could not be changed.")
        st = state(d)
        assert st["question"] == first and "That could not be changed." in st["refused"][first], "the refusal did not keep the question open: %s" % st["refused"]
        assert not {r["id"]: r for r in st["rows"]}["fix-now"]["enabled"], "the refused answer can be pressed again"
        d.ask("contextact", do="try")
        st = state(d)
        assert st["handedOver"][-1:] == [sends2["fix-now"]["phrase"]] and st["tally"]["handed"] == 1, "Try with my assistant did not hand the phrase over: %s" % st["handedOver"]
        # and Skip for now: a question refused once more is left for later
        d.ask("contextact", do="reset")
        feed(d, vc.normalise(fq.document({"Zones/Work": [q2]}, {"Zones/Work": "Work"}, {"Zones/Work": "Work"}, TODAY), TODAY))
        open_scope(d)
        press(d, "fix-now")
        reply(d, acts(d)[0], ok=False, say="That could not be changed.")
        d.ask("contextact", do="skip")
        st = state(d)
        assert st["tally"]["skipped"] == 1 and st["question"] is None, "Skip for now did not move on: %s" % st["question"]
    finally:
        clean(d)


def case_a_bounded_edit_runs_in_the_background_one_at_a_time_and_can_be_undone(d, fx, base):
    """An answer that asks the engine leaves the queue at once and runs in the background, one at a time for each place; its reply puts a line with Undo and Show me
    under the next question; Undo sends the request the reply gave; a reply that says the engine is not there hands the phrase over."""
    fq, seeds, vc = modules()
    one = fq.question(seeds.plain_item("fix-failed", "Zones/Work/Acme Review/One.md"), "Zones/Work")
    two = fq.question(seeds.plain_item("fix-failed", "Zones/Work/Acme Review/Two.md"), "Zones/Work")
    fq.settle({"Zones/Work": [one, two]})
    sends, order, gated, page = markup_of(fq, one)
    try:
        A.native_ready(d)
        body = fq.document({"Zones/Work": [one, two]}, {"Zones/Work": "Work"}, {"Zones/Work": "Work"}, TODAY)
        feed(d, vc.normalise(body, TODAY))
        st = open_scope(d)
        first = st["question"]
        press(d, "fix-now")
        sent = acts(d)
        assert len(sent) == 1 and sent[0]["verb"] == "finding" and sent[0]["path"].endswith("One.md"), "the engine is not asked for the first: %s" % sent
        st = state(d)
        assert first in st["busy"] and st["question"] != first, "the question did not leave the queue while its edit runs: %s" % st["busy"]
        press(d, "fix-now")
        assert not acts(d), "a second edit of the place started before the first ended"
        reply(d, sent[0], ok=True, say="Shortened it.", undo={"verb": "finding", "kind": "fix-failed", "path": sent[0]["path"], "answer": "undo-bounded"}, commit=True)
        second = acts(d)
        assert len(second) == 1 and second[0]["path"].endswith("Two.md"), "the second edit did not start when the first ended: %s" % second
        st = state(d)
        assert st["tally"]["done"] == 1 and st["last"] and st["last"]["undo"] and st["last"]["show"], "the result line is not drawn: %s" % st["last"]
        d.ask("contextact", do="undo")
        undo = acts(d)
        assert undo and undo[0]["answer"] == "undo-bounded", undo
        reply(d, undo[0], ok=True, say="Undone: the page is as it was.")
        assert state(d)["last"]["text"] == "Undone: the page is as it was." and not state(d)["last"]["undo"], state(d)["last"]
        reply(d, second[0], ok=False, unavailable=True, say="No engine.")
        st = state(d)
        assert st["handedOver"][-1:] == [sends["fix-now"]["phrase"].replace("One.md", "Two.md")] or st["tally"]["handed"] == 1, "the phrase was not handed over: %s" % st["handedOver"]
    finally:
        clean(d)


# ---- the page --------------------------------------------------------------------------------------------------------

def case_the_helper_is_asked_for_the_context_document(d, fx, base):
    """The app names `context` in the documents it draws, and the helper sends it: the live state lists it among the documents held."""
    try:
        A.native_ready(d)
        d.wait(lambda: "context" in d.ask("live")["documents"], 40, "the helper's context document")
        assert '"context"' in d.ask("live")["inputs"], "the app does not name context in what it draws: %s" % d.ask("live")["inputs"]
    finally:
        clean(d)


# ---- why there is a list, or none (#969) --------------------------------------------------------------------------

def state_doc(vc, state, missing=(), look="", queue=None, lines=()):
    """The helper's document in one state: `queue` holds the questions of a list, else there is none. As the core's reader hands it on."""
    body = dict(queue) if queue else {"api": 1, "today": TODAY, "readable": state == "whole", "scopes": [], "left": []}
    body.update(state=state, missing=list(missing), look=look)
    if lines:
        body["lines"] = list(lines)
    return vc.normalise(body, TODAY)


def states(fq, seeds, vc):
    """Each state of the pane with no document loaded left out: (name, document, the sentence, the button, whether a list is drawn)."""
    queue = whole_queue(fq, seeds, vc)
    return [("none", state_doc(vc, "none"), "Garrick has not looked through your whole workspace yet, so it cannot list what needs you.", "Look now", False),
            ("partial", state_doc(vc, "partial", ["Personal", "the Knowledge wiki"]),
             "Garrick has not looked at Personal and the Knowledge wiki yet, so it cannot say whether anything needs you.", "Look now", False),
            ("partial with questions", state_doc(vc, "partial", ["Personal"], queue=queue), "Garrick has not looked at Personal yet.", "Look now", True),
            ("fault", vc.unreadable(TODAY), "Garrick could not read the list.", "Try again", False),
            ("empty", state_doc(vc, "whole", lines=["Context debt 3 \u00b7 Last nurture Thu 03 Dec"]), "Nothing needs you. Garrick last looked on Thu 03 Dec.", "Look again", False),
            ("with questions", state_doc(vc, "whole", queue=queue), "", "", True),
            ("looking", state_doc(vc, "none", look="running"),
             "Garrick is looking through your whole workspace now. The list appears here when it is done.", "Look now", False),
            ("failed", state_doc(vc, "none", look="failed"), "Garrick could not finish looking through your workspace.", "Look again", False),
            ("not read", state_doc(vc, "partial", ["Personal"], lines=[UNREAD]),
             UNREAD + " Garrick has not looked at Personal yet either, so it cannot say whether anything else needs you.", "Look now", False)]


UNREAD = "Not read: 1 finding. Garrick could not read it, so it is not in this list."
NOT_READ = "Garrick has not read the list yet. Try again in a moment."


def on_screen(d, sentence, button):
    """What an assistive client finds drawn: the sentence and the button, each with a size and inside the window. A hidden pane has neither,
    whatever the app's state says it would say."""
    items = d.ask("axtree")["items"]
    win = [i for i in items if i["role"] == "AXWindow"][0]
    def drawn(i):
        return i["w"] > 0 and i["h"] > 0 and i["x"] >= win["x"] and i["y"] >= win["y"] and i["y"] + i["h"] <= win["y"] + win["h"]
    said = [i["value"] or i["label"] for i in items if i["ident"] in ("ctx-why", "ctx-not-read") and i["role"] == "AXStaticText" and drawn(i)]
    assert said == ([sentence] if sentence else []), "on screen the pane says %s, not %r" % (said, sentence)
    buttons = [i for i in items if i["ident"] == "ctx-why-button" and i["role"] == "AXButton" and drawn(i)]
    assert [i["label"] for i in buttons] == ([button] if button else []), "on screen the pane has the buttons %s, not %r" % ([i["label"] for i in buttons], button)
    return items


def one_state(name):
    def case(d, fx, base):
        fq, seeds, vc = modules()
        _, doc, sentence, button, listed = [x for x in states(fq, seeds, vc) if x[0] == name][0]
        try:
            A.native_ready(d)
            feed(d, doc)
            d.ask("todoact", do="tab", tab="questions")
            d.wait(lambda: state(d)["paneShown"], 15, "the queue on the Context tab")
            shots(d, "context-%s" % name.replace(" ", "-"))      # first, so a --fail-first-on run pictures the older pane too
            st = state(d)
            assert st.get("pane") == sentence, "the pane says %r, not %r" % (st.get("pane"), sentence)
            assert st.get("button") == button, "the button is %r, not %r" % (st.get("button"), button)
            assert bool(st["scopes"]) == listed, "a list is %s: %s" % ("drawn" if st["scopes"] else "not drawn", st["scopes"])
            items = on_screen(d, sentence, button)
            idents = [i["ident"] for i in items]
            assert ("ctx-why-mark" in idents) == (name in ("fault", "failed")), "the warning mark is %s" % ("there" if "ctx-why-mark" in idents else "missing")
            assert ("ctx-why-progress" in idents) == (name == "looking"), "the progress indicator is %s" % ("there" if "ctx-why-progress" in idents else "missing")
            if name == "looking":
                acts(d)
                d.ask("axtree", press={"role": "AXButton", "label": button})
                time.sleep(1)
                assert acts(d) == [], "the button sends a request while Garrick is looking"
            if name == "partial with questions":
                why = [i for i in items if i["ident"] == "ctx-why"][0]
                rows = [i for i in items if i["ident"].startswith("ctx-open-")]
                assert rows and all(i["y"] < why["y"] for i in rows), "the places not looked at stand before the questions"
            if not listed:
                assert not st.get("countShown"), "a count stands with no list under it"
        finally:
            clean(d)
    case.__doc__ = "#969: the pane with %s says one plain sentence and offers one button." % name
    return case


def case_a_pane_that_has_not_read_the_list_says_so_and_offers_to_try_again(d, fx, base):
    """#969: with no document read, after the time a first read takes, the pane says so on screen, with one button; before that it shows nothing."""
    try:
        A.native_ready(d)
        d.ask("contextfeed", frozen=True, forced=False, off=True, notReadWait=3)
        d.ask("todoact", do="tab", tab="questions")
        assert not state(d)["paneShown"], "the sentence shows before the first read has had its time"
        d.wait(lambda: state(d)["paneShown"], 20, "the Context tab to say that the list is not read")
        on_screen(d, NOT_READ, "Try again")
        shots(d, "context-not-loaded")
    finally:
        d.ask("contextfeed", notReadWait=10)
        clean(d)


def case_look_now_sends_one_request_with_no_field_and_try_again_reads_again(d, fx, base):
    """#969: Look now sends the verb `look-now` and nothing else; Try again asks the helper for the document again."""
    fq, seeds, vc = modules()
    nurture = fx.ws / "System" / "generated" / "nurture"
    try:
        A.native_ready(d)
        feed(d, state_doc(vc, "none"))
        d.ask("todoact", do="tab", tab="questions")
        on_screen(d, "Garrick has not looked through your whole workspace yet, so it cannot list what needs you.", "Look now")
        acts(d)
        got = d.ask("axtree", press={"role": "AXButton", "label": "Look now"})
        assert got.get("pressed") == 0, "Look now cannot be pressed: %s" % got
        d.wait(lambda: acts(d, clear=False), 10, "the request")
        sent = acts(d)
        assert sent == [{"verb": "look-now"}], "Look now sent %s" % sent
        feed(d, vc.unreadable(TODAY))
        on_screen(d, "Garrick could not read the list.", "Try again")
        d.ask("bridge", clear=True)
        assert d.ask("axtree", press={"role": "AXButton", "label": "Try again"}).get("pressed") == 0
        assert {"reread": "context"} in state(d).get("sent", []), "Try again asks for nothing: %s" % state(d).get("sent")
    finally:
        time.sleep(3)                      # the run the press started ends before its records go
        shutil.rmtree(str(nurture), ignore_errors=True)
        clean(d)


def case_after_look_now_the_list_appears_without_a_restart(d, fx, base):
    """#969, end to end on the fixture: with no record the pane says so; Look now runs Nurture over the whole workspace; the pane then
    has no sentence to say that it has not looked."""
    nurture = fx.ws / "System" / "generated" / "nurture"
    script = fx.ws / "System" / "status" / "page_action.py"
    original = script.read_text(encoding="utf-8")
    try:
        marker = "def page_route(ws: Path) -> bool:\n"       # the scratch app sits in no Applications folder: its bridge counts as the page's
        assert marker in original, "page_action.py has no page_route to stand in for"
        script.write_text(original.replace(marker, marker + "    return True\n", 1), encoding="utf-8")
        shutil.rmtree(str(nurture), ignore_errors=True)
        A.native_ready(d)
        d.ask("contextfeed", frozen=False, forced=False)
        d.ask("todoact", do="tab", tab="questions")
        d.wait(lambda: state(d).get("coverage") == "none", 60, "the helper's document with no record")
        on_screen(d, "Garrick has not looked through your whole workspace yet, so it cannot list what needs you.", "Look now")
        assert d.ask("axtree", press={"role": "AXButton", "label": "Look now"}).get("pressed") == 0
        d.wait(lambda: state(d).get("coverage") == "whole", 180, "the run to end and the list to be read again")
        assert "has not looked" not in state(d).get("pane", ""), state(d).get("pane")
    finally:
        script.write_text(original, encoding="utf-8")
        shutil.rmtree(str(nurture), ignore_errors=True)
        clean(d)


case_after_look_now_the_list_appears_without_a_restart.live = True      # the press reaches page_action.py (--worklive)


# ---- the fix round after the release review (0.92.0) --------------------------------------------------------------------

def empty_doc():
    """A readable document that names no place: nothing needs the user now."""
    return {"api": 1, "today": TODAY, "readable": True, "scopes": [], "left": []}


def case_answering_the_last_question_keeps_the_queue_until_it_is_closed_and_works_in_what_it_took(d, fx, base):
    """The document that follows the last answer names no place. The pane stays on its done screen, closing it works in the answers, and leaving the Context tab
    first does the same. The next document that brings questions back opens at the places, not in the old place."""
    fq, seeds, vc = modules()
    q = fq.wiki_question(seeds.wiki_q())
    fq.settle({"Zones/Work": [q]})
    one = one_place(fq, vc, q)
    try:
        A.native_ready(d)
        for leave in ("close", "tab"):
            d.ask("contextact", do="reset")
            feed(d, one)
            d.ask("todoact", do="tab", tab="questions")
            open_scope(d)
            d.ask("contextact", do="field", text="Greta Hale")
            press(d, "decide")
            sent = acts(d)
            reply(d, sent[0], ok=True, say="Decided.")
            feed(d, empty_doc())
            st = state(d)
            assert st["paneShown"] and st["current"] == "Zones/Work" and st["question"] is None, "the done screen went with the last question: %s" % {k: st[k] for k in ("paneShown", "current", "question")}
            assert st["handedOver"] == [], "the answers were worked in before the queue could be closed: %s" % st["handedOver"]
            if leave == "close":
                d.ask("contextact", do="close")
            else:
                d.ask("todoact", do="tab", tab="overview")
            d.wait(lambda: state(d)["handedOver"] == ["work in the answers in Work"], 10, "the answers to be worked in (%s)" % leave)
            assert state(d)["current"] is None, "the old place stays open: %s" % state(d)["current"]
            feed(d, one)
            assert state(d)["current"] is None, "questions that come back open in the old place"
    finally:
        clean(d)


def case_closing_while_a_wall_question_checks_the_file_asks_again_when_it_opens_again(d, fx, base):
    """A wall question's look that is still out when the queue closes is dropped; the next opening asks again, and the late reply does not name the file."""
    fq, seeds, vc = modules()
    named = fq.question(seeds.wall(), "Zones/Work")
    fq.settle({"Zones/Work": [named]})
    deck = named["wallfile"]
    look = {"verb": "walls-look", "place": "Zones/Work", "path": deck}
    try:
        A.native_ready(d)
        feed(d, one_place(fq, vc, named))
        open_scope(d)
        assert acts(d) == [look], "no look at the first opening"
        d.ask("contextact", do="close")
        reply(d, look, ok=True, findings=[{"key": named["key"], "path": deck, "id": "f1", "rule": "wording"}])
        open_scope(d)
        assert acts(d) == [look], "the look is not asked again after a close during it"
        reply(d, look, ok=True, findings=[{"key": named["key"], "path": deck, "id": "f1", "rule": "wording"}])
        assert "take-out" in visible_ids(state(d)), "the question never names its file: %s" % visible_ids(state(d))
    finally:
        clean(d)


def case_what_a_look_taught_is_forgotten_when_the_question_leaves_the_document(d, fx, base):
    """A wall question that left the document and came back looks again, and shows nothing from the first look."""
    fq, seeds, vc = modules()
    named = fq.question(seeds.wall(), "Zones/Work")
    other = fq.question(seeds.plain_item("fix-failed", "Zones/Work/Acme Review/One.md"), "Zones/Work")
    fq.settle({"Zones/Work": [named, other]})
    deck = named["wallfile"]
    look = {"verb": "walls-look", "place": "Zones/Work", "path": deck}
    both = vc.normalise(fq.document({"Zones/Work": [named, other]}, {"Zones/Work": "Work"}, {"Zones/Work": "Work"}, TODAY), TODAY)
    only = vc.normalise(fq.document({"Zones/Work": [other]}, {"Zones/Work": "Work"}, {"Zones/Work": "Work"}, TODAY), TODAY)
    try:
        A.native_ready(d)
        feed(d, both)
        open_scope(d)
        reply(d, acts(d)[0], ok=True, findings=[{"key": named["key"], "path": deck, "id": "f1", "rule": "wording", "sentence": "Monday's words."}])
        feed(d, only)
        feed(d, both)
        st = state(d)
        assert acts(d) == [look], "the question looks again after it left the document and came back"
        assert st["sentence"] != "Monday's words.", "the first look's sentence stays: %r" % st["sentence"]
    finally:
        clean(d)


def case_the_numbers_of_the_answers_are_the_pages_and_the_keys_pick_by_them(d, fx, base):
    """The visible rows are numbered 1, 2, 3 without a gap and a hidden one has no number; the answer that stands in for a refused one takes its number. 1 to 9 press the visible answer with that
    number, Return the recommended one, Escape closes the queue; a number never presses the answer that needs a day."""
    fq, seeds, vc = modules()
    q = fq.question(seeds.plain_item("note-long"), "Zones/Work", seeds.PLAN_MOVES)
    fq.settle({"Zones/Work": [q]})
    sends, order, gated, page = markup_of(fq, q)
    try:
        A.native_ready(d)
        feed(d, one_place(fq, vc, q))
        d.ask("todoact", do="tab", tab="questions")      # the pane is shown: a hidden one takes no key (0.92.1)
        d.wait(lambda: state(d)["paneShown"], 15, "the queue on the Context tab")
        st = open_scope(d)
        shown = [r for r in st["rows"] if r["visible"] and r["kind"] == "answer"]
        assert [r["n"] for r in shown] == list(range(1, len(shown) + 1)), "the numbers skip: %s" % [(r["id"], r["n"]) for r in st["rows"]]
        assert not [r["id"] for r in st["rows"] if not r["visible"] and r["n"]], "a hidden answer has a number: %s" % [(r["id"], r["n"]) for r in st["rows"]]
        d.ask("bridge", clear=True)
        second = shown[1]["id"]
        if sends[second]["a"] != "day":
            d.ask("contextact", do="key", text="2")
            assert acts(d) == ([sends[second]["req"]] if sends[second].get("req") else []), "key 2 did not press %s" % second
        d.ask("contextact", do="reset")
        feed(d, one_place(fq, vc, q))
        open_scope(d)
        d.ask("bridge", clear=True)
        rec = [r["id"] for r in state(d)["rows"] if r["recommended"]][0]
        d.ask("contextact", do="key", text="return")
        assert acts(d) == ([sends[rec]["req"]] if sends[rec].get("req") else []), "Return did not press the recommended answer %s" % rec
        d.ask("contextact", do="reset")
        feed(d, one_place(fq, vc, q))
        open_scope(d)
        wq = fq.wiki_question(seeds.wiki_q())
        fq.settle({"Zones/Work": [wq]})
        d.ask("contextact", do="reset")
        feed(d, one_place(fq, vc, wq))
        open_scope(d)
        wsends = markup_of(fq, wq)[0]
        days = [r for r in state(d)["rows"] if wsends.get(r["id"], {}).get("a") == "day" and r["visible"]]
        assert days, "the wiki question has no answer that needs a day"
        d.ask("bridge", clear=True)
        got = d.ask("contextact", do="key", text=str(days[0]["n"]))
        assert got.get("error") and not acts(d), "a number pressed the answer that needs a day: %s" % got
        d.ask("contextact", do="key", text="escape")
        assert state(d)["current"] is None, "Escape did not close the queue"
        assert d.ask("contextact", do="key", text="3").get("error"), "a key did something with no queue open"
    finally:
        clean(d)


def case_undo_is_pressed_once_a_refusal_has_a_sentence_and_the_day_starts_tomorrow(d, fx, base):
    """Undo goes with the press; a reply that says it cannot tell is told so. A refused answer is said in the reply's own plain sentence, its raw words under Details.
    The day's answer, pressed with no day picked, puts the answer off to tomorrow."""
    fq, seeds, vc = modules()
    one = fq.question(seeds.plain_item("fix-failed", "Zones/Work/Acme Review/One.md"), "Zones/Work")
    two = fq.question(seeds.plain_item("note-long"), "Zones/Work", seeds.PLAN_MOVES)
    fq.settle({"Zones/Work": [one, two]})
    wq = fq.wiki_question(seeds.wiki_q())
    fq.settle({"Zones/Work": [wq]})
    day_id = [k for k, v in markup_of(fq, wq)[0].items() if v["a"] == "day"]
    assert day_id, "the wiki question has no answer that needs a day"
    try:
        A.native_ready(d)
        feed(d, vc.normalise(fq.document({"Zones/Work": [one, two]}, {"Zones/Work": "Work"}, {"Zones/Work": "Work"}, TODAY), TODAY))
        open_scope(d)
        press(d, "fix-now")
        job = acts(d)[0]
        reply(d, job, ok=True, say="Shortened it.", undo={"verb": "finding", "kind": "fix-failed", "path": job["path"], "answer": "undo-bounded"}, commit=True)
        d.ask("contextact", do="undo")
        undo = acts(d)
        assert state(d)["last"]["undo"] is False, "Undo can be pressed again before the reply"
        d.ask("contextact", do="undo")
        assert not acts(d), "a second Undo sent another request"
        reply(d, undo[0], ok=False, say="raw", plain={"code": "unknown", "band": "We cannot tell."})
        assert state(d)["last"]["text"] == "We cannot tell whether this was undone.", state(d)["last"]
        d.ask("contextact", do="reset")
        feed(d, one_place(fq, vc, wq))
        open_scope(d)
        d.ask("bridge", clear=True)
        d.ask("contextact", do="day", text="")
        press(d, day_id[0])
        sent = acts(d)
        assert sent and sent[0].get("until", "") > TODAY, "the day's answer sent %s with no day picked" % sent
    finally:
        clean(d)


def case_the_places_are_listed_zones_first_by_name_then_the_wikis(d, fx, base):
    """The document may list a wiki's place before a zone's; the pane lists the zones first, as the page's card does."""
    fq, seeds, vc = modules()
    w = fq.wiki_question(seeds.wiki_q())
    z = fq.question(seeds.plain_item("fix-failed", "Zones/Work/Acme Review/One.md"), "Zones/Work")
    fq.settle({"Wikis/Meetings": [w], "Zones/Work": [z]})
    doc = vc.normalise(fq.document({"Wikis/Meetings": [w], "Zones/Work": [z]}, {"Wikis/Meetings": "The Meetings wiki", "Zones/Work": "Work"},
                                   {"Wikis/Meetings": "Meetings", "Zones/Work": "Work"}, TODAY), TODAY)
    try:
        A.native_ready(d)
        feed(d, doc)
        got = [s["scope"] for s in state(d)["scopes"]]
        assert got == ["Zones/Work", "Wikis/Meetings"], "the places are listed %s" % got
    finally:
        clean(d)


def case_real_keys_reach_the_queue_only_when_no_field_has_the_keyboard(d, fx, base):
    """Real key events in the window: with the keyboard in the free line, "12" is typed into the line and presses no answer, and Return sends the line's words, not
    the recommended answer; with no field focused, a real "1" presses the answer numbered 1."""
    fq, seeds, vc = modules()
    q = fq.question(seeds.plain_item("note-long"), "Zones/Work", seeds.PLAN_MOVES)
    fq.settle({"Zones/Work": [q]})
    sends, order, gated, page = markup_of(fq, q)
    try:
        A.native_ready(d)
        feed(d, one_place(fq, vc, q))
        d.ask("todoact", do="tab", tab="questions")
        open_scope(d)
        d.ask("bridge", clear=True)
        # Since 0.97.0 (P7c) the pane is drawn once a document is read, and SwiftUI draws the free line a moment after the queue opens: wait for it.
        d.wait(lambda: state(d)["paneShown"], 15, "the queue on the Context tab")
        tries = []
        d.wait(lambda: tries.append(d.ask("contextact", do="focus", text="free")) or tries[-1].get("typing"), 10, "the free line to take the keyboard")
        got = tries[-1]
        d.ask("contextact", do="keys", text="12")
        time.sleep(1.5)
        assert state(d)["free"] == "12", "the free line holds %r after typing; sent %s; handed %s; resp %s" % (state(d)["free"], acts(d, clear=False), state(d)["handedOver"], got)
        assert not acts(d), "a digit typed in the free line pressed an answer"
        assert state(d)["handedOver"] == [] and state(d)["tally"]["done"] == 0, "a digit typed in the free line answered the question"
        d.ask("contextact", do="keys", text="\r")
        d.wait(lambda: state(d)["handedOver"], 10, "Return in the free line to send its words")
        assert not acts(d), "Return in the free line pressed the recommended answer: %s" % acts(d)
        assert "12" in state(d)["handedOver"][-1], "Return did not send the line's words: %s" % state(d)["handedOver"]
        # no field focused: a real 1 presses the answer numbered 1
        d.ask("contextact", do="reset")
        feed(d, one_place(fq, vc, q))
        st = open_scope(d)
        first = [r["id"] for r in st["rows"] if r["visible"] and r["kind"] == "answer" and r["n"] == 1][0]
        d.ask("bridge", clear=True)
        d.ask("contextact", do="focus", text="pane")
        # The queue has the keyboard once SwiftUI has put its focus there, as a person sees before pressing: a key posted sooner is lost.
        d.wait(lambda: state(d).get("paneFocus"), 10, "the queue to take the keyboard")
        d.ask("contextact", do="keys", text="1")
        d.wait(lambda: acts(d, clear=False), 10, "a real 1 to press the first answer")
        want = [sends[first]["req"]] if sends[first].get("req") else []
        assert want and acts(d) == want, "a real 1 sent %s, the first answer %s sends %s" % (acts(d, clear=False), first, want)
    finally:
        clean(d)


def case_a_hidden_queue_and_the_days_picker_take_no_keys(d, fx, base):
    """N7 and N6, with real key events. Settings over a queue that holds answers: since 0.96.0 (P6e) the page's dialog is never opened, so the queue stays
    (no pane is hidden by Settings any more; since 0.97.0 the app has no page, so no `settingsOver` to read). On a wiki question, with the keyboard in the day picker of Later, "15" and Return are the picker's: no answer is taken, no request leaves."""
    fq, seeds, vc = modules()
    q = fq.question(seeds.plain_item("note-long"), "Zones/Work", seeds.PLAN_MOVES)
    wiki = fq.wiki_question(seeds.wiki_q())
    fq.settle({"Zones/Work": [q, wiki]})
    try:
        A.native_ready(d)
        # (a) Settings over an open queue. Since 0.96.0 (P6e) Settings is always the app's window: with the app's turned off the page's dialog is not
        # opened over the queue, so the pane stays and keeps the queue, and the app asks the helper for its document again.
        feed(d, one_place(fq, vc, q))
        d.ask("todoact", do="tab", tab="questions")
        d.wait(lambda: state(d)["paneShown"], 15, "the queue on the Context tab")
        open_scope(d)
        d.ask("settingsfeed", forced=True)
        asked = d.ask("todo")["head"]["settingsAsked"]
        d.ask("headact", do="settings")
        d.wait(lambda: d.ask("todo")["head"]["settingsAsked"] == asked + 1, 10, "Settings to be asked of the helper again")
        assert state(d)["paneShown"] and state(d)["current"] == "Zones/Work", "Settings hid or closed the queue"
        # (b) the day picker of Later, on a wiki question
        d.ask("contextact", do="reset")
        feed(d, one_place(fq, vc, wiki))
        open_scope(d)
        d.ask("contextact", do="field", text="Greta Hale")         # the words are in: the answer numbered 1 is on offer, so a key that reached it would press it
        # The queue opened again asks for the keyboard once SwiftUI has drawn it (0.98.0), which would take it from the picker: the picker is pressed after that,
        # when it is drawn and the words have put the answer on offer, as a person sees all three before pressing.
        d.ask("contextact", do="focus", text="pane")
        d.wait(lambda: state(d).get("paneFocus"), 10, "the queue opened again to have taken the keyboard")
        d.wait(lambda: [r for r in state(d)["rows"] if r["visible"] and r["enabled"] and r["kind"] == "answer" and r["id"] != "later"], 10, "the words to put an answer on offer")
        d.ask("bridge", clear=True)
        tries = []
        d.wait(lambda: tries.append(d.ask("contextact", do="focus", text="picker")) or "error" not in tries[-1], 10, "the day picker to be drawn")
        got = tries[-1]
        # Two reads in a row: the queue's own asking, which comes a turn of the app's loop after it is drawn, is over and has not taken the keyboard back.
        # (`paneFocus` is SwiftUI's word, and stays true when AppKit gives the keyboard to the picker.)
        held = []
        d.wait(lambda: held.append(d.ask("rowact", do="taps")["picker"]) or held[-2:] == [True, True], 10, "the keyboard to stay the picker's")
        assert got.get("picker"), "the day picker did not take the keyboard: %s" % got
        on_offer = [r for r in state(d)["rows"] if r["visible"] and r["enabled"] and r["kind"] == "answer" and r["id"] != "later"]
        assert on_offer, "no answer is on offer to a number: %s" % [(r["id"], r["kind"], r["n"], r["enabled"]) for r in state(d)["rows"]]
        n = on_offer[0]["n"]
        d.ask("contextact", do="keys", text="15\r%d" % n)         # a day, Return, and the number of an answer: the picker's, every one
        time.sleep(1.5)
        st = state(d)
        assert not acts(d), "15 and Return typed in the day picker sent a request: %s" % acts(d, clear=False)
        assert st["tally"]["done"] == 0 and st["handedOver"] == [] and st["question"] is not None, "15 and Return typed in the day picker answered the question: %s" % st["tally"]
        got = d.ask("contextact", do="key", text=str(n))
        assert "error" in got and not acts(d), "the queue's own key pressed an answer while the day picker had the keyboard: %s, sent %s" % (got, acts(d, clear=False))
    finally:
        d.ask("headact", do="closesettings")
        clean(d)


def case_with_no_assistant_the_words_stay_on_the_pane_with_a_button_and_the_clipboard_is_left_alone(d, fx, base):
    """Closing a queue that took an answer, with no assistant switched on: the words of the request stay on the pane with a button, nothing is copied, and the
    clipboard is replaced only when the button is pressed. With an assistant, the request goes to it, as before."""
    fq, seeds, vc = modules()
    q = fq.wiki_question(seeds.wiki_q())
    fq.settle({"Zones/Work": [q]})
    words = "work in the answers in Work"
    try:
        A.native_ready(d)
        feed(d, one_place(fq, vc, q))
        d.ask("contextfeed", noAssistant=True)
        d.ask("todoact", do="tab", tab="questions")
        d.wait(lambda: state(d)["paneShown"], 15, "the queue on the Context tab")
        open_scope(d)
        d.ask("contextact", do="field", text="Greta Hale")
        press(d, "decide")
        sent = acts(d)
        reply(d, sent[0], ok=True, say="Decided.")
        count = state(d)["changeCount"]
        d.ask("contextact", do="close")
        st = state(d)
        assert st.get("held") == [words], "the words of the request are not on the pane: held %s, handed over %s" % (st.get("held"), st["handedOver"])
        assert st["handedOver"] == [] and st["current"] is None, "the request went somewhere with no assistant switched on: %s" % st["handedOver"]
        assert st["paneShown"], "the pane is not drawn, so the words are not shown"
        time.sleep(0.5)
        assert state(d)["changeCount"] == count and st["copied"] == [], "closing the queue wrote the clipboard: %s" % st["copied"]
        d.ask("contextact", do="copyheld", text=words)
        st = state(d)
        assert st["copied"] == [words], "the button did not copy the words: %s" % st["copied"]
        assert st["held"] == [], "the words stay after the button was pressed"
        assert st["changeCount"] == count, "--drive wrote this Mac's clipboard"
    finally:
        d.ask("contextfeed", noAssistant=False)
        clean(d)


def case_one_unreadable_document_keeps_an_open_queue_and_a_second_in_a_row_closes_it(d, fx, base):
    """A queue that is open keeps its tally and its place through one document the app cannot read; the second one in a row closes it, and works in the answers it
    took, as a stopped helper does."""
    fq, seeds, vc = modules()
    q = fq.wiki_question(seeds.wiki_q())
    other = fq.wiki_question(seeds.wiki_q(file="questions/261105 - Second owner.md", title="Who owns the second renewal?"))
    fq.settle({"Zones/Work": [q, other]})
    bad = {"api": 1, "today": TODAY, "readable": False, "scopes": [], "left": []}
    good = one_place(fq, vc, q)
    try:
        A.native_ready(d)
        feed(d, one_place_of(fq, vc, [q, other]))
        d.ask("todoact", do="tab", tab="questions")
        d.wait(lambda: state(d)["paneShown"], 15, "the queue on the Context tab")
        open_scope(d)
        d.ask("contextact", do="field", text="Greta Hale")
        press(d, "decide")
        sent = acts(d)
        reply(d, sent[0], ok=True, say="Decided.")
        before = state(d)
        assert before["tally"]["done"] == 1 and before["taken"] == {"Zones/Work": 1}, before["tally"]
        d.ask("contextfeed", doc=bad)
        st = state(d)
        assert st["current"] == "Zones/Work" and st["paneShown"], "one unreadable document closed the queue: %s" % st["current"]
        assert st["tally"] == before["tally"] and st["question"] == before["question"] and st["total"] == before["total"], "the tally or the place went: %s" % st["tally"]
        assert st["handedOver"] == [], "one unreadable document handed the answers over: %s" % st["handedOver"]
        d.ask("contextfeed", doc=one_place_of(fq, vc, [q, other]))
        d.ask("contextfeed", doc=bad)
        assert state(d)["current"] == "Zones/Work", "an unreadable document after a readable one closed the queue"
        d.ask("contextfeed", doc=bad)
        st = state(d)
        assert st["current"] is None, "a second unreadable document in a row left the queue open"
        assert st["handedOver"] == ["work in the answers in Work"], "closing on it did not work in the answers: %s" % st["handedOver"]
    finally:
        clean(d)


def case_one_unreadable_document_that_no_readable_one_follows_closes_the_queue_after_the_wait(d, fx, base):
    """The passed-over document is not kept for ever: with no readable one after it within the wait (shortened here, 30 seconds in the app), the queue gives way as v0.92.0
    gave way at once, and works in the answers it took."""
    fq, seeds, vc = modules()
    q = fq.wiki_question(seeds.wiki_q())
    other = fq.wiki_question(seeds.wiki_q(file="questions/261105 - Second owner.md", title="Who owns the second renewal?"))
    fq.settle({"Zones/Work": [q, other]})
    bad = {"api": 1, "today": TODAY, "readable": False, "scopes": [], "left": []}
    try:
        A.native_ready(d)
        d.ask("contextfeed", unreadableWait=2.0)
        feed(d, one_place_of(fq, vc, [q, other]))
        d.ask("todoact", do="tab", tab="questions")
        d.wait(lambda: state(d)["paneShown"], 15, "the queue on the Context tab")
        open_scope(d)
        d.ask("contextact", do="field", text="Greta Hale")
        press(d, "decide")
        reply(d, acts(d)[0], ok=True, say="Decided.")
        d.ask("contextfeed", doc=bad)
        assert state(d)["current"] == "Zones/Work", "one unreadable document closed the queue at once"
        d.wait(lambda: state(d)["current"] is None, 15, "the queue to give way when no readable document follows")
        st = state(d)
        assert st["handedOver"] == ["work in the answers in Work"] and not st["readable"], "the queue stayed readable or did not work in the answers: %s" % st["handedOver"]
        # a readable document inside the wait keeps it open
        d.ask("contextact", do="reset")
        feed(d, one_place_of(fq, vc, [q, other]))
        open_scope(d)
        d.ask("contextfeed", doc=bad)
        feed(d, one_place_of(fq, vc, [q, other]))
        time.sleep(3.0)
        assert state(d)["current"] == "Zones/Work", "a readable document did not keep the passed-over queue open"
    finally:
        d.ask("contextfeed", unreadableWait=30.0)
        clean(d)


def one_place_of(fq, vc, qs, scope="Zones/Work", name="Work", work="Work"):
    """The helper's document for a queue of several questions of one place."""
    return vc.normalise(fq.document({scope: qs}, {scope: name}, {scope: work}, TODAY), TODAY)


def kept_check(d, stamp, at=None):
    """The helper's `check` document, as the app takes it: the kept check result stamped by what it holds."""
    held = d.ask("live")["held"].get("check", 0)
    ident = d.ask("live")["identity"]
    d.ask("livefeed", message={"type": "doc", "name": "check", "identity": ident, "generation": max(held, 10 ** 6) + 1 + int(time.time()) % 1000,
                               "built": "2026-12-05T09:00:00", "body": {"api": 1, "kept": {"workspace": "x", "at": at if at is not None else stamp, "result": {"findings": stamp}}}})


def case_a_look_at_a_wall_file_is_forgotten_when_the_kept_check_result_changes(d, fx, base):
    """An unlisted wall question's words are the same whatever the finding. A wall that answered "nothing to take out" shows Show me both texts again when a new kept
    check result names a finding."""
    fq, seeds, vc = modules()
    unlisted = fq.question(seeds.item("wall", "", seeds.DECK, seeds.WALL_LINE), "Zones/Work")
    fq.settle({"Zones/Work": [unlisted]})
    place_look = {"verb": "walls-look", "place": "Zones/Work"}
    try:
        A.native_ready(d)
        d.wait(lambda: d.ask("live").get("running"), 60, "the helper")
        kept_check(d, 1)
        feed(d, one_place(fq, vc, unlisted))
        open_scope(d)
        assert acts(d) == [place_look], "no look at the first opening"
        reply(d, place_look, ok=True, findings=[])
        time.sleep(0.3)
        assert "show-both" not in visible_ids(state(d)), "Show me both texts is shown after a look that found nothing: %s" % visible_ids(state(d))
        kept_check(d, 1, at=99)                # the check ran again with the same result: only its time is new
        time.sleep(0.5)
        assert acts(d) == [], "a new time on the same result sent another look: %s" % acts(d, clear=False)
        kept_check(d, 2)
        time.sleep(0.5)
        assert acts(d) == [place_look], "the question does not look again when the kept check result changes"
        reply(d, place_look, ok=True, findings=[{"key": unlisted["key"], "path": seeds.DECK, "id": "f1", "rule": "wording", "sentence": "Monday's words."}])
        time.sleep(0.3)
        st = state(d)
        assert "show-both" in visible_ids(st) or "take-out" in visible_ids(st), "the second look's finding does not show the answers again: %s" % visible_ids(st)
        assert "show-both" in [r["id"] for r in st["rows"] if r["visible"]], "Show me both texts is not shown again: %s" % [(r["id"], r["visible"]) for r in st["rows"]]
    finally:
        clean(d)


case_a_look_at_a_wall_file_is_forgotten_when_the_kept_check_result_changes.live = True


WORDS = "work in the answers in Work"


def _took_an_answer_with_no_assistant(d, fq, seeds, vc):
    """A queue of two questions with one answer taken, in an app with no assistant switched on, on the Context tab. Returns the two questions."""
    q = fq.wiki_question(seeds.wiki_q())
    other = fq.wiki_question(seeds.wiki_q(file="questions/261105 - Second owner.md", title="Who owns the second renewal?"))
    fq.settle({"Zones/Work": [q, other]})
    A.native_ready(d)
    d.ask("contextfeed", noAssistant=True)
    feed(d, one_place_of(fq, vc, [q, other]))
    d.ask("todoact", do="tab", tab="questions")
    d.wait(lambda: state(d)["paneShown"], 15, "the queue on the Context tab")
    open_scope(d)
    d.ask("contextact", do="field", text="Greta Hale")
    press(d, "decide")
    reply(d, acts(d)[0], ok=True, say="Decided.")
    assert state(d)["taken"] == {"Zones/Work": 1}, state(d)["taken"]
    return q, other


def _the_words_are_on_the_pane(d, how):
    st = state(d)
    assert st["current"] is None, "the queue stayed open (%s)" % how
    assert st.get("held") == [WORDS], "the words are not held after the queue gave way (%s): held %s, handed over %s" % (how, st.get("held"), st["handedOver"])
    assert st["enabled"] and st["paneShown"], "the pane is not drawn, so the held words show no Copy it or Dismiss (%s): enabled %s, shown %s" % (how, st["enabled"], st["paneShown"])
    assert st["handedOver"] == [] and st["copied"] == [], "the words went somewhere on their own (%s)" % how


def case_a_queue_that_gives_way_on_two_unreadable_documents_with_no_assistant_shows_the_held_words(d, fx, base):
    """With no assistant switched on, a queue that gives way on a second unreadable document in a row keeps its pane drawn, with the held words and their two buttons."""
    fq, seeds, vc = modules()
    bad = {"api": 1, "today": TODAY, "readable": False, "scopes": [], "left": []}
    try:
        _took_an_answer_with_no_assistant(d, fq, seeds, vc)
        d.ask("contextfeed", doc=bad)
        assert state(d)["current"] == "Zones/Work", "one unreadable document closed the queue"
        d.ask("contextfeed", doc=bad)
        _the_words_are_on_the_pane(d, "two unreadable documents")
        d.ask("contextact", do="dismissheld", text=WORDS)
        assert state(d)["held"] == [], "Dismiss left the words"
    finally:
        d.ask("contextfeed", noAssistant=False)
        clean(d)


def case_a_queue_that_gives_way_on_the_wait_with_no_assistant_shows_the_held_words(d, fx, base):
    """With no assistant switched on, a passed-over unreadable document that no readable one follows within the wait closes the queue, and the held words are shown."""
    fq, seeds, vc = modules()
    bad = {"api": 1, "today": TODAY, "readable": False, "scopes": [], "left": []}
    try:
        d.ask("contextfeed", unreadableWait=2.0)
        _took_an_answer_with_no_assistant(d, fq, seeds, vc)
        d.ask("contextfeed", doc=bad)
        assert state(d)["current"] == "Zones/Work", "one unreadable document closed the queue at once"
        d.wait(lambda: state(d)["current"] is None, 15, "the queue to give way when no readable document follows")
        _the_words_are_on_the_pane(d, "the wait")
        d.ask("contextact", do="copyheld", text=WORDS)
        assert state(d)["copied"] == [WORDS] and state(d)["held"] == [], "Copy it did not copy the words and clear them"
    finally:
        d.ask("contextfeed", unreadableWait=30.0, noAssistant=False)
        clean(d)


def case_a_queue_that_gives_way_when_the_helper_stops_with_no_assistant_shows_the_held_words(d, fx, base):
    """With no assistant switched on, a queue whose helper stops (its document is withdrawn) closes, and the held words are shown."""
    fq, seeds, vc = modules()
    try:
        _took_an_answer_with_no_assistant(d, fq, seeds, vc)
        d.ask("contextfeed", off=True)
        _the_words_are_on_the_pane(d, "the helper stopping")
    finally:
        d.ask("contextfeed", noAssistant=False)
        clean(d)


def case_words_held_when_the_tab_is_left_are_kept_through_a_quit_and_shown_when_the_tab_is_opened_again(d, fx, base):
    """With no assistant switched on, the words held when the Context tab is left stay kept in the app's own settings (nothing in the workspace): a quit and a start
    again, and the tab opened, shows them with Copy it and Dismiss. Dismiss, or Copy it, removes them for good."""
    fq, seeds, vc = modules()
    d2 = None
    try:
        _took_an_answer_with_no_assistant(d, fq, seeds, vc)
        d.ask("todoact", do="tab", tab="overview")
        d.wait(lambda: not state(d)["paneShown"], 15, "the Context tab to be left")
        assert state(d).get("held") == [WORDS], "leaving the tab did not hold the words: %s" % state(d).get("held")
        d.close()
        d2 = A.Drive(d.app, fx, fx.base / "app-restart-context.log")
        A.native_ready(d2)
        A.wait_helper(d2, "work")
        d2.ask("todoact", do="tab", tab="questions")
        d2.wait(lambda: state(d2)["paneShown"], 30, "the Context tab after the restart")
        st = state(d2)
        assert st.get("held") == [WORDS], "the held words did not survive the quit: %s" % st.get("held")
        assert st.get("earlier") == [WORDS], "the words read back are not said to be kept from an earlier run: %s" % st.get("earlier")
        assert st["copied"] == [] and st["handedOver"] == [], "the restart sent or copied the words"
        d2.ask("contextact", do="dismissheld", text=WORDS)
        assert state(d2)["held"] == []
    finally:
        if d2 is not None:
            try:
                d2.ask("contextact", do="reset")        # the held words are the app's own setting: nothing is left for the next case or run
            finally:
                d2.close()
        else:
            clean(d)


def case_a_helper_that_stops_with_words_held_says_nothing_was_sent(d, fx, base):
    """With no assistant switched on, a helper that is gone while the queue is open closes it, holds the closing words and says so in a toast, so a person who
    looks away is not left thinking the work was handed over."""
    fq, seeds, vc = modules()
    try:
        _took_an_answer_with_no_assistant(d, fq, seeds, vc)
        d.ask("contextfeed", helperGone=True)
        st = state(d)
        assert st.get("held") == [WORDS], "the words are not held: %s" % st.get("held")
        assert "Nothing was sent" in (st.get("toast") or ""), "no toast said nothing was sent: %r" % st.get("toast")
    finally:
        d.ask("contextfeed", noAssistant=False)
        clean(d)


def unlisted_walls(fq, seeds, *paths):
    """Wall findings of the last Nurture run that the quick check does not list, and a small fix after them."""
    qs = [fq.question(seeds.item("wall", "", p, "%(p)s: points into the Personal zone, a walled zone."), "Zones/Work") for p in paths]
    qs.append(fq.question(seeds.plain_item("fix-failed", "Zones/Work/Acme Review/One.md"), "Zones/Work"))
    fq.settle({"Zones/Work": qs})
    return qs


PLACE_LOOK = {"verb": "walls-look", "place": "Zones/Work"}


def case_a_wall_finding_leaves_the_queue_only_when_a_check_says_it_is_gone(d, fx, base):
    """#900. A wall finding the quick check does not list is checked again before anything is asked of it. It leaves only on a reply that worked and names its key as
    gone. A reply that failed, one that names nothing, one of the wrong shape and one that still finds it each leave it up, with one line, Check again and Skip."""
    fq, seeds, vc = modules()
    deck, two = seeds.DECK, "Zones/Work/Acme Review/Two.md"
    a, b, fix = unlisted_walls(fq, seeds, deck, two)
    doc = one_place_of(fq, vc, [a, b, fix])
    words = [deck, two, "Sales deck", "Two.md", "Personal"]
    stays = [("failed", dict(ok=False, say="the wall check could not run on %s" % deck)), ("names nothing", dict(ok=True, findings=[], say="Nothing.")),
             ("the wrong shape", dict(ok=True, findings=[], gone={"key": a["key"]})), ("failed, with a list", dict(ok=False, gone=[a["key"], b["key"]])),
             ("another's key", dict(ok=True, findings=[], gone=[fix["key"], "0" * 16])),
             ("another's stands", dict(ok=True, findings=[], gone=[], standing=[fix["key"]])), ("failed, with one that stands", dict(ok=False, standing=[a["key"], b["key"]]))]
    try:
        A.native_ready(d)
        for name, said in stays:
            d.ask("contextact", do="reset")
            feed(d, doc)
            d.ask("bridge", clear=True)
            st = open_scope(d)
            sent = acts(d)
            assert sent == [PLACE_LOOK], "%s: the finding is not checked again once when it comes up: %s" % (name, sent)
            assert visible_ids(st) == ["skip"] and "checking" in st["sentence"], "asked before the check answered: %s, %r" % (visible_ids(st), st["sentence"])
            reply(d, PLACE_LOOK, **said)
            st = state(d)
            first = st["question"]
            assert first in (a["gk"], b["gk"]) and {a["gk"], b["gk"]} <= set(st["left"]), "%s: a wall finding left the queue: %s" % (name, st["left"])
            assert visible_ids(st) == ["check-again", "skip"], "%s: offers %s" % (name, visible_ids(st))
            line = st["said"].get(first, "")
            assert "could not check" in line, "%s: says %r" % (name, line)
            shown = line + st["sentence"] + json.dumps([[r["label"], r["does"]] for r in st["rows"] if r["visible"]])
            assert not [w for w in words if w in shown], "%s: the card names a file or a zone: %s" % (name, shown)
            press(d, "check-again")
            assert acts(d) == [PLACE_LOOK], "%s: Check again did not check" % name
            press(d, "skip")
            st = state(d)
            assert st["tally"]["skipped"] == 1 and not st["tally"]["done"] and not st["tally"].get("cleared"), "%s: Skip marked it as solved: %s" % (name, st["tally"])
            d.ask("contextact", do="close")
            assert {a["gk"], b["gk"]} <= set(open_scope(d)["left"]), "%s: a skipped wall finding is not asked the next time" % name
        # one is gone, one is found: the first leaves with a line that says so, the second is named
        d.ask("contextact", do="reset")
        feed(d, doc)
        open_scope(d)
        acts(d)
        reply(d, PLACE_LOOK, ok=True, gone=[a["key"], b["key"]], findings=[{"key": b["key"], "path": two, "id": "f1", "rule": "wording", "sentence": "Two points into Personal."}])
        st = state(d)
        assert a["gk"] not in st["left"] and st["question"] == b["gk"], "the gone finding stays, or the found one left: %s" % st["left"]
        assert st["tally"].get("cleared") == 1 and "no longer finds one finding" in st["last"]["text"], "nothing says it left: %s" % st["last"]
        assert visible_ids(st) == ["show-both", "take-out"] and st["sentence"] == "Two points into Personal.", visible_ids(st)
        # the next opening checks again: what one check said is not kept
        d.ask("contextact", do="close")
        acts(d)
        assert a["gk"] in open_scope(d)["left"] and acts(d) == [PLACE_LOOK], "a finding that left is not checked the next time"
        # a new kept check result asks again in the open queue, too
        reply(d, PLACE_LOOK, ok=True, findings=[], gone=[a["key"], b["key"]])
        assert state(d)["left"] == [fix["gk"]], state(d)["left"]
        d.ask("contextact", do="kept", text="one")
        d.ask("contextact", do="kept", text="two")
        assert {a["gk"], b["gk"]} <= set(state(d)["left"]) and not state(d)["tally"].get("cleared"), "a new check result did not bring the findings back to be checked"
    finally:
        clean(d)


def case_a_wall_finding_the_check_still_finds_and_cannot_show_offers_the_places_hand_over(d, fx, base):
    """The whole check still finds a finding that the look cannot name: the card says so, names no file, and hands the place's wall findings to the assistant when asked. It
    stays until then, and a later reply that does not say it stands (an older helper's) takes the offer away."""
    fq, seeds, vc = modules()
    deck, two = seeds.DECK, "Zones/Work/Acme Review/Two.md"
    a, b, fix = unlisted_walls(fq, seeds, deck, two)
    by = {q["gk"]: q for q in (a, b)}
    stands = dict(ok=True, findings=[], gone=[], standing=[a["key"], b["key"]])
    try:
        A.native_ready(d)
        d.ask("contextact", do="reset")
        feed(d, one_place_of(fq, vc, [a, b, fix]))
        open_scope(d)
        acts(d)
        reply(d, PLACE_LOOK, **stands)
        st = state(d)
        first = st["question"]
        assert {a["gk"], b["gk"]} <= set(st["left"]), "a finding that stands left the queue: %s" % st["left"]
        assert visible_ids(st) == ["take-out", "check-again", "skip"], "offers %s" % visible_ids(st)
        line = st["said"].get(first, "")
        assert "still finds this one" in line and "could not check" not in line, "says %r" % line
        shots(d, "wall-still-found")
        shown = line + st["sentence"] + json.dumps([[r["label"], r["does"]] for r in st["rows"] if r["visible"]])
        assert not [w for w in (deck, two, "Sales deck", "Two.md", "Personal") if w in shown], "the card names a file or a zone: %s" % shown
        press(d, "check-again")
        assert acts(d) == [PLACE_LOOK] and "take-out" not in visible_ids(state(d)), "the offer stands while the check runs again"
        reply(d, PLACE_LOOK, ok=True, findings=[], gone=[])
        st = state(d)
        assert visible_ids(st) == ["check-again", "skip"] and "could not check" in st["said"][st["question"]], "a reply with no such list reads otherwise than before: %s" % visible_ids(st)
        press(d, "check-again")
        acts(d)
        reply(d, PLACE_LOOK, **stands)
        press(d, "take-out")
        st = state(d)
        want = [x["phrase"] for x in by[first]["answers"] if x["id"] == "take-out"][0]
        assert st["handedOver"] == [want] and not acts(d), "Take it out handed over %s" % st["handedOver"]
        assert first not in st["left"] and st["tally"]["handed"] == 1 and not st["tally"].get("cleared") and not st["tally"]["done"], "it is not counted as handed over: %s" % st["tally"]
    finally:
        clean(d)


def has_keyboard(d):
    """The queue has the keyboard and no field does, as a person has it before pressing a number: SwiftUI hands it over a few turns of the app's loop after the queue is drawn,
    and a queue closed and opened again faster than that may pass it through the free line first (K1)."""
    d.wait(lambda: [1 for s in [state(d)] if s["paneFocus"] and not s["typing"]], 10, "the queue to have the keyboard")


def keyboard_in(d, where):
    tries = []
    d.wait(lambda: tries.append(d.ask("contextact", do="focus", text=where)) or tries[-1].get("picker" if where == "picker" else "typing"), 10, "the keyboard to be in %s" % where)


def settled(d):
    """The keyboard's place once it has been the same for a third of a second: (the queue has it, a field has it)."""
    seen = []
    for _ in range(40):
        s = state(d)
        seen.append((bool(s["paneFocus"]), bool(s["typing"])))
        if len(seen) > 6 and len(set(seen[-7:])) == 1:
            break
        time.sleep(0.05)
    return seen[-1]


def case_the_queue_has_the_keyboard_on_each_question_and_words_being_typed_keep_it(d, fx, base):
    """K1. A queue that opens, opens again, goes on to the next question or whose window becomes the key window has the keyboard. Words being typed for a question that is
    still up, and the day picker, keep it. No key is posted and the window is not brought to the front."""
    fq, seeds, vc = modules()
    qs = [fq.question(seeds.plain_item("fix-failed", "Zones/Work/Acme Review/P%d.md" % i), "Zones/Work") for i in range(4)]
    wiki = fq.wiki_question(seeds.wiki_q())
    fq.settle({"Zones/Work": qs})
    fq.settle({"Zones/Work": [wiki]})
    def later(d):
        press(d, "later")
        reply(d, acts(d)[-1], ok=True, say="Put off.")
    faults = []
    def want(what, queue):
        got = settled(d)
        if got != ((True, False) if queue else (got[0], True)):
            faults.append("%s: the queue has it %s, a field has it %s" % (what, got[0], got[1]))
    try:
        A.native_ready(d)
        feed(d, one_place_of(fq, vc, qs))
        d.ask("todoact", do="tab", tab="questions")
        d.wait(lambda: state(d)["paneShown"], 15, "the queue on the Context tab")
        first = open_scope(d)["question"]
        want("opened", True)
        keyboard_in(d, "free")
        d.ask("contextact", do="close")
        open_scope(d)
        want("closed with the keyboard in the free line, and opened again", True)
        acts(d)
        later(d)
        want("the next question, with the keyboard on the queue", True)
        later(d)
        want("the question after that", True)
        assert state(d)["question"] not in (None, first), "the queue did not go on"
        d.ask("contextact", do="reset")
        feed(d, one_place_of(fq, vc, qs))
        open_scope(d)
        acts(d)
        keyboard_in(d, "free")
        later(d)
        want("the next question, with the keyboard in the free line of the one answered", True)
        d.ask("contextact", do="nokeyboard")
        d.ask("contextact", do="windowkey")
        want("the window became key with the keyboard nowhere", True)
        keyboard_in(d, "free")
        d.ask("contextact", do="free", text="Greta")
        d.ask("contextact", do="windowkey")
        want("the window became key while words are typed", False)
        feed(d, one_place_of(fq, vc, qs))
        want("a document came while words are typed", False)
        # a question that runs in the background comes back refused while words are typed for the next one: no digit typed then may pick an answer
        d.ask("contextact", do="reset")
        feed(d, one_place_of(fq, vc, qs))
        was = open_scope(d)["question"]
        acts(d)
        press(d, "fix-now")
        sent = acts(d)
        assert sent and state(d)["question"] != was, "the seed's question does not run in the background"
        keyboard_in(d, "free")
        d.ask("contextact", do="free", text="Greta 1")
        reply(d, sent[-1], ok=False, say="It did not run.")
        assert state(d)["question"] == was, "the refused question did not come back first"
        # at once, and once all has settled: the queue does not act on a number or Return, and then does not have the keyboard either
        for when in ("at once", "a moment later"):
            for k in ("1", "2", "return"):
                got = d.ask("contextact", do="key", text=k)
                if not got.get("error") or acts(d) or state(d)["question"] != was:
                    faults.append("%s, %s answered a question that came back while words were typed" % (when, k))
            if when == "at once" and settled(d)[0]:
                faults.append("a question that came back took the keyboard from words being typed")
        # with the keyboard put on the queue all the same, by whatever way: the lock is the queue's own, not the focus
        assert state(d).get("heldBack") is not False, "the queue does not hold back when a question comes back"
        for k in ("1", "2", "return"):
            d.ask("contextact", do="focus", text="pane")
            got = d.ask("contextact", do="key", text=k)
            if not got.get("error") or acts(d) or state(d)["handedOver"] or state(d)["question"] != was:
                faults.append("with the keyboard on the queue, %s answered a question that came back" % k)
        if not state(d).get("heldBack"):
            faults.append("nothing says that the keys wait")
        # the window left and come back to is no choice of the question: the keys still wait
        d.ask("contextact", do="nokeyboard")
        d.ask("contextact", do="windowkey")
        settled(d)
        for k in ("1", "2", "return"):
            got = d.ask("contextact", do="key", text=k)
            if not got.get("error") or acts(d) or state(d)["handedOver"] or state(d)["question"] != was:
                faults.append("after the window came back, %s answered a question that came back while words were typed" % k)
        if not state(d).get("heldBack"):
            faults.append("the window coming back ends the wait of the keys")
        # a click on the queue gives the keys back
        d.ask("contextact", do="chosen")
        want("the queue clicked after a question came back", True)
        assert not state(d).get("heldBack"), "the keys still wait after a click"
        got = d.ask("contextact", do="key", text="2")
        if got.get("error"):
            faults.append("2 does nothing after a click on the queue: %s" % got)
        d.ask("contextact", do="reset")
        feed(d, one_place(fq, vc, wiki))
        open_scope(d)
        d.ask("contextact", do="field", text="Greta Hale")
        has_keyboard(d)
        keyboard_in(d, "picker")
        d.ask("contextact", do="windowkey")
        time.sleep(0.4)
        if not d.ask("rowact", do="taps")["picker"]:
            faults.append("the window became key: the day picker lost the keyboard")
        assert not faults, "; ".join(faults)
    finally:
        clean(d)


def numbers_shown(st):
    return [r["n"] for r in st["rows"] if r["visible"]]


def case_the_numbers_shown_run_from_one_and_the_key_picks_the_answer_with_that_number(d, fx, base):
    """#900. With choices hidden, the numbers on screen run 1, 2, 3 all the same, and each number's key presses the answer that shows it: a wall finding before its
    look, after it and with both texts read, and a question whose own field is hidden until it is asked for, then shown."""
    fq, seeds, vc = modules()
    wall = fq.question(seeds.wall(), "Zones/Work")
    fq.settle({"Zones/Work": [wall]})
    verdict = [q for qs in seeds.queues(fq).values() for q in qs if q.get("field") and q["field"]["hidden"]][0]
    runs = lambda st: numbers_shown(st) == list(range(1, len(numbers_shown(st)) + 1))
    try:
        A.native_ready(d)
        feed(d, one_place(fq, vc, wall))
        d.ask("todoact", do="tab", tab="questions")
        d.wait(lambda: state(d)["paneShown"], 15, "the queue on the Context tab")
        st = open_scope(d)
        look = [a for a in acts(d) if a.get("verb") == "walls-look"][0]
        assert [r["id"] for r in st["rows"] if not r["visible"]], "the seed hides no choice"
        assert runs(st), "with choices hidden the numbers are %s" % numbers_shown(st)
        reply(d, look, ok=True, findings=[{"key": wall["key"], "path": seeds.DECK, "id": "f1", "rule": "wording"}])
        st = state(d)
        assert runs(st), "after the look the numbers are %s" % numbers_shown(st)
        first = [r for r in st["rows"] if r["n"] == 1][0]
        assert first["id"] == "show-both", first
        has_keyboard(d)
        d.ask("contextact", do="key", text="1")
        sent = acts(d)
        assert [a.get("id") for a in sent] == ["f1"], "1 did not press the choice that shows 1: %s" % sent
        # a field hidden until it is asked for: the free line after it does not skip a number, and the field takes one when it is shown
        d.ask("contextact", do="reset")
        feed(d, one_place(fq, vc, verdict))
        st = open_scope(d)
        assert [r for r in st["rows"] if r["kind"] == "field" and not r["visible"]], "the seed's field is not hidden"
        assert runs(st), "with the field hidden the numbers are %s" % numbers_shown(st)
        press(d, "answer-myself")
        st = state(d)
        assert [r for r in st["rows"] if r["kind"] == "field" and r["visible"]] and runs(st), "with the field shown the numbers are %s" % numbers_shown(st)
        # every number, pressed by its key, does what the choice that shows it does
        plain = fq.question(seeds.plain_item("note-long"), "Zones/Work", seeds.PLAN_MOVES)
        fq.settle({"Zones/Work": [plain]})
        sends = markup_of(fq, plain)[0]
        for at in range(1, 10):
            d.ask("contextact", do="reset")
            feed(d, one_place(fq, vc, plain))
            st = open_scope(d)
            assert runs(st), numbers_shown(st)
            acts(d)
            row = [r for r in st["rows"] if r["n"] == at and r["kind"] == "answer"]
            has_keyboard(d)
            got = d.ask("contextact", do="key", text=str(at))
            if not row:
                assert got.get("error") and not acts(d), "%d pressed a choice that shows another number" % at
            elif sends[row[0]["id"]].get("req"):
                assert acts(d) == [sends[row[0]["id"]]["req"]], "%d did not press %s" % (at, row[0]["id"])
    finally:
        clean(d)


def group_doc(fq, seeds, vc, n, wall_too=False):
    by = seeds.group_queue(fq, n, wall_too)
    return by["Zones/Work"], vc.normalise(fq.document(by, {"Zones/Work": "Work"}, {"Zones/Work": "Work"}, TODAY), TODAY)


def shots(d, name, first=None, height=800):
    """With GARRICK_CONTEXT_SHOTS naming a folder, what the window shows at its least width and at 1280, light and dark: the design gate's pictures."""
    out = os.environ.get("GARRICK_CONTEXT_SHOTS")
    if not out:
        return
    Path(out).mkdir(parents=True, exist_ok=True)
    d.ask("todoact", do="tab", tab="questions")
    for width in (A.WIDTH_LEAST, 1280):
        for dark in (False, True):
            d.ask("size", width=width, height=height, dark=dark)
            time.sleep(1)
            if first:
                first()
                time.sleep(0.3)
            assert d.ask("snapshot", path=str(Path(out) / ("%s-%d-%s.png" % (name, width, "dark" if dark else "light")))).get("ok"), "no snapshot of the window"


def case_many_findings_of_one_kind_are_one_card_after_the_walls_and_open_one_by_one(d, fx, base):
    """#900. Twelve findings of one kind are one card with the count, after both findings about a wall; its list opens each as its own question with a way back; one
    answered there leaves the count; under five they are asked one by one."""
    fq, seeds, vc = modules()
    qs, doc = group_doc(fq, seeds, vc, 6, wall_too=True)
    walls = [q["gk"] for q in qs if q["id"] == "wall"]
    many = [q["gk"] for q in qs if q.get("check") == "links"]
    try:
        A.native_ready(d)
        feed(d, doc)
        place = state(d)["scopes"][0]
        assert (place["n"], place.get("cards")) == (10, 5), place
        shots(d, "places")
        st = open_scope(d)
        assert st["question"] in walls and st["kind"] == "wall", "a wall finding is not first: %s" % st["kind"]
        for _ in range(2):           # past the walls: a look that failed leaves Skip
            st = state(d)
            if st["kind"] != "wall":
                break
            for look in acts(d):
                reply(d, look, ok=False, say="no")
            shots(d, "wall-not-checked-" + ("listed" if [q for q in qs if q["gk"] == st["question"]][0].get("wallfile") else "unlisted"))
            press(d, "skip")
        st = state(d)
        while st["kind"] not in ("group", None):      # the long note comes before the checks
            assert st["kind"] == "note-long", st["kind"]
            press(d, "later")
            reply(d, acts(d)[-1], ok=True, say="Put off.")
            st = state(d)
        assert st["kind"] == "group" and st["sentence"].startswith("6 notes in Work do not say"), st["sentence"]
        assert sorted(st["group"]["members"]) == sorted(many), "the group holds others: %s" % st["group"]
        assert visible_ids(st) == ["group-ask", "group-list", "group-later"] and [r["n"] for r in st["rows"]] == [1, 2, 3], st["rows"]
        assert st["progress"] == [4, 5], st["progress"]
        press(d, "group-list")
        assert state(d)["group"]["open"] and not acts(d), "opening the list sent something"
        shots(d, "group")
        third = st["group"]["members"][2]
        d.ask("contextact", do="pick", text=third)
        st = state(d)
        assert st["question"] == third and "fix-now" in visible_ids(st), "a row does not open its own question: %s" % st["question"]
        d.ask("contextact", do="unpick")
        assert state(d)["kind"] == "group", "no way back to the list"
        d.ask("contextact", do="pick", text=third)
        acts(d)
        press(d, "later")
        sent = acts(d)
        assert len(sent) == 1 and sent[0]["verb"] == "finding" and sent[0]["answer"].startswith("later-"), sent
        reply(d, sent[0], ok=True, say="Put off.")
        st = state(d)
        assert st["kind"] == "group" and st["sentence"].startswith("5 notes") and third not in st["group"]["members"], st["sentence"]
        d.ask("contextact", do="pick", text=st["group"]["members"][0])
        press(d, "later")
        reply(d, acts(d)[-1], ok=True, say="Put off.")
        st = state(d)
        assert st["kind"] == "other" and len([g for g in st["left"] if g in many]) == 4, "four left are still a group: %s" % st["kind"]
        for n in (12, 20) if os.environ.get("GARRICK_CONTEXT_SHOTS") else ():           # a list that just fits, and one that goes on
            d.ask("contextact", do="reset")
            feed(d, group_doc(fq, seeds, vc, n)[1])
            to_the_group(d)
            press(d, "group-list")
            shots(d, "group-list-%d" % n)
        # a wall found while a group is up comes before it
        d.ask("contextact", do="reset")
        feed(d, group_doc(fq, seeds, vc, 6)[1])
        d.ask("contextact", do="open", scope="Zones/Work")
        feed(d, doc)
        assert state(d)["kind"] == "wall", "a wall found later waits behind the rest"
    finally:
        clean(d)


def to_the_group(d):
    """The queue open at its group: the long note before it skipped by its own Not now."""
    open_scope(d)
    while state(d)["kind"] == "note-long":
        press(d, "later")
        reply(d, acts(d)[-1], ok=True, say="Put off.")
    assert state(d)["kind"] == "group", state(d)["kind"]
    d.ask("bridge", clear=True)
    return state(d)


def case_a_groups_hand_over_names_files_only_and_says_how_many_it_takes(d, fx, base):
    """#900. The group goes to one session as one request with the file names, through the way one finding goes; nothing is sent to the action script. When not all
    fit, the choice says how many go, only those leave, and the rest stay as a group."""
    fq, seeds, vc = modules()
    qs, doc = group_doc(fq, seeds, vc, 7)
    try:
        A.native_ready(d)
        feed(d, doc)
        st = to_the_group(d)
        press(d, "group-ask")
        st = state(d)
        assert not acts(d), "the hand-over changed a file itself"
        assert len(st["handedOver"]) == 1, "not one session: %s" % st["handedOver"]
        phrase = st["handedOver"][0]
        assert phrase.count("\u201c") == 7 and "Note 007.md" in phrase and "before anything is committed" in phrase, phrase
        assert "no `parent:`" not in phrase, "the check's own text is in the request"
        assert st["tally"]["handed"] == 7 and st["kind"] != "group", st["tally"]
        d.ask("contextact", do="reset")
        feed(d, group_doc(fq, seeds, vc, 187)[1])
        st = to_the_group(d)
        assert st["sentence"].startswith("187 "), st["sentence"]
        ask = [r for r in st["rows"] if r["id"] == "group-ask"][0]
        first = int(re.search(r"the first (\d+)", ask["label"]).group(1))
        assert 5 < first < 187 and "first %d of 187" % first in ask["does"] and "other %d stay" % (187 - first) in ask["does"], ask
        press(d, "group-ask")
        st = state(d)
        phrase = st["handedOver"][0]
        assert phrase.count("\u201c") == first and len(phrase) < 2000, "%d names in %d characters" % (phrase.count("\u201c"), len(phrase))
        assert st["kind"] == "group" and st["sentence"].startswith("%d " % (187 - first)), "the rest did not stay: %s" % st["sentence"]
        assert "%d of 187 handed" % first in st["last"]["text"], st["last"]
    finally:
        clean(d)


def case_not_now_on_a_group_puts_off_the_findings_that_are_there_and_no_later_one(d, fx, base):
    """#900. One press sends each finding's own Not now, one after the other, and only those. One that was not put off comes back; one found meanwhile is asked."""
    fq, seeds, vc = modules()
    qs, doc = group_doc(fq, seeds, vc, 6)
    want = [[a["req"] for a in q["answers"] if a["action"] == "later"][0] for q in qs if q.get("check") == "links"]
    try:
        A.native_ready(d)
        feed(d, doc)
        st = to_the_group(d)
        members = st["group"]["members"]
        put = st["tally"]["later"]
        press(d, "group-later")
        assert state(d)["kind"] != "group", "the card waits for the replies"
        sent = []
        for n in range(6):
            got = acts(d)
            assert len(got) == 1, "not one at a time: %s" % got
            sent += got
            if n == 2:
                feed(d, group_doc(fq, seeds, vc, 7)[1])           # a seventh is found while the six are put off
            reply(d, got[0], ok=n != 4, say="Put off." if n != 4 else "That did not work.")
        assert not acts(d), "more was sent than was there"
        assert sorted(json.dumps(r, sort_keys=True) for r in sent) == sorted(json.dumps(r, sort_keys=True) for r in want), "another finding was put off: %s" % sent
        assert all(re.fullmatch(r"later-[0-9a-f]{6}", r["answer"]) for r in sent), sent
        st = state(d)
        left = [g for g in st["left"] if g in members]
        assert len(left) == 1, "the one that was not put off did not come back: %s" % st["left"]
        assert len([g for g in st["left"] if g not in members]) >= 1 and st["tally"]["later"] == put + 5, st["tally"]
        assert left[0] in st["refused"], "nothing says why it came back"
    finally:
        clean(d)


def small_doc(fq, vc, rows, by=None):
    """The document with a closed line of `rows` (path, check, what it said), made by the module's own functions, and the questions of `by`."""
    items = [(p, {"kind": "judgment", "check": check, "path": p, "line": "%s: %s" % (p, said)}) for p, check, said in rows]
    keeps = fq.Keeps()
    for p, it in items:
        fq.small_add(keeps.small, fq.OTHER, dict(it, scope="Zones/Work"), None, None)
    body = fq.document(by or {}, {"Zones/Work": "Work"}, {"Zones/Work": "Work"}, TODAY)
    body.update(small=fq.small_document(keeps.small), state="whole", lines=["Last nurture Thu 03 Dec"])
    return vc.normalise(body, TODAY)


SMALL_ROWS = [("Zones/Work/Acme Review/One.md", "links", "no `parent:`, a link to its thread note or hub"),
              ("Zones/Work/Acme Review/Two.md", "links", "links [[acme]], a name both wikis hold, so Obsidian picks one; name the wiki"),
              ("Zones/Work/Acme Review/Plan.md", "names", "sounds like another one")]


SMALL_NOTE = "Garrick cannot tell which one it is."          # the reason of the first row


def case_what_garrick_could_not_tidy_is_one_closed_line_that_counts_nowhere(d, fx, base):
    """#970: with no question, the tab says Nothing needs you, with one closed line below; its rows are drawn when it is opened, each with its reason, and
    no count takes them. With questions, the count is theirs alone."""
    fq, seeds, vc = modules()
    try:
        A.native_ready(d)
        d.ask("todoact", do="tab", tab="questions")
        feed(d, small_doc(fq, vc, SMALL_ROWS))
        d.wait(lambda: state(d)["paneShown"], 15, "the Context tab")
        st = state(d)
        assert st["lower"].get("smallTitle") == "3 small things Garrick could not tidy", "the closed line is %r" % st["lower"].get("smallTitle")
        assert st["pane"].startswith("Nothing needs you."), st["pane"]
        assert not st["scopes"] and not st.get("countShown"), "a small thing is in the list or in a count: %s" % st["scopes"]
        items = d.ask("axtree")["items"]
        assert any("3 small things Garrick could not tidy" in (i["value"], i["label"]) for i in items), "the closed line is not drawn"
        assert not [i for i in items if i["ident"] == "ctx-small-note"], "the line is open before anyone opened it"
        shots(d, "context-small-closed")
        d.ask("contextact", do="loweropen", text="small")
        d.wait(lambda: len([i for i in d.ask("axtree")["items"] if i["ident"] == "ctx-small-note"]) == 3, 10, "the three reasons")
        shots(d, "context-small-open")
        said = {i["value"] or i["label"] for i in d.ask("axtree")["items"]}
        for r in st["lower"]["small"]:
            assert r["text"] in said and r["note"] in said, "a row is not drawn whole: %s" % r
        feed(d, small_doc(fq, vc, SMALL_ROWS + [("Zones/Work/Acme Review/Four.md",) + SMALL_ROWS[0][1:]]))       # two that say the same: the reason once, above them
        drawn = lambda: [i["value"] or i["label"] for i in d.ask("axtree")["items"]]
        d.wait(lambda: any(t.startswith("These 2: ") for t in drawn()), 10, "one reason for two rows")
        assert drawn().count(SMALL_NOTE) == 0, "the reason is said again beside its rows"
        by = seeds.queues(fq)["Zones/Work"][:2]
        feed(d, small_doc(fq, vc, SMALL_ROWS, {"Zones/Work": by}))
        st = state(d)
        assert [s["n"] for s in st["scopes"]] == [2], "the place counts %s" % st["scopes"]
        shots(d, "context-small-with-questions")
        feed(d, state_doc(vc, "whole"))
        assert not state(d)["lower"].get("smallTitle"), "a document with nothing left over still has the line"
    finally:
        clean(d)


def case_a_row_of_the_closed_line_sends_its_answer_and_keeps_what_a_refusal_said(d, fx, base):
    """#970: Leave it as it is sends the finding verb once; a refusal stays on the row in words, and an answer that was taken removes the row."""
    fq, seeds, vc = modules()
    try:
        A.native_ready(d)
        d.ask("todoact", do="tab", tab="questions")
        feed(d, small_doc(fq, vc, SMALL_ROWS))
        d.wait(lambda: state(d)["paneShown"], 15, "the Context tab")
        d.ask("contextact", do="loweropen", text="small")
        row = [r for r in state(d)["lower"]["small"] if "keep" in r["choices"]][0]
        acts(d)
        for _ in range(2):
            d.ask("contextact", do="small", key=row["key"], answer="keep")
        sent = acts(d)
        assert len(sent) == 1 and sent[0]["verb"] == "finding" and sent[0]["answer"].startswith("keep"), "two presses sent %s" % sent
        reply(d, sent[0], ok=False, say="raw", plain={"code": "unknown", "band": "Garrick could not write that down."})
        now = [r for r in state(d)["lower"]["small"] if r["key"] == row["key"]]
        assert now and now[0]["said"] == "Garrick could not write that down." and not now[0]["busy"], "after a refusal the row is %s" % now
        d.ask("contextact", do="small", key=row["key"], answer="keep")
        reply(d, acts(d)[0], ok=True, say="Left as it is.")
        st = state(d)["lower"]
        assert row["key"] not in [r["key"] for r in st["small"]] and st["smallTitle"].startswith("2 small things"), "the row stays: %s" % st["small"]
        d.ask("contextact", do="small", key=st["small"][0]["key"], answer="open")
        assert [a["verb"] for a in acts(d)] == ["note-open"], "Open sends something else"
        assert len(state(d)["lower"]["small"]) == 2, "opening a page took its row away"
    finally:
        clean(d)


def case_what_the_night_tidied_is_listed_with_undo_and_a_long_page_says_its_new_page_goes(d, fx, base):
    """#970: the three kinds the nightly step tidies are rows of Tidied for you, each with its plain line; the one for a long page says that Undo takes the
    new page away; Undo sends the finding verb once, with the commit. The rows are made by the module's own functions over a folder of their own."""
    import tempfile
    fq, seeds, vc = modules()
    folder = Path(tempfile.mkdtemp(prefix="night-", dir=str(fx.base)))
    try:
        done = []
        for i, (kind, path, more) in enumerate((("night-parent", "Zones/Work/Acme Review/Price list.md", {"count": 1, "to": "Pricing"}),
                                                ("night-name", "Zones/Work/Birch Entry/Birch Entry.md", {"count": 1, "to": "Knowledge"}),
                                                ("night-split", "Zones/Work/Acme Review/Acme Review.md", {"count": 1, "to": "Old offers"}))):
            page = folder / path
            page.parent.mkdir(parents=True, exist_ok=True)
            page.write_text("# A page\n\nWords.\n", encoding="utf-8")
            done.append(dict(more, kind=kind, path=path, commit="%040x" % (i + 1), repo="Zones/Work", after=fq.file_hash(folder, path), at="2026-12-03T05:20:00"))
        fq.tidy_write(folder, dict(fq.tidy_read(folder), done=done))
        rows = fq.tidied_document(folder)
        assert len(rows) == 3, "the module lists %d of the three" % len(rows)
        A.native_ready(d)
        d.ask("todoact", do="tab", tab="questions")
        doc = small_doc(fq, vc, SMALL_ROWS)
        doc["tidied"] = [vc._tidied(r) for r in rows]
        feed(d, doc)
        d.wait(lambda: state(d)["paneShown"], 15, "the Context tab")
        assert len(state(d)["lower"]["tidied"]) == 3, "the app keeps %s" % state(d)["lower"]["tidied"]
        d.ask("contextact", do="loweropen", text="tidied")
        d.wait(lambda: any(i["role"] == "AXButton" and i["label"] == "Undo" for i in d.ask("axtree")["items"]), 10, "Undo in the accessibility tree")
        said = " | ".join(str(i["value"] or i["label"]) for i in d.ask("axtree")["items"])
        for r in rows:
            assert r["text"] in said and r["note"] in said, "a row is not drawn whole: %s" % r
        assert "takes the new page away" in said, "the long page's row does not say what Undo does with the new page"
        shots(d, "context-tidied-at-night")
        acts(d)
        assert d.ask("axtree", press={"role": "AXButton", "label": "Undo"}).get("pressed") == 0
        sent = acts(d)
        assert len(sent) == 1 and (sent[0]["verb"], sent[0]["answer"], sent[0]["kind"], sent[0]["commit"]) == (
            "finding", "undo-bounded", "night-split", "%040x" % 3), "Undo sent %s" % sent
        d.ask("contextact", do="loweropen", text="tidied")
    finally:
        shutil.rmtree(str(folder), ignore_errors=True)
        clean(d)


# ---- questions that changed since the last check (#947) -----------------------------------------------------------

def changed_doc(vc, seeds, fq, changed):
    """A queue of every seed with the places that wait for the check, as the core's reader hands them on."""
    return vc.normalise(dict(whole_queue(fq, seeds, vc), state="whole", changed=changed), TODAY)


TWO_PLACES = [{"scope": "Zones/Work", "name": "Work", "count": 2}, {"scope": "Wikis/Knowledge", "name": "Knowledge", "count": 1}]


def _changed_lines(d, want):
    """The lines and their buttons as an assistive client finds them drawn: `want` is {scope: sentence}."""
    items = [i for i in d.ask("axtree")["items"] if i["w"] > 0 and i["h"] > 0]
    said = {i["ident"][len("ctx-changed-"):]: i["value"] or i["label"] for i in items if i["ident"].startswith("ctx-changed-") and i["role"] == "AXStaticText"}
    assert said == want, "on screen the changed lines are %s, not %s" % (said, want)
    buttons = [i for i in items if i["ident"].startswith("ctx-check-now-")]
    assert sorted(i["ident"][len("ctx-check-now-"):] for i in buttons) == sorted(want) and all(i["label"] == "Check these now" for i in buttons), \
        "the buttons are %s" % [(i["ident"], i["label"]) for i in buttons]


def _on_changed(d, changed):
    fq, seeds, vc = modules()
    A.native_ready(d)
    feed(d, changed_doc(vc, seeds, fq, changed))
    d.ask("todoact", do="tab", tab="questions")
    d.wait(lambda: state(d)["paneShown"], 15, "the queue on the Context tab")


def case_with_no_changed_question_the_context_tab_has_no_line(d, fx, base):
    """#947: no changed question, no line and no button."""
    try:
        _on_changed(d, [])
        shots(d, "context-changed-none")
        _changed_lines(d, {})
    finally:
        clean(d)


def case_each_place_says_its_own_number_of_changed_questions(d, fx, base):
    """#947: each zone and Knowledge have their own line and number, never added together; inside a place only its own line stands."""
    try:
        _on_changed(d, TWO_PLACES)
        shots(d, "context-changed-some")
        _changed_lines(d, {"Zones/Work": "Work \u00b7 2 questions changed since the last check.",
                           "Wikis/Knowledge": "Knowledge \u00b7 1 question changed since the last check."})
        open_scope(d, "Zones/Work")
        _changed_lines(d, {"Zones/Work": "2 questions changed since the last check."})
    finally:
        clean(d)


def case_check_these_now_says_it_is_checking_and_a_run_that_does_not_finish_keeps_the_line(d, fx, base):
    """#947: while the check runs the line says so and the button is off; a run that did not finish keeps the line and says so."""
    try:
        _on_changed(d, TWO_PLACES[:1])
        assert d.ask("axtree", press={"role": "AXButton", "label": "Check these now"}).get("pressed") == 0, "Check these now cannot be pressed"
        d.wait(lambda: {"duties": "check"} in state(d).get("sent", []), 10, "the request")
        assert state(d)["sent"].count({"duties": "check"}) == 1, "the check is asked for more than once: %s" % state(d)["sent"]
        d.ask("contextact", do="checkAnswer", finished=False)
        shots(d, "context-changed-failed")
        _changed_lines(d, {"Zones/Work": "Work \u00b7 2 questions changed since the last check. The check did not finish."})
        d.ask("contextact", do="checkNow")
        shots(d, "context-changed-checking")
        _changed_lines(d, {"Zones/Work": "Work \u00b7 2 questions changed since the last check. Checking now\u2026"})
    finally:
        time.sleep(3)                      # the check the presses asked the helper for ends before the case does
        clean(d)


def case_check_these_now_runs_the_check_alone_and_its_end_clears_the_checking_words(d, fx, base):
    """#947: the press asks the running helper for the check duty alone, and its answer ends the checking words."""
    try:
        _on_changed(d, TWO_PLACES[:1])
        before = d.ask("live")
        d.ask("contextact", do="checkNow", real=True)
        d.wait(lambda: state(d)["lower"]["checkState"] != "running", 90, "the check's answer")
        assert state(d)["lower"]["checkState"] == "", "the check did not finish: %s" % state(d)["lower"]
        after = d.ask("live")
        assert after.get("dutiesRan") == ["check"], "the duties that ran are %s (before: %s)" % (after.get("dutiesRan"), before.get("dutiesRan"))
    finally:
        clean(d)


# ---- the draft copies to settle (#994) ------------------------------------------------------------------------------

DRAFTS = "Acme Review/Threads/Pallet prices/Notes"
DRAFT_TEXT = "---\nkind: note\n---\n\nThe pallet price is 40.\n\nDana sends the sheet on Friday.\n"
DRAFT_LONG = "---\nkind: note\n---\n\n" + "\n\n".join("Point %d. Birch & Co keeps the pallets of week %d in the north hall until they are paid for." % (n, n) for n in range(1, 61)) + "\n"


def loaded(name):
    """A module of extras/status, loaded once under a name of this file's own."""
    key = "garrick_case_" + name
    if key not in sys.modules:
        spec = importlib.util.spec_from_file_location(key, str(ROOT / "extras" / "status" / (name + ".py")))
        sys.modules[key] = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(sys.modules[key])
    return sys.modules[key]


class Drafts:
    """Notes with an open draft copy each, in the fixture's Work zone and saved to its history; `end()` puts the zone back as it was."""

    def __init__(self, fx):
        self.fx, self.zone, self.nc, self.pa = fx, fx.ws / "Zones" / "Work", loaded("note_copies"), loaded("page_action")
        self.folder = self.zone / DRAFTS
        assert not self.folder.exists() and not self.git("status", "--porcelain"), "the fixture's Work zone is not as the case needs it"
        self.head = self.git("rev-parse", "HEAD")

    def git(self, *args):
        import subprocess
        done = subprocess.run(["git", "-C", str(self.zone)] + list(args), env=self.fx.env, capture_output=True, text=True)
        assert done.returncode == 0, "git %s: %s" % (args, done.stderr)
        return done.stdout.strip()

    def save(self):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "A case's notes")

    def add(self, name, text, *changes):
        """A note and its draft, whose words are the note's with each (old, new) of `changes` made. Returns the draft's path from the zone."""
        self.folder.mkdir(parents=True, exist_ok=True)
        first = "%s/%s.md" % (DRAFTS, name)
        (self.zone / first).write_text(text, encoding="utf-8")
        words = self.nc.draft(self.nc.note(self.zone, first), "remote: Phone", "2026-12-04T10:00:00+01:00")
        for old, new in changes:
            assert old in words, old
            words = words.replace(old, new)
        (self.zone / ("%s/%s-v2.md" % (DRAFTS, name))).write_text(words, encoding="utf-8")
        self.save()
        return "%s/%s-v2.md" % (DRAFTS, name)

    def doc(self, vc, *files, queue=None):
        """The helper's document with these drafts listed, as live.py reads each."""
        body = dict(state_doc(vc, "whole", queue=queue), copies=[self.nc.row(self.zone, f) for f in files])
        return vc.normalise(body, TODAY)

    def look(self, request):
        return dict(self.pa.copy_look(self.fx.ws, request), ok=True)

    def end(self):
        self.git("reset", "-q", "--hard", self.head)
        shutil.rmtree(str(self.folder.parent), ignore_errors=True)
        assert not self.git("status", "--porcelain"), "the fixture's Work zone is not as it was"


def drafts(d):
    return state(d)["drafts"]


def compare(d, made, file):
    """Compare pressed on a row, and answered as page_action.py answers it on the fixture."""
    acts(d)
    got = d.ask("contextact", do="draft", key="Work/" + file)
    assert "error" not in got, got
    sent = acts(d)
    assert sent == [{"verb": "copy-look", "zone": "Work", "file": file}], "Compare sent %s" % sent
    reply(d, sent[0], **made.look(sent[0]))
    return drafts(d)


def day_said(iso):
    """A day as the app says it: with the year only when it is not this one."""
    day = datetime.date.fromisoformat(iso)
    return "%d %s" % (day.day, day.strftime("%b")) + ("" if day.year == datetime.date.today().year else " %d" % day.year)


def draw(d, words, what):
    d.wait(lambda: any(words in str(i["value"] or i["label"]) for i in d.ask("axtree")["items"]), 10, what)


def case_the_drafts_to_settle_are_listed(d, fx, base):
    """#994: none, one and three drafts. With none nothing is drawn; each row names the note, who made the draft and where, and what became of the original."""
    fq, seeds, vc = modules()
    made = Drafts(fx)
    try:
        A.native_ready(d)
        d.ask("todoact", do="tab", tab="questions")
        feed(d, made.doc(vc))
        d.wait(lambda: state(d)["paneShown"], 15, "the Context tab")
        assert drafts(d)["rows"] == [] and state(d)["pane"].startswith("Nothing needs you."), state(d)
        assert not [i for i in d.ask("axtree")["items"] if i["ident"].startswith("ctx-draft")], "a list with nothing in it is drawn"
        shots(d, "drafts-none")
        one = made.add("261204 - Pallet price", DRAFT_TEXT, ("is 40", "is 42"))
        feed(d, made.doc(vc, one))
        draw(d, "Drafts to settle", "the list")
        got = drafts(d)["rows"]
        assert [(r["original"], r["made"], r["state"]) for r in got] == [("261204 - Pallet price", "Made by Phone on %s \u00b7 Acme Review \u00b7 Pallet prices \u00b7 Work" % day_said("2026-12-04"), "same")], got
        old = made.doc(vc, one)
        for given, said in (("2025-11-30", "Made by Phone on 30 Nov 2025 \u00b7 "), ("", "Made by Phone \u00b7 "), ("soon", "Made by Phone \u00b7 "), (None, "Made by Phone \u00b7 ")):
            row = {k: v for k, v in dict(old["copies"][0], created=given).items() if v is not None}          # None: a helper that sends no day
            feed(d, dict(old, copies=[row]))
            assert [r["made"][:len(said)] for r in drafts(d)["rows"]] == [said], (given, drafts(d)["rows"])
        feed(d, old)
        assert state(d)["pane"].startswith("Nothing else needs you."), state(d)["pane"]
        assert any(i["role"] == "AXButton" and i["label"] == "Compare the draft of 261204 - Pallet price" for i in d.ask("axtree")["items"]), "the button does not say which draft"
        shots(d, "drafts-one")
        two, three = made.add("261204 - Hall plan", DRAFT_TEXT, ("Friday", "Monday")), made.add("261204 - Old offer", DRAFT_TEXT, ("is 40", "is 38"))
        (made.zone / DRAFTS / "261204 - Hall plan.md").write_text(DRAFT_TEXT + "\nSam agreed.\n", encoding="utf-8")
        (made.zone / DRAFTS / "261204 - Old offer.md").unlink()
        feed(d, made.doc(vc, one, two, three))
        draw(d, "The original changed after this draft was made.", "what became of an original")
        draw(d, "The original is no longer where it was.", "an original that is gone")
        assert [r["state"] for r in drafts(d)["rows"]] == ["same", "changed", "gone"], drafts(d)["rows"]
        shots(d, "drafts-three")
        feed(d, state_doc(vc, "whole"))          # a helper of before 0.109.0 names no draft
        assert drafts(d)["rows"] == [], drafts(d)
    finally:
        clean(d)
        made.end()


def case_compare_says_in_words_what_a_draft_takes_out_and_puts_in(d, fx, base):
    """#994: a one-word change and a change in a long note. Each row is read whole with its mark, the changed words first, and the lines left out are counted."""
    fq, seeds, vc = modules()
    made = Drafts(fx)
    try:
        small = made.add("261204 - Pallet price", DRAFT_TEXT, ("is 40", "is 42"))
        long = made.add("261204 - Hall rules", DRAFT_LONG, ("Point 30. Birch & Co keeps", "Point 30. Birch & Co no longer keeps"), ("Point 45. Birch & Co keeps the pallets of week 45 in the north hall until they are paid for.\n\n", ""))
        A.native_ready(d)
        d.ask("todoact", do="tab", tab="questions")
        feed(d, made.doc(vc, small, long))
        got = compare(d, made, small)
        assert got["choices"] == ["replace", "discard"] and got["summary"] == "The draft takes out 1 line of the original and puts in 1.", got
        assert got.get("undoLine") == "Either one can be undone.", got
        draw(d, "Either one can be undone.", "that both buttons can be undone, before a press")
        assert got["diff"] == ["Taken out: 40. The whole line: The pallet price is 40.", "Put in: 42. The whole line: The pallet price is 42.",
                               "Not changed: Dana sends the sheet on Friday."], got["diff"]
        for words in got["diff"]:
            draw(d, words, "the row %r in the accessibility tree" % words)
        shots(d, "settle-small")
        d.ask("contextact", do="draftclose")
        assert drafts(d)["open"] == "", drafts(d)
        got = compare(d, made, long)
        assert got["summary"] == "The draft takes out 2 lines of the original and puts in 1." and len(got["diff"]) < 20, got
        assert "Put in: no longer. The whole line: Point 30. Birch & Co no longer keeps the pallets of week 30 in the north hall until they are paid for." in got["diff"], got["diff"]
        assert [r for r in got["diff"] if r.endswith("lines not changed")], "the lines left out are not counted: %s" % got["diff"]
        shots(d, "settle-long")
    finally:
        clean(d)
        made.end()


def case_an_original_that_changed_is_replaced_only_on_a_second_press(d, fx, base):
    """#994: Replace on an original that is as it was sends one request with what the screen showed. On one that changed it asks, and sends nothing until the
    second press, which says so."""
    fq, seeds, vc = modules()
    made = Drafts(fx)
    try:
        file = made.add("261204 - Pallet price", DRAFT_TEXT, ("is 40", "is 42"))
        A.native_ready(d)
        d.ask("todoact", do="tab", tab="questions")
        feed(d, made.doc(vc, file))
        look = made.look({"zone": "Work", "file": file})["look"]
        compare(d, made, file)
        for _ in range(2):          # two presses, one request
            d.ask("contextact", do="draftpress", text="replace")
        sent = acts(d)
        assert sent == [{"verb": "copy-replace", "zone": "Work", "file": file, "seen": look["seen"], "original_seen": look["original_seen"]}], sent
        reply(d, sent[0], ok=False, say="The note or the draft is not the text you were shown. Nothing was changed. Look at the differences again.")
        got = drafts(d)
        assert got["choices"] == ["again"] and got["bad"] and "Nothing was changed" in got["said"], "after a refusal the screen offers %s" % got
        shots(d, "settle-refused")
        (made.zone / file).with_name("261204 - Pallet price.md").write_text(DRAFT_TEXT + "\nSam agreed on Tuesday.\n", encoding="utf-8")
        d.ask("contextact", do="draftpress", text="again")
        sent = acts(d)
        reply(d, sent[0], **made.look(sent[0]))
        look = made.look(sent[0])["look"]
        assert drafts(d)["state"] == "changed" and "Taken out: Sam agreed on Tuesday." in drafts(d)["diff"], drafts(d)
        draw(d, "The original changed after this draft was made.", "the warning")
        shots(d, "settle-changed")
        d.ask("contextact", do="draftpress", text="replace")
        assert acts(d) == [] and drafts(d)["choices"] == ["replace-all-the-same", "cancel"] and drafts(d).get("undoLine") == "", "one press on a changed original did %s" % drafts(d)
        shots(d, "settle-changed-question")
        d.ask("contextact", do="draftpress", text="cancel")
        assert acts(d) == [] and drafts(d)["choices"] == ["replace", "discard"], drafts(d)
        d.ask("contextact", do="draftpress", text="replace")
        d.ask("contextact", do="draftpress", text="replace-all-the-same")
        sent = acts(d)
        assert sent == [{"verb": "copy-replace", "zone": "Work", "file": file, "seen": look["seen"], "original_seen": look["original_seen"], "confirm": "changed"}], sent
        # The reply takes the row away. After Undo the list is asked for by name: a helper that saw neither change has nothing new to send by itself.
        undo = {"verb": "copy-undo", "zone": "Work", "commit": "0" * 40}
        reply(d, sent[0], ok=True, say="Replaced.", undo=undo)
        assert drafts(d)["rows"] == [] and drafts(d)["undo"], drafts(d)
        asked = state(d)["sent"].count({"reread": "context"})
        d.ask("contextact", do="draftundo")
        sent = acts(d)
        assert sent == [undo], sent
        reply(d, undo, ok=True, say="Undone.")
        assert state(d)["sent"].count({"reread": "context"}) == asked + 1, "after Undo the list is not asked for again: %s" % state(d)["sent"]
    finally:
        clean(d)
        made.end()


def case_a_draft_whose_original_is_gone_can_only_be_discarded(d, fx, base):
    """#994: nothing offers to replace it. And a page_action.py of before 0.109.0, which knows no draft, leaves a sentence and no button that settles one."""
    fq, seeds, vc = modules()
    made = Drafts(fx)
    try:
        file = made.add("261204 - Pallet price", DRAFT_TEXT, ("is 40", "is 42"))
        (made.zone / DRAFTS / "261204 - Pallet price.md").unlink()
        A.native_ready(d)
        d.ask("todoact", do="tab", tab="questions")
        feed(d, made.doc(vc, file))
        got = compare(d, made, file)
        assert (got["state"], got["choices"], got["summary"], got.get("undoLine")) == ("gone", ["discard"], "", "This can be undone."), got
        assert "error" in d.ask("contextact", do="draftpress", text="replace"), "Replace can be pressed with no original"
        draw(d, "so the copy can only be discarded", "the warning")
        labels = [i["label"] for i in d.ask("axtree")["items"] if i["role"] == "AXButton"]
        assert "Discard the copy" in labels and "Replace the original" not in labels, labels
        shots(d, "settle-gone")
        d.ask("contextact", do="draftclose")
        acts(d)
        d.ask("contextact", do="draft", key="Work/" + file)
        reply(d, acts(d)[0], ok=False, say="unknown action")
        got = drafts(d)
        assert got["choices"] == ["again"] and "Update Garrick" in got["said"], got
    finally:
        clean(d)
        made.end()


def case_a_long_change_scrolls_under_the_buttons_and_the_window_keeps_its_height(d, fx, base):
    """#994: a long change, and a long list of places, scroll in the room the window has; neither makes the window taller. The title and both buttons of the settle
    screen are in view at the top, the middle and the end of the lines, also in a low window with the warning and the second question open."""
    fq, seeds, vc = modules()
    made = Drafts(fx)
    points = [("Point %d. Birch & Co keeps" % n, "Point %d. Birch & Co no longer keeps" % n) for n in range(4, 58, 3)]

    def stays(width, height, buttons, what):
        d.ask("size", width=width, height=height, dark=False)
        time.sleep(1)
        got = d.ask("viewtree")["height"]
        assert got == height, "%s at %d: the window was %d high and is %d" % (what, width, height, got)
        for at in (0, 0.5, 1):
            lines = d.ask("contextact", do="scroll", at=at)
            assert lines.get("room", 0) > 0 and lines["bar"], "%s at %d by %d: the lines do not scroll: %s" % (what, width, height, lines)
            assert lines["height"] >= 84 and lines["top"] + lines["height"] <= height + 1, "%s at %d by %d: the lines have no room: %s" % (what, width, height, lines)
            time.sleep(0.3)
            ax = d.ask("axtree")["items"]
            whole = next(i for i in ax if i["role"] == "AXWindow" and any(k["ident"] == "ctx-draft-title" for k in ax))
            above = whole["y"] + whole["h"] - height                  # the title bar: from here the content is measured
            for ident in ("ctx-draft-title",) + buttons:
                e = [i for i in ax if i["ident"] == ident]
                assert e and e[0]["y"] >= above and e[0]["y"] - above + e[0]["h"] <= lines["top"], "%s at %d by %d, at %s of the lines: %s is not above them: %s, %s" % (what, width, height, at, ident, e, lines)
            order = [i["ident"] for i in ax if i["ident"] in ("ctx-draft-title",) + buttons or i["ident"].startswith("ctx-diff-")]
            assert order[:3] == ["ctx-draft-title"] + list(buttons) and order[3].startswith("ctx-diff-"), "the order it is read in: %s" % order[:5]
    try:
        file = made.add("261204 - Hall rules", DRAFT_LONG, *points)
        A.native_ready(d)
        d.ask("todoact", do="tab", tab="questions")
        feed(d, made.doc(vc, file))
        d.wait(lambda: state(d)["paneShown"], 15, "the Context tab")
        compare(d, made, file)
        for width in (A.WIDTH_LEAST, 1280):
            for height in (800, 420):
                stays(width, height, ("ctx-draft-replace", "ctx-draft-discard"), "a long change")
        for at, name in ((0, "settle-many"), (0.5, "settle-many-middle"), (1, "settle-many-end")):
            shots(d, name, lambda: d.ask("contextact", do="scroll", at=at))
        d.ask("contextact", do="draftclose")
        acts(d)
        (made.zone / DRAFTS / "261204 - Hall rules.md").write_text(DRAFT_LONG + "\nSam agreed on Tuesday.\n", encoding="utf-8")
        compare(d, made, file)
        d.ask("contextact", do="draftpress", text="replace")
        assert drafts(d)["asking"], drafts(d)
        for width in (A.WIDTH_LEAST, 1280):
            stays(width, 420, ("ctx-draft-replace-all-the-same", "ctx-draft-cancel"), "a long change with the second question")
        shots(d, "settle-many-question-low", lambda: d.ask("contextact", do="scroll", at=0), height=420)
        d.ask("contextact", do="draftclose")
        acts(d)
        places = {"Zones/Z%02d" % i: [fq.question(seeds.plain_item("note-long"), "Zones/Z%02d" % i, seeds.PLAN_MOVES)] for i in range(1, 31)}
        fq.settle(places)
        names = {s: "Acme " + s[-3:] for s in places}
        d.ask("size", width=1280, height=800, dark=False)
        feed(d, state_doc(vc, "whole", queue=fq.document(places, names, names, TODAY)))
        draw(d, "30 places need you.", "a long list of places")
        time.sleep(1)
        got = d.ask("viewtree")["height"]
        assert got == 800, "a long list of places made the window %d high" % got
        assert d.ask("contextact", do="scroll", at=1)["room"] > 0, "a long list of places does not scroll"
        shots(d, "places-many")
    finally:
        d.ask("size", width=1200, height=800, dark=False)
        clean(d)
        made.end()


def case_replace_discard_and_undo_each_make_one_commit(d, fx, base):
    """#994, end to end on the fixture: the helper lists the draft, and each button reaches page_action.py. Replace puts the draft's words in the original and
    takes the draft away; Undo brings both back; Discard leaves the original as it was. Each is one commit in the zone."""
    script = fx.ws / "System" / "status" / "page_action.py"
    original = script.read_text(encoding="utf-8")
    made = Drafts(fx)

    def pressed(label):
        # one button of each name is on the screen; the screen follows the reply, so it is looked for until it is there
        d.wait(lambda: d.ask("axtree", press={"role": "AXButton", "label": label}).get("pressed") == 0, 30, "the button %s" % label)

    def commits():
        return int(made.git("rev-list", "--count", "HEAD"))
    try:
        marker = "def page_route(ws: Path) -> bool:\n"       # the scratch app sits in no Applications folder: its bridge counts as the page's
        assert marker in original, "page_action.py has no page_route to stand in for"
        script.write_text(original.replace(marker, marker + "    return True\n", 1), encoding="utf-8")
        file = made.add("261204 - Pallet price", DRAFT_TEXT, ("is 40", "is 42"))
        draft = made.zone / file
        first = draft.with_name("261204 - Pallet price.md")
        before, words = commits(), draft.read_text(encoding="utf-8")
        A.native_ready(d)
        d.ask("contextfeed", frozen=False, forced=False)
        d.ask("todoact", do="tab", tab="questions")
        d.wait(lambda: [r["original"] for r in drafts(d)["rows"]] == [first.stem], 90, "the helper's list of drafts")
        pressed("Compare the draft of " + first.stem)
        pressed("Replace the original")
        d.wait(lambda: drafts(d)["undo"], 60, "the reply to Replace")
        assert not draft.exists() and "is 42" in first.read_text(encoding="utf-8") and "revised:" in first.read_text(encoding="utf-8"), first.read_text(encoding="utf-8")
        assert commits() == before + 1 and not made.git("status", "--porcelain"), "Replace is not one commit"
        shots(d, "settle-replaced")
        pressed("Undo")
        d.wait(lambda: draft.exists() and not drafts(d)["busy"], 60, "Undo")
        assert first.read_text(encoding="utf-8") == DRAFT_TEXT and draft.read_text(encoding="utf-8") == words and commits() == before + 2, "Undo did not put both back"
        d.wait(lambda: len(drafts(d)["rows"]) == 1, 60, "the draft in the list again")
        pressed("Compare the draft of " + first.stem)
        pressed("Discard the copy")
        d.wait(lambda: drafts(d)["undo"], 60, "the reply to Discard")
        assert drafts(d)["said"] == "Discarded the draft of %s. The original is as it was." % first.stem, drafts(d)["said"]
        assert not draft.exists() and first.read_text(encoding="utf-8") == DRAFT_TEXT and commits() == before + 3, "Discard did more or less than take the draft away"
        pressed("Undo")
        d.wait(lambda: draft.exists() and not drafts(d)["busy"], 60, "Undo of Discard")
        assert commits() == before + 4 and not made.git("status", "--porcelain"), "Undo is not one commit"
    finally:
        script.write_text(original, encoding="utf-8")
        clean(d)
        made.end()


case_replace_discard_and_undo_each_make_one_commit.live = True      # the presses reach page_action.py (--worklive)


CASES = [("the app draws the context queue place by place from the helper's document", case_the_app_draws_the_context_queue_place_by_place_from_the_helpers_document),
         ("every question lists its answers in the page's order with the recommended one", case_every_question_lists_its_answers_in_the_pages_order_with_the_recommended_one),
         ("each answer of each kind sends the request the page's button sends", case_each_answer_of_each_kind_sends_the_request_the_pages_button_sends),
         ("the wall's page-only answers wait for the page's gates and are refused without them", case_the_walls_page_only_answers_wait_for_the_pages_gates_and_are_refused_without_them),
         ("closing the queue works in the answers it took and only those", case_closing_the_queue_works_in_the_answers_it_took_and_only_those),
         ("a refused answer stays open and the one that stands in for it takes its place", case_a_refused_answer_stays_open_and_the_one_that_stands_in_for_it_takes_its_place),
         ("a bounded edit runs in the background one at a time and can be undone", case_a_bounded_edit_runs_in_the_background_one_at_a_time_and_can_be_undone),
         ("N1: the Context pane with none says why and offers one button", one_state("none")),
         ("N1: the Context pane with partial says why and offers one button", one_state("partial")),
         ("N1: the Context pane with partial with questions says why and offers one button", one_state("partial with questions")),
         ("N1: the Context pane with fault says why and offers one button", one_state("fault")),
         ("N1: the Context pane with empty says why and offers one button", one_state("empty")),
         ("N1: the Context pane with with questions says why and offers one button", one_state("with questions")),
         ("N1: the Context pane with looking says why and offers one button", one_state("looking")),
         ("N1: the Context pane with failed says why and offers one button", one_state("failed")),
         ("N1: the Context pane with not read says why and offers one button", one_state("not read")),
         ("N1: a Context pane that has not read the list offers to try again", case_a_pane_that_has_not_read_the_list_says_so_and_offers_to_try_again),
         ("N1: Look now sends one request with no field and Try again reads again", case_look_now_sends_one_request_with_no_field_and_try_again_reads_again),
         ("N1: after Look now the list appears without a restart", case_after_look_now_the_list_appears_without_a_restart),
         ("the helper is asked for the context document", case_the_helper_is_asked_for_the_context_document),
         ("answering the last question keeps the queue until it is closed and works in what it took", case_answering_the_last_question_keeps_the_queue_until_it_is_closed_and_works_in_what_it_took),
         ("closing while a wall question checks the file asks again when it opens again", case_closing_while_a_wall_question_checks_the_file_asks_again_when_it_opens_again),
         ("what a look taught is forgotten when the question leaves the document", case_what_a_look_taught_is_forgotten_when_the_question_leaves_the_document),
         ("the numbers of the answers are the page's and the keys pick by them", case_the_numbers_of_the_answers_are_the_pages_and_the_keys_pick_by_them),
         ("undo is pressed once, a refusal has a sentence and the day starts tomorrow", case_undo_is_pressed_once_a_refusal_has_a_sentence_and_the_day_starts_tomorrow),
         ("the places are listed zones first by name then the wikis", case_the_places_are_listed_zones_first_by_name_then_the_wikis),
         ("real keys reach the queue only when no field has the keyboard", case_real_keys_reach_the_queue_only_when_no_field_has_the_keyboard),
         ("a hidden queue and the day's picker take no keys", case_a_hidden_queue_and_the_days_picker_take_no_keys),
         ("with no assistant the words stay on the pane with a button and the clipboard is left alone", case_with_no_assistant_the_words_stay_on_the_pane_with_a_button_and_the_clipboard_is_left_alone),
         ("one unreadable document keeps an open queue and a second in a row closes it", case_one_unreadable_document_keeps_an_open_queue_and_a_second_in_a_row_closes_it),
         ("one unreadable document that no readable one follows closes the queue after the wait", case_one_unreadable_document_that_no_readable_one_follows_closes_the_queue_after_the_wait),
         ("a look at a wall file is forgotten when the kept check result changes", case_a_look_at_a_wall_file_is_forgotten_when_the_kept_check_result_changes),
         ("a queue that gives way on two unreadable documents with no assistant shows the held words", case_a_queue_that_gives_way_on_two_unreadable_documents_with_no_assistant_shows_the_held_words),
         ("a queue that gives way on the wait with no assistant shows the held words", case_a_queue_that_gives_way_on_the_wait_with_no_assistant_shows_the_held_words),
         ("a queue that gives way when the helper stops with no assistant shows the held words", case_a_queue_that_gives_way_when_the_helper_stops_with_no_assistant_shows_the_held_words),
         ("a helper that stops with words held says nothing was sent", case_a_helper_that_stops_with_words_held_says_nothing_was_sent),
         ("words held when the tab is left are kept through a quit and shown when the tab is opened again", case_words_held_when_the_tab_is_left_are_kept_through_a_quit_and_shown_when_the_tab_is_opened_again),
         ("C1: a wall finding leaves the queue only when a check says it is gone", case_a_wall_finding_leaves_the_queue_only_when_a_check_says_it_is_gone),
         ("L9: a wall finding the check still finds and cannot show offers the place's hand-over", case_a_wall_finding_the_check_still_finds_and_cannot_show_offers_the_places_hand_over),
         ("K1: the queue has the keyboard on each question and words being typed keep it", case_the_queue_has_the_keyboard_on_each_question_and_words_being_typed_keep_it),
         ("C2: the numbers shown run from one and the key picks the answer with that number", case_the_numbers_shown_run_from_one_and_the_key_picks_the_answer_with_that_number),
         ("C3: many findings of one kind are one card after the walls and open one by one", case_many_findings_of_one_kind_are_one_card_after_the_walls_and_open_one_by_one),
         ("C3: a group's hand-over names files only and says how many it takes", case_a_groups_hand_over_names_files_only_and_says_how_many_it_takes),
         ("C3: Not now on a group puts off the findings that are there and no later one", case_not_now_on_a_group_puts_off_the_findings_that_are_there_and_no_later_one),
         ("X2: what Garrick could not tidy is one closed line that counts nowhere", case_what_garrick_could_not_tidy_is_one_closed_line_that_counts_nowhere),
         ("X2: a row of the closed line sends its answer and keeps what a refusal said", case_a_row_of_the_closed_line_sends_its_answer_and_keeps_what_a_refusal_said),
         ("X2: what the night tidied is listed with Undo and a long page says its new page goes", case_what_the_night_tidied_is_listed_with_undo_and_a_long_page_says_its_new_page_goes),
         ("#947: no changed question, no line on the Context tab", case_with_no_changed_question_the_context_tab_has_no_line),
         ("#947: each place says its own number of changed questions", case_each_place_says_its_own_number_of_changed_questions),
         ("#947: Check these now says it is checking and a run that does not finish keeps the line", case_check_these_now_says_it_is_checking_and_a_run_that_does_not_finish_keeps_the_line),
         ("#947: Check these now runs the check alone and its end clears the checking words", case_check_these_now_runs_the_check_alone_and_its_end_clears_the_checking_words),
         ("#994: the drafts to settle are listed, none, one and three", case_the_drafts_to_settle_are_listed),
         ("#994: Compare says in words what a draft takes out and puts in", case_compare_says_in_words_what_a_draft_takes_out_and_puts_in),
         ("#994: an original that changed is replaced only on a second press", case_an_original_that_changed_is_replaced_only_on_a_second_press),
         ("#994: a draft whose original is gone can only be discarded", case_a_draft_whose_original_is_gone_can_only_be_discarded),
         ("#994: a long change scrolls under the buttons and the window keeps its height", case_a_long_change_scrolls_under_the_buttons_and_the_window_keeps_its_height),
         ("#994: Replace, Discard and Undo each make one commit", case_replace_discard_and_undo_each_make_one_commit)]
