#!/usr/bin/env python3
"""turn_copy.py: a copy of the session's zone before each turn, and what the turn changed (#1018).

    turn_copy.py list ROOT                  what can be put back, by turn
    turn_copy.py back ROOT COPY NAME        put one file back where it was, when nothing is there now

**The copy** is one `clonefile` of the zone's whole folder, `.git` and what git leaves out included: a clone on the same disk takes no room until a file
changes, and it is made in one step. So a commit that is taken away can come back as well as a file. It is in the service's own folder, `copies/`,
mode 0700, out of the backups of Time Machine. With no copy, no turn: another disk, a file that cannot be read, more files than MOST, a folder that a cloud
service keeps in step.

**After the turn** the two are compared, by each entry's kind, size, times and mode, and only what the turn changed or took away is kept, for KEEP days.
A turn that changed nothing leaves nothing.

**Putting back** writes over nothing: a file that is there now stays, and the old one goes beside it only when the owner takes it from the copy by hand.

Standard library only: it runs on the Python macOS ships.
"""

from __future__ import annotations

import contextlib
import ctypes
import json
import os
import plistlib
import re
import shutil
import stat
import subprocess
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True

KEEP = 7 * 86400
MOST = 400_000                      # entries of a zone: past it a turn would wait too long for its copy
CLOUDS = ("Library/CloudStorage", "Library/Mobile Documents", "Dropbox", "OneDrive", "Google Drive")
COPY = re.compile(r"[0-9a-f]{16}-[0-9]{1,6}")
NAMED = 3                           # files an answer names; the rest is a number

NO_COPY = "Garrick could not make its copy of the zone before the turn, so the turn did not start. Nothing was sent."


class NoCopy(Exception):
    """Why there is no copy, for the log of a test; the chat gets NO_COPY."""


def base(root) -> Path:
    path = Path(root) / "copies"
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(str(path), 0o700)
    return path


def clone(src, dst) -> None:
    """clonefile(2), links as links. Raises OSError; never writes over anything that is there."""
    lib = ctypes.CDLL(None, use_errno=True)
    if not hasattr(lib, "clonefile"):
        raise OSError("this system has no clonefile")
    if lib.clonefile(os.fsencode(str(src)), os.fsencode(str(dst)), 1) != 0:            # 1: CLONE_NOFOLLOW
        code = ctypes.get_errno()
        raise OSError(code, os.strerror(code))


def out_of_backups(path) -> bool:
    """Keep Time Machine from taking the copies: the mark that `tmutil addexclusion` leaves on a folder, which holds for all that is in it. `tmutil` itself can
    take ten seconds to leave it, so the mark is written here and `tmutil` is asked whether it counts."""
    mark = plistlib.dumps("com.apple.backupd", fmt=plistlib.FMT_BINARY).hex()
    run = lambda *a: subprocess.run(a, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=20)
    try:
        return run("/usr/bin/xattr", "-wx", "com.apple.metadata:com_apple_backup_excludeItem", mark, str(path)).returncode == 0 \
            and b"[Excluded]" in run("/usr/bin/tmutil", "isexcluded", str(path)).stdout
    except (OSError, subprocess.SubprocessError):
        return False


def scan(folder) -> dict:
    """{name from the folder: (kind, size, time of the last change, mode, inode, time of the last change of any sort)} of all that is in it."""
    out, todo = {}, [""]
    while todo:
        at = todo.pop()
        with os.scandir(os.path.join(str(folder), at) if at else str(folder)) as rows:
            for e in rows:
                name, st = os.path.join(at, e.name) if at else e.name, e.stat(follow_symlinks=False)
                kind = "d" if stat.S_ISDIR(st.st_mode) else "l" if stat.S_ISLNK(st.st_mode) else "f"
                out[name] = (kind,) if kind == "d" else (kind, st.st_size, st.st_mtime_ns, stat.S_IMODE(st.st_mode), st.st_ino, st.st_ctime_ns)
                if kind == "d":
                    todo.append(name)
                if len(out) > MOST:
                    raise NoCopy("too many files")
    return out


