#!/usr/bin/env python3
"""turn_look.py: a `grep -r` of a session that Garrick drives, over a list of files that Garrick made (#1095).

    turn_look.py LIST DIGEST        run the search that `lay` wrote down, in the session's own shell

grep never walks a folder by itself here: what it would leave out is decided by names alone, and a later option brings a name back. So the holder walks
(`walk`) and keeps a file only when it is an ordinary one with one name, in no folder and under no name that holds a secret, in no `.git`, behind no link, and
let through by the read guard (the engine's `files`). `lay` writes the list down and gives the command that runs this file. This file then runs grep over the list,
in parts that fit the system's limit for a command, and prints what `grep -r` prints: the names as the session wrote the folder, in the disk's order, and the same exit code.

**A file that changes in between** is looked at again before grep opens it, and once more before a word of its part is shown: one that is another file by then, or a
link, is not read, and the search says so and ends with 2, as grep does for a file it could not open.

Standard library only: it runs on the Python macOS ships.
"""

import fnmatch
import hashlib
import json
import os
import re
import stat
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True

GREP = "/usr/bin/grep"
PYTHON = "/usr/bin/python3"
MOST_SEEN = 20000                       # files and folders of one search, those that are left out included
MOST_JUDGED = 2000                      # from here on, a read guard that gives no answer may have run out of time
MOST_NAMES = 200_000                    # bytes of names in one grep: the system takes about a million, the environment included
MOST_SAID = 20_000_000                  # bytes of one part's answer
TRIES = 4
BINARY = re.compile(rb"(?:Binary file [^\n]* matches\n)*")

MANY_SAY = "That folder holds more files than one search takes. Name a smaller folder, or leave some out with --exclude-dir."
CHANGED_SAY = "it changed while the search ran, so it was not read. Search again."
LONG_SAY = "the search found more text than one answer holds. Search for less, or name a smaller folder."


class Many(Exception):
    """More files than one search takes."""


# ------------------------------------------------------------------ the holder's side

def left_out(name, path, patterns) -> bool:
    """Whether `--exclude-dir` names this folder, by its name or by its path as grep writes it."""
    return any(fnmatch.fnmatchcase(name, p) or fnmatch.fnmatchcase(path, p) for p in patterns)


def walk(named, skip, place, secret):
    """(files as [name, device, number], what could not be read as [name, why]) for the folders and files of a `grep -r`, in the order the disk gives them.
    `secret(name)` says whether a name is one that no session opens. Raises Many."""
    files, faults, seen = [], [], 0
    shut = {(s.st_dev, s.st_ino) for s in (_stat(c) for c in place.closed) if s}
    wikis = place.ws / "Wikis"

    def one(name, path, st):
        if stat.S_ISREG(st.st_mode) and st.st_nlink == 1 and (st.st_dev, st.st_ino) not in shut:
            files.append([name, st.st_dev, st.st_ino])

    def folder(name, path):
        nonlocal seen
        if left_out(name.rsplit("/", 1)[-1], name, skip):
            return
        real = os.path.realpath(path)
        if not place.looks(real):
            return
        hidden = place.in_wiki(real)
        try:
            with os.scandir(path) as rows:
                rows = list(rows)
        except OSError as e:
            return faults.append([name, e.strerror or "not read"])
        seen += len(rows)
        if seen > MOST_SEEN:
            raise Many()
        base = name[:-1] if name.endswith("/") else name
        for r in rows:
            if secret(r.name) or (hidden and r.name.startswith(".")):
                continue
            try:
                st = os.lstat(r.path)
            except OSError as e:
                faults.append([base + "/" + r.name, e.strerror or "not read"])
                continue
            if stat.S_ISDIR(st.st_mode):
                folder(base + "/" + r.name, r.path)
            else:
                one(base + "/" + r.name, r.path, st)

    for name in named:
        path = os.path.join(str(place.folder), name)
        try:
            st = os.lstat(path)
        except OSError as e:
            faults.append([name, e.strerror or "not read"])
            continue
        if stat.S_ISDIR(st.st_mode):
            folder(name, path)
        else:
            one(name, path, st)
    return files, faults


def _stat(path):
    try:
        return os.stat(path)
    except (OSError, ValueError):
        return None


