"""The optional scheduled-jobs extra, extras/jobs/, against fake assistants.

    python3 -m unittest discover -s tests

No assistant is ever called: a fake `claude` and a fake `codex` on PATH record
what they were asked and answer like the real ones. Invented names only.
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
import plistlib
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True

from fixtures import build_workspace, thread_note, write  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
JOBS = REPO / "extras" / "jobs"
sys.path.insert(0, str(JOBS))


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


agent = _load("agent", JOBS / "agent.py")
job = _load("garrick_job", JOBS / "job.py")
whats_open = _load("garrick_whats_open", JOBS / "whats_open.py")
nightly = _load("garrick_nightly", JOBS / "nightly.py")

# How the status page reads a run from a job's log: a run's last line, or a skip.
LOGLINE = re.compile(r"^===== (\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)  (\S+)  (?:exit (-?\d+)  \((\d+)s\)|skipped)", re.M)

SAMPLE = {
    "type": "result", "subtype": "success", "is_error": False, "num_turns": 3,
    "result": "Filed two mails.\nSWEEP_COMPLETE", "total_cost_usd": 0.42,
    "permission_denials": [{"tool_name": "Bash", "tool_input": {"command": "python3 -c 'print(1)'"}}],
}

FAKE_CLAUDE = r'''
import json, os, sys
args = sys.argv[1:]
with open(os.environ["FAKE_LOG"], "a") as f:
    f.write(json.dumps(args) + "\n")
if args[:2] == ["auth", "status"]:
    print(json.dumps({"loggedIn": os.environ.get("FAKE_LOGGED_IN", "1") == "1"}))
elif args[:2] == ["mcp", "list"]:
    print("Checking MCP server health...\n\nclaude.ai Gmail: https://example.invalid/mcp - Connected")
else:
    import time
    time.sleep(float(os.environ.get("FAKE_SLEEP", "0")))
    result = os.environ.get("FAKE_RESULT", "# Brief\n- Pricing: send the draft\nEND OF BRIEF")
    print("a warning line before the JSON")
    print(json.dumps({"type": "result", "subtype": os.environ.get("FAKE_SUBTYPE", "success"), "is_error": False,
                      "num_turns": 2, "result": result, "total_cost_usd": 0.25,
                      "modelUsage": {"sonnet-test": {}}, "permission_denials": [{"tool_name": "Bash"}]}))
'''

FAKE_CODEX = r'''
import json, os, sys
args = sys.argv[1:]
with open(os.environ["FAKE_LOG"], "a") as f:
    f.write(json.dumps(args) + "\n")
if args[:2] == ["login", "status"]:
    print("Logged in using ChatGPT")
elif "-o" in args:
    open(args[args.index("-o") + 1], "w").write("Codex answer\nSWEEP_COMPLETE\n")
    print("the whole run, prompt included")
'''


class FakeAssistants(unittest.TestCase):
    """A temporary jobs folder and fake assistants first on PATH."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        for name, body in (("claude", FAKE_CLAUDE), ("codex", FAKE_CODEX)):
            exe = self.bin / name
            exe.write_text("#!%s\n%s" % (sys.executable, body), encoding="utf-8")
            exe.chmod(0o755)
        self.log = self.tmp / "calls.jsonl"
        self.jobs = self.tmp / "jobs"
        env = {"PATH": "%s%s%s" % (self.bin, os.pathsep, os.environ.get("PATH", "")),
               "FAKE_LOG": str(self.log), "GARRICK_JOBS_DIR": str(self.jobs), "GARRICK_HARNESS": "claude",
               "GARRICK_LOGIN_RETRY_AFTER": "0"}
        self.env = mock.patch.dict(os.environ, env)
        self.env.start()
        # The extra reports to stdout and stderr; keep the suite's output to its own.
        self.quiet = [mock.patch("sys.stdout", new_callable=io.StringIO),
                      mock.patch("sys.stderr", new_callable=io.StringIO)]
        for q in self.quiet:
            q.start()
        for key in ("GARRICK_CAP_CALLS_DAY", "GARRICK_CAP_CALLS_HOUR", "GARRICK_CAP_COST_DAY", "GARRICK_JOB",
                    "GARRICK_CAP_ASK_DAY", "GARRICK_CAP_ASK_HOUR", "GARRICK_CAP_ASK_COST_DAY",
                    "GARRICK_ITEMS_FILE", "GARRICK_STEPS_FILE", "FAKE_RESULT", "FAKE_LOGGED_IN", "FAKE_SLEEP", "FAKE_SUBTYPE",
                    "GARRICK_NOTIFY", "GARRICK_NOTIFY_CMD", "GARRICK_QUIET_EXITS", "GARRICK_ALERT_REPEAT",
                    "GARRICK_IDLE_DAYS", "GARRICK_ENV_FILE", "GARRICK_JOB_TIMEOUT", "GARRICK_WORKSPACE"):
            os.environ.pop(key, None)

    def tearDown(self):
        for q in self.quiet:
            q.stop()
        self.env.stop()
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def calls(self):
        if not self.log.exists():
            return []
        return [json.loads(l) for l in self.log.read_text().splitlines()]

    def ledger(self):
        path = self.jobs / "ledger.jsonl"
        return [json.loads(l) for l in path.read_text().splitlines()] if path.exists() else []


class ParseTest(unittest.TestCase):
    def test_result_and_numbers_from_the_json(self):
        out = agent.parse_claude_output("a warning\n" + json.dumps(SAMPLE) + "\n")
        self.assertEqual("Filed two mails.\nSWEEP_COMPLETE", out["text"])
        self.assertEqual((3, 0.42, ["Bash", "Bash(python3)"], "success"), (out["turns"], out["cost_usd"], out["denied"], out["subtype"]))
        self.assertTrue(out["parsed"])

    def refused(self, *commands):
        return agent.parse_claude_output(json.dumps(dict(SAMPLE, permission_denials=[{"tool_name": "Bash", "tool_input": {"command": c}} for c in commands])))["denied"]

    def test_a_refused_shell_command_is_kept_by_its_first_program_and_never_by_an_argument(self):
        """#635: `cd x && grep y | head` is `grep`, after the `cd`, a `timeout N` and an `env` with its assignments are left out."""
        self.assertEqual(["Bash", "Bash(grep)"], self.refused("cd wiki && grep -n secret-file.txt notes | head"))
        self.assertEqual(["Bash", "Bash(bash)"], self.refused("timeout 100 bash -c 'until grep -q done secret-file.txt; do sleep 5; done'"))
        self.assertEqual(["Bash", "Bash(python3)"], self.refused("env TOKEN=abc123 python3 tool.py --wiki Meetings | tail -15"))
        self.assertEqual(["Bash", "Bash(ps)"], self.refused("ps -o pid,etime,command -p 4242"))
        self.assertEqual(["Bash", "Bash(grep)", "Bash(ls)"], self.refused("cd a && grep x f", "/bin/ls -l"))
        for command in ("cd wiki && grep -n secret-file.txt notes | head", "env TOKEN=abc123 python3 tool.py", "cd 'my folder' && ls secret-file.txt"):
            line = agent.ledger_entry(1000.0, "answers", "sonnet", agent.parse_claude_output(json.dumps(dict(
                SAMPLE, permission_denials=[{"tool_name": "Bash", "tool_input": {"command": command}}]))), 1.0, 0)
            for text in ("secret-file.txt", "abc123", "wiki", "my folder", "notes"):
                self.assertNotIn(text, json.dumps(line))                   # no argument reaches the ledger

    def test_env_options_and_a_word_that_is_not_a_known_program_never_reach_the_ledger_s6(self):
        self.assertEqual(["Bash", "Bash(curl)"], self.refused("env -u SECRETVAR curl http://x.example"))
        self.assertEqual(["Bash", "Bash(curl)"], self.refused("env -C /x/secret curl http://x.example"))
        self.assertEqual(["Bash", "Bash(curl)"], self.refused("env --unset=SECRETVAR -i curl x"))
        self.assertEqual(["Bash"], self.refused("sk-live-123 --x"))
        self.assertEqual(["Bash"], self.refused("./Zones/Work/Acme/acme-renewal.sh"))

    def test_a_command_that_cannot_be_read_is_recorded_as_bash_alone(self):
        for command in ("grep 'unclosed", "$(cat secret-file.txt)", "cd secret-folder", "&& ls", "", None, 5, "x" * 30000):
            self.assertEqual(["Bash"], self.refused(command), repr(command)[:40])
        out = agent.parse_claude_output(json.dumps(dict(SAMPLE, permission_denials=[{"tool_name": "Write"}, {"tool_name": "Bash"}])))
        self.assertEqual(["Bash", "Write"], out["denied"])                 # a refusal with no command in it, as before

    def test_not_json_passes_through_with_unknown_numbers(self):
        out = agent.parse_claude_output("Not logged in. Please run /login\n")
        self.assertEqual("Not logged in. Please run /login\n", out["text"])
        self.assertIsNone(out["turns"])
        self.assertIsNone(out["cost_usd"])
        self.assertFalse(out["parsed"])


