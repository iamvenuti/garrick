"""recent.py: what this connection really changed, from Garrick's own record (#1020): `status` with no id.

It reads the operation records that writes.py keeps for seven days, and never the chat: an assistant that says "saved" of something it did not send
finds nothing here. The last MOST changes in the zone this chat works in, each with its kind, where, when, and whether it was saved, undone or not saved.
Of the other zones the connection still holds it says at most that there are changes, with no place and no number. Of a zone it holds no more, and
of any other connection, nothing.

A change of a new kind that is kept as an operation needs one row in KINDS and, for its place, a branch in `where_of`. `line()` writes every line.
Standard library only.
"""

from __future__ import annotations

import datetime
import os
import re
import subprocess
import sys

from .lifecycle import EXPIRED

sys.dont_write_bytecode = True

MOST = 10
DAYS = 7                                        # writes.DONE_KEEP, which a test holds this to
KINDS = {
    "note-add": "a note", "note-copy": "a draft copy of a note", "note-edit": "a change to a note",
    "todo-add": "a to-do added", "todo-done": "a to-do ticked", "todo-undo": "a to-do opened again", "todo-date": "a to-do's date",
    "todo-edit": "a to-do's words", "todo-retire": "a to-do retired",
    "park": "a park", "wake": "a wake", "checkpoint": "a checkpoint", "wrap": "a wrap",
    "new-project": "a new project", "new-thread": "a new thread", "rename": "a rename", "move": "a move", "undo": "an undo",
    "save-file": "a file",
}
STATES = {"saved": "saved", "undone": "saved, then undone", "refused": "not saved", "failed": "not saved", "running": "still running",
          "unknown": "may or may not be saved: check it at the Mac"}
HEAD = "Garrick's own record of what this connection changed in %s. It goes back %d days, to %s, and nothing older is kept."
NONE = "It holds no change in that time."
MANY = " These are the last %d; there are more."
ELSEWHERE = "This connection also has changes in another zone."
LEFT_OUT = "What was refused before it ran is not in the record. A change that is not in it was not saved by this connection in that time."


def line(when: float, kind: str, where: str, state: str) -> str:
    """One change as the answer says it: when, what kind, where, and what became of it. `kind` is a verb of KINDS, `state` a key of STATES."""
    parts = [datetime.datetime.fromtimestamp(when).strftime("%Y-%m-%d %H:%M"), KINDS.get(kind, str(kind)), " ".join(str(where).split()), STATES.get(state, "not known")]
    return " | ".join(p for p in parts if p)


def where_of(verb: str, f: dict, file: str = "") -> str:
    """The place of a change, from its fields: names the connection sent itself, kept with the record. Never the words of a note or a line.
    Nothing of a rename or a move: what a preview showed is not kept once there is a receipt, and the receipt names both places (`place_said`)."""
    if file:                                                                    # a note known by its id: the folder it lies in
        bits = file.split("/")
        return "/".join((bits[0], bits[2])) if len(bits) > 3 and bits[1] == "Threads" else bits[0]
    if verb in ("undo", "rename", "move"):
        return ""
    place = [f.get("project"), f.get("thread")]
    if verb == "new-project":
        place = [f.get("name")]
    elif verb == "new-thread":
        place = [f.get("project"), f.get("name")]
    elif verb == "save-file":                                                   # the folders from the zone down, as files_in.py keeps them
        place = [p for n, p in enumerate(f.get("place") or ()) if n != 1]
    elif verb.startswith("todo-"):
        place = [f.get("target") or "the Todo list"]
    return "/".join(str(p) for p in place if isinstance(p, str) and p)


def place_said(rec: dict) -> str:
    """The place of a change that is listed: the one kept with it, or for a rename and a move the first sentence of the receipt."""
    said = str((rec.get("receipt") or {}).get("say") or "") if rec.get("verb") in ("rename", "move") and rec.get("state") == "saved" else ""
    return str(rec.get("where") or "") or said.split(". ")[0].rstrip(".")[:200]


def folder_of(session, zone: str) -> str:
    """The marker of the folder that a zone is now, as the connection holds it, or "" where it holds none."""
    return next((str(h[3]) for h in getattr(session, "held", ()) if h[0].casefold() == str(zone).casefold()), "")


def undone(repo, since: float) -> set:
    """The commits of a zone that were taken back, here or at the Mac, by the reverts in its history. An undo that was itself undone took nothing back."""
    try:
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_") or k.startswith("GIT_CONFIG_")}
        done = subprocess.run(["git", "-C", str(repo), "log", "--since=@%d" % int(since), "--grep=^This reverts commit", "--format=%H%x00%B%x01"],
                              capture_output=True, text=True, timeout=30, env=env)
    except (OSError, subprocess.SubprocessError):
        return set()
    gone = set()
    for one in done.stdout.split("\x01") if done.returncode == 0 else []:                 # newest first, so a revert that was taken back is known before it is read
        sha, _, body = one.strip().partition("\0")
        found = re.search(r"(?m)^This reverts commit ([0-9a-f]{40})", body)
        if found and sha not in gone:
            gone.add(found.group(1))
    return gone


def answer(w, now: float) -> dict:
    """`status` with no id. `w` is the Writes of this call."""
    here, names = w.session.zone, {n.casefold() for n in w.session.names()}
    mine, elsewhere = [], False
    for rec in w.store.all():
        if rec.get("grant") != w.grant or rec.get("state") not in STATES or (rec.get("receipt") or {}).get("say") == EXPIRED:
            continue
        zone = str(rec.get("zone") or "")
        when = float(rec.get("finished") or rec.get("started") or rec.get("created") or 0)
        if zone.casefold() not in names or (rec.get("folder") or folder_of(w.session, zone)) != folder_of(w.session, zone) or when < now - DAYS * 86400:
            continue
        if zone.casefold() != here.casefold() or w.of_another_zone(rec):
            elsewhere = True
        else:
            mine.append((when, rec))
    mine.sort(key=lambda m: m[0], reverse=True)
    since = now - DAYS * 86400
    gone = undone(w.ws / "Zones" / here, since) if mine else set()
    rows = []
    for when, rec in mine[:MOST]:
        now_is = w.look(rec["id"]) if rec["state"] == "running" else dict(rec.get("receipt") or {}, state=rec["state"])      # a look settles one whose worker is gone
        state, commit = str(now_is.get("state") or "unknown"), str(now_is.get("commit") or "")
        if state == "saved" and len(commit) >= 7 and any(sha.startswith(commit) for sha in gone):
            state = "undone"
        rows.append(line(when, str(rec.get("verb") or ""), place_said(rec), state))
    head = HEAD % (here, DAYS, datetime.date.fromtimestamp(since).isoformat()) + (MANY % MOST if len(mine) > MOST else "")
    out = [head] + (rows or [NONE]) + ([ELSEWHERE] if elsewhere else []) + [LEFT_OUT]
    return {"text": "\n".join(out)}
