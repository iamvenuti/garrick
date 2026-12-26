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
               "state": "whole",              # "none" (no record), "partial", "whole", "fault"; "" from an extra of before 0.106.0 (#969)
               "missing": [], "look": "",     # places not looked at, by name; "running" or "failed" for Look now's run
               "scopes": [SCOPE, ...],        # each place that holds a question, in the page's order
               "left": [],                    # what the page's Context card still draws beside the queue, by name: nothing since 0.97.0
               "lines": ["Context debt 12, under 40 · Last nurture Tue 15 Dec", ...],   # the card's own lines, plain (0.97.0, P7c)
               "kept": [KEPT, ...],           # Kept by you, one place each
               "kepthelp": {"text": "...", "details": "..."},   # Kept by you's help text and Details line; both "" with nothing kept
               "tidied": [ROW, ...],          # Tidied for you, newest first
               "changed": [{"scope": "Zones/Work", "name": "Work", "count": 2}, ...],   # places with a question that waits for the check (#947): numbers only
               "copies": [COPY, ...],         # the open draft copies the owner has to settle (#994), oldest name first in each zone
               "small": [SMALL, ...],         # the closed line (#970): what Garrick could not tidy. No question, and in no count
               "overrides": ["2026-12-14T09:00:00", ...],   # when each wall override of the last 30 days fell: times only
               "wallgo": "Zones/Work"}        # the place whose queue the overrides' line opens; "" for none

    KEPT      {"scope": "Zones/Work" | "", "name": "Work" | "", "rows": [ROW, ...]}
    ROW       {"where": "Work · Acme", "name": "One.md", "text": "...", "note": "...", "button": "Undo" | "Remove",
               "send": {...}}                 # the request the row's button sends, as the page's did
    SMALL     {"key": "...", "scope": "Zones/Work", "text": "“One” in Work does not say which thread or project it belongs to.",
               "note": "Garrick cannot tell which one it is.",      # why it was not tidied
               "answers": [{"id": "open", "label": "Open", "does": "...", "send": {...}}, ...]}   # `send` as an ANSWER's

    COPY      {"zone": "Work", "file": "Acme/Threads/Pricing/Notes-v2.md", "name": "Notes-v2", "original": "Notes", "place": "Acme · Pricing",
               "by": "Phone", "state": "same" | "changed" | "gone", "created": "2026-12-04"}     # the day the copy was made, "" when none is known; the original since the copy was made; no word of either text

The lower part (`lines`, `kept`, `kepthelp`, `tidied`, `small`, `overrides`, `wallgo`, `changed`, `copies`) is carried by an unreadable document too: the card drew it whether or not the queue could be
read. A document from an extra of before 0.97.0 has none of the four: each is then empty.

    SCOPE     {"scope": "Zones/Work", "name": "Work", "work": "work in the answers in Work" | "",
               "questions": [QUESTION, ...],  # `work`: the request closing a queue that took answers sends, or "" where it sends none
               "groups": [GROUP, ...]}        # questions of one kind the app may offer as one card (0.99.0); [] from an older extra

    GROUP     {"gk": "group-...", "kind": "other:links", "tag": "Links", "words": "findings of the Links check in Work.", "why": "...",
               "ask": "...",                  # the request to the assistant, which the file names follow
               "members": [{"gk": "...", "name": "Acme/One.md" | ""}, ...]}   # five or more, each a question of this place; `name` "" is never handed over

A group is a second way to answer questions that are all in `questions` too. One that is not of one zone, holds a finding about a wall, names a
question the place does not hold, shares one with another group or has fewer than five is left out, and its questions are asked one by one.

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

import hashlib
import sys
from typing import Callable, Optional

sys.dont_write_bytecode = True

API = 1
LEFT = ()          # 0.97.0, P7c: the context lines, Kept by you and Tidied for you are in the document (`lines`, `kept`, `tidied`)
LOWER = ("lines", "kept", "kepthelp", "tidied", "small", "overrides", "wallgo", "changed", "copies", "state", "missing", "look")
COPY_STATES = ("same", "changed", "gone")
KEPT_HELP_EMPTY = {"text": "", "details": ""}
GATES = ("", "look", "seen")
# Why there is, or is not, a list (#969): "" is a source that does not say (an extra of before 0.106.0).
STATES = ("", "none", "partial", "whole", "fault")
LOOKS = ("", "running", "failed")

