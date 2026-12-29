#!/usr/bin/env python3
"""logs.py: the one log of the remote access service.

A line holds the time, the tool, the grant id, the outcome and how long it took, and nothing else. A line whose outcome is `error` adds a
`reason`, one word from the fixed list `REASONS` (#850): never a message, a path, a name or anything of the request. A line for a read adds the zone and the
opaque id of the record (#736), so that after a stolen token the owner can tell what was read, and never its text. There is no field for free
text, so there is nowhere for a token, a pairing code, a search, a note or a record to go: a value that does not fit its field is replaced
by a dash. The file lives in the state folder, mode 0600, outside the workspace and outside git, and is cut to a new file at one
megabyte.

Standard library only; runs on the Python that macOS ships (3.9) as well as on the extra's own runtime.
"""
from __future__ import annotations

import datetime as dt
import importlib.util
import json
import os
import re
import sys
from pathlib import Path
from typing import Optional

sys.dont_write_bytecode = True

OUTCOMES = ("ok", "error", "refused", "denied", "started", "stopped", "limited")
NAME = re.compile(r"^[a-z][a-z0-9_.:-]{0,39}$")
GRANT = re.compile(r"^g-[0-9a-f]{12}$")
ZONE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ._-]{0,39}$")          # a zone's name: a folder name, which is not a secret
RECORD = re.compile(r"^[0-9a-f]{12}~[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")   # what `search` gave: the zone's tag, a tilde and Ask's opaque id
LIMIT = 1_000_000

# Why a call failed (#850): the only values an `error` line's reason can take. A reason that is not one of these is written as `internal`.
REASONS = ("bad_request", "cancelled", "internal", "not_signed_in", "read_only", "needs_confirmation", "not_confirmed", "new_context",
           "stale_handle", "no_handle", "refused",
           "sessions_off", "not_this_mac", "bad_name", "too_many", "no_claude", "no_codex", "needs_the_mac", "not_started", "no_session")
# The code a tool's refusal carries (`{"error": code}`), as the reason it is logged under. A code that is not here is a refusal, nothing more.
REFUSAL_REASON = {"not_signed_in": "not_signed_in", "read_only": "read_only", "needs_confirmation": "needs_confirmation",
                  "not_confirmed": "not_confirmed", "new_context_required": "new_context", "change_zone": "new_context", "choose_zone": "new_context", "other_zone": "new_context",
                  "start_new_chat": "stale_handle",
                  "call_places_first": "no_handle", "failed": "internal"}
# A Claude Code session that did not start, or was not there to end (#952): each code is its own fixed word.
REFUSAL_REASON.update((code, code) for code in ("sessions_off", "not_this_mac", "bad_name", "too_many", "no_claude", "no_codex", "needs_the_mac", "not_started", "no_session"))


def reason_of_exception(exc: BaseException) -> str:
    """The reason for a call that raised: by the kind of the exception, never by its message (L2). Only the framework's own validation
    error, by name, blames the caller: the SDK raises it, wrapped in its tool error, for arguments that do not fit the tool's input; one
    that passed through Garrick's own code on its way up was raised by a tool of Garrick's, after that check, and is `internal` (L3). A call
    whose scope was cancelled, because the client dropped it or the service stopped, is `cancelled`. Anything else, a `KeyError` or a
    `TypeError` included, is as likely a fault of the service as of the request, so it is `internal`."""
    names = {c.__name__ for c in type(exc).__mro__}
    if "CancelledError" in names:
        return "cancelled"
    cause = exc.__cause__ if "ToolError" in names else exc
    if cause is not None and "ValidationError" in {c.__name__ for c in type(cause).__mro__} and not _raised_in_own_code(cause):
        return "bad_request"
    return "internal"


# Garrick's own code (L3): the extra's folder, its tools among them, and the core's tools beside it (System/tools in a workspace,
# template/System/tools in the repository).
_HERE = Path(__file__).resolve().parent
_OWN = (str(_HERE) + os.sep, str(_HERE.parent / "tools") + os.sep, str(_HERE.parent.parent / "template" / "System" / "tools") + os.sep)


