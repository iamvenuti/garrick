"""The Context queue's questions, seeded for the contract test (no test of its own): every kind with every answer it allows.

Every name is invented. `seeds(fq)` returns [(name, question dict)] built by the module's own builders (`question()`,
`forecast_questions()`, the wiki's `wiki_question()`, `verdict_question()`, `decision_question()`, `held_answers()`), so a seed is a
question as the page draws it. `fq` is the module under test: the contract test passes this repository's, and a check against an older
release passes that release's.
"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True

NOTE_LINE = ("%(p)s: has 13731 words, over the 4000 of `note-max-words`; move its older dated entries to history files "
             "(`python3 System/tools/history.py dry-run` lists what would move)")
RESUME_LINE = ("%(p)s: its Resume here block has 520 words, over the 400 of `resume-max-words`; the next wrap or Nurture "
               "proposes a shorter one, and nothing changes without a yes")
TODO_LINE = ("%(p)s: 3 lines are longer than 200 characters; a line names one action, and what came of it goes in the "
             "thread note's dated entry")
MEETING_LINE = ("%(p)s: its body is 612 words, over the 450 of `meeting-max-words`; a page is one line on who was there, "
                "`## Key points` and `## Actions`, about 350 words")
HOOKS_LINE = "%(p)s: no pre-commit wall check; run `python3 System/tools/check.py --install-hooks`"
WALL_LINE = "%(p)s: links [[Garden Notes]], a note of the Personal zone; that zone is walled and this file is in the Work zone"
TEMPLATE_LINE = ("%(p)s: repeats wording from 10 projects of the Home zone; that zone is walled. The same wording is in 12 notes of this zone, "
                 "so it may be text from an old note template. Fix: put a copy of that template in System/templates.local/, or take the template text out of the notes.")
MEMORY_LINE = "the memory index it is 9,421 characters, and the most is 8,000"
REPEATED = "secret sauce recipe for the entire autumn plan"

HUB = "Zones/Work/Acme Review/Acme Review.md"
THREAD = "Zones/Work/Acme Review/Threads/Pricing/Pricing.md"
TODO = "Zones/Work/Todo.md"
MEETING = "Wikis/Meetings/wiki/261012 - Call.md"
DECK = "Zones/Work/Acme Review/Deliverables/261027 - Sales deck.md"
OUTSIDE = "System/projects/Notes.md"           # a page outside every zone and wiki: nothing can keep it or edit it by the engine

PLAN_MOVES = {"moves": 3, "before": 6400, "after": 3900, "still_over": False, "case": "", "skipped": ""}
PLAN_STILL_OVER = dict(PLAN_MOVES, still_over=True)


def item(kind, check, path, line, scope="Zones/Work", **more):
    d = {"kind": kind, "check": check, "path": path, "line": line % {"p": path}, "scope": scope}
    d.update(more)
    return d


def wall(path=DECK, **more):
    return item("wall", "", path, WALL_LINE, listed=True, message="%s: repeats eight or more words from Personal: '%s'" % (path, REPEATED), **more)


def wiki_q(wiki="Meetings", file="questions/261104 - Renewal owner.md", **more):
    q = {"wiki": wiki, "file": file, "status": "open", "title": "Who owns the renewal for Acme now?", "why": "Two meetings name different people.",
         "asked": "2026-11-04", "later": "", "due": False, "shown": True, "zone": "Work",
         "origin": {"name": "261104 - Acme weekly.md", "href": "x"}, "pages": [{"name": "wiki/Acme.md", "href": "y"}],
         "writes": {"answer": ["a", "b"], "later": ["b"], "close": ["b"], "decide": ["a", "c", "b"]}, "verdict": "", "reason": ""}
    q.update(more)
    return q


DECISION = {"file": "wiki/decisions/261020 - Plan B.md", "title": "Plan B stays Harbour", "status": "valid", "decided": "2026-10-20",
            "revisit": "a later meeting named another vendor.", "zone": "Work", "href": "z"}


def asked_data(zone="Work", questions=(), decisions=(), knowledge=()):
    return {"buckets": {zone: {"questions": list(questions), "decisions": list(decisions), "answered": 0, "waiting": 0, "review": {"read": []}}},
            "knowledge": list(knowledge)}


# kind -> (path, kind of the item, the check's name, line); the ones a plain kind is made from
PLAIN_ITEMS = {
    "wall": None,
    "note-long": (HUB, "judgment", "projects", NOTE_LINE),
    "resume-long": (THREAD, "judgment", "resume", RESUME_LINE),
    "todo-long": (TODO, "judgment", "todo", TODO_LINE),
    "meeting-long": (MEETING, "judgment", "meetings", MEETING_LINE),
    "memory-long": ("System/memory/acme-one/MEMORY.md", "judgment", "memory", "%(p)s: " + MEMORY_LINE),
    "hooks-blocked": ("Zones/Work", "judgment", "zones", HOOKS_LINE),
    "fix-failed": ("Zones/Work/Acme Review/One.md", "mechanical", "x", "%(p)s: fixed (held: refused by the wall check)"),
    "attribution": (MEETING, "attribution", "meetings", "%(p)s: unfinished: no zone or parties; ask which"),
    "correction": (HUB, "correction", "", "%(p)s: holds the value being corrected"),
    "history-foreign": (HUB, "judgment", "threads", NOTE_LINE + " (held: Hist.md exists and is not a history file of this note)"),
    "history-heading": (HUB, "judgment", "threads", NOTE_LINE + " (held: Hist.md exists and its heading differs from the one this tool writes)"),
    "history-rule": (HUB, "judgment", "threads", NOTE_LINE + " (held: it has no `---` rule under `## State of play`)"),
    "wall-template": ("Zones/Work/Acme Review/One.md", "wall", "", TEMPLATE_LINE),
    "parked-pointer": ("System/memory/acme-one.md", "parked-pointer", "memory", "%(p)s: a parked thread's pointer is in the index"),
}


def plain_item(plain: str, path=None) -> dict:
    if plain == "wall":
        return wall(path or DECK)
    p, kind, check, line = PLAIN_ITEMS[plain]
    return item(kind, check, path or p, line)


def seeds(fq) -> list:
    """[(name, question)]: each plain kind as the page asks it, then the variants that change its answers, then the wiki's own kinds."""
    out = []

    def add(name, q):
        out.append((name, q))
    for plain in PLAIN_ITEMS:
        add(plain, fq.question(plain_item(plain), "Zones/Work"))
    # a long note, by its plan: moves (with the fallback to Split), moves that leave it over, and each reason nothing moves
    add("note-long: plan moves", fq.question(plain_item("note-long"), "Zones/Work", PLAN_MOVES))
    add("note-long: plan moves, still over", fq.question(plain_item("note-long"), "Zones/Work", PLAN_STILL_OVER))
    for case in fq.NO_MOVE:
        add("note-long: no move, %s" % case, fq.question(plain_item("note-long"), "Zones/Work", dict(PLAN_MOVES, moves=0, case=case, skipped="a reason")))
    # a page outside every zone and wiki: no Leave it as it is, no engine edit
    for plain in ("note-long", "resume-long", "todo-long", "meeting-long", "fix-failed", "correction", "wall"):
        add("%s: outside a zone" % plain, fq.question(plain_item(plain, OUTSIDE), "System"))
    # a correction that holds its values, and one that holds none
    add("correction: values", fq.question(item("correction", "", HUB, 'Correct "Birchwood Ltd" to "Birch Ltd": 2 files (%(p)s)'), "Zones/Work"))
    # a wall the quick check does not list, and one the page names by its scope
    add("wall: unlisted", fq.question(item("wall", "", DECK, WALL_LINE), "Zones/Work"))
    add("wall: unlisted, with an ask", fq.question(item("wall", "", DECK, WALL_LINE, ask="nurture Work"), "Zones/Work"))
    # a finding with no plain wording: the generic question, on a page that can be kept, one that cannot, and one that is not a note
    add("other: a note", fq.question(item("judgment", "orphans", "Zones/Work/Acme Review/Stray.md", "%(p)s: an orphan page"), "Zones/Work"))
    add("other: outside a zone", fq.question(item("judgment", "orphans", OUTSIDE, "%(p)s: an orphan page"), "System"))
    add("other: not a note", fq.question(item("judgment", "orphans", "Zones/Work/Acme Review/Sheet.csv", "%(p)s: an orphan file"), "Zones/Work"))
    # the wiki's own questions
    add("wiki-question: decide", fq.wiki_question(wiki_q()))
    add("wiki-question: knowledge", fq.wiki_question(wiki_q("Knowledge", "questions/261105 - Licence.md", zone=None, writes={"answer": [], "later": [], "close": []})))
    add("wiki-question: no origin", fq.wiki_question(wiki_q(origin=None, pages=[])))
    add("verdict", fq.verdict_question(wiki_q(verdict="done", reason="the 6 November call settled it")))
    add("verdict: no reason", fq.verdict_question(wiki_q(verdict="stale")))
    add("decision-review", fq.decision_question(DECISION))
    with tempfile.TemporaryDirectory() as tmp:
        ws = Path(tmp)
        held = ws / "System" / "generated" / "status-answers.json"
        held.parent.mkdir(parents=True)
        held.write_text(json.dumps({"held": {"Zones/Work": {"why": "cap", "day": "2026-11-20"}}}))
        got = fq.held_answers(ws, {"Zones/Work": "Work"}, {"Zones/Work": 2}, set())
        add("answers-held", got["Zones/Work"][0])
    for n, (name, q) in enumerate(out):
        q.setdefault("scope", "Zones/Work")
    return out


