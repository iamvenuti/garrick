"""The Context queue's questions, held as a contract (`System/tools/view_context.py` and `finding_queue.document()`, 0.92.0, C1, #811).

    cd tests && python3 -m unittest test_contract_context

What is held here:

    fields      each record of the document has exactly the fields written below; one added or removed fails
    agreement   on every seed (every kind of question with every answer it allows, and a workspace's own queue) the page's queue, parsed
                from the markup `question_html()` and `dialog()` draw, and the document list the same questions, the same answers in the
                same order, the same recommended answer, and the same request for each answer
    page only   an answer only the user's own press sends is marked, with the gate it waits for, and page_action.py refuses its request to
                Ask and to a session as it did, with no change to what refuses it
    the reader  the core reader never imports the extra; a queue that cannot be read is the document `readable: false`, never an empty one
    the helper  the document is sent only when the app names it in `draws`, and it is the page's own queue
"""
from __future__ import annotations

import datetime as dt
import html as htmllib
import json
import re
import shutil
import sys
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path

sys.dont_write_bytecode = True

import context_seeds as seeds  # noqa: E402
import fake_cmux  # noqa: E402
from test_finding_queue import KINDS, QueueCase, fq, item  # noqa: E402
from test_page_action import REPO, pa  # noqa: E402
from test_status import status  # noqa: E402

TOOLS = REPO / "template" / "System" / "tools"
sys.path.insert(0, str(TOOLS))
import view_context  # noqa: E402

FROZEN = {
    "context": ("api", "today", "readable", "scopes", "left"),
    "scope": ("scope", "name", "work", "questions"),
    "question": ("key", "gk", "kind", "scope", "tag", "private", "subject", "sentence", "why", "details", "details_label", "path", "wiki", "file",
                 "wallfile", "fh", "recommended", "answers", "field", "free"),
    "answer": ("id", "label", "does", "action", "recommended", "send", "gate", "page_only", "fallback"),
    "fallback": ("id", "label", "does", "for", "send"),
    "field": ("send", "placeholder", "first", "hidden"),
    "free": ("prefix", "placeholder"),
}


def setUpModule():
    fake_cmux.start()          # the page asks cmux which sessions are open: it gets a fake, never an installed one


def tearDownModule():
    fake_cmux.stop()


# ---- the page's queue, read back from its markup ------------------------------------------------------------------------------

