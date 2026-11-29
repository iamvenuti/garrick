"""The workspaces the contract tests of the menu and of Todo build (no test of its own).

Every name is invented. `make(root)` is test_view_model's workspace (Work, Home with parked work and a done thread, Garden whose
notes are links into Home, Linked, which is a link to a zone) with the cases the readers' names turn on added: the same thread
name in two projects of one zone and in two zones, two projects of one name, a project with no thread notes, and a hub that
keeps its own resume point beside threads.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import sys
from pathlib import Path

sys.dont_write_bytecode = True

from fixtures import project_hub, thread_note, write  # noqa: E402
from test_view_model import make_workspace  # noqa: E402

CLOCK = dt.datetime(2026, 11, 22, 9, 0, 0)       # the one frozen clock: every contract test counts from it
TODAY = CLOCK.date()


def make(root: Path) -> Path:
    root = Path(root)
    make_workspace(root)
    work, home = root / "Zones" / "Work", root / "Zones" / "Home"
    # The same thread name in two projects of Work, and in a project of Home that shares the name of one of Work's.
    write(work / "Cedar" / "Cedar.md", project_hub("Work", "Cedar", "cedar", ["Fence", "Pricing"]))
    write(work / "Cedar" / "Threads" / "Fence" / "Fence.md", thread_note("Cedar", "Fence", "cedar"))
    write(work / "Cedar" / "Threads" / "Pricing" / "Pricing.md", thread_note("Cedar", "Pricing", "cedar"))
    # A project with no thread notes, a note of its own: its own single thread.
    write(work / "Harbour" / "Harbour.md", "---\ntitle: Harbour\ntype: project\nstatus: active\nparty: harbour\n---\n\n# Harbour\n")
    todo_cases(root)
    return root


def todo_cases(root: Path) -> None:
    """What the Todo tab turns on: a chase day that is today, a chase day that has not come, a line late by its due day, a line
    with a bad date, two follow-up records (one names a note, one tries to leave the workspace), and a chase-days setting."""
    work = Path(root) / "Zones" / "Work"
    text = (work / "Todo.md").read_text(encoding="utf-8")
    text = text.replace("## Done", "").replace("## Inbox", "- [ ] Before any heading\n\n## Inbox", 1)
    write(work / "Todo.md", text + "- [x] Sent the quote ✅ 2026-11-22\n" + "- [ ] [[Cedar/Threads/Fence/Fence|Fence]]: Chase Theo for the volumes 📅 2026-11-30 #waiting ⏳ 2026-11-22\n"
          "- [ ] Chase Dana for the sheet #waiting ⏳ 2026-11-29\n- [ ] Pay the invoice 📅 2026-11-21\n- [ ] A line with a bad day 📅 2026-13-45\n"
          "- [ ] Send the plan 📅 2026-11-22\n\n## Not a known heading\n\n- [ ] A loose one\n")
    keys = {}
    import view_todo
    for line in ("- [ ] [[Cedar/Threads/Fence/Fence|Fence]]: Chase Theo for the volumes 📅 2026-11-30 #waiting ⏳ 2026-11-22",
                 "- [ ] [[Fence]]: Order posts 📅 2026-11-20 #waiting ⏳ 2026-11-21"):
        keys[line] = view_todo.key(line)
    k_work, k_home = list(keys.values())
    write(work / ".todo-followups.json", json.dumps({k_work: {"result": "no sign", "person": "Theo Marsh", "since": "2026-11-15",
                                                              "source": "../Home/Todo.md"}}))
    write(Path(root) / "Zones" / "Home" / ".todo-followups.json",
          json.dumps({k_home: {"result": "delivered", "person": "Jo Birch", "title": "Re: posts", "date": "2026-11-21",
                               "source": "Zones/Home/Cedar/Cedar.md"}, "stale-key": {"result": "no sign"}, "bad": "text"}))
    write(Path(root) / "System" / "garrick-checks.json", json.dumps({"todo-chase-days": {"Work": 3}}))


def sessions_for(root: Path, **states: str) -> dict:
    """{resolved folder: state} for folders under the workspace: `sessions_for(root, **{"Zones/Work/Cedar": "working"})` is
    spelt with a dict, since a path is no keyword."""
    return {os.path.realpath(str(Path(root) / rel)): state for rel, state in states.items()}
