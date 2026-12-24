#!/usr/bin/env python3
"""A scheduled job: Garrick's one nightly run, eight steps in order (#276, #550).

    python3 nightly.py --workspace /Users/<you>/Garrick [--scope Zones/Work]... [--digest]
                       [--also FOLDER]... [--moved OLD=NEW]... [--only STEP]...

1. **hooks**: the wall check in every zone, in `Wikis/` and in each repository inside a project that lacks it, through the
   workspace's own `check.py --install-hooks` (#550). It writes the four hooks a repository is missing and never replaces a
   hook that is not Garrick's: that one is left as it is, and the Context card asks about it. Skipped when check.py is not
   there. It runs before nurture, so the night's check no longer finds what it installed.
2. **nurture**: Context Nurture's mechanical kind, as nurture_sweep.py runs
   it, with `--scope` and `--digest` passed on. It runs check.py in full,
   the night's only full check.
3. **answers**: `work_in.py`, which works in the answers to the Context card's questions that still wait (#550). It makes one
   assistant call for each answer, the oldest first, under the jobs' own caps and deny profile, and commits each when
   its call ends (#629); none for a place with nothing waiting. What it cannot work in is kept for the Context card to ask about.
   Skipped when the status page extra is not there.
4. **tidy**: `tidy.py`, which tidies pages nobody needs to be asked about, one commit each, with Undo in the Context tab
   (#970). At most ten assistant calls and three dollars a night. It has no limit of its own in LIMITS: it runs in the time
   the steps before it left unused, never more than TIDY_MOST, and is skipped when less than TIDY_FLOOR is left. Skipped
   when the status page extra is not there.
5. **effort**: `System/status/effort.py --record`, with `--also` and
   `--moved` passed on, so the Effort view keeps the days Claude Code's
   transcripts lose after 30. Skipped when the status page extra is not
   there.
6. **recall**: `System/tools/recall.py nightly`: write the sessions Claude
   Code and Codex kept since the last run to the gitignored `.sessions/`
   folders (Claude Code deletes its transcripts after 30 days by default),
   then bring Recall's search indexes up to date (#341). Skipped when the
   tool is not there.
7. **nightly.local**: the workspace's own nightly checks,
   `System/jobs/nightly.local`, run in the workspace when the file exists
   and is executable. Garrick never ships or changes it. Without it the
   step is skipped, and that is no fault.
8. **status**: `System/status/status.py --same-flags`, the status extra's duties: the outbox, the check's kept result, so
   the app shows the state after the fixes, and the release check; then Explore's page, with the `--no-graph` and
   `--no-cmux` a person chose. It builds no page (0.98.0), and its one line in the log says what ran. Skipped when the
   status extra is not there.

`--only STEP`, repeatable, runs those steps alone, in the order above, and leaves out the release check; a name that is
not a step is a usage error and runs nothing. A second computer that you work on runs `--only effort --only recall`
(the `gr-sessions` job), so that its sessions are kept while the other computer does the rest.

Each step runs whatever happened in the steps before it, in a process group
of its own, with a time limit of its own: one that hangs is stopped with
everything it started, git included, and the rest still run. Its output goes
to the job's log as it comes. The exit code is 0 when every step exited 0
and 1 when any did not, so any failure turns the job red and none reads as a
code job.py gives a meaning of its own (75, skipped; 8, a spending cap).
Each step's own exit code, its seconds and its last lines go to job.py
through GARRICK_STEPS_FILE (agent.report_steps), and the heartbeat and the
reason say which step failed and how. A stop asked of this script (SIGTERM
from job.py's watchdog or launchctl bootout) stops the step running first.

Only the answers step and the tidy step call an assistant, and only when an answer or an untidy page waits; their calls
count against the jobs' caps.
nightly.local should call none: a check that needs the assistant is a
job of its own, with `--agent`. Run it through job.py, so it has a log, a
lock and a watchdog:

    python3 job.py gr-nightly --cwd /Users/<you>/Garrick --timeout 3600 -- \\
        /usr/bin/python3 /Users/<you>/Garrick/System/jobs/nightly.py \\
        --workspace /Users/<you>/Garrick --digest

Standard library only, Python 3.9 or later.
"""

from __future__ import annotations

import argparse
import collections
import os
import re
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import List, Optional, Tuple

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import agent  # noqa: E402