def _raised_in_own_code(exc: BaseException) -> bool:
    """True when the exception passed through Garrick's own code on its way up (L3). The first entry of a traceback is the frame that caught
    it (the framework's wrapper, or the service's hook), so it is skipped; any frame after it in Garrick's files means a tool of Garrick's
    raised it, after the framework's argument check had passed. Only file names are read, never a message or a value."""
    tb = getattr(exc, "__traceback__", None)
    tb = tb.tb_next if tb is not None else None
    while tb is not None:
        try:
            name = str(Path(tb.tb_frame.f_code.co_filename).resolve())
        except (OSError, ValueError, RuntimeError):
            name = ""
        if name.startswith(_OWN):
            return True
        tb = tb.tb_next
    return False


def reason_of_result(result) -> str:
    """The reason for a call that came back as an error result. Only the refusal's code is read, and it is looked up in a fixed table; the
    words of the answer are never copied, and never read for a reason (L2): a tool's own answer with no code is `refused`, and text that is
    not a tool's answer is `internal`. The framework's validation error is told apart before it becomes words, by `reason_of_exception`."""
    first = None
    try:
        content = result.get("content") if isinstance(result, dict) else getattr(result, "content", None)
        first = content[0] if content else None
        text = first.get("text") if isinstance(first, dict) else getattr(first, "text", None)
    except Exception:
        text = None
    if not isinstance(text, str):
        return "internal"
    try:
        said = json.loads(text)
    except ValueError:
        return "internal"
    if not isinstance(said, dict):
        return "internal"
    code = said.get("error")
    if code is None:
        return "refused"
    return REFUSAL_REASON.get(code, "refused") if isinstance(code, str) else "internal"


def _state():
    key = "garrick_remote_state"
    mod = sys.modules.get(key)
    if mod is None:
        spec = importlib.util.spec_from_file_location(key, str(Path(__file__).resolve().parent / "state.py"))
        mod = importlib.util.module_from_spec(spec)
        sys.modules[key] = mod
        spec.loader.exec_module(mod)
    return mod


def line(tool: str, grant: str, outcome: str, ms: int, when: Optional[dt.datetime] = None, zone: str = "", record: str = "",
         reason: str = "") -> str:
    """One log line, from values that are each checked against the form they must have. `zone` and `record` are for a read: the zone's
    name and the id the read was asked for, each as a dash where it does not fit its form. `reason` is for an `error` line only: one of
    REASONS, else `internal`. Any other outcome writes none."""
    when = when or dt.datetime.now().astimezone()
    out = {"t": when.isoformat(timespec="seconds"),
           "tool": tool if isinstance(tool, str) and NAME.match(tool) else "-",
           "grant": grant if isinstance(grant, str) and GRANT.match(grant) else "-",
           "outcome": outcome if outcome in OUTCOMES else "error",
           "ms": int(ms) if isinstance(ms, (int, float)) and 0 <= ms < 10 ** 9 else 0}
    if out["outcome"] == "error":
        out["reason"] = reason if reason in REASONS else "internal"
    if zone or record:
        out["zone"] = zone if isinstance(zone, str) and ZONE.match(zone) else "-"
        out["record"] = record if isinstance(record, str) and RECORD.match(record) else "-"
    return json.dumps(out, sort_keys=True)


def write(tool: str, grant: str, outcome: str, ms: int = 0, zone: str = "", record: str = "", reason: str = "") -> None:
    """Append a line. A log that cannot be written never stops a call."""
    try:
        st = _state()
        folder = st.ensure_home()
        path = folder / st.LOG_FILE
        if path.exists() and path.stat().st_size > LIMIT:
            os.replace(str(path), str(folder / (st.LOG_FILE + ".1")))
        fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_APPEND, st.MODE_FILE)
        with os.fdopen(fd, "a", encoding="utf-8") as handle:
            handle.write(line(tool, grant, outcome, ms, None, zone, record, reason) + "\n")
    except Exception:
        pass
