#!/usr/bin/env python3
"""view_context.py: the Context queue's questions as one document the App only draws (0.92.0, C1).

The Context tab asks the user one question at a time: a finding Garrick cannot settle alone, a question of a wiki, a verdict to
accept, a decision to review. Until 0.91.2 the questions existed only as the page's markup. This module is the reader the read helper
asks for them, beside `view_work.py`, and it names the document: its fields are `FIELDS`, and `tests/test_contract_context.py` holds
each one.

The questions are built by the status extra (`extras/status/finding_queue.py`: `question()`, `wall_answers()`, `forecast_questions()`,
`settle()` and the wiki's own kinds), from the notes, the kept check result and the last Nurture record. The core does not import
the extra: the helper gives this reader a `source`, a function that returns the extra's document, and the reader checks its shape,
keeps only the fields below and returns it. A queue that cannot be read, because there is no extra, no source, a source that fails
or a document of the wrong shape, is the document `readable: false`, with no question: never an empty queue, which says nothing
needs the user. It reads nothing itself, writes nothing, starts no process and opens no socket.

    document(root, today, source=None) -> CONTEXT

    source   a function (root, today) -> the extra's document, or None where there is none

The document (every field name is stable)

    CONTEXT   {"api": 1, "today": "2026-11-22", "readable": true,
               "scopes": [SCOPE, ...],        # each place that holds a question, in the page's order
               "left": ["context lines", ...]}   # what the page's Context card still draws beside the queue, by name

    SCOPE     {"scope": "Zones/Work", "name": "Work", "work": "work in the answers in Work" | "",
               "questions": [QUESTION, ...]}  # `work`: the request closing a queue that took answers sends, or "" where it sends none

    QUESTION  {"key": "...", "gk": "...", "kind": "wall", "scope": "Zones/Work", "tag": "Private material", "private": true,
               "subject": "261027 - Sales deck", "sentence": "...", "why": "...", "details": "...", "details_label": "Details",
               "path": "Zones/...", "wiki": "" | "Meetings", "file": "", "wallfile": "", "fh": "",
               "recommended": "take-out" | "",           # the id of the one answer that is recommended, or ""
               "answers": [ANSWER, ...],                 # in the order the page draws them
               "field": FIELD | null,                    # the question's own field, where it has one
               "free": {"prefix": "...", "placeholder": "..."} | null}   # the line that tells Garrick something else

    ANSWER    {"id": "take-out", "label": "...", "does": "...", "action": "handoff", "recommended": false,
               "send": {"a": "handoff", "id": "take-out", "phrase": "...", "req": {...}},   # what the page's button sends, as it is
               "gate": "" | "look" | "seen",     # what the page waits for before the answer works
               "page_only": false,               # true: only the user's own press sends it (never Ask or a session), or it waits on a gate
               "fallback": null | {"id", "label", "does", "for", "send"}}   # shown in its place when this one is refused for "nothing can move"

    FIELD     {"send": {"req": {...}, "prefix": "..."}, "placeholder": "...", "first": true, "hidden": false}

`action` says how the answer sends: `handoff` (the phrase goes to the assistant, and `req` asks the engine first where there is one),
`run`, `preview`, `later`, `keep` and `words` (a request), `open` (`reqs`), `day` (a request with the day the user picks),
`reveal` (opens the field, sends nothing), and the two that only the page can send, `look` and `allow` (`gate`: `look` waits for the
page's look at a wall's file, `seen` waits until both texts were shown and stays hidden till then). A `page_only` answer is
never sent from Ask or from a session.

Walls. The document holds what the page's queue held and no more: a question is in the queue of its own place. An unlisted wall
(one the last Nurture run holds and the quick check does not list) has no path and no words. A listed wall carries the check's own
message in `details`, as the page held it under *Details*, and that message quotes the words the two files share: `details` is the
one field that may hold them, and the page's look reads them again when the question opens. A queue with no Nurture record and no
question of a wiki is `readable: false`, since the page says nothing then; a record that leaves nothing to ask is readable and empty.
The places are in the card's order (zones first, by name, then the wikis), not the dialog's.
"""
from __future__ import annotations

import sys
from typing import Callable, Optional

sys.dont_write_bytecode = True

API = 1
LEFT = ("context lines", "kept by you", "tidied for you")
GATES = ("", "look", "seen")