NURTURE = HERE / "nurture_sweep.py"
WORK_IN = HERE / "work_in.py"
TIDY = HERE / "tidy.py"
STATUS = HERE.parent / "status"            # System/status beside System/jobs, as extras/status is beside extras/jobs
LOCAL = ("System", "jobs", "nightly.local")
# Seconds each step may take. Their sum stays MARGIN under the plist's --timeout 3600, so that a slow night is ended by a step's own
# limit and never by the job's watchdog stopping the step that is left (a test holds it). Recall's is short because its extract reads
# only the transcripts that are new (#558); effort keeps 300, since 600 would not fit under the margin. Answers has 600: one assistant call is given the step's limit less 20
# seconds, the one call of the first night of 0.68.0 was stopped at 360 (#566), and two calls of ordinary size must fit (#926); nurture
# gave up the time, and its partial runs go on next night.
LIMITS = {"hooks": 30, "nurture": 1290, "answers": 600, "effort": 300, "recall": 180, "nightly.local": 600, "status": 480}
# The step names, in the order they run: what --only takes. A step is added here (its limit) and in steps().
STEPS = ("hooks", "nurture", "answers", "tidy", "effort", "recall", "nightly.local", "status")
MARGIN = 120
# The tidy step's seconds (#970). The LIMITS above fill the hour to MARGIN (3480 of 3600), so it has none of its own: it gets what the
# steps before it did not use, between these two, and the steps after it keep their whole limits (tidy_seconds).
TIDY_MOST = 1200
TIDY_FLOOR = 180
TIDY_STOP = 20              # the step stops itself this long before it would be stopped
# Seconds of the recall step kept for bringing the search indexes up to date: its extract stops that long before the step's limit.
RECALL_BUILD = 60
PARTIAL = re.compile(r"partial, (\d+) written")
TAIL = 10
EXIT_TIMEOUT = 124
EXIT_FAILED = 1
# Seconds between SIGTERM and SIGKILL to a step's group: well under job.py's
# STOP_GRACE (5), so that when job.py is stopped, and stops this script, the
# step is gone before job.py's SIGKILL reaches this script.
GRACE = 2
NOT_EXECUTABLE = "not executable (chmod +x %s)"
_running: List[subprocess.Popen] = []      # the step under way, for a stop asked of this script
_starting = False                          # a step is being started: a stop waits until it is recorded
_deferred: List[int] = []


def steps(ws: Path, args: argparse.Namespace) -> List[Tuple[str, Optional[List[str]], str]]:
    """(step, command, why it is skipped) for the eight steps, in order. A
    step with no command is skipped."""
    nurture = [sys.executable, str(NURTURE), "--workspace", str(ws)]
    for scope in args.scope:
        nurture += ["--scope", scope]
    if args.digest:
        nurture.append("--digest")
    effort = [sys.executable, str(STATUS / "effort.py"), "--workspace", str(ws), "--record"]
    for a in args.also:
        effort += ["--also", a]
    for m in args.moved:
        effort += ["--moved", m]
    local = ws.joinpath(*LOCAL)
    check = ws / "System" / "tools" / "check.py"
    out = [("hooks", [sys.executable, str(Path(__file__).resolve()), "--workspace", str(ws), "--install-hooks-step"], "") if check.is_file()
           else ("hooks", None, "no System/tools/check.py"),
           ("nurture", nurture, ""),
           ("answers", [sys.executable, str(WORK_IN), "--workspace", str(ws), "--limit", str(LIMITS["answers"])], "") if (STATUS / "questions_panel.py").is_file() and WORK_IN.is_file()
           else ("answers", None, "no System/status/questions_panel.py"),
           ("tidy", [sys.executable, str(TIDY), "--workspace", str(ws)], "") if (STATUS / "finding_queue.py").is_file() and TIDY.is_file()
           else ("tidy", None, "no System/status/finding_queue.py"),
           ("effort", effort, "") if (STATUS / "effort.py").is_file() else ("effort", None, "no System/status/effort.py"),
           ("recall", [sys.executable, str(ws / "System" / "tools" / "recall.py"), "--root", str(ws), "nightly",
                       "--limit", str(LIMITS["recall"] - RECALL_BUILD)], "")
           if (ws / "System" / "tools" / "recall.py").is_file() else ("recall", None, "no System/tools/recall.py"),
           ("nightly.local", [str(local)], "") if local.is_file() and os.access(str(local), os.X_OK)
           else ("nightly.local", None, NOT_EXECUTABLE % local if local.is_file() else "none"),
           ("status", [sys.executable, str(STATUS / "status.py"), "--workspace", str(ws), "--same-flags"], "")
           if (STATUS / "status.py").is_file() else ("status", None, "no System/status/status.py")]
    return out


