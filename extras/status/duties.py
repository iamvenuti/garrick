#!/usr/bin/env python3
"""duties.py: the owners of the three things a page build does in passing (0.93.1), and the tidy-ups a person's Refresh starts (0.97.0).

`extras/status/duties.py`. A page build (`status.py`) replays the outbox, keeps the check's result and starts the release
check, as a side effect of drawing a page. Each has an owner here that needs no page build: it imports nothing that draws
the page, and never runs `status.py`'s `main`. The page build keeps its own calls until the page goes (0.94.0), so a build
still does what it did.

    python3 duties.py --workspace /path/to/workspace [outbox] [check] [release]

The command line runs the three and never `tidy`: a call from a shell or a job is nobody present, and is refused.

| Duty | What it does | When it runs | What it writes |
|---|---|---|---|
| `outbox` | On a server, applies what each zone's outbox holds, through `page_action.py` with its lock, commit and wall check; on a roaming machine, turns a Todo tick made by hand into a queued request; on a solo machine, nothing (#612) | The Mac app asks the read helper at launch and at each page build; the nightly job through its page build | The zones' Todo files and outbox folders, as `outbox.py` does |
| `check` | Runs the workspace's `check.py --json` (`--quick` where it has it) and keeps the result | The same | `System/generated/status.check.json`, beside the page and never committed |
| `server` | On a laptop copy only: sends the notice that the home server left no sign of life for longer than its limit, once a day, and one when it is back (#931), by the workspace's `server_sign.py` and `notifications.py`. Never named: it goes with each run of `release`, which the app asks for at its start, at Refresh and each hour | The same | `server-sign.json` in the jobs folder, outside the workspace |
| `release` | Starts `release.py latest --background` in a process of its own, only when the release notice is switched on and has not asked within its cadence | The same | `System/generated/garrick-release.json`, by `release.py`; the one duty that can reach the network, and only so |
| `tidy` | Starts the tidy-ups Garrick may make itself (#763), in a process of their own, through `finding_queue.tidy_asked`: the long notes' older entries to history, one commit each with Undo | Only on a person's Refresh in the app (0.97.0, decision 5): the helper passes `asked`, and nothing else does. Never from the command line, the nightly job or a background process | What `finding_queue.py tidy` writes; no page |

**Who runs a duty.** With the app open, its read helper (`live.py`) runs them when the app asks. With the app closed, the
nightly job's page build does, as before. With neither, nobody does: a workspace with no app and no jobs extra runs no duty.

**One at a time.** Each duty takes an exclusive lock on its own file under `System/generated/` (`status-duty-<name>.lock`,
`flock`, never waited for). A runner that finds it held does not run the duty and says `busy`. The lock is the runners'
own: a page build does not take it, and keeps the guards it had (the outbox's journal and applied ids, the release
cadence). The lock file holds nothing and is never committed. On a disk that refuses `flock` altogether no duty runs, and each
answers `{"no-lock": true}`, apart from `busy`; the command line says it in one line on standard error, and the helper in an
`error` line (`no-lock`).

Standard library only, Python 3.9 or later.
"""
from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import errno
import fcntl
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Callable, Dict, Iterator, List, Optional

HERE = Path(__file__).resolve().parent
DUTIES = ("outbox", "check", "release")
ASKED_ONLY = ("tidy",)                    # a duty only a person's Refresh starts (0.97.0, decision 5): never the command line or a job
WITH_RELEASE = "server"                   # the duty that goes with each run of `release` on a laptop copy (#931), and is never named
NOT_ASKED = {"started": False, "why": "not asked"}
NO_LOCK_LINE = "No duty ran: this disk does not allow file locks, so nothing here can run one at a time."
GENERATED = ("System", "generated")
CHECK_FILE = "status.check.json"          # status.py's check_file(System/generated/status.html), which the core reads back
CHECK_TIMEOUT = 300


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, str(path))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def workspace_lib(ws: Path):
    """The workspace's own garrick_lib, when it is there and parses (as status.py reads it); None otherwise."""
    src = ws / "System" / "tools" / "garrick_lib.py"
    if not src.is_file():
        return None
    try:
        mod = _load(src, "garrick_duties_lib")
    except Exception:
        return None
    return mod if callable(getattr(mod, "parse_frontmatter", None)) else None


