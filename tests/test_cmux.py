"""The cmux extra, extras/cmux/: desk, cmuxlib, and the status page's tab verbs.

    python3 -m unittest tests.test_cmux

No real cmux is called. A fake one, written for each test, answers from a JSON
file and records every call it gets; a test that would quit, notify or bring
an app forward patches that call out.
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import time
import types
import unittest
from pathlib import Path
from unittest.mock import patch

sys.dont_write_bytecode = True

from fixtures import build_workspace, thread_note, write  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
EXTRA = REPO / "extras" / "cmux"


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


desk = _load("garrick_desk", EXTRA / "desk.py")
cx = desk.cx
pa = _load("garrick_page_action_cmux", REPO / "extras" / "status" / "page_action.py")

FAKE = """#!%s
import atexit, json, os, sys, time
state = json.load(open(os.environ["FAKE_CMUX_STATE"]))
with open(os.environ["FAKE_CMUX_LOG"], "a") as f:
    f.write(json.dumps({"argv": sys.argv[1:], "password": bool(os.environ.get("CMUX_SOCKET_PASSWORD"))}) + "\\n")
time.sleep(state.get("sleep", 0))
def linger():                                   # its output is closed and it has not ended: the caller waits for it in steps
    sys.stdout.flush(), sys.stderr.flush(), os.close(1), os.close(2), time.sleep(state["linger"])
if state.get("linger"):
    atexit.register(linger)
if state.get("fail"):
    sys.stderr.write("Error: socket refused\\n")
    sys.exit(1)
a = sys.argv[1:]
if a[:2] == ["sessions", "list"]:
    print(state.get("raw") or json.dumps({"sessions": state.get("sessions", [])}))
elif a[:1] == ["list-windows"]:
    print(json.dumps({"windows": [{"id": "window-1"}]}))
elif a[:2] == ["workspace", "list"]:
    print(json.dumps({"workspaces": state.get("workspaces", [])}))
elif a[:1] == ["list-panes"]:
    if "panes_reply" in state:
        print(json.dumps(state["panes_reply"]))
        sys.exit(0)
    panes = state.get("panes", {}).get(a[a.index("--workspace") + 1], [])
    print(json.dumps({"panes": [{"id": "pane-" + str(n), "surface_ids": ids, "surface_count": len(ids)} for n, ids in enumerate(panes)]}))
elif a[:1] == ["list-pane-surfaces"]:
    print(json.dumps({"surfaces": state.get("surfaces", {}).get(a[a.index("--workspace") + 1], [])}))
elif a[:1] == ["close-surface"] and state.get("close_invalid_state"):
    sys.stderr.write("Error: invalid_state: " + state["close_invalid_state"] + "\\n")
    sys.exit(1)
elif a[:1] == ["close-surface"] and state.get("close_error"):
    sys.stderr.write(state["close_error"] + "\\n")
    sys.exit(1)
elif a[:1] == ["close-surface"] and state.get("close_needs_force") and "--force" not in a:
    sys.stderr.write("Error: confirmation_required: Surface has a running process\\n")
    sys.exit(1)
elif a[:1] == ["close-surface"] and state.get("close_rejects_force") and "--force" in a:
    sys.stderr.write("Error: unknown flag --force\\n")
    sys.exit(1)
elif a[:2] == ["rpc", "surface.input_state"] and state.get("input_error"):
    sys.stderr.write(state["input_error"] + "\\n")
    sys.exit(1)
elif a[:2] == ["rpc", "surface.input_state"]:
    print(json.dumps(state.get("input") or {"state": "empty", "draft_length": 0, "agent": "claude", "lifecycle": "idle",
                                            "waiting_on_human": False, "blocks_typing": False, "terminal": "ready"}))
elif a[:2] == ["rpc", "terminal.paste"] and state.get("paste_error"):
    sys.stderr.write(state["paste_error"] + "\\n")
    sys.exit(1)
elif a[:2] == ["rpc", "terminal.paste"]:
    params = json.loads(a[2])
    state["pasted"] = params["text"]
    json.dump(state, open(os.environ["FAKE_CMUX_STATE"], "w"))
    submitted = params.get("submit_key") == "return" and not state.get("submit_error")
    if submitted and state.get("takes_it"):
        with open(state["takes_it"], "a") as t:
            t.write(json.dumps({"type": "user", "message": {"content": state.get("records_as") or params["text"]}}) + "\\n")
    print(json.dumps({"ok": True, "submitted": submitted, "submit_error": state.get("submit_error") or ""}))
elif a[:1] == ["top"]:
    print(json.dumps(state.get("top", {})))
elif a[:1] == ["new-workspace"]:
    state.setdefault("workspaces", []).append({"id": "ws-new", "title": a[a.index("--name") + 1]})
    json.dump(state, open(os.environ["FAKE_CMUX_STATE"], "w"))
    print("OK workspace:9")
elif a[:1] == ["workspace-action"] and state.get("refuse_colour"):
    sys.stderr.write("Error: no such workspace\\n")
    sys.exit(1)
elif a[:1] == ["restore-session"] and "after_restore" in state:
    state.update(state.pop("after_restore"))
    json.dump(state, open(os.environ["FAKE_CMUX_STATE"], "w"))
    print("OK")
else:
    print("OK")
"""


def desk_time(sleep=lambda _: None, **own):
    """`desk`'s own clock, with `sleep` in place of its sleep. Only `desk` reads it: `desk.time` is the `time` module
    itself, and a sleep replaced there is replaced for `subprocess` too, which sleeps while a command is slow to end."""
    return patch.object(desk, "time", types.SimpleNamespace(**dict(vars(time), sleep=sleep, **own)))


def claude_rows(done=True):
    rows = [{"type": "user", "message": {"content": "open Pricing"}}]
    return rows + ([{"type": "system", "subtype": "turn_duration"}] if done else [])


def event(kind, turn="turn-1"):
    return {"type": "event_msg", "payload": {"type": kind, "turn_id": turn}}


def top(foreground):
    """cmux's process view: each surface id given the programs in its foreground,
    or None for a surface that shows none."""
    surfaces = []
    for n, (sid, names) in enumerate(sorted(foreground.items())):
        procs = [{"kind": "process", "name": name, "pid": 100 * n + i + 1, "pgid": 100 * n + i + 1, "children": []}
                 for i, name in enumerate(names or [])]
        surfaces.append({"kind": "surface", "id": sid, "ref": "surface:%d" % n,
                         "foreground_pgids": [p["pid"] for p in procs], "processes": procs})
    return {"windows": [{"kind": "window", "workspaces": [{"kind": "workspace", "panes": [
        {"kind": "pane", "surfaces": surfaces}]}]}]}


def tab_top(surface, groups):
    """cmux's process view of one surface: `groups` is a list of
    (process group, program name); None shows no foreground groups. The
    assistant's own name is its version number, as in a live tab."""
    procs = [{"kind": "process", "name": name, "pid": g, "pgid": g, "children": []} for g, name in groups or []]
    return {"windows": [{"kind": "window", "workspaces": [{"kind": "workspace", "panes": [{"kind": "pane", "surfaces": [
        {"kind": "surface", "id": surface, "ref": "surface:1",
         "foreground_pgids": [g for g, _ in groups or []], "processes": procs}]}]}]}]}


ASSISTANT_PID = os.getpid()             # a live pid, as a running tab's is


def dead_pid():
    p = subprocess.Popen(["true"])
    p.wait()
    return p.pid


