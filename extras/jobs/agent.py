#!/usr/bin/env python3
"""Run one unattended assistant turn for a scheduled job. An optional extra.

A scheduled job never names `claude` or `codex`. It calls this, and one
environment variable picks the assistant:

    GARRICK_HARNESS=claude      the default
    GARRICK_HARNESS=codex

    python3 agent.py run --tier sonnet --allow Read --allow Grep < prompt.txt
    python3 agent.py run --tier haiku --prompt "Say hello." --timeout 600
    python3 agent.py login              exit 1 only when the assistant is not signed in
    python3 agent.py requires gmail     exit 6 when the assistant has no such connector
    python3 agent.py items 4            report how much this run did, for job.py's idle alarm
    python3 agent.py items-from out.txt report the last `ITEMS <n>` line in a file, if any
    python3 agent.py ledger             what the last 24 hours of calls did and cost

From Python: `code, text = agent.run("sonnet", prompt, allow=["Read"])`.

**Tiers, never model IDs.** `haiku`, `sonnet` and `opus` go to Claude as they
are, so a job follows each new release. Codex gets the model named in
GARRICK_CODEX_MODEL_<TIER>, or its own default when that is unset.

**What the assistant may do.** Claude takes a list of allowed tools per call
(`--allow`) and refuses any other tool that needs permission, editing and
writing files among them. On top of it, every call loads
`headless-settings.json`, beside this file, whose deny list names tools that
send, share, delete or reach the web, and a deny beats an allow. The list
may grow, but a profile that has lost any entry in CORE_DENY is refused, so
an edit that trims it cannot quietly let a job send. Its
shell rules match a command by how it starts, so they are best-effort. The
call also loads only your user and project settings, never a project's
`.claude/settings.local.json`: allow rules kept there for your own sessions
would otherwise reach a job nobody is watching.
Codex has no per-tool list and loads no profile, so the allow list picks its
sandbox. A job allowed only tools that read (READ_ONLY_TOOLS), or nothing,
runs read-only: nothing written, the user's Codex configuration ignored, and
connectors, plugins, the browser and web search switched off. Any other job
runs sandboxed to its folder, which is its write boundary, with the
connectors you have configured.

**What it spends.** Every call appends one line to `ledger.jsonl` in the jobs
folder (~/Library/Logs/garrick-jobs/ on a Mac, or GARRICK_JOBS_DIR): when,
which job, assistant, tier, model, turns, cost, seconds, exit code and any
tool the assistant was refused. The ledger keeps the last 60 days. Before a call, the
ledger is read and the call is refused, with exit 8, when its budget's caps
are reached. Each Claude call is also stopped at GARRICK_MAX_CALL_USD
dollars (5), and then exits 8 as well. Set a cap to 0 to remove it. The cost
is Claude's own estimate at list prices, so on a subscription it measures use
rather than a bill. Codex reports neither turns nor cost, so its lines carry
none and only the call caps hold it.

**Two budgets, one ledger.** A ledger line counts against the budget its job
falls in (budget_of()): the ask box's lines, job `ask` (ASK), against Ask's
caps, and every other line against the scheduled jobs' caps. Neither budget
spends the other's, and both stay in the one ledger, so `ledger` and the
status page show every call.

    budget  variable                   default  counts
    jobs    GARRICK_CAP_CALLS_DAY      48       calls in the last 24 hours
            GARRICK_CAP_CALLS_HOUR     12       calls in the last hour
            GARRICK_CAP_COST_DAY       20       dollars in the last 24 hours
    ask     GARRICK_CAP_ASK_DAY        300      requests in the last 24 hours
            GARRICK_CAP_ASK_HOUR       60       requests in the last hour
            GARRICK_CAP_ASK_COST_DAY   20       dollars in the last 24 hours

From Python: `caps(budget)` reads a budget's caps from the environment (or a
mapping given, such as a launchd plist's), `cap_reached(entries, now,
limits, budget)` says whether the next call of that budget must wait, which
cap stopped it and when it clears, and `cap_reason()` says the same as one
line of text. `run()` applies the budget of the job it is given.

**How long it may take.** With `--timeout` (or `timeout=`), a call still going
after that many seconds is stopped and exits 124, so a job can keep time for
its own steps after the call. job.py's watchdog bounds the whole run either way.

Exit codes: the assistant's own, or 6 (no connector), 8 (a cap was reached and
nothing was called, or the call passed GARRICK_MAX_CALL_USD and was stopped),
64 (usage, or Claude's deny profile is missing, not JSON, or no longer denies
everything in CORE_DENY, and nothing was called), 124 (the call passed its
--timeout), 127 (the assistant is not installed), 130 (run()'s caller stopped
the call, the Ask box's Stop, as an interrupt reads; never from the command line).

Standard library only, Python 3.9 or later. install.py does not install the jobs
extra; it puts a copy of this file and of headless-settings.json beside the
Garrick app's files, for Ask alone (#1042).
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import shlex
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Mapping, Optional, Tuple

sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parent
PROFILE = HERE / "headless-settings.json"
HARNESSES = ("claude", "codex")
TIERS = ("haiku", "sonnet", "opus")
# The input each tier's model takes, in tokens: the Ask box renews its warm
# Claude session at a share of it (#261). Nothing in this repository says
# what a tier's model takes, and a tier follows each new release, so every
# value is a conservative one, 200,000, the standard window of Claude's
# models: a tier whose model takes more is renewed early, never late.
INPUT_SIZE = {"haiku": 200_000, "sonnet": 200_000, "opus": 200_000}

EXIT_LOGIN = 4
EXIT_CONNECTOR = 6
EXIT_CAP = 8
EXIT_USAGE = 64
EXIT_TIMEOUT = 124
EXIT_STOPPED = 130          # stopped by its caller mid-call: the Ask box's Stop (run()'s `stop`)
EXIT_MISSING = 127

# The two budgets a ledger line counts against: the scheduled jobs', and the
# ask box's, which is every line of the job ASK. Each has its own caps, with
# the same three keys, read from its own variables.
ASK = "ask"
BUDGETS = ("jobs", ASK)
DEFAULT_CAPS = {"calls_day": 48, "calls_hour": 12, "cost_day": 20.0}          # the scheduled jobs'
DEFAULT_ASK_CAPS = {"calls_day": 300, "calls_hour": 60, "cost_day": 20.0}     # the ask box's
CAP_VARS = {
    "jobs": {"calls_day": "GARRICK_CAP_CALLS_DAY", "calls_hour": "GARRICK_CAP_CALLS_HOUR",
             "cost_day": "GARRICK_CAP_COST_DAY"},
    ASK: {"calls_day": "GARRICK_CAP_ASK_DAY", "calls_hour": "GARRICK_CAP_ASK_HOUR",
          "cost_day": "GARRICK_CAP_ASK_COST_DAY"},
}
DEFAULT_MAX_CALL_USD = 5.0
JOB_NAME = re.compile(r"[A-Za-z0-9_-]+")
# Garrick's own jobs run under names that start with GARRICK_PREFIX (#275), so
# a log, a notice or a Run now reads apart from a job of the user's. RENAMED
# is each name a job of Garrick's ran under before, and the name it runs
# under now: the jobs folder still holds its heartbeat and its logs, which
# job.py status and the status page read under the new name. `nurture` became
# the one nightly job (#276). So did the evening status build, `status`, which
# RETIRED names: its runs were not the nightly's, so they are not read under
# its name; its row only goes once the nightly is there.
# A plist renamed as update.py says carries GARRICK_RENAMED_FROM, the old name:
# only then are the old name's runs read as the new one's, and only those from
# before the first run under the new name.
GARRICK_PREFIX = "gr-"
RENAMED = {"backup": "gr-backup", "nurture": "gr-nightly", "reading-sweep": "gr-reading-sweep",
           "todo-sweep": "gr-todo-sweep", "whats-open": "gr-whats-open"}
RETIRED = {"status": "gr-nightly"}
# Jobs Garrick ships that never ran under another name: the notes job (#572).
NEW_JOBS = ("gr-fetch", "gr-notes", "gr-sessions")
GARRICK_JOBS = tuple(sorted(set(RENAMED.values()) | set(NEW_JOBS)))
ITEMS_LINE = re.compile(r"^ITEMS (\d+)\s*$", re.M)
MAX_LOG_BYTES = 1024 * 1024
LEDGER_DAYS = 60  # longer than every cap, a day at most, and the status page's fourteen days
# The deny entries the profile must never lose: without one of them an
# unattended run could send, share or delete. The shipped profile denies more.
CORE_DENY = (
    "mcp__claude_ai_Gmail__send_message", "mcp__claude_ai_Gmail__reply", "mcp__claude_ai_Gmail__forward",
    "mcp__claude_ai_Gmail__trash_message", "mcp__claude_ai_Gmail__trash_thread",
    "mcp__claude_ai_Google_Calendar__create_event", "mcp__claude_ai_Google_Calendar__delete_event",
    "mcp__claude_ai_Google_Drive__share_file", "mcp__claude_ai_Google_Drive__trash_file",
    "mcp__claude_ai_Notion__notion-update-page", "mcp__claude_ai_Notion__notion-create-comment",
    "Bash(curl:*)", "Bash(git push:*)", "Bash(rm:*)",
)


# --------------------------------------------------------------------------- git

# Git's repository-local variables, and git settings given in the environment,
# for when this git cannot list them. A job commits in the repository of the
# folder it names, never in one its caller's environment names, and with that
# repository's own hooks; garrick_lib.own_repo_env() is the same rule.
REPO_VARS = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES",
             "GIT_COMMON_DIR", "GIT_PREFIX", "GIT_NAMESPACE", "GIT_IMPLICIT_WORK_TREE", "GIT_GRAFT_FILE",
             "GIT_NO_REPLACE_OBJECTS", "GIT_REPLACE_REF_BASE", "GIT_SHALLOW_FILE", "GIT_CONFIG", "GIT_CONFIG_COUNT",
             "GIT_CONFIG_PARAMETERS")
WALL_HOOK_MARK = "Garrick wall check"


def own_repo_env() -> Dict[str, str]:
    """This process's environment without the variables that point git at
    another repository or hand it other settings (hooks included). The user's
    own global config stays."""
    drop = set(REPO_VARS)
    try:
        r = subprocess.run(["git", "rev-parse", "--local-env-vars"], capture_output=True, text=True, timeout=30,
                           stdin=subprocess.DEVNULL)
        if r.returncode == 0:
            drop |= {n for n in r.stdout.split() if n.startswith("GIT_")}
    except (OSError, subprocess.SubprocessError):
        pass
    return {k: v for k, v in os.environ.items() if k not in drop and not re.match(r"GIT_CONFIG_(KEY|VALUE)_\d+$", k)}


def wall_hook_problem(zone: Path) -> Optional[str]:
    """Why a commit in the zone would not run Garrick's wall check, or None:
    git, in own_repo_env, must find the repository at <zone>/.git, and the
    hooks folder it will use (core.hooksPath from any config included) must
    hold an executable pre-commit with the wall check's mark."""
    zone = Path(zone)

    def ask(*a: str):
        try:
            return subprocess.run(["git", *a], cwd=str(zone), env=own_repo_env(), capture_output=True, text=True,
                                  timeout=30, stdin=subprocess.DEVNULL)
        except (OSError, subprocess.SubprocessError):
            return None
    r = ask("rev-parse", "--absolute-git-dir")
    if r is None or r.returncode != 0 or not (zone / ".git").is_dir() or \
            os.path.realpath(r.stdout.strip()) != os.path.realpath(str(zone / ".git")):
        return "%s has no git repository of its own here" % zone.name
    r = ask("rev-parse", "--git-path", "hooks")
    if r is None or r.returncode != 0 or not r.stdout.strip():
        return "git did not say which hooks %s would run" % zone.name
    hooks = Path(r.stdout.strip())
    hooks = hooks if hooks.is_absolute() else zone / hooks
    try:
        if WALL_HOOK_MARK in (hooks / "pre-commit").read_text(encoding="utf-8", errors="replace") \
                and os.access(hooks / "pre-commit", os.X_OK):
            return None
    except OSError:
        pass
    return "commits in %s would not run the wall check: git would take its hooks from %s" % (zone.name, hooks)


