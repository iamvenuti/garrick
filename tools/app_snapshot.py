#!/usr/bin/env python3
"""The app's menu and panel as text, and their comparison with the last release's app.

    python3 tools/app_snapshot.py WORKSPACE [WORKSPACE ...]
    python3 tools/app_snapshot.py --workspaces-file LIST --out DIR --twice
    python3 tools/app_snapshot.py --workspaces-file LIST --jobs-from DIR       # the helper judges the jobs from DIR/<workspace name>
    python3 tools/app_snapshot.py --workspaces-file LIST --app-from v0.96.0   # the app to compare with; the last tag when not named

A development tool, not shipped. It builds two scratch apps (make-app.sh --scratch, their own identity, a home folder of their own): this
working tree's, and the app of `--app-from` (the last release tag when not named). It starts each with --drive on each workspace and asks it
for `rows`: one line for each row the menu bar's menu and the panel would draw (AppSnapshot.swift), in order, with what a person sees (a label,
a dot, the actions a row offers with the default starred, a count). The two apps' lines are compared line by line. Every difference is named;
one is let pass only where ALLOWED holds its pair of lines and a reason, and ALLOWED is empty.

Until 0.97.0 the comparison was with the page's own rows, made from the menu message the page sent over the bridge. The app holds no page
now (P7b), so the last release's app, which drew its rows from the same read helper, is what this one is held to (decision 7).

The rows are read once the read helper has sent its `menu` document and two readings two seconds apart agree. With --todo and --work the
app's Todo tab and Your work list are compared too, as lines, the same way.

With --out DIR each snapshot of this tree's app is written as DIR/<workspace folder name>.txt. The text holds nothing a run changes (no path,
no time, no generation): the workspace's folder is written as <ws>. With --twice each workspace is read by two launches of this tree's app,
and the two texts must be equal byte for byte. Nothing outside the temporary folder is written; no installed app, no browser, no network.

The snapshot's seeds are the 22 small workspaces the gates make and, since 0.90.1, a 23rd: the Overview seed, 70 pieces of work, 17 needs
and threads in three zones (`python3 tools/app_seed_overview.py --target DIR`). A long list is what 0.90.0's window got wrong.

Exit status: 0 where every workspace matched, 1 on a difference, 2 where it could not run.
"""

import argparse
import shutil
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import app_check
import app_compare

ROOT = Path(__file__).resolve().parent.parent
Cannot = app_compare.Cannot

# The differences let pass, each as {"app": this tree's app's line, "old": the last release's app's line, "reason": why}. Empty: the app
# draws what the last release's app drew, line for line.
ALLOWED = []

# A folder with one jobs folder for each workspace, named as the workspace is: the read helper judges the jobs from it.
JOBS_FROM = None


def normalise(lines, workspace):
    """Nothing in the text changes from run to run, but the workspace's folder, where a row's text holds it, is named <ws>."""
    ws = str(workspace)
    return [l.replace(str(Path(ws).resolve()), "<ws>").replace(ws, "<ws>") for l in lines]


def differences(app_lines, old_lines, seed="*", allowed=None):
    """[(line number, this app's line, the old app's line)] left after the allowed pairs. A line missing is shown as <no line>."""
    allowed = ALLOWED if allowed is None else allowed
    left = []
    for i in range(max(len(app_lines), len(old_lines))):
        a = app_lines[i] if i < len(app_lines) else "<no line>"
        o = old_lines[i] if i < len(old_lines) else "<no line>"
        if a == o:
            continue
        if any(e["app"] == a and e["old"] == o and e.get("reason") and e.get("seed", "*") in ("*", seed) for e in allowed):
            continue
        left.append((i + 1, a, o))
    return left


def settled(d, ws, ask, enabled, what, seconds=60):
    """The lines of one of the app's lists (`ask` with rows=True), once `enabled` holds and two readings 1.5 seconds apart agree."""
    end = time.time() + seconds
    while time.time() < end and not enabled(d):
        time.sleep(0.4)
    if not enabled(d):
        raise Cannot("the app drew no %s for %s in %d seconds" % (what, ws, seconds))
    last = None
    while time.time() < end + 20:
        lines = d.ask(ask, rows=True).get("rows")
        if lines == last:
            return lines
        last = lines
        time.sleep(1.5)
    raise Cannot("the %s of %s did not settle" % (what, ws))


