#!/usr/bin/env python3
"""turn_hold.py: the holder of one turn of a session that Garrick drives: a process of its own, for as long as the turn lasts (#1018).

    turn_hold.py hold ROOT SESSION TURN EXE MODE            the prompt on standard input

It holds `<session>/run` locked for as long as it lives, so a service that restarts finds the turn again, and one that died is told from one that works. It
starts Claude Code in the zone's folder, writes the prompt to its standard input, and reads its stream line by line. Before each tool Claude Code
asks, and this answers by turn_sort.judge and, for a file and a plain command, by the read guard as well:

    run       goes on at once
    refuse    is told no
    chat, outside     waits for the owner, as an approval of turn_record, 15 minutes at most; no answer is a no

**It trusts nothing in the stream.** A line that does not parse, one that is too long, a tool that was not to be there, a call that ran without having asked,
and settings that were not taken each stop the turn, and what waits with it.

**It ends the turn** when it is told to, when its time is over, and when the owner's own settings no longer let it work (turn_record.still): the switch, the zone,
the connection. It looks every LOOK seconds, and again before it lets anything go on that waited.

Standard library only: it runs on the Python macOS ships.
"""

from __future__ import annotations

import contextlib
import fcntl
import json
import os
import select
import signal
import subprocess
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import session_start as ss  # noqa: E402
import turn_copy  # noqa: E402
import turn_record as tr  # noqa: E402
import turn_sort as sort  # noqa: E402
import turn_start as begin  # noqa: E402
import turn_tell as tell  # noqa: E402
import turn_words as words  # noqa: E402

LONGEST = 2 * 3600                  # seconds of a turn, its waits included
LOOK = 2                            # seconds between two looks at whether the owner still lets it
MOST_LINE = 16_000_000              # bytes of one line of the stream
MOST_STREAM = 400_000_000           # and of all of it
MOST_TEXT = 200_000                 # characters of an answer that are kept
MOST_WAITING = 5                    # approvals at once in one turn
MOST_ASKED = 40                     # and in all of it
LEAVING = 10                        # seconds Claude Code has to end by itself after its answer
PROMPT = "The owner's message:\n\n%s"

NO = "The owner said no. Do not try another way."
NO_ANSWER = "The owner did not answer within 15 minutes, so it did not run. Do not try another way."
CHANGED = "That file changed after the owner was asked, so it did not run. Look at it again before you ask again."
MANY = "Too many actions already wait for the owner. Stop here, and say what is left."
ENDED = "This session is being stopped."

WHY = {"told": "The turn was stopped.", "off": "The owner's settings at the Mac no longer let this session work, so the turn was stopped.",
       "long": "The turn took more than two hours, so it was stopped.", "stream": "Claude Code gave more than Garrick reads, or something it could not read, so the turn was stopped.",
       "loose": "Claude Code did not work with the rules that Garrick gave it, so the turn was stopped.", "died": "Claude Code ended without an answer.",
       "error": "Claude Code ended the turn with an error.", "holder": "Something failed in Garrick, so the turn was stopped."}


class Over(Exception):
    """Stop the turn, for one of WHY's reasons."""


