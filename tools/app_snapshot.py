#!/usr/bin/env python3
"""The app's menu and panel as text, and their comparison with the rows the page gives.

    python3 tools/app_snapshot.py WORKSPACE [WORKSPACE ...]
    python3 tools/app_snapshot.py --workspaces-file LIST --out DIR --twice
    python3 tools/app_snapshot.py --workspaces-file LIST --jobs-from DIR       # the helper judges the jobs from DIR/<workspace name>
    python3 tools/app_snapshot.py --workspaces-file LIST --app-from 480cd1a4  # an older app, on this tree's pages

A development tool, not shipped. It builds a scratch app from this working tree (make-app.sh --scratch, its own
identity, a home folder of its own), starts it with --drive on each workspace and asks it for `rows`: one line for
each row the menu bar's menu and the panel would draw (AppSnapshot.swift), in order, with what a person sees (a label,
a dot, the actions a row offers with the default starred, a count). It reads what the app itself builds from the page's
menu, never the page's HTML.

The page's own rows are what the page sent over the bridge: its menu message (status.py's menu data, with the zone in
view, the launchers and the default). `page_rows()` turns that message into the lines a person would see, by its own
rules and none of the app's code, and the two are compared line by line. Every difference is named; one is let
pass only where ALLOWED holds its pair of lines and a reason, and ALLOWED is empty.

Since 0.88.0 the app draws from the read helper's `menu` document where there is one: the rows are read once the helper has sent it and
two readings two seconds apart agree, and each must equal the page's rows all the same.

With --out DIR each snapshot is written as DIR/<workspace folder name>.txt, so a later release can compare its own menu
and panel with this one's. The text holds nothing a run changes (no path, no time, no generation): the workspace's folder
is written as <ws>. With --twice each workspace is read by two launches of the app, and the two texts must be equal byte
for byte. Nothing outside the temporary folder is written; no installed app, no browser, no network.

The snapshot's seeds are the 22 small workspaces the gates make and, since 0.90.1, a 23rd: the Overview seed, 70 pieces of work, 17 needs
and threads in three zones (`python3 tools/app_seed_overview.py --target DIR`, which builds its page). A long list is what 0.90.0's window got wrong.

Exit status: 0 where every workspace matched, 1 on a difference, 2 where it could not run.
"""

import argparse
import re
import shutil
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))
import app_check
import app_compare

ROOT = Path(__file__).resolve().parent.parent
Cannot = app_compare.Cannot

# The differences let pass, each as {"app": the app's line, "page": the line the page's rows give, "reason": why}. Empty: the app
# draws what the page's rows say, line for line.
ALLOWED = []

# A folder with one jobs folder for each workspace, named as the workspace is: the read helper judges the jobs from it, as the page did.
JOBS_FROM = None

PLACEHOLDER = "Find a project or thread"
LABELS = {"note": "Open the note", "finder": "Reveal in Finder", "cmux": "Open in cmux", "codex": "Open in Codex", "claude": "Open in Claude"}
TROUBLE = "Something on the Status tab failed"          # Garrick.swift's troubleSaid: the page says only whether there is trouble
NO_ASSISTANT = "Switch on Claude, Codex or cmux in Settings › Opening work to process it from here"
# The rows the app owns, which the page never sends: Keep awake (off, as a new app starts), and the three that end the menu and the panel.
APP_MENU_END = ["  ---",
                "  item: Keep Awake",
                "    item: Off (on)", "    item: For 1 Hour", "    item: For 3 Hours", "    item: Until Turned Off",
                "    item: While an Agent Is Working", "    ---", "    item: Display Stays On Too",
                "  item: Open Garrick", "  item: Settings…", "  item: Quit Garrick"]
APP_PANEL_END = ["  awake: Keep Awake", "  footer: Open Garrick, Settings, Quit Garrick"]


def listing(value):
    return value if isinstance(value, list) else []


def mapping(value):
    return value if isinstance(value, dict) else {}


def shown_zones(msg):
    """The zone the graph shows: the place the page named, else Work, else every zone."""
    zones = [z for z in listing(mapping(msg.get("data")).get("zones")) if isinstance(z, dict)]
    place = msg.get("place") or ""
    for z in zones:
        if z.get("z") == place:
            return [z]
    for z in zones:
        if z.get("z") == "Work":
            return [z]
    return zones


def actions(row, msg):
    """What a row offers: the note's own link, then each launcher that can open its folder; the default starred."""
    out = []
    if msg.get("note") is not False and row.get("u"):
        out.append("note")
    if row.get("f"):
        out += [k for k in listing(msg.get("launchers")) if isinstance(k, str)]
    picked = msg.get("def") or "note"
    star = out.index(picked) if picked in out else (out.index("note") if "note" in out else 0)
    return [(LABELS.get(k, ""), n == star) for n, k in enumerate(out)]