def read_once(app: Path, ws: Path, base: Path, label: str, todo: bool = False, work: bool = False):
    """(the rows, the Todo tab's lines or None, the Your work list's lines or None) from one launch of the app on the workspace."""
    copy = app_compare.retarget(app, ws, base, label)
    fx = app_compare.Shim(base, ws, label)
    if JOBS_FROM and (Path(JOBS_FROM) / ws.name).is_dir():
        fx.env["GARRICK_JOBS_DIR"] = str(Path(JOBS_FROM) / ws.name)
    d = app_check.Drive(copy, fx, fx.base / "app.log")
    try:
        rows = app_compare.settled_rows(d, ws)
        if not isinstance(rows, list):
            raise Cannot("the app answered no rows for %s" % ws)
        mine = settled(d, ws, "todo", lambda d: d.ask("todo").get("enabled"), "Todo tab") if todo else None
        work_lines = settled(d, ws, "worklist", lambda d: d.ask("worklist").get("enabled"), "Your work list") if work else None
        return rows, mine, work_lines
    finally:
        d.close()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Dump the app's menu and panel rows and compare them with the last release's app.")
    ap.add_argument("workspaces", nargs="*", help="a workspace")
    ap.add_argument("--workspaces-file", metavar="LIST", help="a file with one workspace a line")
    ap.add_argument("--out", metavar="DIR", help="write each snapshot as DIR/<folder name>.txt")
    ap.add_argument("--twice", action="store_true", help="read each workspace by two launches and require the same bytes")
    ap.add_argument("--app-from", metavar="REV", help="the app to compare with, built from REV's extras/status (default: the last tag)")
    ap.add_argument("--jobs-from", metavar="DIR", help="DIR/<workspace folder name> is the jobs folder of that workspace, where there is one")
    ap.add_argument("--todo", action="store_true", help="also compare the app's Todo tab (name, place, action, date, meta line)")
    ap.add_argument("--work", action="store_true", help="also compare the app's Your work list (name, place, next step, touched, state, reason, chip)")
    ap.add_argument("--keep", action="store_true", help="leave the temporary folder where it is, and say where")
    args = ap.parse_args(argv)
    global JOBS_FROM
    JOBS_FROM = args.jobs_from
    spaces = list(args.workspaces)
    if args.workspaces_file:
        spaces += [l.strip() for l in Path(args.workspaces_file).read_text(encoding="utf-8").splitlines() if l.strip()]
    if not spaces:
        ap.error("name at least one workspace")
    if sys.platform != "darwin":
        print("app_snapshot: the app runs on a Mac; nothing run here.", file=sys.stderr)
        return 2
    app_compare.stopped_ends_cleanly()
    base = Path(tempfile.mkdtemp(prefix="garrick-app-snapshot-"))
    differ = 0
    try:
        first = Path(spaces[0]).resolve()
        old_rev = args.app_from or app_compare.last_tag()
        old = app_compare.build(app_compare.archive_tree(old_rev, base / "old-tree"), first, base / "old-app", base, "old")
        app = app_compare.build(app_compare.copy_tree(base / "tree"), first, base / "app", base, "snapshot")
        out = Path(args.out) if args.out else None
        if out:
            out.mkdir(parents=True, exist_ok=True)
        for n, s in enumerate(spaces):
            ws = Path(s).resolve()
            seed = ws.name
            rows, todo, work = read_once(app, ws, base, "a%d" % n, args.todo, args.work)
            then, then_todo, then_work = read_once(old, ws, base, "o%d" % n, args.todo, args.work)
            rows, then = normalise(rows, ws), normalise(then, ws)
            if args.twice:
                again = read_once(app, ws, base, "b%d" % n)[0]
                if normalise(again, ws) != rows:
                    differ += 1
                    print("UNSTABLE   %s: two launches gave different rows" % seed)
                    continue
            left = differences(rows, then, seed)
            for kind, mine, theirs in (("todo", todo, then_todo), ("work", work, then_work)):
                if mine is None:
                    continue
                mine, theirs = normalise(mine, ws), normalise(theirs, ws)
                if out:
                    (out / ("%s.%s-%s.txt" % (seed, old_rev, kind))).write_text("\n".join(theirs) + "\n", encoding="utf-8")
                left += [(i, kind + " " + a, kind + " " + o) for i, a, o in differences(mine, theirs, seed)]
                rows = rows + mine
            if out:
                (out / (seed + ".txt")).write_text("\n".join(rows) + "\n", encoding="utf-8")
            if left:
                differ += 1
                print("DIFFERENT  %s" % seed)
                for i, a, o in left:
                    print("  line %d\n    app:  %s\n    %s: %s" % (i, a, old_rev, o))
            else:
                print("same       %s (%d lines)" % (seed, len(rows)))
    except Cannot as e:
        print("app_snapshot: %s" % e, file=sys.stderr)
        return 2
    finally:
        if args.keep:
            print("kept: %s" % base)
        else:
            shutil.rmtree(base, ignore_errors=True)
    print("%d of %d workspaces differ" % (differ, len(spaces)) if differ else "all %d workspaces match the last release's app" % len(spaces))
    return 1 if differ else 0


if __name__ == "__main__":
    sys.exit(main())
