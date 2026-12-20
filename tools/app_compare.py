#!/usr/bin/env python3
"""Compare what two builds of Garrick.app draw, through their `--drive` dumps, on workspaces you name.

A development tool, not shipped. It builds the app of an earlier release (git archive of that tag's extras/status, built with that tree's
own make-app.sh --scratch) and the app of this working tree, each as a scratch app in a temporary folder, starts each with `--drive` on each
workspace, and asks it for four dumps: `rows` (the menu's and the panel's rows, AppSnapshot.swift), `axtree` (the window as an assistive
client reads it), `statusax` (the Status pane's controls) and `settingsax` (the Settings window's). It says where the two first differ.

    python3 tools/app_compare.py WORKSPACE [WORKSPACE ...]
    python3 tools/app_compare.py --against v0.96.0 --workspaces-file LIST

Until 0.97.0 it compared the two builds' `--check` output, which loaded the page; the app holds no page now (P7b), and `--check` went with
it (decision 7). The dumps are read once the read helper has sent its menu document and two readings of the rows agree.

Nothing outside the temporary folder is written: each run has a home folder of its own, a jobs folder of its own, and the scratch identity.
No installed app, no browser, no network. The workspace's folder is written as <ws> and the run's home as <home>, so two runs on one
workspace can be held side by side; nothing else is changed, so a line that carries a time shows as a difference.

The dumps read the app's own accessibility tree, so they run only on a Mac whose screen is not locked, with the scratch app trusted.

Exit status: 0 when every workspace gives the same dumps twice over, 1 on a difference, 2 when it could not run.
"""

import argparse
import json
import os
import plistlib
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
TIMEOUT = 180


class Cannot(Exception):
    """The comparison could not run: that is neither a pass nor a difference."""


def first_difference(old: str, new: str):
    """None when the two outputs are the same byte for byte, else (line number, old line, new line), the first that differs.
    A line missing from one side is shown as <no line>."""
    if old == new:
        return None
    a, b = old.split("\n"), new.split("\n")
    for i in range(max(len(a), len(b))):
        la = a[i] if i < len(a) else "<no line>"
        lb = b[i] if i < len(b) else "<no line>"
        if la != lb:
            return (i + 1, la, lb)
    return (0, "", "")        # the same lines, told apart by a trailing character


def describe(workspace: str, diff) -> str:
    n, old, new = diff
    return "DIFFERENT  %s\n  line %d\n  old: %s\n  new: %s" % (workspace, n, old, new)


def refuse_unless_scratch(app: Path) -> None:
    try:
        with open(app / "Contents" / "Info.plist", "rb") as f:
            ident = plistlib.load(f).get("CFBundleIdentifier", "")
    except (OSError, ValueError):
        raise Cannot("%s is not an app bundle." % app)
    if not str(ident).endswith(".scratch"):
        raise Cannot("%s is not a scratch build, so it is not started." % app)


def run(cmd, env, timeout=TIMEOUT):
    r = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=timeout)
    if r.returncode != 0:
        raise Cannot("%s failed:\n%s%s" % (" ".join(map(str, cmd[:3])), r.stdout[-800:], r.stderr[-1500:]))
    return r.stdout


def clean_env(home: Path) -> dict:
    env = dict(os.environ, HOME=str(home), GARRICK_JOBS_DIR=str(home / "jobs"), GIT_CONFIG_GLOBAL=str(home / ".gitconfig"))
    for k in ("GARRICK_WORKSPACE", "GIT_CONFIG_COUNT", "GIT_CONFIG_KEY_0", "GIT_CONFIG_VALUE_0"):
        env.pop(k, None)
    return env


def fresh_home(base: Path, name: str) -> Path:
    home = base / name
    home.mkdir(parents=True)
    (home / ".gitconfig").write_text("[user]\n\tname = Fixture\n\temail = fixture@acme.example\n", encoding="utf-8")
    return home


def last_tag() -> str:
    """The newest release tag this clone has: the app a release is compared with."""
    r = subprocess.run(["git", "-C", str(ROOT), "describe", "--tags", "--abbrev=0", "--match", "v*"], capture_output=True, text=True)
    if r.returncode != 0 or not r.stdout.strip():
        raise Cannot("no release tag in this clone: name one with --against or --app-from")
    return r.stdout.strip()