class QueueMarkup(HTMLParser):
    """Reads what a reader of the page sees of each `.q`: its attributes, its words, and each row of its `.opts` in order."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.scopes, self.questions = [], []
        self.q = self.row = None
        self.depth = 0
        self.text_into = None
        self.in_opts = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        cls = (a.get("class") or "").split()
        if tag == "section" and "qscope" in cls:
            self.scopes.append({"scope": a["data-scope"], "name": a["data-name"], "work": a.get("data-work") or "", "questions": []})
        elif tag == "div" and "data-q" in a:
            self.q = {"key": a["data-key"], "kind": a["data-kind"], "path": a["data-path"], "gk": a["data-gk"], "wiki": a.get("data-wiki") or "",
                      "file": a.get("data-file") or "", "wallfile": a.get("data-wallfile") or "", "subject": a.get("data-subject") or "",
                      "fh": a.get("data-fh") or "", "tag": "", "sentence": "", "why": "", "details": "", "details_label": "", "rows": []}
            self.scopes[-1]["questions"].append(self.q)
        elif self.q is None:
            return
        elif tag == "span" and "tag" in cls:
            self.text_into = "tag"
            self.q["private"] = "private" in cls
        elif tag == "p" and "qs" in cls:
            self.text_into = "sentence"
        elif tag == "div" and "why" in cls:
            self.text_into = "why"
        elif tag == "summary":
            self.text_into = "details_label"
        elif tag == "code" and self.q.get("details_label") and not self.q["details"]:
            self.text_into = "details"
        elif tag == "div" and "opts" in cls:
            self.in_opts = True
        elif self.in_opts and tag in ("button", "div", "label") and "opt" in cls:
            self.row = {"tag": tag, "id": a.get("data-id"), "for": a.get("data-for"), "fa": a.get("data-fa"), "hidden": "hidden" in a,
                        "needlook": "data-needlook" in a, "needseen": "data-needseen" in a, "label": "", "recommended": False,
                        "ans": a.get("data-ansrow") is not None, "text": ""}
            self.q["rows"].append(self.row)
            self.label_next = True
        elif self.row is not None:
            if tag == "input":
                if "data-ans" in a:
                    self.row.update(kind="field", ans=a["data-ans"], placeholder=a.get("placeholder"))
                elif "data-free" in a:
                    self.row.update(kind="free", free=a["data-free"], placeholder=a.get("placeholder"))
            elif tag == "button" and "data-fa" in a and self.row.get("fa") is None:      # Later with its day: the button inside the row
                self.row["fa"] = a["data-fa"]
            elif tag == "b" and "recd" in cls:
                self.row["recommended"] = True
            elif tag == "small":
                self.row["small"] = True
            elif tag == "span" and "n" in cls:
                self.text_into = None

    def handle_endtag(self, tag):
        if tag in ("span", "p", "div", "summary", "code"):
            self.text_into = None
        if tag in ("button", "label") or (tag == "div" and self.row is not None and self.row["tag"] == "div" and "later" in str(self.row.get("tag"))):
            pass

    def handle_data(self, data):
        if self.text_into:
            self.q[self.text_into] += data
        elif self.row is not None and not self.row.get("small") and self.row["tag"] != "label":
            self.row["text"] += data


def parse(markup: str) -> list:
    p = QueueMarkup()
    p.feed(markup)
    return p.scopes


def label_of(row: dict) -> str:
    return re.sub(r"^\d+", "", row["text"].strip())


def page_questions(markup: str) -> list:
    return [q for s in parse(markup) for q in s["questions"]]


def one(q: dict) -> dict:
    out = parse('<section class="qscope" data-scope="x" data-name="x" hidden>%s</section>' % fq.question_html(q))
    return out[0]["questions"][0]


# ---- the comparison ----------------------------------------------------------------------------------------------------------

def rows_of(doc: dict) -> list:
    """The rows the page draws for a question's document, in the page's order."""
    out = []
    field = doc["field"]
    if field and field["first"]:
        out.append(("field", field))
    for a in doc["answers"]:
        out.append(("answer", a))
        if a["fallback"]:
            out.append(("fallback", a["fallback"]))
    if field and not field["first"]:
        out.append(("field", field))
    if doc["free"]:
        out.append(("free", doc["free"]))
    return out


def load(attr: str):
    return json.loads(htmllib.unescape(attr)) if attr else None


class Agreement(unittest.TestCase):
    def same(self, page: dict, doc: dict, name=""):
        """One question on the page and in the document: the same words, the same rows, the same requests."""
        for f in ("key", "gk", "path", "wiki", "file", "wallfile", "subject", "fh", "tag", "sentence", "why", "details", "details_label"):
            self.assertEqual(page[f], doc[f], (name, f))
        self.assertEqual(page["kind"], doc["kind"], name)
        self.assertEqual(page["private"], doc["private"], name)
        rows = rows_of(doc)
        self.assertEqual(len(page["rows"]), len(rows), (name, [r["id"] for r in page["rows"]], [r[1].get("id") for r in rows]))
        for row, (kind, want) in zip(page["rows"], rows):
            if kind == "field":
                self.assertEqual(want["send"], load(row["ans"]), name)
                self.assertEqual((want["placeholder"], want["hidden"]), (row["placeholder"], row["hidden"]), name)
            elif kind == "free":
                self.assertEqual((want["prefix"], want["placeholder"]), (htmllib.unescape(row["free"]), row["placeholder"]), name)
            elif kind == "fallback":
                self.assertEqual((want["id"], want["for"], want["send"], True), (row["id"], row["for"], load(row["fa"]), row["hidden"]), name)
            else:
                self.assertEqual(want["id"], row["id"], name)
                self.assertEqual(want["send"], load(row["fa"]), (name, want["id"]))               # the request the page's button sends
                self.assertEqual(want["recommended"], row["recommended"], (name, want["id"]))
                self.assertEqual(want["gate"], "look" if row["needlook"] else "seen" if row["needseen"] else "", (name, want["id"]))
                self.assertEqual(want["gate"] == "seen", row["hidden"], (name, want["id"]))
                self.assertEqual(want["label"], label_of(row), (name, want["id"]))
        recommended = [a["id"] for a in doc["answers"] if a["recommended"]]
        self.assertEqual([doc["recommended"]] if doc["recommended"] else [], recommended, name)

    def test_every_seed_is_the_same_question_on_the_page_and_in_the_document(self):
        made = seeds.seeds(fq)
        self.assertGreaterEqual(len(made), 40)
        for name, q in made:
            doc = fq.question_document(q)
            self.same(one(q), doc, name)
            self.assertEqual(doc, view_context._question(doc), name)             # the reader keeps all of it

    def test_the_queue_of_seeds_is_the_same_list_in_the_same_order(self):
        by = seeds.queues(fq)
        names = {sc: sc.split("/")[-1] for sc in by}
        places = {"Zones/Work": "Work"}
        page = parse(fq.dialog("/w", by, names, "2026-11-22", places))
        doc = fq.document(by, names, places, "2026-11-22")
        self.assertEqual(sorted(s["scope"] for s in page), sorted(s["scope"] for s in doc["scopes"]))
        self.assertEqual(sorted((s["scope"] for s in doc["scopes"]), key=fq.scope_order), [s["scope"] for s in doc["scopes"]])      # the card's order
        page = sorted(page, key=lambda s: fq.scope_order(s["scope"]))
        for p, d in zip(page, doc["scopes"]):
            self.assertEqual((p["name"], p["work"]), (d["name"], d["work"]))
            self.assertEqual(len(p["questions"]), len(d["questions"]))
            for pq, dq in zip(p["questions"], d["questions"]):
                self.same(pq, dq, dq["kind"])
        self.assertEqual(doc, view_context.normalise(doc, "2026-11-22"))
        self.assertEqual(sum(len(s["questions"]) for s in doc["scopes"]), len(seeds.seeds(fq)))


class Seeding(unittest.TestCase):
    """Each kind of question is seeded with each answer it allows."""

    def test_every_kind_has_every_answer_it_allows(self):
        have = {}
        for _, q in seeds.seeds(fq):
            have.setdefault(q["id"], set()).update(a["id"] for a in q["answers"])
            for a in q["answers"]:
                if a.get("fallback"):
                    have[q["id"]].add(a["fallback"]["id"])
        for kind in fq.PLAIN_KINDS:
            allowed = {a["id"] for a in fq.ANSWERS[kind]} | {a["id"] for a in fq.ANSWERS_NO_MOVE.get(kind, [])}
            self.assertLessEqual(allowed, have.get(kind, set()), kind)
        self.assertLessEqual({a["id"] for a in fq.ANSWERS_OTHER}, have["other"])
        for kind in ("wiki-question", "verdict", "decision-review", "answers-held"):
            self.assertIn(kind, have)
        self.assertLessEqual({"decide", "later", "close"}, have["wiki-question"])
        self.assertLessEqual({"accept", "answer-myself", "later"}, have["verdict"])
        self.assertLessEqual({"open", "holds", "later"}, have["decision-review"])
        self.assertLessEqual({"work-in", "later"}, have["answers-held"])

    def test_every_kind_the_module_names_is_seeded(self):
        seen = {q["id"] for _, q in seeds.seeds(fq)}
        self.assertLessEqual(set(fq.PLAIN_KINDS) | {"other"} | set(fq.ASKED_KINDS), seen)

    def test_each_seed_keeps_its_questions_count(self):
        counts = {}
        for _, q in seeds.seeds(fq):
            counts[q["id"]] = counts.get(q["id"], 0) + 1
        self.assertEqual({"wall": 4, "note-long": 11, "resume-long": 2, "todo-long": 2, "meeting-long": 2, "memory-long": 1, "hooks-blocked": 1,
                          "fix-failed": 2, "attribution": 1, "correction": 3, "history-foreign": 1, "history-heading": 1, "history-rule": 1,
                          "wall-template": 1, "parked-pointer": 1, "other": 3, "wiki-question": 3, "verdict": 2, "decision-review": 1,
                          "answers-held": 1}, counts)
        self.assertEqual(44, sum(counts.values()))


class TheFields(unittest.TestCase):
    def test_the_fields_are_frozen(self):
        self.assertEqual(FROZEN, view_context.FIELDS)

    def test_a_document_has_exactly_those_fields(self):
        by = seeds.queues(fq)
        doc = fq.document(by, {sc: sc for sc in by}, {"Zones/Work": "Work"}, "2026-11-22")
        self.assertEqual(set(FROZEN["context"]), set(doc))
        wall_answers = None
        for s in doc["scopes"]:
            self.assertEqual(set(FROZEN["scope"]), set(s))
            for q in s["questions"]:
                self.assertEqual(set(FROZEN["question"]), set(q), q["kind"])
                for a in q["answers"]:
                    self.assertEqual(set(FROZEN["answer"]), set(a), (q["kind"], a["id"]))
                    if a["fallback"]:
                        self.assertEqual(set(FROZEN["fallback"]), set(a["fallback"]))
                if q["field"]:
                    self.assertEqual(set(FROZEN["field"]), set(q["field"]))
                if q["free"]:
                    self.assertEqual(set(FROZEN["free"]), set(q["free"]))
                wall_answers = wall_answers or (q["answers"] if q["kind"] == "wall" else None)
        self.assertIsNotNone(wall_answers)

    def test_it_is_json_and_a_document_that_is_not_this_shape_is_refused(self):
        by = seeds.queues(fq)
        doc = fq.document(by, {sc: sc for sc in by}, {}, "2026-11-22")
        self.assertEqual(doc, json.loads(json.dumps(doc)))
        bad = json.loads(json.dumps(doc))
        bad["scopes"][0]["questions"][0]["extra"] = "x"
        self.assertFalse(view_context.normalise(bad, "2026-11-22")["readable"])
        bad = json.loads(json.dumps(doc))
        del bad["scopes"][0]["questions"][0]["answers"][0]["send"]
        self.assertFalse(view_context.normalise(bad, "2026-11-22")["readable"])
        bad = json.loads(json.dumps(doc))
        bad["scopes"][0]["questions"][0]["answers"][0]["gate"] = "soon"
        self.assertFalse(view_context.normalise(bad, "2026-11-22")["readable"])


class PageOnly(unittest.TestCase):
    """The page-only answers are marked, with their gate, and refused to Ask and to a session as before."""

    def answers(self):
        for _, q in seeds.seeds(fq):
            for a in fq.question_document(q)["answers"]:
                yield q["id"], a

    def test_a_walls_look_and_allow_are_marked_with_their_gates(self):
        walls = [a for kind, a in self.answers() if kind == "wall"]
        by = {a["id"]: a for a in walls}
        self.assertEqual(("look", "", True), (by["show-both"]["action"], by["show-both"]["gate"], by["show-both"]["page_only"]))
        self.assertEqual({"verb": "walls-look", "place": "Zones/Work"}, by["show-both"]["send"]["req"])
        self.assertEqual(("handoff", "look", True), (by["take-out"]["action"], by["take-out"]["gate"], by["take-out"]["page_only"]))
        self.assertEqual(("allow", "seen", True), (by["keep"]["action"], by["keep"]["gate"], by["keep"]["page_only"]))
        self.assertEqual({"verb": "walls-allow"}, by["keep"]["send"]["req"])
        for a in walls:
            self.assertFalse(a["recommended"], a["id"])                        # nothing is recommended before the texts were shown

    def test_exactly_the_answers_the_page_gates_are_gated(self):
        for kind, a in self.answers():
            want = "look" if (kind == "wall" and a["id"] == "take-out") else "seen" if a["action"] == "allow" else ""
            self.assertEqual(want, a["gate"], (kind, a["id"]))
            if a["gate"] or a["action"] in ("look", "allow"):
                self.assertTrue(a["page_only"], (kind, a["id"]))

    def test_page_action_refuses_each_page_only_request_to_ask_and_to_a_session(self):
        checked = 0
        for kind, a in self.answers():
            req = a["send"].get("req")
            if not req:
                continue
            for via in ("ask", "session"):
                try:
                    pa.check_request(Path("/nowhere"), req, None, via)
                    refused = False
                except pa.Refused:
                    refused = True
                if a["page_only"] and (req["verb"] in pa.PAGE_ONLY or pa.page_only_answer(req)):
                    self.assertTrue(refused, (kind, a["id"], via))
                    checked += 1
                elif not a["page_only"]:
                    self.assertFalse(refused, (kind, a["id"], via, req))           # the marking is not wider than what refuses
            for via in ("page",):
                pa.check_request(Path("/nowhere"), req, None, via)                   # the app's own button is let through, as the page's was
        self.assertGreaterEqual(checked, 8)

    def test_what_the_document_marks_is_what_page_action_refuses(self):
        for kind, a in self.answers():
            req = a["send"].get("req")
            refused = bool(req) and (req.get("verb") in pa.PAGE_ONLY or pa.page_only_answer(req))
            self.assertEqual(refused, fq.page_only(a["send"]), (kind, a["id"]))
            if refused:
                self.assertTrue(a["page_only"], (kind, a["id"]))
        self.assertEqual(set(fq.PAGE_ONLY_VERBS), {"walls-look", "walls-allow"} & set(pa.PAGE_ONLY))
        self.assertEqual(fq.PAGE_ONLY_FINDING, pa.PAGE_ONLY_ANSWERS)

    def test_the_command_line_has_no_verb_for_them(self):
        for verb in fq.PAGE_ONLY_VERBS:
            self.assertNotIn(verb, pa.CLI_FIELDS)


class TheReader(unittest.TestCase):
    def test_the_core_reader_imports_nothing_of_the_extra(self):
        text = (TOOLS / "view_context.py").read_text(encoding="utf-8")
        for name in ("finding_queue", "status", "questions_panel", "page_action", "extras"):
            self.assertIsNone(re.search(r"^\s*(?:import|from)\s+%s\b" % name, text, re.M), name)
            self.assertNotIn("spec_from_file_location", text)

    def test_with_no_source_or_a_source_that_fails_the_queue_is_unreadable_not_empty(self):
        day = dt.date(2026, 11, 22)
        none = view_context.document("/w", day)
        self.assertEqual({"api": 1, "today": "2026-11-22", "readable": False, "scopes": [], "left": list(view_context.LEFT)}, none)

        def boom(root, today):
            raise OSError("no")
        self.assertFalse(view_context.document("/w", day, boom)["readable"])
        self.assertFalse(view_context.document("/w", day, lambda r, t: None)["readable"])
        self.assertFalse(view_context.document("/w", day, lambda r, t: {"api": 1})["readable"])
        self.assertFalse(view_context.document("/w", day, lambda r, t: fq.unreadable("2026-11-22"))["readable"])
        empty = fq.document({}, {}, {}, "2026-11-22")
        got = view_context.document("/w", day, lambda r, t: empty)
        self.assertEqual((True, []), (got["readable"], got["scopes"]))            # nothing needs the user: readable, and empty

    def test_the_reader_keeps_the_extras_words_and_trims_nothing_else(self):
        by = seeds.queues(fq)
        doc = fq.document(by, {sc: sc for sc in by}, {"Zones/Work": "Work"}, "2026-11-22")
        self.assertEqual(doc, view_context.document("/w", dt.date(2026, 11, 22), lambda r, t: doc))


class OnAWorkspace(QueueCase):
    """The page's own queue, built from a workspace's Nurture record and quick check, and the helper's document of the same workspace."""

    def kept(self):
        """The check's result as the helper reads it: the kept one, which the page's own build keeps."""
        out = self.root / "System" / "generated" / "status.html"
        out.parent.mkdir(parents=True, exist_ok=True)
        return status.check(self.root, status.check_file(out), None, self.now)

    def standing(self):
        out = super().standing()
        out.append({"kind": "judgment", "check": "orphans", "path": "Zones/Work/Acme Review/Stray.md", "line": "Zones/Work/Acme Review/Stray.md: an orphan page"})
        out.append({"kind": "attribution", "check": "meetings", "path": "Wikis/Meetings/wiki/261013 - Other call.md",
                    "line": "Wikis/Meetings/wiki/261013 - Other call.md: unfinished: no zone or parties; ask which"})
        return out

    def both(self):
        self.record(self.standing())
        html = self.page()
        self.kept()
        return self.view(html), fq.build_document(self.root, status, self.now)

    def test_the_helpers_document_is_the_pages_queue(self):
        queue, doc = self.both()
        page = parse(queue)
        self.assertTrue(doc["readable"])
        self.assertEqual(["Wikis/Meetings", "Zones/Work"], sorted(s["scope"] for s in page))
        page = sorted(page, key=lambda s: fq.scope_order(s["scope"]))
        self.assertEqual([s["scope"] for s in page], [s["scope"] for s in doc["scopes"]])
        for p, d in zip(page, doc["scopes"]):
            self.assertEqual((p["name"], p["work"]), (d["name"], d["work"]))
            self.assertEqual([q["key"] for q in p["questions"]], [q["key"] for q in d["questions"]])
            for pq, dq in zip(p["questions"], d["questions"]):
                Agreement.same(self, pq, dq, dq["kind"])
        kinds = {s["scope"]: [q["kind"] for q in s["questions"]] for s in doc["scopes"]}
        self.assertEqual(["wall", "note-long", "resume-long", "todo-long", "other"], kinds["Zones/Work"])
        self.assertEqual(["attribution", "meeting-long"], sorted(kinds["Wikis/Meetings"]))

    def words_in(self, doc):
        """Where the other zone's repeated words stand in a document: the names of the fields."""
        found = []
        for sc in doc["scopes"]:
            for q in sc["questions"]:
                for name, value in q.items():
                    if seeds.REPEATED in json.dumps(value):
                        found.append((q["kind"], name))
        return found

    def test_an_unlisted_wall_carries_no_path_and_no_words(self):
        _, doc = self.both()
        wall = next(q for s in doc["scopes"] for q in s["questions"] if q["kind"] == "wall")
        self.assertEqual(("", True, ""), (wall["path"], wall["private"], wall["recommended"]))
        self.assertNotIn(seeds.REPEATED, json.dumps(doc))
        self.assertEqual(["show-both", "take-out", "keep"], [a["id"] for a in wall["answers"]])
        self.assertEqual(["", "look", "seen"], [a["gate"] for a in wall["answers"]])

    def test_a_listed_walls_words_are_in_details_and_nowhere_else(self):
        """The page held the check's message, which quotes the words, under Details. The document holds them there and in no other field."""
        self.quick({"check": "walls", "severity": "error", "path": seeds.DECK, "message": "repeats eight or more words from Personal: '%s'" % seeds.REPEATED})
        self.record(self.standing())
        self.page()
        self.kept()
        doc = fq.build_document(self.root, status, self.now)
        self.assertEqual([("wall", "details")], self.words_in(doc))
        wall = next(q for s in doc["scopes"] for q in s["questions"] if q["kind"] == "wall")
        self.assertNotEqual("", wall["path"])
        self.assertIn(seeds.REPEATED, wall["details"])

    def test_no_nurture_record_and_no_wiki_question_is_unreadable_not_empty(self):
        queues, _, _ = fq.queues_of(self.root, status, self.now)
        self.assertIsNone(queues)
        doc = fq.build_document(self.root, status, self.now)
        self.assertEqual((False, []), (doc["readable"], doc["scopes"]))

    def test_a_record_that_leaves_nothing_to_ask_is_readable_and_empty(self):
        self.record([])
        doc = fq.build_document(self.root, status, self.now)
        self.assertEqual((True, []), (doc["readable"], doc["scopes"]))

    def test_the_places_are_in_the_cards_order_not_the_findings(self):
        standing = [{"kind": "attribution", "check": "meetings", "path": "Wikis/Meetings/wiki/261013 - Other call.md",
                     "line": "Wikis/Meetings/wiki/261013 - Other call.md: unfinished: no zone or parties; ask which"}] + super().standing()
        self.record(standing)
        self.page()
        self.kept()
        doc = fq.build_document(self.root, status, self.now)
        self.assertEqual(["Zones/Work", "Wikis/Meetings"], [s["scope"] for s in doc["scopes"]])

    def test_a_kept_plan_is_made_again_when_the_settings_or_the_day_change(self):
        self.record(self.standing())
        self.page()
        self.kept()
        runs = []
        planner = status.queue_mod().Planner
        real = planner.run
        planner.run = lambda self_, rel: (runs.append(rel), real(self_, rel))[1]
        self.addCleanup(setattr, planner, "run", real)
        plans = {}
        fq.build_document(self.root, status, self.now, plans=plans)
        n = len(runs)
        fq.build_document(self.root, status, self.now, plans=plans)
        self.assertEqual(n, len(runs))
        settings = self.root / "System" / "garrick-settings.json"
        settings.write_text(settings.read_text(encoding="utf-8").rstrip()[:-1] + ', "note-max-words": 3000}', encoding="utf-8")
        fq.build_document(self.root, status, self.now, plans=plans)
        self.assertGreater(len(runs), n, "a changed settings file did not plan the note again")
        k = len(runs)
        from unittest import mock
        tomorrow = dt.date.today() + dt.timedelta(days=1)
        with mock.patch.object(fq.dt, "date", wraps=dt.date) as d:
            d.today.return_value = tomorrow
            fq.build_document(self.root, status, self.now, plans=plans)
        self.assertGreater(len(runs), k, "a new day did not plan the note again")

    def test_the_page_queue_does_nothing_while_the_app_draws_it(self):
        js = fq.QUEUE_JS
        guard = "(document.documentElement&&document.documentElement.classList.contains('appcontext'))"
        restore = js[js.index("function restore(){"):]
        self.assertTrue(restore.startswith("function restore(){if(%s){st.del(KEY);return}" % guard))
        reply = js[js.index("window.GarrickActed=function(q,res){"):]
        self.assertTrue(reply.startswith("window.GarrickActed=function(q,res){\nif(%s){if(prev)return prev(q,res);return}" % guard))

    def test_an_unchanged_long_note_is_not_planned_again(self):
        self.record(self.standing())
        self.page()
        self.kept()
        runs = []
        planner = status.queue_mod().Planner      # the copy the page's own functions build the queue with
        real = planner.run
        planner.run = lambda self_, rel: (runs.append(rel), real(self_, rel))[1]
        self.addCleanup(setattr, planner, "run", real)
        plans = {}
        first = fq.build_document(self.root, status, self.now, plans=plans)
        n = len(runs)
        self.assertGreaterEqual(n, 1)
        again = fq.build_document(self.root, status, self.now, plans=plans)
        self.assertEqual(n, len(runs), "an unchanged note was planned again")
        self.assertEqual(first, again)
        note = self.root / seeds.HUB
        note.write_text(note.read_text(encoding="utf-8") + "\nMore words.\n", encoding="utf-8")
        fq.build_document(self.root, status, self.now, plans=plans)
        self.assertGreater(len(runs), n, "a changed note was not planned again")
        k = len(runs)
        fq.build_document(self.root, status, self.now)           # with no plans kept, as a page build: every build plans
        fq.build_document(self.root, status, self.now)
        self.assertGreaterEqual(len(runs), k + 2)

    def kinds_of(self, doc, page):
        """The kinds each place lists, by the helper's document and by the page's own queue."""
        return ({s["scope"]: [q["kind"] for q in s["questions"]] for s in doc["scopes"]},
                {s["scope"]: [q["kind"] for q in s["questions"]] for s in parse(page)})

    def test_with_tidy_on_auto_a_held_tidy_lock_hides_the_tidy_kinds_from_the_helper_and_the_page(self):
        """L2 (0.92.0 review): while a tidy-up runs (`status-tidy.lock` held), a long note's and a long resume's question are not asked, as an asked page build does not
        ask them. With the lock free, both list them. A lock nobody has touched for TIDY_STALE seconds is a dead run's, and hides nothing."""
        import os
        import time
        (self.root / "System" / "garrick-settings.json").write_text('{"tidy": "auto"}', encoding="utf-8")
        self.record(self.standing())
        lock = self.root.joinpath(*fq.TIDY_LOCK)
        tidy_kinds = set(fq.TIDY_KINDS)

        def both():
            html = self.page()
            self.kept()
            return self.kinds_of(fq.build_document(self.root, status, self.now), self.view(html))

        doc_free, page_free = both()
        self.assertTrue(tidy_kinds <= set(doc_free["Zones/Work"]), "the free lock hides a tidy kind from the document: %s" % doc_free)
        self.assertTrue(tidy_kinds <= set(page_free["Zones/Work"]), "the free lock hides a tidy kind from the page: %s" % page_free)
        lock.parent.mkdir(parents=True, exist_ok=True)
        lock.write_text("123.abc", encoding="ascii")
        self.addCleanup(lambda: lock.exists() and lock.unlink())
        doc_held, page_held = both()
        # what a page build the user asked for leaves out is what the lock leaves out: a long note whose plan moves nothing is still asked
        lock.unlink()
        from unittest import mock
        with mock.patch.dict(os.environ, {fq.TIDY_BUILD: "1"}), mock.patch.object(fq, "spawn") as spawn:      # nothing is tidied: only what is asked is read
            doc_asked, page_asked = both()
        self.assertEqual([], spawn.mock_calls)
        lock.write_text("123.abc", encoding="ascii")
        self.assertIn("resume-long", doc_free["Zones/Work"])
        self.assertNotIn("resume-long", doc_asked["Zones/Work"], "the asked page build does not hide a long resume: the test proves nothing")
        self.assertEqual(doc_asked, doc_held, "a held lock hides other than an asked build does, in the document")
        self.assertEqual(page_asked, page_held, "a held lock hides other than an asked build does, on the page")
        old = time.time() - fq.TIDY_STALE - 5
        os.utime(str(lock), (old, old))
        doc_stale, page_stale = both()
        self.assertEqual((doc_free, page_free), (doc_stale, page_stale), "a stale lock hides a question")
        lock.unlink()
        (self.root / "System" / "garrick-settings.json").write_text('{"tidy": "ask"}', encoding="utf-8")
        lock.write_text("123.abc", encoding="ascii")
        doc_ask, page_ask = both()
        self.assertEqual((doc_free, page_free), (doc_ask, page_ask), "with tidy on ask a held lock hides a question")

    def test_building_it_writes_nothing_and_runs_no_tidy_up(self):
        import live_case
        self.both()
        before = live_case.listing(self.root)
        for _ in range(2):
            fq.build_document(self.root, status, self.now)
        self.assertEqual(before, live_case.listing(self.root))

    def test_the_helper_builds_it_from_the_workspaces_readers(self):
        import live
        self.both()
        jobs = self.root.parent / "jobs"
        b = live.Builder(self.root, jobs, live.Readers(self.root), live.Inputs(), live.Clock(self.now.isoformat()))
        got = b.build("context")
        want = fq.build_document(self.root, status, self.now)
        self.assertTrue(got["readable"])
        self.assertEqual([[q["key"] for q in s["questions"]] for s in want["scopes"]], [[q["key"] for q in s["questions"]] for s in got["scopes"]])
        self.assertEqual(want["scopes"], got["scopes"])


sys.path.insert(0, str(REPO / "extras" / "status"))

if __name__ == "__main__":
    unittest.main()
