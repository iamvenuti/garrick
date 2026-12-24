#!/usr/bin/env python3
"""fetch_job.py: one scheduled job that brings in what waits at each of your sources (#976). Plain code, no assistant.

    python3 fetch_job.py --workspace /Users/<you>/Garrick [--only NAME]... [--limit SECONDS]

The sources are declared in `System/fetch-sources.json`, a file of yours: Garrick ships none, and an update never writes it.

    {"sources": [
      {"name": "mail-work", "title": "Mail, Work", "timeout": 300,
       "command": ["/usr/bin/python3", "~/garrick/extras/fetch/imap_fetch.py", "--config", "~/.config/garrick/work-mail.json"]}
    ]}

`name` is lower-case letters, digits, `.`, `_` and `-`, at most 40, and its own; `title` is optional; `timeout` is a number of
seconds from 5 to 1800 (300 when left out); `command` is a list of words, run without a shell from the workspace, `~` expanded.

A source saves what is new into an inbox and decides nothing about where an item goes. It exits 0 when it answered, even with
nothing, and prints `ITEMS <n>`. Nothing else it prints is read, kept or logged: not a subject, a sender or a title.

- Each command runs in a process group of its own, and the whole group ends at the source's limit, and when this job is stopped.
- A source that fails, times out or answers without an `ITEMS` line is tried once more, after the others. It never stops them.
  A source that still fails fails the run, and the heartbeat names it.
- The whole run stays within `--limit` (3000 s), under the plist's `--timeout 3300`: each try gets its own limit or a fair
  share of the time left, whichever is less, so a source that never ends cannot take the time of the ones after it.
- The last result of each source is kept in `fetch.sources.json` in the jobs folder: `title`, `last_try`, `last_ok` (the last
  answer), `last_item`, `items` and `error`. It is replaced whole after each try.

A file that is not there is no failure: the run says how to make one and exits 0. Run it through job.py; see
`launchd/garrick.gr-fetch.plist`. A job a source starts with `job.py --agent --detach` is listed as started by fetch.

Standard library only, Python 3.9 or later.
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import agent  # noqa: E402
import nightly  # noqa: E402

SOURCES = ("System", "fetch-sources.json")
STATE = "fetch.sources.json"                  # in the jobs folder
NAME_RE = re.compile(r"\A[a-z0-9][a-z0-9._-]{0,39}\Z")
COUNT_RE = re.compile(rb"\AITEMS (\d{1,6})\s*\Z")
DEFAULT_TIMEOUT, MIN_TIMEOUT, MAX_TIMEOUT = 300, 5, 1800
LIMIT = 3000                                  # seconds for the whole run; the plist's --timeout is 3300
RETRY_AFTER = 30                              # seconds before the second tries: a Mac just awake has no network yet
GRACE = 2                                     # seconds between SIGTERM and SIGKILL to a source's group
EXIT_TIMEOUT = 124
_running: List[subprocess.Popen] = []
_stopped: List[int] = []


class Broken(Exception):
    """The sources file cannot be used at all. The message names the fault and holds nothing of the file."""


# ---- the sources file ------------------------------------------------------------------------------------------------

def _fault(entry: dict, names: set) -> str:
    name, command, timeout, title = entry.get("name"), entry.get("command"), entry.get("timeout", DEFAULT_TIMEOUT), entry.get("title", "")
    if not isinstance(name, str) or not NAME_RE.match(name):
        return "its name must be lower-case letters, digits, . _ and -, at most 40"
    if name in names:
        return "another source has its name"
    if not isinstance(command, list) or not command or not all(isinstance(w, str) and w for w in command):
        return "its command must be a list of words"
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not MIN_TIMEOUT <= timeout <= MAX_TIMEOUT:
        return "its timeout must be a number of seconds from %d to %d" % (MIN_TIMEOUT, MAX_TIMEOUT)
    if not isinstance(title, str):
        return "its title must be text"
    return ""


def load_sources(path: Path) -> List[dict]:
    """The declared sources, in the file's order, each with a `fault` that is empty when it can run."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise Broken("is not JSON at line %d, column %d" % (exc.lineno, exc.colno))
    except (OSError, UnicodeError):
        raise Broken("cannot be read")
    entries = data.get("sources") if isinstance(data, dict) else None
    if not isinstance(entries, list):
        raise Broken("holds no list called sources")
    out, names = [], set()
    for number, entry in enumerate(entries, 1):
        entry = entry if isinstance(entry, dict) else {}
        fault = _fault(entry, names)
        name = entry.get("name")
        safe = name if isinstance(name, str) and NAME_RE.match(name) and name not in names else "source-%d" % number
        title = entry.get("title")
        title = " ".join(title.split())[:40] if isinstance(title, str) and title.strip() else safe
        names.add(safe)
        out.append({"name": safe, "title": title, "fault": fault,
                    "timeout": float(entry.get("timeout", DEFAULT_TIMEOUT)) if not fault else 0.0,
                    "command": [os.path.expanduser(w) for w in entry["command"]] if not fault else []})
    return out