def before(root, sid, n, zone_folder) -> tuple:
    """Make the copy of a turn: (its folder, what the zone held). Raises NoCopy."""
    try:
        there = base(root)
        real = os.path.realpath(str(there))
        if any("/%s" % c in real for c in CLOUDS) or os.path.realpath(str(zone_folder)).startswith(real + os.sep):
            raise NoCopy("the folder of the copies is one a cloud service keeps")
        if not (there / ".out").exists():
            if not out_of_backups(there):
                raise NoCopy("the copies could not be kept out of the backups")
            (there / ".out").touch(0o600)
        tidy(root)
        to = there / ("%s-%d" % (sid, n))
        to.mkdir(mode=0o700)
        held = scan(zone_folder)
        clone(zone_folder, to / "zone")
        got = scan(to / "zone")
        if {k: v[:3] for k, v in held.items()} != {k: v[:3] for k, v in got.items()}:
            held = scan(zone_folder)                                # the owner saved something in between: once more, and then it counts
            if {k: v[:3] for k, v in held.items() if k not in got}:
                raise NoCopy("the zone changed while it was copied")
        with os.fdopen(os.open(str(to / "about.json"), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as f:
            json.dump({"zone": str(zone_folder), "made": time.time(), "whole": True}, f)
        return to, held
    except NoCopy:
        raise
    except (OSError, ValueError) as e:
        raise NoCopy(type(e).__name__)


def one(copy, zone_folder, path) -> str:
    """Copy one file as it is now, just before an `Edit` of it, when it is not as the copy of the turn has it. "" when the old text can come back; else why not."""
    try:
        rel = os.path.relpath(str(path), str(zone_folder))
        if rel.startswith(".."):
            return "not in the zone"
        old, now = Path(copy) / "zone" / rel, os.lstat(str(path))
        if old.is_file() and not old.is_symlink():
            st = os.lstat(str(old))
            if (st.st_size, st.st_mtime_ns) == (now.st_size, now.st_mtime_ns) and old.read_bytes() == Path(path).read_bytes():
                return ""
        to = Path(copy) / "later" / str(time.time_ns()) / rel
        to.parent.mkdir(mode=0o700, parents=True)
        clone(path, to)
        return "" if to.read_bytes() == Path(path).read_bytes() else "it changed"
    except (OSError, ValueError) as e:
        return type(e).__name__


def after(copy, held, zone_folder) -> dict:
    """{new, changed, gone, links, history}: the names of what the turn left different, then drop from the copy all that is as it was. `history` says that something of
    git's own was taken away or changed there."""
    now = scan(zone_folder)
    files = lambda rows: {k: v for k, v in rows.items() if v[0] != "d"}
    a, b = files(held), files(now)
    new, gone = sorted(set(b) - set(a)), sorted(set(a) - set(b))
    changed = sorted(k for k in set(a) & set(b) if a[k] != b[k])
    git = lambda k: ".git" in Path(k).parts
    home = os.path.realpath(str(zone_folder)) + os.sep
    links = sum(1 for k, v in a.items() if v[0] == "l" and not git(k) and not os.path.realpath(str(Path(copy) / "zone" / k)
                .replace(str(Path(copy) / "zone"), str(zone_folder), 1)).startswith(home))
    prune(copy, set(changed) | set(gone))
    return {"new": [k for k in new if not git(k)], "changed": [k for k in changed if not git(k)], "gone": [k for k in gone if not git(k)],
            "links": links, "history": any(git(k) and not re.search(r"(?:^|/)(?:index|COMMIT_EDITMSG|.*\.lock)$", k) and "/logs/" not in k and "/objects/" not in k for k in gone + changed)}


def prune(copy, keep) -> None:
    """Keep of a copy only these names, and the whole copy only while it holds something."""
    copy = Path(copy)
    whole = copy / "zone"
    for at, dirs, names in os.walk(str(whole), topdown=False):
        with contextlib.suppress(OSError):
            os.chmod(at, 0o700)
        for name in names + [d for d in dirs if os.path.islink(os.path.join(at, d))]:
            path = os.path.join(at, name)
            if os.path.relpath(path, str(whole)) not in keep:
                os.unlink(path)
        with contextlib.suppress(OSError):
            if at != str(whole):
                os.rmdir(at)
    about = json.loads((copy / "about.json").read_text(encoding="utf-8"))
    (copy / "about.json").write_text(json.dumps(dict(about, whole=False)), encoding="utf-8")
    if not keep and not (copy / "later").exists():
        drop(copy)


def drop(copy) -> None:
    def force(do, path, _):
        with contextlib.suppress(OSError):
            os.chmod(os.path.dirname(path), 0o700)
            do(path)
    shutil.rmtree(str(copy), onerror=force)


def tidy(root, now=None) -> None:
    """Take away the copies older than KEEP."""
    if not (Path(root) / "copies").is_dir():
        return
    for p in base(root).iterdir():
        if COPY.fullmatch(p.name) and (now or time.time()) - p.stat().st_mtime > KEEP and (now or time.time()) - made(p) > KEEP:
            drop(p)


def made(copy) -> float:
    try:
        return float(json.loads((Path(copy) / "about.json").read_text(encoding="utf-8"))["made"])
    except (OSError, ValueError, KeyError, TypeError):
        return 0.0


def said(got, ran=False) -> str:
    """What a turn left different, in a sentence or two, for an answer. `ran` says that something ran which may have reached past the zone through a link."""
    many = lambda n, one, more: "%d %s" % (n, one if n == 1 else more)
    parts = [t for n, t in ((len(got["new"]), many(len(got["new"]), "file is new", "files are new")),
                            (len(got["changed"]), many(len(got["changed"]), "changed", "changed"))) if n]
    out = ", ".join(parts) + "." if parts else ""
    if got["gone"]:
        named = ", ".join(got["gone"][:NAMED]) + (" and %d more" % (len(got["gone"]) - NAMED) if len(got["gone"]) > NAMED else "")
        out = "%s %s gone: %s. A copy is kept for 7 days on the Mac.%s" % (len(got["gone"]), "file is" if len(got["gone"]) == 1 else "files are", named, " " + out if out else "")
    out += " The zone's git history was changed." if got["history"] else ""
    if ran and got.get("links"):
        out += " The zone has %s to %s: what is behind is not in the copy and was not compared." % (("a link", "another place") if got["links"] == 1 else ("%d links" % got["links"], "other places"))
    return out.strip()


def files(root) -> list:
    """[(copy, when, zone's folder, name)] of all that can be put back, newest first."""
    out = []
    for p in sorted((q for q in base(root).iterdir() if COPY.fullmatch(q.name)), key=made, reverse=True):
        with contextlib.suppress(OSError, ValueError, KeyError):
            zone = json.loads((p / "about.json").read_text(encoding="utf-8"))["zone"]
            out += [(p.name, made(p), zone, k) for k, v in sorted(scan(p / "zone").items()) if v[0] != "d"]
    return out


def back(root, copy, name) -> str:
    """Put one file back. "" when it is there again, else why not. Over nothing: what has that name now stays."""
    if not COPY.fullmatch(copy) or os.path.isabs(name) or ".." in Path(name).parts:
        return "There is no such copy."
    try:
        src = base(root) / copy / "zone" / name
        zone = json.loads((base(root) / copy / "about.json").read_text(encoding="utf-8"))["zone"]
        os.lstat(str(src))
        to, at = Path(zone) / name, Path(zone)
        if os.path.lexists(str(to)):
            return "Something of that name is there now, so nothing was written. The old one is in %s." % src
        for part in Path(name).parts[:-1]:
            at = at / part
            if at.is_symlink():
                return "A folder on the way is a link now, so nothing was written. The old one is in %s." % src
            at.mkdir(exist_ok=True)
        clone(src, to)
    except (OSError, ValueError, KeyError) as e:
        return "It could not be put back: %s." % type(e).__name__
    return ""


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "list":
        for row in files(sys.argv[2]):
            print("%s  %s  %s" % (row[0], time.strftime("%Y-%m-%d %H:%M", time.localtime(row[1])), os.path.join(row[2], row[3])))
        sys.exit(0)
    if len(sys.argv) == 5 and sys.argv[1] == "back":
        why = back(*sys.argv[2:])
        print(why or "Put back.")
        sys.exit(1 if why else 0)
    print(__doc__)
    sys.exit(2)
