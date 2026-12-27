"""made.py: which notes a connection made, as the service itself recorded it (#994).

The mark in a note says who wrote it, and anyone who can write the file can write the mark. So a connection may edit a note only when this
record says that it made it. One JSON file for each connection, `<state folder>/made/<hash of the grant>.json`, mode 0600, written whole
through a temporary file and a rename, under a lock. An entry is written by the worker that saved the note (run_op.py), after the commit, from
what the zone's own history says the commit added: the zone, the path, the commit, and the note's `created`.

It proves something only while all of it still holds: the path is the one recorded, the commit is the last that put a file there, and
`created` is the same. So each of these is a note the connection did not make, and may only copy:

    no entry (the service stopped between the commit and the entry)     the note was renamed or moved, or put back by an undo
    an entry whose commit is not in the history                         another file stands at the old path
    a store that cannot be read, or that others could write             a connection that was revoked and connected again: a new grant

Nothing repairs an entry afterwards. Standard library only: run_op.py loads it as a script does, with this folder on its path.
"""

from __future__ import annotations

import fcntl
import json
import os
import re
import stat
import subprocess
import sys
import unicodedata
from pathlib import Path

sys.dont_write_bytecode = True

KEPT = 5000                                 # entries a connection keeps: an older note can still be copied
GRANT = re.compile(r"[0-9a-f]{12}\Z")
COMMIT = re.compile(r"[0-9a-f]{40,64}\Z")
KEYS = ("zone", "file", "commit", "created", "op")


def file_of(state, grant) -> Path:
    if not GRANT.match(str(grant)):
        raise ValueError("not a connection")
    return Path(state) / "made" / (grant + ".json")


def entries(state, grant) -> list:
    """What the connection made. Empty for a store that is missing, a link, broken, not this user's, or open to others."""
    try:
        fd = os.open(str(file_of(state, grant)), os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "r", encoding="utf-8") as f:
            st = os.fstat(f.fileno())
            if not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid() or st.st_mode & 0o077:
                return []
            data = json.load(f)
    except (OSError, ValueError):
        return []
    rows = data.get("notes") if isinstance(data, dict) else None
    if not isinstance(rows, list):
        return []
    return [r for r in rows if isinstance(r, dict) and all(isinstance(r.get(k), str) and r[k] for k in KEYS) and COMMIT.match(r["commit"])]


def commit_for(state, grant, zone, rel, created) -> str:
    """The commit in which this connection made the note at `rel` of the zone, or "". The last entry of a path is the one that counts."""
    mine = [e for e in entries(state, grant) if (e["zone"], unicodedata.normalize("NFC", e["file"])) == (zone, unicodedata.normalize("NFC", rel))]
    return mine[-1]["commit"] if mine and created and mine[-1]["created"] == created else ""


def of_operation(state, grant, op) -> dict:
    """The entry an operation wrote, or {}."""
    return next((e for e in entries(state, grant) if e["op"] == op), {})


def git(zone, *args):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_") or k in ("GIT_CONFIG_GLOBAL", "GIT_CONFIG_NOSYSTEM")}
    done = subprocess.run(["git", "-C", str(zone), "--literal-pathspecs"] + list(args), env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=60)
    return done.stdout if done.returncode == 0 else b""


def added(zone, commit) -> list:
    """The Markdown files a commit put into the zone, as its history says it."""
    cells = [x.decode("utf-8", "surrogateescape") for x in
             git(zone, "diff-tree", "--root", "--no-commit-id", "--no-renames", "--name-status", "-r", "-z", commit).split(b"\0") if x]
    return [f for how, f in zip(cells[0::2], cells[1::2]) if how == "A" and f.endswith(".md")]


def spelled(zone, rel) -> str:
    """A path that git gave, as the disk spells it (note_copies.spelled, which the service does not load): git on a Mac writes an accent as one character."""
    here, out = Path(zone), []
    for part in rel.split("/"):
        names = os.listdir(str(here)) if here.is_dir() else []
        nfc = unicodedata.normalize("NFC", part)
        out.append(part if part in names else next((n for n in names if unicodedata.normalize("NFC", n) == nfc), part))
        here = here / out[-1]
    return "/".join(out)


def add(state, grant, row) -> None:
    """One more entry of a connection, written whole under the lock."""
    path = file_of(state, grant)
    path.parent.mkdir(mode=0o700, exist_ok=True)
    os.chmod(str(path.parent), 0o700)
    lock = os.open(str(path) + ".lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX)
        rows = entries(state, grant) + [row]
        tmp = path.with_name("%s.tmp-%d" % (path.name, os.getpid()))
        fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump({"notes": rows[-KEPT:]}, f, ensure_ascii=False)
        os.replace(str(tmp), str(path))
    finally:
        os.close(lock)


def remember_file(state, rec, commit, rel, sha256) -> bool:
    """Record a file that is not a note (#1017): a mark cannot go into it, so its origin is here, in the receipt and in the commit's own words.
    Its `created` is no note's, so an entry like this never lets a connection edit anything."""
    try:
        if not COMMIT.match(str(commit)):
            return False
        add(state, rec["grant"], {"zone": rec["zone"], "file": rel, "commit": commit, "created": "file", "op": rec["id"], "sha256": sha256})
        return True
    except (OSError, ValueError, KeyError):
        return False


def remember(state, rec, commit) -> bool:
    """Record the one note that the operation's commit made. False, and nothing written, when the commit does not say which one."""
    try:
        if not COMMIT.match(str(commit)):
            return False
        zone = Path(rec["workspace"]) / "Zones" / rec["zone"]
        files = added(zone, commit)
        if len(files) != 1:
            return False
        text = git(zone, "cat-file", "blob", "%s:%s" % (commit, files[0])).decode("utf-8", "replace")
        said = re.search(r'(?m)^created: "?([^"\n]+?)"?$', text.split("\n---", 1)[0])
        if not said:
            return False
        add(state, rec["grant"], {"zone": rec["zone"], "file": spelled(zone, files[0]), "commit": commit, "created": said.group(1), "op": rec["id"]})
        return True
    except (OSError, ValueError, KeyError, subprocess.SubprocessError):
        return False
