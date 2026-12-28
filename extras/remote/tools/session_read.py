#!/usr/bin/env python3
"""session_read.py: what one transcript says, for `session_status` (#1034). It only reads.

A process of its own, as line_check.py is: the service never loads a file of the workspace into itself. One request as JSON on stdin (the
workspace, the home folder, the transcript and the conversation's id), one answer as JSON on stdout: the state and the wait as the
workspace's own agents_working.py reads them, the open marker of a permission prompt, and the last tool call that has its result. Of a
call only the tool's name and the time go out. Standard library only.
"""

from __future__ import annotations

import json
import os
import runpy
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True


def last_done(records):
    """(the name, the time) of the last tool call of a transcript that has its result, or None."""
    called, last = {}, None
    for d in records:
        message = d.get("message") if isinstance(d.get("message"), dict) else {}
        content = message.get("content")
        for x in content if isinstance(content, list) else []:
            if not isinstance(x, dict):
                continue
            if d.get("type") == "assistant" and x.get("type") == "tool_use":
                called[str(x.get("id") or "")] = x.get("name")
            elif d.get("type") == "user" and x.get("type") == "tool_result" and str(x.get("tool_use_id") or "") in called:
                last = (called.pop(str(x.get("tool_use_id"))), str(d.get("timestamp") or ""))
    return last


def read(ask: dict) -> dict:
    core = runpy.run_path(str(Path(ask["workspace"]) / "System" / "status" / "agents_working.py"))
    path = Path(ask["transcript"])
    mtime = path.stat().st_mtime
    got = core["read"](path)
    mark = core["prompted"](Path(ask["home"]), ask["conversation"], mtime, time.time())
    return {"state": got["state"], "waits": got["waits"], "since": got["since"], "last": last_done(core["records"](path)),
            "mark": {"tool": mark["tool"], "since": mark["since"]} if mark else None}


if __name__ == "__main__":
    asked, answer = json.loads(sys.stdin.read()), sys.stdout
    sys.stdout = sys.stderr
    os.umask(0o077)
    answer.write(json.dumps(read(asked)))
