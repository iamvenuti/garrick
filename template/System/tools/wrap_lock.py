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
good. A wrap that has its turn in the zone adds its process id, `pid`, which tells
another action that a wrap is what it waits for. The Garrick band reads the same file by the same name and the same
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
`.wrap-<eight random letters and digits>.json` in the folder of the note it is about, and the tool
removes it as soon as it has read it (`take_request`). In that folder it has
its zone's walls; in System/generated/ every zone's sessions could read it, so
one that lies anywhere else is refused, and removed. So is a name that two
sessions could choose at once.
"""

from __future__ import annotations

import argparse
import contextlib
import datetime
import json
import os
import re
import stat
import subprocess
import sys
import time
import unicodedata
from pathlib import Path
from typing import Dict, List, Optional, Tuple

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


def has_turn(root: Path, note: str) -> None:
    """The wrap of `note`, this process, has its turn in the zone: its id goes into the lock, whoever took that, for `wraps_in()`. The rest
    stays as it was, and a lock that is not there is not made."""
    path = lock_path(root, note)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        data["pid"] = os.getpid()
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(json.dumps(data) + "\n", encoding="utf-8")
        os.replace(str(tmp), str(path))
    except (OSError, ValueError, TypeError):
        pass


def alive(pid) -> bool:
    """Whether `pid` is a process of this user that runs."""
    if not isinstance(pid, int) or isinstance(pid, bool) or pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except (OSError, OverflowError):
        return False
    return True


def wraps_in(root: Path, zone: str) -> List[str]:
    """The notes of `zone` whose wrap has its turn now, by their locks. One with no process id, or the id of a process that is gone, is
    none: the band holds it while the session writes its words, or the wrap waits, or it was killed."""
    found = []
    try:
        for path in sorted(root.joinpath(*FOLDER).glob("wrap-*.lock")):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                note = str(data["note"])
            except (OSError, ValueError, KeyError, TypeError):
                continue
            if note.split("/")[:2] == ["Zones", zone] and running(path) and alive(data.get("pid")):
                found.append(note)
    except OSError:
        pass
    return found


def busy_words(zone: Path) -> str:
    """Why an action in `zone`, a zone's folder, could not have its turn: a wrap where a wrap's own lock says so, else another action."""
    zone = Path(zone).resolve()
    if zone.parent.name == "Zones" and wraps_in(zone.parent.parent, zone.name):
        return "a wrap is running in %s, and nothing was changed" % zone.name
    return "another action in %s is still running" % zone.name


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

REQUEST = re.compile(r"\.wrap-[A-Za-z0-9]{8,32}\.json")             # the name a call may use
TAKEN = re.compile(r"\.wrap-[A-Za-z0-9]{8,32}-taken-\d+\.json")    # the name it has while the tool reads it
FORM = re.compile(r"\.wrap-[A-Za-z0-9-]{1,64}\.json")               # any name of the kind, a short or a printed one too
SERIES = ("01234567890123456789", "abcdefghijklmnopqrstuvwxyz", "a1b2c3d4e5f6g7h8i9", "1a2b3c4d5e6f7g8h9i")
# Every key that wrap.py (ALLOWED) or a checkpoint (operations.py) takes: a test holds the three alike.
REQUEST_KEYS = frozenset(("zone", "project", "thread", "resume", "entry", "message", "todo", "next", "checkpoint", "memory", "lock",
                          "verb", "base", "prev", "items", "drop", "read"))
NOT_SAVED = ", so nothing was saved: write a new one and run the command again with it"
OLD_REQUEST = "the request file is more than ten minutes old, so it may be an earlier one" + NOT_SAVED
WEAK_REQUEST = ("the request file has a name that another session could choose too; use eight letters and digits of your own, new for each call; this file is removed, so there is nothing to rename"
                + NOT_SAVED)
PLACE_REQUEST = "the request file is not in the folder of a thread's or a project's note of this workspace" + NOT_SAVED
GONE_REQUEST = "another call has already taken the request file" + NOT_SAVED


def weak_name(name: str) -> bool:
    """Whether two sessions could choose this name at once: shorter than eight characters, few different ones, or a series."""
    if not REQUEST.fullmatch(name):
        return True
    word = name[len(".wrap-"):-len(".json")].lower()
    return len(set(word)) < 5 or any(word[:8] in s or word[:8] in s[::-1] for s in SERIES)


def request_file(stream) -> Optional[Tuple[Path, os.stat_result]]:
    """(the path, what is open) where a file with a request file's kind of name is behind `stream`; None for a pipe, a here-document
    and every other file. The path is the one the system has for the open file, so a link does not hide the name."""
    try:
        fd = stream.fileno()
        opened = os.fstat(fd)
        if not stat.S_ISREG(opened.st_mode):
            return None
        if sys.platform == "darwin":
            named = fcntl.fcntl(fd, getattr(fcntl, "F_GETPATH", 50), bytes(1024)).split(b"\0", 1)[0]
            path = Path(os.fsdecode(named))
        else:
            name = os.readlink("/proc/self/fd/%d" % fd)
            path = Path(name[:-len(" (deleted)")] if name.endswith(" (deleted)") else name)
        return (path, opened) if FORM.fullmatch(path.name) else None
    except (AttributeError, OSError, ValueError):
        return None


def request_place(root: Path, path: Path) -> Tuple[Optional[Path], bool]:
    """(the folder of the note `path` lies beside, as Zones/<Zone>/..., or None; whether it lies in the workspace at all).
    A zone's folder may be a link: what it leads to is that zone."""
    try:
        here, zones = path.parent.resolve(), sorted(p for p in (root / "Zones").iterdir() if p.is_dir())
        for zone in zones:
            real = zone.resolve()
            if real not in here.parents:
                continue
            parts = here.relative_to(real).parts
            if (len(parts) == 1 or (len(parts) == 3 and parts[1] == "Threads")) and (here / (here.name + ".md")).is_file():
                return zone.joinpath(*parts), True
            return None, True
        return None, root.resolve() in (here, *here.parents)
    except OSError:
        return None, False