class Turn:
    def __init__(self, root, sid, n, exe, mode, prompt):
        self.root, self.sid, self.n, self.exe, self.mode, self.prompt = Path(root), sid, n, exe, mode, prompt
        self.rec = tr.session(root, sid)
        self.now = tr.turn(root, sid)
        if not self.rec or not self.now or self.now["n"] != n or self.now["state"] != "starting" or mode not in ss.MODES \
                or self.now["prompt"] != tr.prompt_digest(self.rec["grant"], sid, prompt):
            raise SystemExit(2)
        self.dir = tr.of(root, sid)
        self.ws, self.zone = Path(self.rec["ws"]), self.rec["zone"]
        self.cwd = Path(os.path.realpath(str(self.ws))) / "Zones" / self.zone
        self.jobs = tell.jobs_dir()
        self.guard_dir = tell.guard_dir()
        walled = {z["zone"]: z["walled"] for z in tr._sib("context").zones(self.ws)}
        self.hooks = begin.guard_folder(self.ws, ss.home())
        self.closed = begin.closed(self.root, self.jobs, self.guard_dir, self.hooks, ss.home())
        self.place = sort.Place(self.ws, self.zone, ss.home(), self.rec["conversation"], walled, self.closed)
        self.child, self.copy, self.held = None, None, {}
        self.waiting, self.names, self.asked, self.moved, self.checked = {}, {}, set(), False, False
        self.many, self.last, self.result, self.ran = 0, "", None, False

    def put(self, **fields):
        self.now = tr.put_turn(self.root, self.sid, dict(self.now, **fields))

    # -------------------------------------------------------------- before

    def prepare(self):
        """The copy, the rules, the settings and the trial of the guard, in this order. Raises begin.Stop with words for the chat."""
        try:
            self.copy, self.held = turn_copy.before(self.root, self.sid, self.n, self.cwd)
        except turn_copy.NoCopy:
            raise begin.Stop(turn_copy.NO_COPY)
        if not self.hooks:
            raise begin.Stop(begin.NO_GUARD_SAY)
        text = begin.rules(self.ws, self.zone, self.rec.get("project") or "", self.rec.get("thread") or "")
        made = begin.settings(self.hooks, self.dir / "began", self.closed, ss.home(), os.environ.get("GARRICK_JOBS_DIR", ""))
        begin.trial(made, self.ws, self.zone, self.place.walled, ss.home(), self.rec["conversation"], self.guard_dir)
        self.guard_run = made["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
        for name, body in (("rules.md", text), ("settings.json", json.dumps(made))):
            self.leave(name)
            with os.fdopen(os.open(str(self.dir / name), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as f:
                f.write(body)
        self.leave("began")

    def leave(self, name):
        with contextlib.suppress(OSError):
            (self.dir / name).unlink()

    def start(self):
        argv = begin.argv(self.exe, self.mode, self.dir / "rules.md", self.dir / "settings.json", self.ws, self.rec["conversation"], self.rec["opened"])
        self.child = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, cwd=str(self.cwd), env=begin.environment(),
                                      start_new_session=True)
        self.put(state="working", pid=self.child.pid, began=ss.began(self.child.pid) or "")
        self.send({"type": "control_request", "request_id": "init", "request": {"subtype": "initialize", "hooks": {}}})
        self.send({"type": "user", "message": {"role": "user", "content": PROMPT % self.prompt}, "parent_tool_use_id": None, "session_id": ""})
        self.prompt = ""

    def send(self, data):
        try:
            self.child.stdin.write((json.dumps(data) + "\n").encode("utf-8"))
            self.child.stdin.flush()
        except (OSError, ValueError):
            pass                                                    # it is gone: its stream ends, and the loop says so

    # -------------------------------------------------------------- the stream

    def look(self):
        """What stops a turn from outside."""
        if (self.dir / "cancel").exists():
            raise Over("told")
        if time.time() - self.now["started"] > LONGEST:
            raise Over("long")
        if not tr.still(self.root, self.rec):
            raise Over("off")

    def loop(self):
        fd, kept, total, looked = self.child.stdout.fileno(), b"", 0, 0.0
        os.set_blocking(fd, False)
        while self.result is None:
            if time.time() - looked >= LOOK or (self.dir / "cancel").exists():
                self.look()
                looked = time.time()
            self.answers()
            ready, _, _ = select.select([fd], [], [], 0.2)
            if not ready:
                continue
            got = os.read(fd, 1 << 16)
            if not got:
                raise Over("died")
            total += len(got)
            kept += got
            if total > MOST_STREAM or (len(kept) > MOST_LINE and b"\n" not in kept[-len(got):]):
                raise Over("stream")
            *lines, kept = kept.split(b"\n")
            for line in lines:
                if line.strip() and self.result is None:
                    self.line(line)

    def line(self, raw):
        try:
            m = json.loads(raw.decode("utf-8"))
            kind = m.get("type")
        except (ValueError, AttributeError, RecursionError):
            raise Over("stream")
        if kind == "system" and m.get("subtype") == "init":
            tools = m.get("tools")
            if m.get("session_id") != self.rec["conversation"] or m.get("permissionMode") not in ss.MODES or not isinstance(tools, list) \
                    or any(t not in sort.TOOLS and not str(t).startswith("mcp__") for t in tools):
                raise Over("loose")
            if not self.rec["opened"]:
                self.rec = tr.change(self.root, self.sid, opened=True) or self.rec
        elif kind == "control_request":
            self.request(m)
        elif kind == "assistant":
            self.in_force()
            for b in self.blocks(m):
                if b.get("type") == "text":
                    self.last = str(b.get("text") or "")[:MOST_TEXT]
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
            self.result = m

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
            self.checked = (self.dir / "began").read_text(encoding="utf-8") == self.rec["conversation"]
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
            return self.send({"type": "control_response", "response": {"subtype": "error", "request_id": rid, "error": "Garrick does not answer that."}})
        self.in_force()
        tool, given = r.get("tool_name"), r.get("input")
        way, more = sort.judge(tool, given, self.place, self.moved)
        if way == sort.RUN and tool in ("Read", "Bash"):
            why = begin.guard(self.guard_run, begin.event(tool, given, self.cwd, self.rec["conversation"]), self.cwd, ss.home())
            if why:
                way, more = sort.REFUSE, sort.WALL_SAY if why == "failed" else why
        if way == sort.REFUSE:
            return self.no(rid, more)
        self.look()
        if way == sort.RUN:
            return self.yes(rid, r, dict(given, command=sort.bare(given["command"])) if tool == "Bash" else None)
        if len(self.waiting) >= MOST_WAITING or self.many >= MOST_ASKED:
            return self.no(rid, MANY)
        self.many += 1
        path = given.get("file_path") if tool in ("Read", "Write", "Edit") else None
        told = words.told(tool, given, self.zone, self.reaches(tool, given), sort.kind(path, self.place) if tool in ("Write", "Edit") else "",
                          "outside its zone" if isinstance(path, str) and sort.within(self.real(path), self.place.ws) else "outside the workspace")
        if way == sort.CHAT and told["mac_only"]:
            way = sort.OUTSIDE                                      # a chat cannot show it whole, so a yes there is a yes to something not seen
        told["means"] = words.means(tool, given, way == sort.CHAT, sort.kind(path, self.place) if tool in ("Write", "Edit") else "",
                                    isinstance(path, str) and sort.under(self.real(path), [self.place.folder]), sort.runs(tool, given, self.place))
        a = tr.ask(self.root, self.sid, self.n, tool, given, "chat" if way == sort.CHAT else "outside", told, more if way == sort.CHAT else self.is_now(tool, given))
        self.waiting[rid] = (a["id"], r)
        tell.asked(self.root, self.rec, a)
        self.put(state="waiting")                                   # after the message went: who asks what waits is told where it can be answered

    def real(self, path):
        return os.path.realpath(os.path.join(str(self.cwd), os.path.expanduser(path)))

    def reaches(self, tool, given):
        """The file that a path of the input really is, when a link leads there."""
        path = given.get("file_path") if tool in ("Read", "Write", "Edit") else None
        if not isinstance(path, str) or not path:
            return ""
        full = os.path.normpath(os.path.join(str(self.cwd), os.path.expanduser(path)))
        real = os.path.realpath(full)
        return "" if real == full and full == path else real

    def is_now(self, tool, given):
        """What the file of an action is at this moment, for one that waits for a yes outside too."""
        path = given.get("file_path") if tool in ("Write", "Edit") else None
        if not isinstance(path, str) or not path:
            return ""
        real = os.path.realpath(os.path.join(str(self.cwd), os.path.expanduser(path)))
        try:
            return real + ":" + (sort.digest_of(real) if os.path.isfile(real) else "folder")
        except OSError:
            return real + ":absent" if not os.path.lexists(real) else real + ":closed"

    def answers(self):
        """Let go what has its yes, tell no to what has a no or has waited too long."""
        for rid, (aid, r) in list(self.waiting.items()):
            a = tr.approval(self.root, self.sid, aid)
            state = a["state"] if a else "gone"
            if state == "waiting" and time.time() < a["ends"]:
                continue
            if state == "yes":
                self.look()                                          # before it leaves what waits: a stop met here still finds it, and ends it
            del self.waiting[rid]
            tool, given = r["tool_name"], r["input"]
            if state == "yes":
                if a["way"] == "chat":
                    same = sort.undoable(tool, given, self.place) == a["now"]
                else:
                    same = self.is_now(tool, given) == a["now"]
                if same and tool == "Edit" and a["way"] == "chat":
                    same = turn_copy.one(self.copy, self.cwd, given["file_path"]) == ""
                if not same:
                    tr.settle(self.root, self.sid, aid, state="changed")
                    self.no(rid, CHANGED)
                elif tr.use(self.root, self.sid, aid, tool, given):
                    self.moved, self.ran = self.moved or tool == "Bash", self.ran or a["way"] != "chat"
                    self.yes(rid, r)
                else:
                    self.no(rid, NO)
            elif state == "waiting":
                tr.settle(self.root, self.sid, aid, state="late")
                self.no(rid, NO_ANSWER)
            else:
                self.no(rid, NO)
            if not self.waiting:
                self.put(state="working")
            tr.settle(self.root, self.sid, aid, taken=True)

    def yes(self, rid, r, changed=None):
        self.asked.add(str(r.get("tool_use_id")))
        self.put(tool=str(r["tool_name"])[:200])
        self.send({"type": "control_response", "response": {"subtype": "success", "request_id": rid, "response": {"behavior": "allow", "updatedInput": changed or r["input"]}}})

    def no(self, rid, say):
        self.send({"type": "control_response", "response": {"subtype": "success", "request_id": rid, "response": {"behavior": "deny", "message": say}}})

    # -------------------------------------------------------------- after

    def stop(self):
        """Nothing of the turn goes on: what waits is a no, and Claude Code's whole group is gone."""
        for rid, (aid, _) in list(self.waiting.items()):
            if (tr.approval(self.root, self.sid, aid) or {}).get("state") in ("waiting", "yes"):
                tr.settle(self.root, self.sid, aid, state="ended")
            self.no(rid, ENDED)
        self.waiting = {}
        if self.child is None:
            return
        with contextlib.suppress(OSError):
            self.child.stdin.close()
        if self.result is None:
            with contextlib.suppress(OSError):
                os.killpg(self.child.pid, signal.SIGTERM)           # our own child, not waited for yet: the id is still its own
        until = time.time() + LEAVING
        fd = self.child.stdout.fileno()
        while time.time() < until and not self.ended():
            with contextlib.suppress(OSError):
                if select.select([fd], [], [], 0.1)[0] and not os.read(fd, 1 << 16):
                    time.sleep(0.1)
        with contextlib.suppress(OSError):
            os.killpg(self.child.pid, signal.SIGKILL)               # it led a group of its own from its start: whatever is left of it goes too
        self.child.wait()

    def ended(self) -> bool:
        """Whether Claude Code is gone, without taking its id away: the group is still to be stopped."""
        got = os.waitid(os.P_PID, self.child.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT) if hasattr(os, "waitid") else None
        if hasattr(os, "waitid"):
            return got is not None
        return (ss.began(self.child.pid) or "") == ""

    def finish(self, state, why="", say=""):
        try:
            self.stop()
        finally:
            for name in ("rules.md", "settings.json", "began", "cancel"):
                self.leave(name)
        changes = ""
        if self.copy is not None:
            try:
                changes = turn_copy.said(turn_copy.after(self.copy, self.held, self.cwd), self.ran)
            except (OSError, ValueError, turn_copy.NoCopy):
                changes = "Garrick could not compare the zone with its copy. The whole copy is kept for 7 days on the Mac."
        tr.put_text(self.root, self.sid, self.text())
        self.put(state=state, why=why, say=say or WHY.get(why, ""), changes=changes, ended=time.time())
        tr.change(self.root, self.sid, used=time.time())
        tell.finished(self.root, self.rec, state)

    def text(self):
        got = self.result.get("result") if self.result else ""
        return (got if isinstance(got, str) and got.strip() else self.last)[:MOST_TEXT]

    def go(self):
        try:
            self.prepare()
            self.look()
            self.start()
            self.loop()
            bad = self.result.get("subtype") != "success" or self.result.get("is_error")
            self.finish("failed" if bad else "done", "error" if bad else "")
        except begin.Stop as e:
            self.finish("failed", "start", str(e))
        except Over as e:
            self.finish("cancelled" if str(e) == "told" else "stopped", str(e))
        except Exception:
            self.finish("failed", "holder")


def hold(root, sid, n, exe, mode) -> int:
    """The first process answers once the lock is held; the second is nobody's child."""
    prompt = sys.stdin.buffer.read(1 << 20).decode("utf-8")
    told, say = os.pipe()
    if os.fork():
        os.close(say)
        return 0 if os.read(told, 1) == b"1" else 1
    os.close(told)
    os.setsid()
    signal.signal(signal.SIGPIPE, signal.SIG_IGN)
    os.umask(0o077)
    run = os.open(str(tr.of(root, sid) / "run"), os.O_RDWR | os.O_CREAT, 0o600)       # not inherited by Claude Code: Python closes it there
    fcntl.flock(run, fcntl.LOCK_EX)
    turn = Turn(root, sid, int(n), exe, mode, prompt)
    del prompt
    null = os.open(os.devnull, os.O_RDWR)
    for f in (0, 1, 2):
        os.dup2(null, f)
    os.write(say, b"1")
    os.close(say)
    turn.go()
    return 0


if __name__ == "__main__":
    if len(sys.argv) == 7 and sys.argv[1] == "hold":
        sys.exit(hold(Path(sys.argv[2]), *sys.argv[3:]))
    sys.exit(2)
