#!/usr/bin/env python3
"""The lock a running wrap holds, so the band can show it and a second wrap cannot start.

    python3 System/tools/wrap_lock.py start Zones/Work/Acme/Threads/Pricing/Pricing.md
    python3 System/tools/wrap_lock.py end   Zones/Work/Acme/Threads/Pricing/Pricing.md
    python3 System/tools/wrap_lock.py status Zones/Work/Acme/Threads/Pricing/Pricing.md

The wrap in the threads skill runs `start` before its steps and releases the
lock after them, whatever happened in between: `end` when its commit succeeded,
`end --abandon` when it did not. The lock is one small file in
System/generated/, `wrap-<the note's path, with / as __>.lock`, holding the
note's path and the time it was taken. A lock older than ten minutes counts as
gone: a wrap that died leaves one behind, and it must not block the thread for
good. The Garrick band reads the same file by the same name and the same
ten minutes; it asks no model.

`end` also writes the time the wrap finished, beside the lock:
`wrap-<the note's path, with / as __>.done`, holding the note's path and that
time. The band compares it with the start of the session's last turn, and
Close reads the same record, so a note written by any other route is never
taken for a wrap that ran. `end --abandon` removes the lock and writes none,
and leaves an earlier record as it was: for a wrap that never began, was
refused, failed or was interrupted. Releasing the lock is not a claim that the
wrap succeeded; only `end` without `--abandon` is, and the wrap makes it only
after its commit.

`start` prints `locked` and exits 0, or says that a wrap of this note is
already running and exits 1. `end` removes the lock, writes the record, and
exits 0 when there is no lock. `status` prints `running` or `idle`. Standard
library only.

The request file is here too, for the two tools that take their words on
standard input, `wrap.py` and `scaffold.py checkpoint`: the assistant writes
`.wrap-<random>.json` in the folder of the note it is about, and the tool
removes it as soon as it has read it (`take_request`). In that folder it has
its zone's walls; in System/generated/ every zone's sessions could read it.
"""

from __future__ import annotations

import argparse
import contextlib
import datetime
import json
import os
import re
import stat
import sys
import time
import unicodedata
from pathlib import Path
from typing import Optional, Tuple

try:
    import fcntl
except ImportError:             # not on Windows
    fcntl = None

sys.dont_write_bytecode = True

MAX_AGE = 600        # seconds: a lock older than this counts as gone
FOLDER = ("System", "generated")


def root_of(given: Optional[str]) -> Path:
    """The workspace: the one given, else the one this script sits in."""
    return Path(given).resolve() if given else Path(__file__).resolve().parents[2]


def lock_name(note: str) -> str:
    """The lock's file name for a note given by its path from the workspace root."""
    return "wrap-%s.lock" % note.strip("/").replace("/", "__")


def done_name(note: str) -> str:
    """The name of the record a finished wrap leaves, beside the lock."""
    return "wrap-%s.done" % note.strip("/").replace("/", "__")


def done_path(root: Path, note: str) -> Path:
    return lock_path(root, note).with_name(done_name(note))


def lock_path(root: Path, note: str) -> Path:
    clean = note.strip("/")
    parts = Path(clean).parts
    if not clean.endswith(".md") or ".." in parts or not parts or parts[0] != "Zones":
        raise ValueError("%s is not a thread note under Zones/" % note)
    return root.joinpath(*FOLDER) / lock_name(clean)


def started(path: Path) -> Optional[float]:
    """When the lock was taken, as seconds since the epoch; None when it does
    not read. The file's own modification time stands in for a file that holds
    no time, so a hand-made lock still expires."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        stamp = datetime.datetime.strptime(data["started"], "%Y-%m-%dT%H:%M:%SZ")
        return stamp.replace(tzinfo=datetime.timezone.utc).timestamp()
    except (OSError, ValueError, KeyError, TypeError):
        try:
            return path.stat().st_mtime
        except OSError:
            return None


def running(path: Path, now: Optional[float] = None) -> bool:
    """A lock that is there and younger than ten minutes."""
    taken = started(path)
    if taken is None:
        return False
    return abs((time.time() if now is None else now) - taken) < MAX_AGE     # one dated far ahead counts as gone, as in the band


def start(root: Path, note: str, now: Optional[float] = None) -> bool:
    """Take the lock. False when a wrap of this note is already running."""
    path = lock_path(root, note)
    path.parent.mkdir(parents=True, exist_ok=True)
    with serial(path.parent):
        return take(path, note, now)


@contextlib.contextmanager
def serial(folder: Path):
    """One start at a time on this machine, so that two starters which both see
    a dead lock cannot each clear it and each take it."""
    if fcntl is None:
        yield
        return
    fd = os.open(str(folder / ".wrap-start.lock"), os.O_RDWR | os.O_CREAT, 0o644)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def take(path: Path, note: str, now: Optional[float]) -> bool:
    if path.exists():
        if running(path, now):
            return False
        path.unlink()                       # a wrap that died
    when = datetime.datetime.fromtimestamp(time.time() if now is None else now, datetime.timezone.utc)
    body = json.dumps({"note": note.strip("/"), "started": when.strftime("%Y-%m-%dT%H:%M:%SZ")}) + "\n"
    try:
        fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    except FileExistsError:
        return False                        # another wrap took it a moment ago
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(body)
    return True


def finished(path: Path) -> Optional[float]:
    """When the wrap finished, as seconds since the epoch; None when there is
    no record or it does not read."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        stamp = datetime.datetime.strptime(data["finished"], "%Y-%m-%dT%H:%M:%S.%fZ")
        return stamp.replace(tzinfo=datetime.timezone.utc).timestamp()
    except (OSError, ValueError, KeyError, TypeError):
        return None