def action_line(acts):
    return ", ".join(label + ("*" if starred else "") for label, starred in acts)


def dot(row):
    s = row.get("s")
    return " | dot=" + ("blue" if s == "working" else "green") if s else ""


def assistant(msg):
    on = listing(msg.get("launchers"))
    assistants = [a for a in ("claude", "codex", "cmux") if a in on]
    picked = msg.get("def") or ""
    return picked if picked in assistants else (assistants[0] if assistants else None)


def inbox_row(msg):
    """(title shown in the menu, the panel's title, places, whether a click runs it, why), or None."""
    intake = mapping(mapping(msg.get("data")).get("intake"))
    if not isinstance(intake.get("f"), str) or not isinstance(intake.get("w"), str):
        return None
    n = intake.get("c") if isinstance(intake.get("c"), int) else 0
    if n <= 0:
        return ("Inbox empty", "Inbox empty", "", False, "")
    places = " · ".join("%s %d" % (b[0], b[1]) for b in listing(intake.get("b"))
                             if isinstance(b, list) and len(b) == 2 and isinstance(b[0], str) and isinstance(b[1], int))
    title = (intake.get("n") if isinstance(intake.get("n"), str) else "Process the Inbox") + " · %d waiting" % n
    if assistant(msg) is None:
        return (title + "  switch on an assistant in Settings", title, places, False, NO_ASSISTANT)
    return (title, title, places, True, "")


def questions_title(msg):
    q = mapping(mapping(msg.get("data")).get("questions"))
    g = q.get("g")
    if not isinstance(g, dict):
        return None
    groups = []
    for z in shown_zones(msg):
        for e in listing(g.get(z.get("z"))) if isinstance(z.get("z"), str) else []:
            if isinstance(e, dict) and isinstance(e.get("h"), str) and isinstance(e.get("n"), int) and e["n"] > 0:
                groups.append((e["h"], e["n"]))
    if isinstance(q.get("k"), int) and q["k"] > 0:
        groups.append(("Knowledge", q["k"]))
    if not groups:
        return "Context"
    if len(groups) == 1:
        return "Context · %d open" % groups[0][1]
    return "Context · " + " · ".join("%s %d" % g for g in groups)


def menu_row(row, msg, pad):
    out = [pad + "row: " + str(row.get("n") or "") + dot(row)]
    acts = actions(row, msg)
    if acts:
        out.append(pad + "  actions: " + action_line(acts))
    threads = [t for t in listing(row.get("t")) if isinstance(t, dict)]
    if threads:
        out += [pad + "  ---", pad + "  header: Threads"]
        for t in threads:
            out += menu_row(t, msg, pad + "  ")
    return out


def page_menu(msg):
    if msg is None:
        return ["menu: none"]
    out = ["menu:", "  field: " + PLACEHOLDER]
    inbox = inbox_row(msg)
    if inbox:
        out.append("  item: " + inbox[0] + ("" if inbox[3] else " (off)"))
    title = questions_title(msg)
    if title:
        out.append("  item: " + title)
    out.append("  ---")
    for n, zone in enumerate(shown_zones(msg)):
        if n:
            out.append("  ---")
        out.append("  header: " + str(zone.get("z") or ""))
        projects = [p for p in listing(zone.get("p")) if isinstance(p, dict)]
        if not projects:
            out.append("  item: No live projects (off)")
        for p in projects:
            out += menu_row(p, msg, "  ")
    return out + APP_MENU_END


def panel_row(row, msg, pad):
    out = [pad + "row: " + str(row.get("n") or "") + dot(row)]
    acts = actions(row, msg)
    if acts:
        out.append(pad + "  actions: " + action_line(acts))
    for t in listing(row.get("t")):
        if isinstance(t, dict):
            out += panel_row(t, msg, pad + "  ")
    return out


def page_panel(msg):
    if msg is None:
        return ["panel: none"]
    trouble = mapping(msg.get("data")).get("trouble") is True
    out = ["panel:", "  mark: " + ("Garrick: " + TROUBLE.lower() if trouble else "Garrick"), "  title: Garrick", "  field: " + PLACEHOLDER]
    inbox = inbox_row(msg)
    if inbox:
        out.append("  inbox: " + inbox[1] + (" | " + inbox[2] if inbox[2] else "")
                   + (" (button)" if inbox[3] else " (status)" + (" | " + inbox[4] if inbox[4] else "")))
    title = questions_title(msg)
    if title:
        out.append("  context: " + title + " (button)")
    shown = shown_zones(msg)
    for zone in shown:
        out.append("  zone: " + str(zone.get("z") or "").upper())
        projects = [p for p in listing(zone.get("p")) if isinstance(p, dict)]
        if not projects:
            out.append("    none: No live projects")
        for p in projects:
            out += panel_row(p, msg, "    ")
    names = [z.get("z") if isinstance(z.get("z"), str) else "" for z in shown]
    every = [z for z in listing(mapping(msg.get("data")).get("zones")) if isinstance(z, dict)]
    names += [z.get("z") if isinstance(z.get("z"), str) else "" for z in every if (z.get("z") if isinstance(z.get("z"), str) else "") not in names]
    out.append("  searches: " + ", ".join(names))
    return out + APP_PANEL_END