class CmuxCase(unittest.TestCase):
    """A workspace, a jobs folder and a fake cmux, all in a temporary folder."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name).resolve()
        self.ws = build_workspace(self.tmp / "Workspace")
        self.work = self.ws / "Zones" / "Work"
        self.pricing = self.work / "Acme Review" / "Threads" / "Pricing"
        self.state_file, self.log = self.tmp / "cmux-state.json", self.tmp / "cmux-calls.jsonl"
        fake = self.tmp / "bin" / "cmux"
        write(fake, FAKE % sys.executable)
        fake.chmod(0o755)
        self.state({})
        # Both assistants' commands, stand-ins on the PATH: whether a tab may
        # start one never depends on what this Mac has installed.
        self.agents = self.tmp / "agents"
        for name in cx.AGENTS:
            write(self.agents / name, "#!/bin/sh\n")
            (self.agents / name).chmod(0o755)
        # Claude Code's own record of each process, in a fixture home: desk run as a subprocess reads it there too.
        self.claude_sessions = self.tmp / "home" / ".claude" / "sessions"
        self.claude_sessions.mkdir(parents=True)
        env = {"HOME": str(self.tmp / "home"), "PATH": str(self.agents) + os.pathsep + os.environ.get("PATH", ""), "GARRICK_CMUX": str(fake), "FAKE_CMUX_STATE": str(self.state_file), "FAKE_CMUX_LOG": str(self.log),
               "GARRICK_JOBS_DIR": str(self.tmp / "jobs"), "GARRICK_WORKSPACE": str(self.ws)}
        for gone in ("CMUX_SOCKET_PASSWORD", "GARRICK_CMUX_PASSWORD_FILE", "GARRICK_DESK_CONFIG"):
            env[gone] = ""
        patcher = patch.dict(os.environ, env)
        patcher.start()
        self.addCleanup(patcher.stop)
        for gone in ("CMUX_SOCKET_PASSWORD", "GARRICK_CMUX_PASSWORD_FILE", "GARRICK_DESK_CONFIG"):
            os.environ.pop(gone, None)
        self.addCleanup(setattr, cx, "PASSWORD_FILE", None)
        dirs = patch.object(desk, "AGENT_DIRS", ())
        dirs.start()
        self.addCleanup(dirs.stop)
        # Claude Code's own record of each process: a fixture folder, never this Mac's.
        records = patch.object(cx, "CLAUDE_SESSIONS", self.claude_sessions)
        records.start()
        self.addCleanup(records.stop)
        for name in ("bring_forward",):
            p = patch.object(desk, name)
            p.start()
            self.addCleanup(p.stop)

    def state(self, data):
        self.state_file.write_text(json.dumps(data), encoding="utf-8")

    def calls(self):
        if not self.log.is_file():
            return []
        return [json.loads(l) for l in self.log.read_text(encoding="utf-8").splitlines()]

    def pasted(self):
        """The text of each paste the fake cmux took, in order."""
        return [json.loads(c["argv"][2])["text"] for c in self.calls() if c["argv"][:2] == ["rpc", "terminal.paste"]]

    def verbs(self):
        return [c["argv"][0] for c in self.calls()]

    def transcript(self, name, rows):
        p = self.tmp / "transcripts" / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
        return p

    def append(self, path, rows):
        with open(path, "a", encoding="utf-8") as f:
            f.write("".join(json.dumps(r) + "\n" for r in rows))

    def session(self, sid, folder, rows, agent="claude", pid=None, surface=None, status="idle"):
        if agent == "claude":
            (self.claude_sessions / ("%d.json" % (pid or os.getpid()))).write_text(
                json.dumps({"pid": pid or os.getpid(), "sessionId": sid, "status": status}), encoding="utf-8")
        return {"session_id": sid, "agent": agent, "pid": pid or os.getpid(), "cwd": str(folder),
                "surface_id": surface or sid + "-surface", "workspace_id": "ws-work",
                "transcript_path": str(self.transcript(sid + ".jsonl", rows)), "agent_lifecycle": "running"}

    def run_desk(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = desk.main(["--workspace", str(self.ws)] + list(args))
        return code, out.getvalue(), err.getvalue()


class TurnStateTest(CmuxCase):
    def test_claude_turn_ends_with_turn_duration_or_an_interruption(self):
        p = self.transcript("c.jsonl", claude_rows())
        self.assertEqual(cx.turn_state(p), ("idle", 1))
        self.append(p, [{"type": "user", "message": {"content": "next"}}, {"type": "assistant", "message": {}}])
        self.assertEqual(cx.turn_state(p, "claude"), ("working", 2))
        self.append(p, [{"type": "user", "message": {"content": [{"type": "text", "text": "[Request interrupted by user]"}]}}])
        self.assertEqual(cx.turn_state(p)[0], "idle")

    def test_claude_turns_shaped_like_current_transcripts(self):
        # A run with no terminal ends its turn with stop_hook_summary alone; a
        # tab writes turn_duration after it. A task's notice starts a turn with
        # no prompt typed: a hidden prompt, then the reply.
        p = self.transcript("current.jsonl", [
            {"type": "permission-mode"}, {"type": "user", "message": {"content": "open Pricing"}},
            {"type": "attachment"}, {"type": "assistant", "message": {"model": "m", "content": [{"type": "tool_use"}]}},
            {"type": "user", "message": {"content": [{"type": "tool_result", "content": "ok"}]}},
            {"type": "assistant", "message": {"model": "m", "content": [{"type": "text", "text": "Done."}]}},
            {"type": "system", "subtype": "stop_hook_summary"}, {"type": "cost-state"}])
        self.assertEqual(cx.turn_state(p, "claude")[0], "idle")
        self.append(p, [{"type": "queue-operation"}, {"type": "user", "isMeta": True, "message": {"content": "task done"}},
                        {"type": "assistant", "message": {"model": "m", "content": [{"type": "text", "text": "Noted."}]}}])
        self.assertEqual(cx.turn_state(p, "claude")[0], "working")
        self.append(p, [{"type": "system", "subtype": "stop_hook_summary"}, {"type": "system", "subtype": "turn_duration"}])
        self.assertEqual(cx.turn_state(p, "claude")[0], "idle")
        self.append(p, [{"type": "system", "subtype": "local_command"},
                        {"type": "assistant", "message": {"model": "<synthetic>", "content": []}}])
        self.assertEqual(cx.turn_state(p, "claude")[0], "idle")

    def test_codex_commentary_and_final_text_do_not_end_a_turn(self):
        p = self.transcript("x.jsonl", [{"type": "session_meta", "payload": {}}, event("task_started"),
                                        {"type": "response_item", "payload": {"type": "message", "phase": "final_answer"}}])
        self.assertEqual(cx.turn_state(p), ("working", 1))
        self.append(p, [event("task_complete")])
        self.assertEqual(cx.turn_state(p, "codex"), ("idle", 1))

    def test_codex_old_completion_does_not_hide_a_newer_turn(self):
        p = self.transcript("x.jsonl", [event("task_started", "a"), event("task_started", "b"), event("task_complete", "a")])
        self.assertEqual(cx.turn_state(p, "codex"), ("working", 2))

    def test_unknown_missing_and_other_agents_read_unknown(self):
        self.assertEqual(cx.turn_state(None), ("?", 0))
        self.assertEqual(cx.turn_state(self.tmp / "missing.jsonl"), ("?", 0))
        self.assertEqual(cx.turn_state(self.transcript("f.jsonl", [{"type": "future"}])), ("?", 0))
        self.assertEqual(cx.turn_state(self.transcript("o.jsonl", claude_rows()), "opencode"), ("?", 0))

    def test_the_tail_is_enough_for_the_state(self):
        p = self.transcript("long.jsonl", claude_rows() + [{"type": "assistant", "message": {"content": "x" * 4000}}] * 50
                            + [{"type": "user", "message": {"content": "again"}}])
        self.assertEqual(cx.turn_state(p, tail=8192)[0], "working")


class ForegroundTest(CmuxCase):
    def test_only_a_shell_alone_in_the_foreground_is_a_prompt(self):
        view = top({"shell": ["-zsh"], "editor": ["vim"], "empty": None})
        view["windows"][0]["workspaces"][0]["panes"][0]["surfaces"].append(
            {"kind": "surface", "id": "behind", "foreground_pgids": [7],
             "processes": [{"name": "zsh", "pid": 6, "pgid": 6, "children": [{"name": "psql", "pid": 7, "pgid": 7}]}]})
        self.state({"top": view})
        fore = cx.foregrounds()
        self.assertEqual(fore, {"shell": ["zsh"], "editor": ["vim"], "empty": None, "behind": ["psql"]})
        self.assertEqual([k for k in sorted(fore) if cx.at_shell_prompt(fore[k])], ["shell"])
        self.assertFalse(cx.at_shell_prompt(fore.get("unknown")))
        self.state({"fail": True})
        self.assertEqual(cx.foregrounds(), {})


class SessionsByFolderTest(CmuxCase):
    def test_live_sessions_in_the_workspace_by_folder(self):
        project = self.work / "Acme Review"
        self.state({"sessions": [
            self.session("a", self.pricing, claude_rows(done=False)),
            self.session("b", project, claude_rows()),
            self.session("c", project, [{"type": "session_meta", "payload": {}}, event("task_started")], agent="codex"),
            self.session("d", self.work / "Birch Entry", claude_rows(done=False), pid=dead_pid()),
            self.session("e", self.tmp, claude_rows(done=False)),
            self.session("f", self.ws / "Wikis" / "Meetings", [{"type": "unknown"}]),
        ]})
        self.assertEqual(cx.sessions_by_folder(self.ws), {
            str(self.pricing): "working", str(project): "working", str(self.ws / "Wikis" / "Meetings"): "idle"})
        self.assertFalse(any(c["password"] for c in self.calls()))

    def test_empty_when_cmux_is_absent_failing_slow_or_garbled(self):
        self.state({"sessions": [self.session("a", self.pricing, claude_rows())]})
        self.assertEqual(len(cx.sessions_by_folder(self.ws)), 1)
        with patch.dict(os.environ, {"GARRICK_CMUX": str(self.tmp / "no-cmux")}):
            self.assertEqual(cx.sessions_by_folder(self.ws), {})
        self.state({"fail": True})
        self.assertEqual(cx.sessions_by_folder(self.ws), {})
        self.state({"raw": "Welcome to cmux"})
        self.assertEqual(cx.sessions_by_folder(self.ws), {})
        self.state({"sleep": 6})
        began = time.time()
        self.assertEqual(cx.sessions_by_folder(self.ws), {})
        self.assertLess(time.time() - began, 3.5)


class PasswordTest(CmuxCase):
    def test_the_password_file_goes_in_the_environment_and_only_when_private(self):
        f = self.tmp / "jobs" / "cmux-socket.password"
        write(f, "fixture-secret\n")
        f.chmod(0o600)
        self.assertEqual(cx.socket_env()["CMUX_SOCKET_PASSWORD"], "fixture-secret")
        cx.cmux("ping")
        self.assertTrue(self.calls()[-1]["password"])
        self.assertNotIn("fixture-secret", json.dumps(self.calls()))
        f.chmod(0o644)
        with self.assertRaisesRegex(cx.CmuxError, "chmod 600"):
            cx.socket_env()
        cx.cmux("sessions", "list", "--json", "--all", password=False)      # reading records goes on without it
        with patch.dict(os.environ, {"CMUX_SOCKET_PASSWORD": "from-the-environment"}):
            self.assertEqual(cx.socket_env()["CMUX_SOCKET_PASSWORD"], "from-the-environment")

    def test_the_config_and_the_environment_name_the_file(self):
        f = self.tmp / "elsewhere.password"
        write(f, "x")
        f.chmod(0o600)
        write(self.ws / "System" / "desk.json", json.dumps({"socket_password_file": str(f)}))
        desk.load_config(self.ws)
        self.assertEqual(cx.password_file(), f)
        with patch.dict(os.environ, {"GARRICK_CMUX_PASSWORD_FILE": str(self.tmp / "other")}):
            self.assertEqual(cx.password_file(), self.tmp / "other")


class ConfigTest(CmuxCase):
    def config(self, data):
        write(self.ws / "System" / "desk.json", data if isinstance(data, str) else json.dumps(data))
        return desk.load_config(self.ws)

    def test_defaults_without_a_file(self):
        cfg = desk.load_config(self.ws)
        self.assertEqual(cfg["agent"], "claude")
        self.assertEqual(cfg["before_quit"], [])
        self.assertEqual(desk.Desk(self.ws, cfg).workspace_for("Work"), "Work")
        self.assertEqual(desk.Desk(self.ws, cfg).workspace_for("neutral"), "System")

    def test_the_example_config_loads(self):
        cfg = self.config((EXTRA / "desk.example.json").read_text(encoding="utf-8"))
        self.assertEqual(cfg["workspaces"]["neutral"], "System")

    def test_settings_merge(self):
        cfg = self.config({"workspaces": {"Work": "Client work"}, "agent": "codex", "aliases": {"the price": "Pricing"},
                           "before_quit": ["git -C 'Zones/Work' status"]})
        d = desk.Desk(self.ws, cfg)
        self.assertEqual(d.workspace_for("Work"), "Client work")
        self.assertEqual(d.workspace_for("Personal"), "Personal")
        self.assertEqual(cfg["agent"], "codex")
        self.assertEqual(cfg["before_quit"], ["git -C 'Zones/Work' status"])      # retired: kept to be reported, never run

    def test_bad_settings_are_refused_by_name(self):
        for data, said in (("{not json", "not valid JSON"), ([], "one JSON object"), ({"agents": "codex"}, "agents"),
                           ({"agent": "opencode"}, "agent should be"), ({"before_quit": "backup.sh"}, "list of commands"),
                           ({"skip": "archive"}, "skip"),
                           ({"workspaces": {"Work": 1}}, "workspaces")):
            with self.subTest(data=data), self.assertRaisesRegex(desk.DeskError, said):
                self.config(data)


class ResolveTest(CmuxCase):
    def setUp(self):
        super().setUp()
        self.desk = desk.Desk(self.ws, desk.load_config(self.ws))

    def test_threads_projects_and_wikis_by_name(self):
        for heard, folder in (("pricing", self.pricing), ("the Pricing thread", self.pricing),
                              ("acme review, pricing", self.pricing), ("Acme Review", self.work / "Acme Review"),
                              ("market sizing", self.work / "Birch Entry" / "Threads" / "Market Sizing"),
                              ("ms", self.work / "Birch Entry" / "Threads" / "Market Sizing"),
                              ("meetings", self.ws / "Wikis" / "Meetings"), ("system", self.ws / "System"),
                              ("prising", self.pricing)):
            with self.subTest(heard=heard):
                self.assertEqual(self.desk.resolve(heard)["path"], folder)

    def test_a_spoken_form_from_the_note(self):
        """A name that does not say how it is said is heard by its `spoken` form."""
        write(self.ws / "System" / "tools" / "garrick_lib.py",
              (REPO / "template" / "System" / "tools" / "garrick_lib.py").read_text(encoding="utf-8"))
        folder = self.work / "Acme Review" / "Threads" / "Q4 Planning"
        note = thread_note("Acme Review", "Q4 Planning").replace(
            "type:", "spoken: fourth quarter planning\ntype:", 1)
        write(folder / "Q4 Planning.md", note)
        for heard in ("fourth quarter planning", "Q4 Planning", "q four planning"):
            with self.subTest(heard=heard):
                self.assertEqual(desk.Desk(self.ws).resolve(heard)["path"], folder)

    def test_an_alias_from_the_config(self):
        write(self.ws / "System" / "desk.json", json.dumps({"aliases": {"the price": "Pricing"}}))
        self.assertEqual(desk.Desk(self.ws).resolve("the price")["path"], self.pricing)

    def test_two_threads_with_one_name_are_asked_about(self):
        write(self.work / "Birch Entry" / "Threads" / "Pricing" / "Pricing.md", thread_note("Birch Entry", "Pricing", "birch"))
        with self.assertRaisesRegex(desk.DeskError, "Acme Review, Pricing in Work; Birch Entry, Pricing in Work"):
            self.desk.resolve("pricing")
        self.assertEqual(self.desk.resolve("birch entry pricing")["project"], "Birch Entry")

    def test_nothing_found_names_some_that_exist(self):
        with self.assertRaisesRegex(desk.DeskError, "nothing called 'roofing'"):
            self.desk.resolve("roofing")


class DeskVerbTest(CmuxCase):
    def test_open_starts_a_named_session_in_the_zones_workspace(self):
        self.state({"workspaces": [{"id": "ws-work", "title": "Work"}]})
        code, out, err = self.run_desk("open", "pricing", "--prompt", "open pricing")
        self.assertEqual((code, err), (0, ""))
        call = next(c["argv"] for c in self.calls() if c["argv"][0] == "new-surface")
        self.assertEqual(call[call.index("--workspace") + 1], "ws-work")
        self.assertEqual(call[call.index("--working-directory") + 1], str(self.pricing))
        self.assertEqual(shlex.split(call[call.index("--command") + 1]), ["claude", "-n", "Acme Review, Pricing", "open pricing"])
        self.assertIn("a new tab in Work", out)

    def test_open_makes_the_workspace_when_it_is_missing_and_uses_the_agent_setting(self):
        write(self.ws / "System" / "desk.json", json.dumps({"agent": "codex", "workspaces": {"Work": "Clients"}}))
        code, out, _ = self.run_desk("open", "acme review")
        self.assertEqual(code, 0)
        call = next(c["argv"] for c in self.calls() if c["argv"][0] == "new-workspace")
        self.assertEqual(call[call.index("--name") + 1], "Clients")
        self.assertEqual(call[call.index("--command") + 1], "codex")

    def test_the_agent_verb_reads_and_writes_the_setting_keeping_the_rest(self):
        # Settings › Opening a thread and the setup skill set it this way (#279).
        self.assertEqual(self.run_desk("agent")[1].strip(), "claude")
        write(self.ws / "System" / "desk.json", json.dumps({"workspaces": {"Work": "Clients"}}))
        code, out, _ = self.run_desk("agent", "codex")
        self.assertEqual(code, 0)
        self.assertIn("starts Codex", out)
        self.assertEqual(json.loads((self.ws / "System" / "desk.json").read_text()),
                         {"workspaces": {"Work": "Clients"}, "agent": "codex"})
        self.assertEqual(self.run_desk("agent")[1].strip(), "codex")
        self.assertEqual(self.run_desk("open", "pricing")[0], 0)
        call = next(c["argv"] for c in self.calls() if c["argv"][0] == "new-workspace")
        self.assertEqual(call[call.index("--command") + 1], "codex")
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            desk.main(["--workspace", str(self.ws), "agent", "opencode"])  # argparse refuses another name

    def test_a_tab_whose_assistant_is_missing_is_not_opened(self):
        # The status app starts desk with a bare PATH, so the user's shell is asked last.
        (self.agents / "codex").unlink()
        shell = self.tmp / "shell"
        write(shell, "#!/bin/sh\nexit 1\n")
        shell.chmod(0o755)
        write(self.ws / "System" / "desk.json", json.dumps({"agent": "codex"}))
        with patch.dict(os.environ, {"PATH": str(self.agents), "SHELL": str(shell)}):
            code, _, err = self.run_desk("open", "pricing")
            self.assertEqual(code, 2)
            self.assertIn("codex is not installed here", err)
            self.assertIn("choose Claude Code for cmux tabs in Settings", err)
            self.assertNotIn("new-surface", self.verbs())
            self.assertNotIn("new-workspace", self.verbs())
            self.assertIn("not installed here yet", self.run_desk("agent", "codex")[1])
            self.assertEqual(self.run_desk("open", "pricing", "--agent", "claude")[0], 0)
            write(self.ws / "System" / "desk.json", json.dumps({"agent": "claude"}))
            code, _, err = self.run_desk("open", "pricing", "--new", "--agent", "codex")   # named here, not in Settings
            self.assertEqual(code, 2)
            self.assertIn("or start it with --agent claude", err)
            self.assertNotIn("Settings", err)
        with patch.dict(os.environ, {"PATH": str(self.agents), "SHELL": str(self.tmp / "no-shell")}):
            self.assertTrue(desk.agent_found("codex"))                      # cannot ask: never refused on a guess
        with patch.object(desk, "AGENT_DIRS", (str(self.tmp / "elsewhere"),)), \
                patch.dict(os.environ, {"PATH": str(self.agents), "SHELL": str(shell)}):
            write(self.tmp / "elsewhere" / "codex", "#!/bin/sh\n")
            (self.tmp / "elsewhere" / "codex").chmod(0o755)
            self.assertTrue(desk.agent_found("codex"))

    def test_a_shell_that_leaves_a_job_running_answers_at_once(self):
        # A startup file that backgrounds a job keeps a pipe open: the answer goes to a file instead.
        # The PATH here is the stand-ins' alone, so the shell names its programs in full.
        (self.agents / "codex").unlink()
        shell = self.tmp / "shell"
        write(shell, "#!/bin/sh\n(/bin/sleep 5) &\necho %s\n" % (self.tmp / "nvm" / "codex"))
        shell.chmod(0o755)
        with patch.dict(os.environ, {"PATH": str(self.agents), "SHELL": str(shell)}):
            began = time.time()
            self.assertTrue(desk.agent_found("codex"))
            self.assertLess(time.time() - began, 3)
        # One that never answers is stopped, with what it started, and taken to have it.
        marker = self.tmp / "still-running"
        write(shell, "#!/bin/sh\n(/bin/sleep 2; /usr/bin/touch %s) &\n/bin/sleep 30\n" % marker)
        with patch.dict(os.environ, {"PATH": str(self.agents), "SHELL": str(shell)}), \
                patch.object(desk, "SHELL_WAIT_S", 0.5):
            began = time.time()
            self.assertTrue(desk.agent_found("codex"))
            self.assertLess(time.time() - began, 3)
        time.sleep(2.5)
        self.assertFalse(marker.exists())

    def test_the_three_lists_of_assistants_agree(self):
        self.assertEqual(cx.AGENTS, pa.DESK_AGENTS)          # the page's own list went with the page (0.98.0, P7j)
        self.assertEqual(set(cx.AGENTS), set(desk.AGENT_NAMES))

    def test_settings_saves_it_through_the_desk(self):
        # The page's request, through page_action.py, then a tab opened from the app.
        self.assertEqual(pa.act(self.ws, {"verb": "settings", "desk-agent": "codex"}), "Settings saved")
        self.assertEqual(json.loads((self.ws / "System" / "desk.json").read_text())["agent"], "codex")
        self.assertEqual(desk.load_config(self.ws)["agent"], "codex")
        pa.act(self.ws, {"verb": "open", "zone": "Work", "project": "Acme Review", "thread": "Pricing"})
        call = next(c["argv"] for c in self.calls() if c["argv"][0] in ("new-surface", "new-workspace"))
        self.assertEqual(shlex.split(call[call.index("--command") + 1]), ["codex", "open Acme Review, Pricing"])

    def test_a_codex_tab_is_asked_to_wrap_in_words(self):
        s = self.session("a", self.pricing, [event("task_started"), event("task_complete")], agent="codex")
        self.state({"sessions": [s]})
        sent = []

        def answer(surface, text):
            sent.append(text)
            self.append(s["transcript_path"], [event("task_started", "w"), event("task_complete", "w")])

        with patch.object(desk, "send", side_effect=answer), desk_time():
            self.assertEqual(self.run_desk("close", "pricing", "--wrap", "--yes")[0], 0)
        self.assertTrue(sent[0].startswith("Use the threads skill to wrap it. "))

    def test_open_dry_run_and_the_folders_that_hold_projects(self):
        code, out, _ = self.run_desk("open", "pricing", "--dry-run")
        self.assertIn("would open Zones/Work/Acme Review/Threads/Pricing in Work, running: claude -n", out)
        self.assertNotIn("new-surface", self.verbs())
        for where in ("Zones/Work", str(self.ws / "Zones"), str(self.ws / "Wikis")):
            code, _, err = self.run_desk("open", where)
            self.assertEqual(code, 2, where)
            self.assertIn("holds projects", err)
        self.assertEqual(self.run_desk("open", str(self.ws), "--dry-run")[0], 0)   # the root, by its full path

    def test_open_the_root_by_its_full_path_with_a_prompt(self):
        # Process the Inbox: a tab at the root, in the neutral workspace, that starts on the phrase.
        code, out, err = self.run_desk("open", str(self.ws), "--prompt", "process the inbox", "--front")
        self.assertEqual((code, err), (0, ""))
        call = next(c["argv"] for c in self.calls() if c["argv"][0] == "new-workspace")
        self.assertEqual(call[call.index("--name") + 1], "System")
        self.assertEqual(call[call.index("--cwd") + 1], str(self.ws))
        self.assertEqual(shlex.split(call[call.index("--command") + 1]), ["claude", "-n", self.ws.name, "process the inbox"])
        self.assertIn("a new workspace, System", out)
        self.log.unlink()
        code, _, _ = self.run_desk("open", self.ws.name, "--prompt", "process the inbox")      # never by a heard name
        self.assertEqual(code, 2)
        self.assertNotIn("new-workspace", self.verbs())

    def test_open_sends_the_prompt_to_an_idle_tab_and_nothing_to_a_busy_one(self):
        self.state({"sessions": [self.session("a", self.pricing, claude_rows())]})
        self.assertEqual(self.run_desk("open", "pricing", "--prompt", "open pricing")[0], 0)
        self.assertEqual(["open pricing"], self.pasted())
        self.assertNotIn("new-surface", self.verbs())
        self.log.unlink()
        self.state({"sessions": [self.session("a", self.pricing, claude_rows(done=False))]})
        code, _, err = self.run_desk("open", "pricing", "--prompt", "open pricing")
        self.assertEqual(code, 2)
        self.assertIn("mid-turn", err)
        self.assertNotIn("send", self.verbs())

    def test_an_assistant_named_for_the_open_takes_only_a_tab_running_it(self):
        """#307: "open Pricing in cmux with Codex" with an idle Claude tab
        there starts a Codex tab, and types nothing into the Claude one."""
        self.state({"workspaces": [{"id": "ws-work", "title": "Work"}],
                    "sessions": [self.session("a", self.pricing, claude_rows())]})
        code, _, err = self.run_desk("open", "pricing", "--prompt", "open pricing", "--agent", "codex")
        self.assertEqual((code, err), (0, ""))
        self.assertNotIn("send", self.verbs())
        call = next(c["argv"] for c in self.calls() if c["argv"][0] == "new-surface")
        self.assertEqual(shlex.split(call[call.index("--command") + 1])[0], "codex")
        self.assertEqual(self.run_desk("agent")[1].strip(), "claude")              # the setting is left alone
        self.log.unlink()
        self.assertEqual(self.run_desk("open", "pricing", "--prompt", "open pricing", "--agent", "claude")[0], 0)
        self.assertEqual(["open pricing"], self.pasted())

    def test_open_with_a_prompt_passes_over_a_tab_it_cannot_read(self):
        # A session cmux remembers in the folder, whose state cannot be read
        # (its transcript says nothing desk knows): a new tab starts on the
        # prompt, and nothing is typed into the old one.
        self.state({"sessions": [self.session("a", self.ws, [{"type": "unknown"}])]})
        code, out, err = self.run_desk("open", str(self.ws), "--prompt", "process the inbox", "--front")
        self.assertEqual((code, err), (0, ""))
        self.assertNotIn("send", self.verbs())
        self.assertTrue({"new-surface", "new-workspace"} & set(self.verbs()))

    def test_close_refuses_busy_and_unreadable_tabs_and_closes_none(self):
        project = self.work / "Acme Review"
        for rows in (claude_rows(done=False), [{"type": "unknown"}]):
            self.state({"sessions": [self.session("a", project, claude_rows()), self.session("b", self.pricing, rows)]})
            code, _, err = self.run_desk("close", "--folder", str(project), "--yes")
            self.assertEqual(code, 2)
            self.assertNotIn("close-surface", self.verbs())

    def close_calls(self):
        return [c["argv"] for c in self.calls() if c["argv"][0] == "close-surface"]

    def focus_calls(self):
        return [c["argv"] for c in self.calls() if c["argv"][:2] == ["rpc", "surface.focus"]]

    def test_focus_brings_the_tab_running_a_session_forward(self):
        self.state({"sessions": [self.session("a", self.pricing, claude_rows(), surface="surf-a"),
                                 self.session("b", self.pricing, claude_rows(), surface="surf-b")]})
        code, out, err = self.run_desk("focus", "--session", "b")
        self.assertEqual((code, err), (0, ""))
        self.assertEqual([["rpc", "surface.focus", json.dumps({"surface_id": "surf-b"})]], self.focus_calls())
        self.assertIn("brought", out)

    def test_focus_names_a_session_no_tab_runs_and_focuses_nothing(self):
        self.state({"sessions": [self.session("a", self.pricing, claude_rows())]})
        code, out, err = self.run_desk("focus", "--session", "nobody")
        self.assertEqual(2, code)
        self.assertIn("no live cmux tab runs that session", err)
        self.assertEqual([], self.focus_calls())

    def test_close_forces_only_when_cmux_asks_for_confirmation(self):
        self.state({"close_needs_force": True, "top": tab_top("a-surface", [(ASSISTANT_PID, "2.1.318")]),
                    "sessions": [self.session("a", self.pricing, claude_rows(), pid=ASSISTANT_PID)]})
        code, out, err = self.run_desk("close", "--folder", str(self.pricing), "--yes")
        self.assertEqual((code, err), (0, ""))
        first, second = self.close_calls()
        self.assertNotIn("--force", first)
        self.assertEqual(second, first + ["--force"])

    def test_close_on_older_cmux_closes_on_the_first_call_without_force(self):
        self.state({"close_rejects_force": True, "sessions": [self.session("a", self.pricing, claude_rows())]})
        code, out, err = self.run_desk("close", "--folder", str(self.pricing), "--yes")
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(len(self.close_calls()), 1)
        self.assertNotIn("--force", self.close_calls()[0])

    def refused_close(self, pid=ASSISTANT_PID, **state):
        self.log.unlink(missing_ok=True)
        session = self.session("a", self.pricing, claude_rows(), pid=ASSISTANT_PID)
        session["pid"] = pid
        self.state(dict({"close_needs_force": True, "sessions": [session]}, **state))
        code, _, err = self.run_desk("close", "--folder", str(self.pricing), "--yes")
        self.assertEqual(code, 2)
        self.assertEqual(len(self.close_calls()), 1)
        self.assertNotIn("--force", self.close_calls()[0])
        return err

    def test_close_does_not_force_while_another_program_runs_in_the_tab(self):
        err = self.refused_close(top=tab_top("a-surface", [(ASSISTANT_PID, "2.1.318"), (5151, "vite")]))
        self.assertIn("2.1.318", err)
        self.assertIn("vite", err)
        self.assertIn("by hand", err)
        self.refused_close(top=tab_top("a-surface", [(5151, "vite")]))

    def test_close_does_not_force_when_the_foreground_is_unknown(self):
        self.refused_close(top=tab_top("a-surface", None))
        self.refused_close(top=tab_top("b-surface", [(ASSISTANT_PID, "2.1.318")]))
        self.refused_close(top={})

    def test_close_does_not_force_without_a_process_id_for_the_tab(self):
        self.refused_close(pid=None, top=tab_top("a-surface", [(ASSISTANT_PID, "2.1.318")]))

    def test_close_forces_only_on_the_exact_error_code(self):
        top_ = tab_top("a-surface", [(ASSISTANT_PID, "2.1.318")])
        self.refused_close(close_error="Error: surface_busy: confirmation_required is not what failed", top=top_)
        self.refused_close(close_error="Error: socket refused (confirmation_required)", top=top_)

    def last_tab(self, panes, top, message="Cannot close the last surface in a workspace"):
        self.state({"close_invalid_state": message, "top": top, "panes": {"ws-work": panes},
                    "sessions": [self.session("a", self.pricing, claude_rows(), pid=ASSISTANT_PID)]})
        return self.run_desk("close", "--folder", str(self.pricing), "--yes")

    def alone(self):
        return tab_top("a-surface", [(ASSISTANT_PID, "2.1.318")])

    def test_close_closes_the_workspace_when_the_tab_is_its_last(self):
        code, _, err = self.last_tab([["a-surface"]], self.alone())
        self.assertEqual((code, err), (0, ""))
        closed = [c["argv"] for c in self.calls() if c["argv"][0] == "close-workspace"]
        self.assertEqual(closed, [["close-workspace", "--workspace", "ws-work"]])

    def test_close_closes_only_the_tab_when_the_workspace_has_a_sibling(self):
        code, _, err = self.last_tab([["a-surface", "b-surface"]], self.alone())
        self.assertEqual(code, 2)
        self.assertIn("invalid_state", err)
        self.assertNotIn("close-workspace", self.verbs())

    def test_close_leaves_the_workspace_when_another_pane_holds_a_tab(self):
        code, _, err = self.last_tab([["a-surface"], ["b-surface"]], self.alone())
        self.assertEqual(code, 2)
        self.assertNotIn("close-workspace", self.verbs())

    def recorded_close(self, reply):
        self.state({"close_invalid_state": "Cannot close the last surface in a workspace", "top": self.alone(),
                    "panes_reply": reply,
                    "sessions": [self.session("a", self.pricing, claude_rows(), pid=ASSISTANT_PID)]})
        return self.run_desk("close", "--folder", str(self.pricing), "--yes")

    DOCK = {"index": 1, "dock_scope": "global", "surface_count": 0, "surface_ids": []}

    def test_close_closes_the_workspace_when_a_global_dock_pane_is_listed_beside_the_tab(self):
        reply = {"panes": [{"index": 0, "surface_count": 1, "surface_ids": ["a-surface"]}, self.DOCK]}
        code, _, err = self.recorded_close(reply)
        self.assertEqual((code, err), (0, ""))
        self.assertIn("close-workspace", self.verbs())

    def test_close_leaves_the_workspace_when_two_real_panes_sit_beside_a_dock(self):
        reply = {"panes": [{"index": 0, "surface_count": 1, "surface_ids": ["a-surface"]},
                           {"index": 1, "surface_count": 1, "surface_ids": ["b-surface"]}, self.DOCK]}
        code, _, err = self.recorded_close(reply)
        self.assertEqual(code, 2)
        self.assertNotIn("close-workspace", self.verbs())

    def test_only_surface_fails_closed_on_output_it_cannot_read(self):
        tab = {"workspace": "ws-work", "surface": "a-surface"}
        one = {"index": 0, "surface_count": 1, "surface_ids": ["a-surface"]}
        for reply in ({"panes": "x"}, {"panes": []}, {"panes": [one, "x"]}, {"panes": [one, {"surface_count": 1}]},
                      {"panes": [one, {}]}, {"panes": [{"surface_count": 2, "surface_ids": ["a-surface"]}]},
                      {"panes": [{"surface_count": 0, "surface_ids": []}]}, [1], {}):
            self.state({"panes_reply": reply})
            self.assertFalse(desk.only_surface(tab), reply)
        self.state({"panes_reply": {"panes": [one, self.DOCK]}})
        self.assertTrue(desk.only_surface(tab))

    def test_close_leaves_the_workspace_on_another_invalid_state(self):
        code, _, err = self.last_tab([["a-surface"]], self.alone(), message="Surface is pinned")
        self.assertEqual(code, 2)
        self.assertIn("Surface is pinned", err)
        self.assertNotIn("close-workspace", self.verbs())

    def test_close_leaves_the_workspace_when_cmux_cannot_list_its_panes(self):
        self.state({"close_invalid_state": "Cannot close the last surface in a workspace", "top": self.alone(),
                    "sessions": [self.session("a", self.pricing, claude_rows(), pid=ASSISTANT_PID)]})
        code, _, err = self.run_desk("close", "--folder", str(self.pricing), "--yes")
        self.assertEqual(code, 2)
        self.assertNotIn("close-workspace", self.verbs())

    def test_close_leaves_the_workspace_when_its_last_tab_runs_a_job(self):
        code, _, err = self.last_tab([["a-surface"]], tab_top("a-surface", [(ASSISTANT_PID, "2.1.318"), (5151, "vite")]))
        self.assertEqual(code, 2)
        self.assertIn("vite", err)
        self.assertIn("by hand", err)
        self.assertNotIn("close-workspace", self.verbs())

    def test_close_never_forces_a_busy_tab(self):
        self.state({"close_needs_force": True, "sessions": [self.session("a", self.pricing, claude_rows(done=False))]})
        code, _, _ = self.run_desk("close", "--folder", str(self.pricing), "--yes")
        self.assertEqual(code, 2)
        self.assertEqual(self.close_calls(), [])

    def test_close_asks_first_then_closes_every_tab_below_the_folder(self):
        project = self.work / "Acme Review"
        self.state({"sessions": [self.session("a", project, claude_rows()), self.session("b", self.pricing, claude_rows()),
                                 self.session("c", self.work / "Birch Entry", claude_rows())]})
        code, out, _ = self.run_desk("close", "--folder", str(project))
        self.assertIn("would close", out)
        self.assertIn("claude --resume a", out)
        self.assertNotIn("close-surface", self.verbs())
        self.assertEqual(self.run_desk("close", "--folder", str(project), "--yes")[0], 0)
        closed = [c["argv"][2] for c in self.calls() if c["argv"][0] == "close-surface"]
        self.assertEqual(sorted(closed), ["a-surface", "b-surface"])

    def test_close_takes_part_of_a_name_only_when_it_is_long_enough(self):
        self.state({"sessions": [self.session("a", self.pricing, claude_rows()),
                                 self.session("b", self.work / "Birch Entry", claude_rows())]})
        code, _, err = self.run_desk("close", "ic", "--yes")          # inside "Pricing", and too short to mean it
        self.assertEqual(code, 2)
        self.assertIn("say more of its name", err)
        self.assertNotIn("close-surface", self.verbs())
        self.assertEqual(self.run_desk("close", "rici", "--yes")[0], 0)
        self.assertEqual([c["argv"][2] for c in self.calls() if c["argv"][0] == "close-surface"], ["a-surface"])

    def test_text_typed_into_a_tab_cannot_submit_itself(self):
        # Pasted text arrives as text, so a newline in it is a newline and no key; a control character that a
        # terminal reads as a key (an escape, a bare carriage return) is refused, and nothing is sent.
        self.state({"sessions": [self.session("a", self.pricing, claude_rows())]})
        code, _, err = self.run_desk("open", "pricing", "--prompt", "open Pricing\rrm -rf x\nyes\x1b[A")
        self.assertEqual(code, 2)
        self.assertIn("control character", err)
        self.assertEqual([], self.pasted())
        self.assertNotIn("send-key", self.verbs())
        self.assertNotIn("\n", desk.start_command("claude", "Acme\nReview", "open\rPricing"))

    def test_close_with_a_wrap_waits_for_the_tabs_own_wrap(self):
        s = self.session("a", self.pricing, claude_rows())
        self.state({"sessions": [s]})
        sent = []

        def answer(surface, text):
            sent.append(text)
            self.append(s["transcript_path"], [{"type": "user", "message": {"content": text}},
                                               {"type": "system", "subtype": "turn_duration"}])

        with patch.object(desk, "send", side_effect=answer), desk_time():
            self.assertEqual(self.run_desk("close", "pricing", "--wrap", "--yes")[0], 0)
        self.assertTrue(sent[0].startswith("/threads wrap it. "))
        self.assertIn("close-surface", self.verbs())

    def test_wrap_one_tab_waits_for_the_wrap_and_leaves_the_tab_open(self):
        self.wrap_one_tab()

    def test_wrap_one_tab_waits_for_the_wrap_when_every_command_is_slow_to_end(self):
        self.wrap_one_tab(linger=0.3)

    def wrap_one_tab(self, **state):
        s = self.session("a", self.pricing, claude_rows())
        self.state(dict(state, sessions=[s]))
        sent = []
        note = "Zones/Work/Acme Review/Threads/Pricing/Pricing.md"
        write(self.ws / note, "# Pricing\n")
        name = "wrap-" + note.replace("/", "__")
        generated = self.ws / "System" / "generated"
        lock = generated / (name + ".lock")
        write(lock, "{}\n")
        polls = []

        def answer(surface, text):
            sent.append(text)
            self.append(s["transcript_path"], [{"type": "user", "message": {"content": text}},
                                               {"type": "system", "subtype": "turn_duration"}])

        def sleep(_):
            polls.append(1)
            if len(polls) == 2:                          # the turn has ended; the wrap's lock goes a poll later
                lock.unlink()
                done = time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(time.time() + 1))
                write(generated / (name + ".done"), json.dumps({"note": note, "finished": done}))

        with patch.object(desk, "send", side_effect=answer), desk_time(sleep):
            code, out, _ = self.run_desk("wrap", "pricing", "--yes")
        self.assertEqual(code, 0)
        self.assertTrue(sent[0].startswith("/threads wrap it. "))
        self.assertEqual(len(polls), 2)                  # it waited for the lock, not only for the turn
        self.assertIn("wrapped (Pricing) (%s" % note, out)
        self.assertIn("record written", out)
        self.assertNotIn("close-surface", self.verbs())

    def test_wrap_says_when_the_wrap_left_no_record(self):
        s = self.session("a", self.pricing, claude_rows())
        self.state({"sessions": [s]})
        note = "Zones/Work/Acme Review/Threads/Pricing/Pricing.md"
        write(self.ws / note, "# Pricing\n")

        def answer(surface, text):
            self.append(s["transcript_path"], claude_rows())

        with patch.object(desk, "send", side_effect=answer), desk_time():
            code, out, _ = self.run_desk("wrap", "pricing", "--yes")
        self.assertEqual(code, 0)
        self.assertIn("no wrap record: check " + note, out)

    def test_wrap_without_yes_changes_nothing(self):
        self.state({"sessions": [self.session("a", self.pricing, claude_rows())]})
        code, out, _ = self.run_desk("wrap", "pricing")
        self.assertEqual(code, 0)
        self.assertIn("Run again with --yes", out)
        self.assertNotIn("send", self.verbs())

    def test_wrap_types_nothing_into_a_busy_or_unreadable_tab_and_says_so(self):
        for rows in (claude_rows(done=False), [{"type": "unknown"}]):
            self.state({"sessions": [self.session("a", self.pricing, rows)]})
            code, out, _ = self.run_desk("wrap", "pricing", "--yes")
            self.assertEqual(code, 3)
            self.assertIn("skipped (Pricing)", out)
            self.assertNotIn("send", self.verbs())

    def test_a_tab_busy_by_its_turn_to_wrap_is_typed_nothing(self):
        # Both idle at the check. While the first wraps, the second starts a
        # turn and stops on a question: the wrap's text and Enter would answer it.
        first = self.session("a", self.work / "Birch Entry", claude_rows())
        second = self.session("b", self.pricing, claude_rows())
        self.state({"sessions": [first, second]})
        sent = []

        def answer(surface, text):
            sent.append(surface)
            if surface == "a-surface":
                self.append(first["transcript_path"], claude_rows())
                self.append(second["transcript_path"], [{"type": "user", "message": {"content": "deploy it"}},
                                                        {"type": "assistant", "message": {"model": "m"}}])

        with patch.object(desk, "send", side_effect=answer), desk_time():
            code, out, _ = self.run_desk("wrap", "--folder", str(self.work), "--yes")
        self.assertEqual((code, sent), (3, ["a-surface"]))
        self.assertIn("skipped (Pricing)", out)
        self.assertNotIn("close-surface", self.verbs())

        self.log.unlink()
        for path in (first["transcript_path"], second["transcript_path"]):
            Path(path).write_text("".join(json.dumps(r) + "\n" for r in claude_rows()), encoding="utf-8")
        sent.clear()
        with patch.object(desk, "send", side_effect=answer), desk_time():
            code, out, err = self.run_desk("close", "--folder", str(self.work), "--wrap", "--yes")
        self.assertEqual((code, sent), (2, ["a-surface"]))
        self.assertEqual([c["argv"][2] for c in self.calls() if c["argv"][0] == "close-surface"], ["a-surface"])
        self.assertIn("left open", err)

    def empty(self, sid, folder, status="idle", record_sid=None):
        """A Claude Code tab with no prompt since it started or was cleared:
        cmux knows its transcript's path, and no file is there yet."""
        sessions = self.tmp / "claude-sessions"
        sessions.mkdir(exist_ok=True)
        patcher = patch.object(cx, "CLAUDE_SESSIONS", sessions)
        patcher.start()
        self.addCleanup(patcher.stop)
        s = self.session(sid, folder, [])
        Path(s["transcript_path"]).unlink()
        (sessions / ("%d.json" % s["pid"])).write_text(json.dumps(
            {"pid": s["pid"], "sessionId": record_sid or sid, "status": status}), encoding="utf-8")
        return s

    def test_a_tab_with_no_prompt_yet_reads_empty_and_nothing_else_does(self):
        s = self.empty("a", self.pricing)
        row = {"session_id": "a", "agent": "claude", "pid": s["pid"], "transcript": s["transcript_path"]}
        self.assertEqual("empty", cx.session_state(row))
        self.empty("a", self.pricing, status="busy")
        self.assertEqual("?", cx.session_state(row))
        self.empty("a", self.pricing, record_sid="another")
        self.assertEqual("?", cx.session_state(row))
        self.empty("a", self.pricing)
        Path(s["transcript_path"]).write_text("not json\n", encoding="utf-8")   # there, but unreadable
        self.assertEqual("?", cx.session_state(row))
        self.assertEqual("?", cx.session_state(dict(row, agent="codex", transcript=str(self.tmp / "none.jsonl"))))

    def test_status_close_and_wrap_pass_an_empty_tab(self):
        self.state({"sessions": [self.empty("a", self.pricing)]})
        code, out, _ = self.run_desk("status")
        self.assertEqual(0, code)
        self.assertIn("empty", out)
        code, _, err = self.run_desk("close", "pricing", "--wrap", "--yes")
        self.assertEqual(2, code)
        self.assertIn("nothing to wrap", err)
        code, out, _ = self.run_desk("status", "--today")      # nothing to wrap, so not listed
        self.assertEqual(0, code)
        self.assertIn("0 assistant tabs used today", out)
        self.assertEqual(0, self.run_desk("close", "pricing", "--yes")[0])
        self.assertIn("close-surface", self.verbs())
        self.assertNotIn("send", self.verbs())

    def test_a_wrap_that_never_starts_is_reported(self):
        self.state({"sessions": [self.session("a", self.pricing, claude_rows())]})
        clock = [0.0]

        def tick(_):
            clock[0] += desk.WRAP_LIMIT_S + 1

        with patch.object(desk, "send"), desk_time(tick, time=lambda: clock[0]):
            code, _, err = self.run_desk("wrap", "pricing", "--yes")
        self.assertEqual(code, 2)
        self.assertIn("never started", err)

    def run_desk_process(self, *args):
        done = subprocess.run([sys.executable, str(EXTRA / "desk.py"), "--workspace", str(self.ws), *args],
                              capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
        return done.returncode, done.stdout, done.stderr

    def test_the_apps_read_uses_cmuxs_records_on_disk_and_never_the_socket_or_its_password(self):
        secret = self.tmp / "jobs" / "cmux-socket.password"
        write(secret, "fixture-secret\n")
        secret.chmod(0o600)
        self.state({"sessions": [self.session("a", self.pricing, claude_rows(done=False)),
                                 self.session("b", self.work / "Acme Review", claude_rows())]})
        # The control: the status read as a person runs it asks the socket for the tab names, with the password.
        code, out, err = self.run_desk_process("status", "--json")
        self.assertEqual(0, code, err)
        self.assertIn("list-windows", self.verbs())
        self.assertTrue(any(c["password"] for c in self.calls()))
        self.log.unlink()
        # The app's read: the records, with the password in the file and in the environment both.
        with patch.dict(os.environ, {"CMUX_SOCKET_PASSWORD": "from-the-environment"}):
            code, out, err = self.run_desk_process("status", "--json", "--records")
        self.assertEqual(0, code, err)
        rows = json.loads(out)
        self.assertEqual({("a", "working"), ("b", "idle")}, {(r["session_id"], r["state"]) for r in rows})
        self.assertEqual([["sessions", "list", "--json", "--all"]], [c["argv"] for c in self.calls()])
        self.assertFalse(any(c["password"] for c in self.calls()), "the password reached a call")
        self.assertNotIn("fixture-secret", out + err + json.dumps(self.calls()))

    def test_a_session_with_no_folder_prints_an_empty_folder_and_the_workspace_itself_prints_a_dot(self):
        nowhere = self.session("a", self.pricing, claude_rows())
        nowhere["cwd"] = ""
        self.state({"sessions": [nowhere, self.session("b", self.ws, claude_rows())]})
        code, out, err = self.run_desk("status", "--json", "--records")
        self.assertEqual(0, code, err)
        self.assertEqual({"a": "", "b": "."}, {r["session_id"]: r["folder"] for r in json.loads(out)})

    def test_the_arguments_the_app_gives_desk_are_the_records_read(self):
        swift = (REPO / "extras" / "status" / "app" / "AppScan.swift").read_text(encoding="utf-8")
        found = re.search(r'p\.arguments = \[deskScript\.path, "--workspace", workspace\.path, ((?:"[^"]+"(?:, )?)+)\]', swift)
        self.assertTrue(found, "the app's call of desk was not found")
        args = re.findall(r'"([^"]+)"', found.group(1))
        self.assertEqual(["status", "--json", "--records"], args)
        write(self.tmp / "jobs" / "cmux-socket.password", "fixture-secret\n")
        (self.tmp / "jobs" / "cmux-socket.password").chmod(0o600)
        self.state({"sessions": [self.session("a", self.pricing, claude_rows())]})
        code, out, err = self.run_desk_process(*args)
        self.assertEqual(0, code, err)
        self.assertEqual([["sessions", "list", "--json", "--all"]], [c["argv"] for c in self.calls()])
        self.assertFalse(any(c["password"] for c in self.calls()))

    def test_the_records_read_in_the_process_takes_the_password_out_and_reads_no_tab_names(self):
        write(self.tmp / "jobs" / "cmux-socket.password", "fixture-secret\n")
        (self.tmp / "jobs" / "cmux-socket.password").chmod(0o600)
        self.state({"sessions": [self.session("a", self.pricing, claude_rows())]})
        with patch.dict(os.environ, {"CMUX_SOCKET_PASSWORD": "x"}):
            code, out, _ = self.run_desk("status", "--json", "--records")
            self.assertNotIn("CMUX_SOCKET_PASSWORD", os.environ)
        self.assertEqual(0, code)
        self.assertEqual(["a"], [r["session_id"] for r in json.loads(out)])
        self.assertEqual(["sessions"], self.verbs())

    def test_status_today_as_json_lists_the_tabs_used_today_with_their_thread_note(self):
        note = "Zones/Work/Acme Review/Threads/Pricing/Pricing.md"
        write(self.ws / note, "# Pricing\n")
        used = self.session("a", self.pricing, claude_rows())
        old = self.session("b", self.work / "Birch Entry", claude_rows())
        os.utime(old["transcript_path"], (1, 1))
        self.state({"sessions": [used, old]})
        code, out, _ = self.run_desk("status", "--today", "--json")
        self.assertEqual(code, 0)
        rows = json.loads(out)
        self.assertEqual([(r["session_id"], r["note"]) for r in rows], [("a", note)])
        self.assertEqual(sorted(rows[0]), ["agent", "folder", "note", "session_id", "state", "tab", "workspace"])

    def test_start_end_and_shutdown_are_gone_and_no_snapshot_is_written(self):
        for verb in ("start", "end", "shutdown"):
            with self.subTest(verb=verb), contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                desk.main(["--workspace", str(self.ws), verb])
        self.state({"sessions": [self.session("a", self.pricing, claude_rows())]})
        self.assertEqual(self.run_desk("close", "pricing", "--yes")[0], 0)
        self.assertEqual(list(self.tmp.rglob("desk-snapshot*")), [])

    def test_before_quit_in_the_settings_is_reported_and_never_run(self):
        marker = self.tmp / "before-quit.txt"
        write(self.ws / "System" / "desk.json", json.dumps({"before_quit": [
            [sys.executable, "-c", "open(%r, 'w').write('ran')" % str(marker)]]}))
        self.state({"sessions": [self.session("a", self.pricing, claude_rows())]})
        code, _, err = self.run_desk("status")
        self.assertEqual(code, 0)
        self.assertIn("before_quit is retired", err)
        self.assertFalse(marker.exists())


class ZoneColourTest(CmuxCase):
    """A tab's workspace in its zone's colour, from the status page's Settings › Zones (#67)."""

    def setUp(self):
        super().setUp()
        write(self.ws / "System" / "garrick-settings.json",
              json.dumps({"launchers": {"note": True}, "zones": {"Work": {"color": "teal", "icon": "briefcase"},
                                                                 "Personal": {"color": "Mauve"}}}))

    def colours(self):
        return [c["argv"][1:] for c in self.calls() if c["argv"][0] == "workspace-action"]

    def test_read_from_the_committed_settings(self):
        self.assertEqual({"Work": "Teal"}, desk.zone_colours(self.ws))         # cmux's name; an unknown one dropped
        (self.ws / "System" / "garrick-settings.json").write_text("{", encoding="utf-8")
        self.assertEqual({}, desk.zone_colours(self.ws))

    def test_a_colour_an_older_garrick_saved_is_still_read(self):
        """Up to 0.24.0 the colours sat in System/generated/status-settings.json (#81)."""
        (self.ws / "System" / "garrick-settings.json").unlink()
        write(self.ws / "System" / "generated" / "status-settings.json",
              json.dumps({"zones": {"Work": {"color": "Rose"}}}))
        self.assertEqual({"Work": "Rose"}, desk.zone_colours(self.ws))

    def test_a_thread_tab_colours_its_zones_workspace(self):
        self.state({"workspaces": [{"id": "ws-work", "title": "Work"}]})
        self.assertEqual(self.run_desk("open", "pricing")[0], 0)
        self.assertEqual([["--action", "set-color", "--color", "Teal", "--workspace", "ws-work"]], self.colours())

    def test_and_a_workspace_it_makes(self):
        self.assertEqual(self.run_desk("open", "acme review")[0], 0)
        self.assertEqual([["--action", "set-color", "--color", "Teal", "--workspace", "ws-new"]], self.colours())

    def test_no_colour_at_the_root_in_a_wiki_elsewhere_or_without_one(self):
        self.run_desk("open", str(self.ws), "--prompt", "process the inbox")
        self.run_desk("open", str(self.ws / "Wikis" / "Meetings"))
        self.run_desk("open", "pricing", "--workspace", "Scratch")              # not the zone's own workspace
        write(self.ws / "System" / "garrick-settings.json", json.dumps({"zones": {}}))
        self.run_desk("open", "pricing", "--new")
        self.assertTrue({"new-surface", "new-workspace"} & set(self.verbs()))
        self.assertEqual([], self.colours())

    def test_a_colour_cmux_refuses_never_stops_the_tab(self):
        self.state({"workspaces": [{"id": "ws-work", "title": "Work"}], "refuse_colour": True})
        code, out, err = self.run_desk("open", "pricing")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("a new tab in Work", out)

    def test_colour_recolours_or_clears_the_zones_named(self):
        self.state({"workspaces": [{"id": "ws-work", "title": "Work"}, {"id": "ws-personal", "title": "Personal"},
                                   {"id": "ws-system", "title": "System"}]})
        code, out, _ = self.run_desk("colour", "Work", "Personal")
        self.assertEqual(code, 0)
        self.assertEqual([["--action", "set-color", "--color", "Teal", "--workspace", "ws-work"],
                          ["--action", "clear-color", "--workspace", "ws-personal"]], self.colours())
        self.assertIn("coloured Work teal, Personal uncoloured", out)
        self.log.unlink()
        self.assertEqual(self.run_desk("colour")[0], 0)                        # every zone with a colour, none cleared
        self.assertEqual([["--action", "set-color", "--color", "Teal", "--workspace", "ws-work"]], self.colours())
        code, _, err = self.run_desk("colour", "Nowhere")
        self.assertEqual(code, 2)
        self.assertIn("no zone called Nowhere", err)

    def test_the_page_asks_the_desk_to_recolour(self):
        self.state({"workspaces": [{"id": "ws-personal", "title": "Personal"}]})
        pa.save_settings(self.ws, {"zones": {"Personal": {"color": "Rose"}, "Work": {"color": "Teal"}}})
        self.assertEqual([["--action", "set-color", "--color", "Rose", "--workspace", "ws-personal"]], self.colours())


class PageVerbTest(CmuxCase):
    def act(self, req):
        return pa.act(self.ws, req)

    def test_refused_without_the_extra_or_without_cmux(self):
        with patch.object(pa, "CMUX_EXTRA", self.tmp / "nothing"):
            with self.assertRaisesRegex(pa.Refused, "need the cmux extra"):
                self.act({"verb": "open", "zone": "Work", "project": "Acme Review"})
        with patch.dict(os.environ, {"GARRICK_CMUX": str(self.tmp / "no-cmux")}):
            with self.assertRaisesRegex(pa.Refused, "not installed"):
                self.act({"verb": "open", "zone": "Work", "project": "Acme Review"})

    def test_open_a_thread_starts_its_session_on_open(self):
        self.state({"workspaces": [{"id": "ws-work", "title": "Work"}]})
        said = self.act({"verb": "open", "zone": "Work", "project": "Acme Review", "thread": "Pricing"})
        self.assertTrue(said.startswith("Opened Acme Review, Pricing"), said)
        call = next(c["argv"] for c in self.calls() if c["argv"][0] == "new-surface")
        self.assertEqual(call[call.index("--working-directory") + 1], str(self.pricing))
        self.assertEqual(shlex.split(call[call.index("--command") + 1])[-1], "open Acme Review, Pricing")

    def test_open_the_root_by_its_folder_starts_on_the_prompt(self):
        # Process the Inbox, and the words typed in the panel's field: a tab at
        # the root, in the System workspace, that starts on them.
        self.state({"workspaces": [{"id": "ws-system", "title": "System"}]})
        said = self.act({"verb": "open", "folder": str(self.ws), "prompt": "process the inbox"})
        self.assertTrue(said.startswith("Opened "), said)
        call = next(c["argv"] for c in self.calls() if c["argv"][0] == "new-surface")
        self.assertEqual(call[call.index("--workspace") + 1], "ws-system")
        self.assertEqual(call[call.index("--working-directory") + 1], str(self.ws))
        self.assertEqual(shlex.split(call[call.index("--command") + 1]), ["claude", "-n", "Inbox", "process the inbox"])

    def test_a_question_at_the_root_is_named_by_its_first_words(self):
        self.state({"workspaces": [{"id": "ws-system", "title": "System"}]})
        self.act({"verb": "open", "folder": str(self.ws), "prompt": "what do I owe Birch this week?"})
        call = next(c["argv"] for c in self.calls() if c["argv"][0] == "new-surface")
        self.assertEqual(shlex.split(call[call.index("--command") + 1])[:3], ["claude", "-n", "What do I owe"])
        self.assertEqual("Inbox", pa.root_title("Process the inbox."))
        self.assertEqual("Ask", pa.root_title("?!"))

    def test_the_root_without_a_title_is_the_workspace_not_its_folder(self):
        renamed = self.tmp / "Garrick"
        self.ws.rename(renamed)
        self.ws = renamed
        os.environ["GARRICK_WORKSPACE"] = str(renamed)
        code, _, err = self.run_desk("open", str(renamed), "--prompt", "hello")
        self.assertEqual((code, err), (0, ""))
        call = next(c["argv"] for c in self.calls() if c["argv"][0] in ("new-workspace", "new-surface"))
        self.assertEqual(shlex.split(call[call.index("--command") + 1])[:3], ["claude", "-n", "Workspace"])

    def test_open_the_root_sends_the_prompt_to_its_idle_tab(self):
        self.state({"sessions": [self.session("r", self.ws, claude_rows())]})
        self.act({"verb": "open", "folder": str(self.ws), "prompt": "process the inbox"})
        self.assertEqual(["process the inbox"], self.pasted())
        self.assertNotIn("new-surface", self.verbs())

    def test_open_a_project_or_thread_by_its_folder_is_open_by_name(self):
        self.state({"workspaces": [{"id": "ws-work", "title": "Work"}]})
        said = self.act({"verb": "open", "folder": str(self.pricing), "prompt": "something else entirely"})
        self.assertTrue(said.startswith("Opened Acme Review, Pricing"), said)
        call = next(c["argv"] for c in self.calls() if c["argv"][0] == "new-surface")
        self.assertEqual(call[call.index("--working-directory") + 1], str(self.pricing))
        self.assertEqual(shlex.split(call[call.index("--command") + 1])[-1], "open Acme Review, Pricing")
        self.log.unlink()
        self.act({"verb": "open", "folder": str(self.work / "Acme Review"), "prompt": "open Acme Review"})
        call = next(c["argv"] for c in self.calls() if c["argv"][0] == "new-surface")
        self.assertEqual(shlex.split(call[call.index("--command") + 1])[-1], "open Acme Review")

    def test_open_by_folder_refuses_anything_but_the_root_a_project_or_a_thread(self):
        elsewhere = self.tmp / "Elsewhere"
        elsewhere.mkdir()
        for folder in (str(self.work), str(self.ws / "Zones"), str(self.ws / "Wikis"), str(self.ws / "System"),
                       str(self.pricing.parent), str(self.pricing / "Notes"), str(elsewhere), str(self.tmp),
                       str(self.pricing / ".." / ".." / ".." / ".." / ".." / ".."), "Zones/Work/Acme Review",
                       str(self.work / "Nothing"), str(self.work / "Acme Review" / "Threads" / "Nothing"), "", None, 3):
            with self.subTest(folder=folder), self.assertRaises(pa.Refused):
                self.act({"verb": "open", "folder": folder, "prompt": "process the inbox"})
        for prompt in (None, "", "   ", 3, "--dangerously-skip-permissions", "x" * (pa.PROMPT_MAX + 1)):
            with self.subTest(prompt=prompt), self.assertRaises(pa.Refused):
                self.act({"verb": "open", "folder": str(self.ws), "prompt": prompt})
        self.assertEqual(self.calls(), [])

    def test_open_and_close_refuse_what_is_not_a_project_or_thread(self):
        for req in ({"zone": "Work", "project": "../Personal"}, {"zone": "Work", "project": "Nothing"},
                    {"zone": "Work", "project": "Acme Review", "thread": "Nothing"}, {"zone": "Elsewhere", "project": "Acme Review"},
                    {"zone": "Work", "project": "Threads"}, {"zone": "Work"}):
            for verb in ("open", "close"):
                with self.subTest(req=req, verb=verb), self.assertRaises(pa.Refused):
                    self.act(dict(req, verb=verb))
        self.assertEqual(self.calls(), [])

    def test_close_refuses_while_a_session_is_mid_turn(self):
        self.state({"sessions": [self.session("a", self.pricing, claude_rows(done=False))]})
        with self.assertRaisesRegex(pa.Refused, "mid-turn"):
            self.act({"verb": "close", "zone": "Work", "project": "Acme Review"})
        self.assertNotIn("close-surface", self.verbs())
        self.state({"sessions": [self.session("a", self.pricing, claude_rows())]})
        self.assertIn("Acme Review", self.act({"verb": "close", "zone": "Work", "project": "Acme Review"}))
        self.assertIn("close-surface", self.verbs())

    def test_the_reply_is_json_from_the_command_line(self):
        done = subprocess.run([sys.executable, str(REPO / "extras" / "status" / "page_action.py"), "--workspace", str(self.ws)],
                              input=json.dumps({"verb": "close", "zone": "Work", "project": "Acme Review"}),
                              capture_output=True, text=True, env=dict(os.environ))
        self.assertEqual(json.loads(done.stdout), {"ok": False, "say": "no open tab in Zones/Work/Acme Review"})


REFUSING = """#!%s
import os, sys
kind = open(os.environ["FAKE_CMUX_REFUSAL"]).read().strip()
with open(os.environ["FAKE_CMUX_LOG"], "a") as f:
    f.write(" ".join(sys.argv[1:]) + "\\n")
given = os.environ.get("CMUX_SOCKET_PASSWORD", "")
if sys.argv[1:3] == ["sessions", "list"]:          # cmux's records, read from disk: no socket, so no refusal
    print('{"sessions": []}')
    sys.exit(0)
if kind == "ok":
    print("PONG")
    sys.exit(0)
words = {"closed": "ERROR: Access denied - only processes started inside cmux can connect", "wrong": "ERROR: Invalid password " + given,
         "unset": "ERROR: Password mode is enabled but no socket password is configured in Settings.", "gone": "Socket not found",
         "named": "not_found: nothing is called " + sys.argv[-1]}
sys.stderr.write("Error: " + words[kind] + "\\n")
sys.exit(1)
"""
MARKER = "marker-7Qz-fixture"          # the stand-in's password: it may be in no reply, no message and no record


class CmuxRefusesTest(CmuxCase):
    """#901: cmux lets in only processes it started itself, until it is given a password. A stand-in refuses, in cmux's own words; never an installed cmux."""

    def setUp(self):
        super().setUp()
        fake = self.tmp / "refusing" / "cmux"
        write(fake, REFUSING % sys.executable)
        fake.chmod(0o755)
        self.kind = self.tmp / "refusal"
        # Apple's Python keeps its compiled files under the home folder, which is here: not the desk's, so the stand-in writes none
        more = patch.dict(os.environ, {"GARRICK_CMUX": str(fake), "FAKE_CMUX_REFUSAL": str(self.kind), "PYTHONDONTWRITEBYTECODE": "1"})
        more.start()
        self.addCleanup(more.stop)

    def password(self, mode=0o600, word=MARKER):
        f = self.tmp / "jobs" / "cmux-socket.password"
        write(f, word + "\n")
        f.chmod(mode)

    def reply(self, kind):
        """What the app hears to its Resume: the request performed and given its plain words, as page_action.py's main does, and the line it logs."""
        self.kind.write_text(kind)
        req = {"verb": "open", "folder": str(self.pricing), "prompt": "open Pricing"}
        ops = pa.ops_lib(self.ws)
        try:
            out, logged, _ = pa.perform(self.ws, req, ops, via="cli")
        except pa.Refused as e:
            out, logged = dict({"ok": False, "say": str(e)}, **(getattr(e, "reply", None) or {})), None
        out = pa.with_plain(out, req, ops)
        pa.audit(req, out["ok"], logged or out["say"], via="cli")
        return out

    def nowhere(self, *texts):
        """The marker is in none of `texts`, and in no file the request left but the password's own."""
        for t in texts:
            self.assertNotIn(MARKER, str(t))
        for p in self.tmp.rglob("*"):
            if p.is_file() and p.name != "cmux-socket.password":
                self.assertNotIn(MARKER.encode(), p.read_bytes(), p)

    def test_each_refusal_has_its_own_sentence_and_shows_how(self):
        for kind, mode, code, sentence in (
                ("closed", None, "cmux-closed", "cmux does not let Garrick open tabs yet."),
                ("closed", 0o600, "cmux-closed", "cmux does not let Garrick open tabs yet."),
                ("unset", 0o600, "cmux-closed", "cmux does not let Garrick open tabs yet."),
                ("wrong", 0o600, "cmux-password", "cmux did not accept the password Garrick has for it."),
                ("wrong", 0o644, "cmux-password-file", "Other people on this Mac can read the file with cmux's password, so Garrick did not use it.")):
            with self.subTest(kind=kind, mode=mode):
                if mode:
                    self.password(mode)
                out = self.reply(kind)
                self.assertFalse(out["ok"])
                self.assertEqual(sentence, (out.get("plain") or {}).get("say", "This did not finish."))
                self.assertEqual((code, "Show me how", sentence), tuple(out["plain"][k] for k in ("code", "next", "band")))
                self.nowhere(json.dumps(out))

    def test_another_failure_keeps_the_fallback(self):
        out = self.reply("gone")
        self.assertFalse(out["ok"])
        self.assertNotIn("cmux-", json.dumps(out.get("plain") or {}))

    def test_reach_says_one_word_sends_one_ping_and_writes_nothing(self):
        for kind, mode, want in (("closed", None, "closed"), ("ok", None, "ok"), ("gone", None, "unknown"), ("wrong", 0o600, "password"), ("wrong", 0o640, "password-file")):
            with self.subTest(kind=kind, mode=mode):
                if mode:
                    self.password(mode)
                self.kind.write_text(kind)
                self.log.unlink(missing_ok=True)
                before = sorted(str(p) for p in self.tmp.rglob("*"))
                code, out, err = self.run_desk("reach", "--json")
                self.assertEqual((0, {"reach": want}, ""), (code, json.loads(out), err))
                made = [p for p in sorted(str(p) for p in self.tmp.rglob("*")) if p not in before]
                self.assertEqual([] if want == "password-file" else [str(self.log)], made)
                if want != "password-file":                       # a file others can read is not used, so cmux is not asked at all
                    self.assertEqual("ping\n", self.log.read_text())
                self.nowhere(out, err)
        with patch.dict(os.environ, {"GARRICK_CMUX": str(self.tmp / "no-cmux")}):
            self.assertEqual({"reach": "unknown"}, json.loads(self.run_desk("reach", "--json")[1]))

    def test_the_password_is_taken_out_of_whatever_cmux_prints(self):
        self.password()
        self.kind.write_text("wrong")
        with self.assertRaises(cx.CmuxError) as e:
            cx.cmux("workspace", "list")
        self.assertIn("[password]", str(e.exception))
        self.nowhere(e.exception)

    def test_a_name_that_reads_like_a_refusal_is_none(self):
        """The desk's sentence may quote a folder or a thread, and cmux may say back a name it was sent: neither is cmux refusing."""
        for name in ("Wrong password emails", "Access denied page"):
            note = self.pricing.parent / name / (name + ".md")
            write(note, "---\nstatus: active\n---\n# %s\n" % name)
            self.kind.write_text("ok")
            with self.subTest(name=name), self.assertRaises(pa.Refused) as e:
                pa.run_desk(self.ws, "open", "Zebra crossing")
            self.assertIn(name, str(e.exception))
            self.assertIsNone(getattr(e.exception, "reply", None), name)
            self.kind.write_text("named")
            for sent in (name, str(note.parent)):
                with self.subTest(sent=sent), self.assertRaises(cx.CmuxError) as c:
                    cx.cmux("rename-tab", "--title", sent)
                self.assertEqual(("not_found", None), (c.exception.code, c.exception.refused))

    def test_a_password_that_is_part_of_cmuxs_words_is_not_given_away(self):
        """One letter, or a plain word of cmux's own: taking it out of the sentence would spell it, so the sentence leaves cmux's words out. The refusal is still known."""
        for word in ("a", "cmux", "access", "Password"):
            self.password(word=word)
            for kind, code in (("closed", "cmux-closed"), ("wrong", "cmux-password"), ("gone", None)):
                with self.subTest(word=word, kind=kind):
                    self.kind.write_text(kind)
                    with self.assertRaises(cx.CmuxError) as e:
                        cx.cmux("workspace", "list")
                    if word != "Password" or kind == "wrong":
                        self.assertEqual("cmux workspace failed: its words are left out here", str(e.exception))
                    self.assertNotIn("[password]", str(e.exception))
                    out = self.reply(kind)
                    self.assertEqual(code, out.get("failure"), out)
                    self.assertNotIn("[password]", json.dumps(out))

    def test_an_older_extra_or_an_older_page_action_falls_back_to_the_sentence(self):
        self.kind.write_text("closed")
        # an older page_action.py reads the last line only: it is the sentence, as it was
        code, out, err = self.run_desk("open", str(self.pricing))
        self.assertEqual(2, code)
        self.assertEqual("desk-refusal: closed", err.strip().splitlines()[-2])
        self.assertTrue(err.strip().splitlines()[-1].startswith("desk: cmux "), err)
        # an older extra says no word, whatever its sentence holds
        old = self.tmp / "older" / "cmux"
        write(old / "cmuxlib.py", "def installed():\n    return True\n")
        write(old / "desk.py", "import sys\nprint('desk: cmux workspace failed: Error: ERROR: Access denied', file=sys.stderr)\nsys.exit(2)\n")
        with patch.object(pa, "CMUX_EXTRA", old), self.assertRaises(pa.Refused) as e:
            pa.run_desk(self.ws, "open", "Pricing")
        self.assertEqual("cmux workspace failed: Error: ERROR: Access denied", str(e.exception))
        self.assertIsNone(getattr(e.exception, "reply", None))

    def test_the_app_says_the_same_sentences_and_opens_the_steps(self):
        app = REPO / "extras" / "status" / "app"
        notice = (app / "AppNotice.swift").read_text(encoding="utf-8")
        rows = {r[0]: r for r in pa.FAILURES if r[0].startswith("cmux-")}
        self.assertEqual({"cmux-closed", "cmux-password", "cmux-password-file"}, set(rows))
        for code, row in rows.items():
            self.assertIn('"%s": "%s"' % (code, row[1]), notice)
        self.assertIn('let cmuxSteps = "guide-extras-cmux--the-socket-password"', notice)
        self.assertIn("\n## The socket password\n", (REPO / "docs" / "extras" / "cmux.md").read_text(encoding="utf-8"))


class HandOverTest(CmuxCase):
    """#740: a prompt for an idle tab is one paste and one submit key, into a fake cmux that records what it got."""

    PROMPT = "Explain this string:\n\n    print(\"a\\nb\")\n\nThe word is \u00e9t\u00e9, and \u65e5\u672c\u8a9e too.\tDone."

    def setUp(self):
        super().setUp()
        patcher = desk_time()
        patcher.start()
        self.addCleanup(patcher.stop)
        self.s = self.session("a", self.pricing, claude_rows())

    def open(self, prompt=None):
        return self.run_desk("open", "pricing", "--prompt", self.PROMPT if prompt is None else prompt)

    def test_a_multiline_prompt_with_unicode_and_a_backslash_n_is_one_paste_and_one_submit(self):
        self.state({"sessions": [self.s]})
        code, out, err = self.open()
        self.assertEqual((code, err), (0, ""))
        self.assertEqual([self.PROMPT], self.pasted())
        self.assertIn("\\n", self.pasted()[0])                          # the literal backslash and n came through
        asked = [json.loads(c["argv"][2]) for c in self.calls() if c["argv"][:2] == ["rpc", "terminal.paste"]]
        self.assertEqual(1, len(asked))                                 # one call pastes and submits
        self.assertEqual(("return", "a-surface", "ws-work"), (asked[0]["submit_key"], asked[0]["surface_id"], asked[0]["workspace_id"]))
        self.assertNotIn("send-key", self.verbs())                      # no separate Enter
        self.assertNotIn("send", self.verbs())                          # the key path never carries the text
        self.assertLess([c["argv"][1] for c in self.calls() if c["argv"][0] == "rpc"].index("surface.input_state"),
                        [c["argv"][1] for c in self.calls() if c["argv"][0] == "rpc"].index("terminal.paste"))
        self.assertNotIn("new-surface", self.verbs())

    def test_the_terminal_receipt_says_submitted_and_a_matching_user_record_says_accepted(self):
        self.state({"sessions": [self.s]})
        code, out, _ = self.open()
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith("submitted to "), out)
        self.assertIn("does not show it yet", out)
        self.assertNotIn("accepted", out)
        for word in ("done", "finished", "complete"):
            self.assertNotIn(word, out.lower())
        self.log.unlink()
        self.state({"sessions": [self.s], "takes_it": self.s["transcript_path"]})
        code, out, _ = self.open()
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith("accepted by "), out)
        for word in ("done", "finished", "complete"):
            self.assertNotIn(word, out.lower())

    def test_a_user_record_with_other_text_is_not_acceptance(self):
        self.state({"sessions": [self.s], "takes_it": self.s["transcript_path"], "records_as": "something else"})
        code, out, _ = self.open()
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith("submitted to "), out)
        self.assertNotIn("accepted", out)
        # A record the assistant wrote about itself, and one from before the paste, are not the prompt either.
        before = cx.transcript_size(self.s["transcript_path"])
        self.append(self.s["transcript_path"], [{"type": "user", "isMeta": True, "message": {"content": self.PROMPT}}])
        self.assertEqual([], cx.user_texts(self.s["transcript_path"], before))
        self.assertEqual("open Pricing", cx.user_texts(self.s["transcript_path"])[0])

    def test_a_codex_record_is_read_as_the_record_of_a_prompt(self):
        p = self.transcript("x.jsonl", [{"type": "session_meta", "payload": {}}])
        self.append(p, [{"type": "response_item", "payload": {"type": "message", "role": "user",
                                                              "content": [{"type": "input_text", "text": "one"}]}},
                        {"type": "event_msg", "payload": {"type": "user_message", "message": "two"}},
                        {"type": "response_item", "payload": {"type": "message", "role": "assistant",
                                                              "content": [{"type": "output_text", "text": "no"}]}}])
        self.assertEqual(["one", "two"], cx.user_texts(p))

    def test_busy_unknown_question_and_draft_tabs_get_no_input(self):
        cases = {                      # name: (transcript rows, the assistant's own status, what desk says)
            "busy": (claude_rows(done=False), "busy", "sent nothing"),
            "question": (claude_rows(), "waiting for permission", "waiting on a question; nothing was sent"),
            "draft": (claude_rows(), "draft", "text typed in its prompt box; nothing was sent"),
            "unreadable record": (claude_rows(), "surprise", "cannot tell whether it is ready; nothing was sent"),
            "unknown transcript": ([{"type": "unknown"}], "idle", None),
        }
        for n, (name, (rows, status, said)) in enumerate(cases.items()):
            with self.subTest(name):
                if self.log.is_file():
                    self.log.unlink()
                self.state({"sessions": [self.session("t%d" % n, self.pricing, rows, status=status)]})
                code, _, err = self.open()
                if said is None:
                    # a tab desk cannot read is passed over, as it always was: a new tab starts, the old one gets nothing
                    self.assertEqual(code, 0, err)
                    self.assertTrue({"new-surface", "new-workspace"} & set(self.verbs()))
                else:
                    self.assertEqual(code, 2, err)
                    self.assertIn(said, err)
                self.assertEqual([], self.pasted())
                self.assertNotIn("send-key", self.verbs())
                self.assertNotIn("send", self.verbs())

    def test_the_state_is_read_again_just_before_the_paste(self):
        # The roster says idle; by the time desk pastes, the tab has taken a turn.
        self.state({"sessions": [self.s]})
        real = cx.input_state

        def turned(s):
            self.append(self.s["transcript_path"], [{"type": "user", "message": {"content": "typed by hand"}}])
            return real(s)

        with patch.object(cx, "input_state", side_effect=turned):
            code, _, err = self.open()
        self.assertEqual(code, 2)
        self.assertIn("mid-turn", err)
        self.assertEqual([], self.pasted())

    def test_a_record_that_cannot_be_read_or_names_another_session_is_unknown(self):
        self.state({"sessions": [self.s]})
        (self.claude_sessions / ("%d.json" % self.s["pid"])).unlink()
        code, _, err = self.open()
        self.assertEqual(code, 2)
        self.assertIn("cannot tell whether it is ready", err)
        self.assertEqual([], self.pasted())
        self.session("someone-else", self.pricing, claude_rows())      # the record now names another session
        code, _, err = self.open()
        self.assertEqual(code, 2)
        self.assertEqual([], self.pasted())

    def test_a_prompt_over_4_kib_is_refused_in_a_sentence_and_not_retried(self):
        self.state({"sessions": [self.s]})
        code, _, err = self.open("word " * 900)
        self.assertEqual(code, 2)
        self.assertIn("too long", err)
        self.assertIn("4 KiB", err)
        self.assertIn("nothing was sent", err)
        self.assertEqual([], self.pasted())
        self.assertNotIn("send-key", self.verbs())
        self.assertEqual([], [c for c in self.calls() if c["argv"][0] in ("send", "send-key")
                              or c["argv"][1:2] == ["terminal.paste"]])

    def test_the_size_is_the_worst_case_of_the_request_as_cmuxlib_sends_it(self):
        tab = {"surface": "a-surface", "workspace": "ws-work"}
        method, params, size = cx.paste_request(tab, "x")
        body = json.dumps({"method": method, "params": params}, ensure_ascii=False, separators=(",", ":"))
        # Worked out here by hand, not by cmuxlib's own function: one byte for ASCII, two for a slash, six for each
        # UTF-16 unit of anything else, twelve outside the BMP.
        by_hand = len(body) + body.count("/") + sum(5 for c in body if 127 < ord(c) < 0x10000) \
            + sum(11 for c in body if ord(c) >= 0x10000)
        self.assertEqual(by_hand + cx.ENVELOPE, size)
        self.assertEqual(2 + 6 + 12, cx.worst_case_bytes("/\u00e9\U0001F600"))
        # Just under and just over, for each kind of character: the first is taken, the next is refused.
        self.state({"sessions": [self.s]})
        for char, each in (("x", 1), ("/", 2), ("\u00e9", 6), ("\U0001F600", 12)):
            room = cx.REQUEST_LIMIT - cx.paste_request(tab, "")[2]
            fits = room // each
            with self.subTest(char=ascii(char)):
                self.assertLessEqual(cx.paste_request(tab, char * fits)[2], cx.REQUEST_LIMIT)
                self.assertGreater(cx.paste_request(tab, char * (fits + 1))[2], cx.REQUEST_LIMIT)
                if self.log.is_file():
                    self.log.unlink()
                self.assertEqual(self.open(char * fits)[0], 0)
                self.log.unlink()
                code, _, err = self.open(char * (fits + 1))
                self.assertEqual((code, "too long" in err), (2, True))
        self.assertEqual(cx.REQUEST_LIMIT, cx.paste_request(tab, "x" * (cx.REQUEST_LIMIT - cx.paste_request(tab, "")[2]))[2])

    def test_tab_and_newline_are_counted_at_their_longest_form(self):
        # An encoder may write a tab or a newline as six bytes, \\u0009 or \\u000a, where json.dumps writes two. Every
        # control character counts six; a quote and a backslash count two; a backslash then n in the text is no newline.
        self.assertEqual(6, cx.worst_case_bytes("\\n"))
        self.assertEqual(6, cx.worst_case_bytes("\\t"))
        self.assertEqual(6, cx.worst_case_bytes("\\u000a"))
        self.assertEqual(2 + 1, cx.worst_case_bytes("\\\\n"))              # an escaped backslash, then the letter n
        self.assertEqual(2, cx.worst_case_bytes('\\"'))
        self.assertEqual(6, cx.worst_case_bytes("\x7f"))
        tab = {"surface": "a-surface", "workspace": "ws-work"}
        room = cx.REQUEST_LIMIT - cx.paste_request(tab, "x")[2]
        self.state({"sessions": [self.s]})
        for char, name in (("\n", "newline"), ("\t", "tab")):
            fits = room // 6
            with self.subTest(name):
                self.assertLessEqual(cx.paste_request(tab, "x" + char * fits)[2], cx.REQUEST_LIMIT)
                self.assertGreater(cx.paste_request(tab, "x" + char * (fits + 1))[2], cx.REQUEST_LIMIT)
                if self.log.is_file():
                    self.log.unlink()
                self.assertEqual(self.open("x" + char * fits)[0], 0)
                self.log.unlink()
                code, _, err = self.open("x" + char * (fits + 1))
                self.assertEqual((code, "too long" in err), (2, True))
                self.assertEqual([], self.pasted())

    def test_a_prompt_of_slashes_is_counted_as_cmux_may_escape_it(self):
        # cmux may write each slash as a backslash and a slash: two bytes. A prompt that fits only if slashes are
        # one byte is refused (X3). Text with no slash is measured as before.
        tab = {"surface": "a-surface", "workspace": "ws-work"}
        edge = cx.REQUEST_LIMIT - cx.paste_request(tab, "")[2]
        self.assertGreater(cx.paste_request(tab, "/" * edge)[2], cx.REQUEST_LIMIT)
        self.assertEqual(cx.paste_request(tab, "x" * edge)[2] + edge, cx.paste_request(tab, "/" * edge)[2])
        self.state({"sessions": [self.s]})
        code, _, err = self.open("/" * (edge - 1))
        self.assertEqual(code, 2)
        self.assertIn("too long", err)
        self.assertEqual([], self.pasted())
        self.assertEqual(self.open("/" * (edge // 2 - 8))[0], 0)       # about half as many slashes fit

    def test_text_that_is_not_utf8_is_refused_with_nothing_sent(self):
        self.state({"sessions": [self.s]})
        for text in ("fine \udcff here", "\ud800"):
            with self.subTest(text=ascii(text)):
                code, _, err = self.open(text)
                self.assertEqual(code, 2)
                self.assertIn("control character", err)
                self.assertNotIn("Traceback", err)
        self.assertEqual([], self.pasted())

    def desk_process(self, *args):
        """desk as a program of its own, with arguments as raw bytes, so Python's own reading of the command line
        is in the test (a byte that is not UTF-8 arrives as a lone surrogate there, never in a test's own string)."""
        argv = [os.fsencode(sys.executable), os.fsencode(str(EXTRA / "desk.py")), b"--workspace", os.fsencode(str(self.ws))]
        done = subprocess.run(argv + [a if isinstance(a, bytes) else a.encode() for a in args], capture_output=True,
                              timeout=60, stdin=subprocess.DEVNULL)
        return done.returncode, done.stdout.decode("utf-8", "replace"), done.stderr.decode("utf-8", "replace")

    def test_a_byte_that_is_not_utf8_is_refused_on_every_path_that_takes_a_prompt(self):
        bad = b"fine \xff here"
        sent = ("new-surface", "new-workspace", "send", "send-key")
        for label, tabs, flags in (("an idle tab", [self.s], ()), ("an idle tab, a dry run", [self.s], ("--dry-run",)),
                                   ("an idle tab, --new", [self.s], ("--new",)),
                                   ("an idle tab, --new, a dry run", [self.s], ("--new", "--dry-run")),
                                   ("no tab", [], ()), ("no tab, a dry run", [], ("--dry-run",))):
            with self.subTest(label):
                self.state({"sessions": tabs})
                if self.log.is_file():
                    self.log.unlink()
                code, out, err = self.desk_process("open", "pricing", "--prompt", bad, *flags)
                self.assertEqual(2, code, (out, err))
                self.assertNotIn("Traceback", err)
                self.assertIn("nothing was sent", err)
                self.assertEqual("", out)
                self.assertEqual([], [c for c in self.calls() if c["argv"][0] in sent or c["argv"][1:2] == ["terminal.paste"]])

    def test_a_byte_that_is_not_utf8_in_the_title_is_refused_before_a_tab_starts(self):
        for label, flags in (("a dry run", ("--dry-run",)), ("a real open", ())):
            with self.subTest(label):
                self.state({"sessions": []})
                if self.log.is_file():
                    self.log.unlink()
                code, out, err = self.desk_process("open", "pricing", "--prompt", "hello", "--title", b"t\xff", *flags)
                self.assertEqual(2, code, (out, err))
                self.assertNotIn("Traceback", err)
                self.assertIn("tab name", err)
                self.assertIn("nothing was sent", err)
                self.assertEqual("", out)
                self.assertEqual([], [c for c in self.calls() if c["argv"][0] in ("new-surface", "new-workspace", "send", "send-key")])

    def test_a_good_prompt_still_starts_a_tab_as_a_program(self):
        self.state({"sessions": []})
        code, out, err = self.desk_process("open", "pricing", "--prompt", "hello")
        self.assertEqual((0, ""), (code, err), out)
        self.assertIn("new-workspace", self.verbs())

    def test_a_control_character_or_an_empty_prompt_is_refused(self):
        self.state({"sessions": [self.s]})
        for text in ("stop\x1b[201~rm -rf", "a\x00b", "a\rb", "  \n "):
            with self.subTest(text=text):
                code, _, err = self.open(text)
                self.assertEqual(code, 2)
                self.assertIn("nothing was sent", err)
        self.assertEqual([], self.pasted())

    def test_windows_line_ends_are_read_as_newlines(self):
        self.state({"sessions": [self.s]})
        self.assertEqual(self.open("one\r\ntwo")[0], 0)
        self.assertEqual(["one\ntwo"], self.pasted())

    def test_a_refusal_before_the_paste_says_nothing_was_sent(self):
        self.state({"sessions": [self.s], "paste_error": "Error: method_not_found: no such method"})
        code, _, err = self.open()
        self.assertEqual(code, 2)
        self.assertIn("nothing was sent", err)
        self.assertEqual(1, len(self.pasted()))
        self.assertNotIn("send-key", self.verbs())

    def test_a_lost_connection_after_a_possible_paste_is_not_confirmed_and_not_sent_again(self):
        self.state({"sessions": [self.s], "paste_error": "Error: socket closed"})
        code, _, err = self.open()
        self.assertEqual(code, 2)
        self.assertIn("did not confirm", err)
        self.assertIn("did not send it again", err)
        self.assertEqual(1, len(self.pasted()))                       # one try: the same call is never made twice
        self.assertNotIn("send-key", self.verbs())
        self.assertNotIn("new-surface", self.verbs())

    def test_a_timeout_is_not_confirmed_either(self):
        self.state({"sessions": [self.s]})
        with patch.object(cx, "paste", side_effect=cx.CmuxError("cmux rpc took longer than 30s")):
            code, _, err = self.open()
        self.assertEqual(code, 2)
        self.assertIn("did not confirm", err)

    def test_a_paste_whose_submit_key_was_not_sent_is_in_the_tab_and_not_sent_again(self):
        self.state({"sessions": [self.s], "submit_error": "no submit key for this terminal"})
        code, out, err = self.open()
        self.assertEqual(code, 2)
        self.assertIn("is in ", err)
        self.assertIn("was not submitted", err)
        self.assertIn("did not send it again", err)
        self.assertNotIn("submitted to", out)
        self.assertEqual(1, len(self.pasted()))
        self.assertNotIn("send-key", self.verbs())

    def test_cmuxs_live_view_of_the_prompt_refuses_a_draft_a_dialog_a_turn_and_a_silence(self):
        base = {"state": "empty", "draft_length": 0, "agent": "claude", "lifecycle": "idle", "waiting_on_human": False,
                "blocks_typing": False, "terminal": "ready"}
        cases = {
            "draft": (dict(base, state="draft", draft_length=7), "text typed in its prompt box"),
            "dialog": (dict(base, state="dialog", blocks_typing=True), "waiting on a question"),
            "needs input": (dict(base, lifecycle="needsInput", waiting_on_human=True), "waiting on a question"),
            "running": (dict(base, lifecycle="running"), "mid-turn"),
            "blocks typing": (dict(base, blocks_typing=True), "cannot be read"),
            "unknown": (dict(base, state="unknown", lifecycle="unknown"), "cannot be read"),
            "a shape it does not know": ({"state": "weird"}, "cannot be read"),
        }
        for name, (data, said) in cases.items():
            with self.subTest(name):
                if self.log.is_file():
                    self.log.unlink()
                self.state({"sessions": [self.s], "input": data})
                code, _, err = self.open()
                self.assertEqual(code, 2, err)
                self.assertIn(said, err)
                self.assertIn("nothing was sent", err)
                self.assertEqual([], self.pasted())
        self.log.unlink()
        self.state({"sessions": [self.s], "input_error": "Error: method_not_found: no such method"})
        code, _, err = self.open()                           # cmux cannot answer: closed, unlike cmux's own CLI
        self.assertEqual(code, 2)
        self.assertIn("nothing was sent", err)
        self.assertEqual([], self.pasted())

    def test_the_sessions_folder_has_no_switch_for_tests_in_shipped_code(self):
        self.assertNotIn("GARRICK_CLAUDE_SESSIONS", (EXTRA / "cmuxlib.py").read_text(encoding="utf-8"))
        self.assertEqual(Path.home() / ".claude" / "sessions", Path(os.path.expanduser("~")) / ".claude" / "sessions")

    def test_nothing_here_runs_the_installed_cmux(self):
        self.state({"sessions": [self.s]})
        self.assertEqual(self.open()[0], 0)
        self.assertEqual(os.environ["GARRICK_CMUX"], str(self.tmp / "bin" / "cmux"))
        self.assertEqual(cx.binary(), str(self.tmp / "bin" / "cmux"))

    def test_a_wrap_and_a_close_still_use_send(self):
        # K1 is the open path only: a wrap's text is one fixed line with no escapes in it.
        with patch.object(cx, "cmux") as call:
            desk.send("a-surface", "/threads wrap it.")
        self.assertEqual([("send", "--surface", "a-surface", "--", "/threads wrap it."), ("send-key", "--surface", "a-surface", "enter")],
                         [c.args for c in call.call_args_list])


if __name__ == "__main__":
    unittest.main()