def end(root: Path, note: str, now: Optional[float] = None, abandon: bool = False) -> None:
    """Remove the lock and record when the wrap finished. `abandon` records nothing
    and leaves an earlier record as it was."""
    lock = lock_path(root, note)
    if not abandon:
        when = datetime.datetime.fromtimestamp(time.time() if now is None else now, datetime.timezone.utc)
        body = json.dumps({"note": note.strip("/"), "finished": when.strftime("%Y-%m-%dT%H:%M:%S.") + "%03dZ" % (when.microsecond // 1000)}) + "\n"
        lock.parent.mkdir(parents=True, exist_ok=True)
        done = done_path(root, note)
        tmp = done.with_name(done.name + ".tmp")
        tmp.write_text(body, encoding="utf-8")
        os.replace(str(tmp), str(done))
    try:
        lock.unlink()
    except FileNotFoundError:
        pass


# ---------------------------------------------------------------------------
# The request file

REQUEST = re.compile(r"\.wrap-[A-Za-z0-9]{4,32}\.json")
OLD_REQUEST = ("the request file is more than ten minutes old, so it may be an earlier one, and nothing was saved: "
               "write a new one and run the command again")


def request_path(root: Path, stream) -> Optional[Path]:
    """The request file behind `stream`, or None for a pipe, a here-document and every other file. It is a regular file
    with one name, `.wrap-<random>.json`, directly in the folder of a thread's or a project's note in this workspace."""
    try:
        fd = stream.fileno()
        opened = os.fstat(fd)
        if not stat.S_ISREG(opened.st_mode) or opened.st_nlink != 1:
            return None
        if sys.platform == "darwin":
            named = fcntl.fcntl(fd, getattr(fcntl, "F_GETPATH", 50), bytes(1024)).split(b"\0", 1)[0]
            path = Path(os.fsdecode(named))
        else:
            path = Path(os.readlink("/proc/self/fd/%d" % fd))
        if not REQUEST.fullmatch(path.name) or not os.path.samestat(os.lstat(path), opened):
            return None
        folder = path.parent
        up = 4 if folder.parent.name == "Threads" else 2        # <Zone>/<Project>/Threads/<Thread>, or <Zone>/<Project>
        zones = folder.parents[up - 1]
        if zones.name != "Zones" or not os.path.samefile(zones.parent, root) or not (folder / (folder.name + ".md")).is_file():
            return None
        return path
    except (AttributeError, IndexError, OSError, ValueError):
        return None


def take_request(root: Path, stream) -> Tuple[str, Optional[Path], str]:
    """(the text on `stream`, the folder of the request file it came from, why it may not be used). The file is removed
    here, whatever comes after, so no later call can read it again. A stream with no request file behind it is only read."""
    path = request_path(root, stream)
    if path is None:
        return stream.read(), None, ""
    why = ""
    try:
        text = stream.read()
    finally:                                    # text that does not read is removed too
        try:
            old = abs(time.time() - path.stat().st_mtime) >= MAX_AGE
            path.unlink()
            why = OLD_REQUEST if old else ""
        except OSError:
            why = "the request file could not be removed, so nothing was saved: remove it, then run the command again with a new one"
        sweep_requests(path.parent)
    return text, path.parent, why


def sweep_requests(folder: Path) -> None:
    """Remove the request files in `folder` that no call may use any more: one older than ten minutes is refused, so
    a session still at work with its own, newer file loses nothing."""
    try:
        for p in folder.glob(".wrap-*.json"):
            st = os.lstat(p)
            if REQUEST.fullmatch(p.name) and stat.S_ISREG(st.st_mode) and st.st_nlink == 1 and abs(time.time() - st.st_mtime) >= MAX_AGE:
                p.unlink()
    except OSError:
        pass


def request_elsewhere(folder: Optional[Path], names) -> str:
    """Why a request file may not speak for the piece of work it names, or "": it lies in the named thread's folder, or in
    the named project's. `names` is the request's own (zone, project, thread or None)."""
    if folder is None:
        return ""
    zone, project, thread = names
    parts = folder.parts[-4:] if folder.parent.name == "Threads" else folder.parts[-2:]
    allowed = [(zone, project)] + ([(zone, project, "Threads", thread)] if thread else [])
    fold = lambda t: tuple(unicodedata.normalize("NFC", str(p)).casefold() for p in t)
    if fold(parts) in [fold(a) for a in allowed]:
        return ""
    return "the request file is in the folder of other work than the one it names, so nothing was saved"


def main(argv: Optional[list] = None) -> int:
    ap = argparse.ArgumentParser(description="The lock a running wrap holds.")
    ap.add_argument("verb", choices=("start", "end", "status"))
    ap.add_argument("note", help="the thread note, by its path from the workspace root")
    ap.add_argument("--abandon", action="store_true", help="with end: remove the lock and record no finish time")
    ap.add_argument("--root", help="the workspace (default: the one this script sits in)")
    a = ap.parse_args(argv)
    root = root_of(a.root)
    try:
        if a.verb == "start":
            if not start(root, a.note):
                print("A wrap of %s is already running." % a.note, file=sys.stderr)
                return 1
            print("locked")
        elif a.verb == "end":
            end(root, a.note, abandon=a.abandon)
            print("unlocked")
        else:
            print("running" if running(lock_path(root, a.note)) else "idle")
    except (ValueError, OSError) as exc:
        print(exc, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