def tidy_seconds(used: float, later: List[str]) -> float:
    """The tidy step's time: the night's whole time, less what has run (`used` seconds) and the full limit of each step still to come."""
    return min(TIDY_MOST, sum(LIMITS.values()) - used - sum(LIMITS[s] for s in later))


RELEASE_TOOL = ("System", "tools", "release.py")
RELEASE_LIMIT = 90         # seconds for the question to GitHub


def release_check(ws: Path) -> Optional[int]:
    """Before the steps: `release.py latest --background`, which asks GitHub
    only when the release notice is switched on and due (a day, or the seven
    days `release-notice-every` holds) and sends the `release` notice once
    for a newer release. It tells and never updates: nothing scheduled calls
    `release.py update`. None when the tool is not there; a failure is
    silent, as the question always was."""
    tool = ws.joinpath(*RELEASE_TOOL)
    if not tool.is_file():
        return None
    try:
        return subprocess.run([sys.executable, str(tool), "--root", str(ws), "latest", "--background"], cwd=str(ws),
                              stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              timeout=RELEASE_LIMIT).returncode
    except (OSError, subprocess.SubprocessError):
        return None


def stop_group(proc: subprocess.Popen) -> None:
    """SIGTERM to the step's whole process group, then SIGKILL to whatever of
    it is left: a step's children, such as git, never outlive it."""
    for sig, wait in ((signal.SIGTERM, GRACE), (signal.SIGKILL, GRACE)):
        try:
            os.killpg(proc.pid, sig)
        except OSError:
            return                              # the group has gone
        try:
            proc.wait(timeout=wait)
        except subprocess.TimeoutExpired:
            pass


def run_step(cmd: List[str], cwd: Path, limit: float) -> Tuple[int, List[str], float]:
    """Run one step in a process group of its own, its output, standard
    error included, passed on to the log as it comes; (exit, last lines,
    seconds). Past `limit`, the whole group is stopped and the step exits 124."""
    env = {k: v for k, v in os.environ.items() if k != "GARRICK_STEPS_FILE"}    # the steps file is this script's
    env["GARRICK_WORKSPACE"] = str(cwd)
    start = time.time()
    tail: collections.deque = collections.deque(maxlen=TAIL)

    def said(line: str) -> None:
        line = line.rstrip("\n")
        if line.strip():
            print("  " + line, flush=True)
            tail.append(line[:300])

    global _starting
    _starting = True                            # a stop now waits until the step is in _running and on record
    proc = None
    try:
        proc = subprocess.Popen(cmd, cwd=str(cwd), env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True, errors="replace", start_new_session=True)
        _running.append(proc)
        record_group(proc.pid, time.time())
    except OSError as exc:
        said("could not start: %s" % exc)
    finally:
        _starting = False                       # whatever Popen raised: a stop is never held for good
    if _deferred:
        stopped(_deferred[0], None)
    if proc is None:
        return 127, list(tail), time.time() - start
    pump = threading.Thread(target=lambda: [said(line) for line in proc.stdout], daemon=True)
    pump.start()
    try:
        code = proc.wait(timeout=limit)
    except subprocess.TimeoutExpired:
        stop_group(proc)
        code = EXIT_TIMEOUT
    finally:
        if proc in _running:                    # a stop asked meanwhile has cleared it
            _running.remove(proc)
        record_group(None)
    try:
        os.killpg(proc.pid, signal.SIGKILL)     # anything the step left behind in its group
    except OSError:
        pass
    pump.join(timeout=GRACE)
    if code == EXIT_TIMEOUT:
        said("stopped after %ds, with everything it started" % limit)
    return code, list(tail), time.time() - start


def record_group(group: Optional[int], started: float = 0.0) -> None:
    """Keep the running step's process group where job.py's stop_group()
    finds it (agent.groups_file(), named after this process), with when the
    step started, so that job.py kills the group only while its first process
    is still that step: a SIGKILL to this script, which it cannot catch,
    still leaves no step behind. None takes the record away."""
    path = agent.groups_file(os.getpid())
    try:
        if group is None:
            path.unlink(missing_ok=True)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("%d %.3f\n" % (group, started), encoding="utf-8")
    except OSError:
        pass                                    # no record: this script's own stop still stops the step


def stopped(signum, frame):
    """Asked to stop: stop the step under way with its group, then go. A stop
    that comes while a step is being started waits until it is recorded."""
    if _starting:
        _deferred.append(signum)
        return
    for proc in list(_running):
        stop_group(proc)
    _running.clear()
    _deferred.clear()
    record_group(None)
    raise SystemExit(128 + signum)


