#!/usr/bin/env python3
"""switches.py: what a connection may do besides its zones, each turned on by the owner at the Mac and off until then.

`ROWS` is the whole list: one line is one switch, and Settings draws a row for it on each connection's card. With no line there is no such
part on the card. A line holds

    key      the name the code asks for, such as "files"
    title    what the owner reads beside the box: one sentence of what it lets the connection do
    says     what it gives away in one short sentence, always in the open on the card
    detail   all of it: behind the "?" on the card, and in the open before the switch is turned on
    only_reads   another title and detail, for a connection that can write nothing ("read" and "reader"), where the switch gives it less
    kinds    the connections it is for: "write" (it may save), "read" (it was let in to read), "reader" (it only reads, in every zone)

`on()` is asked at each use, never remembered between two requests: a switch turned off, or a connection revoked, counts for the next one.
It says False for whatever it cannot read. `put()` is for Settings alone. No tool of the service calls it.

They are kept in `switches.json` in the state folder, mode 0600. Standard library only; runs on the Python that macOS ships (3.9).
"""
from __future__ import annotations

import contextlib
import fcntl
import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional

sys.dont_write_bytecode = True

_LINK = ("A link needs no sign-in, so whoever has it can use it while it works, and the wall check does not read inside an Excel, Word or PowerPoint file, "
         "or a picture.")

ROWS: List[Dict[str, Any]] = [
    {"key": "files", "title": "Save whole files, and give links to files", "says": "Whoever has a link can use it while it works, with no sign-in. Garrick does not check inside Office files or pictures.",
     "detail": "It may give you a link to a file it can read, and, where it may write too, save a file it made or give you a page to send one. " + _LINK,
     "only_reads": {"title": "Give links to files", "detail": "It may give you a link to a file it can read. " + _LINK},
     "kinds": ("write", "read", "reader")},
    {"key": "work", "title": "Give a Claude Code session work and read its answer here",
     "says": "Without asking, it reads its zone, the wiki pages the walls allow and the names in your context file for every zone, and it searches the web. "
             "Prompts and answers pass through the assistant's provider.",
     "detail": "A chat may open a session in a zone it may write in, send it prompts and read its answers. Without asking, the session reads its zone, the wiki pages the "
               "walls allow and Garrick's rules, skills and tools, and runs a short plain web search, whose words go to the search service. Anything else waits for your yes: in "
               "Telegram or at the Mac, in the chat only for a note that can be put back.\n\n"
               "Prompts and answers pass through the assistant's provider, and the session holds the names in your context file, for every zone. The Telegram message holds the "
               "exact action, so its words leave this computer. Garrick cannot check who said yes in a chat.",
     "cannot": "This connection only reads, so it cannot give work to a session.",
     "kinds": ("write",)},
    {"key": "codex", "title": "Give a Codex session work and read its answer here",
     "says": "Without asking, it reads its zone, the Knowledge wiki, the names in your context file for every zone, and this Mac's name, accounts, apps and network setup. "
             "Prompts and answers pass through both providers, the assistant's and Codex's.",
     "detail": "The switch for Claude Code does not cover Codex: with this one, a chat may open a Codex session in a zone it may write in, send it prompts and read its answers. Without "
               "asking, the session may read, also by a command or a script, its zone, the Knowledge wiki, Garrick's rules, skills and tools, and what this Mac says of itself: its "
               "settings files, name, serial number, network setup, accounts and apps. Every command that does more, and anything else, waits for your yes: in Telegram or at the Mac, "
               "in the chat only for a note that can be put back. It has no connectors and no web search, and its commands reach no network.\n\n"
               "Prompts and answers pass through the assistant's provider and Codex's, and the session holds the names in your context file, for every zone. The Telegram message holds "
               "the exact action, so its words leave this computer. Garrick cannot check who said yes in a chat.",
     "cannot": "This connection only reads, so it cannot give work to a session.",
     "kinds": ("write",)},
]

FILE, LOCK, GRANTS = "switches.json", "switches.lock", "auth.json"
NOT_FOR = "This is not for a connection that only reads."
ONLY_FOR = "This is only for a connection that only reads."