# ---- one try ----------------------------------------------------------------------------------------------------------

def stop_asked(signum, frame) -> None:
    _stopped.append(signum)
    for proc in list(_running):
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except OSError:
            pass


def run_source(command: List[str], ws: Path, limit: float) -> Tuple[int, Optional[int], float, str]:
    """(exit, items, seconds, why) of one try. Its output is read for the `ITEMS` line and nothing else."""
    env = {k: v for k, v in os.environ.items() if k not in ("GARRICK_STEPS_FILE", "GARRICK_ITEMS_FILE")}
    env["GARRICK_WORKSPACE"] = str(ws)
    start = time.time()
    try:
        proc = subprocess.Popen(command, cwd=str(ws), env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, start_new_session=True)
    except (OSError, ValueError):
        return 127, None, 0.0, "could not start"
    _running.append(proc)
    nightly.record_group(proc.pid, time.time())       # job.py kills this group should this script be killed outright
    if _stopped:
        stop_asked(_stopped[0], None)
    found: List[int] = []

    def read() -> None:
        at_start = True
        try:
            for line in iter(lambda: proc.stdout.readline(200), b""):
                m = COUNT_RE.match(line) if at_start else None
                if m:
                    found.append(int(m.group(1)))
                at_start = line.endswith(b"\n")
        except (OSError, ValueError):
            pass

    reader = threading.Thread(target=read, daemon=True)
    reader.start()
    timed_out = False
    try:
        code = proc.wait(timeout=limit)
    except subprocess.TimeoutExpired:
        timed_out = True
        nightly.stop_group(proc)
        code = EXIT_TIMEOUT
    try:
        os.killpg(proc.pid, signal.SIGKILL)         # anything it left in its group
    except OSError:
        pass
    reader.join(timeout=GRACE)
    _running.remove(proc)
    nightly.record_group(None)
    seconds = time.time() - start
    items = found[-1] if found else None
    if timed_out:
        why = "timed out after %d s" % limit
    elif code:
        why = "exited with code %d" % code
    elif items is None:
        code, why = 1, "answered without an ITEMS line"
    else:
        why = ""
    return code, items, seconds, why


# ---- what is kept -----------------------------------------------------------------------------------------------------

