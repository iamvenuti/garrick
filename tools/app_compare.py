#!/usr/bin/env python3
"""Compare what two builds of Garrick.app print for `--check`, byte for byte, on workspaces you name.

A development tool, not shipped. It builds the app of an earlier release (git archive of that tag's
extras/status, built with that tree's own make-app.sh --scratch) and the app of this working tree, each as a scratch
app in a temporary folder, runs both with `--check` on each workspace, and says where the two outputs first differ.

    python3 tools/app_compare.py WORKSPACE [WORKSPACE ...]
    python3 tools/app_compare.py --against v0.86.0 --workspaces-file LIST

A workspace must hold its page (System/generated/status.html): `--check` loads that page and acts on nothing.
Nothing outside the temporary folder is written: each run has a home folder of its own (so the app's defaults and
the web view's storage start empty, and the stored key `--check` flips is the same for both builds), a jobs folder of
its own, and the scratch identity. No installed app, no browser, no network.

What can differ between two runs of one app: the stored key on the first line (`"stored":null` when the web view's
storage is empty, the time of the earlier run otherwise), and nothing else that `--check` prints: the page is one
file both builds load, and no other line carries a time or a path. The storage is kept by the app's identifier, not
by the home folder, so a run that finds the key stored is run again until one finds none, and that output is the
sample. Nothing is normalised or cut: a line that did carry a time or a path would show as a difference.

Exit status: 0 when every workspace gives the same output twice over, 1 on a difference, 2 when it could not run.
"""

import argparse
import os
import plistlib
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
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


def archive_tree(rev: str, dest: Path) -> Path:
    """extras/status as `rev` shipped it, into dest. Returns the tree's app folder."""
    dest.mkdir(parents=True)
    git = subprocess.Popen(["git", "-C", str(ROOT), "archive", rev, "extras/status"], stdout=subprocess.PIPE)
    tar = subprocess.run(["tar", "-x", "-C", str(dest)], stdin=git.stdout, capture_output=True)
    git.stdout.close()
    if git.wait() != 0 or tar.returncode != 0:
        raise Cannot("git archive %s extras/status failed: %s" % (rev, tar.stderr.decode()[-300:]))
    return dest / "extras" / "status" / "app"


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


def stored_nothing(output: str) -> bool:
    """Whether this --check found no key stored by an earlier one. The page's first line carries it as `"stored":null`
    when the web view's storage was empty, and as the time the earlier run stored it otherwise."""
    return '"stored":null' in output.split("\n", 1)[0]


def check(app: Path, ws: Path, base: Path, label: str) -> str:
    """The app's --check output on the workspace, with its storage empty.
    --check stores a key the first time and takes it out the second, in the web view's own storage, which is kept by the
    app's identifier and not by the home folder. So a run that finds the key stored (it prints the time it was stored,
    which no two runs share) has removed it, and the next run finds none. The runs go on until one finds none, and
    that run's output is the sample: nothing in it is changed. Never run two comparisons at once on one Mac."""
    for n in range(4):
        out = check_once(app, ws, base, "%s-%d" % (label, n))
        if stored_nothing(out):
            return out
    raise Cannot("--check on %s never found its storage empty: another run may be using it." % ws)


def check_once(app: Path, ws: Path, base: Path, label: str) -> str:
    """One run of the app's --check on the workspace, from a home folder of its own and nothing else shared."""
    app = retarget(app, ws, base, label)
    home = fresh_home(base, "home-" + label)
    r = subprocess.run([str(app / "Contents" / "MacOS" / "Garrick"), "--check"], env=clean_env(home), cwd=str(ws),
                       capture_output=True, text=True, timeout=TIMEOUT, stdin=subprocess.DEVNULL)
    if r.returncode != 0:
        raise Cannot("--check on %s ended with %d:\n%s%s" % (ws, r.returncode, r.stdout[-600:], r.stderr[-600:]))
    return r.stdout


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Compare two builds of Garrick.app by their --check output, byte for byte.")
    ap.add_argument("workspaces", nargs="*", help="a workspace, with its page built")
    ap.add_argument("--workspaces-file", metavar="LIST", help="a file with one workspace a line")
    ap.add_argument("--against", default="v0.86.0", metavar="REV", help="the release to compare with (default v0.86.0)")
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
    base = Path(tempfile.mkdtemp(prefix="garrick-app-compare-"))
    differ = 0
    try:
        for s in spaces:
            if not (Path(s) / "System" / "generated" / "status.html").is_file():
                raise Cannot("%s has no page (System/generated/status.html): build it first." % s)
        old = build(archive_tree(args.against, base / "old-tree"), Path(spaces[0]).resolve(), base / "old-app", base, "old")
        new = build(copy_tree(base / "new-tree"), Path(spaces[0]).resolve(), base / "new-app", base, "new")
        for n, s in enumerate(spaces):
            ws = Path(s).resolve()
            a = check(old, ws, base, "old-%d" % n)
            b = check(new, ws, base, "new-%d" % n)
            # Once more in the other order: a difference that follows the order is the run's, not the build's.
            b2 = check(new, ws, base, "new2-%d" % n)
            a2 = check(old, ws, base, "old2-%d" % n)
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
    print("%d of %d workspaces differ" % (differ, len(spaces)) if differ else "all %d workspaces give the same output" % len(spaces))
    return 1 if differ else 0


if __name__ == "__main__":
    sys.exit(main())