# --------------------------------------------------------------------------- settings


def harness() -> str:
    return os.environ.get("GARRICK_HARNESS", "claude").strip().lower() or "claude"


def jobs_dir() -> Path:
    """Logs, heartbeats, locks and the ledger. Outside the workspace, so nothing
    here is committed, and outside the folders macOS keeps from scheduled jobs."""
    set_to = os.environ.get("GARRICK_JOBS_DIR")
    if set_to:
        return Path(set_to).expanduser()
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Logs" / "garrick-jobs"
    return Path.home() / ".local" / "state" / "garrick-jobs"


def name_problem(name: str) -> Optional[str]:
    """Why `name` cannot name a job, or None. The name becomes the name of the
    job's files, so a `/` would put them outside the jobs folder, and the
    status page reads it from the log as one word. `agent` is the shared
    lock's, and `ask` (ASK) the Ask box's, whose calls count against Ask's
    own caps: a scheduled job of that name would spend Ask's budget. Only
    ask.py, calling run() with job=ASK, may use it."""
    if not JOB_NAME.fullmatch(name):
        return "%r is not a job name: use letters, digits, hyphens and underscores" % name
    if name.lower() == "agent":
        return "agent names the lock that every assistant job shares: choose another name"
    if name.lower() == ASK:
        return "ask names the Ask box's calls, which count against Ask's own caps: choose another name"
    return None


