"""file_reach.py: what every way a whole file takes in or out asks, each time (#1017, #951).

The service, its links and the process that writes a file (file_save.py) ask here. Nothing is remembered between two askings: a revoke, a
pause, a zone or its reading or writing turned off, and the switch for files turned off each count at once, and anything that cannot be read
is a no. Standard library only: file_save.py runs on the Python macOS ships, with this folder on its path.
"""

from __future__ import annotations

import importlib.util
import os
import re
import sys
import unicodedata
from pathlib import Path

sys.dont_write_bytecode = True

SWITCH = "files"
ENDINGS = (".xlsx", ".docx", ".pptx", ".png", ".jpg", ".jpeg", ".csv", ".txt")                # file_check.KINDS, held equal by a test
OFF = "Files are off for this connection. The owner turns them on in Settings, on this connection's card."
BAD_NAME = "That is not a name a file can have. Give the file's own name with its ending, such as Quote.xlsx, and no folder."
BAD_ENDING = "That kind of file cannot be saved. The name ends in .xlsx, .docx, .pptx, .png, .jpg, .csv or .txt."
PDF = "A PDF cannot be saved this way yet. Put it in the project's folder at the Mac."                 # file_check.PDF, held equal by a test
RULES_NAME = "That is the name of a file an assistant takes its instructions from, so it cannot be saved."
VERB = "save-file"                  # a save as an operation, and how it may end: what file_save.py and files_in.py both say. The service never imports file_save.py
OPEN = ("running", "unknown")       # `unknown` is what `status` says of a save whose process is gone, before it was settled
DENIED = "This connection may not save a file there any more, so nothing was saved."
FULL = "The disk is full, so nothing was saved."
NOT_WRITTEN = "The file could not be written, so nothing was saved."
OF_AN_ASSISTANT = ("claude", "agents", "skill", "gemini", "copilot-instructions")


def extra(name: str):
    """A module of the extra beside this folder, one copy for the process, as service.py's own `_sib` keeps it."""
    key = "garrick_remote_" + name
    mod = sys.modules.get(key)
    if mod is None:
        spec = importlib.util.spec_from_file_location(key, str(Path(__file__).resolve().parent.parent / (name + ".py")))
        mod = importlib.util.module_from_spec(spec)
        sys.modules[key] = mod
        try:
            spec.loader.exec_module(mod)
        except BaseException:
            sys.modules.pop(key, None)
            raise
    return mod


def switched_on(grant_id) -> bool:
    """Whether the owner turned files on for this connection. A switch that cannot be read is off."""
    try:
        return extra("switches").on(str(grant_id), SWITCH) is True
    except Exception:
        return False


def kept_now(grant_id) -> tuple:
    """Which settings file and which file of switches are kept at this moment, by their number on the disk and the time they were written, and how often a zone of
    this connection was set (`zone_changes` in its record; 0 where nothing was counted yet). Each change of the owner's makes this another, so a pause, or a zone that was
    off, that was over before anybody looked still shows here: what was made before it is not from now."""
    home, out = extra("state").home(), []
    for name in (extra("state").SETTINGS_FILE, extra("switches").FILE):
        try:
            at = os.stat(str(home / name))
            out.append((at.st_ino, at.st_mtime_ns, at.st_ctime_ns))
        except FileNotFoundError:
            out.append(None)
    return (*out, (extra("store").get_grant(str(grant_id)) or {}).get("zone_changes") or 0)


def session_now(ws, grant_id, classes, handle):
    """The Session of the chat a handle belongs to, as the owner's settings stand at this moment, or None."""
    try:
        state = extra("state")
        if state.settings()["status"] != "on" or state.host_refusal(Path(ws)):
            return None
        return extra("context").session_for(Path(ws), str(grant_id), classes).at(handle)
    except Exception:
        return None


def may(session, zone, write: bool) -> bool:
    """Whether this chat may take a file out of a zone, or put one in. Putting one in needs both: the place is found as `list_files` finds it."""
    try:
        if session is None or not session.zone_allowed(zone, False) or not switched_on(session.grant_id):
            return False
        return not write or (getattr(session, "kind", "") != "reader" and "write" in session.classes and bool(session.zone_allowed(zone, True)))
    except Exception:
        return False


def clean_name(ws, given) -> tuple:
    """(the name a file gets, "") or ("", why it cannot have one). Cleaned as a note's name is: no character a folder cannot hold, one form of
    an accent, never hidden, never the name of an instruction file. A name with a folder in it is refused and not cut."""
    text = unicodedata.normalize("NFC", given) if isinstance(given, str) else ""
    if not text.strip() or len(text) > 1000 or "/" in text or "\\" in text or "\0" in text:
        return "", BAD_NAME
    text = "".join(" " if unicodedata.category(c) in ("Cc", "Zl", "Zp") else "" if unicodedata.category(c)[0] == "C" else c for c in text)
    text = " ".join(re.sub(r'[:*?"<>|]+', " ", text).split()).strip(" .").lstrip("._~$ ")
    stem, ending = os.path.splitext(text)
    if ending.lower() not in ENDINGS:
        return "", PDF if ending.lower() == ".pdf" else BAD_ENDING
    stem = stem.strip(" .")[:80]
    while len(stem.encode("utf-8")) > 200:
        stem = stem[:-1]
    stem = stem.strip(" .")
    lib = extra("context")._lib(Path(ws))
    if not stem or lib is None:
        return "", BAD_NAME
    if lib.is_instruction_name(stem + ending) or unicodedata.normalize("NFKC", stem).casefold().split(".")[0].strip() in OF_AN_ASSISTANT:
        return "", RULES_NAME
    name = unicodedata.normalize("NFC", stem + ending)
    return (name, "") if lib.is_path_safe(name)[0] else ("", BAD_NAME)