def page_rows(msg):
    """The lines a person would see, from the page's menu message alone (None where the page sent no menu)."""
    return page_menu(msg) + page_panel(msg)


def normalise(lines, workspace):
    """Nothing in the text changes from run to run, but the workspace's folder, where a row's text holds it, is named <ws>."""
    ws = str(workspace)
    return [l.replace(str(Path(ws).resolve()), "<ws>").replace(ws, "<ws>") for l in lines]


def differences(app_lines, page_lines, seed="*", allowed=None):
    """[(line number, the app's line, the page's line)] left after the allowed pairs. A line missing is shown as <no line>."""
    allowed = ALLOWED if allowed is None else allowed
    left = []
    for i in range(max(len(app_lines), len(page_lines))):
        a = app_lines[i] if i < len(app_lines) else "<no line>"
        p = page_lines[i] if i < len(page_lines) else "<no line>"
        if a == p:
            continue
        if any(e["app"] == a and e["page"] == p and e.get("reason") and e.get("seed", "*") in ("*", seed) for e in allowed):
            continue
        left.append((i + 1, a, p))
    return left


class Shim:
    """What app_check.Drive needs of a fixture: a folder of its own, an environment with a home of its own, and the workspace."""

    def __init__(self, base: Path, ws: Path, label: str):
        self.base = base / ("run-" + label)
        self.base.mkdir(parents=True)
        self.ws = ws
        self.env = app_compare.clean_env(app_compare.fresh_home(self.base, "home"))


def settled_rows(d, ws):
    """The rows the app draws. With the read helper running (0.88.0) they come from its `menu` document, which the app has once the
    helper has answered, and again when what the app passes in (the apps that work here) has reached it: they are read once the helper
    has sent its first document and two readings two seconds apart are the same. With no helper they are the page's rows at once."""
    state = d.ask("live")
    if state.get("error") or state.get("missing") or state.get("fatal"):          # an app before the helper answers `live` with an error
        return d.ask("rows").get("rows")
    end = time.time() + 40
    while time.time() < end and not state.get("applied", {}).get("menu"):
        time.sleep(0.3)
        state = d.ask("live")
    if not state.get("applied", {}).get("menu"):
        raise Cannot("the helper sent no menu document for %s in 40 seconds" % ws)
    last = None
    while time.time() < end + 20:
        rows = d.ask("rows").get("rows")
        if rows == last:
            return rows
        last = rows
        time.sleep(2)
    raise Cannot("the rows of %s did not settle" % ws)


def read_todo(d, ws):
    """(the app's Todo tab as lines, the page's own Todo rows as the same lines): the tab is drawn once the helper has sent its `todo`
    document and the page has said its tabs. Both are read from the one launch, on one clock, the one set of paths."""
    end = time.time() + 60
    while time.time() < end and not d.ask("todo").get("enabled"):
        time.sleep(0.4)
    if not d.ask("todo").get("enabled"):
        raise Cannot("the app drew no Todo tab for %s in 60 seconds" % ws)
    last = None
    while time.time() < end + 20:
        lines = d.ask("todo", rows=True).get("rows")
        if lines == last:
            return lines, app_check.page_rows_of_todo(d)
        last = lines
        time.sleep(1.5)
    raise Cannot("the Todo tab of %s did not settle" % ws)


def read_work(d, ws):
    """(the app's Your work list as lines, the page's own card as the same lines): the list is drawn once the helper has sent its `work`
    document. Both are read from the one launch."""
    end = time.time() + 60
    while time.time() < end and not d.ask("worklist").get("enabled"):
        time.sleep(0.4)
    if not d.ask("worklist").get("enabled"):
        raise Cannot("the app drew no Your work list for %s in 60 seconds" % ws)
    while time.time() < end and not d.ask("worklist").get("needsDrawn"):      # the card's lines come from the page's card, once it has loaded
        time.sleep(0.4)
    if not d.ask("worklist").get("needsDrawn"):
        raise Cannot("the app drew no Waiting on you now list for %s in 60 seconds" % ws)
    last = None
    while time.time() < end + 20:
        lines = d.ask("worklist", rows=True).get("rows")
        if lines == last:
            return lines, app_check.page_rows_of_work(d)
        last = lines
        time.sleep(1.5)
    raise Cannot("the Your work list of %s did not settle" % ws)