def _number(name: str, default: float, env: Optional[Mapping[str, str]] = None) -> float:
    try:
        return float((os.environ if env is None else env).get(name, default))
    except (TypeError, ValueError):
        return default


def budget_of(job: Optional[str]) -> str:
    """The budget a call of `job` counts against: ASK for the ask box's
    calls, `jobs` for every other, a call with no job named among them."""
    return ASK if job == ASK else "jobs"


def caps(budget: str = "jobs", env: Optional[Mapping[str, str]] = None) -> Dict[str, float]:
    """A budget's caps, `calls_day`, `calls_hour` and `cost_day`, from `env`
    (the environment unless given), each its default when unset or not a
    number. 0 removes a cap."""
    if budget not in BUDGETS:
        raise ValueError("budget %r; use %s" % (budget, ", ".join(BUDGETS)))
    defaults = DEFAULT_ASK_CAPS if budget == ASK else DEFAULT_CAPS
    return {key: _number(var, defaults[key], env) for key, var in CAP_VARS[budget].items()}


def rotate(path: Path) -> None:
    """Past 1 MB, the file becomes `<name>.1`, replacing the one before, so a
    log never holds more than two generations."""
    try:
        if path.stat().st_size > MAX_LOG_BYTES:
            path.replace(path.with_name(path.name + ".1"))
    except OSError:
        pass  # not there yet, or another run moved it first


# --------------------------------------------------------------------------- ledger


def ledger_path() -> Path:
    return jobs_dir() / "ledger.jsonl"


def read_ledger(path: Path, now: float, hours: float = 24) -> List[dict]:
    """The ledger lines from the last `hours`. A line that does not parse is
    skipped, never fatal: a half-written line must not stop every job."""
    if not path.exists():
        return []
    since = now - hours * 3600
    out = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if isinstance(entry, dict) and isinstance(entry.get("ts"), (int, float)) and entry["ts"] >= since:
            out.append(entry)
    return out


def counted(entries: Iterable[dict], budget: str) -> List[dict]:
    """The ledger lines that count against `budget`."""
    return [e for e in entries if budget_of(e.get("job")) == budget]


def cap_reached(entries: Iterable[dict], now: float, limits: Dict[str, float],
                budget: str = "jobs") -> Optional[dict]:
    """None when the next call of `budget` may run. Otherwise which cap
    stopped it: `cap` (`calls_day`, `calls_hour` or `cost_day`), `limit`,
    `used` (the calls or the dollars in its window), `reason`, one line that
    says so, and `clears`, the time the call may run again, when every cap
    reached has let go. With more than one reached, the one that clears last
    is named. A cap set below zero refuses every call, with `clears` None:
    it is never read as no cap. Only the lines of `budget` count, and refused calls cost
    nothing and are not counted, so a refusal never extends its own window."""
    for key in ("calls_day", "calls_hour", "cost_day"):
        if (limits.get(key) or 0) < 0:         # fail closed: never read as no cap, never a time it clears
            return {"cap": key, "limit": limits[key], "used": None, "budget": budget, "clears": None,
                    "reason": "the cap %s is set below zero (%g); set it to 0 to remove it"
                              % (CAP_VARS.get(budget, CAP_VARS["jobs"])[key], limits[key])}
    calls = sorted((e for e in counted(entries, budget) if not e.get("refused")), key=lambda e: e["ts"])
    day = [e for e in calls if now - e["ts"] < 86400]
    hour = [e for e in calls if now - e["ts"] < 3600]
    found = []
    for key, window, seconds, words in (("calls_day", day, 86400, "the last 24 hours"),
                                        ("calls_hour", hour, 3600, "the last hour")):
        limit = limits.get(key) or 0
        if limit and len(window) >= limit:
            # the call that has to leave the window for one more to fit
            leaving = window[len(window) - int(math.ceil(limit))]
            found.append({"cap": key, "limit": limit, "used": len(window),
                          "reason": "%d calls in %s, the cap is %g" % (len(window), words, limit),
                          "clears": leaving["ts"] + seconds})
    spent = sum(float(e.get("cost_usd") or 0) for e in day)
    limit = limits.get("cost_day") or 0
    if limit and spent >= limit:
        left, clears = spent, now
        for e in day:                       # the oldest first, until what is left is under the cap
            left -= float(e.get("cost_usd") or 0)
            clears = e["ts"] + 86400
            if left < limit:
                break
        found.append({"cap": "cost_day", "limit": limit, "used": spent,
                      "reason": "$%.2f spent in the last 24 hours, the cap is $%g" % (spent, limit),
                      "clears": clears})
    if not found:
        return None
    last = max(found, key=lambda f: f["clears"])
    return dict(last, budget=budget)