def claim(path: Path, opened: os.stat_result) -> Optional[Path]:
    """Take the file out of every other call's reach, by a rename that one call alone can make: its new path, or None where another
    call has it, or a newer file stands under its name by now, which is put back."""
    taken = path.with_name("%s-taken-%d.json" % (path.name[:-len(".json")], os.getpid()))
    try:
        if TAKEN.fullmatch(path.name) or not os.path.samestat(os.lstat(path), opened):
            return None
        os.rename(path, taken)
        if os.path.samestat(os.lstat(taken), opened):
            return taken
        os.link(taken, path)                    # refuses where a file stands there again
        taken.unlink()
    except OSError:
        pass
    return None


def take_request(root: Path, stream) -> Tuple[str, Optional[Path], str]:
    """(the text on `stream`, the folder of the request file it came from, why it may not be used, which comes before the text). A request file is taken by one
    call and removed here, whatever comes after, so no other can save its words. Any other input is only read."""
    found = request_file(stream)
    if found is None:
        return stream.read(), None, ""
    path, opened = found
    folder, inside = request_place(root, path)
    if not inside:                              # not this workspace's to remove
        return "", None, PLACE_REQUEST
    if opened.st_nlink > 1:                     # a second name: the words would stay in reach
        return "", None, "the request file has a second name" + NOT_SAVED
    if folder is None:                          # not claimed: no claimed file can be left where nothing sweeps
        with contextlib.suppress(OSError, ValueError):      # words that do not read are not known to be a request: the file stays
            if is_request(json.loads(stream.read())) and not tracked(path) and os.path.samestat(os.lstat(path), opened):
                path.unlink()
        return "", None, PLACE_REQUEST
    taken = claim(path, opened)
    if taken is None:
        return "", None, GONE_REQUEST
    text, why = "", ""
    try:
        text = stream.read()
    finally:                                    # text that does not read is removed too
        try:
            os.truncate(taken, 0)               # a call that opened it before the rename reads nothing
            taken.unlink()
        except OSError:
            why = "the request file could not be removed, so nothing was saved: remove it, then run the command again with a new one"
        with contextlib.suppress(OSError):
            sweep_requests(folder)
    if not why and weak_name(path.name):
        why = WEAK_REQUEST
    elif not why and abs(time.time() - opened.st_mtime) >= MAX_AGE:
        why = OLD_REQUEST
    return text, folder, why


def drop_request(root: Path, stream) -> None:
    """Remove the request file behind `stream` when the call is refused before it reads: its words are not left there."""
    if request_file(stream) is not None:
        with contextlib.suppress(OSError, ValueError):
            take_request(root, stream)


