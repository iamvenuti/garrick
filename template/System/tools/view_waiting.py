#!/usr/bin/env python3
"""view_waiting.py: what waits on the user now, as one document the core builds and the App only draws (0.90.0, L1).

Waiting on you now lists two kinds of thing. The sessions stopped on a question or an approval, which the App's own once-a-minute
watch finds (`agents_working.py`), and what the page knows from its records. Until 0.89.1 `status.py` drew both
(`waiting_rows()`, `waiting_row()`, `waiting_card()`, `lead_said()`). This module is the one reader of the first kind and of the
inbox's row. The rest (a failed job, an error the check found, late actions, follow-ups, a question a wiki asks, files not
committed, a newer Garrick, a published file that drifted) is still the page's: `left` names each, so a caller knows the list is
not whole. It never runs a session check, never reads this Mac and writes nothing.

    document(rows, now, inbox=None) -> WAITING

What the caller gives, because only the App knows it:

    rows   the waiting sessions as the App's watch reports them: each `{"id", "state", "thread", "folder", "where", "agent",
           "since", "waiting_for"}`; a row whose state is not "waiting" is dropped
    now    the helper's local time
    inbox  `view_inbox.document(...)`, whose row is part of the list; None leaves it out

The document (every field name is stable; `tests/test_contract_waiting.py` holds each one)

    WAITING {"api": 1,
             "rows": [ROW, ...],              # the waiting sessions, oldest first
             "needs": [NEED, ...],            # what the core reads itself: the inbox row, when files wait
             "left": ["jobs", ...],           # what the page still reads for itself, by name
             "lead": "Two things need you.",  # the lead sentence for rows and needs; the page adds its own needs to the count
             "count": 2}

    ROW   {"id": "s1", "name": "Pricing" | "a folder", "what": "an answer",   # the thread or folder; what it waits for
           "since": "2026-11-22T08:55:00Z", "waited": "3 min",                  # how long, in words
           "where": "cmux" | "desktop" | "other",
           "go": true,                                                           # a session in a cmux tab: Go to it
           "place": "Claude Code, in Acme"}                                      # for a row that cannot be brought forward

    NEED  {"kind": "inbox", "level": "warning", "group": "todo", "zone": "Work, Meetings", "text": "3 items waiting in the inboxes",
           "late": "Work: 2 filed", "act": "start" | "wait" | "visible", "button": "Process the Inbox"}

A session's row never carries the question's text: `agents_working.py` does not read it.
"""
from __future__ import annotations

import datetime as dt
import sys
from pathlib import Path
from typing import List, Optional

sys.dont_write_bytecode = True

API = 1
LEFT = ("jobs", "check", "late actions", "follow-ups", "questions", "repositories", "release", "drift")
NUMBER_WORDS = ("Nothing", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten")

FIELDS = {
    "waiting": ("api", "rows", "needs", "left", "lead", "count"),
    "row": ("id", "name", "what", "since", "waited", "where", "go", "place"),
    "need": ("kind", "level", "group", "zone", "text", "late", "act", "button"),
}


def lead_said(n: int) -> str:
    """The lead sentence for `n` things that wait on the user: "Three things need you.", "Nothing needs you right now." Past ten
    the figure is a numeral."""
    if n <= 0:
        return "Nothing needs you right now."
    if n == 1:
        return "One thing needs you."
    return "%s things need you." % (NUMBER_WORDS[n] if n < len(NUMBER_WORDS) else n)


def waited(since: str, now: dt.datetime) -> str:
    """How long a session has waited, in words: 3 min, 2 h."""
    try:
        t = dt.datetime.strptime(since, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc)
    except (TypeError, ValueError):
        return ""
    s = max(0, (now.astimezone(dt.timezone.utc) - t).total_seconds())      # the clock given; one without a zone is local time
    return "less than a minute" if s < 60 else "%d min" % (s // 60) if s < 3600 else "%d h" % round(s / 3600) if s < 86400 * 2 \
        else "%d days" % round(s / 86400)


TEXT_FIELDS = ("folder", "thread", "where", "since", "agent", "waiting_for", "state")


def sound(r: dict) -> bool:
    """A row whose text fields are text, or absent: any other row is dropped and the rest of the document is built."""
    return all(r.get(k) is None or isinstance(r.get(k), str) for k in TEXT_FIELDS)


def row(r: dict, now: dt.datetime) -> dict:
    """One waiting session: the thread or folder it is in, what it waits for and for how long. Go to it only for a session in a
    cmux tab; the desktop app and any other terminal get the app and the folder named."""
    where = r.get("where")
    app = "Codex" if r.get("agent") == "codex" else "Claude Code"
    folder = Path(r.get("folder") or "").name
    return {"id": str(r["id"]), "name": r.get("thread") or folder or "A session", "what": r.get("waiting_for") or "an answer",
            "since": r.get("since") or "", "waited": waited(r.get("since") or "", now),
            "where": where if where in ("cmux", "desktop") else "other", "go": where == "cmux",
            "place": "%s, in %s" % ("Claude's desktop app" if where == "desktop" else app, folder or "a folder")}


def document(rows: Optional[List[dict]], now: Optional[dt.datetime] = None, inbox: Optional[dict] = None) -> dict:
    """WAITING from the sessions given and the inbox document. Reads nothing; writes nothing. See the module's text."""
    now = now or dt.datetime.now()
    waiting = [r for r in (rows or []) if isinstance(r, dict) and r.get("state") == "waiting" and r.get("id") is not None and sound(r)]
    waiting.sort(key=lambda r: (r.get("since") or "", str(r["id"])))
    needs = []
    if inbox and inbox.get("count"):
        needs.append({"kind": "inbox", "level": "warning", "group": "todo", "zone": inbox["zones"], "text": inbox["text"],
                      "late": inbox["said"], "act": inbox["act"], "button": inbox["button"]})
    return {"api": API, "rows": [row(r, now) for r in waiting], "needs": needs, "left": list(LEFT),
            "lead": lead_said(len(waiting) + len(needs)), "count": len(waiting) + len(needs)}