def cap_reason(entries: Iterable[dict], now: float, limits: Dict[str, float],
               budget: str = "jobs") -> Optional[str]:
    """Why the next call of `budget` must not run, as one line, or None."""
    reached = cap_reached(entries, now, limits, budget)
    return reached["reason"] if reached else None


def append_ledger(path: Path, entry: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, sort_keys=True) + "\n")
    prune_ledger(path, time.time())


def prune_ledger(path: Path, now: float, days: float = LEDGER_DAYS) -> None:
    """Keep the ledger to its last `days` days: it is read whole before every
    call. It is rewritten only once its first line is a day past that, so at
    most about once a day, and a failure leaves it as it was."""
    try:
        with path.open("rb") as f:
            first = f.readline()
    except OSError:
        return
    try:
        ts = json.loads(first.decode("utf-8", "replace")).get("ts")
    except (ValueError, AttributeError):
        ts = None
    if isinstance(ts, (int, float)) and ts >= now - (days + 1) * 86400:
        return
    keep = read_ledger(path, now, days * 24)
    tmp = path.with_name(".%s.%d.tmp" % (path.name, os.getpid()))
    try:
        tmp.write_text("".join(json.dumps(e, sort_keys=True) + "\n" for e in keep), encoding="utf-8")
        tmp.replace(path)  # a reader sees the old file or the new one, never half of either
    except OSError:
        try:
            tmp.unlink()
        except OSError:
            pass


def ledger_entry(now: float, job: str, tier: str, outcome: dict, seconds: float, code: int,
                 refused: str = "") -> dict:
    entry = {
        "ts": round(now, 3),
        "at": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(now)),
        "job": job,
        "harness": harness(),
        "tier": tier,
        "turns": outcome.get("turns"),
        "cost_usd": outcome.get("cost_usd"),
        "seconds": round(seconds, 1),
        "exit": code,
        "denied": outcome.get("denied", []),
        "subtype": outcome.get("subtype"),
        "model": outcome.get("model"),
    }
    if outcome.get("estimated"):
        entry["estimated"] = True
    if refused:
        entry["refused"] = refused
    if os.environ.get("GARRICK_STARTED_BY"):
        entry["by"] = os.environ["GARRICK_STARTED_BY"]
    return entry


# What a Claude call that was stopped at its time limit is taken to have spent, in dollars a second at list prices, by tier: about
# what a busy call of that tier costs. It is an estimate and the ledger marks it `estimated`; it stands in for the cost the call never
# got to report, so that no stopped call counts as free. The call's own budget caps it.
ESTIMATE_PER_SECOND = {"haiku": 0.004, "sonnet": 0.012, "opus": 0.06}


def estimated_cost(tier: str, seconds: float, budget: float = DEFAULT_MAX_CALL_USD) -> float:
    """An estimate for a call stopped before it reported its cost: its seconds at the tier's rate, never above its budget."""
    cost = max(0.0, seconds) * ESTIMATE_PER_SECOND.get(tier, ESTIMATE_PER_SECOND["opus"])
    return round(min(cost, budget) if budget and budget > 0 else cost, 4)


# --------------------------------------------------------------------------- one call


_ASSIGN = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=")
_PROGRAM = re.compile(r"[A-Za-z0-9][A-Za-z0-9._+-]{0,39}")
_DURATION = re.compile(r"\d+(?:\.\d+)?[smhd]?")
_KNOWN_PROGRAMS = frozenset((
    "python", "python3", "pip", "pip3", "git", "gh", "cat", "ls", "grep", "rg", "find", "head", "tail", "sed", "awk", "sort", "wc",
    "echo", "printf", "mkdir", "touch", "cp", "mv", "rm", "rmdir", "ln", "chmod", "chown", "open", "curl", "wget", "ssh", "scp",
    "rsync", "nc", "osascript", "claude", "codex", "node", "npm", "npx", "ruby", "perl", "bash", "sh", "zsh", "sudo", "make",
    "swift", "swiftc", "xcodebuild", "brew", "jq", "sqlite3", "tar", "zip", "unzip", "diff", "stat", "file", "xargs", "tee",
    "defaults", "launchctl", "security", "kill", "ps", "which", "say", "pbcopy", "pbpaste", "mail", "sendmail", "dd", "env"))
_STOPS = {"&&", "||", ";", "|", "&", "(", ")", ";;", "|&", "<", ">", ">>", "<<"}


def refused_program(command) -> Optional[str]:
    """The first program of a refused shell command, and nothing else of it (#635): after any leading `cd <folder> &&`,
    `timeout <seconds>` and `env` (with `VAR=value` assignments) are left out. Never an argument, never a path, never a value:
    a command that cannot be read that way, or whose first word is not a plain program name, gives None, and the ledger keeps
    only the tool's name, as before."""
    if not isinstance(command, str) or not command.strip() or len(command) > 20000:
        return None
    try:
        lex = shlex.shlex(command, posix=True, punctuation_chars=True)
        lex.whitespace_split = True
        words = list(lex)
    except ValueError:
        return None
    guard = 0
    while words and guard < 20:
        guard += 1
        head = words[0]
        if head == "cd":
            stop = next((i for i, w in enumerate(words) if w in ("&&", ";")), None)
            if stop is None:
                return None
            words = words[stop + 1:]
        elif head == "timeout":
            words = words[1:]
            while words and (words[0].startswith("-") or _DURATION.fullmatch(words[0])):
                arg = words.pop(0)
                if arg in ("-s", "-k", "--signal", "--kill-after") and words:
                    words.pop(0)
                elif _DURATION.fullmatch(arg):
                    break
        elif head == "env":
            words = words[1:]
            while words and (words[0].startswith("-") or _ASSIGN.match(words[0])):
                arg = words.pop(0)
                if arg in ("-C", "-u", "-S", "-P", "--chdir", "--unset", "--split-string", "--argv0", "-a") and words:
                    words.pop(0)            # the option's own argument is a folder, a variable name or a string, never the program (S6)
        elif _ASSIGN.match(head):
            words = words[1:]
        else:
            break
    if not words or words[0] in _STOPS:
        return None
    name = os.path.basename(words[0])
    # A name is kept only when it is a program the ledger can say aloud, so a secret typed as a command, or a script's own
    # file name, is never recorded (S6): any other word leaves the tool's name alone.
    return name if _PROGRAM.fullmatch(name) and name in _KNOWN_PROGRAMS else None


