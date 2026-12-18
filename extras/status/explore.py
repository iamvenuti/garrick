#!/usr/bin/env python3
"""explore.py: Explore's own page, System/generated/explore.html, written by a writer of its own (0.96.0, P6f), as guide.py writes the Guide's.

The Mac app shows Explore in a view of its own (AppExplore.swift) and the Overview's graph card is made from the same page. Until 0.96.0 only a
build of the status page wrote it, so with no page built Explore kept the notes of the last build. Now:

- `status.py`'s entry (the installer, the nightly job and the tools run it) calls `write()`, which puts the page in place or, with
  `--no-graph`, takes it away. Since 0.98.0 no build of the status page draws anything else (P7j);
- the app runs `explore.py --workspace WS` when the read helper says Explore's page is older than the notes it draws (`stale` in the helper's
  `explore` document), with the `--no-graph` and `--no-cmux` it was built with (make-app.sh's flags). The helper never writes it.

Run on its own, `page()` draws the page from the same inputs a build reads, with Explore's own functions (`explore_page.graph_cards`,
`explore_page.explore_page`; in `status.py` until 0.98.0), loaded beside this file: the notes and their links, each thread's late next action, the
check's kept result (the check is never run here), the zones' colours, the launchers this Mac has. The flags kept in
System/generated/status.flags.json decide whether there is a graph at all (`--no-graph`) and whether cmux counts (`--no-cmux`). A run of
`status.py` without `--same-flags` keeps the flags it was given there, as a page build did until 0.97.0, and so does a run of this file given
either flag (the app's); a run given neither reads them and leaves them. An update keeps the file (0.98.0), so a choice outlives the page.
Nothing else in the workspace changes; only the page and that file are written.
Standard library only, Python 3.9 or later.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import importlib.util
import os
import signal
import sys
from pathlib import Path
from typing import List, Optional

GENERATED = ("System", "generated")
PAGE_NAME = "explore.html"
_ST = None


def status_mod():
    """Explore's page and what it reads (`explore_page.py`, which takes `status_reads.py` and `mark.py`), beside this file, loaded once under the
    name those modules give each other. `status.py`, the page builder, is not loaded (0.98.0, P7i)."""
    global _ST
    if _ST is None:
        here = Path(__file__).resolve().parent
        key = "garrick_beside_%s_%s" % ("explore_page", hashlib.sha1(str(here).encode("utf-8")).hexdigest()[:12])
        mod = sys.modules.get(key)
        if mod is None:
            spec = importlib.util.spec_from_file_location(key, str(here / "explore_page.py"))
            mod = importlib.util.module_from_spec(spec)
            sys.modules[key] = mod
            try:
                spec.loader.exec_module(mod)
            except BaseException:
                sys.modules.pop(key, None)
                raise
        _ST = mod
    return _ST


def kept_result(st, ws: Path, out: Path, now) -> Optional[dict]:
    """The check's kept result, never a run of the check. The page names the workspace as its build was given it; the same folder given
    by another path (a link, `/var` for `/private/var`) reads that result too."""
    store = st.check_file(out)
    C = st.check(ws, store, 1, now)
    if C and C.get("pending"):
        try:
            import json
            said = json.loads(store.read_text(encoding="utf-8")).get("workspace")
            if isinstance(said, str) and said != str(ws) and os.path.samefile(said, ws):
                C = st.check(Path(said), store, 1, now)
        except (OSError, ValueError, AttributeError):
            pass
    return C


def page(ws: Path, now: Optional[dt.datetime] = None, launchers: Optional[tuple] = None, status=None) -> Optional[str]:
    """Explore's page, as a build of the status page draws it for the same workspace and clock; None when the last build was told to draw
    no graph. `launchers` is what this Mac has (by default what the readers find, less cmux when the last build was told --no-cmux)."""
    st = status or status_mod()
    now = now or dt.datetime.now()
    out = ws.joinpath(*GENERATED, "status.html")
    words = st.stored_words(st.flags_file(out)) if st.flags_file(out).is_file() else []
    if "--no-graph" in words:
        return None
    if launchers is None:
        launchers = tuple(k for k in st.launchers_installed() if not ("--no-cmux" in words and k == "cmux"))
    st._SAID.clear()
    st._NURTURE.pop(ws, None)
    launch = tuple(launchers)
    cmux = bool(launch)
    link = st.Links(ws)
    model = st.view_model(ws, today=now.date())
    T = st.threads(ws, model)
    C = kept_result(st, ws, out, now)                     # the kept result: the check never runs here
    lists = st.todo_lists(ws, link, now.date(), model)
    st.thread_actions(T, lists, C, ws)
    urgent = {(r["zone"], r["project"], "" if r["note"] == r["hub"] else r["thread"])
              for z in T.values() for r in z["rows"] if r.get("late")}
    S = st.sessions(ws)
    acting = True
    DK = S is not None and acting and st.desk_ready()
    _, card, _ = st.graph_cards(ws, T, link, now, cmux, acting, S, DK, urgent, model, st.graph_styles(ws), st.zone_styles(ws))
    return st.explore_page(card, launch, st.shared_launchers(ws), now, st.zone_css())


NOT_GIVEN = object()


def write(ws: Path, out: Optional[Path] = None, drawn=NOT_GIVEN, status=None, put=None) -> Optional[Path]:
    """Puts Explore's page in place whole (a file beside it, then renamed), or takes it away when there is no graph. `drawn` is a page
    already drawn (status.py's entry hands `page()`'s, or None for `--no-graph`): it is written as it is. The path written, or None."""
    out = out or ws.joinpath(*GENERATED, PAGE_NAME)
    if drawn is NOT_GIVEN:
        status = status or status_mod()
        drawn = page(ws, status=status)
    if not drawn:
        try:
            out.unlink()
        except FileNotFoundError:
            pass
        return None
    out.parent.mkdir(parents=True, exist_ok=True)
    (put or (status or status_mod()).write_page)(out, drawn)
    return out


PAGE_FLAGS = ("--no-graph", "--no-cmux")


def flags_path(ws: Path) -> Path:
    """Where the page flags are kept: the name a build of the status page kept them under, beside Explore's page, never committed."""
    return ws.joinpath(*GENERATED, "status.flags.json")