def tracked(path: Path) -> bool:
    """Whether git keeps this file. True where git does not answer: a file it may keep is not removed.
    In no repository at all there is nothing that keeps it."""
    if not any(os.path.lexists(p / ".git") for p in path.absolute().parents):
        return False
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    try:
        done = subprocess.run(["git", "-C", str(path.parent), "ls-files", "-z", "--", ":(literal)" + path.name], capture_output=True, env=env,
                              stdin=subprocess.DEVNULL, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return True
    return done.returncode != 0 or bool(done.stdout)


def is_request(data) -> bool:
    """Whether what a file holds is a wrap's or a checkpoint's request, by its keys."""
    return isinstance(data, dict) and {"zone", "project"} <= set(data) <= REQUEST_KEYS


def leftover(path: Path) -> str:
    """What a file that no call was handed is: "old", a request that no call may use any more, the only kind that is ever removed;
    "young", one that a session may be about to use; "broken", an old one whose words do not read, which stays and is named; or ""
    for any other file, the user's own with such a name too: `settings` is a name that a request may have."""
    base = re.sub(r"-taken-\d+(?=\.json$)", "", path.name) if TAKEN.fullmatch(path.name) else path.name
    if weak_name(base):
        return ""
    try:
        st = os.lstat(path)
        if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or tracked(path):
            return ""
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            data = None
    except OSError:
        return ""
    if data is not None and not is_request(data):
        return ""
    if abs(time.time() - st.st_mtime) < MAX_AGE:
        return "young"
    return "old" if data is not None else "broken"


def requests_under(folder: Path) -> Dict[str, list]:
    """The request files under `folder` by what they are: old, young and broken, as leftover() says."""
    found = {"old": [], "young": [], "broken": []}
    for top, _, names in os.walk(str(folder)):
        for name in sorted(names):
            kind = leftover(Path(top) / name) if FORM.fullmatch(name) else ""
            if kind:
                found[kind].append(Path(top) / name)
    return found


def sweep_requests(folder: Path) -> list:
    """Remove the old request files beside a note: a session still at work with its own, newer file loses nothing. The names
    of the broken ones, which stay for the user to look at."""
    broken = []
    for name in sorted(os.listdir(folder)):
        path = Path(folder) / name
        kind = leftover(path) if FORM.fullmatch(name) else ""
        if kind == "old":
            with contextlib.suppress(OSError):
                path.unlink()
        elif kind == "broken":
            broken.append(name)
    return broken


def folder_ids(path: Path) -> set:
    """`path` and every folder above it, as the disk knows them: a link, `..` or another case of a letter makes no other folder."""
    real = path.resolve(strict=True)
    return {(st.st_dev, st.st_ino) for st in (os.stat(p) for p in (real, *real.parents))}


def crossing(root: Path, zone) -> str:
    """Why words from the current folder may not go into `zone` of the workspace `root`, or "". A session in a walled zone writes
    in that zone alone; a zone whose flag cannot be read is walled. The current folder is looked for in `root`'s zones and in those
    of each workspace it lies in, so another `root` is no way round. From a workspace's root, System/ and an open zone all go."""
    if not isinstance(zone, str) or not zone:
        return ""                               # the call fails on it by itself
    import garrick_lib as gl                    # here, not above: the lock itself needs none of it
    try:
        here = Path.cwd().resolve(strict=True)
        inside = folder_ids(here)
        names = [p for p in (Path(root) / "Zones").iterdir() if p.is_dir()] if (Path(root) / "Zones").is_dir() else []
        named = Path(root) / "Zones" / zone     # as the wrap finds it, then as scaffold.py does
        target = next((p for p in names if named.is_dir() and os.path.samefile(p, named)), None) \
            or next((p for p in names if p.name.casefold() == zone.strip().casefold()), None)
        around = folder_ids(target) if target else set()
        for space in dict.fromkeys([Path(root).resolve(), *(p for p in (here, *here.parents) if (p / "System").is_dir())]):
            for own in sorted((space / "Zones").iterdir()) if (space / "Zones").is_dir() else ():
                if not own.is_dir():
                    continue
                st = os.stat(own)
                if (st.st_dev, st.st_ino) not in inside or (st.st_dev, st.st_ino) in around:
                    continue                    # not in this zone, or the words stay in it
                try:
                    walled = gl.walled(gl.load_context(space), own.name)
                except (OSError, ValueError):
                    walled = True
                if walled:
                    other = target.name if target else "another zone"
                    return ("this ran in the folder of %s, a walled zone, and it names %s, so nothing was saved: run it from the workspace's own folder or from a session in %s"
                            % (own.name, other if target is None or other != own.name else "%s of another workspace" % other,
                               "that zone" if target is None or other == own.name else other))
    except (OSError, RuntimeError, ValueError):
        return "the folder this ran in cannot be read, so its zone is not known and nothing was saved: run it from the workspace's own folder"
    return ""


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