def denied_names(denials) -> List[str]:
    """The ledger's `denied` for a call: each refused tool by name and, for a refused shell command, its first program as
    `Bash(<program>)`, so the Assistant calls panel can say which command a night kept trying (#635). No argument."""
    names = set()
    for d in denials or []:
        if not isinstance(d, dict) or not d.get("tool_name"):
            continue
        names.add(d["tool_name"])
        if d["tool_name"] == "Bash" and isinstance(d.get("tool_input"), dict):
            program = refused_program(d["tool_input"].get("command"))
            if program:
                names.add("Bash(%s)" % program)
    return sorted(n for n in names if isinstance(n, str) and n)


def parse_claude_output(stdout: str) -> dict:
    """The answer and the numbers from `claude -p --output-format json`. When the
    output is not that JSON (an error printed before any turn ran), the raw text
    is the answer and the numbers are unknown, never zero."""
    for line in reversed(stdout.strip().splitlines()):
        try:
            data = json.loads(line)
        except ValueError:
            continue
        if isinstance(data, dict) and ("result" in data or data.get("type") == "result"):
            denied = denied_names(data.get("permission_denials"))
            usage = data.get("modelUsage")
            return {
                "text": data.get("result") or "",
                "turns": data.get("num_turns"),
                "cost_usd": data.get("total_cost_usd"),
                "denied": denied,
                "subtype": data.get("subtype"),
                # The models the call used, which the tier alone does not say.
                "model": ("+".join(sorted(usage)) or None) if isinstance(usage, dict) else None,
                "is_error": bool(data.get("is_error")),
                "parsed": True,
            }
    return {"text": stdout, "turns": None, "cost_usd": None, "denied": [], "subtype": None,
            "model": None, "is_error": False, "parsed": False}


def tool_results(stdout: str) -> List[dict]:
    """Each tool result of a `claude -p --output-format stream-json` run, as {"name": the tool's name ('' when the
    result names no tool the run called), "is_error": whether the tool said it failed}, in order. Empty for output that
    is not that stream: a caller that needs the result then has not got one."""
    names, out = {}, []
    for line in (stdout or "").splitlines():
        try:
            msg = json.loads(line)
        except ValueError:
            continue
        content = (msg.get("message") or {}).get("content") if isinstance(msg, dict) and isinstance(msg.get("message"), dict) else None
        for block in content if isinstance(content, list) else []:
            if not isinstance(block, dict):
                continue
            if block.get("type") == "tool_use" and isinstance(block.get("id"), str):
                names[block["id"]] = str(block.get("name") or "")
            elif block.get("type") == "tool_result":
                out.append({"name": names.get(block.get("tool_use_id"), ""), "is_error": bool(block.get("is_error"))})
    return out