MINE, BUSY, NO_LOCK = "mine", "busy", "no-lock"
HELD = (errno.EAGAIN, errno.EWOULDBLOCK, errno.EACCES)      # what `flock(LOCK_NB)` answers when another runner has the lock


@contextlib.contextmanager
def one_at_a_time(ws: Path, name: str) -> Iterator[str]:
    """MINE while this runner holds the duty's lock; BUSY, at once, when another runner has it or the lock file cannot be made;
    NO_LOCK when the disk refuses `flock` altogether (a volume with no locks), which no waiting would cure and which is said apart from BUSY.
    System/generated/ is made when System/ is there (a page build makes it too); a folder with no System/ is no workspace."""
    folder = ws.joinpath(*GENERATED)
    try:
        if not (ws / "System").is_dir():
            raise OSError("no System folder")
        folder.mkdir(exist_ok=True)
        fd = os.open(str(folder / ("status-duty-%s.lock" % name)), os.O_RDWR | os.O_CREAT, 0o644)
    except OSError:
        yield BUSY
        return
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as e:
            yield BUSY if e.errno in HELD else NO_LOCK
            return
        try:
            yield MINE
        finally:
            fcntl.flock(fd, fcntl.LOCK_UN)
    finally:
        os.close(fd)


def outbox_replay(ws: Path) -> dict:
    """What a page build does about the outbox (#612), from here: a server applies what has reached it, a roaming machine
    turns a tick made by hand into a request, a solo machine does nothing. Never raises."""
    try:
        box = _load(HERE / "outbox.py", "garrick_duties_outbox")
        role = box.role(ws)
        if role == "server":
            return {"role": role, "result": box.replay(ws)}
        if role == "roaming":
            return {"role": role, "queued": box.hand_ticks(ws)}
        return {"role": role}
    except Exception as e:
        return {"failed": type(e).__name__}


def _write_whole(path: Path, text: str) -> None:
    """The file put in place whole, by a temporary file of its own renamed over it (as status.py's write_page does)."""
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=path.name + ".")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        mask = os.umask(0o022)
        os.umask(mask)
        os.chmod(tmp, 0o666 & ~mask)
        os.replace(tmp, str(path))
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise


def check_refresh(ws: Path, now: Optional[dt.datetime] = None) -> dict:
    """Run the workspace's check and keep its result where the page and the core's reader look for it (status.py's `check`
    with a store). A check that did not run or did not answer is never kept: the file stays as it was."""
    tool = ws / "System" / "tools" / "check.py"
    if not tool.is_file():
        return {"ran": False, "why": "no check"}
    now = now or dt.datetime.now()
    try:
        quick = ["--quick"] if "--quick" in tool.read_text(encoding="utf-8") else []
    except OSError:
        quick = []
    try:
        proc = subprocess.run([sys.executable, str(tool), "--root", str(ws), "--json"] + quick,
                              capture_output=True, text=True, timeout=CHECK_TIMEOUT, stdin=subprocess.DEVNULL)
        data = json.loads(proc.stdout)
        if not isinstance(data, dict):
            raise ValueError("not an object")
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return {"ran": True, "kept": False}
    titles = {}
    try:
        titles = dict(re.findall(r'\(\s*"([a-z-]+)",\s*"([^"]+)"\s*\)', tool.read_text(encoding="utf-8").split("EAR_GROUP")[0]))
    except OSError:
        pass
    data["titles"] = titles
    try:
        _write_whole(ws.joinpath(*GENERATED, CHECK_FILE),
                     json.dumps({"workspace": str(ws), "at": now.timestamp(), "result": data}, ensure_ascii=False) + "\n")
    except OSError:
        return {"ran": True, "kept": False}
    return {"ran": True, "kept": True}


def _detached(cmd: List[str], cwd: str):
    return subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, cwd=cwd,
                            start_new_session=True)


def release_check(ws: Path, spawn: Optional[Callable[[List[str], str], object]] = None) -> dict:
    """Start `release.py latest --background` in a process of its own, when the release notice is switched on and has not
    asked within its cadence; never otherwise, so nothing reaches the network with the notice off. `spawn(cmd, cwd)` is
    for tests."""
    lib, tool = workspace_lib(ws), ws / "System" / "tools" / "release.py"
    due = getattr(lib, "release_due", None)
    try:
        if not (callable(due) and tool.is_file() and due(ws)):
            return {"started": False}
        (spawn or _detached)([sys.executable, str(tool), "--root", str(ws), "latest", "--background"], str(ws))
        return {"started": True}
    except Exception:
        return {"started": False}