def lay(folder, cwd, options, pattern, files, faults) -> list:
    """Write a search down in `folder`, and give the words of the command that runs it. The digest in them is of what was written: a list that somebody
    changed is not run."""
    data = json.dumps({"cwd": str(cwd), "options": options, "pattern": pattern, "files": files, "faults": faults}).encode("ascii")
    fd, path = tempfile.mkstemp(prefix="look-", dir=str(folder))
    with os.fdopen(fd, "wb") as f:
        f.write(data)
    return [PYTHON, "-I", "-B", os.path.abspath(__file__), path, hashlib.sha256(data).hexdigest()]


# ------------------------------------------------------------------ the session's side

def same(cwd, row):
    """What a file of the list is now, or None when it is not that file any more."""
    try:
        st = os.lstat(os.path.join(cwd, row[0]))
    except OSError:
        return None
    return (st.st_ctime_ns, st.st_size) if stat.S_ISREG(st.st_mode) and st.st_nlink == 1 and [st.st_dev, st.st_ino] == row[1:] else None


def grep(got, files):
    """(exit code, what grep printed) for some files of the list. None for an answer that is too long."""
    env = {k: v for k, v in os.environ.items() if k != "GREP_OPTIONS"}                 # the owner's own could make it walk, follow or print more
    child = subprocess.Popen([GREP, "-H"] + got["options"] + ["-e", got["pattern"], "--"] + [f[0] for f in files], cwd=got["cwd"], env=env,
                             stdin=subprocess.DEVNULL, stdout=subprocess.PIPE)
    out = child.stdout.read(MOST_SAID + 1)
    if len(out) > MOST_SAID:
        child.kill()
    child.stdout.close()
    code = child.wait()
    return (code if code in (0, 1) else 2), out if len(out) <= MOST_SAID else None


def part(got, files, tell):
    """(exit code, output) of one part of the list, with nothing in it of a file that is not the listed one any more."""
    worst = 1
    for n in range(TRIES):
        was = [same(got["cwd"], f) for f in files]
        for f, now in zip(files, was):
            if now is None:
                tell(f[0], CHANGED_SAY)
                worst = 2
        files, was = [f for f, now in zip(files, was) if now], [now for now in was if now]
        if not files:
            return worst, b""
        code, out = grep(got, files)
        if out is None:
            tell("", LONG_SAY)
            return 2, b""
        then = [same(got["cwd"], f) for f in files]
        if then == was:
            return (code if worst == 1 else 2), out
        if n == TRIES - 2:                                          # it is written to all the time: the last try goes without it
            for f, a, b in zip(files, was, then):
                if a != b:
                    tell(f[0], CHANGED_SAY)
            files, worst = [f for f, a, b in zip(files, was, then) if a == b], 2
    tell("", CHANGED_SAY)
    return 2, b""


def parts(files):
    """The list in pieces whose names fit one command."""
    now, size = [], 0
    for f in files:
        long = len(os.fsencode(f[0])) + 9                           # its end, and its place in the list of words
        if now and size + long > MOST_NAMES:
            yield now
            now, size = [], 0
        now.append(f)
        size += long
    if now:
        yield now


def run(got) -> int:
    options = got["options"]
    letters = {c for o in options if o[:2] != "--" for c in o[1:]}
    quiet = "s" in letters
    around = bool(letters & set("ABC")) and not letters & set("clL") and not {"--count", "--files-with-matches"} & set(options)

    def tell(name, why):
        if not quiet:
            sys.stderr.buffer.write(os.fsencode("grep: %s%s\n" % (name + ": " if name else "", why)))
            sys.stderr.buffer.flush()

    worst, hit, shown = 1, False, False
    for name, why in got["faults"]:
        tell(name, why)
        worst = 2
    for files in parts(got["files"]):
        code, out = part(got, files, tell)
        hit, worst = hit or code == 0, max(worst, code)
        head = BINARY.match(out).end() if around else 0             # such a line is no group of lines, and has no `--` before it
        if around and shown and out[head:]:
            out = out[:head] + b"--\n" + out[head:]
        shown = shown or bool(out[head:])
        sys.stdout.buffer.write(out)
        sys.stdout.buffer.flush()
    return 0 if hit and (worst != 2 or "q" in letters) else worst


def main(path, digest) -> int:
    with open(path, "rb") as f:
        data = f.read()
    if hashlib.sha256(data).hexdigest() != digest:
        sys.stderr.write("Garrick's list for this search changed, so it did not run.\n")
        return 2
    try:
        return run(json.loads(data))
    except BrokenPipeError:
        os.dup2(os.open(os.devnull, os.O_WRONLY), 1)
        return 2


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]) if len(sys.argv) == 3 else 2)
