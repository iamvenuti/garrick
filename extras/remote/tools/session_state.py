"""session_state.py: what an open session of session_start.py is doing, for `session_status` (#1034). It only reads.

Which session is asked about is settled here: one this connection started, in a zone its chat reaches, by `session_start.mine`. Any other
gets the words of one that does not exist.

Standard library only: it runs on the Python macOS ships.
"""

from __future__ import annotations

import re

from . import common, session_start, turns

NONE_OPEN = "No session started from here is open."
WHICH_SAY = "Several sessions are open: %s. Say which one, by its `session` id."
CANNOT_TELL = "Garrick cannot tell what this session is doing."


def answer(s, session=None) -> dict:
    rows = [r for r in session_start.running() if r.get("state") == "on" and session_start.mine(s, r)] + [r for r in turns.running() if turns.mine(s, r)]
    if session in (None, ""):
        if not rows:
            return common.refusal("no_session", NONE_OPEN)
        if len(rows) > 1:
            return common.refusal("which_session", WHICH_SAY % ", ".join(
                "%s (%s)" % (session_start.quoted(r["name"]), r["id"]) for r in rows))
        rec = rows[0]
    else:
        rec = next((r for r in rows if r["id"] == session), None) if isinstance(session, str) else None
        if rec is None:
            return common.refusal("no_session", session_start.NO_SESSION)
    return dict(of(s, rec), session=rec["id"], name=rec["name"])


def of(s, rec) -> dict:
    """{state, say, ...} for one record. A session of another kind, with a record of its own turns, adds its branch here, before this one."""
    if rec.get("conversation"):                                    # Garrick drives it: its state is in the record of its turn, the wait first
        return turns.status(rec)
    return {"state": "cannot_tell", "say": CANNOT_TELL}