def server_watch(ws: Path, send: Optional[Callable[[str, str, str], bool]] = None) -> dict:
    """What a laptop copy says of its home server's sign of life (#931): one look, by the workspace's server_sign.py, which keeps
    what was told outside the workspace. `send(event, title, message)` is for tests. Never raises."""
    try:
        tools = ws / "System" / "tools"
        sign = _load(tools / "server_sign.py", "garrick_duties_server_sign")
        if send is None:
            notices = _load(tools / "notifications.py", "garrick_duties_notifications")
            send = lambda event, title, message: notices.send(event, title, message, root=ws)       # noqa: E731
        return sign.tell(ws, send)
    except Exception as e:
        return {"failed": type(e).__name__}


def roaming(ws: Path) -> bool:
    """Whether this computer is a laptop copy, by the workspace's own machine.py."""
    try:
        return _load(ws / "System" / "tools" / "machine.py", "garrick_duties_machine").role() == "roaming"
    except Exception:
        return False


def nobody_present() -> bool:
    """A headless job or a background process is running this: nobody is there to see a tidy-up and undo it."""
    return bool(os.environ.get("GARRICK_HEADLESS") or os.environ.get("GARRICK_BACKGROUND"))


def tidy_start(ws: Path) -> dict:
    """The tidy-ups (#763), started as a build the user asked for started them until 0.96.0: `finding_queue.tidy_asked` reads the findings from
    the kept check result and starts `finding_queue.py tidy` in a process of its own, which builds no page. Never raises."""
    try:
        S = _load(HERE / "status.py", "garrick_duties_status")       # loaded as a library, as the helper loads it; its `main` never runs
        fq = _load(HERE / "finding_queue.py", "garrick_duties_finding_queue")
        return {"started": bool(fq.tidy_asked(ws, S, dt.datetime.now()))}
    except Exception as e:
        return {"started": False, "failed": type(e).__name__}


def run(ws: Path, names=DUTIES, asked: bool = False, **fakes) -> Dict[str, dict]:
    """Each named duty, once, under its lock. A duty another runner holds is `busy`; on a disk that refuses locks no duty runs, and each
    is `no-lock` (said apart, never as `busy`). `tidy` runs only when `asked` (a person's Refresh, passed by the helper alone) and never
    in a headless job or a background process; otherwise it answers `not asked` and starts nothing. `fakes` names a duty's function
    to use in its place (for tests)."""
    ws = Path(ws).resolve()                 # the page accepts a kept check by this spelling, as the helper's main already gives it (M4)
    owners = {"outbox": outbox_replay, "check": check_refresh, "release": release_check, "tidy": tidy_start, WITH_RELEASE: server_watch}
    owners.update({k: v for k, v in fakes.items() if k in owners})
    done: Dict[str, dict] = {}
    names = [n for n in names if n != WITH_RELEASE]
    if "release" in names and roaming(ws):          # each round of the app, on a laptop copy only; any other computer's answer is as it was
        names.append(WITH_RELEASE)
    for name in names:
        if name not in owners:
            continue
        if name in ASKED_ONLY and (not asked or nobody_present()):
            done[name] = dict(NOT_ASKED)
            continue
        with one_at_a_time(ws, name) as state:
            done[name] = owners[name](ws) if state == MINE else {"busy": True} if state == BUSY else {"no-lock": True}
    return done


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Run the page build's duties without a page build.")
    ap.add_argument("--workspace", required=True)
    ap.add_argument("duty", nargs="*", default=[])
    args = ap.parse_args(argv)
    for d in args.duty:
        if d in ASKED_ONLY:
            ap.error("%s runs only when a person chooses Refresh in the app" % d)
        if d not in DUTIES:
            ap.error("a duty is one of %s" % ", ".join(DUTIES))
    ws = Path(args.workspace).resolve()
    done = run(ws, args.duty or DUTIES)
    print(json.dumps(done, sort_keys=True))
    if any(d.get("no-lock") for d in done.values()):
        sys.stderr.write(NO_LOCK_LINE + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
