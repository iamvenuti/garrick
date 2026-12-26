"""revise.py: what `note-copy` and `note-edit` may touch, two changes of `save` (#994).

A note is named by the id that `search` or `read` gave, never by a path. The id is looked up in what Ask's read server handed to this
connection, in the zones it reaches now: an id of a zone it does not reach is answered as one that was never given. What kind of file it is, is
said by the workspace's note_copies.py, asked as a process of its own as run_op.py asks page_action.py: the service loads none of the
workspace's code. Whether the connection made the note is made.py's record and never the note's own mark.

Every refusal here comes before anything runs, and page_action.py asks each of them again under the zone's lock, just before it writes.
Standard library only.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from . import common, made, reads, run_op

sys.dont_write_bytecode = True

VERBS = run_op.NOTE_VERBS
USE_SAVE = "%s is a change of save, in one call. prepare does not take it."
OTHER_PLACE = "That note is in another zone than this save."
WIKI = "That is not a note of a zone. A connection cannot write there. Add a note with the change instead."
CANNOT = "Garrick could not look at that note, so nothing was saved."
WRAP = "A wrap is running on that thread at the desk. Try again when it has finished."
UNSAVED = "That note has changes that are not saved to its history yet. They may be open at the desk. Try again after the next wrap, or save them first."
STALE = "The note is not the text this connection last read. Read it again, then send the change with the new text_id."
NOT_OWN = "Garrick has no record that this connection made that note, so it cannot edit it. note-copy makes a draft of it that this connection can edit."
NOT_OWN_COPY = "Garrick has no record that this connection made that draft, so it cannot edit it. The owner settles it at the Mac, on the Context tab."
A_COPY = "That note is a draft already, so it cannot be copied."
EDIT_IT = " note-edit changes it."
SETTLE_IT = " The owner settles it at the Mac, on the Context tab."
OPEN = "That note has an open draft already: \"%s\"."
OWN_OPEN = " This connection made it: note-edit changes it."
THEIR_OPEN = " Garrick has no record that this connection made it, so it cannot edit it. The owner settles it at the Mac, on the Context tab."
RAW = "That is a record, kept as it came. Add a note with what is to be corrected."        # note_copies.RAW
LONG = "That note is too long to be copied. Add a note with the change instead."
SAME_NOTE = "it changes the same note as change %d. Put both in one text, or send the second after you read the note again."


def asked(ws, request):
    """What the workspace's note_copies.py answers, or None."""
    script = Path(ws) / "System" / "status" / "note_copies.py"
    if not script.is_file():
        return None
    env = {k: os.environ[k] for k in ("PATH", "HOME", "LANG", "LC_ALL", "GIT_CONFIG_GLOBAL", "GIT_CONFIG_NOSYSTEM") if k in os.environ}
    try:
        done = subprocess.run([run_op.python(), "-I", "-B", str(script)], capture_output=True, text=True, timeout=60, env=env, cwd=str(ws),
                              input=json.dumps(request))
        return json.loads(done.stdout) if done.returncode == 0 else None
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


def linked(ws, paths) -> list:
    """For each record a result names, the words that a newer draft of it exists, or that it is one, or ""."""
    if not any(str(p).startswith("Zones/") for p in paths):
        return [""] * len(paths)
    got = asked(ws, {"workspace": str(ws), "paths": list(paths)})
    ok = isinstance(got, list) and len(got) == len(paths) and all(isinstance(x, str) for x in got)
    return [reads.inert(x) for x in got] if ok else [""] * len(paths)


def facts(ws, zone, rel, **more) -> dict:
    """note_copies.facts() of the workspace, or {"why": ...}."""
    got = asked(ws, dict(more, zone=str(Path(ws) / "Zones" / zone), file=rel))
    return got if isinstance(got, dict) and isinstance(got.get("why"), str) else {"why": CANNOT}


def mine(state, grant, zone, rel, f) -> str:
    """The commit in which this connection made the note, when the record and the zone's history agree on it, or ""."""
    commit = made.commit_for(state, grant, zone, rel, f.get("created"))
    return commit if commit and commit == f.get("added") and f.get("remote") else ""


def text_id(session, zone, path) -> str:
    """What identifies the text of a record that this connection could copy or edit, for its read to give, or ""."""
    head = "Zones/%s/" % zone
    if not path.startswith(head) or "write" not in session.classes or not session.zone_allowed(zone, True):
        return ""
    got = facts(session.workspace, zone, path[len(head):])
    return "" if got["why"] else str(got.get("sha") or "")


def thread_note(rel) -> str:
    """The thread's or the project's own note that a note belongs to: a wrap holds its lock."""
    parts = rel.split("/")
    if len(parts) > 3 and parts[1] == "Threads":
        return "%s/Threads/%s/%s.md" % (parts[0], parts[2], parts[2])
    return "%s/%s.md" % (parts[0], parts[0])


def check(w, rec) -> str:
    """Why a copy or an edit may not run now, or "". What it found is put in `rec["note"]` for the worker: the path, and for an edit the
    commit of the record. `w` is writes.Writes."""
    verb, zone, fields, state = rec["verb"], rec["zone"], rec["fields"], w.store.root.parent
    r = reads.Reads(w.session, state)
    at, path = r.handed(fields["note"])
    if at is None:
        return RAW if r.is_raw(fields["note"]) else common.NOT_GIVEN
    head = "Zones/%s/" % at
    if not path.startswith(head):
        return WIKI
    if at != zone:
        return OTHER_PLACE
    rel = path[len(head):]
    f = facts(w.ws, zone, rel, **({"text": fields["text"], "passage": fields.get("passage")} if verb == "note-edit" else {}))
    if f["why"]:
        return f["why"]
    if w.wrapping(zone, thread_note(rel), verb, {}):
        return WRAP
    if not f.get("saved"):
        return UNSAVED
    own = mine(state, w.grant, zone, rel, f)
    if verb == "note-copy":
        if f.get("copy"):
            return A_COPY + (EDIT_IT if own else SETTLE_IT)
        if f.get("open"):
            there = rel.rsplit("/", 1)[0] + "/" + f["open"]
            theirs = facts(w.ws, zone, there)
            rec["draft"] = r.hand(zone, "Zones/%s/%s" % (zone, there))                  # a field of the answer (saves.py): an id is never read out
            return OPEN % f["open"][:-3] + (OWN_OPEN if not theirs["why"] and mine(state, w.grant, zone, there, theirs) else THEIR_OPEN)
        if f.get("long"):
            return LONG
        rec["note"] = {"file": rel}
        return ""
    if not own:
        return NOT_OWN_COPY if f.get("copy") else NOT_OWN
    if f.get("sha") != fields["text_id"]:
        return STALE
    if f.get("edit"):
        return f["edit"]
    rec["note"] = {"file": rel, "made": own}
    return ""


def copy_id(w, rec) -> str:
    """An id for the draft a saved copy made, so that the connection can read it at once, or "" when it no longer may."""
    entry = made.of_operation(w.store.root.parent, rec["grant"], rec["id"])
    if not entry or not w.session.zone_allowed(rec["zone"], False):
        return ""
    return reads.Reads(w.session, w.store.root.parent).hand(rec["zone"], "Zones/%s/%s" % (entry["zone"], entry["file"]))
