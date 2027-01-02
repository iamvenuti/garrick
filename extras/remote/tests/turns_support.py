"""What the tests of a session that Garrick drives share (#1018): a stand-in for Claude Code that speaks its streamed JSON, a workspace with rules, git
and the read guard, and a connection with the switch on.

No test starts the real Claude Code: GARRICK_CLAUDE names the stand-in, and HOME is a folder of the test's own. No message is sent: a Telegram, where a test
needs one, is a fake on this machine.

The stand-in does what `play` in its home says, one step after another, and answers for permissions as Claude Code's documentation says: a hook of the
start's settings first, then a rule that asks, and only then one that allows, wherever it is written."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from unittest import mock

import tools_support as support
from remote_fixture import mod
from tools import session_start as ss, turn_record as tr, turns

HELP = '''  --add-dir <directories...>
  --append-system-prompt <prompt>
     --append-system-prompt[-file]
  --input-format <format>
  --output-format <format>
  --permission-mode <mode>   Permission mode (choices: "acceptEdits", "auto", "bypassPermissions", "manual", "dontAsk", "plan")
  --permission-prompts <target>  with --permission-prompt-tool
  --remote-control [name]
  --resume [value]
  --session-id <uuid>
  --setting-sources <sources>
  --settings <file-or-json>
  --system-prompt-snapshot <on|off>
  --tools <tools...>
'''

STAND_IN = r'''#!%s
import json, os, re, subprocess, sys, time
home, argv = os.environ["HOME"], sys.argv[1:]
if "--help" in argv:
    print(open(home + "/help").read()); sys.exit(0)
def opt(name):
    return argv[argv.index(name) + 1] if name in argv else None
how = json.load(open(home + "/play"))
sid = opt("--session-id") or opt("--resume")
made = json.load(open(opt("--settings")))
if how.get("skips_settings"):
    made = {}
rules = open(opt("--append-system-prompt-file")).read()
first, second = json.loads(sys.stdin.readline()), json.loads(sys.stdin.readline())
with open(home + "/calls", "a") as f:
    f.write(json.dumps({"argv": argv, "cwd": os.getcwd(), "env": dict(os.environ), "pid": os.getpid(), "rules": rules, "settings": made,
                        "stdin": [first, second], "modes": [oct(os.stat(opt(o)).st_mode & 0o777) for o in ("--settings", "--append-system-prompt-file")]}) + "\n")
def out(m):
    sys.stdout.write(json.dumps(m) + "\n"); sys.stdout.flush()
def hook(stage, event):
    for entry in (made.get("hooks") or {}).get(stage, []):
        if entry.get("matcher") and not re.fullmatch(entry["matcher"], event.get("tool_name", "")):
            continue
        for h in entry["hooks"]:
            got = subprocess.run(["/bin/sh", "-c", h["command"]], input=json.dumps(dict(event, hook_event_name=stage, session_id=sid, cwd=os.getcwd())), capture_output=True, text=True,
                                 env=dict(os.environ, CLAUDE_PROJECT_DIR=os.getcwd()))
            if got.returncode == 2 or '"deny"' in got.stdout:
                return False
    return True
def ruled(kind, tool):
    names = (made.get("permissions") or {}).get(kind, [])
    return tool in names or (tool.startswith("mcp__") and "mcp__*" in names)
def does(tool, given):
    if tool == "Bash":
        got = subprocess.run(["/bin/sh", "-c", given["command"]], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        with open(home + "/shown", "a") as f:
            f.write(json.dumps([got.returncode, got.stdout.decode("utf-8", "replace"), got.stderr.decode("utf-8", "replace")]) + "\n")
    elif tool == "Write":
        open(given["file_path"], "w").write(given["content"])
    elif tool == "Edit":
        text = open(given["file_path"]).read()
        open(given["file_path"], "w").write(text.replace(given["old_string"], given["new_string"], 1))
    with open(home + "/ran", "a") as f:
        f.write(json.dumps([tool, given]) + "\n")
hook("SessionStart", {"source": "startup"})
out({"type": "system", "subtype": "init", "cwd": os.getcwd(), "session_id": how.get("sid", sid), "tools": how.get("tools", opt("--tools").split(",")),
     "mcp_servers": [], "model": "stand-in", "permissionMode": how.get("mode", "default")})
last, n = "", 0
def ask_all(calls):
    global n
    want = {}
    for tool, given, sneak in calls:
        n += 1
        tid, rid = "toolu_%%d" %% n, "req-%%d" %% n
        out({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": tid, "name": tool, "input": given}]}, "session_id": sid})
        if not sneak and not hook("PreToolUse", {"tool_name": tool, "tool_input": given}):
            out({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": tid, "is_error": True, "content": "hook"}]}})
            continue
        if sneak or not ruled("ask", tool):
            does(tool, given)
            out({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": tid, "content": "ok"}]}})
            continue
        want[rid] = (tid, tool, given)
        out({"type": "control_request", "request_id": rid, "request": {"subtype": "can_use_tool", "tool_name": tool, "display_name": tool, "input": given,
             "description": given.get("description", ""), "decision_reason_type": "rule", "tool_use_id": tid}})
    while want:
        got = sys.stdin.readline()
        if not got:
            sys.exit(3)
        r = json.loads(got)["response"]
        tid, tool, given = want.pop(r["request_id"])
        said = r["response"]
        with open(home + "/told", "a") as f:
            f.write(json.dumps([tool, said]) + "\n")
        if said["behavior"] == "allow":
            does(tool, said["updatedInput"])
        out({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": tid, "is_error": said["behavior"] != "allow", "content": "x"}]}})
for step in how["steps"]:
    if "say" in step:
        last = step["say"]
        out({"type": "assistant", "message": {"content": [{"type": "text", "text": last}]}, "session_id": sid})
    if "sleep" in step:
        time.sleep(step["sleep"])
    if "until" in step:
        while not os.path.exists(home + "/" + step["until"]):
            time.sleep(0.05)
    if "raw" in step:
        sys.stdout.write(step["raw"] + "\n"); sys.stdout.flush()
    if "huge" in step:
        for _ in range(step["huge"]):
            sys.stdout.write("x" * 1000000)
        sys.stdout.flush(); time.sleep(30)
    if "exit" in step:
        sys.exit(step["exit"])
    if "tool" in step:
        ask_all([(step["tool"], step["input"], step.get("sneak"))])
    if "tools" in step:
        ask_all([(t, i, False) for t, i in step["tools"]])
out(dict({"type": "result", "subtype": "success", "is_error": False, "result": last, "session_id": sid, "total_cost_usd": 0}, **how.get("result", {})))
if not how.get("stays"):
    sys.stdin.read()
else:
    time.sleep(60)
''' % sys.executable


class TurnsCase(support.ToolsCase):
    def setUp(self):
        super().setUp()
        self.home = Path(self._tmp.name).resolve() / "home"
        (self.home / ".claude").mkdir(parents=True)
        self.root = Path(self.root).resolve()
        self.zone = self.root / "Zones" / "Work"
        exe = self.home / "claude"
        exe.write_text(STAND_IN)
        exe.chmod(0o755)
        (self.home / "help").write_text(HELP)
        self.jobs = Path(self._tmp.name).resolve() / "logs" / "garrick-jobs"
        self.jobs.mkdir(parents=True)
        env = {"HOME": str(self.home), "GARRICK_CLAUDE": str(exe), "GARRICK_CODEX": str(self.home / "no-codex"), "GARRICK_REMOTE_TOKEN": "secret-token", "GARRICK_JOBS_DIR": str(self.jobs),
               "GARRICK_TELEGRAM_CONFIG": str(self.home / "telegram.json"), "GARRICK_NOTIFY_CMD": ""}
        p = mock.patch.dict(os.environ, env)
        p.start()
        self.addCleanup(p.stop)
        p = mock.patch.object(mod("state"), "role", lambda ws: "solo")
        p.start()
        self.addCleanup(p.stop)
        shutil.copytree(str(support.REPO / "extras" / "remote"), str(self.root / "System" / "remote"), ignore=shutil.ignore_patterns("__pycache__", "tests"))
        hooks = support.REPO / "extras" / "hooks" / "read_guard.py"
        (self.home / ".claude" / "settings.json").write_text(json.dumps({"hooks": {"PreToolUse": [{"matcher": "Read", "hooks": [{"type": "command", "command": "python3 %s" % hooks}]}]}}))
        (self.home / ".claude.json").write_text(json.dumps({"projects": {str(self.root): {"hasTrustDialogAccepted": True}}}))
        (self.root / "System" / "rules.md").write_text("# Rules\n\nRule marker one.\n")
        self.git("init", "-q")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "start")
        self.s = self.session(writable=("Work", "Knowledge", "docs"))
        self.connect("grant-one")
        self.switch(True)
        mod("state").set_status("on")

    def git(self, *a):
        return subprocess.run(["git", "-c", "user.name=T", "-c", "user.email=t@example.com", "-C", str(self.zone)] + list(a), capture_output=True, text=True, check=True).stdout

    def connect(self, gid, classes=("read", "write"), zones=("Work",)):
        ctx = mod("context")
        marks = {z: ctx.zone_marker(self.root, z) for z in zones}
        with mod("store").txn() as db:
            db["grants"][gid] = {"client_id": "c", "name": "Test phone", "classes": list(classes), "created": "2026-12-01", "revoked": False,
                                 "zones": {z: {"read": True, "write": True, "marker": m, "since": "2026-12-01"} for z, m in marks.items()}}
        if gid == self.s.grant_id:
            self.s.held = tuple((z, True, True, m) for z, m in marks.items())

    def switch(self, on, gid="grant-one"):
        self.assertTrue(mod("switches").put(gid, "work", on, self.remote))

    def play(self, *steps, **more):
        (self.home / "play").write_text(json.dumps(dict(more, steps=list(steps))))

    def lines(self, name):
        f = self.home / name
        return [json.loads(x) for x in f.read_text().splitlines()] if f.exists() else []

    def open(self, *what, s=None):
        s = s or self.s
        what = what or ("Work",)
        shown = ss.preview(s, *what, driven_by="garrick")
        self.assertEqual("preview", shown.get("state"), shown)
        got = ss.start(s, *what, confirmation=shown["confirmation"], driven_by="garrick")
        self.assertEqual("started", got.get("state"), got)
        return got["session"]

    def send(self, sid, prompt="Do it.", s=None):
        shown = turns.send(s or self.s, sid, prompt)
        self.assertEqual("read_back", shown.get("state"), shown)
        return turns.send(s or self.s, sid, prompt, shown["confirmation"])

    def until(self, what, seconds=20):
        end = time.time() + seconds
        while time.time() < end:
            got = what()
            if got:
                return got
            time.sleep(0.05)
        self.fail("it did not come")

    def over(self, sid):
        self.until(lambda: not tr.held(self.remote, sid))

    def tearDown(self):
        """Every holder and every stand-in that this test started is gone when it ends."""
        for rec in tr.sessions(self.remote):
            if tr.held(self.remote, rec["id"]):
                (tr.of(self.remote, rec["id"]) / "cancel").touch()
        for rec in tr.sessions(self.remote):
            self.over(rec["id"])
        for call in self.lines("calls"):
            self.assertEqual("", ss.began(call["pid"]) or "", "a stand-in is left")
        super().tearDown()