def install_hooks_step(ws: Path) -> int:
    """The `hooks` step: the workspace's `check.py --install-hooks`, output passed on. That tool exits 1 when it leaves a hook of
    the user's own as it is, which is no fault of the night: the Context card asks about that one. The step is red only when the
    tool could not run at all."""
    r = subprocess.run([sys.executable, "-B", str(ws / "System" / "tools" / "check.py"), "--root", str(ws), "--install-hooks"],
                       cwd=str(ws), stdin=subprocess.DEVNULL, capture_output=True, text=True)
    print(r.stdout, end="")
    print(r.stderr, end="")
    if r.returncode and not (r.stdout.strip() or r.stderr.strip()):
        return r.returncode
    if r.returncode and "Traceback" in r.stderr:
        return r.returncode
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Garrick's nightly run: nurture, the effort record, your own checks, the status duties.")
    ap.add_argument("--workspace", required=True)
    ap.add_argument("--scope", action="append", default=[], help="for nurture: a zone, project or wiki; repeat for more")
    ap.add_argument("--digest", action="store_true", help="for nurture: send its one line as the Context summary notice")
    ap.add_argument("--install-hooks-step", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument("--also", action="append", default=[], metavar="FOLDER",
                    help="for effort: a folder the workspace used to live in (repeatable)")
    ap.add_argument("--moved", action="append", default=[], metavar="OLD=NEW",
                    help="for effort: a folder renamed or moved, its old path and its path now (repeatable)")
    ap.add_argument("--only", action="append", default=[], metavar="STEP",
                    help="run this step alone (repeatable; %s), with no release check" % ", ".join(STEPS))
    args = ap.parse_args(argv)
    unknown = sorted(set(args.only) - set(STEPS))
    if unknown:
        print("nightly: no step is called %s; the steps are %s. Nothing was run." % (", ".join(unknown), ", ".join(STEPS)),
              file=sys.stderr)
        return agent.EXIT_USAGE
    ws = Path(args.workspace).expanduser().resolve()
    if not (ws / "System").is_dir():
        print("nightly: %s is not a workspace: it has no System/ folder" % ws, file=sys.stderr)
        return agent.EXIT_USAGE
    if args.install_hooks_step:
        return install_hooks_step(ws)
    before = {sig: signal.signal(sig, stopped) for sig in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT)}
    try:
        return run_steps(ws, args)
    finally:
        for sig, handler in before.items():
            signal.signal(sig, handler)


def run_steps(ws: Path, args: argparse.Namespace) -> int:
    done: List[dict] = []
    only = getattr(args, "only", None)
    began = time.time()
    if not only:
        release_check(ws)
    plan = [s for s in steps(ws, args) if not only or s[0] in only]
    for n, (step, cmd, why) in enumerate(plan):
        limit = LIMITS.get(step, 0)
        if step == "tidy" and cmd is not None:
            limit = int(tidy_seconds(time.time() - began, [s for s, c, _ in plan[n + 1:] if c is not None]))
            if limit < TIDY_FLOOR:
                cmd, why = None, "the steps before it left no time"
            else:
                cmd = cmd + ["--limit", str(limit - TIDY_STOP)]
        if cmd is None:
            print("nightly: %s skipped: %s" % (step, why))
            done.append({"step": step, "exit": 0, "skipped": why})
        else:
            print("nightly: %s" % step)
            code, tail, seconds = run_step(cmd, ws, limit)
            partial = next((m.group(0) for line in reversed(tail) for m in [PARTIAL.search(line)] if m), "") if not code else ""
            print("nightly: %s exit %d (%ds)%s" % (step, code, seconds, ", " + partial + ", the rest next night" if partial else ""))
            done.append({"step": step, "exit": code, "seconds": round(seconds), "tail": tail})
            if partial:
                done[-1]["partial"] = partial
        agent.report_steps(done)                  # after each step, so a run stopped midway still says how far it got
    failed = [d for d in done if d["exit"]]
    print("nightly: %s" % ", ".join("%s %s" % (d["step"], "skipped" if "skipped" in d else "partial" if d.get("partial") else "ok" if not d["exit"]
                                                else "exit %d" % d["exit"]) for d in done))
    return EXIT_FAILED if failed else 0         # each step's own code is in the steps, and so in the heartbeat


if __name__ == "__main__":
    sys.exit(main())