def read_once(app: Path, ws: Path, base: Path, label: str, todo: bool = False, work: bool = False):
    """(the app's rows, the page's menu message, the Todo comparison or None) from one launch of the app on the workspace."""
    copy = app_compare.retarget(app, ws, base, label)
    fx = Shim(base, ws, label)
    if JOBS_FROM and (Path(JOBS_FROM) / ws.name).is_dir():
        fx.env["GARRICK_JOBS_DIR"] = str(Path(JOBS_FROM) / ws.name)      # the jobs folder the seed's page was built with
    d = app_check.Drive(copy, fx, fx.base / "app.log", lists=work)      # the lists are off in every launch but one driven with the switch (0.90.1): --work needs them
    try:
        msg = None
        end = time.time() + 30
        while time.time() < end:
            sent = [m["menu"] for m in d.bridge() if "menu" in m]
            if sent:
                msg = sent[-1]
                break
            time.sleep(0.3)
        else:
            raise Cannot("the page of %s sent no menu message in 30 seconds" % ws)
        rows = settled_rows(d, ws)
        if not isinstance(rows, list):
            raise Cannot("the app answered no rows for %s" % ws)
        return rows, msg, (read_todo(d, ws) if todo else None), (read_work(d, ws) if work else None)
    finally:
        d.close()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Dump the app's menu and panel rows and compare them with the page's.")
    ap.add_argument("workspaces", nargs="*", help="a workspace, with its page built")
    ap.add_argument("--workspaces-file", metavar="LIST", help="a file with one workspace a line")
    ap.add_argument("--out", metavar="DIR", help="write each snapshot as DIR/<folder name>.txt")
    ap.add_argument("--twice", action="store_true", help="read each workspace by two launches and require the same bytes")
    ap.add_argument("--app-from", metavar="REV", help="build the app from REV's extras/status instead of this tree: an older app on this tree's pages")
    ap.add_argument("--jobs-from", metavar="DIR", help="DIR/<workspace folder name> is the jobs folder of that workspace, where there is one")
    ap.add_argument("--todo", action="store_true", help="also compare the app's Todo tab with the page's own Todo rows (name, place, action, date, meta line)")
    ap.add_argument("--work", action="store_true", help="also compare the app's Your work list with the page's own card (name, place, next step, touched, state, reason, chip)")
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
    base = Path(tempfile.mkdtemp(prefix="garrick-app-snapshot-"))
    differ = 0
    try:
        for s in spaces:
            if not (Path(s) / "System" / "generated" / "status.html").is_file():
                raise Cannot("%s has no page (System/generated/status.html): build it first." % s)
        first = Path(spaces[0]).resolve()
        tree = app_compare.archive_tree(args.app_from, base / "tree") if args.app_from else app_compare.copy_tree(base / "tree")
        app = app_compare.build(tree, first, base / "app", base, "snapshot")
        out = Path(args.out) if args.out else None
        if out:
            out.mkdir(parents=True, exist_ok=True)
        for n, s in enumerate(spaces):
            ws = Path(s).resolve()
            seed = ws.name
            rows, msg, todo, work = read_once(app, ws, base, "a%d" % n, args.todo, args.work)
            rows = normalise(rows, ws)
            if args.twice:
                again = read_once(app, ws, base, "b%d" % n)[0]
                if normalise(again, ws) != rows:
                    differ += 1
                    print("UNSTABLE   %s: two launches gave different rows" % seed)
                    continue
            left = differences(rows, page_rows(msg), seed)
            if todo is not None:
                mine, theirs = normalise(todo[0], ws), normalise(todo[1], ws)
                if out:
                    (out / (seed + ".page-todo.txt")).write_text("\n".join(theirs) + "\n", encoding="utf-8")
                left += [(i, "todo " + a, "todo " + p) for i, a, p in differences(mine, theirs, seed)]
                rows = rows + mine
            if work is not None:
                mine, theirs = normalise(work[0], ws), normalise(work[1], ws)
                if out:
                    (out / (seed + ".page-work.txt")).write_text("\n".join(theirs) + "\n", encoding="utf-8")
                left += [(i, "work " + a, "work " + p) for i, a, p in differences(mine, theirs, seed)]
                rows = rows + mine
            if out:
                (out / (seed + ".txt")).write_text("\n".join(rows) + "\n", encoding="utf-8")
            if left:
                differ += 1
                print("DIFFERENT  %s" % seed)
                for i, a, p in left:
                    print("  line %d\n    app:  %s\n    page: %s" % (i, a, p))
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
    print("%d of %d workspaces differ" % (differ, len(spaces)) if differ else "all %d workspaces match the page's rows" % len(spaces))
    return 1 if differ else 0


if __name__ == "__main__":
    sys.exit(main())