def profile_problem(path: Path) -> Optional[str]:
    """Why the deny profile cannot be used, or None. Given a settings file that
    is not there, Claude carries on without its deny list, and given one that
    has lost an entry, without that entry, so the runner checks first."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return "is missing"
    except (OSError, ValueError):
        return "is not readable JSON"
    permissions = data.get("permissions") if isinstance(data, dict) else None
    deny = permissions.get("deny") if isinstance(permissions, dict) else None
    if not isinstance(deny, list):
        return "has no deny list (permissions.deny)"
    missing = [t for t in CORE_DENY if t not in deny]
    if missing:
        return "no longer denies %s" % ", ".join(missing)
    return None


def claude_command(tier: str, prompt: str, allow: List[str], budget: float, profile: Path = PROFILE) -> List[str]:
    # The default mode: with nobody to ask, Claude refuses every tool that
    # needs permission unless the allow list, or an allow rule in the user's
    # own settings, names it. The mode is named rather than left out, so a
    # defaultMode in those settings, such as acceptEdits, cannot change it.
    cmd = ["claude", "-p", prompt, "--model", tier,
           "--permission-mode", "default",
           "--settings", str(profile),
           "--setting-sources", "user,project",
           "--output-format", "json"]
    if budget > 0:
        cmd += ["--max-budget-usd", "%g" % budget]
    if allow:
        cmd += ["--allowedTools"] + list(allow)  # last: the flag takes every word after it
    return cmd


# Tools that only read. A job allowed nothing else runs under Codex read-only.
READ_ONLY_TOOLS = ("Read", "Grep", "Glob", "LS")
# What a read-only Codex run switches off besides the sandbox: the connectors
# (ChatGPT apps) and plugins, which the sandbox does not govern and which can
# send, and the browser, computer use and image generation.
CODEX_READ_ONLY_OFF = ("apps", "plugins", "remote_plugin", "browser_use", "browser_use_external",
                       "computer_use", "image_generation")


def read_only(allow: Iterable[str]) -> bool:
    """Whether a job allowed these tools only reads: Claude's allow list, read
    for Codex, which has no list of its own."""
    return all(tool in READ_ONLY_TOOLS for tool in allow)


def codex_command(tier: str, prompt: str, last_message: Path, allow: Iterable[str] = ()) -> List[str]:
    # A job that only reads gets a sandbox that writes nothing, none of the
    # user's own configuration (MCP servers, plugins, hooks, notify programs),
    # no connectors, no web search, and no session file left behind. Any
    # other job gets a sandbox that writes inside its folder, with the user's
    # configuration, connectors included: a mail job needs its mail.
    model = os.environ.get("GARRICK_CODEX_MODEL_%s" % tier.upper(), "").strip()
    cmd = ["codex", "exec"]
    if model:
        cmd += ["-m", model]
    if read_only(allow):
        cmd += ["--sandbox", "read-only", "--ignore-user-config", "--ephemeral", "-c", 'web_search="disabled"']
        for feature in CODEX_READ_ONLY_OFF:
            cmd += ["--disable", feature]
    else:
        cmd += ["--sandbox", "workspace-write"]
    cmd += ["-c", 'approval_policy="never"', "--skip-git-repo-check", "-o", str(last_message), prompt]
    return cmd


STOP_EVERY = 0.25           # seconds between two looks at a caller's `stop`


def call(cmd: List[str], cwd: Optional[Path], timeout: Optional[float], stdout=subprocess.PIPE,
         stop: Optional[Callable[[], bool]] = None) -> Tuple[int, str, str]:
    """Run the assistant's command: its exit code, stdout and stderr. Past
    `timeout` seconds it is asked to stop, then made to, and the code is 124.
    With `stop`, asked every STOP_EVERY seconds while it runs: once it says
    so, the call is ended the same way and the code is EXIT_STOPPED. The
    assistant stays in the job's process group, so job.py's watchdog still
    reaches it."""
    proc = subprocess.Popen(cmd, cwd=cwd, stdout=stdout,
                            stderr=subprocess.PIPE if stdout is subprocess.PIPE else subprocess.STDOUT,
                            stdin=subprocess.DEVNULL, text=True)
    until = time.time() + timeout if timeout and timeout > 0 else None
    try:
        while True:
            left = None if until is None else max(0.0, until - time.time())
            wait = left if stop is None else STOP_EVERY if left is None else min(left, STOP_EVERY)
            try:
                out, err = proc.communicate(timeout=wait)
                return proc.returncode, out or "", err or ""
            except subprocess.TimeoutExpired:
                if until is not None and time.time() >= until:
                    raise
                if stop is not None and stop():
                    proc.terminate()
                    try:
                        out, err = proc.communicate(timeout=10)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        out, err = proc.communicate()
                    return EXIT_STOPPED, out or "", err or ""
    except subprocess.TimeoutExpired:
        proc.terminate()
        try:
            out, err = proc.communicate(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
            out, err = proc.communicate()
        return EXIT_TIMEOUT, out or "", err or ""


def run(tier: str, prompt: str, allow: Iterable[str] = (), cwd: Optional[Path] = None,
        job: Optional[str] = None, timeout: Optional[float] = None,
        transcript: bool = True, stop: Optional[Callable[[], bool]] = None) -> Tuple[int, str]:
    """One headless turn. Returns the exit code and the assistant's final answer.
    With `timeout`, a call still going after that many seconds is stopped and
    returns 124 with whatever answer it had. With `transcript` false, a Codex
    run's output, prompt included, is thrown away instead of kept in the
    job's transcript: ask.py's choice, since Ask keeps no request text unless
    asked to. With `stop`, a callable asked while the call runs, a call it
    says to stop is ended and returns EXIT_STOPPED with no answer: the Ask
    box's Stop with Codex (#261, slice F). The ledger counts it all the same."""
    allow = list(allow)
    h = harness()
    if h not in HARNESSES:
        print("agent: GARRICK_HARNESS is %r; use claude or codex" % h, file=sys.stderr)
        return EXIT_USAGE, ""
    if tier not in TIERS:
        print("agent: tier %r; use %s" % (tier, ", ".join(TIERS)), file=sys.stderr)
        return EXIT_USAGE, ""
    profile = PROFILE
    problem = profile_problem(profile) if h == "claude" else None
    if problem:
        print("agent: the deny profile %s %s, so nothing was called. Copy headless-settings.json "
              "from Garrick's extras/jobs/ beside agent.py, or put those entries back." % (profile, problem),
              file=sys.stderr)
        return EXIT_USAGE, ""
    # ASK only as run()'s own argument, from ask.py: never from GARRICK_JOB,
    # which job.py sets to a scheduled job's name, so no job reaches Ask's budget.
    asked = job == ASK
    job = job or os.environ.get("GARRICK_JOB") or "manual"
    problem = None if asked else name_problem(job)
    if problem:
        print("agent: %s" % problem, file=sys.stderr)
        return EXIT_USAGE, ""
    ledger = ledger_path()
    now = time.time()
    budget = budget_of(job)
    reason = cap_reason(read_ledger(ledger, now), now, caps(budget), budget)
    if reason:
        print("agent: not run, %s. Raise %s or wait." % (reason, "GARRICK_CAP_ASK_*" if budget == ASK else "GARRICK_CAP_*"),
              file=sys.stderr)
        append_ledger(ledger, ledger_entry(now, job, tier, {}, 0, EXIT_CAP, refused=reason))
        return EXIT_CAP, ""

    start = time.time()
    if h == "claude":
        cmd = claude_command(tier, prompt, list(allow), _number("GARRICK_MAX_CALL_USD", DEFAULT_MAX_CALL_USD),
                             profile)
        try:
            code, out, err = call(cmd, cwd, timeout, stop=stop)
        except FileNotFoundError:
            print("agent: claude is not installed, or not on PATH", file=sys.stderr)
            return EXIT_MISSING, ""
        if err:
            sys.stderr.write(err)
        outcome = parse_claude_output(out)
        code = code or (1 if outcome["is_error"] else 0)
        if outcome["subtype"] == "error_max_budget_usd":
            # Stopped by its own budget: a cap, like a refusal, not a fault in the job.
            print("agent: the call passed its budget of $%g (GARRICK_MAX_CALL_USD) and was stopped"
                  % _number("GARRICK_MAX_CALL_USD", DEFAULT_MAX_CALL_USD), file=sys.stderr)
            code = EXIT_CAP
        if code == EXIT_TIMEOUT and timeout:
            print("agent: the call was stopped after %gs (--timeout)" % timeout, file=sys.stderr)
            if outcome.get("cost_usd") is None:
                # Stopped before the final result, so the call never said what it spent: an estimate, marked, never null.
                outcome["cost_usd"] = estimated_cost(tier, time.time() - start, _number("GARRICK_MAX_CALL_USD", DEFAULT_MAX_CALL_USD))
                outcome["estimated"] = True
    else:
        # Codex prints the whole run, prompt included. A job greps its answer for
        # sentinel lines the prompt also contains, so it gets the final message
        # alone and the transcript goes to a file beside the log. It holds what
        # the run read, zone material included, so it is rotated like the log.
        # Without `transcript`, nothing of the run is written anywhere.
        log_path = Path(os.environ.get("GARRICK_TRANSCRIPT") or jobs_dir() / ("%s.transcript.log" % job))
        if transcript:
            log_path.parent.mkdir(parents=True, exist_ok=True)
            rotate(log_path)
        with tempfile.TemporaryDirectory() as tmp:
            last = Path(tmp) / "last.txt"
            try:
                with (log_path.open("a", encoding="utf-8") if transcript else open(os.devnull, "w")) as log:
                    code, _, _ = call(codex_command(tier, prompt, last, allow), cwd, timeout, stdout=log, stop=stop)
            except FileNotFoundError:
                print("agent: codex is not installed, or not on PATH", file=sys.stderr)
                return EXIT_MISSING, ""
            text = last.read_text(encoding="utf-8", errors="replace") if last.exists() else ""
        outcome = {"text": text, "turns": None, "cost_usd": None, "denied": [], "subtype": None}
        if code == EXIT_TIMEOUT and timeout:
            print("agent: the call was stopped after %gs (--timeout)" % timeout, file=sys.stderr)
    append_ledger(ledger, ledger_entry(start, job, tier, outcome, time.time() - start, code))
    return code, outcome["text"]