FIELDS = {
    "context": ("api", "today", "readable", "scopes", "left"),
    "scope": ("scope", "name", "work", "questions"),
    "question": ("key", "gk", "kind", "scope", "tag", "private", "subject", "sentence", "why", "details", "details_label", "path", "wiki", "file",
                 "wallfile", "fh", "recommended", "answers", "field", "free"),
    "answer": ("id", "label", "does", "action", "recommended", "send", "gate", "page_only", "fallback"),
    "fallback": ("id", "label", "does", "for", "send"),
    "field": ("send", "placeholder", "first", "hidden"),
    "free": ("prefix", "placeholder"),
}
TEXT = {"scope": ("scope", "name", "work"),
        "question": ("key", "gk", "kind", "scope", "tag", "subject", "sentence", "why", "details", "details_label", "path", "wiki", "file", "wallfile",
                     "fh", "recommended"),
        "answer": ("id", "label", "does", "action", "gate"), "fallback": ("id", "label", "does", "for"), "field": ("placeholder",), "free": ("prefix", "placeholder")}


class Unreadable(Exception):
    """The source's document is not the shape the contract names."""


def _only(kind: str, value, texts=(), flags=()) -> dict:
    """A record with exactly the fields of `kind`: a missing or extra one, or one of the wrong type, is refused."""
    if not isinstance(value, dict) or set(value) != set(FIELDS[kind]):
        raise Unreadable(kind)
    for name in TEXT.get(kind, ()):
        if not isinstance(value[name], str):
            raise Unreadable("%s.%s" % (kind, name))
    for name in flags:
        if not isinstance(value[name], bool):
            raise Unreadable("%s.%s" % (kind, name))
    return {name: value[name] for name in FIELDS[kind]}


def _send(value) -> dict:
    if not isinstance(value, dict):
        raise Unreadable("send")
    return value


def _answer(a) -> dict:
    out = _only("answer", a, flags=("recommended", "page_only"))
    if out["gate"] not in GATES:
        raise Unreadable("gate")
    out["send"] = _send(out["send"])
    if out["fallback"] is not None:
        fb = _only("fallback", out["fallback"])
        fb["send"] = _send(fb["send"])
        out["fallback"] = fb
    return out


def _question(q) -> dict:
    out = _only("question", q, flags=("private",))
    if not isinstance(out["answers"], list):
        raise Unreadable("answers")
    out["answers"] = [_answer(a) for a in out["answers"]]
    if out["recommended"] and [a["id"] for a in out["answers"] if a["recommended"]] != [out["recommended"]]:
        raise Unreadable("recommended")
    if not out["recommended"] and any(a["recommended"] for a in out["answers"]):
        raise Unreadable("recommended")
    if out["field"] is not None:
        f = _only("field", out["field"], flags=("first", "hidden"))
        f["send"] = _send(f["send"])
        out["field"] = f
    if out["free"] is not None:
        out["free"] = _only("free", out["free"])
    return out


def _scope(s) -> dict:
    out = _only("scope", s)
    if not isinstance(out["questions"], list):
        raise Unreadable("questions")
    out["questions"] = [_question(q) for q in out["questions"]]
    return out


def unreadable(today: str) -> dict:
    """The document of a queue that cannot be read: `readable` false and no question."""
    return {"api": API, "today": today, "readable": False, "scopes": [], "left": list(LEFT)}


def normalise(body, today: str) -> dict:
    """The extra's document, checked and trimmed to the fields above; the unreadable document where it is not that shape."""
    try:
        out = _only("context", body, flags=("readable",))
        if out["api"] != API or not isinstance(out["today"], str) or not isinstance(out["scopes"], list) or not isinstance(out["left"], list):
            raise Unreadable("context")
        if not out["readable"]:
            return unreadable(today)
        out["scopes"] = [_scope(s) for s in out["scopes"]]
        out["left"] = [str(x) for x in out["left"]]
        return out
    except (Unreadable, TypeError, KeyError):
        return unreadable(today)


def document(root, today, source: Optional[Callable] = None) -> dict:
    """The Context queue's document for the workspace at `root`. `today` is a date; `source(root, today)` gives the extra's document."""
    day = today.isoformat() if hasattr(today, "isoformat") else str(today)
    if source is None:
        return unreadable(day)
    try:
        body = source(root, today)
    except Exception:
        return unreadable(day)
    return normalise(body, day) if body is not None else unreadable(day)