FIELDS = {
    "context": ("api", "today", "readable", "scopes", "left", "lines", "kept", "kepthelp", "tidied", "small", "overrides", "wallgo", "changed", "copies", "state", "missing", "look"),
    "copy": ("zone", "file", "name", "original", "place", "by", "state", "created"),       # an open draft copy (#994): names and a state, never a word of its text
    "kept": ("scope", "name", "rows"),
    "changed": ("scope", "name", "count"),                 # a place with a question that waits for the check (#947): a number, never a word of it
    "kepthelp": ("text", "details"),                      # Kept by you's help text and Details line, plain (the design gate of 0.97.0)
    "row": ("where", "name", "text", "note", "button", "send"),
    "tidied": ("text", "note", "button", "send"),          # a Tidied for you row: finding_queue.tidied_document's, with no place or name
    "small": ("key", "scope", "text", "note", "answers"),    # one row of the closed line (#970): nothing of it is a question or in a count
    "choice": ("id", "label", "does", "send"),               # what the user can do with it, if they want to
    "scope": ("scope", "name", "work", "questions", "groups"),
    "group": ("gk", "kind", "tag", "words", "why", "ask", "members"),
    "member": ("gk", "name"),
    "question": ("key", "gk", "kind", "scope", "tag", "private", "subject", "sentence", "why", "details", "details_label", "path", "wiki", "file",
                 "wallfile", "fh", "recommended", "answers", "field", "free"),
    "answer": ("id", "label", "does", "action", "recommended", "send", "gate", "page_only", "fallback"),
    "fallback": ("id", "label", "does", "for", "send"),
    "field": ("send", "placeholder", "first", "hidden"),
    "free": ("prefix", "placeholder"),
}
GROUP_MIN = 5
TEXT = {"scope": ("scope", "name", "work"), "group": ("gk", "kind", "tag", "words", "why", "ask"), "member": ("gk", "name"),
        "question": ("key", "gk", "kind", "scope", "tag", "subject", "sentence", "why", "details", "details_label", "path", "wiki", "file", "wallfile",
                     "fh", "recommended"),
        "answer": ("id", "label", "does", "action", "gate"), "fallback": ("id", "label", "does", "for"), "field": ("placeholder",), "free": ("prefix", "placeholder"),
        "copy": ("zone", "file", "name", "original", "place", "by", "state", "created"), "kept": ("scope", "name"), "row": ("where", "name", "text", "note", "button"),
        "tidied": ("text", "note", "button"), "small": ("key", "scope", "text", "note"), "choice": ("id", "label", "does"), "kepthelp": ("text", "details")}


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


def _groups(scope: str, value, questions: list) -> list:
    """The groups that keep the contract; any other is left out, so its questions are asked one by one."""
    parts = scope.split("/")
    if not isinstance(value, list) or len(parts) != 2 or parts[0] != "Zones" or not parts[1]:
        return []
    # A file that also has a finding about a wall is in no group: by its path, or by the key made of it where the finding names no file.
    walled = {q["path"] for q in questions if q["kind"] in ("wall", "wall-template")} | {q["key"] for q in questions if q["kind"] == "wall"}
    free = {q["gk"] for q in questions if q["kind"] not in ("wall", "wall-template") and not q["private"] and q["path"].startswith(scope + "/")
            and q["path"] not in walled and hashlib.sha1(("wall\0%s" % q["path"]).encode("utf-8", "surrogatepass")).hexdigest()[:16] not in walled}
    out = []
    for g in value:
        try:
            one = _only("group", g)
            if not isinstance(one["members"], list):
                raise Unreadable("members")
            one["members"] = [_only("member", m) for m in one["members"]]
        except (Unreadable, TypeError, KeyError):
            continue
        gks = {m["gk"] for m in one["members"]}
        if len(one["members"]) < GROUP_MIN or len(gks) != len(one["members"]) or not gks <= free:
            continue
        free -= gks
        out.append(one)
    return out


def _scope(s) -> dict:
    out = _only("scope", dict(s, groups=s.get("groups", [])) if isinstance(s, dict) else s)
    if not isinstance(out["questions"], list):
        raise Unreadable("questions")
    out["questions"] = [_question(q) for q in out["questions"]]
    out["groups"] = _groups(out["scope"], out["groups"], out["questions"])
    return out


def _row(r) -> dict:
    out = _only("row", r)
    out["send"] = _send(out["send"])
    return out


def _tidied(r) -> dict:
    out = _only("tidied", r)
    out["send"] = _send(out["send"])
    return out


def _small(r) -> dict:
    """A row of the closed line. One with no words is left out by the caller: nothing is shown that says nothing."""
    out = _only("small", r)
    if not out["text"].strip() or not out["note"].strip() or not isinstance(out["answers"], list):
        raise Unreadable("small")
    out["answers"] = [dict(_only("choice", a), send=_send(a["send"])) for a in out["answers"]]
    return out


