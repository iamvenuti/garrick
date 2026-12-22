#!/usr/bin/env python3
"""Whether Garrick.app is older than the code it is built from (#933).

A second computer gets the workspace's files by a sync tool or `git pull`, and
nothing there rebuilds the app. make-app.sh writes `source_hash()` of the folder
it builds from into the app's Info.plist. The app (AppBehind.swift) and check.py
compare that with the folder on disk. This file is the one definition of the hash.

The hash is of the files the build reads, and nothing else: sources.txt,
make-app.sh, GarrickFinder.swift and every file sources.txt names (which holds
GarrickShared.swift), in name order, each as its name, its length and its bytes.
The same for the two files of remote access's launch agent, which make-app.sh
copies into the app, where the workspace has them.
Build output, .DS_Store, a `.new` file an update left beside one of yours, a
sync tool's conflict copy and every time stamp are therefore left out. A folder
that lacks a file sources.txt names has no hash: it is half written.

    app_hash.py hash FOLDER
    app_hash.py state --root WORKSPACE --built HASH [--app Garrick.app] [-- STATUS.PY FLAGS]

`state` answers one line of JSON for the app: "ok", "rebuild" (the folder is what
the last update recorded, so it is safe to build from) or "wait" (it is not).
"""
import hashlib
import json
import os
import plistlib
import re
import shlex
import sys
from pathlib import Path

APP_FOLDER = ("System", "status", "app")
VERSION_STAMP = ("System", "garrick-version.json")
RECORD_KEY = "app_hash"                     # in the version stamp: what the last update or install put in APP_FOLDER
PLIST_KEY = "GarrickAppHash"                # in the app's Info.plist: what it was built from
APP_ID = "local.garrick.status"             # make-app.sh's identifier of an installed app; a scratch build is never looked at here
ALWAYS = ("sources.txt", "make-app.sh", "GarrickFinder.swift")
AGENT = ("garrick.remote.plist", "garrick-remote")      # copied into the bundle from ../../remote/agent, where remote access is there


def source_hash(folder, agent=None):
    """The SHA-256 of the files the app is built from: `folder`'s, and the remote access agent's where they are there (`agent`,
    the files to take, in place of the ones beside `folder`). "" when one of them cannot be read."""
    folder = Path(folder)
    try:
        listed = [n.strip() for n in (folder / "sources.txt").read_text(encoding="utf-8").splitlines() if n.strip()]
        h = hashlib.sha256(b"garrick-app 1\n")
        for name in sorted(set(ALWAYS) | set(listed)):
            data = (folder / name).read_bytes()
            h.update(b"file %s %d\n" % (name.encode("utf-8"), len(data)))
            h.update(data)
        if agent is None:
            beside = (folder.resolve() / ".." / ".." / "remote" / "agent").resolve()
            agent = [beside / n for n in AGENT if (beside / n).is_file()]
        for path in sorted(agent, key=lambda p: Path(p).name):
            data = Path(path).read_bytes()
            h.update(b"agent %s %d\n" % (Path(path).name.encode("utf-8"), len(data)))
            h.update(data)
    except (OSError, UnicodeError, ValueError):
        return ""
    return h.hexdigest()


def recorded_hash(root):
    """What the last update or install recorded for the app's folder; "" when the stamp has none or cannot be read."""
    try:
        stamp = json.loads(Path(root).joinpath(*VERSION_STAMP).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ""
    value = stamp.get(RECORD_KEY) if isinstance(stamp, dict) else None
    return value if isinstance(value, str) else ""


def _said(path):
    """A path as typed in Terminal: from ~ when it is under it and needs no quoting, else quoted whole."""
    text, home = str(path), os.path.expanduser("~")
    if home != "~" and text.startswith(home + os.sep):
        short = "~" + text[len(home):]
        if re.fullmatch(r"~[A-Za-z0-9_./-]*", short):
            return short
    return shlex.quote(text)


def rebuild_command(root, app=None, flags=()):
    """The command that builds the app again from the workspace, where the app is and with the flags it has."""
    cmd = _said(Path(root).joinpath(*APP_FOLDER, "make-app.sh"))
    if app is not None and Path(app).parent != Path.home() / "Applications":
        cmd += " --dest " + _said(Path(app).parent)
    if flags:
        cmd += " -- " + " ".join(shlex.quote(f) for f in flags)
    return cmd


def state(root, built, app=None, flags=()):
    """{"state": "ok" | "rebuild" | "wait", "hash": the folder's, "say": one line, "command": how to build by hand}.
    A workspace with no app in it, such as one without the status extra, is "ok"."""
    folder = Path(root).joinpath(*APP_FOLDER)
    if not (folder / "make-app.sh").is_file():
        return {"state": "ok", "hash": "", "say": "", "command": ""}
    disk = source_hash(folder)
    if disk and built == disk:
        return {"state": "ok", "hash": disk, "say": "", "command": ""}
    command = rebuild_command(root, app, flags)
    safe = bool(disk) and disk == recorded_hash(root)
    why = "" if safe else ", and that code is not all what the last update recorded"
    return {"state": "rebuild" if safe else "wait", "hash": disk, "command": command,
            "say": "Garrick.app is older than its code%s. In Terminal, run: %s" % (why, command)}


def installed_apps(root, folders=None):
    """[(app, what it was built from, its flags)] of each installed Garrick.app built for this workspace."""
    out = []
    for folder in (folders if folders is not None else (Path.home() / "Applications", Path("/Applications"))):
        app = Path(folder) / "Garrick.app"
        try:
            with (app / "Contents" / "Info.plist").open("rb") as f:
                info = plistlib.load(f)
            same = bool(info.get("GarrickWorkspace")) and Path(str(info["GarrickWorkspace"])).resolve() == Path(root).resolve()
        except Exception:           # no app there, or one whose Info.plist does not read
            continue
        if same and info.get("CFBundleIdentifier") == APP_ID:
            args = info.get("GarrickStatusArgs")
            out.append((app, str(info.get(PLIST_KEY) or ""), [str(a) for a in args] if isinstance(args, list) else []))
    return out


def app_behind(root, folders=None):
    """Why an installed Garrick.app of this workspace is older than its code, as one line that says what to run; None
    when none is. For check.py. It reads each app's Info.plist and builds nothing. `folders` is for tests: where to
    look in place of the two Applications folders."""
    said = []
    for app, built, flags in installed_apps(root, folders):
        got = state(root, built, app, flags)
        if got["state"] != "ok":
            said.append(got["say"])
    return " ".join(said) or None


def main(argv=None):
    """The app and make-app.sh start this, nobody else: the words are read by hand, so it is no public command."""
    argv = list(sys.argv[1:] if argv is None else argv)
    flags = []
    if "--" in argv:
        at = argv.index("--")
        argv, flags = argv[:at], argv[at + 1:]
    if len(argv) == 2 and argv[0] == "hash":
        print(source_hash(argv[1]))
        return 0
    named = dict(zip(argv[1::2], argv[2::2]))
    if argv[:1] == ["state"] and len(argv) % 2 == 1 and "--root" in named and set(named) <= {"--root", "--built", "--app"}:
        print(json.dumps(state(named["--root"], named.get("--built", ""), named.get("--app"), flags)))
        return 0
    print("app_hash.py: hash FOLDER, or state --root WORKSPACE --built HASH [--app APP] [-- FLAGS]", file=sys.stderr)
    return 64


if __name__ == "__main__":
    sys.exit(main())