def keep_flags(ws: Path, words) -> None:
    """Keep exactly the page flags among `words` ({"args": [...]}, as a build did until 0.97.0), written whole."""
    import json
    st = status_mod()
    path = flags_path(ws)
    path.parent.mkdir(parents=True, exist_ok=True)
    st.write_page(path, json.dumps({"args": [w for w in PAGE_FLAGS if w in words]}, ensure_ascii=False) + "\n")


def _stop(signum, frame):
    raise SystemExit(1)


def main(argv: Optional[List[str]] = None) -> int:
    # The app stops a write that takes too long with SIGTERM: it ends as an exception, and write_page takes its file beside the page away.
    signal.signal(signal.SIGTERM, _stop)
    ap = argparse.ArgumentParser(description="Write Explore's own page, System/generated/explore.html.")
    ap.add_argument("--workspace", required=True, help="the workspace's root folder")
    ap.add_argument("--no-graph", action="store_true", help="draw no graph: take the page away, and keep the choice")
    ap.add_argument("--no-cmux", action="store_true", help="leave cmux out of the launchers, and keep the choice")
    a, _ = ap.parse_known_args(argv)          # an app's other flags, such as an old --obsidian, are taken and change nothing
    ws = Path(os.path.realpath(os.path.expanduser(a.workspace)))
    if not (ws / "System").is_dir():
        print("explore: %s is not a workspace; nothing written." % ws, file=sys.stderr)
        return 1
    if a.no_graph or a.no_cmux:
        keep_flags(ws, [w for w, on in zip(PAGE_FLAGS, (a.no_graph, a.no_cmux)) if on])
    write(ws)
    return 0


if __name__ == "__main__":
    sys.exit(main())
