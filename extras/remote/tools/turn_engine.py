#!/usr/bin/env python3
"""turn_engine.py: the assistants that can work in a session that Garrick drives, and the one interface that the rest goes through (#1018).

What knows one assistant is in a file of its own: `turn_claude.py` for Claude Code, `turn_codex.py` for Codex. The holder (turn_hold.py), the records, the copy, the approvals
and the tools of a chat know none of them. **What may run, what waits and what is refused is not an engine's to say:** it turns each thing that its assistant asks for
into a tool's name and its exact input, and the holder asks turn_sort.judge.

A file of an engine has

    NAME              what the owner reads
    MODES             what `can` may answer as the mode
    exe()             its program on this Mac, or None
    can(program, seconds)    (the name of the mode that asks, "") when it can be driven, else ("", why not, for the chat)
    trial(...)            tries a start's walls before anything runs. Raises turn_start.Stop
    Engine(turn)      one turn of it:
        EXACT                 whether it runs just what it asked for, so that no command can go back changed (turn_hold.request)
        FILES                 the files it leaves in the session's folder while the turn lasts
        prepare(rules)        what has to be there before the start, with the walls tried. Raises turn_start.Stop
        argv(), environment() the one command, and all that it gets
        first(prompt)         what is sent once it runs
        tick()                a look, every moment, at whether it still answers
        line(raw)             one line of its stream. It calls turn.request(id, call) for what asks, keeps turn.last, sets turn.result at the end, and raises Over
        guard(tool, given)    why the read guard stops a call that would run at once, or ""
        yes(id, call, changed), no(id, words)     the answer to what asked
        bad(), said()         of a turn that is over: whether it failed, and its answer

Standard library only: it runs on the Python macOS ships.
"""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True

MOST_TEXT = 200_000                 # characters of an answer that are kept


class Over(Exception):
    """Stop the turn, for one of the reasons in turn_hold.WHY."""


KEYS = ("claude", "codex")          # what a call names one by; a record names only one that is not Claude Code


def of(rec):
    """The file of a session's engine, by its record: Claude Code where it names none."""
    key = (rec or {}).get("engine") or "claude"
    if key not in KEYS:
        raise ValueError("no engine of that name")
    try:
        from . import turn_claude, turn_codex
    except ImportError:
        import turn_claude
        import turn_codex
    return turn_codex if key == "codex" else turn_claude
