"""App cases of the Context queue the app draws (0.92.0, C2): the questions, the answers in the page's order, the request each answer sends, the page-only answers
behind their gates, closing the queue, and the page's own queue hidden while the app draws it.

tools/app_check.py attaches them: `attach(names)` hands this file its helpers and adds the cases to CASES. Each case feeds the app a `context` document of its own
(as the helper would send it: built from the seeds of tests/context_seeds.py by the module's own `document()`, invented names only) and acts as a person does.
What each answer must send is read from the markup of the page's own queue (`question_html()`), the button's `data-fa`, so the case holds the app to what the page
sent at v0.91.2 and not to the document it was fed.
"""
import html
import importlib.util
import json
import re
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
            raw = walls * 2 + (len(doc_s["questions"]) - walls)
            assert s["minutes"] == max(5, -(-raw // 5) * 5), "%s says about %s minutes" % (s["name"], s["minutes"])
        d.ask("todoact", do="tab", tab="questions")
        d.wait(lambda: state(d)["paneShown"] and d.ask("todo")["selected"] == "questions", 15, "the queue on the Context tab")
        assert d.ask("todo")["webShown"], "the page's own Context card is not shown beside the queue"
        st = open_scope(d)
        first = [s for s in doc["scopes"] if s["scope"] == "Zones/Work"][0]["questions"][0]
        assert st["current"] == "Zones/Work" and st["question"] == first["gk"], "the first question is %r, not the document's %r" % (st["question"], first["gk"])
        assert st["sentence"] == first["sentence"], "the sentence is %r" % st["sentence"]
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
            assert visible_ids(st) == ["show-both"], "before the file is named, %s are drawn, not Show me both texts alone" % visible_ids(st)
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

def case_the_pages_own_queue_is_hidden_while_the_app_draws_it_and_is_the_pages_again_when_it_does_not(d, fx, base):
    """The page's Context tab shows no line for a place and no dialog while the app draws the queue; the rest of its Context card stays. With no readable document,
    or with the helper gone, or with the tab drawn by the page, the page's queue is back."""
    fq, seeds, vc = modules()
    doc = whole_queue(fq, seeds, vc)
    probe = ("(function(){var h=document.documentElement.classList.contains('appcontext');var n=document.getElementById('case-need');"
             "var c=document.getElementById('checks');return JSON.stringify({on:h,card:!!c,need:n?getComputedStyle(n).display:null,"
             "cardShown:c?getComputedStyle(c).display!=='none':null})})()")
    try:
        A.native_ready(d)
        # a line of the page's queue, as its card draws one for a place (the fixture may have no question of its own)
        d.js("(function(){var c=document.getElementById('checks');var b=c&&c.querySelector('.body');if(!b)return 0;var x=document.createElement('div');"
             "x.className='need';x.id='case-need';x.setAttribute('data-scope','Zones/Work');x.textContent='Work: 1 question';b.appendChild(x);return 1})()")
        assert json.loads(d.js(probe))["need"] not in (None, "none"), "the case's line of the page's queue is not shown before the app draws one: %s" % d.js(probe)
        assert not json.loads(d.js(probe))["on"], "the page hides its queue before the app draws one"
        feed(d, doc)
        d.wait(lambda: json.loads(d.js(probe))["on"], 20, "the page to hide its own queue")
        got = json.loads(d.js(probe))
        assert got["need"] == "none", "a line of the page's queue is shown beside the app's: %s" % got
        assert got["card"] and got["cardShown"] is not False, "the rest of the page's Context card went with its queue: %s" % got
        d.ask("contextfeed", doc={"api": 1, "today": TODAY, "readable": False, "scopes": [], "left": []})
        d.wait(lambda: not json.loads(d.js(probe))["on"], 20, "the page's own queue to come back")
        assert not state(d)["enabled"] and not state(d)["paneShown"], "the app draws a queue it could not read"
        feed(d, doc)
        d.wait(lambda: json.loads(d.js(probe))["on"], 20, "the page to hide its queue again")
        d.ask("contextfeed", off=True)
        d.wait(lambda: not json.loads(d.js(probe))["on"], 20, "the page's queue to come back with the helper gone")
        feed(d, doc)
        d.ask("contextfeed", forced=True, doc=doc)
        d.wait(lambda: not json.loads(d.js(probe))["on"], 20, "the page's queue to come back when the app does not draw it")
        assert json.loads(d.js(probe))["need"] != "none", "the page's line did not come back"
    finally:
        d.js("(function(){var x=document.getElementById('case-need');if(x)x.remove();return 0})()")
        clean(d)


def case_the_helper_is_asked_for_the_context_document(d, fx, base):
    """The app names `context` in the documents it draws, and the helper sends it: the live state lists it among the documents held."""
    try:
        A.native_ready(d)
        d.wait(lambda: "context" in d.ask("live")["documents"], 40, "the helper's context document")
        assert '"context"' in d.ask("live")["inputs"], "the app does not name context in what it draws: %s" % d.ask("live")["inputs"]
    finally:
        clean(d)


# ---- the fix round after the release review (0.92.0) --------------------------------------------------------------------

def empty_doc():
    """A readable document that names no place: nothing needs the user now."""
    return {"api": 1, "today": TODAY, "readable": True, "scopes": [], "left": []}


def case_a_page_queue_left_open_when_the_app_takes_over_is_closed_and_the_page_takes_clicks(d, fx, base):
    """The page's own queue is open (a modal dialog) when the helper's document arrives: it is closed and forgotten, so a button of the page outside it takes a click
    again. An open modal dialog makes the rest of the page inert even when it is hidden."""
    fq, seeds, vc = modules()
    doc = whole_queue(fq, seeds, vc)
    probe = ("(function(){var b=document.getElementById('case-btn');var r=document.elementFromPoint(12,12);"
             "var q=document.getElementById('queue');return JSON.stringify({hit:!!r&&r.id==='case-btn',open:!!(q&&q.open),kept:sessionStorage.getItem('garrick-queue')})})()")
    try:
        A.native_ready(d)
        d.js("(function(){var b=document.createElement('button');b.id='case-btn';b.type='button';b.textContent='x';b.style.cssText='position:fixed;left:0;top:0;width:40px;height:40px;z-index:99999';document.body.appendChild(b);"
             "var q=document.getElementById('queue');if(!q){q=document.createElement('dialog');q.id='queue';q.textContent='queue';document.body.appendChild(q)}"
             "q.showModal();sessionStorage.setItem('garrick-queue','{\"t\":'+Date.now()+'}');return 1})()")
        assert not json.loads(d.js(probe))["hit"], "the case's page queue is not modal"
        feed(d, doc)
        d.wait(lambda: not json.loads(d.js(probe))["open"], 20, "the page's queue to be closed when the app takes over")
        got = json.loads(d.js(probe))
        assert got["hit"], "a button of the page cannot take a click after the app took over: %s" % got
        assert got["kept"] is None, "the page keeps its queue's place for the next load: %s" % got
    finally:
        d.js("(function(){var b=document.getElementById('case-btn');if(b)b.remove();return 0})()")
        clean(d)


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
    """The answer that stands in for another has that answer's number; the visible answers are numbered without a gap. 1 to 9 press the visible answer with that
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
        stand = {r["id"]: r for r in st["rows"]}
        assert stand["split"]["n"] == stand["move-older"]["n"], "the stand-in has its own number: %s" % [(r["id"], r["n"]) for r in st["rows"]]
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
        got = d.ask("contextact", do="focus", text="free")
        assert got.get("typing"), "the free line did not take the keyboard: %s" % got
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
        d.ask("contextact", do="keys", text="1")
        d.wait(lambda: acts(d, clear=False), 10, "a real 1 to press the first answer")
        want = [sends[first]["req"]] if sends[first].get("req") else []
        assert want and acts(d) == want, "a real 1 sent %s, the first answer %s sends %s" % (acts(d, clear=False), first, want)
    finally:
        clean(d)


def case_a_hidden_queue_and_the_days_picker_take_no_keys(d, fx, base):
    """N7 and N6, with real key events. Settings open over a queue that holds answers: the pane is hidden, and a digit takes no answer (neither a real one nor the
    queue's own key). On a wiki question, with the keyboard in the day picker of Later, "15" and Return are the picker's: no answer is taken, no request leaves."""
    fq, seeds, vc = modules()
    q = fq.question(seeds.plain_item("note-long"), "Zones/Work", seeds.PLAN_MOVES)
    wiki = fq.wiki_question(seeds.wiki_q())
    fq.settle({"Zones/Work": [q, wiki]})
    try:
        A.native_ready(d)
        # (a) Settings over an open queue
        feed(d, one_place(fq, vc, q))
        d.ask("todoact", do="tab", tab="questions")
        d.wait(lambda: state(d)["paneShown"], 15, "the queue on the Context tab")
        open_scope(d)
        d.ask("contextact", do="focus", text="pane")
        d.ask("settingsfeed", forced=True)             # 0.93.0: the page's own dialog, as when the app draws no Settings
        d.ask("headact", do="settings")
        d.wait(lambda: not state(d)["paneShown"], 15, "Settings to hide the pane")
        assert state(d)["current"] == "Zones/Work", "Settings closed the queue: %s" % state(d)["current"]
        d.ask("bridge", clear=True)
        d.ask("contextact", do="keys", text="1")
        time.sleep(1.2)
        got = d.ask("contextact", do="key", text="1")
        time.sleep(0.3)
        st = state(d)
        assert "error" in got and not acts(d), "a digit took an answer of a queue that is hidden: %s, sent %s" % (got, acts(d, clear=False))
        assert st["tally"]["done"] == 0 and st["handedOver"] == [] and st["taken"] == {}, "a hidden queue took an answer: %s" % {k: st[k] for k in ("tally", "taken", "handedOver")}
        # the page loads again under Settings: no act of the user, so the queue does not take the keyboard, and a digit is not its
        d.ask("headact", do="settingsgone")
        d.wait(lambda: state(d)["paneShown"], 15, "the pane to come back when the page loads again")
        d.ask("bridge", clear=True)
        d.ask("contextact", do="keys", text="1")
        time.sleep(1.2)
        st = state(d)
        assert not acts(d) and st["tally"]["done"] == 0 and st["taken"] == {}, "a page that loaded again under Settings gave the queue the keyboard: sent %s" % acts(d, clear=False)
        # (b) the day picker of Later, on a wiki question
        d.ask("contextact", do="reset")
        feed(d, one_place(fq, vc, wiki))
        open_scope(d)
        d.ask("contextact", do="field", text="Greta Hale")         # the words are in: the answer numbered 1 is on offer, so a key that reached it would press it
        d.ask("bridge", clear=True)
        got = d.ask("contextact", do="focus", text="picker")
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


CASES = [("the app draws the context queue place by place from the helper's document", case_the_app_draws_the_context_queue_place_by_place_from_the_helpers_document),
         ("every question lists its answers in the page's order with the recommended one", case_every_question_lists_its_answers_in_the_pages_order_with_the_recommended_one),
         ("each answer of each kind sends the request the page's button sends", case_each_answer_of_each_kind_sends_the_request_the_pages_button_sends),
         ("the wall's page-only answers wait for the page's gates and are refused without them", case_the_walls_page_only_answers_wait_for_the_pages_gates_and_are_refused_without_them),
         ("closing the queue works in the answers it took and only those", case_closing_the_queue_works_in_the_answers_it_took_and_only_those),
         ("a refused answer stays open and the one that stands in for it takes its place", case_a_refused_answer_stays_open_and_the_one_that_stands_in_for_it_takes_its_place),
         ("a bounded edit runs in the background one at a time and can be undone", case_a_bounded_edit_runs_in_the_background_one_at_a_time_and_can_be_undone),
         ("the page's own queue is hidden while the app draws it and is the page's again when it does not", case_the_pages_own_queue_is_hidden_while_the_app_draws_it_and_is_the_pages_again_when_it_does_not),
         ("the helper is asked for the context document", case_the_helper_is_asked_for_the_context_document),
         ("a page queue left open when the app takes over is closed and the page takes clicks", case_a_page_queue_left_open_when_the_app_takes_over_is_closed_and_the_page_takes_clicks),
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
         ("words held when the tab is left are kept through a quit and shown when the tab is opened again", case_words_held_when_the_tab_is_left_are_kept_through_a_quit_and_shown_when_the_tab_is_opened_again)]