# --------------------------------------------------------------------------- before a run


def login_ok(cwd: Optional[Path] = None) -> bool:
    """Whether the assistant can sign in from this run, without a model call.
    Only a definite no is False: a check that did not answer in time is not
    evidence of a lost sign-in."""
    return login_state(cwd) is not False


def login_state(cwd: Optional[Path] = None) -> Optional[bool]:
    """True when signed in, False when the assistant says it is not or is not
    installed, None when the check did not answer within 90 seconds. A Mac
    that sleeps during the check runs out its time on waking, and treating
    that as a lost sign-in would stop every assistant job that morning.
    Run from the workspace, never from `/`, where a scheduled job starts: an
    assistant started there can reach into ~/Desktop and set off a macOS
    permission prompt that nobody is there to answer."""
    cwd = cwd or Path.cwd()
    if harness() == "claude":
        cmd = ["claude", "auth", "status", "--json"]
    else:
        cmd = ["codex", "login", "status"]
    try:
        proc = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=90,
                              stdin=subprocess.DEVNULL)
    except FileNotFoundError:
        return False
    except subprocess.TimeoutExpired:
        return None
    out = (proc.stdout + proc.stderr).strip()
    if harness() == "claude":
        try:
            return bool(json.loads(proc.stdout).get("loggedIn"))
        except (ValueError, AttributeError):
            return proc.returncode == 0 and "not logged in" not in out.lower()
    low = out.lower()
    return "logged in" in low and "not logged in" not in low


def connectors_available(names: Iterable[str], listing: str) -> List[str]:
    """The names in `names` that no connected server in `listing` matches."""
    connected = []
    for line in listing.splitlines():
        low = line.lower()
        if not low.strip() or any(w in low for w in ("disabled", "failed", "needs auth", "checking")):
            continue
        # Claude prints "name: command - status"; Codex prints a table, name first.
        server = low.split(":", 1)[0].strip() if ":" in low else low.split()[0]
        if server != "name":
            connected.append(server)
    return [n for n in names if not any(n.lower() in s for s in connected)]


def requires(names: Iterable[str], cwd: Optional[Path] = None) -> int:
    """0 when every connector named is there, 6 when one is missing. A job that
    ran without its mail connector would report nothing found, every night,
    for a reason its log would never name."""
    names = [n for n in names if n]
    if not names:
        return 0
    cmd = ["claude", "mcp", "list"] if harness() == "claude" else ["codex", "mcp", "list"]
    try:
        listing = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=120,
                                 stdin=subprocess.DEVNULL).stdout
    except (FileNotFoundError, subprocess.TimeoutExpired):
        listing = ""
    missing = connectors_available(names, listing)
    if missing:
        print("agent: %s has no connector for %s. Job not started." % (harness(), ", ".join(missing)),
              file=sys.stderr)
        return EXIT_CONNECTOR
    return 0


def report_items(n: int) -> None:
    """How much real work this run did, for the idle alarm in job.py. Report
    nothing when unsure: a run that forgot to count is not a run that found
    nothing."""
    target = os.environ.get("GARRICK_ITEMS_FILE")
    if target:
        Path(target).write_text("%d\n" % n, encoding="utf-8")


def groups_file(pid: int) -> Path:
    """Where a job's command that runs work in process groups of its own (the
    nightly job's steps) records them, named after the command's process, so
    that job.py's stop_group() stops them too, even after a SIGKILL to the
    command."""
    return jobs_dir() / ("%d.groups" % pid)


def report_steps(steps: List[dict]) -> None:
    """The steps of a run made of several, as the nightly job's, for job.py to
    put in the heartbeat: each a dict with `step` and `exit`, and `seconds`
    and `tail`, the last lines it printed, or `skipped`, the reason it did not
    run."""
    target = os.environ.get("GARRICK_STEPS_FILE")
    if target:
        Path(target).write_text(json.dumps(steps) + "\n", encoding="utf-8")


def prefix_note(name: str) -> Optional[str]:
    """A line for a job of the user's whose name takes Garrick's prefix, or
    None. It never stops the job: the prefix only says whose a job is."""
    if name.lower().startswith(GARRICK_PREFIX) and name not in GARRICK_JOBS:
        return ("%s starts with %s, which marks Garrick's own jobs. It runs, but name a job of yours without "
                "it, so that it reads as yours" % (name, GARRICK_PREFIX))
    return None


def items_from(text: str) -> Optional[int]:
    """The number on the last `ITEMS <n>` line in an answer, or None. A prompt
    asks the assistant to end with that line when the job's count is the
    assistant's to make."""
    found = ITEMS_LINE.findall(text or "")
    return int(found[-1]) if found else None


def report_items_from(text: str) -> Optional[int]:
    """Report the count in an answer's `ITEMS <n>` line. No line, no report:
    not zero."""
    n = items_from(text)
    if n is not None:
        report_items(n)
    return n


# --------------------------------------------------------------------------- command line