def archive_tree(rev: str, dest: Path, path: str = "extras/status") -> Path:
    """extras/status as `rev` shipped it, into dest. Returns the tree's app folder; with `path` "." the whole tree, and returns dest."""
    dest.mkdir(parents=True)
    git = subprocess.Popen(["git", "-C", str(ROOT), "archive", rev, path], stdout=subprocess.PIPE)
    tar = subprocess.run(["tar", "-x", "-C", str(dest)], stdin=git.stdout, capture_output=True)
    git.stdout.close()
    if git.wait() != 0 or tar.returncode != 0:
        raise Cannot("git archive %s %s failed: %s" % (rev, path, tar.stderr.decode()[-300:]))
    return dest if path == "." else dest / "extras" / "status" / "app"


def copy_tree(dest: Path) -> Path:
    """extras/status of the working tree, into dest, so both builds sit in folders of one shape."""
    shutil.copytree(ROOT / "extras" / "status", dest / "extras" / "status", ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    return dest / "extras" / "status" / "app"


def build(app_dir: Path, ws: Path, out: Path, base: Path, label: str) -> Path:
    home = fresh_home(base, "home-build-" + label)
    env = dict(clean_env(home), GARRICK_SWIFT_OPT=os.environ.get("GARRICK_SWIFT_OPT", "-O"))
    run(["bash", str(app_dir / "make-app.sh"), "--scratch", "--dest", str(out), "--workspace", str(ws)], env, timeout=1200)
    app = out / "Garrick.app"
    refuse_unless_scratch(app)
    return app


def retarget(app: Path, ws: Path, base: Path, label: str) -> Path:
    """A copy of the built app that answers for another workspace: the workspace is in its Info.plist, so the copy's
    plist is rewritten and the copy signed again, as make-app.sh signs it (ad hoc, the scratch identifier as the requirement)."""
    refuse_unless_scratch(app)
    copy = base / ("app-" + label) / "Garrick.app"
    copy.parent.mkdir(parents=True)
    shutil.copytree(app, copy, symlinks=True)
    plist = copy / "Contents" / "Info.plist"
    with open(plist, "rb") as f:
        info = plistlib.load(f)
    info["GarrickWorkspace"] = str(ws)
    with open(plist, "wb") as f:
        plistlib.dump(info, f)
    ident = info["CFBundleIdentifier"]
    run(["codesign", "--force", "--sign", "-", "-r=designated => identifier \"%s\"" % ident, str(copy)], dict(os.environ))
    return copy


DUMPS = ("rows", "axtree", "statusax", "settingsax")


class Shim:
    """What app_check.Drive needs of a fixture: a folder of its own, an environment with a home of its own, and the workspace."""

    def __init__(self, base: Path, ws: Path, label: str):
        self.base = base / ("run-" + label)
        self.base.mkdir(parents=True)
        self.ws = ws
        self.home = fresh_home(self.base, "home")
        self.env = clean_env(self.home)
        self.page = ws / "System" / "generated" / "status.html"


def settled_rows(d, ws, seconds=40):
    """The rows the app draws, once the helper has sent its menu document and two readings two seconds apart agree."""
    end = time.time() + seconds
    state = d.ask("live")
    while time.time() < end and not state.get("applied", {}).get("menu"):
        time.sleep(0.3)
        state = d.ask("live")
    if not state.get("applied", {}).get("menu"):
        raise Cannot("the helper sent no menu document for %s in %d seconds" % (ws, seconds))
    last = None
    while time.time() < end + 20:
        rows = d.ask("rows").get("rows")
        if rows == last:
            return rows
        last = rows
        time.sleep(2)
    raise Cannot("the rows of %s did not settle" % ws)


def as_lines(name: str, answer) -> list:
    """One dump as lines: its name, then one line for each row or element, its keys in order. Nothing is cut."""
    if name == "rows":
        items = answer.get("rows") or []
        return ["## rows"] + [str(r) for r in items]
    items = answer.get("items") or []
    if not items and answer.get("trusted") is False:
        raise Cannot("the scratch app has no accessibility permission, so its tree is not read")
    return ["## " + name] + [json.dumps(i, sort_keys=True, ensure_ascii=False) for i in items]


def written_as(text: str, ws: Path, home: Path) -> str:
    """The workspace's folder as <ws> and the run's home as <home>: two runs differ in nothing else that is theirs."""
    for real, said in ((str(home), "<home>"), (str(ws), "<ws>")):
        text = text.replace(real, said)
        if real.startswith("/private/"):
            text = text.replace(real[len("/private"):], said)
    return text


def dumps(app: Path, ws: Path, base: Path, label: str) -> str:
    """The four dumps of one launch of the app on the workspace, from a home folder of its own and nothing else shared."""
    import app_check
    copy = retarget(app, ws, base, label)
    fx = Shim(base, ws, label)
    d = app_check.Drive(copy, fx, fx.base / "app.log")
    try:
        d.ask("size", width=1280, height=800, dark=False)
        settled_rows(d, ws)
        lines = []
        for name in DUMPS:
            if name == "statusax":
                # The Status pane is drawn only on its tab: asked from the Overview it has no items, and the app says it is not trusted (gate 4)
                d.ask("todoact", do="tab", tab="status")
                time.sleep(0.5)
            if name == "settingsax":
                d.ask("todoact", do="tab", tab="overview")
                d.ask("settingsact", do="open", text="Opening work")
                d.ask("settingsact", do="size", width=1280, height=800, dark=False)
                time.sleep(0.5)
            lines += as_lines(name, d.ask(name))
        return written_as("\n".join(lines) + "\n", ws, fx.home)
    finally:
        d.close()


def stopped_ends_cleanly() -> None:
    """A stop (SIGTERM, or a closed terminal) ends the run through its `finally`, so the test build of Garrick.app goes with the temporary folder
    (macOS lists every build it finds as an app). A hang-up that the caller ignores, as nohup does, stays ignored."""
    for s in (signal.SIGTERM, signal.SIGHUP):
        if signal.getsignal(s) == signal.SIG_DFL:
            signal.signal(s, lambda num, frame: sys.exit(128 + num))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Compare two builds of Garrick.app by their --drive dumps (rows, axtree, statusax, settingsax).")
    ap.add_argument("workspaces", nargs="*", help="a workspace")
    ap.add_argument("--workspaces-file", metavar="LIST", help="a file with one workspace a line")
    ap.add_argument("--against", default=None, metavar="REV", help="the release to compare with (default: the last tag)")
    ap.add_argument("--keep", action="store_true", help="leave the temporary folder where it is, and say where")
    args = ap.parse_args(argv)
    spaces = list(args.workspaces)
    if args.workspaces_file:
        spaces += [l.strip() for l in Path(args.workspaces_file).read_text(encoding="utf-8").splitlines() if l.strip()]
    if not spaces:
        ap.error("name at least one workspace")
    if sys.platform != "darwin":
        print("app_compare: the app runs on a Mac; nothing run here.", file=sys.stderr)
        return 2
    stopped_ends_cleanly()
    base = Path(tempfile.mkdtemp(prefix="garrick-app-compare-"))
    differ = 0
    try:
        against = args.against or last_tag()
        old = build(archive_tree(against, base / "old-tree"), Path(spaces[0]).resolve(), base / "old-app", base, "old")
        new = build(copy_tree(base / "new-tree"), Path(spaces[0]).resolve(), base / "new-app", base, "new")
        for n, s in enumerate(spaces):
            ws = Path(s).resolve()
            a = dumps(old, ws, base, "old-%d" % n)
            b = dumps(new, ws, base, "new-%d" % n)
            # Once more in the other order: a difference that follows the order is the run's, not the build's.
            b2 = dumps(new, ws, base, "new2-%d" % n)
            a2 = dumps(old, ws, base, "old2-%d" % n)
            diff = first_difference(a, b) or first_difference(a2, b2) or first_difference(a, a2)
            if diff:
                differ += 1
                print(describe(str(ws), diff))
            else:
                print("same       %s (%d lines, twice)" % (ws, len(a.splitlines())))
    except Cannot as e:
        print("app_compare: %s" % e, file=sys.stderr)
        return 2
    finally:
        if args.keep:
            print("kept: %s" % base)
        else:
            shutil.rmtree(base, ignore_errors=True)
    print("%d of %d workspaces differ" % (differ, len(spaces)) if differ else "all %d workspaces give the same dumps" % len(spaces))
    return 1 if differ else 0


if __name__ == "__main__":
    sys.exit(main())
