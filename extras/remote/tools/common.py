"""common.py: what the read tools and the write tools share: where the service keeps state, the words of a
refusal, and a few small checks. Standard library only."""

from __future__ import annotations

import difflib
import hashlib
import os
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True

NEW_REACH = "new_context_required"
NEW_CHAT = "start_new_chat"
NO_HANDLE = "call_places_first"                                      # a call with no handle: its own code, so it never reads as "start a new chat" (#831)
CHANGE_ZONE = "change_zone"                                          # a zone the connection holds, but not the one this chat works in (#908)
CHOOSE_ZONE = "choose_zone"                                          # the chat has named no zone yet (#1014)
OTHER_ZONE = "other_zone"                                            # a prepared change or a receipt of a chat in another zone
NOT_THERE = "No such place. places() lists the projects and threads."      # the words Ask uses for a place that is not there
NOT_GIVEN = "That id was not given to this connection."                    # and for an id that was never handed out; the chats of one connection in one zone share its ids
ASK_NOT_GIVEN = "That id was not given in this conversation."              # Ask's own words for it, which these tools say as NOT_GIVEN

# The machine code and the spoken sentence are context.py's (NEW_CONTEXT_REQUIRED, NEW_CONTEXT_SAY). One copy is kept here, because this
# module cannot load context.py on its own; test_tools_reach_words.py fails when the two differ.
REACH_SAY = "This connection holds no zone of that name. The owner turns zones on at the Mac, in Settings, Remote access."        # one answer for a zone it does not hold and for a name that is no zone (#1014)
NEW_CHAT_SAY = "That chat belongs to an earlier setting. Start a new chat."
WRITE_REACH_SAY = "This connection may not write there. The owner sets that at the Mac, in Settings, Remote access."       # a zone it holds, and only then
CHANGE_ZONE_SAY = ("This chat works in one zone at a time, and that is not the one. Nothing was changed. "
                   "When the owner asks for that zone, call places with its name and use the handle it gives.")
OTHER_ZONE_SAY = ("That change was prepared for another zone, or before the owner changed what this connection may reach. "
                  "Check it at the Mac, or ask in a chat that works in its zone, if this connection still has that zone.")

# The one question a chat that has named no zone gets, whatever it asks for (#1014). It names the zones the connection holds and no other.
ASK_ZONE_SAY = "Which zone should this chat work in: %s? When the owner has said it, call places with its name."
ASK_ONE_SAY = "This chat works in no zone yet. Should it work in %s? When the owner says yes, call places with its name."
NO_ZONES_SAY = "This connection holds no zone. The owner turns one on at the Mac, in Settings, Remote access."
CLOSE = 0.72                                                         # how near a name must be to be offered as the one that was meant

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


def reach_refusal(session=None, name="") -> dict:
    """The one answer for a zone that this connection does not hold and for a name that is no zone, so that neither tells which it is. Where the
    connection holds a zone of a near name, it is offered."""
    near = near_held(session, name) if session is not None else []
    return refusal(NEW_REACH, REACH_SAY + (" Did you mean %s?" % spoken(near) if near else ""))


def write_reach_refusal() -> dict:
    return refusal(NEW_REACH, WRITE_REACH_SAY)


def spoken(names) -> str:
    """Names as a sentence says them: Home, Vault or Work."""
    names = list(names)
    return names[0] if len(names) == 1 else "%s or %s" % (", ".join(names[:-1]), names[-1]) if names else ""


def nowhere(session) -> bool:
    """Whether this chat still has to choose its zone. A connection that only reads has none to choose."""
    return getattr(session, "kind", "") != "reader" and not getattr(session, "zone", "")


def ask_zone(session) -> str:
    """The question for a chat with no zone, or that the connection holds none."""
    names = session.names()
    if not names:
        return NO_ZONES_SAY
    return ASK_ONE_SAY % names[0] if len(names) == 1 else ASK_ZONE_SAY % spoken(names)


def choose_zone_refusal(session) -> dict:
    return refusal(CHOOSE_ZONE, ask_zone(session))


def near_held(session, name) -> list:
    """The zones this connection holds whose names are near this one. No other zone is ever compared, so none is hinted at."""
    want = clean_zone_name(name).casefold()
    names = {n.casefold(): n for n in session.names()}
    near = [n for n in names if len(want) > 2 and (n.startswith(want) or want.startswith(n))] or difflib.get_close_matches(want, list(names), 2, CLOSE)
    return [names[n] for n in sorted(near)]


def change_zone_refusal() -> dict:
    """For a call that names a zone the connection holds while the chat works in another, or in none. The same words whichever zone it is."""
    return refusal(CHANGE_ZONE, CHANGE_ZONE_SAY)


def elsewhere(session, zone) -> bool:
    """Whether a name is a zone that the connection holds and this chat does not work in."""
    return session.holds(zone) not in ("", session.zone)


WRITE_TOOLS = ("save", "check_name", "prepare", "execute", "status", "session_preview", "session_start", "session_list", "session_end", "session_status", "session_send", "session_read", "session_cancel", "session_approve")                     # context.py's, with its sentence: test_tools_reach_words
READ_ONLY_SAY = "This connection only reads. It has no way to save anything. The owner chooses that when the connection is made."
NO_ROLE_SAY = "The role of this computer cannot be read, so nothing was started."
NO_HANDLE_SAY = "Call places first, in this chat, then send the handle it gives."
NEEDS_HANDLE = " It needs the handle from an earlier answer: `places` gives the first."      # the end of every tool's description but places (#831)


def opened(session, handle, required=False):
    """(the Session of the chat the handle belongs to, None), or (None, the refusal). A call with no handle is served only where `required` is
    false, which is `places` alone (#735): every other tool names the chat it belongs to. A handle is an aid, not the boundary: it stops an
    old chat that carries on after the owner changed the reach, and it keeps a chat to the one zone it works in (#908)."""
    if handle in (None, ""):
        return (None, refusal(NO_HANDLE, NO_HANDLE_SAY)) if required else (session, None)
    try:
        return session.at(str(handle)[:200]), None
    except Exception as e:                      # HandleRefused, or anything a session raises: fail closed
        words = str(e)
        return None, refusal(NEW_CHAT, words if "start a new chat" in words.lower() else NEW_CHAT_SAY)


def host_refusal(ws) -> str:
    """"" when this computer may serve remote access, else the plain sentence: the service's own state.py, asked again now. With no service
    around the tools there is nothing to ask, and that is a no."""
    state = sys.modules.get("garrick_remote_state")
    return state.host_refusal(Path(ws)) if state is not None else NO_ROLE_SAY


def clean_zone_name(name) -> str:
    return " ".join(str(name or "").split())


_SAFE = re.compile(r"[0-9a-fA-F]{8,64}")


def op_id_ok(value) -> bool:
    return isinstance(value, str) and bool(_SAFE.fullmatch(value))