def summary(entries: List[dict]) -> str:
    calls = [e for e in entries if not e.get("refused")]
    refused = len(entries) - len(calls)
    cost = sum(float(e.get("cost_usd") or 0) for e in calls)
    lines = ["%d call%s, $%.2f, %d refused by a cap" % (len(calls), "" if len(calls) == 1 else "s", cost, refused)]
    by_job: Dict[str, List[dict]] = {}
    for e in calls:
        by_job.setdefault(e.get("job", "?"), []).append(e)
    for job, rows in sorted(by_job.items()):
        spent = sum(float(e.get("cost_usd") or 0) for e in rows)
        # A request ended with Ask's Stop is billed with exit 1, but it did not
        # fail: the Assistant calls card reads it the same way (#294).
        failed = sum(1 for e in rows if e.get("exit") and e.get("subtype") != "stopped")
        denied = sorted({t for e in rows for t in e.get("denied") or []})
        line = "  %s: %d call%s, $%.2f" % (job, len(rows), "" if len(rows) == 1 else "s", spent)
        if failed:
            line += ", %d failed" % failed
        if denied:
            line += ", refused tools: %s" % ", ".join(denied)
        lines.append(line)
    return "\n".join(lines)


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="One unattended assistant turn, for a scheduled job.")
    sub = ap.add_subparsers(dest="command", required=True)
    r = sub.add_parser("run", help="run one turn; the prompt comes from --prompt, --prompt-file or stdin")
    r.add_argument("--tier", required=True, choices=TIERS)
    r.add_argument("--allow", action="append", default=[], help="a tool the assistant may use (Claude only)")
    given = r.add_mutually_exclusive_group()
    given.add_argument("--prompt", help="the prompt itself")
    given.add_argument("--prompt-file")
    r.add_argument("--cwd")
    r.add_argument("--timeout", type=float, help="seconds before the call is stopped, with exit 124")
    sub.add_parser("login", help="exit 1 when the assistant is not signed in")
    q = sub.add_parser("requires", help="exit 6 when a connector is missing")
    q.add_argument("names", nargs="+")
    i = sub.add_parser("items", help="report how much this run did, for the idle alarm")
    i.add_argument("count", type=int)
    f = sub.add_parser("items-from", help="report the last ITEMS <n> line of a file (- for stdin)")
    f.add_argument("file")
    l = sub.add_parser("ledger", help="what recent calls did and cost")
    l.add_argument("--hours", type=float, default=24)
    args = ap.parse_args(argv)

    if args.command == "run":
        if args.prompt is not None:
            prompt = args.prompt
        elif args.prompt_file:
            prompt = Path(args.prompt_file).read_text(encoding="utf-8")
        else:
            prompt = sys.stdin.read()
        if not prompt.strip():
            print("agent: empty prompt", file=sys.stderr)
            return EXIT_USAGE
        code, text = run(args.tier, prompt, args.allow, Path(args.cwd) if args.cwd else None,
                         timeout=args.timeout)
        if text:
            print(text if text.endswith("\n") else text + "\n", end="")
        return code
    if args.command == "login":
        state = login_state()
        if state is None:
            print("agent: %s did not answer the sign-in check in time" % harness(), file=sys.stderr)
        return 1 if state is False else 0
    if args.command == "requires":
        return requires(args.names)
    if args.command == "items":
        if args.count < 0:
            print("agent: a count is zero or more", file=sys.stderr)
            return EXIT_USAGE
        report_items(args.count)
        return 0
    if args.command == "items-from":
        source = sys.stdin if args.file == "-" else None
        try:
            text = source.read() if source else Path(args.file).read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            print("agent: %s" % exc, file=sys.stderr)
            return 0  # no count is no report, never a failed job
        report_items_from(text)
        return 0
    print(summary(read_ledger(ledger_path(), time.time(), args.hours)))
    return 0


# --------------------------------------------------------------------------- a prepared command (the channels' engine)


def run_prepared(cmd: List[str], tier: str, cwd: Optional[Path] = None, job: str = ASK, timeout: Optional[float] = None,
                 env: Optional[Mapping[str, str]] = None) -> Tuple[int, dict]:
    """One call of a command the caller built, under the same caps and into the same ledger as run(): the channels'
    engine (extras/status/engine.py) builds its own `claude -p` command, with its own tool list, hook and resumed
    session, and this counts it. Returns the exit code and what parse_claude_output() read from its output, plus the
    raw `session_id` and `usage` of the final JSON line when there is one. A call past a cap is not run."""
    ledger = ledger_path()
    now = time.time()
    budget = budget_of(job)
    reason = cap_reason(read_ledger(ledger, now), now, caps(budget), budget)
    if reason:
        append_ledger(ledger, ledger_entry(now, job, tier, {}, 0, EXIT_CAP, refused=reason))
        return EXIT_CAP, {"text": "", "refused": reason, "session_id": None, "usage": {}}
    start = time.time()
    try:
        # The binding the engine's hook and its servers read goes in through env(1), so call() is as it always was.
        prefix = ["/usr/bin/env"] + ["%s=%s" % (k, v) for k, v in (env or {}).items()] if env else []
        code, out, err = call(prefix + list(cmd), cwd, timeout)
    except FileNotFoundError:
        return EXIT_MISSING, {"text": "", "refused": "the assistant is not installed, or not on PATH", "session_id": None, "usage": {}}
    outcome = parse_claude_output(out)
    code = code or (1 if outcome["is_error"] else 0)
    estimate = globals().get("estimated_cost")        # the jobs release's estimate; absent from a tree without it
    if code == EXIT_TIMEOUT and outcome.get("cost_usd") is None and estimate:
        # Stopped before the final result, so the call never said what it spent: an estimate, marked, never null.
        outcome["cost_usd"] = estimate(tier, time.time() - start, _number("GARRICK_MAX_CALL_USD", DEFAULT_MAX_CALL_USD))
        outcome["estimated"] = True
    extra = {"session_id": None, "usage": {}, "tool_results": tool_results(out)}
    for line in reversed((out or "").strip().splitlines()):
        try:
            data = json.loads(line)
        except ValueError:
            continue
        if isinstance(data, dict) and ("result" in data or data.get("type") == "result"):
            extra = dict(extra, session_id=data.get("session_id"), usage=data.get("usage") if isinstance(data.get("usage"), dict) else {})
            break
    append_ledger(ledger, ledger_entry(start, job, tier, outcome, time.time() - start, code))
    return code, dict(outcome, **extra)


if __name__ == "__main__":
    sys.exit(main())
