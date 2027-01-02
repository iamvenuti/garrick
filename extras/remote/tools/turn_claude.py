#!/usr/bin/env python3
"""turn_claude.py: Claude Code as the engine of a session that Garrick drives (#1018): its stream of JSON lines, in and out. turn_engine.py says what an engine is;
turn_start.py holds its command, its settings and the trial of the read guard.

**It trusts nothing in the stream.** A line that does not parse, a tool that was not to be there, a call that ran without having asked, and settings that were
not taken each stop the turn.

Standard library only: it runs on the Python macOS ships.
"""

from __future__ import annotations

import json
import os
import sys

sys.dont_write_bytecode = True

try:
    from . import session_start as ss, turn_engine, turn_record as tr, turn_sort as sort, turn_start as begin
except ImportError:
    import session_start as ss
    import turn_engine
    import turn_record as tr
    import turn_sort as sort
    import turn_start as begin

NAME = "Claude Code"
MODES = ss.MODES
Over, MOST_TEXT = turn_engine.Over, turn_engine.MOST_TEXT


def exe():
    return ss.claude()


def can(program, seconds=10) -> tuple:
    return begin.can(program, seconds)


def trial(root, rec, walled, hooks, folder, closed, guard_dir) -> dict:
    """The settings of a start, once the guard in them answered as it should. Raises turn_start.Stop."""
    made = begin.settings(hooks, folder / "began", closed, ss.home(), os.environ.get("GARRICK_JOBS_DIR", ""))
    begin.trial(made, rec["ws"], rec["zone"], walled, ss.home(), rec["conversation"], guard_dir)
    return made


class Engine:
    EXACT = False
    FILES = ("rules.md", "settings.json", "began")

    def __init__(self, turn):
        self.turn, self.names, self.asked, self.checked, self.guard_run = turn, {}, set(), False, ""

    def prepare(self, rules):
        t = self.turn
        made = trial(t.root, t.rec, t.place.walled, t.hooks, t.dir, t.closed, t.guard_dir)
        self.guard_run = made["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
        t.lay("rules.md", rules)
        t.lay("settings.json", json.dumps(made))
        t.leave("began")

    def argv(self):
        t = self.turn
        return begin.argv(t.exe, t.mode, t.dir / "rules.md", t.dir / "settings.json", t.ws, t.rec["conversation"], t.rec["opened"])

    def environment(self):
        return begin.environment()

    def first(self, prompt):
        self.turn.send({"type": "control_request", "request_id": "init", "request": {"subtype": "initialize", "hooks": {}}})
        self.turn.send({"type": "user", "message": {"role": "user", "content": prompt}, "parent_tool_use_id": None, "session_id": ""})

    def tick(self):
        """Claude Code says that it works by its settings in its stream, before the first call that asks."""

    # -------------------------------------------------------------- the stream

    def line(self, raw):
        t = self.turn
        try:
            m = json.loads(raw.decode("utf-8"))
            kind = m.get("type")
        except (ValueError, AttributeError, RecursionError):
            raise Over("stream")
        if kind == "system" and m.get("subtype") == "init":
            tools = m.get("tools")
            if m.get("session_id") != t.rec["conversation"] or m.get("permissionMode") not in ss.MODES or not isinstance(tools, list) \
                    or any(x not in sort.TOOLS and not str(x).startswith("mcp__") for x in tools):
                raise Over("loose")
            if not t.rec["opened"]:
                t.rec = tr.change(t.root, t.sid, opened=True) or t.rec
        elif kind == "control_request":
            self.request(m)
        elif kind == "assistant":
            self.in_force()
            for b in self.blocks(m):
                if b.get("type") == "text":
                    t.last = str(b.get("text") or "")[:MOST_TEXT]
                elif b.get("type") == "tool_use":
                    if b.get("name") not in sort.TOOLS and not sort.CONNECTOR.fullmatch(str(b.get("name"))):
                        raise Over("loose")
                    self.names[str(b.get("id"))] = b["name"]
        elif kind == "user":
            for b in self.blocks(m):
                if b.get("type") == "tool_result" and not b.get("is_error"):
                    name = self.names.get(str(b.get("tool_use_id")))
                    if name is not None and name not in sort.FREE and str(b.get("tool_use_id")) not in self.asked:
                        raise Over("loose")                         # something ran that Garrick was not asked about
        elif kind == "result":
            self.in_force()
            t.result = m

    @staticmethod
    def blocks(m):
        got = m.get("message")
        got = got.get("content") if isinstance(got, dict) else None
        return [b for b in got if isinstance(b, dict)] if isinstance(got, list) else []

    def in_force(self):
        """The start's settings were taken: their hook left its mark for this very conversation."""
        if self.checked:
            return
        try:
            self.checked = (self.turn.dir / "began").read_text(encoding="utf-8") == self.turn.rec["conversation"]
        except (OSError, UnicodeDecodeError):
            self.checked = False
        if not self.checked:
            raise Over("loose")

    # -------------------------------------------------------------- a call that asks

    def request(self, m):
        rid, r = m.get("request_id"), m.get("request")
        if not isinstance(r, dict) or not isinstance(rid, str):
            raise Over("stream")
        if r.get("subtype") != "can_use_tool":
            return self.turn.send({"type": "control_response", "response": {"subtype": "error", "request_id": rid, "error": "Garrick does not answer that."}})
        self.in_force()
        return self.turn.request(rid, r)

    def guard(self, tool, given):
        t = self.turn
        return begin.guard(self.guard_run, begin.event(tool, given, t.cwd, t.rec["conversation"]), t.cwd, ss.home())

    def files(self, names):
        """Of a list of files, the ones that the read guard lets this session read, or None."""
        t = self.turn
        return begin.guard_files(self.guard_run, names, t.cwd, t.rec["conversation"], ss.home())

    def yes(self, rid, r, changed=None):
        self.asked.add(str(r.get("tool_use_id")))
        self.turn.send({"type": "control_response", "response": {"subtype": "success", "request_id": rid, "response": {"behavior": "allow", "updatedInput": changed or r["input"]}}})

    def no(self, rid, say):
        self.turn.send({"type": "control_response", "response": {"subtype": "success", "request_id": rid, "response": {"behavior": "deny", "message": say}}})

    # -------------------------------------------------------------- a turn that is over

    def bad(self):
        return self.turn.result.get("subtype") != "success" or self.turn.result.get("is_error")

    def said(self):
        return self.turn.result.get("result")
