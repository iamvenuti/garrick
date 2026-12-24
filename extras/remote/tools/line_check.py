"""line_check.py: whether each Todo change names exactly one line, asked before the first one runs.

A process of its own, as run_op.py is: the service never loads the page action into itself. One request as JSON on stdin (the workspace, the
zone, the changes in order), a list of words as JSON on stdout: "" for a change that finds its line, else why not.

There is no matching here. The line is found by the page action's own `session_line`, which the change itself runs, and what an earlier change
of the list does to the Todo list is done by the same functions of todo_lines.py and intake.py, to a copy of the list in the folder this
runs in. So a line may be named by the words an earlier change gives it, and one that an earlier change ticks is no longer open. The zone is
only read. Standard library only.
"""

from __future__ import annotations

import datetime
import json
import os
import runpy
import sys
from pathlib import Path

sys.dont_write_bytecode = True


def changed(core, tl, ws: Path, zone: Path, verb: str, f: dict, key: str) -> None:
    """The change, made to the copy."""
    day = datetime.date.fromisoformat(f["date"]) if f.get("date") else None
    here, name = str(zone), "Todo.md"
    if verb == "todo-done":
        tl.done(here, name, key)
    elif verb == "todo-undo":
        tl.undo(here, name, key)
    elif verb == "todo-date":
        tl.set_date(here, name, key, day)
    elif verb == "todo-edit":
        tl.reword(here, name, key, f["text"])
    elif verb == "todo-retire":
        tl.take(here, name, key)
    elif verb == "todo-add":
        tl.add(here, f["text"], f["target"].split("/")[-1] if f.get("target") else None, day)
    elif verb == "note-add":
        intake = core["intake_lib"](ws)
        for line in intake.owed(f["text"]):
            intake.add_todo(zone, f.get("thread") or f["project"], line, ("note", "note.md"))


def check(ask: dict) -> list:
    ws, name = Path(ask["workspace"]), ask["zone"]
    core = runpy.run_path(str(ws / "System" / "status" / "page_action.py"))
    tl, copy = core["todo_lines"](), Path.cwd().resolve()
    zone = copy / "Zones" / name
    zone.mkdir(parents=True)
    (zone / "Todo.md").write_bytes((ws / "Zones" / name / "Todo.md").read_bytes())
    out = []
    for verb, f in ask["changes"]:
        key, words = "", ""
        if "line" in f:
            try:
                key = core["session_line"](copy, {"verb": verb, "zone": name, "file": "Todo.md", "line": f["line"]})["key"]
            except core["Refused"] as e:
                words = str(e)
        if not words:
            try:
                changed(core, tl, ws, zone, verb, f, key)
            except Exception as e:                          # an add that the list refuses is said when it runs; a line's own change is said now
                words = (str(e) or "that line cannot be changed") if "line" in f else ""
        out.append(words)
    return out


if __name__ == "__main__":
    asked, answer = json.loads(sys.stdin.read()), sys.stdout
    sys.stdout = sys.stderr
    os.umask(0o077)
    answer.write(json.dumps(check(asked)))