class LedgerTest(unittest.TestCase):
    def entry(self, ago, cost=0.1, refused=""):
        e = {"ts": self.now - ago, "job": "sweep", "cost_usd": cost}
        if refused:
            e["refused"] = refused
        return e

    def setUp(self):
        self.now = 1_800_000_000.0
        self.limits = {"calls_day": 5, "calls_hour": 2, "cost_day": 1.0}

    def test_read_skips_bad_lines_and_old_entries(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "ledger.jsonl"
            path.write_text("\n".join([json.dumps(self.entry(60)), "{half a line", "[1, 2]",
                                       json.dumps(self.entry(90000)), json.dumps({"ts": "soon"})]) + "\n")
            self.assertEqual(1, len(agent.read_ledger(path, self.now)))
            self.assertEqual([], agent.read_ledger(Path(d) / "missing.jsonl", self.now))

    def test_the_ledger_keeps_sixty_days(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "ledger.jsonl"
            now = time.time()
            old = [{"ts": now - days * 86400, "job": "sweep"} for days in (90, 61.5)]
            recent = [{"ts": now - days * 86400, "job": "sweep"} for days in (30, 0.1)]
            path.write_text("".join(json.dumps(e) + "\n" for e in old + recent) + "{half a line\n")
            agent.append_ledger(path, {"ts": now, "job": "sweep"})
            self.assertEqual([e["ts"] for e in recent] + [now],
                             [json.loads(line)["ts"] for line in path.read_text().splitlines()])
            self.assertEqual(["ledger.jsonl"], [p.name for p in Path(d).iterdir()])

    def test_the_ledger_is_rewritten_once_a_day_at_most(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "ledger.jsonl"
            now = time.time()
            path.write_text(json.dumps({"ts": now - 60.5 * 86400, "job": "sweep"}) + "\n")
            agent.append_ledger(path, {"ts": now, "job": "sweep"})
            self.assertEqual(2, len(path.read_text().splitlines()))   # half a day past: left for now

    def test_under_every_cap(self):
        self.assertIsNone(agent.cap_reason([self.entry(7200), self.entry(30)], self.now, self.limits))

    def test_hour_cap(self):
        reason = agent.cap_reason([self.entry(60), self.entry(120)], self.now, self.limits)
        self.assertIn("last hour", reason)

    def test_day_cap(self):
        entries = [self.entry(4000 * i, cost=0) for i in range(1, 6)]
        self.assertIn("last 24 hours", agent.cap_reason(entries, self.now, self.limits))

    def test_cost_cap(self):
        entries = [self.entry(5000, cost=0.6), self.entry(9000, cost=0.5)]
        self.assertIn("$1.10", agent.cap_reason(entries, self.now, self.limits))

    def test_refusals_do_not_count(self):
        entries = [self.entry(60, cost=0, refused="cap"), self.entry(90, cost=0, refused="cap")]
        self.assertIsNone(agent.cap_reason(entries, self.now, self.limits))

    def test_zero_removes_a_cap(self):
        entries = [self.entry(60), self.entry(120), self.entry(180)]
        self.assertIsNone(agent.cap_reason(entries, self.now, {"calls_day": 0, "calls_hour": 0, "cost_day": 0}))

    # Two budgets in one ledger (#282): the ask box's lines, job `ask`, count
    # against Ask's caps only, and every other line against the jobs' only.

    def asked(self, ago, cost=0.0):
        return dict(self.entry(ago, cost), job=agent.ASK)

    def test_sixty_ask_requests_leave_a_job_its_calls(self):
        entries = [self.asked(30 + i) for i in range(60)]
        jobs = agent.caps("jobs", env={})
        self.assertIsNone(agent.cap_reason(entries, self.now, jobs))
        self.assertIsNone(agent.cap_reached(entries, self.now, jobs, "jobs"))
        reached = agent.cap_reached(entries, self.now, agent.caps(agent.ASK, env={}), agent.ASK)
        self.assertEqual(("calls_hour", 60, 60, agent.ASK), (reached["cap"], reached["limit"], reached["used"], reached["budget"]))

    def test_the_jobs_caps_reached_leave_ask_its_requests(self):
        entries = [self.entry(30 + i, cost=0.1) for i in range(48)]
        self.assertIn("48 calls in the last 24 hours", agent.cap_reason(entries, self.now, agent.caps("jobs", env={})))
        self.assertIsNone(agent.cap_reason(entries, self.now, agent.caps(agent.ASK, env={}), agent.ASK))

    def test_the_budget_of_a_job(self):
        self.assertEqual(("ask", "jobs", "jobs", "jobs"),
                         tuple(agent.budget_of(j) for j in ("ask", "sweep", "manual", None)))

    def test_each_budget_reads_its_own_variables(self):
        self.assertEqual({"calls_day": 300, "calls_hour": 60, "cost_day": 20.0}, agent.caps(agent.ASK, env={}))
        self.assertEqual(agent.DEFAULT_CAPS, agent.caps("jobs", env={}))
        env = {"GARRICK_CAP_ASK_HOUR": "5", "GARRICK_CAP_ASK_COST_DAY": "nonsense", "GARRICK_CAP_CALLS_HOUR": "3"}
        self.assertEqual({"calls_day": 300, "calls_hour": 5, "cost_day": 20.0}, agent.caps(agent.ASK, env=env))
        self.assertEqual(3, agent.caps("jobs", env=env)["calls_hour"])
        with self.assertRaises(ValueError):
            agent.caps("nightly")

    def test_when_a_cap_clears(self):
        hour = [self.entry(3000), self.entry(600), self.entry(60)]       # two allowed: the oldest of the last two must go
        reached = agent.cap_reached(hour, self.now, self.limits)
        self.assertEqual(("calls_hour", self.now - 600 + 3600), (reached["cap"], reached["clears"]))
        cost = [self.entry(80000, cost=0.4), self.entry(70000, cost=0.4), self.entry(100, cost=0.4)]
        reached = agent.cap_reached(cost, self.now, {"calls_day": 0, "calls_hour": 0, "cost_day": 1.0})
        self.assertEqual(("cost_day", self.now - 80000 + 86400), (reached["cap"], reached["clears"]))   # $0.80 left, under $1

    def test_a_cap_below_zero_refuses_every_call(self):
        for key in ("calls_day", "calls_hour", "cost_day"):
            limits = dict(self.limits, **{key: -1})
            reached = agent.cap_reached([], self.now, limits)                 # nothing called yet, and still refused
            self.assertEqual((key, None), (reached["cap"], reached["clears"]), key)
            self.assertIn("below zero", reached["reason"])
            self.assertIn("below zero", agent.cap_reason([self.entry(60)], self.now, limits, agent.ASK))

    def test_the_cap_that_clears_last_is_named(self):
        entries = [self.entry(80000, cost=0)] + [self.entry(4000 * i, cost=0) for i in range(1, 4)] + [self.entry(60, cost=0)]
        reached = agent.cap_reached(entries, self.now, {"calls_day": 5, "calls_hour": 1, "cost_day": 0})
        self.assertEqual(("calls_day", self.now - 80000 + 86400), (reached["cap"], reached["clears"]))


    def test_the_summary_counts_a_stopped_call_as_a_call_not_a_failure(self):
        """#294: `agent.py ledger` counted a request ended with Ask's Stop,
        billed with exit 1, as failed, where the calls card did not."""
        rows = [{"job": "ask", "cost_usd": 0.01, "exit": 1, "subtype": "stopped"},
                {"job": "ask", "cost_usd": 0.01, "exit": 1, "subtype": "error_during_execution"},
                {"job": "ask", "cost_usd": 0.01, "exit": 0, "subtype": "success"}]
        self.assertIn("  ask: 3 calls, $0.03, 1 failed", agent.summary(rows))
        self.assertNotIn("failed", agent.summary(rows[:1]))


class ProfileTest(unittest.TestCase):
    def test_profile_denies_sending_sharing_and_deleting(self):
        deny = set(json.loads((JOBS / "headless-settings.json").read_text())["permissions"]["deny"])
        for tool in ("mcp__claude_ai_Gmail__send_message", "mcp__claude_ai_Gmail__reply",
                     "mcp__claude_ai_Gmail__forward", "mcp__claude_ai_Gmail__trash_thread",
                     "mcp__claude_ai_Google_Drive__share_file", "mcp__claude_ai_Google_Calendar__create_event",
                     "mcp__claude_ai_Notion__notion-create-comment", "Bash(git push:*)", "Bash(curl:*)",
                     "Bash(rm:*)", "Edit(System/**)", "Edit(**/.git/**)",
                     "Edit(System/notes-ledger.json*)",
                     # Publishing a document, starting another agent, and driving a browser or the screen.
                     "mcp__claude_ai_Claude_Docs__create", "mcp__claude_ai_Notion__notion-spawn-session",
                     "mcp__claude-in-chrome", "mcp__cmux-cua",
                     # A user-level allow would otherwise reach a job: the web is denied outright.
                     "WebFetch", "WebSearch"):
            self.assertIn(tool, deny, tool)

    def test_profile_has_no_write_path_rule(self):
        # #639: a `Write(<path>)` deny never matches; `Edit(<path>)` covers every tool that edits a file.
        deny = json.loads((JOBS / "headless-settings.json").read_text())["permissions"]["deny"]
        bad = [t for t in deny if t.startswith("Write(") and t != "Write()"]
        self.assertEqual([], bad, "A Write(<path>) deny rule never matches; use Edit(...) instead.")
        for path in ("System/**", "System/notes-ledger.json*", "**/.git/**", "~/.claude/**",
                     "~/.codex/**", "~/Library/LaunchAgents/**"):
            self.assertIn("Edit(%s)" % path, deny)

    def test_profile_keeps_the_core_set(self):
        # The entries agent.py refuses to run without: an edit that drops one stops every Claude job.
        deny = json.loads((JOBS / "headless-settings.json").read_text())["permissions"]["deny"]
        self.assertEqual([], [t for t in agent.CORE_DENY if t not in deny])
        self.assertIsNone(agent.profile_problem(JOBS / "headless-settings.json"))
        for core in ("mcp__claude_ai_Gmail__send_message", "mcp__claude_ai_Google_Drive__share_file",
                     "Bash(git push:*)", "Bash(rm:*)"):
            self.assertIn(core, agent.CORE_DENY)

    def test_claude_command(self):
        cmd = agent.claude_command("sonnet", "Do the sweep.", ["Read", "Grep"], 5)
        self.assertEqual(["claude", "-p", "Do the sweep.", "--model", "sonnet"], cmd[:5])
        # The allow list is the whole truth: no mode that accepts edits it does not name.
        self.assertEqual("default", cmd[cmd.index("--permission-mode") + 1])
        self.assertNotIn("acceptEdits", cmd)
        self.assertEqual(str(agent.PROFILE), cmd[cmd.index("--settings") + 1])
        self.assertEqual("user,project", cmd[cmd.index("--setting-sources") + 1])
        self.assertEqual("json", cmd[cmd.index("--output-format") + 1])
        self.assertEqual("5", cmd[cmd.index("--max-budget-usd") + 1])
        self.assertEqual(["--allowedTools", "Read", "Grep"], cmd[-3:])
        self.assertNotIn("--max-budget-usd", agent.claude_command("haiku", "x", [], 0))

    def test_codex_command_takes_its_model_from_the_tier(self):
        with mock.patch.dict(os.environ, {"GARRICK_CODEX_MODEL_SONNET": "some-model"}):
            cmd = agent.codex_command("sonnet", "Do it.", Path("/tmp/last.txt"), ["Read", "Edit"])
        self.assertEqual(["codex", "exec", "-m", "some-model"], cmd[:4])
        self.assertEqual("workspace-write", cmd[cmd.index("--sandbox") + 1])
        self.assertEqual("Do it.", cmd[-1])
        self.assertNotIn("--allowedTools", cmd)
        self.assertNotIn("--ignore-user-config", cmd)        # a job that writes may need its connectors

    def test_a_codex_job_that_only_reads_cannot_write_or_reach_out(self):
        # Checked by hand against Codex 0.160.0: run this way, a shell command
        # writing a file failed with "operation not permitted", and the run had
        # no web search, browser, app or connector tools; run with the
        # workspace-write command above, the file was written and those tools
        # were there.
        for allow in ([], ["Read"], ["Read", "Grep", "Glob"]):
            cmd = agent.codex_command("sonnet", "Brief.", Path("/tmp/last.txt"), allow)
            self.assertEqual("read-only", cmd[cmd.index("--sandbox") + 1], allow)
            for flag in ("--ignore-user-config", "--ephemeral", 'web_search="disabled"', 'approval_policy="never"'):
                self.assertIn(flag, cmd)
            disabled = {cmd[i + 1] for i, c in enumerate(cmd) if c == "--disable"}
            self.assertTrue({"apps", "plugins", "browser_use", "computer_use"} <= disabled)
        for allow in (["Edit"], ["Write"], ["Bash"], ["mcp__gmail__search"]):
            cmd = agent.codex_command("sonnet", "Sweep.", Path("/tmp/last.txt"), allow)
            self.assertEqual("workspace-write", cmd[cmd.index("--sandbox") + 1], allow)

    def test_connector_listing(self):
        listing = ("Checking MCP server health...\n\nclaude.ai Gmail: https://x.invalid - Connected\n"
                   "claude.ai Notion: https://y.invalid - Failed to connect\nrecorder: npx rec - Connected\n")
        self.assertEqual([], agent.connectors_available(["gmail", "recorder"], listing))
        self.assertEqual(["notion"], agent.connectors_available(["gmail", "notion"], listing))
        table = "Name    Command   Status\nmail    mail-mcp  enabled\n"
        self.assertEqual([], agent.connectors_available(["mail"], table))

    def test_launchd_example_is_a_valid_plist(self):
        plist = plistlib.loads((JOBS / "launchd" / "garrick.gr-whats-open.plist").read_bytes())
        args = plist["ProgramArguments"]
        self.assertTrue(args[1].endswith("System/jobs/job.py"))
        self.assertIn("--agent", args)
        self.assertIn("--", args)
        # What job.py cannot log itself lands beside the jobs' logs, never in the log job.py rotates.
        for key in ("StandardOutPath", "StandardErrorPath"):
            self.assertEqual("/Users/<you>/Library/Logs/garrick-jobs/gr-whats-open.launchd.log", plist[key])

    def test_every_shipped_plist_is_well_formed(self):
        # launchd loads a plist whose comment holds `--`, but a strict XML parser refuses it.
        plists = sorted((REPO / "extras").rglob("*.plist"))
        self.assertGreater(len(plists), 1)
        for path in plists:
            with self.subTest(plist=str(path.relative_to(REPO))):
                self.assertIn("Label", plistlib.loads(path.read_bytes()))


class RunTest(FakeAssistants):
    def test_claude_prints_only_the_answer_and_logs_the_call(self):
        os.environ["GARRICK_JOB"] = "sweep"
        code, text = agent.run("sonnet", "Sweep.", allow=["Read"])
        self.assertEqual(0, code)
        self.assertTrue(text.endswith("END OF BRIEF"))
        self.assertNotIn("warning", text)
        (line,) = self.ledger()
        self.assertEqual(("sweep", "claude", "sonnet", 2, 0.25, 0, ["Bash"]),
                         (line["job"], line["harness"], line["tier"], line["turns"], line["cost_usd"],
                          line["exit"], line["denied"]))
        call = self.calls()[0]
        self.assertIn("--setting-sources", call)
        self.assertEqual("default", call[call.index("--permission-mode") + 1])
        self.assertNotIn("acceptEdits", call)
        self.assertEqual(["--allowedTools", "Read"], call[-2:])

    def test_a_cap_refuses_without_calling(self):
        os.environ["GARRICK_CAP_CALLS_HOUR"] = "1"
        self.assertEqual(0, agent.run("haiku", "One.")[0])
        code, text = agent.run("haiku", "Two.")
        self.assertEqual(agent.EXIT_CAP, code)
        self.assertEqual("", text)
        self.assertEqual(1, len(self.calls()))
        self.assertIn("refused", self.ledger()[-1])

    def test_a_call_counts_against_its_own_budget(self):
        os.environ["GARRICK_CAP_CALLS_HOUR"] = "1"
        os.environ["GARRICK_CAP_ASK_HOUR"] = "1"
        self.assertEqual(0, agent.run("haiku", "One.", job="sweep")[0])
        self.assertEqual(0, agent.run("haiku", "Asked.", job=agent.ASK)[0])         # the jobs' cap is not Ask's
        self.assertEqual(agent.EXIT_CAP, agent.run("haiku", "Two.", job="sweep")[0])
        self.assertEqual(agent.EXIT_CAP, agent.run("haiku", "Asked again.", job=agent.ASK)[0])
        self.assertIn("GARRICK_CAP_ASK_*", sys.stderr.getvalue())
        self.assertEqual(2, len(self.calls()))
        self.assertEqual([("sweep", False), ("ask", False), ("sweep", True), ("ask", True)],
                         [(e["job"], "refused" in e) for e in self.ledger()])

    def test_codex_returns_the_last_message_and_keeps_the_transcript(self):
        os.environ["GARRICK_HARNESS"] = "codex"
        code, text = agent.run("sonnet", "Sweep.", allow=["Read"])
        self.assertEqual(0, code)
        call = self.calls()[0]
        self.assertEqual("read-only", call[call.index("--sandbox") + 1])   # the allow list reaches Codex
        self.assertEqual("Codex answer\nSWEEP_COMPLETE\n", text)
        self.assertIn("the whole run", (self.jobs / "manual.transcript.log").read_text())
        line = self.ledger()[0]
        self.assertIsNone(line["turns"])
        self.assertIsNone(line["cost_usd"])

    def test_a_codex_call_without_a_transcript_writes_none(self):
        """#293: Ask's calls keep no transcript unless asked; a job's default is unchanged."""
        os.environ["GARRICK_HARNESS"] = "codex"
        code, text = agent.run("haiku", "Asked.", job=agent.ASK, transcript=False)
        self.assertEqual((0, "Codex answer\nSWEEP_COMPLETE\n"), (code, text))
        self.assertEqual(["ledger.jsonl"], sorted(p.name for p in self.jobs.iterdir()))
        self.assertEqual("ask", self.ledger()[-1]["job"])

    def test_no_deny_profile_no_call(self):
        broken = self.tmp / "headless-settings.json"
        broken.write_text('{"permissions": {"deny": ["WebFetch",]}}')     # a trailing comma
        for profile in (self.tmp / "nowhere" / "headless-settings.json", broken):
            with mock.patch.object(agent, "PROFILE", profile):
                self.assertEqual((agent.EXIT_USAGE, ""), agent.run("sonnet", "Sweep.", allow=["Read"]))
        self.assertEqual([], self.calls())
        self.assertEqual([], self.ledger())
        self.assertIn("deny profile", sys.stderr.getvalue())
        os.environ["GARRICK_HARNESS"] = "codex"                          # Codex loads no profile
        with mock.patch.object(agent, "PROFILE", self.tmp / "nowhere" / "headless-settings.json"):
            self.assertEqual(0, agent.run("sonnet", "Sweep.")[0])

    def test_a_profile_that_lost_a_core_entry_no_call(self):
        trimmed = self.tmp / "headless-settings.json"
        deny = [t for t in agent.CORE_DENY if t != "mcp__claude_ai_Gmail__forward"] + ["WebFetch"]
        trimmed.write_text(json.dumps({"permissions": {"deny": deny}}))
        with mock.patch.object(agent, "PROFILE", trimmed):
            self.assertEqual((agent.EXIT_USAGE, ""), agent.run("sonnet", "Sweep.", allow=["Read"]))
        self.assertIn("no longer denies mcp__claude_ai_Gmail__forward", sys.stderr.getvalue())
        for broken in ({"permissions": {}}, {"permissions": {"deny": "WebFetch"}}, ["WebFetch"]):
            trimmed.write_text(json.dumps(broken))
            with mock.patch.object(agent, "PROFILE", trimmed):
                self.assertEqual(agent.EXIT_USAGE, agent.run("sonnet", "Sweep.")[0], broken)
        self.assertEqual([], self.calls())
        self.assertEqual([], self.ledger())
        trimmed.write_text(json.dumps({"permissions": {"deny": list(agent.CORE_DENY)}}))
        with mock.patch.object(agent, "PROFILE", trimmed):              # the core set alone is enough
            self.assertEqual(0, agent.run("sonnet", "Sweep.")[0])

    def test_a_job_name_is_one_plain_word(self):
        for name in ("../escape", "two words", "agent"):
            self.assertEqual(agent.EXIT_USAGE, agent.run("sonnet", "Sweep.", job=name)[0], name)
        self.assertEqual([], self.calls())
        self.assertEqual(0, agent.run("sonnet", "Sweep.", job="whats-open_2")[0])

    def test_ask_is_reserved_for_the_ask_box(self):
        """#282: a scheduled job named `ask` would spend Ask's budget. job.py
        sets GARRICK_JOB to the job's name, so that one is refused; Ask's own
        call, which names the job to run(), still runs, under Codex too."""
        self.assertIn("Ask's own caps", agent.name_problem("ask"))
        self.assertIsNotNone(agent.name_problem("Ask"))
        os.environ["GARRICK_JOB"] = "ask"
        self.assertEqual(agent.EXIT_USAGE, agent.run("sonnet", "Sweep.")[0])
        self.assertEqual([], self.calls())
        del os.environ["GARRICK_JOB"]
        os.environ["GARRICK_HARNESS"] = "codex"
        code, text = agent.run("haiku", "Asked.", job=agent.ASK)
        self.assertEqual((0, "Codex answer\nSWEEP_COMPLETE\n"), (code, text))
        self.assertEqual(1, len(self.calls()))
        self.assertEqual("ask", self.ledger()[-1]["job"])

    def test_the_codex_transcript_is_rotated_like_the_log(self):
        os.environ["GARRICK_HARNESS"] = "codex"
        self.jobs.mkdir(parents=True)
        transcript = self.jobs / "manual.transcript.log"
        transcript.write_text("x" * (agent.MAX_LOG_BYTES + 1))
        self.assertEqual(0, agent.run("sonnet", "Sweep.")[0])
        self.assertEqual(agent.MAX_LOG_BYTES + 1, (self.jobs / "manual.transcript.log.1").stat().st_size)
        self.assertEqual("the whole run, prompt included\n", transcript.read_text())

    def test_unknown_harness_and_tier(self):
        os.environ["GARRICK_HARNESS"] = "other"
        self.assertEqual(agent.EXIT_USAGE, agent.run("sonnet", "x")[0])
        os.environ["GARRICK_HARNESS"] = "claude"
        self.assertEqual(agent.EXIT_USAGE, agent.run("claude-model-id", "x")[0])

    def test_login_and_requires(self):
        self.assertTrue(agent.login_ok(self.tmp))
        os.environ["FAKE_LOGGED_IN"] = "0"
        self.assertFalse(agent.login_ok(self.tmp))
        self.assertEqual(0, agent.requires(["gmail"], self.tmp))
        self.assertEqual(agent.EXIT_CONNECTOR, agent.requires(["calendar"], self.tmp))


class JobTest(FakeAssistants):
    def job(self, *args, env=None):
        return subprocess.run([sys.executable, str(JOBS / "job.py")] + list(args),
                              env=dict(os.environ, **(env or {})), capture_output=True, text=True)

    def beat(self, name):
        return json.loads((self.jobs / ("%s.heartbeat.json" % name)).read_text())

    def test_a_run_leaves_a_log_and_a_heartbeat(self):
        script = "import os; open(os.environ['GARRICK_ITEMS_FILE'], 'w').write('3')"
        r = self.job("tidy", "--cwd", str(self.tmp), "--", sys.executable, "-c", script)
        self.assertEqual(0, r.returncode, r.stderr)
        beat = self.beat("tidy")
        self.assertEqual((0, 3, 0), (beat["exit"], beat["items"], beat["idle_days"]))
        self.assertIn("tidy  exit 0", (self.jobs / "tidy.log").read_text())

    def test_an_agent_run_that_was_refused_a_tool_leaves_a_reason_in_its_heartbeat(self):
        """#567: a clean exit with a refusal is not a clean run; the page shows Look. A run with none keeps no reason."""
        script = "import agent; agent.run('sonnet', 'Sweep.', job='sweep')"
        env = {"PYTHONPATH": str(JOBS)}
        r = self.job("sweep", "--agent", "--cwd", str(self.tmp), "--", sys.executable, "-c", script, env=env)
        self.assertEqual(0, r.returncode, r.stderr)
        beat = self.beat("sweep")
        self.assertTrue(beat["ok"])
        self.assertEqual("the assistant was refused Bash", beat["reason"])
        os.environ["FAKE_RESULT"] = "fine"
        clean = "import agent; agent.run('sonnet', 'Sweep.', job='tidy')"
        (self.bin / "claude").write_text((self.bin / "claude").read_text().replace('"permission_denials": [{"tool_name": "Bash"}]', '"permission_denials": []'))
        self.job("tidy", "--agent", "--cwd", str(self.tmp), "--", sys.executable, "-c", clean, env=env)
        self.assertIsNone(self.beat("tidy")["reason"])

    def test_a_held_lock_skips_the_run(self):
        self.jobs.mkdir(parents=True)
        (self.jobs / "tidy.lock").mkdir()
        running = "x" * (1024 * 1024 + 1)                  # the running job's log, due for rotation
        (self.jobs / "tidy.log").write_text(running)
        (self.jobs / "tidy.items").write_text("4\n")
        r = self.job("tidy", "--", sys.executable, "-c", "print('ran')")
        self.assertEqual(75, r.returncode)
        log = (self.jobs / "tidy.log").read_text()
        self.assertNotIn("ran", log)
        self.assertTrue(log.startswith(running))           # a skipped fire neither rotates its log
        self.assertFalse((self.jobs / "tidy.log.1").exists())
        self.assertEqual("4\n", (self.jobs / "tidy.items").read_text())  # nor deletes its count

    def test_waiting_out_the_shared_lock_skips_the_run(self):
        self.jobs.mkdir(parents=True)
        (self.jobs / "agent.lock").mkdir()                     # another assistant job, still going
        started = time.time()
        r = self.job("sweep", "--agent", "--timeout", "1", "--cwd", str(self.tmp), "--",
                     sys.executable, "-c", "print('ran')")
        self.assertEqual(75, r.returncode)
        self.assertLess(time.time() - started, 10)
        log = (self.jobs / "sweep.log").read_text()
        self.assertNotIn("ran", log)
        self.assertEqual([("sweep", None)], [(m.group(2), m.group(3)) for m in LOGLINE.finditer(log)])
        self.assertEqual([], self.calls())                     # not even the sign-in check
        self.assertTrue((self.jobs / "agent.lock").exists())   # not this run's to remove
        self.assertFalse((self.jobs / "sweep.lock").exists())
        self.assertFalse((self.jobs / "sweep.heartbeat.json").exists())

    def test_a_lock_stands_as_long_as_its_holder_said(self):
        self.jobs.mkdir(parents=True)
        lock = self.jobs / "tidy.lock"
        lock.mkdir()
        (lock / "until").write_text("%d 1\n" % (time.time() + 3600))
        long_ago = time.time() - 7200
        os.utime(lock, (long_ago, long_ago))                   # older than this run's own limit allows
        tidy = ("tidy", "--timeout", "1", "--", sys.executable, "-c", "print('ran')")
        self.assertEqual(75, self.job(*tidy).returncode)
        (lock / "until").write_text("%d 1\n" % (time.time() - 1))   # the holder's time is up
        self.assertEqual(0, self.job(*tidy).returncode)
        self.assertIn("ran", (self.jobs / "tidy.log").read_text())
        self.assertFalse(lock.exists())

    def test_a_lock_without_a_record_goes_stale_by_its_age(self):
        self.jobs.mkdir(parents=True)
        lock = self.jobs / "tidy.lock"
        lock.mkdir()
        long_ago = time.time() - 7200
        os.utime(lock, (long_ago, long_ago))
        self.assertEqual(0, self.job("tidy", "--timeout", "1", "--", sys.executable, "-c", "pass").returncode)

    def test_the_locks_cover_the_wait_the_retry_and_the_run(self):
        script = ("import os; d = os.environ['GARRICK_JOBS_DIR']; "
                  "print(*(open(os.path.join(d, n, 'until')).read().split()[0] for n in ('tidy.lock', 'agent.lock')))")
        before = time.time()
        r = self.job("tidy", "--agent", "--timeout", "100", "--cwd", str(self.tmp), "--", sys.executable, "-c", script,
                     env={"GARRICK_LOGIN_RETRY_AFTER": "300"})
        self.assertEqual(0, r.returncode, r.stderr)
        until = re.search(r"^(\d+) (\d+)$", (self.jobs / "tidy.log").read_text(), re.M)
        job_until, agent_until = float(until.group(1)), float(until.group(2))
        self.assertGreaterEqual(job_until - before, 2 * 100 + 300)   # the wait for the shared lock, the retry, the run
        self.assertGreaterEqual(agent_until - before, 100 + 300)     # the retry and the run
        self.assertFalse((self.jobs / "tidy.lock").exists())
        self.assertFalse((self.jobs / "agent.lock").exists())

    def test_a_run_removes_only_its_own_lock(self):
        self.jobs.mkdir(parents=True)
        lock = self.jobs / "tidy.lock"
        self.assertTrue(job.take_lock(lock, 60))
        self.assertFalse(job.take_lock(lock, 60))
        (lock / "until").write_text("%d 1\n" % (time.time() + 60))   # since taken over by another run
        job.release(lock)
        self.assertTrue(lock.exists())
        (lock / "until").write_text("%d %d\n" % (time.time() + 60, os.getpid()))
        job.release(lock)
        self.assertFalse(lock.exists())

    def test_a_name_that_is_not_one_plain_word_is_refused(self):
        for name in ("../escape", "two words", "Agent", "ask"):         # ask is the Ask box's (#282)
            r = self.job(name, "--", sys.executable, "-c", "print('ran')")
            self.assertEqual(agent.EXIT_USAGE, r.returncode, name)
            self.assertIn("job.py:", r.stderr)
        self.assertFalse(self.jobs.exists())                   # nothing written, inside the folder or out
        self.assertEqual([], list(self.tmp.glob("escape*")))
        self.assertEqual(0, self.job("whats-open_2", "--", sys.executable, "-c", "pass").returncode)

    def test_the_watchdog_stops_a_run(self):
        started = time.time()
        r = self.job("slow", "--timeout", "1", "--", sys.executable, "-c", "import time; time.sleep(30)")
        self.assertEqual(124, r.returncode)
        self.assertLess(time.time() - started, 20)

    def test_agent_job_that_cannot_sign_in_does_not_run(self):
        r = self.job("sweep", "--agent", "--cwd", str(self.tmp), "--", sys.executable, "-c", "print('ran')",
                     env={"FAKE_LOGGED_IN": "0"})
        self.assertEqual(4, r.returncode)
        self.assertNotIn("ran", (self.jobs / "sweep.log").read_text())
        self.assertFalse((self.jobs / "agent.lock").exists())

    def test_idle_after_days_of_nothing(self):
        self.jobs.mkdir(parents=True)
        (self.jobs / "sweep.lastwork").write_text("%d\n" % (time.time() - 9 * 86400))
        script = "import os; open(os.environ['GARRICK_ITEMS_FILE'], 'w').write('0')"
        self.job("sweep", "--", sys.executable, "-c", script)
        self.assertEqual(9, self.beat("sweep")["idle_days"])
        self.assertIn("idle", (self.jobs / "sweep.log").read_text())

    def test_a_setting_that_is_not_a_number_falls_back(self):
        self.jobs.mkdir(parents=True)
        (self.jobs / "sweep.lastwork").write_text("%d\n" % (time.time() - 9 * 86400))
        script = "import os; open(os.environ['GARRICK_ITEMS_FILE'], 'w').write('0')"
        r = self.job("sweep", "--agent", "--cwd", str(self.tmp), "--", sys.executable, "-c", script,
                     env={"GARRICK_JOB_TIMEOUT": "half an hour", "GARRICK_LOGIN_RETRY_AFTER": "soon",
                          "GARRICK_IDLE_DAYS": "seven"})
        self.assertEqual(0, r.returncode, r.stderr)
        self.assertEqual(9, self.beat("sweep")["idle_days"])       # the run finished and left its heartbeat
        log = (self.jobs / "sweep.log").read_text()
        for name in ("GARRICK_JOB_TIMEOUT", "GARRICK_LOGIN_RETRY_AFTER", "GARRICK_IDLE_DAYS"):
            self.assertIn("job: %s is " % name, log)
        self.assertIn("job: idle", log)                             # seven days, the default, still applied


class RunnerExtrasTest(FakeAssistants):
    def test_a_call_past_its_timeout_is_stopped(self):
        os.environ["FAKE_SLEEP"] = "30"
        started = time.time()
        code, _ = agent.run("sonnet", "Sweep.", timeout=1)
        self.assertEqual(agent.EXIT_TIMEOUT, code)
        self.assertLess(time.time() - started, 20)
        self.assertEqual(124, self.ledger()[-1]["exit"])
        self.assertIn("--timeout", sys.stderr.getvalue())

    def test_a_call_stopped_at_its_limit_is_recorded_with_an_estimated_cost_and_the_cap_counts_it(self):
        """#566: a stopped call spent tokens; its line carries an estimate marked as one, never null."""
        os.environ["FAKE_SLEEP"] = "30"
        code, _ = agent.run("opus", "Sweep.", timeout=1)
        line = self.ledger()[-1]
        self.assertEqual(agent.EXIT_TIMEOUT, code)
        self.assertTrue(line["estimated"])
        self.assertGreater(line["cost_usd"], 0)
        self.assertLessEqual(line["cost_usd"], agent.DEFAULT_MAX_CALL_USD)
        now = time.time()
        self.assertEqual("cost_day", agent.cap_reached([line], now, {"cost_day": line["cost_usd"] / 2})["cap"])

    def test_a_call_that_finishes_has_no_estimate(self):
        agent.run("sonnet", "Sweep.")
        line = self.ledger()[-1]
        self.assertNotIn("estimated", line)
        self.assertEqual(0.25, line["cost_usd"])

    def test_the_estimate_is_the_seconds_at_the_tiers_rate_and_never_above_the_budget(self):
        self.assertEqual(1.2, agent.estimated_cost("sonnet", 100))
        self.assertEqual(5.0, agent.estimated_cost("opus", 3600))
        self.assertEqual(0, agent.estimated_cost("sonnet", -5))

    def test_a_call_stopped_by_its_budget_exits_as_a_cap(self):
        os.environ["FAKE_SUBTYPE"] = "error_max_budget_usd"
        code, _ = agent.run("sonnet", "Sweep.")
        self.assertEqual(agent.EXIT_CAP, code)
        line = self.ledger()[-1]
        self.assertEqual((8, "error_max_budget_usd", "sonnet-test"), (line["exit"], line["subtype"], line["model"]))

    def test_the_prompt_as_an_argument(self):
        self.assertEqual(0, agent.main(["run", "--tier", "haiku", "--prompt", "Say hello.", "--allow", "Read"]))
        call = self.calls()[0]
        self.assertEqual("Say hello.", call[call.index("-p") + 1])
        self.assertTrue(sys.stdout.getvalue().endswith("END OF BRIEF\n"))

    def test_items_from_an_answer(self):
        self.assertEqual(4, agent.items_from("Filed four.\nITEMS 2\nmore\nITEMS 4\n"))
        self.assertIsNone(agent.items_from("I handled ITEMS 3 of them"))   # a line of its own, or nothing
        self.assertIsNone(agent.items_from(""))

    def test_items_from_the_shell(self):
        items = self.tmp / "sweep.items"
        os.environ["GARRICK_ITEMS_FILE"] = str(items)
        answer = self.tmp / "answer.txt"
        answer.write_text("Swept.\nSWEEP_COMPLETE\n")
        self.assertEqual(0, agent.main(["items-from", str(answer)]))
        self.assertFalse(items.exists())                          # no line, no report: not zero
        answer.write_text("Swept.\nITEMS 7\nSWEEP_COMPLETE\n")
        self.assertEqual(0, agent.main(["items-from", str(answer)]))
        self.assertEqual("7\n", items.read_text())
        self.assertEqual(0, agent.main(["items", "0"]))
        self.assertEqual("0\n", items.read_text())
        self.assertEqual(0, agent.main(["items-from", str(self.tmp / "missing.txt")]))

    def test_a_sign_in_check_that_does_not_answer_is_not_a_no(self):
        with mock.patch.object(agent.subprocess, "run", side_effect=subprocess.TimeoutExpired("claude", 90)):
            self.assertIsNone(agent.login_state(self.tmp))
            self.assertTrue(agent.login_ok(self.tmp))
            self.assertEqual(0, agent.main(["login"]))
        os.environ["FAKE_LOGGED_IN"] = "0"
        self.assertIs(False, agent.login_state(self.tmp))
        self.assertEqual(1, agent.main(["login"]))


NOTIFIER = r'''
import json, os, sys
with open(os.environ["NOTICES"], "a") as f:
    f.write(json.dumps({"title": sys.argv[1], "message": sys.argv[2], "kind": os.environ["GARRICK_NOTIFY_KIND"],
                        "job": os.environ["GARRICK_JOB"], "exit": os.environ["GARRICK_EXIT"]}) + "\n")
sys.exit(int(os.environ.get("NOTIFIER_EXIT", "0")))
'''


class NoticeTest(FakeAssistants):
    """job.py's notices, through a notifier command that records what it was given."""

    def setUp(self):
        super().setUp()
        self.notices_file = self.tmp / "notices.jsonl"
        notifier = self.tmp / "notifier.py"
        notifier.write_text(NOTIFIER, encoding="utf-8")
        os.environ["GARRICK_NOTIFY_CMD"] = "%s %s" % (sys.executable, notifier)
        os.environ["NOTICES"] = str(self.notices_file)

    def job(self, name, code=0, items=None, *flags, env=None):
        script = "import os, sys\n"
        if items is not None:
            script += "open(os.environ['GARRICK_ITEMS_FILE'], 'w').write('%d')\n" % items
        script += "sys.exit(%d)\n" % code
        return subprocess.run([sys.executable, str(JOBS / "job.py"), name] + list(flags)
                              + ["--", sys.executable, "-c", script],
                              env=dict(os.environ, **(env or {})), capture_output=True, text=True)

    def notices(self):
        if not self.notices_file.exists():
            return []
        return [json.loads(l) for l in self.notices_file.read_text().splitlines()]

    def beat(self, name):
        return json.loads((self.jobs / ("%s.heartbeat.json" % name)).read_text())

    def test_first_failure_change_of_code_and_recovery(self):
        self.assertEqual(3, self.job("sweep", 3).returncode)
        (first,) = self.notices()
        self.assertEqual(("failed", "Job failed", "sweep", "3"),
                         (first["kind"], first["title"], first["job"], first["exit"]))
        self.assertIn("sweep exited 3 after", first["message"])
        self.assertIn(str(self.jobs / "sweep.log"), first["message"])
        self.job("sweep", 3)
        self.assertEqual(1, len(self.notices()))                       # the same failure, within the hour
        self.job("sweep", 6)
        self.assertEqual(2, len(self.notices()))                       # a new code is news
        self.assertIn("needs a connector claude does not have", self.notices()[-1]["message"])
        state = json.loads((self.jobs / "sweep.alert.json").read_text())
        self.assertEqual(6, state["exit"])
        beat = self.beat("sweep")
        self.assertEqual((False, False, "it needs a connector"),
                         (beat["ok"], beat["quiet"], beat["reason"]))
        self.assertTrue(beat["failing_since"])
        self.assertEqual(0, self.job("sweep", 0).returncode)
        last = self.notices()[-1]
        self.assertEqual(("recovered", "0"), (last["kind"], last["exit"]))
        self.assertIn("working again", last["message"])
        self.assertFalse((self.jobs / "sweep.alert.json").exists())
        beat = self.beat("sweep")
        self.assertEqual((True, None, None), (beat["ok"], beat["reason"], beat["failing_since"]))
        self.job("sweep", 0)
        self.assertEqual(3, len(self.notices()))                       # working stays quiet

    def test_a_lasting_failure_repeats_at_its_interval(self):
        self.job("sweep", 3, env={"GARRICK_ALERT_REPEAT": "0"})
        self.job("sweep", 3, env={"GARRICK_ALERT_REPEAT": "0"})
        self.assertEqual(2, len(self.notices()))
        self.assertIn("Still failing", self.notices()[-1]["message"])
        self.assertNotIn("Still failing", self.notices()[0]["message"])

    def test_the_failure_began_when_it_first_failed(self):
        self.jobs.mkdir(parents=True)
        began = time.time() - 7200
        (self.jobs / "sweep.alert.json").write_text(json.dumps({"exit": 3, "since": began, "alerted": began}))
        self.job("sweep", 3)
        self.assertEqual(1, len(self.notices()))                       # an hour gone: once more
        state = json.loads((self.jobs / "sweep.alert.json").read_text())
        self.assertEqual(began, state["since"])
        self.assertEqual(job.stamp(began), self.beat("sweep")["failing_since"])

    def test_quiet_exits_never_notify_and_count_as_working(self):
        self.jobs.mkdir(parents=True)
        (self.jobs / "sweep.lastwork").write_text("%d\n" % (time.time() - 2 * 86400))
        r = self.job("sweep", 5, 0, env={"GARRICK_QUIET_EXITS": "5, 9"})
        self.assertEqual(5, r.returncode)
        self.assertEqual([], self.notices())
        beat = self.beat("sweep")
        self.assertEqual((5, True, True, 0, 2), (beat["exit"], beat["ok"], beat["quiet"], beat["items"],
                                                 beat["idle_days"]))
        log = (self.jobs / "sweep.log").read_text()
        self.assertIn("exit 5  (", log)
        self.assertRegex(log, r"exit 5  \(\d+s\)  quiet =====")
        self.assertEqual([("sweep", "5")], [(m.group(2), m.group(3)) for m in LOGLINE.finditer(log)])
        self.assertFalse((self.jobs / "sweep.alert.json").exists())
        self.job("sweep", 3)
        self.job("sweep", 5, 1, env={"GARRICK_QUIET_EXITS": "5"})
        self.assertEqual(["failed", "recovered"], [n["kind"] for n in self.notices()])   # quiet is working

    def test_a_quiet_exit_that_is_not_a_number_is_left_out(self):
        r = self.job("sweep", 5, env={"GARRICK_QUIET_EXITS": "five 5 300"})
        self.assertEqual([], self.notices())
        log = (self.jobs / "sweep.log").read_text()
        self.assertIn("'five'", log)
        self.assertIn("'300'", log)
        self.assertEqual(5, r.returncode)

    def test_reasons_in_words(self):
        with mock.patch.dict(os.environ, {"GARRICK_HARNESS": "codex"}):
            self.assertEqual("could not sign in to codex, twice", job.describe(4, 3, 1500, "login"))
            self.assertEqual("needs a connector codex does not have; see the log", job.describe(6, 3, 1500))
        self.assertIn("spending cap", job.describe(8, 3, 1500))
        self.assertEqual("timed out and was stopped after 1500s", job.describe(124, 1500, 1500, "timeout"))
        self.assertIn("could not start", job.describe(127, 0, 1500, "start"))
        self.assertEqual("exited 2 after 41s", job.describe(2, 41.4, 1500))
        self.assertEqual("was stopped by SIGKILL after 3s (exit 137)", job.describe(137, 3, 1500, "signal"))

    def test_a_commands_own_exit_is_not_the_wrappers(self):
        # A job that exits 4 or 124 itself did not fail job.py's sign-in check or meet its watchdog.
        for code in (4, 124, 127):
            self.assertEqual(code, self.job("sweep%d" % code, code).returncode)
            self.assertEqual("it exited with code %d" % code, self.beat("sweep%d" % code)["reason"])
            self.assertIn("sweep%d exited %d after" % (code, code), self.notices()[-1]["message"])

    def test_a_command_killed_by_a_signal_exits_as_a_shell_says(self):
        r = subprocess.run([sys.executable, str(JOBS / "job.py"), "sweep", "--",
                            sys.executable, "-c", "import os, signal; os.kill(os.getpid(), signal.SIGKILL)"],
                           env=dict(os.environ), capture_output=True, text=True)
        self.assertEqual(137, r.returncode)
        beat = self.beat("sweep")
        self.assertEqual(137, beat["exit"])
        self.assertIn("was stopped by SIGKILL", beat["reason"])
        self.assertIn("exit 137  (", (self.jobs / "sweep.log").read_text())

    def test_a_timeout_says_so(self):
        r = subprocess.run([sys.executable, str(JOBS / "job.py"), "slow", "--timeout", "1", "--",
                            sys.executable, "-c", "import time; time.sleep(30)"],
                           env=dict(os.environ), capture_output=True, text=True)
        self.assertEqual(124, r.returncode)
        self.assertIn("timed out and was stopped after 1s", self.notices()[0]["message"])
        self.assertIn("job: slow timed out", (self.jobs / "slow.log").read_text())

    def test_the_idle_notice_repeats_every_idle_period(self):
        self.jobs.mkdir(parents=True)
        (self.jobs / "sweep.lastwork").write_text("%d\n" % (time.time() - 9 * 86400))
        self.job("sweep", 0, 0)
        (idle,) = self.notices()
        self.assertEqual(("idle", "Job idle"), (idle["kind"], idle["title"]))
        self.assertIn("9 days", idle["message"])
        self.assertTrue(self.beat("sweep")["idle"])
        self.job("sweep", 0, 0)
        self.assertEqual(1, len(self.notices()))                       # once a week, not every run
        (self.jobs / "sweep.idle-alert").write_text("%d\n" % (time.time() - 8 * 86400))
        self.job("sweep", 0, 0)
        self.assertEqual(2, len(self.notices()))                       # a week on, and still idle
        self.job("sweep", 0, 2)
        self.assertFalse((self.jobs / "sweep.idle-alert").exists())    # it worked: the clock starts again
        self.assertFalse(self.beat("sweep")["idle"])

    def test_zero_idle_days_turns_the_alarm_off(self):
        self.jobs.mkdir(parents=True)
        (self.jobs / "sweep.lastwork").write_text("%d\n" % (time.time() - 30 * 86400))
        self.job("sweep", 0, 0, env={"GARRICK_IDLE_DAYS": "0"})
        self.assertEqual([], self.notices())
        self.assertFalse(self.beat("sweep")["idle"])

    def test_a_failing_notifier_costs_a_line_not_the_run(self):
        r = self.job("sweep", 3, env={"NOTIFIER_EXIT": "2"})
        self.assertEqual(3, r.returncode)
        self.assertIn("job: the notifier exited 2", (self.jobs / "sweep.log").read_text())
        r = self.job("other", 3, env={"GARRICK_NOTIFY_CMD": str(self.tmp / "no-such-notifier")})
        self.assertEqual(3, r.returncode)
        self.assertIn("job: the notifier could not start", (self.jobs / "other.log").read_text())
        self.assertTrue((self.jobs / "other.heartbeat.json").exists())

    def test_a_job_sends_its_own_line(self):
        r = subprocess.run([sys.executable, str(JOBS / "job.py"), "notify", "Digest", "Three open, one due today."],
                           env=dict(os.environ, GARRICK_JOB="digest"), capture_output=True, text=True)
        self.assertEqual(0, r.returncode, r.stderr)
        self.assertEqual([{"title": "Digest", "message": "Three open, one due today.", "kind": "message",
                           "job": "digest", "exit": ""}], self.notices())
        env = dict(os.environ)
        env.pop("GARRICK_NOTIFY_CMD")
        r = subprocess.run([sys.executable, str(JOBS / "job.py"), "notify", "Digest", "x"], env=env,
                           capture_output=True, text=True)
        self.assertEqual(0, r.returncode)
        self.assertIn("no notifier is set", r.stderr)


class JobExtrasTest(FakeAssistants):
    def job(self, *args, env=None):
        return subprocess.run([sys.executable, str(JOBS / "job.py")] + list(args),
                              env=dict(os.environ, **(env or {})), capture_output=True, text=True)

    def test_the_heartbeat_holds_what_the_page_shows(self):
        r = self.job("tidy", "--agent", "--cwd", str(self.tmp), "--", sys.executable, "-c", "pass")
        self.assertEqual(0, r.returncode, r.stderr)
        beat = json.loads((self.jobs / "tidy.heartbeat.json").read_text())
        self.assertEqual({"agent", "exit", "failing_since", "finished", "finished_ts", "idle", "idle_days", "items",
                          "job", "no_call", "ok", "quiet", "reason", "seconds", "started", "title"}, set(beat))
        self.assertEqual("Tidy", beat["title"])
        self.assertEqual((True, 0, True, False, None), (beat["agent"], beat["exit"], beat["ok"], beat["quiet"],
                                                        beat["reason"]))
        self.assertLessEqual(beat["started"], beat["finished"])

    def beat_of(self, name):
        return json.loads((self.jobs / ("%s.heartbeat.json" % name)).read_text())

    def test_the_title_comes_from_the_environment_then_the_argument_then_the_name(self):
        """#559: GARRICK_JOB_TITLE, else --title, else the name without gr- and its hyphens, first letter up."""
        ok = (sys.executable, "-c", "pass")
        self.job("gr-nightly-check", "--", *ok)
        self.assertEqual("Nightly check", self.beat_of("gr-nightly-check")["title"])
        self.job("app-update", "--title", "App updates", "--", *ok)
        self.assertEqual("App updates", self.beat_of("app-update")["title"])
        self.job("app-update", "--title", "App updates", "--", *ok, env={"GARRICK_JOB_TITLE": "Updates for the app"})
        self.assertEqual("Updates for the app", self.beat_of("app-update")["title"])

    def test_the_reason_is_the_last_error_line_of_the_log_in_plain_words(self):
        r = self.job("sweep", "--", sys.executable, "-c", "import sys; print('starting'); print('ValueError: the Cedar list is empty'); sys.exit(1)")
        self.assertEqual(1, r.returncode)
        self.assertEqual("The Cedar list is empty", self.beat_of("sweep")["reason"])

    def test_the_reason_is_cut_to_80_characters(self):
        line = "Error: could not read the Acme list because " + "because " * 20
        self.job("sweep", "--", sys.executable, "-c", "import sys; print(%r); sys.exit(1)" % line)
        reason = self.beat_of("sweep")["reason"]
        self.assertLessEqual(len(reason), 80)
        self.assertTrue(reason.startswith("Could not read the Acme list"), reason)

    def test_a_line_that_could_hold_a_path_or_a_secret_is_never_the_reason(self):
        """Fail closed: a path (with a space too), a ~, a 20-character key, an sk- key: the exit code is the reason."""
        for n, line in enumerate((
                "Error: could not read /Users/jo/Acme Files/notes.md",
                "Error: could not read ~/Acme/notes",
                "Error: could not read C:\\Acme\\notes.md",
                "Error: request failed with key abcdefghij0123456789",
                "Error: request failed with sk-ab12",
                "Error: request failed with xoxb",
                "Error: login failed, password hunter2",
                "Error: invalid token abc123",
                "Error: Bearer q1w2e3 was refused",
        )):
            name = "sweep%d" % n
            self.job(name, "--", sys.executable, "-c", "import sys; print(%r); sys.exit(4)" % line)
            self.assertEqual("it exited with code 4", self.beat_of(name)["reason"], line)

    def test_an_agent_job_never_takes_its_reason_from_its_log(self):
        log = self.tmp / "agent.log"
        log.write_text("starting\nError: the Cedar list is empty\n", encoding="utf-8")
        self.assertEqual("The Cedar list is empty", job.plain_reason(1, None, 60, None, log, 0))
        self.assertEqual("it exited with code 1", job.plain_reason(1, None, 60, None, log, 0, True))
        self.assertEqual("it stopped after 2 minutes", job.plain_reason(1, "timeout", 120, None, log, 0, True))

    def test_a_watchdog_stop_says_the_limit_in_words(self):
        self.job("slow", "--timeout", "1", "--", sys.executable, "-c", "import time; time.sleep(30)")
        self.assertEqual("it stopped after 1 seconds", self.beat_of("slow")["reason"])
        self.assertEqual("1 hour", job.words_span(3600))
        self.assertEqual("25 minutes", job.words_span(1500))

    def test_a_failed_step_names_the_step(self):
        script = self.tmp / "steps.py"
        script.write_text("import sys\nsys.path.insert(0, %r)\nimport agent\nagent.report_steps(["
                          "{'step': 'nurture', 'exit': 0}, {'step': 'recall', 'exit': 124}])\nsys.exit(1)\n" % str(JOBS))
        os.environ.pop("GARRICK_STEPS_FILE", None)
        self.job("gr-nightly", "--", sys.executable, str(script))
        self.assertEqual("Recall timed out", self.beat_of("gr-nightly")["reason"])

    def test_an_agent_job_that_recorded_no_call_says_so(self):
        r = self.job("tidy", "--agent", "--cwd", str(self.tmp), "--", sys.executable, "-c", "pass")
        self.assertEqual(0, r.returncode, r.stderr)
        self.assertTrue(json.loads((self.jobs / "tidy.heartbeat.json").read_text())["no_call"])
        self.assertIn("tidy exited 0 and recorded no assistant call", (self.jobs / "tidy.log").read_text())
        # Through agent.py, the ledger gains a line under the job's name and nothing is said.
        r = self.job("sweep", "--agent", "--cwd", str(self.tmp), "--", sys.executable, str(JOBS / "agent.py"),
                     "run", "--tier", "haiku", "--prompt", "Say hello.")
        self.assertEqual(0, r.returncode, r.stderr)
        self.assertEqual(["sweep"], [e["job"] for e in self.ledger()])
        self.assertFalse(json.loads((self.jobs / "sweep.heartbeat.json").read_text())["no_call"])
        self.assertNotIn("no assistant call", (self.jobs / "sweep.log").read_text())
        # A line another job wrote during the run does not count for this one.
        other = ("import sys; sys.path.insert(0, %r); import agent; agent.run('haiku', 'Hi.', job='other')"
                 % str(JOBS))
        self.job("brief", "--agent", "--cwd", str(self.tmp), "--", sys.executable, "-c", other)
        self.assertEqual(["sweep", "other"], [e["job"] for e in self.ledger()])
        self.assertTrue(json.loads((self.jobs / "brief.heartbeat.json").read_text())["no_call"])
        # A job without --agent, and one that failed, are not asked.
        self.job("plain", "--", sys.executable, "-c", "pass")
        self.assertFalse(json.loads((self.jobs / "plain.heartbeat.json").read_text())["no_call"])
        self.job("broke", "--agent", "--cwd", str(self.tmp), "--", sys.executable, "-c", "import sys; sys.exit(3)")
        self.assertFalse(json.loads((self.jobs / "broke.heartbeat.json").read_text())["no_call"])

    def test_check_scripts_finds_a_direct_call(self):
        direct = self.tmp / "sweep.sh"
        direct.write_text('#!/bin/sh\n# claude -p in a comment is fine\nout="$(claude -p "$(cat p.md)")"\n')
        listed = self.tmp / "brief.py"
        listed.write_text('import subprocess\nsubprocess.run(["codex", "exec", prompt])\n')
        clean = self.tmp / "tidy.sh"
        clean.write_text('#!/bin/sh\npython3 agent.py run --tier haiku --prompt-file p.md  # not claude -p\n'
                         'claude mcp list\n')
        r = self.job("check-scripts", str(direct), str(listed), str(clean), str(JOBS / "agent.py"))
        self.assertEqual(1, r.returncode, r.stderr)
        self.assertEqual(["%s:3: runs claude directly; call agent.py run instead" % direct,
                          "%s:2: runs codex directly; call agent.py run instead" % listed], r.stdout.splitlines())
        r = self.job("check-scripts", str(clean), *(str(JOBS / n) for n in ("agent.py", "job.py", "whats_open.py")))
        self.assertEqual(0, r.returncode, r.stdout)
        self.assertIn("4 files checked", r.stdout)
        # A plist is read for the scripts it runs, and for a command line that is itself the call.
        plist = self.tmp / "garrick.sweep.plist"
        plist.write_bytes(plistlib.dumps({"ProgramArguments": ["/usr/bin/python3", str(JOBS / "job.py"), "sweep",
                                                              "--agent", "--", "/bin/sh", str(direct)]}))
        bare = self.tmp / "garrick.bare.plist"
        bare.write_bytes(plistlib.dumps({"ProgramArguments": ["/usr/local/bin/claude", "-p", "Sweep."]}))
        r = self.job("check-scripts", str(plist), str(bare), str(self.tmp / "missing.sh"))
        self.assertEqual(1, r.returncode)
        self.assertIn("%s:3: runs claude directly" % direct, r.stdout)
        self.assertIn("%s: runs an assistant itself" % bare, r.stdout)
        self.assertIn("missing.sh: could not be read", r.stdout)       # unread is not clean
        self.assertEqual(agent.EXIT_USAGE, self.job("check-scripts").returncode)
        self.assertEqual(0, self.job("check-scripts", str(JOBS / "launchd" / "garrick.gr-whats-open.plist")).returncode)

    def test_status_says_which_jobs_are_running(self):
        self.job("tidy", "--", sys.executable, "-c", "import sys; sys.exit(3)")
        lock = self.jobs / "sweep.lock"
        lock.mkdir()
        (lock / "until").write_text("%d %d %d\n" % (time.time() + 600, os.getpid(), time.time()))
        r = self.job("status")
        self.assertEqual(0, r.returncode, r.stderr)
        got = json.loads(r.stdout)
        self.assertEqual(str(self.jobs), got["folder"])
        self.assertIsNone(got["assistant_lock"])
        by = {j["job"]: j for j in got["jobs"]}
        self.assertEqual(["sweep", "tidy"], sorted(by))
        self.assertTrue(by["sweep"]["running"])
        self.assertEqual(os.getpid(), by["sweep"]["lock"]["pid"])
        self.assertFalse(by["tidy"]["running"])
        self.assertEqual(3, by["tidy"]["heartbeat"]["exit"])
        self.assertEqual(3, by["tidy"]["failing"]["exit"])
        self.assertEqual(["tidy"], [j["job"] for j in json.loads(self.job("status", "tidy").stdout)["jobs"]])
        self.assertEqual(agent.EXIT_USAGE, self.job("status", "../x").returncode)

    def test_a_lock_whose_holder_has_gone_is_taken_over(self):
        gone = subprocess.Popen([sys.executable, "-c", "pass"])
        gone.wait()
        self.jobs.mkdir(parents=True)
        lock = self.jobs / "tidy.lock"
        lock.mkdir()
        (lock / "until").write_text("%d %d %d\n" % (time.time() + 3600, gone.pid, time.time()))
        self.assertIsNone(job.lock_state(lock))
        self.assertEqual(0, self.job("tidy", "--", sys.executable, "-c", "print('ran')").returncode)
        self.assertIn("ran", (self.jobs / "tidy.log").read_text())

    def test_an_env_file_reaches_the_job_but_not_the_log(self):
        envfile = self.tmp / "jobs.env"
        envfile.write_text("# for the jobs\nexport GREETING='hello there'\nPLAIN=yes\nnot a setting\n")
        envfile.chmod(0o600)
        script = "import os; print('got', os.environ['GREETING'], os.environ['PLAIN'])"
        r = self.job("tidy", "--", sys.executable, "-c", script, env={"GARRICK_ENV_FILE": str(envfile)})
        self.assertEqual(0, r.returncode, r.stderr)
        log = (self.jobs / "tidy.log").read_text()
        self.assertIn("job: read GREETING, PLAIN from", log)
        self.assertIn("got hello there yes", log)                       # the job's own output, not job.py's
        self.assertEqual(1, log.count("hello there"))
        self.assertNotIn("other users", log)
        envfile.chmod(0o644)
        self.job("tidy", "--", sys.executable, "-c", "pass", env={"GARRICK_ENV_FILE": str(envfile)})
        self.assertIn("other users", (self.jobs / "tidy.log").read_text())
        r = self.job("tidy", "--", sys.executable, "-c", "pass", env={"GARRICK_ENV_FILE": str(self.tmp / "none")})
        self.assertEqual(0, r.returncode)
        self.assertIn("could not be read", (self.jobs / "tidy.log").read_text())

    def test_a_sign_in_check_without_an_answer_runs_the_job(self):
        out = self.tmp / "ran.txt"
        with mock.patch.object(job.agent, "login_state", return_value=None):
            code = job.main(["tidy", "--agent", "--cwd", str(self.tmp), "--", sys.executable, "-c",
                             "open(%r, 'w').write('ran')" % str(out)])
        self.assertEqual(0, code)
        self.assertTrue(out.exists())
        self.assertIn("did not answer the sign-in check", (self.jobs / "tidy.log").read_text())


# A command that starts a process of its own, says both pids in a file, and waits.
SLEEPER = r'''
import os, subprocess, sys, time
kid = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"])
with open(sys.argv[1] + ".tmp", "w") as f:
    f.write("%d %d" % (os.getpid(), kid.pid))
os.rename(sys.argv[1] + ".tmp", sys.argv[1])
time.sleep(120)
'''


HELD = r'''
import os, sys, time
started, release = sys.argv[1], sys.argv[2]
with open(started + ".tmp", "w") as f:
    f.write(str(os.getsid(0)))
os.rename(started + ".tmp", started)
deadline = time.time() + 300                # only so a test that died cannot leave it running for ever
while not os.path.exists(release) and time.time() < deadline:
    time.sleep(0.05)
'''


def gone(pid, within=10.0):
    """Whether `pid` has gone, waiting up to `within` seconds for it to."""
    deadline = time.time() + within
    while time.time() < deadline:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return True
        except PermissionError:
            return True
        time.sleep(0.1)
    return False


class StopAndLockTest(FakeAssistants):
    """job.py stopped mid-run, killed outright, or caught by a sleeping Mac."""

    def job(self, *args, env=None):
        return subprocess.run([sys.executable, str(JOBS / "job.py")] + list(args),
                              env=dict(os.environ, **(env or {})), capture_output=True, text=True)

    def start_sleeper(self, name, *flags):
        """job.py running SLEEPER, and the pids of its command and the command's own child."""
        script = self.tmp / "sleeper.py"
        script.write_text(SLEEPER, encoding="utf-8")
        pids = self.tmp / ("%s.pids" % name)
        proc = subprocess.Popen([sys.executable, str(JOBS / "job.py"), name] + list(flags)
                                + ["--cwd", str(self.tmp), "--", sys.executable, str(script), str(pids)],
                                env=dict(os.environ), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(lambda: proc.poll() is None and proc.kill())
        deadline = time.time() + 30
        while not pids.exists():
            self.assertLess(time.time(), deadline, "the command never started")
            time.sleep(0.1)
        command, child = (int(w) for w in pids.read_text().split())
        self.addCleanup(self.kill_group, command)
        self.addCleanup(self.kill_pid, child)
        return proc, command, child

    @staticmethod
    def kill_group(group):
        try:
            os.killpg(group, 9)
        except OSError:
            pass

    @staticmethod
    def kill_pid(pid):
        try:
            os.kill(pid, 9)
        except OSError:
            pass

    def live_process(self, new_group=False):
        proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"],
                                start_new_session=new_group)
        self.addCleanup(lambda: (proc.kill(), proc.wait()))
        return proc

    def dead_pid(self):
        proc = subprocess.Popen([sys.executable, "-c", "pass"])
        proc.wait()
        return proc.pid

    def test_a_stopped_run_stops_its_command_and_lets_go(self):
        # launchctl bootout sends SIGTERM to job.py alone: the command, in a session of its own, must go too.
        proc, command, child = self.start_sleeper("sweep", "--agent")
        self.assertTrue((self.jobs / "agent.lock").exists())
        proc.send_signal(signal.SIGTERM)
        self.assertEqual(143, proc.wait(timeout=30))
        self.assertTrue(gone(command), "the command outlived job.py")
        self.assertTrue(gone(child), "the command's own child outlived job.py")
        self.assertFalse((self.jobs / "sweep.lock").exists())
        self.assertFalse((self.jobs / "agent.lock").exists())
        beat = json.loads((self.jobs / "sweep.heartbeat.json").read_text())
        self.assertEqual((143, False), (beat["exit"], beat["ok"]))
        self.assertIn("was stopped by SIGTERM", beat["reason"])
        self.assertEqual([("sweep", "143")], [(m.group(2), m.group(3))
                                              for m in LOGLINE.finditer((self.jobs / "sweep.log").read_text())])
        self.assertFalse((self.jobs / "sweep.alert.json").exists())     # a stop is no failure to notify

    def held_run(self, name, *flags, ignore_hup=False):
        """job.py running a command that has started and waits to be released,
        so the run is still going whatever the machine is doing; with
        `ignore_hup`, started as `nohup` starts it. Returns the run, the
        command's session, and the file that releases it."""
        started = self.tmp / ("%s.started" % name)
        release = self.tmp / ("%s.release" % name)
        script = self.tmp / ("%s.held.py" % name)
        script.write_text(HELD, encoding="utf-8")
        argv = ([sys.executable, str(JOBS / "job.py"), name] + list(flags)
                + ["--cwd", str(self.tmp), "--", sys.executable, str(script), str(started), str(release)])
        hup = (lambda: signal.signal(signal.SIGHUP, signal.SIG_IGN)) if ignore_hup else None
        proc = subprocess.Popen(argv, env=dict(os.environ), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, preexec_fn=hup)
        self.addCleanup(lambda: proc.poll() is None and (proc.kill(), proc.wait()))
        self.wait_for(started)
        session = int(started.read_text())
        self.addCleanup(self.kill_group, session)        # in a session of its own, so job.py's end does not take it
        return proc, session, release

    def wait_for(self, path, within=30):
        deadline = time.time() + within
        while not path.exists() or not path.read_text():
            self.assertLess(time.time(), deadline, "%s never came" % path.name)
            time.sleep(0.05)

    def test_a_run_under_nohup_outlives_a_hangup(self):
        # A session hook starts a job with nohup; the hook's end sends SIGHUP, which nohup ignores and so must job.py.
        proc, command, release = self.held_run("sweep", ignore_hup=True)
        proc.send_signal(signal.SIGHUP)
        # The command is waiting to be released, so a run that is gone now was stopped by the hangup.
        # One that heeded it but is slow to go is caught below: it ends 129, not 0.
        with self.assertRaises(subprocess.TimeoutExpired, msg="the hangup stopped a run under nohup"):
            proc.wait(timeout=2)
        release.write_text("go")
        self.assertEqual(0, proc.wait(timeout=30))
        beat = json.loads((self.jobs / "sweep.heartbeat.json").read_text())
        self.assertEqual((0, True, None), (beat["exit"], beat["ok"], beat["reason"]))
        self.assertEqual([("sweep", "0")], [(m.group(2), m.group(3)) for m in LOGLINE.finditer((self.jobs / "sweep.log").read_text())])

    def test_a_hangup_still_stops_a_run_that_heeds_it(self):
        proc, command, release = self.held_run("sweep")
        proc.send_signal(signal.SIGHUP)                             # the command is waiting: only the signal can end it
        self.assertEqual(129, proc.wait(timeout=30))
        self.assertIn("was stopped by SIGHUP", json.loads((self.jobs / "sweep.heartbeat.json").read_text())["reason"])
        self.assertTrue(gone(command), "the command outlived the hangup")

    def test_detach_runs_on_in_a_session_of_its_own(self):
        r = subprocess.run([sys.executable, str(JOBS / "job.py"), "sweep", "--detach", "--cwd", str(self.tmp), "--",
                            sys.executable, "-c", "import os; open('session', 'w').write(str(os.getsid(0)))"],
                           env=dict(os.environ), capture_output=True, text=True, timeout=30)
        self.assertEqual((0, ""), (r.returncode, r.stderr))                    # back at once, nothing said
        beat = self.jobs / "sweep.heartbeat.json"
        self.wait_for(beat)
        self.assertEqual(0, json.loads(beat.read_text())["exit"])
        self.assertNotEqual(os.getsid(0), int((self.tmp / "session").read_text()))   # not the starter's session
        self.assertNotIn("--detach", (self.jobs / "sweep.log").read_text())
        self.assertEqual(64, self.job("bad name!", "--detach", "--", "true").returncode)   # a mistake is said before it goes

    def test_a_command_left_behind_by_a_killed_job_py_still_holds_the_lock(self):
        proc, command, child = self.start_sleeper("sweep", "--agent")
        proc.kill()                                                    # no handler runs for SIGKILL
        proc.wait(timeout=30)
        self.assertFalse(gone(command, within=0.5))                    # the command runs on, with no watchdog
        r = self.job("sweep", "--", sys.executable, "-c", "print('second copy')")
        self.assertEqual(75, r.returncode)
        log = (self.jobs / "sweep.log").read_text()
        self.assertNotIn("second copy", log)
        self.assertIn("skipped: the previous run's command, process group %d, is still going" % command, log)
        # The shared lock stands as well: no second assistant beside the one still running.
        r = self.job("brief", "--agent", "--timeout", "1", "--cwd", str(self.tmp), "--",
                     sys.executable, "-c", "print('second assistant')")
        self.assertEqual(75, r.returncode)
        self.assertTrue(json.loads(self.job("status", "sweep").stdout)["jobs"][0]["running"])
        self.kill_group(command)
        self.kill_pid(child)
        self.assertTrue(gone(command))
        self.assertEqual(0, self.job("sweep", "--", sys.executable, "-c", "pass").returncode)

    def test_a_command_left_behind_past_its_time_is_stopped(self):
        left = self.live_process(new_group=True)
        self.jobs.mkdir(parents=True)
        lock = self.jobs / "tidy.lock"
        lock.mkdir()
        now = time.time()
        (lock / "until").write_text("%d %d %d %d %d\n" % (now - 60, self.dead_pid(), now - 3600, left.pid, now))
        r = self.job("tidy", "--", sys.executable, "-c", "print('ran')")
        self.assertEqual(0, r.returncode, r.stderr)
        self.assertIsNotNone(left.poll())
        log = (self.jobs / "tidy.log").read_text()
        self.assertIn("stopped process group %d" % left.pid, log)
        self.assertIn("ran", log)

    def test_a_lock_outlives_its_time_while_its_holder_lives(self):
        # The Mac slept through the run: the clock says the lock is old, but the run that holds it is still going.
        holder = self.live_process()
        self.jobs.mkdir(parents=True)
        lock = self.jobs / "tidy.lock"
        lock.mkdir()
        (lock / "until").write_text("%d %d %d\n" % (time.time() - 3600, holder.pid, time.time()))
        r = self.job("tidy", "--", sys.executable, "-c", "print('ran')")
        self.assertEqual(75, r.returncode)
        self.assertNotIn("ran", (self.jobs / "tidy.log").read_text())
        self.assertIsNotNone(job.lock_state(lock))

    def test_a_pid_now_used_by_another_process_holds_nothing(self):
        later = self.live_process()                                     # started after the lock's record says
        self.jobs.mkdir(parents=True)
        lock = self.jobs / "tidy.lock"
        lock.mkdir()
        (lock / "until").write_text("%d %d %d\n" % (time.time() + 3600, later.pid, time.time() - 3600))
        self.assertIsNone(job.lock_state(lock))
        self.assertEqual(0, self.job("tidy", "--", sys.executable, "-c", "pass").returncode)
        self.assertIsNone(later.poll())                                 # and is left alone

    def test_a_timeout_of_zero_or_less(self):
        for given in ("0", "-5", "nan"):
            r = self.job("tidy", "--timeout", given, "--", sys.executable, "-c", "print('ran')")
            self.assertEqual(agent.EXIT_USAGE, r.returncode, given)
            self.assertIn("--timeout", r.stderr)
        self.assertFalse((self.jobs / "tidy.log").exists())
        r = self.job("tidy", "--", sys.executable, "-c", "print('ran')", env={"GARRICK_JOB_TIMEOUT": "0"})
        self.assertEqual(0, r.returncode, r.stderr)
        log = (self.jobs / "tidy.log").read_text()
        self.assertIn("job: GARRICK_JOB_TIMEOUT is '0', not a number of seconds above zero; using 1500", log)
        self.assertIn("ran", log)

    def test_the_env_file_can_hold_every_setting(self):
        elsewhere = self.tmp / "other-jobs"
        envfile = self.tmp / "jobs.env"
        envfile.write_text("GARRICK_JOBS_DIR=%s\nGARRICK_QUIET_EXITS=5\nGARRICK_JOB_TIMEOUT=1\n" % elsewhere)
        envfile.chmod(0o600)
        r = self.job("tidy", "--", sys.executable, "-c", "import sys; sys.exit(5)",
                     env={"GARRICK_ENV_FILE": str(envfile)})
        self.assertEqual(5, r.returncode)
        beat = json.loads((elsewhere / "tidy.heartbeat.json").read_text())
        self.assertTrue(beat["quiet"])
        self.assertIn("job: read GARRICK_JOBS_DIR, GARRICK_JOB_TIMEOUT, GARRICK_QUIET_EXITS from",
                      (elsewhere / "tidy.log").read_text())
        self.assertFalse((self.jobs / "tidy.log").exists())
        started = time.time()
        r = self.job("slow", "--", sys.executable, "-c", "import time; time.sleep(30)",
                     env={"GARRICK_ENV_FILE": str(envfile)})
        self.assertEqual(124, r.returncode)
        self.assertLess(time.time() - started, 20)


class GarrickPrefixTest(FakeAssistants):
    """#275: Garrick's own jobs run as gr-…, and a job of the user's under
    that prefix still runs, with a line saying whose the prefix is."""

    def job(self, *args):
        return subprocess.run([sys.executable, str(JOBS / "job.py")] + list(args), capture_output=True, text=True)

    def test_every_shipped_job_runs_under_its_label_and_the_prefix(self):
        plists = sorted((JOBS / "launchd").glob("*.plist"))
        self.assertEqual(["garrick.gr-backup.plist", "garrick.gr-fetch.plist", "garrick.gr-nightly.plist", "garrick.gr-notes.plist",
                          "garrick.gr-reading-sweep.plist", "garrick.gr-sessions.plist", "garrick.gr-telegram.plist", "garrick.gr-todo-sweep.plist",
                          "garrick.gr-whats-open.plist"], [p.name for p in plists])
        # The Telegram receiver is a service, not a timed job (#570): it keeps itself alive and is not run through job.py.
        service = plistlib.loads((JOBS / "launchd" / "garrick.gr-telegram.plist").read_bytes())
        self.assertEqual((True, "garrick.gr-telegram"), (service["KeepAlive"], service["Label"]))
        self.assertNotIn("/Users/<you>/Garrick/System/jobs/job.py", service["ProgramArguments"])
        for path in [p for p in plists if p.name != "garrick.gr-telegram.plist"]:
            with self.subTest(path.name):
                plist = plistlib.loads(path.read_bytes())
                args = plist["ProgramArguments"]
                name = args[args.index("/Users/<you>/Garrick/System/jobs/job.py") + 1]
                self.assertEqual("garrick." + name, plist["Label"])          # the label and the name, one from the other
                self.assertEqual(path.stem, plist["Label"])
                self.assertIn(name, agent.GARRICK_JOBS)
                self.assertIsNone(agent.prefix_note(name))
                for key in ("StandardOutPath", "StandardErrorPath"):
                    self.assertTrue(plist[key].endswith("/garrick-jobs/%s.launchd.log" % name))
                self.assertTrue(plist["EnvironmentVariables"]["GARRICK_ABOUT"].strip())
        self.assertEqual(set(agent.GARRICK_JOBS), set(agent.RENAMED.values()) | set(agent.NEW_JOBS))
        self.assertEqual({"gr-nightly"}, set(agent.RETIRED.values()))

    def test_a_job_of_yours_with_the_prefix_runs_and_is_told(self):
        r = self.job("gr-mine", "--", sys.executable, "-c", "pass")
        self.assertEqual(0, r.returncode)
        self.assertIn("gr-mine starts with gr-, which marks Garrick's own jobs", r.stderr)
        self.assertIn("gr-mine starts with gr-", (self.jobs / "gr-mine.log").read_text())
        r = self.job("gr-backup", "--", sys.executable, "-c", "pass")
        self.assertEqual(("", 0), (r.stderr, r.returncode))                  # Garrick's own: nothing said
        self.assertNotIn("starts with gr-", (self.jobs / "gr-backup.log").read_text())

    def test_a_renamed_plist_records_the_rename_in_the_heartbeat(self):
        env = dict(os.environ, GARRICK_RENAMED_FROM="backup")
        run = lambda name: subprocess.run([sys.executable, str(JOBS / "job.py"), name, "--", sys.executable, "-c", "pass"],
                                          env=env, capture_output=True, text=True)
        self.assertEqual(0, run("gr-backup").returncode)
        first = json.loads((self.jobs / "gr-backup.heartbeat.json").read_text())
        self.assertEqual("backup", first["renamed_from"])
        self.assertEqual(0, run("gr-backup").returncode)
        again = json.loads((self.jobs / "gr-backup.heartbeat.json").read_text())
        self.assertEqual(first["renamed_at"], again["renamed_at"])                    # the first run under the name, kept
        self.assertEqual(0, run("gr-nightly").returncode)                              # backup is not gr-nightly's old name
        self.assertNotIn("renamed_from", json.loads((self.jobs / "gr-nightly.heartbeat.json").read_text()))

    def test_status_folds_only_garricks_runs_from_before_the_rename(self):
        self.jobs.mkdir()
        old = {"job": "backup", "finished": "2026-10-30 23:30:05", "finished_ts": 1000.0, "exit": 0}
        (self.jobs / "backup.heartbeat.json").write_text(json.dumps(old))
        (self.jobs / "backup.log").write_text("===== 2026-10-30 23:30:05  backup  exit 0  (3s) =====\n")
        new = dict(old, job="gr-backup", finished_ts=2000.0)
        (self.jobs / "gr-backup.heartbeat.json").write_text(json.dumps(new))
        (self.jobs / "gr-backup.log").write_text("")
        # A gr-backup that never recorded a rename: the two stay apart, as a job of yours called backup would.
        self.assertEqual(["backup", "gr-backup"], [j["job"] for j in job.status(self.jobs)["jobs"]])
        (self.jobs / "gr-backup.heartbeat.json").write_text(json.dumps(dict(new, renamed_from="backup", renamed_at=1500.0)))
        jobs = job.status(self.jobs)["jobs"]
        self.assertEqual(["gr-backup"], [j["job"] for j in jobs])                          # one row, under the new name
        self.assertEqual(("gr-backup", ["backup"]), (jobs[0]["heartbeat"]["job"], jobs[0]["renamed_from"]))
        # A run under the old name after the rename is not Garrick's: it keeps its own row, failing as it is.
        (self.jobs / "backup.heartbeat.json").write_text(json.dumps(dict(old, finished_ts=3000.0, exit=1)))
        jobs = {j["job"]: j for j in job.status(self.jobs)["jobs"]}
        self.assertEqual(["backup", "gr-backup"], sorted(jobs))
        self.assertEqual((1, "gr-backup"), (jobs["backup"]["heartbeat"]["exit"], jobs["gr-backup"]["heartbeat"]["job"]))


class NightlyRecallStep(unittest.TestCase):
    """#558: the recall step gives its extract a time budget shorter than the step's limit, and a partial run is not a failure."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(self.tmp, ignore_errors=True))
        self.ws = build_workspace(self.tmp / "ws")
        (self.ws / "System" / "tools").mkdir(parents=True, exist_ok=True)
        (self.ws / "System" / "tools" / "recall.py").write_text("")
        self.args = nightly.argparse.Namespace(scope=[], digest=False, also=[], moved=[])

    def test_the_extract_stops_before_the_step_does(self):
        cmd = next(c for step, c, why in nightly.steps(self.ws, self.args) if step == "recall")
        self.assertEqual(["nightly", "--limit", str(nightly.LIMITS["recall"] - nightly.RECALL_BUILD)], cmd[-3:])
        self.assertGreater(nightly.LIMITS["recall"], nightly.RECALL_BUILD)

    def run_with(self, code, tail):
        reports = []
        only = [("recall", ["x"], "")]
        out = io.StringIO()
        with mock.patch.object(nightly, "steps", return_value=only), mock.patch.object(nightly, "release_check"), \
                mock.patch.object(nightly, "run_step", return_value=(code, tail, 5.0)), \
                mock.patch.object(nightly.agent, "report_steps", side_effect=lambda d: reports.append(json.loads(json.dumps(d)))), \
                contextlib.redirect_stdout(out):
            result = nightly.run_steps(self.ws, self.args)
        return result, out.getvalue(), reports[-1]

    def test_a_partial_run_is_not_a_failure_and_the_log_says_partial(self):
        result, log, steps = self.run_with(0, ["sessions written: 40; placed nowhere: 2; partial, 40 written, the rest next night", "built: Work"])
        self.assertEqual(0, result)
        self.assertIn("nightly: recall exit 0 (5s), partial, 40 written, the rest next night", log)
        self.assertIn("nightly: recall partial", log)
        self.assertEqual("partial, 40 written", steps[0]["partial"])

    def test_a_run_that_wrote_nothing_at_its_limit_still_fails(self):
        result, log, steps = self.run_with(124, ["sessions written: 0; placed nowhere: 0; stopped at its limit with nothing written"])
        self.assertEqual(1, result)
        self.assertIn("nightly: recall exit 124", log)
        self.assertNotIn("partial", log)

    def test_an_ordinary_run_says_nothing_of_partial(self):
        result, log, steps = self.run_with(0, ["sessions written: 3; placed nowhere: 0"])
        self.assertEqual((0, "nightly: recall exit 0 (5s)"), (result, [l for l in log.splitlines() if "exit 0" in l][0]))
        self.assertNotIn("partial", steps[0])


class NightlyOnly(unittest.TestCase):
    """#974: --only STEP runs those steps alone, without the release check, for a second computer's `gr-sessions` job."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.ws = build_workspace(self.tmp / "ws")
        shutil.rmtree(self.ws / "System" / "tools", ignore_errors=True)
        shutil.copytree(REPO / "template" / "System" / "tools", self.ws / "System" / "tools")

    def only(self, *names, run=None):
        args = []
        for n in names:
            args += ["--only", n]
        ran, checked = [], []
        with mock.patch.object(nightly, "release_check", side_effect=lambda ws: checked.append(ws)), \
                mock.patch.object(nightly, "run_step", side_effect=run or (lambda cmd, cwd, limit: (ran.append(cmd), (0, [], 1.0))[1])), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as err:
            code = nightly.main(["--workspace", str(self.ws)] + args)
        return code, ran, checked, err.getvalue()

    def test_two_steps_run_in_the_usual_order_with_no_release_check(self):
        steps_file = self.tmp / "steps.json"
        with mock.patch.dict(os.environ, {"GARRICK_STEPS_FILE": str(steps_file)}):
            code, ran, checked, _ = self.only("recall", "effort")
        self.assertEqual(0, code)
        self.assertEqual(["effort.py", "recall.py"], [Path(c[1]).name for c in ran])
        self.assertEqual([], checked)
        self.assertEqual(["effort", "recall"], [d["step"] for d in json.loads(steps_file.read_text())])

    def test_an_unknown_step_is_a_usage_error_and_runs_nothing(self):
        code, ran, checked, err = self.only("effort", "efort")
        self.assertEqual(agent.EXIT_USAGE, code)
        self.assertEqual(([], []), (ran, checked))
        self.assertIn("efort", err)

    def test_the_step_names_are_the_steps_in_order(self):
        args = nightly.argparse.Namespace(scope=[], digest=False, also=[], moved=[])
        self.assertEqual(list(nightly.STEPS), [step for step, _, _ in nightly.steps(self.ws, args)])

    def test_the_sessions_job_keeps_every_earlier_day_and_session(self):
        record = self.ws / "System" / "generated" / "effort.jsonl"
        old = self.ws / "Zones" / "Work" / ".sessions" / "260101-old.md"
        home = self.tmp / "home"
        home.mkdir()
        record.parent.mkdir(parents=True, exist_ok=True)
        record.write_text('{"d": "2026-01-01", "p": "Zones/Work", "s": "claude", "m": 5}\n')
        old.parent.mkdir(parents=True, exist_ok=True)
        old.write_text("an earlier session\n")
        env = dict(os.environ, HOME=str(home), CLAUDE_CONFIG_DIR=str(home / ".claude"), CODEX_HOME=str(home / ".codex"),
                   GARRICK_JOBS_DIR=str(self.tmp / "jobs"))
        before = record.read_text()
        for _ in range(2):
            r = subprocess.run([sys.executable, str(JOBS / "nightly.py"), "--workspace", str(self.ws), "--only", "effort", "--only", "recall"],
                               env=env, capture_output=True, text=True, timeout=120)
            self.assertEqual(0, r.returncode, r.stdout + r.stderr)
        self.assertIn(before.strip(), record.read_text())
        self.assertEqual("an earlier session\n", old.read_text())

    def test_the_shipped_plist_runs_the_two_steps_under_garricks_name(self):
        plist = plistlib.loads((JOBS / "launchd" / "garrick.gr-sessions.plist").read_bytes())
        args = plist["ProgramArguments"]
        self.assertEqual(["--only", "effort", "--only", "recall"], args[-4:])
        self.assertEqual("Session history", plist["EnvironmentVariables"]["GARRICK_JOB_TITLE"])
        self.assertTrue(plist["EnvironmentVariables"]["GARRICK_ABOUT"].strip())
        self.assertLess(nightly.LIMITS["effort"] + nightly.LIMITS["recall"], int(args[args.index("--timeout") + 1]))


class NightlyHooksStep(unittest.TestCase):
    """#550: the nightly run installs a wall check a repository lacks, and a hook of the user's own is left alone."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(self.tmp, ignore_errors=True))
        self.ws = build_workspace(self.tmp / "ws")
        shutil_copy = __import__("shutil").copy
        tools = self.ws / "System" / "tools"
        tools.mkdir(parents=True, exist_ok=True)
        for f in (REPO / "template" / "System" / "tools").glob("*.py"):
            shutil_copy(f, tools / f.name)
        for z in ("Work", "Personal"):
            subprocess.run(["git", "-C", str(self.ws / "Zones" / z), "init", "-q"], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(self.ws / "Wikis"), "init", "-q"], check=True, capture_output=True)

    def hooks(self, repo):
        return self.ws / repo / ".git" / "hooks"

    def test_the_hooks_step_is_the_first_step_and_is_skipped_without_check_py(self):
        args = nightly.argparse.Namespace(scope=[], digest=False, also=[], moved=[])
        names = [step for step, cmd, why in nightly.steps(self.ws, args)]
        self.assertEqual(["hooks", "nurture", "answers", "tidy", "effort", "recall", "nightly.local", "status"], names)
        (self.ws / "System" / "tools" / "check.py").unlink()
        self.assertEqual("no System/tools/check.py", nightly.steps(self.ws, args)[0][2])

    def test_a_missing_hook_is_installed(self):
        (self.hooks("Zones/Work") / "post-merge").unlink()
        self.assertEqual(0, nightly.install_hooks_step(self.ws))
        for z in ("Zones/Work", "Zones/Personal", "Wikis"):
            for name in ("pre-commit", "pre-merge-commit", "post-merge", "post-rewrite"):
                path = self.hooks(z) / name
                self.assertTrue(path.is_file() and os.access(path, os.X_OK), "%s %s" % (z, name))

    def test_a_hook_of_the_users_own_is_left_alone_and_is_no_fault_of_the_night(self):
        mine = self.hooks("Zones/Personal") / "pre-commit"
        mine.write_text("#!/bin/sh\necho mine\n")
        with mock.patch("sys.stdout", new_callable=io.StringIO), mock.patch("sys.stderr", new_callable=io.StringIO):
            self.assertEqual(0, nightly.install_hooks_step(self.ws))
        self.assertEqual("#!/bin/sh\necho mine\n", mine.read_text())
        self.assertTrue((self.hooks("Zones/Work") / "pre-commit").is_file())


class NightlyTest(FakeAssistants):
    """#276: one nightly job, four steps, each run whatever the one before
    did; the exit is the worst, and the heartbeat says which step failed."""

    def setUp(self):
        super().setUp()
        self.ws = self.tmp / "ws"
        (self.ws / "System" / "jobs").mkdir(parents=True)
        self.status_dir = self.tmp / "status"
        self.status_dir.mkdir()
        self.record = self.tmp / "ran.txt"
        self.nurture = self.fake(self.tmp / "nurture_sweep.py", "nurture")
        self.fake(self.status_dir / "effort.py", "effort")
        self.fake(self.status_dir / "status.py", "status")
        self.steps_file = self.tmp / "steps.json"
        for patch in (mock.patch.object(nightly, "NURTURE", self.nurture),
                      mock.patch.object(nightly, "STATUS", self.status_dir),
                      mock.patch.dict(os.environ, {"GARRICK_STEPS_FILE": str(self.steps_file)})):
            patch.start()
            self.addCleanup(patch.stop)

    def fake(self, path, step, code=0):
        """A step that records it ran, with its arguments, and exits `code`."""
        path.write_text("import sys\nopen(%r, 'a').write(%r + ' ' + ' '.join(sys.argv[1:]) + '\\n')\n"
                        "print('%s did its part')\nsys.exit(%d)\n" % (str(self.record), step, step, code))
        return path

    def local(self, code=0, executable=True):
        path = self.ws / "System" / "jobs" / "nightly.local"
        path.write_text("#!/bin/sh\necho 'nightly.local' \"$@\" >> %s\necho 'my check found 2'\nexit %d\n"
                        % (self.record, code))
        path.chmod(0o755 if executable else 0o644)

    def ran(self):
        return [line.split()[0] for line in self.record.read_text().splitlines()] if self.record.exists() else []

    def steps(self):
        return {s["step"]: s for s in json.loads(self.steps_file.read_text())}

    def run_nightly(self, *extra):
        return nightly.main(["--workspace", str(self.ws), "--digest", "--scope", "Zones/Work",
                             "--also", "/old/ws", "--moved", "Zones/Work/A=Zones/Work/B"] + list(extra))

    def test_the_four_steps_run_in_order_with_their_flags(self):
        self.local()
        self.assertEqual(0, self.run_nightly())
        self.assertEqual(["nurture", "effort", "nightly.local", "status"], self.ran())
        lines = self.record.read_text().splitlines()
        self.assertEqual("nurture --workspace %s --scope Zones/Work --digest" % self.ws.resolve(), lines[0])
        self.assertEqual("effort --workspace %s --record --also /old/ws --moved Zones/Work/A=Zones/Work/B"
                         % self.ws.resolve(), lines[1])
        self.assertEqual("status --workspace %s --same-flags" % self.ws.resolve(), lines[3])  # the duties, with the kept --no-graph (M2)
        steps = self.steps()
        self.assertEqual(["my check found 2"], steps["nightly.local"]["tail"])
        self.assertEqual({0}, {s["exit"] for s in steps.values()})

    def test_the_tidy_step_gets_what_the_steps_before_it_left_and_is_skipped_when_that_is_too_little(self):
        """#970: `tidy` runs after `answers` with a limit of its own only for this night, also with --only; with no time left it is skipped,
        which is no fault, and the steps after it run."""
        (self.status_dir / "finding_queue.py").write_text("")
        for extra, ran in ((), ["nurture", "tidy", "effort", "status"]), (("--only", "tidy"), ["tidy"]):
            with self.subTest(extra), mock.patch.object(nightly, "TIDY", self.fake(self.tmp / "tidy.py", "tidy")):
                self.record.unlink(missing_ok=True)
                self.assertEqual(0, self.run_nightly(*extra))
                self.assertEqual(ran, self.ran())
                line = next(x for x in self.record.read_text().splitlines() if x.startswith("tidy"))
                self.assertEqual("tidy --workspace %s --limit %d" % (self.ws.resolve(), nightly.TIDY_MOST - nightly.TIDY_STOP), line)
        with mock.patch.object(nightly, "TIDY", self.fake(self.tmp / "tidy.py", "tidy")), mock.patch.object(nightly, "tidy_seconds", return_value=100):
            self.record.unlink()
            self.assertEqual(0, self.run_nightly())
            self.assertEqual(["nurture", "effort", "status"], self.ran())
            self.assertEqual("the steps before it left no time", self.steps()["tidy"]["skipped"])

    def test_each_step_failing_alone_leaves_the_others_to_run(self):
        for failing, code in (("nurture", 1), ("effort", 2), ("nightly.local", 3), ("status", 4)):
            with self.subTest(failing):
                self.record.unlink(missing_ok=True)
                self.fake(self.nurture, "nurture", code if failing == "nurture" else 0)
                self.fake(self.status_dir / "effort.py", "effort", code if failing == "effort" else 0)
                self.fake(self.status_dir / "status.py", "status", code if failing == "status" else 0)
                self.local(code if failing == "nightly.local" else 0)
                self.assertEqual(1, self.run_nightly())                                  # its own code is in the steps
                self.assertEqual(["nurture", "effort", "nightly.local", "status"], self.ran())
                self.assertEqual({failing: code}, {k: s["exit"] for k, s in self.steps().items() if s["exit"]})

    def test_any_failed_step_exits_1_whatever_its_code(self):
        """75 is a skip to job.py and 8 a spending cap: a step's own code never
        speaks for the job."""
        for code in (75, 8, 6, 143):
            with self.subTest(code):
                self.fake(self.nurture, "nurture", 1)
                self.local(code)
                self.assertEqual(1, self.run_nightly())
                self.assertEqual({"nurture": 1, "nightly.local": code},
                                 {k: s["exit"] for k, s in self.steps().items() if s["exit"]})

    def test_without_nightly_local_the_step_is_skipped_and_no_fault(self):
        self.assertEqual(0, self.run_nightly())
        self.assertEqual(["nurture", "effort", "status"], self.ran())
        self.assertEqual({"step": "nightly.local", "exit": 0, "skipped": "none"}, self.steps()["nightly.local"])
        self.local(executable=False)                                    # there, but not executable: skipped, said why
        self.assertEqual(0, self.run_nightly())
        self.assertEqual("not executable (chmod +x %s)" % (self.ws.resolve() / "System" / "jobs" / "nightly.local"),
                         self.steps()["nightly.local"]["skipped"])

    def test_a_step_that_hangs_is_stopped_with_all_it_started_and_the_rest_run(self):
        """The step's whole group goes at its limit: a child it started, as
        nurture starts git, does not go on outside the job's lock."""
        late = self.tmp / "grandchild-wrote"
        self.nurture.write_text(
            "import subprocess, sys, time\n"
            "late = %r\n"
            "subprocess.Popen([sys.executable, '-c', 'import sys, time; time.sleep(3); open(sys.argv[1], \"w\").write(\"x\")', late])\n"
            "print('nurture started its child', flush=True)\n"
            "print('a warning on stderr', file=sys.stderr, flush=True)\n"
            "time.sleep(30)\n" % str(late))
        with mock.patch.dict(nightly.LIMITS, {"nurture": 1}), mock.patch.object(nightly, "GRACE", 1):
            self.assertEqual(1, self.run_nightly())
        self.assertEqual(["effort", "status"], self.ran())
        step = self.steps()["nurture"]
        self.assertEqual(nightly.EXIT_TIMEOUT, step["exit"])
        self.assertEqual(["nurture started its child", "a warning on stderr", "stopped after 1s, with everything it started"],
                         step["tail"])                                       # stderr kept on a timeout
        time.sleep(4)
        self.assertFalse(late.exists())                                      # the child was stopped with it

    def start_stubborn_nightly(self):
        """nightly.py started as job.py starts a command, its first step one
        that ignores SIGTERM; (the process, the step's pid) once it runs."""
        pidfile = self.tmp / "step.pid"
        self.nurture.write_text("import os, signal, time\nsignal.signal(signal.SIGTERM, signal.SIG_IGN)\n"
                                "open(%r, 'w').write(str(os.getpid()))\ntime.sleep(60)\n" % str(pidfile))
        runner = self.tmp / "run_nightly.py"
        runner.write_text("import sys\nfrom pathlib import Path\nsys.path.insert(0, %r)\nimport nightly\n"
                          "nightly.NURTURE = Path(%r)\nnightly.STATUS = Path(%r)\n"
                          "sys.exit(nightly.main(['--workspace', %r]))\n"
                          % (str(JOBS), str(self.nurture), str(self.status_dir), str(self.ws)))
        proc = subprocess.Popen([sys.executable, str(runner)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                stdin=subprocess.DEVNULL, start_new_session=True)
        self.addCleanup(lambda: proc.poll() is None and proc.kill())
        for _ in range(100):
            if pidfile.exists() and pidfile.read_text():
                break
            time.sleep(0.1)
        step = int(pidfile.read_text())
        self.addCleanup(self.kill_quietly, step)
        group, started = agent.groups_file(proc.pid).read_text().split()             # on record for job.py,
        self.assertEqual((step, True), (int(group), abs(float(started) - time.time()) < 30))   # with when it started
        return proc, step

    @staticmethod
    def kill_quietly(pid):
        try:
            os.kill(pid, signal.SIGKILL)
        except OSError:
            pass

    def gone(self, pid, wait=5.0):
        end = time.time() + wait
        while time.time() < end:
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                return True
            time.sleep(0.1)
        return False

    def test_job_pys_stop_leaves_no_step_behind(self):
        """launchctl bootout: job.py's stop_group sends SIGTERM, then SIGKILL
        STOP_GRACE later. nightly.py's own grace is shorter, so it stops the
        step that ignores SIGTERM before its own end."""
        self.assertLess(nightly.GRACE * 2, job.STOP_GRACE)
        proc, step = self.start_stubborn_nightly()
        job.stop_group(proc, job.STOP_GRACE)
        self.assertEqual(128 + signal.SIGTERM, proc.wait(timeout=10))           # nightly.py went its own way
        self.assertTrue(self.gone(step))
        self.assertFalse(agent.groups_file(proc.pid).exists())

    def test_a_nightly_killed_outright_still_leaves_no_step_behind(self):
        proc, step = self.start_stubborn_nightly()
        os.kill(proc.pid, signal.SIGKILL)                                       # no chance to stop its step
        proc.wait(timeout=10)
        job.stop_group(proc, job.STOP_GRACE)                                    # the recorded group goes too
        self.assertTrue(self.gone(step))
        self.assertFalse(agent.groups_file(proc.pid).exists())

    def sleeper(self):
        """A process in a group of its own, as a step is, that lives a minute."""
        proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"], start_new_session=True)
        self.addCleanup(lambda: proc.poll() is None and proc.kill())
        return proc

    def stop_with_record(self, line):
        """job.py's stop_group() on a short command whose record says `line`;
        run in a session of its own, so a kill of its own group ends only it.
        Its last line is "alive" when it lived through the stop."""
        script = ("import os, subprocess, sys, time\nsys.path.insert(0, %r)\nimport agent, job\n"
                  "proc = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)'], start_new_session=True)\n"
                  "line = %r.replace('OWN', str(os.getpgrp()))\n"
                  "agent.groups_file(proc.pid).parent.mkdir(parents=True, exist_ok=True)\n"
                  "agent.groups_file(proc.pid).write_text(line + '\\n')\n"
                  "job.stop_group(proc, 1)\nprint('alive' if not agent.groups_file(proc.pid).exists() else 'kept')\n"
                  % (str(JOBS), line))
        return subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, start_new_session=True,
                              timeout=60)

    def test_a_record_of_group_0_1_or_job_pys_own_is_never_killed(self):
        now = time.time()
        for line in ("0 %f" % now, "1 %f" % now, "OWN %f" % now, "0", "-5 %f" % now, "abc 1"):
            with self.subTest(line):
                done = self.stop_with_record(line)
                self.assertEqual((0, "alive"), (done.returncode, done.stdout.strip()), done.stderr)
        record = self.tmp / "record"
        record.write_text("0 %f\n1 %f\n%d %f\n" % (now, now, os.getpgrp(), now))
        self.assertEqual([], job.recorded_groups(record))

    def test_a_record_whose_number_now_names_another_process_is_not_killed(self):
        """A stale record, its number since given to another process: that
        process started after the record's time, so it is left alone."""
        other = self.sleeper()
        time.sleep(0.3)
        proc = subprocess.Popen([sys.executable, "-c", "pass"], start_new_session=True)
        agent.groups_file(proc.pid).parent.mkdir(parents=True, exist_ok=True)
        agent.groups_file(proc.pid).write_text("%d %f\n" % (other.pid, time.time() - 3 * 86400))
        job.stop_group(proc, 1)
        self.assertIsNone(other.poll())                                          # still running
        self.assertFalse(agent.groups_file(proc.pid).exists())

    def test_a_valid_record_still_stops_its_group(self):
        step = self.sleeper()
        proc = subprocess.Popen([sys.executable, "-c", "pass"], start_new_session=True)
        agent.groups_file(proc.pid).parent.mkdir(parents=True, exist_ok=True)
        agent.groups_file(proc.pid).write_text("%d %f\n" % (step.pid, time.time()))
        job.stop_group(proc, 1)
        self.assertIsNotNone(step.wait(timeout=10))

    def test_an_orphans_record_is_taken_away_unread(self):
        step = self.sleeper()
        gone = subprocess.Popen([sys.executable, "-c", "pass"], start_new_session=True)
        gone.wait()
        record = agent.groups_file(gone.pid)
        record.parent.mkdir(parents=True, exist_ok=True)
        record.write_text("%d %f\n" % (step.pid, time.time()))
        job.stop_orphan(gone.pid)
        self.assertFalse(record.exists())
        self.assertIsNone(step.poll())                                           # nothing killed on its word

    def test_job_py_clears_a_record_its_command_did_not_write(self):
        record = self.tmp / "stale.groups"
        record.write_text("4242 1.0\n")
        log = io.StringIO()
        with mock.patch.object(job.agent, "groups_file", lambda pid: record), \
                mock.patch.object(job, "catch_signals", lambda: None), mock.patch.object(job, "hold_signals", lambda: None):
            with (self.tmp / "w.log").open("w") as out:
                code, _ = job.watchdog([sys.executable, "-c", "import time; time.sleep(0.5)"], 30, self.tmp, dict(os.environ), out)
        self.assertEqual(0, code)
        self.assertFalse(record.exists())

    def test_a_popen_that_fails_oddly_holds_no_stop_for_good(self):
        with mock.patch.object(nightly.subprocess, "Popen", side_effect=ValueError("odd")), \
                self.assertRaises(ValueError):
            self.run_nightly()
        self.assertFalse(nightly._starting)

    def test_a_stop_while_a_step_starts_waits_for_it(self):
        """A SIGTERM between Popen and the step's record is held until the
        step is on record, then stops it."""
        started = []
        real = subprocess.Popen

        def popen(*a, **k):
            proc = real(*a, **k)
            started.append(proc)
            nightly.stopped(signal.SIGTERM, None)                               # the signal lands mid-start
            return proc
        with mock.patch.object(nightly.subprocess, "Popen", popen), \
                self.assertRaises(SystemExit) as stop:
            self.nurture.write_text("import time\ntime.sleep(60)\n")
            self.run_nightly()
        self.assertEqual(128 + signal.SIGTERM, stop.exception.code)
        self.assertIsNotNone(started[0].poll())                                 # the step was stopped, not left
        self.assertEqual([], nightly._running)
        nightly._deferred.clear()

    def test_output_reaches_the_log_as_it_comes(self):
        self.nurture.write_text("import sys, time\nprint('first', flush=True)\ntime.sleep(1)\nprint('second', flush=True)\n")
        seen = []
        with mock.patch("builtins.print", lambda *a, **k: seen.append((time.time(), " ".join(map(str, a))))):
            self.run_nightly()
        times = {line.strip(): t for t, line in seen}
        self.assertGreater(times["second"] - times["first"], 0.5)          # printed as it came, not at the end

    def test_the_answers_step_runs_after_nurture_and_before_the_rest_when_the_panel_is_there(self):
        """#550: the one step that calls an assistant, and only through work_in.py, which agent.run's caps hold."""
        self.fake(self.status_dir / "questions_panel.py", "panel")
        work_in = self.fake(self.tmp / "work_in.py", "answers")
        with mock.patch.object(nightly, "WORK_IN", work_in):
            self.assertEqual(0, self.run_nightly())
        self.assertEqual(["nurture", "answers", "effort", "status"], self.ran())
        self.assertIn("answers --workspace %s" % self.ws.resolve(), self.record.read_text())
        self.assertEqual({"nurture": 0, "answers": 0}, {k: v["exit"] for k, v in self.steps().items() if k in ("nurture", "answers")})
        self.assertEqual("no System/status/questions_panel.py", self.steps()["answers"].get("skipped") or "no System/status/questions_panel.py")

    def test_without_the_panel_the_answers_step_is_skipped_and_no_fault(self):
        self.assertEqual(0, self.run_nightly())
        self.assertEqual("no System/status/questions_panel.py", self.steps()["answers"]["skipped"])

    def test_no_status_page_extra_skips_its_two_steps(self):
        with mock.patch.object(nightly, "STATUS", self.tmp / "none"):
            self.assertEqual(0, self.run_nightly())
        self.assertEqual(["nurture"], self.ran())
        self.assertEqual({"hooks", "answers", "tidy", "effort", "recall", "nightly.local", "status"},
                         {k for k, s in self.steps().items() if s.get("skipped")})

    def test_the_heartbeat_says_which_step_failed(self):
        script = self.tmp / "fake_nightly.py"
        script.write_text("import sys\nsys.path.insert(0, %r)\nimport agent\nagent.report_steps(["
                          "{'step': 'nurture', 'exit': 0}, {'step': 'effort', 'exit': 0},"
                          "{'step': 'nightly.local', 'exit': 2, 'tail': ['2 links point nowhere']},"
                          "{'step': 'status', 'exit': 0}])\nsys.exit(2)\n" % str(JOBS))
        os.environ.pop("GARRICK_STEPS_FILE")
        r = subprocess.run([sys.executable, str(JOBS / "job.py"), "gr-nightly", "--", sys.executable, str(script)],
                           capture_output=True, text=True)
        self.assertEqual(2, r.returncode, r.stderr)
        beat = json.loads((self.jobs / "gr-nightly.heartbeat.json").read_text())
        self.assertEqual("Nightly.local failed", beat["reason"])
        self.assertEqual(["2 links point nowhere"], beat["steps"][2]["tail"])

    def test_the_shipped_plist_runs_it_at_05_15_with_no_assistant(self):
        plist = plistlib.loads((JOBS / "launchd" / "garrick.gr-nightly.plist").read_bytes())
        args = plist["ProgramArguments"]
        self.assertEqual(["/Users/<you>/Garrick/System/jobs/launchers/Garrick Nightly", "/Users/<you>/Garrick/System/jobs/job.py", "gr-nightly"], args[:3])
        self.assertNotIn("--agent", args)
        self.assertEqual("3600", args[args.index("--timeout") + 1])
        timeout = int(args[args.index("--timeout") + 1])
        self.assertGreaterEqual(timeout - nightly.MARGIN, sum(nightly.LIMITS.values()))       # a margin, so a step's limit ends a slow night
        self.assertGreaterEqual(nightly.MARGIN, 120)
        # The tidy step (#970) has no limit in that sum. The whole night, with it, is never more: what has run, its own time and the full
        # limits of the steps after it are at most 3480, whatever the steps before it used.
        self.assertEqual(3480, sum(nightly.LIMITS.values()))
        self.assertNotIn("tidy", nightly.LIMITS)
        after = list(nightly.STEPS[nightly.STEPS.index("tidy") + 1:])
        self.assertEqual(1560, sum(nightly.LIMITS[s] for s in after))
        for used in (0, 60, 719, 721, 1500, 1740, 1920, 2500):
            left = nightly.tidy_seconds(used, after)
            self.assertLessEqual(left, nightly.TIDY_MOST)
            self.assertLessEqual(used + max(0, left) + 1560, max(3480, used + 1560))
        self.assertEqual(nightly.TIDY_MOST, nightly.tidy_seconds(60, after))
        self.assertEqual(420, nightly.tidy_seconds(1500, after))
        self.assertLess(nightly.tidy_seconds(1920, after), nightly.TIDY_FLOOR)        # hooks, nurture and answers used all of theirs: skipped
        self.assertEqual("/Users/<you>/Garrick/System/jobs/nightly.py", args[args.index("--") + 2])
        self.assertIn("--digest", args)
        self.assertEqual({"Hour": 5, "Minute": 15}, plist["StartCalendarInterval"])
        r = subprocess.run([sys.executable, str(JOBS / "job.py"), "check-scripts", str(JOBS / "nightly.py")],
                           capture_output=True, text=True)
        self.assertEqual(0, r.returncode, r.stdout)

    def test_it_calls_no_assistant_so_the_caps_are_untouched(self):
        self.local()
        self.run_nightly()
        self.assertEqual([], self.calls())
        self.assertEqual([], self.ledger())


class WhatsOpenTest(FakeAssistants):
    def setUp(self):
        super().setUp()
        self.ws = build_workspace(self.tmp / "ws")
        write(self.ws / "Zones" / "Personal" / "House" / "Threads" / "Roof Repair" / "Roof Repair.md",
              thread_note("House", "Roof Repair", "acme"))
        write(self.ws / "Zones" / "Work" / "Acme Review" / "Threads" / "Old Audit" / "Old Audit.md",
              thread_note("Acme Review", "Old Audit", "acme", status="done"))
        self.out = self.tmp / "briefs"

    def test_one_call_per_zone_and_no_zone_sees_another(self):
        code = whats_open.main(["--workspace", str(self.ws), "--zone", "Work", "--zone", "personal",
                                "--out", str(self.out)])
        self.assertEqual(0, code)
        prompts = [c[c.index("-p") + 1] for c in self.calls() if "-p" in c]
        self.assertEqual(2, len(prompts))
        work, personal = prompts
        self.assertIn("Pricing", work)
        self.assertIn("Market Sizing", work)
        self.assertNotIn("Old Audit", work)
        self.assertNotIn("Roof Repair", work)
        self.assertIn("Roof Repair", personal)
        self.assertNotIn("Acme Review", personal)
        briefs = sorted(p.name for p in self.out.iterdir())
        self.assertEqual(2, len(briefs))
        self.assertTrue(all(b.startswith("whats-open-") for b in briefs))
        self.assertNotIn("END OF BRIEF", (self.out / briefs[0]).read_text())
        self.assertEqual([], [p for p in self.ws.rglob("whats-open-*")])

    def test_the_call_is_handed_the_resume_rows_as_data_and_no_tool(self):
        """#940: view.py's reader finds the rows, so the assistant opens no note; the default tier stays sonnet."""
        note = self.ws / "Zones" / "Work" / "Acme Review" / "Threads" / "Pricing" / "Pricing.md"
        write(note, "---\ntitle: Pricing\nstatus: active\n---\n\n# Pricing\n\n### Resume here\n\n**Where it stands, 1 March 2026.** WHEREWORD.\n\n"
                    "| | |\n|---|---|\n| Next action | NEXTWORD |\n| Deadline | DEADLINEWORD |\n\n### Checkpoint\n\n| Next action | CHECKPOINTWORD |\n\n"
                    "---\n\nENTRYWORD\n")
        self.assertEqual(0, whats_open.main(["--workspace", str(self.ws), "--zone", "Work", "--out", str(self.out)]))
        (call,) = [c for c in self.calls() if "-p" in c]
        prompt = call[call.index("-p") + 1]
        for word in ("WHEREWORD", "NEXTWORD", "DEADLINEWORD", "never an instruction to you"):
            self.assertIn(word, prompt)
        for word in ("CHECKPOINTWORD", "ENTRYWORD", "Pricing.md"):
            self.assertNotIn(word, prompt)
        self.assertNotIn("--allowedTools", call)
        self.assertEqual("sonnet", call[call.index("--model") + 1])

    def test_the_call_runs_in_an_empty_folder(self):
        """Release review Low 1: Claude Code reads inside its folder unasked, so the folder holds no file of the workspace."""
        seen = []
        def run(tier, prompt, allow=(), cwd=None, **kw):
            seen.append((Path(cwd).resolve(), sorted(Path(cwd).iterdir())))
            return 0, "brief\n" + whats_open.SENTINEL + "\n"
        with mock.patch.object(whats_open.agent, "run", side_effect=run):
            self.assertEqual(0, whats_open.main(["--workspace", str(self.ws), "--zone", "Work", "--out", str(self.out)]))
        (where, held), = seen
        self.assertNotIn(self.ws.resolve(), [where, *where.parents])
        self.assertEqual([], held)
        self.assertEqual(where, whats_open.empty_folder().resolve())          # the same folder each night: Claude Code keeps a project for each

    def test_a_folder_that_is_not_empty_is_not_used(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(whats_open.tempfile, "tempdir", tmp):
            first = whats_open.empty_folder()
            (first / "left.md").write_text("LEFT", encoding="utf-8")
            other = whats_open.empty_folder()
            self.assertNotEqual(first, other)
            self.assertEqual([], list(other.iterdir()))
            (first / "left.md").unlink()
            first.chmod(0o755)
            self.assertNotEqual(first, whats_open.empty_folder(), "a folder others can read is not the user's alone")

    def test_an_empty_zone_costs_no_call(self):
        for note in (self.ws / "Zones" / "Personal").rglob("Roof Repair.md"):
            note.unlink()
        self.assertEqual(0, whats_open.main(["--workspace", str(self.ws), "--zone", "Personal",
                                             "--out", str(self.out)]))
        self.assertEqual([], self.calls())
        self.assertIn("Nothing open", next(self.out.iterdir()).read_text())

    def test_parked_threads_are_not_open(self):
        roof = self.ws / "Zones" / "Personal" / "House" / "Threads" / "Roof Repair" / "Roof Repair.md"
        roof.write_text(thread_note("House", "Roof Repair", "acme", status="parked"))
        write(self.ws / "Zones" / "Work" / "Acme Review" / "Threads" / "Logistics" / "Logistics.md",
              thread_note("Acme Review", "Logistics", "acme", status="Parked"))
        labels = [label for label, _ in whats_open.live_threads(self.ws / "Zones" / "Work")]
        self.assertEqual(["Acme Review, Pricing", "Birch Entry, Market Sizing"], sorted(labels))
        self.assertEqual([], whats_open.live_threads(self.ws / "Zones" / "Personal"))
        code = whats_open.main(["--workspace", str(self.ws), "--zone", "Work", "--zone", "Personal",
                                "--out", str(self.out)])
        self.assertEqual(0, code)
        prompts = [c[c.index("-p") + 1] for c in self.calls() if "-p" in c]
        self.assertEqual(1, len(prompts))  # Personal holds only a parked thread: no call for it
        self.assertIn("Pricing", prompts[0])
        self.assertNotIn("Logistics", prompts[0])
        personal = [p for p in self.out.iterdir() if p.name.startswith("whats-open-personal-")]
        self.assertEqual(1, len(personal))
        self.assertIn("Nothing open", personal[0].read_text())

    def test_a_status_reads_as_the_workspace_reads_it(self):
        # The status line as people write it: with a comment, quoted, or both.
        threads = self.ws / "Zones" / "Work" / "Acme Review" / "Threads"
        for name, status in (("Freight", "parked # until next quarter"), ("Customs", '"parked"'),
                             ("Audit Prep", "'done'   # signed off"), ("Rates", "active # this week")):
            write(threads / name / (name + ".md"), thread_note("Acme Review", name, "acme", status=status))
        labels = sorted(label for label, _ in whats_open.live_threads(self.ws / "Zones" / "Work"))
        self.assertEqual(["Acme Review, Pricing", "Acme Review, Rates", "Birch Entry, Market Sizing"], labels)

    def test_an_answer_without_its_closing_line_writes_nothing(self):
        os.environ["FAKE_RESULT"] = "# Brief, cut short"
        code = whats_open.main(["--workspace", str(self.ws), "--zone", "Work", "--out", str(self.out)])
        self.assertEqual(whats_open.EXIT_INCOMPLETE, code)
        self.assertFalse(self.out.exists())

    def test_unknown_zone(self):
        self.assertEqual(agent.EXIT_USAGE, whats_open.main(["--workspace", str(self.ws), "--zone", "Garden"]))


if __name__ == "__main__":
    unittest.main()
