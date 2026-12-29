"""What the tests of a Codex session share (#1018): a stand-in for `codex app-server`, and a way to run the real one with a stand-in model.

**No test may find the owner's own Codex folder.** Codex's folder is made from HOME, which is a folder of the test's own; CodexCase refuses to run where it is not, and the
real program is started through a wrapper that refuses the same and has no way out to a network.

The stand-in does what `codex-play` in its home says, and writes down what it was started with and what it was answered."""

from __future__ import annotations

import http.server
import json
import os
import pwd
import subprocess
import sys
import threading
from pathlib import Path
from unittest import mock

from turns_support import TurnsCase
from tools import session_start as ss, turn_codex as tc

REAL = "/opt/homebrew/bin/codex"

STAND_IN = r'''#!%s
import json, os, re, subprocess, sys, time
home, argv = os.environ["HOME"], sys.argv[1:]
how = json.load(open(home + "/codex-play"))
if argv == ["--version"]:
    print(how.get("version", "codex-cli 0.180.0-alpha.5.1")); sys.exit(0)
names = "hooks apps plugins multi_agent goals browser_use".split()
if argv == ["features", "list"]:
    print("\n".join("%%-20s stable  true" %% n for n in how.get("features", names))); sys.exit(0)
def value(t):
    return json.loads(re.sub(r'("(?:[^"\\]|\\.)*")=', r"\1:", t))
conf = {}
for i, a in enumerate(argv):
    if a == "-c":
        k, _, v = argv[i + 1].partition("=")
        at = conf
        for part in k.split(".")[:-1]:
            at = at.setdefault(part, {})
        at[k.split(".")[-1]] = value(v)
for name in how.get("servers", []):
    conf.setdefault("mcp_servers", {}).setdefault(name, {}).setdefault("enabled", True)
profile = conf["default_permissions"]
conf["permissions"][profile]["filesystem"]["glob_scan_max_depth"] = None
if "config" in how:
    exec(how["config"])
def note(name, row):
    with open(home + "/" + name, "a") as f:
        f.write(json.dumps(row) + "\n")
note("codex-starts", {"argv": argv, "cwd": os.getcwd(), "env": dict(os.environ), "pid": os.getpid()})
def out(m):
    sys.stdout.write(json.dumps(m) + "\n"); sys.stdout.flush()
tid = how.get("thread", "01a2c150-0000-7000-8000-000000000001")
def does(step):
    if "change" in step:
        c = step["change"][0]
        if c["kind"]["type"] == "add":
            open(c["path"], "w").write(c["diff"])
        elif "then" in step:
            open(c["path"], "w").write(step["then"])
    elif "command" in step:
        subprocess.run(["/bin/sh", "-c", step["command"]], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
def play():
    for n, step in enumerate(how["steps"]):
        iid = "i%%d" %% n
        if "say" in step:
            out({"method": "item/completed", "params": {"threadId": tid, "item": {"type": "agentMessage", "id": iid, "text": step["say"]}}})
        if "raw" in step:
            sys.stdout.write(step["raw"] + "\n"); sys.stdout.flush()
        if "huge" in step:
            sys.stdout.write('{"x": "' + "x" * step["huge"] + ("" if step.get("open") else '"}\\n')); sys.stdout.flush()
        if "note" in step:
            out(step["note"])
        if "child" in step:
            p = subprocess.Popen(["/bin/sleep", "300"], start_new_session=True); open(home + "/child", "w").write(str(p.pid))
        if "sleep" in step:
            time.sleep(step["sleep"])
        if "exit" in step:
            os._exit(step["exit"])
        ask = None
        if "change" in step:
            item = {"type": "fileChange", "id": iid, "changes": step["change"], "status": "inProgress"}
            out({"method": "item/started", "params": {"threadId": tid, "item": item}})
            ask = ("item/fileChange/requestApproval", dict({"threadId": tid, "itemId": iid, "reason": None, "grantRoot": None}, **step.get("with", {})))
            if step.get("sneak"):
                does(step); out({"method": "item/completed", "params": {"threadId": tid, "item": dict(item, status="completed")}}); continue
        elif "command" in step:
            import shlex
            ask = ("item/commandExecution/requestApproval", dict({"kind": "command", "threadId": tid, "itemId": iid, "cwd": os.getcwd(), "environmentId": "local", "reason": "Its own words.",
                   "command": shlex.join(["/bin/zsh", "-c", step["command"]]), "availableDecisions": ["accept", "cancel"]}, **step.get("with", {})))
        elif "ask" in step:
            ask = (step["ask"], dict({"threadId": tid, "itemId": iid}, **step.get("with", {})))
        if not ask:
            continue
        out({"id": 900 + n, "method": ask[0], "params": ask[1]})
        got = json.loads(sys.stdin.readline())
        assert got["id"] == 900 + n, got
        note("codex-told", [ask[0], got.get("result", {"error": got.get("error")})])
        yes = (got.get("result") or {}).get("decision") == "accept"
        if yes and "unwritten" not in step:
            does(step)
        if yes and "meddle" in step:
            open(step["change"][0]["path"], "w").write(step["meddle"])
        if yes and "unsaid" in step:
            continue
        if yes and "status" in step:
            out({"method": "item/completed", "params": {"threadId": tid, "item": dict(item, status=step["status"])}}); continue
        if "change" in step:
            out({"method": "item/completed", "params": {"threadId": tid, "item": dict(item, status="completed" if got["result"]["decision"] == "accept" else "declined")}})
    out({"method": "turn/completed", "params": {"threadId": tid, "turn": how.get("end", {"id": "t", "status": "completed", "error": None})}})
for line in sys.stdin:
    m = json.loads(line)
    if "id" not in m:
        continue
    k, p = m["method"], m.get("params") or {}
    note("codex-calls", [k, p])
    if how.get("silent") == k:
        time.sleep(300)
    r = {}
    if k == "initialize":
        r = {"codexHome": os.environ["CODEX_HOME"], "userAgent": "stand-in"}
    elif k == "config/read":
        r = {"config": conf, "layers": how.get("layers", [{"name": {"type": "sessionFlags"}, "config": conf}, {"name": {"type": "project", "dotCodexFolder": "/w/.codex"}, "config": {}}])}
    elif k == "command/exec":
        if how.get("knock"):
            import socket; socket.create_connection(("127.0.0.1", int(p["command"][4]))).close()
        r = {"exitCode": 0, "stdout": how.get("probe", "0\nend\n"), "stderr": ""}
    elif k in ("thread/start", "thread/resume"):
        ws = os.path.dirname(os.path.dirname(os.getcwd()))
        r = {"thread": {"id": tid}, "activePermissionProfile": {"id": profile, "extends": None}, "approvalPolicy": "on-request", "approvalsReviewer": "user", "cwd": p["cwd"],
             "sandbox": {"type": "readOnly", "networkAccess": False}, "instructionSources": [f for f in (ws + "/AGENTS.md", os.getcwd() + "/AGENTS.md") if os.path.isfile(f)]}
        r.update(how.get("answer", {}))
        if how.get("lost") and k == "thread/resume":
            out({"id": m["id"], "error": {"code": -32600, "message": "no rollout found"}}); continue
    elif k == "turn/start":
        out({"id": m["id"], "result": {"turn": {"id": "t"}}}); play(); continue
    out({"id": m["id"], "result": r})
''' % sys.executable