def read_state(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def write_state(path: Path, state: dict) -> None:
    """Written beside and renamed over, so a crash leaves the old file or the new one, whole."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".fetch-sources-")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=1, sort_keys=True)
        f.write("\n")
    os.replace(tmp, str(path))


def record(state: dict, source: dict, items: int, why: str) -> None:
    now = datetime.datetime.now().isoformat(timespec="seconds")
    kept = state.get(source["name"])
    kept = dict(kept) if isinstance(kept, dict) else {}
    kept.update(title=source["title"], last_try=now, items=items, error=why)
    if not why:
        kept["last_ok"] = now
    if items:
        kept["last_item"] = now
    state[source["name"]] = kept


# ---- the run ----------------------------------------------------------------------------------------------------------

def share(sources: List[dict], at: int, left: float) -> float:
    """What the source at `at` may take of the time left: its own limit, or a fair share when the later ones need the rest."""
    later = sum(s["timeout"] for s in sources[at + 1:])
    return min(sources[at]["timeout"], max(left / (len(sources) - at), left - later))


def run(ws: Path, sources: List[dict], limit: float, retry_after: float, state_path: Path, declared: List[str]) -> int:
    deadline = time.time() + limit
    state = {k: v for k, v in read_state(state_path).items() if k in declared}
    done: Dict[str, dict] = {}
    for source in sources:
        if source["fault"]:
            print("fetch: %s failed: %s" % (source["name"], source["fault"]), flush=True)
            done[source["name"]] = {"exit": 1, "items": 0, "seconds": 0, "why": source["fault"]}
            record(state, source, 0, source["fault"])
    write_state(state_path, state)
    waiting = [s for s in sources if not s["fault"]]
    for attempt in (1, 2):
        if attempt == 2:
            waiting = [s for s in waiting if done[s["name"]]["exit"]]
            if not waiting or _stopped:
                break
            time.sleep(min(retry_after, max(0.0, deadline - time.time())))
        for at, source in enumerate(waiting):
            if _stopped:
                break
            name = source["name"]
            before = done.get(name, {"items": 0, "seconds": 0})
            allowed = share(waiting, at, deadline - time.time())
            if allowed < 1:
                code, items, seconds, why = EXIT_TIMEOUT, None, 0.0, "not tried: the run's time was used up"
            else:
                code, items, seconds, why = run_source(source["command"], ws, allowed)
            if _stopped:
                break
            total = before["items"] + (items or 0)
            done[name] = {"exit": code, "items": total, "seconds": round(before["seconds"] + seconds), "why": why}
            record(state, source, total, why)
            write_state(state_path, state)
            print("fetch: %s, try %d: %s (%ds)" % (name, attempt, why or "%d item%s" % (items, "" if items == 1 else "s"), seconds),
                  flush=True)
    if _stopped:
        return 128 + _stopped[0]
    answered = [d for d in done.values() if not d["exit"]]
    if answered or any(d["items"] for d in done.values()):
        agent.report_items(sum(d["items"] for d in done.values()))
    agent.report_steps([{"step": s["title"], "exit": done[s["name"]]["exit"], "seconds": done[s["name"]]["seconds"],
                         "tail": [done[s["name"]]["why"]] if done[s["name"]]["why"] else []} for s in sources])
    failed = [s["name"] for s in sources if done[s["name"]]["exit"]]
    if failed:
        print("fetch: failed: %s" % ", ".join(failed))
    return 1 if failed else 0


def how_to(path: Path) -> str:
    return ("fetch: no sources yet. Make %s with a list called sources, each with a name, a title, a command and a timeout; "
            "docs/extras/ways-in.md has an example." % path)


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Bring in what waits at each of your sources.")
    ap.add_argument("--workspace", required=True)
    ap.add_argument("--only", action="append", default=[], metavar="NAME", help="one source by its name; repeat for more")
    ap.add_argument("--limit", type=float, default=LIMIT, help="seconds for the whole run (%d)" % LIMIT)
    ap.add_argument("--retry-after", type=float, default=RETRY_AFTER, help=argparse.SUPPRESS)
    args = ap.parse_args(argv)
    ws = Path(args.workspace).expanduser().resolve()
    if not (ws / "System").is_dir():
        print("fetch: %s is not a workspace: it has no System/ folder" % ws, file=sys.stderr)
        return agent.EXIT_USAGE
    path = ws.joinpath(*SOURCES)
    if not path.exists():
        if args.only:
            print("fetch: no source is called %s. %s" % (", ".join(args.only), how_to(path)), file=sys.stderr)
            return agent.EXIT_USAGE
        print(how_to(path))
        return 0
    try:
        sources = load_sources(path)
    except Broken as exc:
        print("fetch error: %s %s" % (path.name, exc), file=sys.stderr)
        return 1
    declared = [s["name"] for s in sources]
    unknown = sorted(set(args.only) - set(declared))
    if unknown:
        print("fetch: no source is called %s. Nothing was run." % ", ".join(unknown), file=sys.stderr)
        return agent.EXIT_USAGE
    chosen = [s for s in sources if not args.only or s["name"] in args.only]
    before = {sig: signal.signal(sig, stop_asked) for sig in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT)}
    del _stopped[:]
    try:
        return run(ws, chosen, args.limit, args.retry_after, agent.jobs_dir() / STATE, declared)
    finally:
        for sig, handler in before.items():
            signal.signal(sig, handler)


if __name__ == "__main__":
    sys.exit(main())
