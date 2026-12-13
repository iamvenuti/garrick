"""common.py: what the read tools and the write tools share: where the service keeps state, the words of a
refusal, and a few small checks. Standard library only."""

from __future__ import annotations

import hashlib
import os
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True

NEW_REACH = "new_context_required"
NEW_CHAT = "start_new_chat"
NO_HANDLE = "call_places_first"                                      # a call with no handle: its own code, so it never reads as "start a new chat" (#831)
NOT_THERE = "No such place. places() lists the projects and threads."      # the words Ask uses for a place that is not there
NOT_GIVEN = "That id was not given to this connection."                    # and for an id that was never handed out; every chat of one connection shares its ids
ASK_NOT_GIVEN = "That id was not given in this conversation."              # Ask's own words for it, which these tools say as NOT_GIVEN
NO_ZONE = "No such zone."

# The machine code and the spoken sentence are context.py's (NEW_CONTEXT_REQUIRED, NEW_CONTEXT_SAY). One copy is kept here, because this
# module cannot load context.py on its own; test_tools_reach_words.py fails when the two differ.
REACH_SAY = "That is outside what this connection may reach. The owner sets that at the Mac."
NEW_CHAT_SAY = "That chat belongs to an earlier setting. Start a new chat."
WRITE_REACH_SAY = REACH_SAY

READ_ONLY = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False}


def state_root() -> Path:
    """The service's own folder: GARRICK_REMOTE_HOME, else the Mac's Application Support folder. Mode 0700."""
    given = os.environ.get("GARRICK_REMOTE_HOME")
    root = Path(given).expanduser() if given else Path.home() / "Library" / "Application Support" / "Garrick" / "remote"
    root.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(str(root), 0o700)
    except OSError:
        pass
    return root


def private_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(str(path), 0o700)
    except OSError:
        pass
    return path


def short(text: str, size: int = 12) -> str:
    """A fixed-length name for a grant or a zone in a folder name: never the text itself, so nothing in it can name a path."""
    return hashlib.sha256(str(text).encode("utf-8")).hexdigest()[:size]


class Refused(dict):
    """A refusal: an ordinary dict, equal to the same dict, that the tool runner answers with `isError: true` (#738). A refusal that has
    no `error` code (a place that is not there, an id never given) is made one by `said()`."""


class Seen(dict):
    """An answer that read: an ordinary dict, equal to the same dict, that says which zones it asked and, for a read, which id (#736). The
    runner hands each pair to the service's log. The record's text is in the dict and goes nowhere but to the client."""
    reads: tuple = ()


def seen(shown: dict, zone: str, record: str = "") -> "Seen":
    return seen_in(shown, [(zone, record)])


def seen_in(shown: dict, pairs) -> "Seen":
    out = Seen(shown)
    out.reads = tuple((str(z), str(r)) for z, r in pairs)
    return out


def said(words: str) -> "Refused":
    return Refused({"text": words})


def is_refusal(result) -> bool:
    return isinstance(result, Refused) or (isinstance(result, dict) and "error" in result)


def refusal(code: str, say: str) -> dict:
    return Refused({"error": code, "say": say})


def reach_refusal() -> dict:
    return refusal(NEW_REACH, REACH_SAY)


def write_reach_refusal() -> dict:
    return refusal(NEW_REACH, WRITE_REACH_SAY)


WRITE_TOOLS = ("prepare", "execute", "status")                     # context.py's, with its sentence: test_tools_reach_words
READ_ONLY_SAY = "This connection only reads. It has no way to save anything. The owner chooses that when the connection is made."
NO_HANDLE_SAY = "Call places first, in this chat, then send the handle it gives."
NEEDS_HANDLE = " It needs the handle from an earlier answer: `places` gives the first."      # the end of every tool's description but places (#831)


def check_handle(session, handle, required=False):
    """None when the handle is fine; else the refusal. A call with no handle is served only where `required` is false, which is
    `places` alone (#735): every other tool names the chat it belongs to. A handle is an aid, not the boundary: it stops an old chat
    that carries on after the owner changed the reach."""
    if handle in (None, ""):
        return refusal(NO_HANDLE, NO_HANDLE_SAY) if required else None
    try:
        session.check_handle(str(handle)[:200])
    except Exception as e:                      # HandleRefused, or anything a session raises: fail closed
        words = str(e)
        return refusal(NEW_CHAT, words if "start a new chat" in words.lower() else NEW_CHAT_SAY)
    return None


def clean_zone_name(name) -> str:
    return " ".join(str(name or "").split())


_SAFE = re.compile(r"[0-9a-fA-F]{8,64}")


def op_id_ok(value) -> bool:
    return isinstance(value, str) and bool(_SAFE.fullmatch(value))