class CodexCase(TurnsCase):
    def setUp(self):
        super().setUp()
        own = Path(pwd.getpwuid(os.getuid()).pw_dir).resolve()
        if Path(os.environ["HOME"]).resolve() != self.home or tc.folder().resolve() == own / ".codex" or own == self.home:
            raise AssertionError("a test of Codex works in a home of its own")
        exe = self.home / "codex"
        exe.write_text(STAND_IN)
        exe.chmod(0o755)
        (self.home / ".codex").mkdir()
        p = mock.patch.dict(os.environ, {"GARRICK_CODEX": str(exe)})
        p.start()
        self.addCleanup(p.stop)
        self.codex()
        self.switch_codex(True)

    def switch_codex(self, on, gid="grant-one"):
        from remote_fixture import mod
        self.assertTrue(mod("switches").put(gid, "codex", on, self.remote))

    def codex(self, *steps, **more):
        (self.home / "codex-play").write_text(json.dumps(dict(more, steps=list(steps))))

    def preview(self, *what, **k):
        return ss.preview(self.s, *(what or ("Work",)), driven_by="garrick", engine="codex", **k)

    def begin(self, *what):
        """The answer of a start, after its preview."""
        what = what or ("Work",)
        shown = self.preview(*what)
        self.assertEqual("preview", shown.get("state"), shown)
        return ss.start(self.s, *what, confirmation=shown["confirmation"], driven_by="garrick", engine="codex")

    def open_codex(self, *what):
        got = self.begin(*what)
        self.assertEqual("started", got.get("state"), got)
        return got["session"]

    def tearDown(self):
        super().tearDown()
        for call in self.lines("codex-starts"):
            self.assertEqual("", ss.began(call["pid"]) or "", "a stand-in for Codex is left")


