"""Transcripts of both hosts for test_recover, in the shapes real sessions of Claude Code 2.1.358 and Codex 0.179.0 have.

Every session is invented. A builder adds one record at a time, a minute apart, and `save` puts the file where the
host keeps it, last changed when its last record came.
"""

from __future__ import annotations

import datetime
import json
import os
import uuid
from pathlib import Path


def iso(at: float) -> str:
    return datetime.datetime.fromtimestamp(at, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.") + "120Z"


class Claude:
    host = "claude-code"

    def __init__(self, cwd, at, entry="cli", sid=None):
        self.cwd, self.at, self.entry, self.id = str(cwd), at, entry, sid or str(uuid.uuid4())
        self.rows, self.n = [], 0

    def row(self, kind, content, **more):
        self.at += 60
        d = {"type": kind, "isSidechain": False, "message": {"role": kind, "content": content}, "timestamp": iso(self.at),
             "cwd": self.cwd, "sessionId": self.id, "version": "2.1.358"}
        if self.entry is not None:
            d["entrypoint"] = self.entry
        d.update(more)
        self.rows.append(d)
        return self

    def user(self, text, **more):
        return self.row("user", text, **more)

    def says(self, text):
        return self.row("assistant", [{"type": "text", "text": text}])

    def tool(self, name, given, out="ok", error=False, **more):
        self.n += 1
        self.row("assistant", [{"type": "tool_use", "id": "t%d" % self.n, "name": name, "input": given}])
        if out is not None:
            self.at -= 59
            self.row("user", [{"type": "tool_result", "tool_use_id": "t%d" % self.n, "content": out, "is_error": error}], **more)
        return self

    def run(self, command, out="ok"):
        return self.tool("Bash", {"command": command}, out)

    def write(self, path, text="x"):
        return self.tool("Write", {"file_path": str(path), "content": text})

    def read(self, path, out="ok"):
        return self.tool("Read", {"file_path": str(path)}, out)

    def lines(self):
        return [json.dumps(r, ensure_ascii=False) for r in self.rows]

    def folder(self, home):
        return Path(home) / ".claude" / "projects" / ("p-" + self.id[:8])

    def save(self, home, tail="", mtime=None):
        folder = self.folder(home)
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / (self.id + ".jsonl")
        path.write_text("\n".join(self.lines()) + "\n" + tail, encoding="utf-8")
        os.utime(str(path), (mtime or self.at + 1,) * 2)
        return path


class Codex:
    host = "codex"

    def __init__(self, cwd, at, source="cli", sid=None, thread_source="user"):
        self.cwd, self.at, self.id = str(cwd), at, sid or str(uuid.uuid4())
        self.rows, self.n = [], 0
        meta = {"id": self.id, "cwd": self.cwd, "originator": "codex_exec" if source == "exec" else "codex-tui", "thread_source": thread_source}
        if source is not None:
            meta["source"] = source
        self.add("session_meta", meta)
        self.add("turn_context", {"cwd": self.cwd})

    def add(self, kind, payload):
        self.at += 60
        self.rows.append({"timestamp": iso(self.at), "type": kind, "payload": payload})
        return self

    def user(self, text):
        return self.add("response_item", {"type": "message", "role": "user", "content": [{"type": "input_text", "text": text}]})

    def says(self, text):
        return self.add("response_item", {"type": "message", "role": "assistant", "content": [{"type": "output_text", "text": text}]})

    def script(self, text, out="ok"):
        self.n += 1
        self.add("response_item", {"type": "custom_tool_call", "call_id": "c%d" % self.n, "name": "exec", "input": text})
        if out is not None:
            self.at -= 59
            self.add("response_item", {"type": "custom_tool_call_output", "call_id": "c%d" % self.n, "output": [{"type": "input_text", "text": out}]})
        return self

    def run(self, command, out="ok"):
        return self.script("let r=await tools.exec_command({cmd:%s,yield_time_ms:30000});text(r.output)\n" % json.dumps(command), out)

    def read(self, path, out="ok"):
        return self.run("cat '%s'" % path, out)

    def write(self, path, text="x"):
        return self.script("text(await tools.apply_patch(%s))\n" % json.dumps(
            "*** Begin Patch\n*** Add File: %s\n+%s\n*** End Patch" % (path, text)), "{}")

    def lines(self):
        return [json.dumps(r, ensure_ascii=False) for r in self.rows]

    def save(self, home, tail="", mtime=None):
        folder = Path(home) / ".codex" / "sessions" / "2026" / "12" / "25"
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / ("rollout-2026-12-25T10-00-00-%s.jsonl" % self.id)
        path.write_text("\n".join(self.lines()) + "\n" + tail, encoding="utf-8")
        os.utime(str(path), (mtime or self.at + 1,) * 2)
        return path


HOSTS = (Claude, Codex)