def not_for(line: Dict[str, Any]) -> str:
    """Why a switch cannot be on for a connection of another kind than its `kinds`."""
    return line.get("cannot") or (NOT_FOR if "write" in line["kinds"] else ONLY_FOR)


def words(line: Dict[str, Any], kind: str) -> Dict[str, str]:
    """The title and the detail of a switch as they are true for a connection of this kind: what it gives, and no more."""
    said = line if kind == "write" else line.get("only_reads") or line
    return {"title": said["title"], "detail": said["detail"]}


def _state():
    key = "garrick_remote_state"
    mod = sys.modules.get(key)
    if mod is None:
        import importlib.util
        spec = importlib.util.spec_from_file_location(key, str(Path(__file__).resolve().parent / "state.py"))
        mod = importlib.util.module_from_spec(spec)
        sys.modules[key] = mod
        spec.loader.exec_module(mod)
    return mod


def _root(root=None) -> Path:
    return Path(root) if root else _state().home()


def _read(path: Path) -> Dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def row(key: Any) -> Optional[Dict[str, Any]]:
    return next((r for r in ROWS if isinstance(key, str) and r.get("key") == key), None)


def kind_of(grant: Dict[str, Any]) -> str:
    """The kind of a connection, as `kinds` names it."""
    if grant.get("kind") == "reader":
        return "reader"
    return "write" if "write" in (grant.get("classes") or ()) else "read"


def _grant(grant_id: Any, base: Path) -> Optional[Dict[str, Any]]:
    """The live connection of this id, or None: gone, revoked, or in a store that does not read."""
    grants = _read(base / GRANTS).get("grants")
    found = grants.get(grant_id) if isinstance(grants, dict) and isinstance(grant_id, str) and grant_id else None
    return found if isinstance(found, dict) and not found.get("revoked") else None


def on(grant_id: Any, key: Any, root=None) -> bool:
    """Whether the owner turned this switch on for this connection, asked now. False for anything that cannot be read, a revoked connection,
    a key that is not in ROWS and a kind of connection the switch is not for."""
    try:
        base, line = _root(root), row(key)
        grant = _grant(grant_id, base) if line else None
        if grant is None or kind_of(grant) not in line["kinds"]:
            return False
        held = _read(base / FILE).get(grant_id)
        return isinstance(held, dict) and held.get(key) is True
    except Exception:
        return False


@contextlib.contextmanager
def _locked(base: Path) -> Iterator[None]:
    fd = os.open(str(base / LOCK), os.O_RDWR | os.O_CREAT, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def put(grant_id: Any, key: Any, on: Any, root=None) -> bool:
    """Settings' own hand on a switch. True when it is as asked now; False, with nothing changed, for a connection that is not live, a key that
    is not in ROWS, a value that is not True or False, and a switch turned on for a connection it is not for. What belongs to connections that
    are gone is dropped on the way."""
    base, line = _root(root), row(key)
    if line is None or not isinstance(on, bool) or not base.is_dir():
        return False
    with _locked(base):
        grant = _grant(grant_id, base)
        if grant is None or (on and kind_of(grant) not in line["kinds"]):
            return False
        data = {g: {k: True for k, v in held.items() if v is True} for g, held in _read(base / FILE).items()
                if isinstance(held, dict) and _grant(g, base) is not None}
        mine = data.setdefault(grant_id, {})
        mine.pop(key, None)
        if on:
            mine[key] = True
        if not mine:
            del data[grant_id]
        fd, tmp = tempfile.mkstemp(prefix=FILE + ".", suffix=".tmp", dir=str(base))
        try:
            os.fchmod(fd, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(data, handle, indent=2, sort_keys=True)
            os.replace(tmp, str(base / FILE))
        except BaseException:
            with contextlib.suppress(OSError):
                os.unlink(tmp)
            raise
    return True


def shown(grant: Dict[str, Any], root=None) -> List[Dict[str, Any]]:
    """The rows of one connection's card: each switch, whether it is on, and why it cannot be turned on, or ""."""
    return [{"key": line["key"], **words(line, kind_of(grant)), "says": line.get("says") or words(line, kind_of(grant))["detail"], "on": on(grant.get("id"), line["key"], root),
             "cannot": "" if kind_of(grant) in line["kinds"] else not_for(line)} for line in ROWS]
