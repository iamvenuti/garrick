"""true_name.py: the project or thread that a name stands for, by the name its folder has on the disk (#1029).

A chat says "acme review" of a project called "Acme Review". A Mac's disk opens that path all the same, and git does not know it. So every tool
that takes a place by its name asks here before it makes a path, a commit or a record, and works with the folder's own name from there on.

The folder's listing decides, never whether a path opens: one disk ignores capitals and another does not. The name as it was sent wins where a
folder has it letter for letter. Else one folder that differs only in capitals, or in how an accent is written, is the one that was meant. Two are a
question that names both. None is left as it was sent, and the tool says what it always said of a place that is not there. Standard library only.
"""

from __future__ import annotations

import os
import sys
import unicodedata
from pathlib import Path

sys.dont_write_bytecode = True

TWO = "More than one %s has that name: %s. Say which one, with its capitals as they are here."


def fold(name) -> str:
    """A name without its capitals and with one form of an accent."""
    plain = lambda t: unicodedata.normalize("NFC", t)
    return plain(plain(str(name)).casefold())


def folders(folder) -> list:
    """The names of the folders in a folder, as the disk has them."""
    try:
        with os.scandir(str(folder)) as entries:
            return sorted(e.name for e in entries if not e.name.startswith((".", "_")) and e.is_dir())
    except OSError:
        return []


def find(folder, name, kind) -> tuple:
    """(the name to use, "") or ("", the question)."""
    names = folders(folder)
    if name in names:
        return name, ""
    same = [n for n in names if fold(n) == fold(name)]
    return ("", TWO % (kind, " or ".join(same[:6]))) if len(same) > 1 else (same[0] if same else name, "")


def place(zone_dir, project, thread=None) -> tuple:
    """(the project, the thread, "") by their folders' names, or (None, None, the question)."""
    project, why = find(zone_dir, project, "project")
    if not why and thread:
        thread, why = find(Path(zone_dir) / project / "Threads", thread, "thread")
    return (None, None, why) if why else (project, thread, "")


def fields(zone_dir, verb, given: dict) -> tuple:
    """(the fields of a change with its places by their folders' names, "") or (None, the question). The name of what is to be made, and the new name
    of a rename, are the caller's own words and stay as they are."""
    out, why = dict(given), ""
    if "project" in out:
        project, thread, why = place(zone_dir, out["project"], out.get("thread"))
        out.update({"project": project}, **({"thread": thread} if "thread" in out else {}))
    if "target" in out and not why:
        project, thread, why = place(zone_dir, *out["target"].split("/"))
        out["target"] = "/".join(x for x in (project, thread) if x)
    if "move" in (verb, out.get("kind")) and not why:                   # the project a thread goes to
        out["to"], why = find(zone_dir, out["to"], "project")
    return (None, why) if why else (out, "")
