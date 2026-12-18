#!/usr/bin/env python3
"""The status extra's entry: the duties and Explore's page for a Garrick workspace. It builds no page.

    python3 status.py [--workspace FOLDER] [--no-graph] [--no-cmux]

Until 0.98.0 this file built the status page, System/generated/status.html. The Garrick app draws every card itself from the
read helper's documents (live.py, 0.97.0), so no build writes that page any more, and an update takes the last one away. What a
build did in passing is left, and this entry does it, for the installer, the nightly job and the tools that run it:

- **The three duties** (duties.py): the outbox, the check's kept result (System/generated/status.check.json) and the release
  check, each under its own lock. Never the tidy-ups, which only a person's Refresh in the app starts.
- **Explore's own page**, System/generated/explore.html, through explore.py's writer. `--no-graph` takes it away instead;
  `--no-cmux` leaves cmux out of its launchers. A run without `--same-flags` keeps the two in System/generated/status.flags.json,
  as a page build did until 0.97.0; `--same-flags` (the nightly job, the tools) reads them there, and so does the app's write.

Every other flag an older app, job or tool passes (`--reuse-check`, `--settle`, `--out`, `--asked`, ...) is taken
and changes nothing, so `garrick_lib.status_command` keeps working as it is and makes the same command. It prints one line
and exits 0.

The page's readers stay beside this file, in modules with no page markup (status_reads.py, status_rows.py, context_lines.py),
and this file runs them in its own namespace, so a caller that loads status.py as a library (duties.py, for the tidy-ups) finds
every name it used. Standard library only, Python 3.9 or later.
"""

from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import hashlib
import html
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.parse
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

try:
    import fcntl
except ImportError:       # no file locks here: a file is still renamed whole
    fcntl = None

sys.dont_write_bytecode = True


# The readers, the rows of Waiting on you now and the Context card's lines (0.98.0, P7i), run here in this file's namespace, so a
# caller that loads status.py as a library reads them as it always did. The read helper and Explore's writer load them, never this file.
_INCLUDED = True
for _name in ("status_reads", "context_lines", "status_rows"):
    _path = Path(__file__).resolve().with_name(_name + ".py")
    exec(compile(_path.read_text(encoding="utf-8"), str(_path), "exec"), globals())
del _name, _path


def is_workspace(folder: Path) -> bool:
    return finder().is_workspace(folder)


def find_workspace(given: Optional[str]) -> Path:
    """The folder named, or the one this runs in. A named folder must hold System/rules.md and Zones/, so a mistyped path
    stops here instead of gaining a System/generated/ of its own (workspace_find.py)."""
    return finder().find_workspace(given)


def visible_dirs(folder: Path) -> List[Path]:
    return finder().subfolders(folder)


def _sibling(name: str, key: str):
    spec = importlib.util.spec_from_file_location(key, str(Path(__file__).resolve().with_name(name)))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Run a Garrick workspace's duties and write Explore's page. No page is built.")
    ap.add_argument("--workspace", help="the workspace folder (default: GARRICK_WORKSPACE, or the folder this runs in)")
    ap.add_argument("--no-graph", action="store_true", help="write no Explore page, and take away the one there is")
    ap.add_argument("--no-cmux", action="store_true", help="leave cmux out of Explore's launchers")
    # The page build's own flags, taken and changing nothing. They are named here, so garrick_lib.status_command, which passes
    # --reuse-check only to a builder that knows it, still makes the command it always made.
    for flag in ("--same-flags", "--asked", "--open", "--no-obsidian"):
        ap.add_argument(flag, action="store_true", help=argparse.SUPPRESS)
    for flag in ("--out", "--obsidian", "--settle"):
        ap.add_argument(flag, help=argparse.SUPPRESS)
    for flag in ("--also", "--moved"):
        ap.add_argument(flag, action="append", default=[], help=argparse.SUPPRESS)
    ap.add_argument("--reuse-check", nargs="?", const="inf", help=argparse.SUPPRESS)
    args, _ = ap.parse_known_args(argv)       # and a flag no build ever had: taken too
    ws = find_workspace(args.workspace)
    if not (ws / "System").is_dir():
        print("status: %s is not a workspace; nothing done." % ws, file=sys.stderr)
        return 1
    try:
        prefs().migrate(ws)                   # choices a Garrick before 0.25.0 left in System/generated/, kept where they belong
    except Exception:
        pass
    done = _sibling("duties.py", "garrick_status_duties").run(ws)
    said = ", ".join("%s %s" % (name, "busy" if r.get("busy") else "not run" if r.get("no-lock") else "done") for name, r in done.items())
    explore = "no Explore page"
    try:
        ex = _sibling("explore.py", "garrick_status_explore")
        kept = ex.flags_path(ws)
        if args.same_flags:                   # the nightly job and the tools: the flags a person chose, kept beside Explore's page
            words = stored_words(kept) if kept.is_file() else []
            args.no_graph, args.no_cmux = args.no_graph or "--no-graph" in words, args.no_cmux or "--no-cmux" in words
        elif args.no_graph or args.no_cmux or kept.is_file():      # a run by hand: its flags are the choice now, as a build's were
            ex.keep_flags(ws, [w for w, on in (("--no-graph", args.no_graph), ("--no-cmux", args.no_cmux)) if on])
        if args.no_graph:
            ex.write(ws, drawn=None)
        else:
            launchers = tuple(k for k in launchers_installed() if k != "cmux") if args.no_cmux else None
            if ex.write(ws, drawn=ex.page(ws, launchers=launchers)):
                explore = "Explore's page written"
    except Exception as e:
        print("status: Explore's page was not written (%s)." % e, file=sys.stderr)
    print("status: duties (%s); %s. No page is built." % (said or "none", explore))
    return 0


if __name__ == "__main__":
    sys.exit(main())