def _smalls(value) -> list:
    """The closed line's rows, each read on its own: one of the wrong shape is left out, and the others stand."""
    out = []
    for r in value if isinstance(value, list) else []:
        try:
            out.append(_small(r))
        except (Unreadable, TypeError, KeyError):
            continue
    return out


def _kept(k) -> dict:
    out = _only("kept", k)
    if not isinstance(out["rows"], list):
        raise Unreadable("rows")
    out["rows"] = [_row(r) for r in out["rows"]]
    return out


def _changed(value) -> list:
    """The places that wait for the check, each read on its own: one of the wrong shape is left out. A count is a whole number above 0."""
    out = []
    for r in value if isinstance(value, list) else []:
        if (isinstance(r, dict) and set(r) == set(FIELDS["changed"]) and isinstance(r["scope"], str) and isinstance(r["name"], str)
                and type(r["count"]) is int and r["count"] > 0):
            out.append({k: r[k] for k in FIELDS["changed"]})
    return out


def _copies(value) -> list:
    """The open draft copies, each read on its own: one of the wrong shape is left out."""
    out = []
    for r in value if isinstance(value, list) else []:
        try:
            one = _only("copy", dict({"created": ""}, **r) if isinstance(r, dict) else r)       # a helper that knows no day sends none
        except Unreadable:
            continue
        if one["zone"] and one["file"] and one["name"] and one["original"] and one["state"] in COPY_STATES:
            out.append(one)
    return out


def _lower(body) -> dict:
    """The card's lower part, checked: a part of the wrong shape is empty, never the whole document refused (the queue stands alone)."""
    out = {"lines": [], "kept": [], "kepthelp": dict(KEPT_HELP_EMPTY), "tidied": [], "small": [], "overrides": [], "wallgo": "", "changed": [], "copies": [], "state": "", "missing": [], "look": ""}
    given = body if isinstance(body, dict) else {}
    out["small"] = _smalls(given.get("small"))
    out["changed"] = _changed(given.get("changed"))
    out["copies"] = _copies(given.get("copies"))
    out["state"] = given.get("state") if given.get("state") in STATES else ""
    out["look"] = given.get("look") if given.get("look") in LOOKS else ""
    missing = given.get("missing")
    out["missing"] = [v for v in missing if isinstance(v, str)] if isinstance(missing, list) else []
    wallgo = body.get("wallgo") if isinstance(body, dict) else None
    out["wallgo"] = wallgo if isinstance(wallgo, str) else ""
    try:
        out["kepthelp"] = _only("kepthelp", body.get("kepthelp") if isinstance(body, dict) else None)
    except Unreadable:
        out["kepthelp"] = dict(KEPT_HELP_EMPTY)         # a wrong shape is empty, and the document stands
    for name, one in (("lines", str), ("kept", _kept), ("tidied", _tidied), ("overrides", str)):
        value = body.get(name) if isinstance(body, dict) else None
        try:
            if isinstance(value, list):
                out[name] = [one(v) if one is not str else v for v in value if one is not str or isinstance(v, str)]
        except (Unreadable, TypeError, KeyError):
            out[name] = []
    return out


def unreadable(today: str, lower: Optional[dict] = None) -> dict:
    """The document of a queue that cannot be read: `readable` false and no question; the card's lower part where it was read."""
    part = dict(lower or _lower(None))
    part["state"] = part.get("state") or "fault"
    return dict({"api": API, "today": today, "readable": False, "scopes": [], "left": list(LEFT)}, **part)


def normalise(body, today: str) -> dict:
    """The extra's document, checked and trimmed to the fields above; the unreadable document where it is not that shape. An extra of before 0.97.0
    sends no lower part: it is empty."""
    lower = _lower(body)
    try:
        if isinstance(body, dict):
            body = dict(body, **{k: body.get(k, "" if k in ("wallgo", "state", "look") else dict(KEPT_HELP_EMPTY) if k == "kepthelp" else []) for k in LOWER})
        out = _only("context", body, flags=("readable",))
        if out["api"] != API or not isinstance(out["today"], str) or not isinstance(out["scopes"], list) or not isinstance(out["left"], list):
            raise Unreadable("context")
        if not out["readable"]:
            return unreadable(today, lower)
        out["scopes"] = [_scope(s) for s in out["scopes"]]
        out["left"] = [str(x) for x in out["left"]]
        out.update(lower)
        return out
    except (Unreadable, TypeError, KeyError):
        return unreadable(today, lower)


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