def group_item(n: int, check="links", line="%(p)s: no `parent:`, a link to its thread note or hub", zone="Work", **more) -> dict:
    """One of many findings of one kind in one zone (#900): a note of Acme Review, numbered."""
    return item("judgment", check, "Zones/%s/Acme Review/Threads/Pricing/Note %03d.md" % (zone, n), line, scope="Zones/" + zone, **more)


def group_queue(fq, n: int = 12, wall_too: bool = True) -> dict:
    """The design gate's seed for 0.99.0: one zone with a group of `n` notes that name no thread, a finding about a wall that comes first (listed by the
    quick check), one wall finding it does not list, and two findings of kinds with fewer than five."""
    qs = [fq.question(group_item(i), "Zones/Work") for i in range(1, n + 1)]
    qs += [fq.question(plain_item("note-long"), "Zones/Work", PLAN_MOVES), fq.question(group_item(900, check="orphans", line="%(p)s: an orphan page"), "Zones/Work")]
    if wall_too:
        qs += [fq.question(wall(), "Zones/Work"), fq.question(item("wall", "", "Zones/Work/Acme Review/Two.md", WALL_LINE), "Zones/Work")]
    by = {"Zones/Work": qs}
    fq.settle(by)
    return by


def queues(fq) -> dict:
    """Every seed in the queue of its scope, in the order `settle()` gives (the page's own), with the keys it gives each."""
    by = {}
    for name, q in seeds(fq):
        by.setdefault(q.get("scope") or "Zones/Work", []).append(q)
    fq.settle(by)
    return by