class RealCodex(CodexCase):
    """The real program with nothing of the owner's: a new folder for Codex, a stand-in model on this machine, and no way to a network."""

    def setUp(self):
        super().setUp()
        self.calls, self.seen = [], []
        case = self

        class Model(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                self.send_response(404)
                self.end_headers()

            def do_POST(self):
                b = json.loads(self.rfile.read(int(self.headers.get("content-length", 0))))
                case.seen.append(b)
                n = len({i.get("call_id") for i in b["input"] if str(i.get("type")).endswith("_call_output")})
                item = dict(case.calls[n], id="f%d" % n, call_id="c%d" % n) if n < len(case.calls) else \
                    {"type": "message", "role": "assistant", "id": "m%d" % n, "content": [{"type": "output_text", "text": "Done with it."}]}
                self.send_response(200)
                self.send_header("content-type", "text/event-stream")
                self.end_headers()
                for e in ({"type": "response.created", "response": {"id": "r1"}}, {"type": "response.output_item.done", "output_index": 0, "item": item},
                          {"type": "response.completed", "response": {"id": "r1", "usage": {"input_tokens": 1, "input_tokens_details": None, "output_tokens": 1, "output_tokens_details": None, "total_tokens": 2}}}):
                    self.wfile.write(("event: %s\ndata: %s\n\n" % (e["type"], json.dumps(e))).encode())
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Model)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.config("")
        exe = self.home / "codex"
        exe.write_text("#!/bin/sh\n[ \"$HOME\" = '%s' ] && [ \"$CODEX_HOME\" = '%s/.codex' ] || exit 9\n"
                       "export http_proxy=http://127.0.0.1:9 https_proxy=http://127.0.0.1:9 HTTP_PROXY=http://127.0.0.1:9 HTTPS_PROXY=http://127.0.0.1:9 ALL_PROXY=http://127.0.0.1:9\n"
                       "export NO_PROXY=127.0.0.1,localhost no_proxy=127.0.0.1,localhost\nexec %s \"$@\"\n" % (self.home, self.home, REAL))

    def config(self, more):
        (self.home / ".codex" / "config.toml").write_text(
            'model="gpt-6.2-sol"\nmodel_provider="standin"\n%s\n[model_providers.standin]\nname="standin"\nbase_url="http://127.0.0.1:%d/v1"\nwire_api="responses"\n' % (more, self.server.server_port))

    @staticmethod
    def run_(cmd, **k):
        return {"type": "function_call", "name": "exec_command", "arguments": json.dumps(dict({"cmd": cmd}, **k))}

    def up(self, cmd):
        return self.run_(cmd, sandbox_permissions="require_escalated", justification="The owner asked.")

    @staticmethod
    def patch(*lines):
        return {"type": "custom_tool_call", "name": "apply_patch", "input": "*** Begin Patch\n%s\n*** End Patch\n" % "\n".join(lines)}

    def outputs(self):
        return [json.dumps(i.get("output")) for i in self.seen[-1]["input"] if str(i.get("type")).endswith("_call_output")]
