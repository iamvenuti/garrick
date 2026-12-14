#!/usr/bin/env python3
"""launchagent.py: starts the remote access service when you log in, while remote access is on (preview).

A LaunchAgent in `~/Library/LaunchAgents/`, label `garrick.remote`. It runs the extra's own interpreter on `service.py`. The agent
is written and loaded when remote access is turned on or resumed, and unloaded and removed when it is turned off. Pause leaves it
loaded: the service reads the switch on every call, so a pause closes access at once and a resume needs no restart.

`launchctl` is passed in, so a test replaces it with a fake and never touches the real launchd. HOME is read when called, so a test
points it at a fake home folder. Standard library only; runs on the Python that macOS ships (3.9).
"""
from __future__ import annotations

import contextlib
import datetime as dt
import json
import os
import plistlib
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Callable, List, Optional

sys.dont_write_bytecode = True

try:
    import fcntl
except ImportError:          # not on this platform: installs are not serialised
    fcntl = None

LABEL = "garrick.remote"
APP_BUNDLE_ID = "local.garrick.status"          # the installed Garrick.app: macOS shows the service under it (#848)
LAUNCHCTL_ENV = "GARRICK_REMOTE_LAUNCHCTL"      # a test points it at a fake


def plist_path() -> Path:
    home = os.environ.get("HOME") or os.path.expanduser("~")
    return Path(home) / "Library" / "LaunchAgents" / (LABEL + ".plist")


def written() -> bool:
    return plist_path().is_file()


def launchctl() -> str:
    return os.environ.get(LAUNCHCTL_ENV) or "/bin/launchctl"


def _domain() -> str:
    return "gui/%d" % os.getuid()


def program(workspace: Path, python: Path, service: Path) -> List[str]:
    return [str(python), str(service), "--workspace", str(workspace)]


def make_plist(workspace: Path, python: Path, service: Path, log_dir: Path) -> dict:
    """The agent: start at login, start again after a crash, not after a clean exit. A service that starts while remote access is off or
    paused, or on a roaming computer, says so and exits cleanly, so launchd does not restart it into a loop. A service that is already
    running when a pause comes stays up and refuses every call; after a restart of the Mac while paused it stays stopped, and a resume
    starts it again. `AssociatedBundleIdentifiers` ties the agent to Garrick.app, so that the notice and Login Items say Garrick
    and not python3 (#848)."""
    env = {}
    if os.environ.get("GARRICK_REMOTE_HOME"):
        env["GARRICK_REMOTE_HOME"] = os.environ["GARRICK_REMOTE_HOME"]
    if os.environ.get("HOME"):
        env["HOME"] = os.environ["HOME"]
    out = {"Label": LABEL, "ProgramArguments": program(workspace, python, service), "RunAtLoad": True,
           "KeepAlive": {"SuccessfulExit": False}, "ThrottleInterval": 30, "ExitTimeOut": 5,
           "AssociatedBundleIdentifiers": [APP_BUNDLE_ID],
           "StandardOutPath": str(log_dir / "launchd.out"), "StandardErrorPath": str(log_dir / "launchd.err")}
    if env:
        out["EnvironmentVariables"] = env
    return out


def _run(*args, **kw):
    """subprocess.run, looked up when called: a test replaces this one, and no test reaches the real launchctl."""
    return subprocess.run(*args, **kw)


def pause(seconds: float) -> None:
    """Wait. A test replaces this one, so that no test waits."""
    time.sleep(seconds)


BOOTOUT_POLLS = 32          # after a bootout, `launchctl print` is asked this often ...
BOOTOUT_STEP = 0.25         # ... this many seconds apart: eight seconds at most, longer than the five (ExitTimeOut) a service gets to stop
BOOTSTRAP_RETRY = 1.0       # a failed bootstrap is tried once more after this many seconds
LOG_NAME = "launchctl.json"
LOCK_NAME = "install.lock"
PATH_LINE = re.compile(r"^\s*path\s*=\s*(.+?)\s*$", re.M)
STATE_LINE = re.compile(r"^\s*state\s*=\s*(.+?)\s*$", re.M)


def _call(runner: Callable, *args: str):
    """One launchctl call; (return code, stdout, stderr). A launchctl that cannot be run, or that hangs, is code -1."""
    try:
        r = runner([launchctl()] + list(args), capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError) as e:
        return -1, "", "%s: %s" % (type(e).__name__, e)
    return int(r.returncode), str(getattr(r, "stdout", "") or ""), str(getattr(r, "stderr", "") or "")


def _print(runner: Callable):
    """What launchd says of the job: its text when it is loaded, None when it is not."""
    code, out, _ = _call(runner, "print", _domain() + "/" + LABEL)
    return out if code == 0 else None


def _running(shown: Optional[str]) -> bool:
    """Does launchd say the service runs (`state = running`)? A job it holds whose service has exited says `state = not running`. Anything
    else, including a text that does not read, is no."""
    return shown is not None and any(found == "running" for found in STATE_LINE.findall(shown))


def _runs(shown: Optional[str], path: Path) -> bool:
    """Does the loaded job run this very file, and is its service running? Only when launchd names the path and it is ours, and says the
    service runs. Anything else, including a text that does not read, is no: the job is then replaced."""
    if shown is None:
        return False
    return _running(shown) and any(found == str(path) for found in PATH_LINE.findall(shown))


def _note_failure(log_dir: Path, what: str, code: int, stderr: str) -> None:
    """The return code and the error text of a failed launchctl call, in the service's logs folder: the last failure only, so that the cause
    can be read from the field."""
    try:
        log_dir.mkdir(parents=True, exist_ok=True)
        tmp = log_dir / (LOG_NAME + ".tmp")
        fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(json.dumps({"call": what, "returncode": code, "stderr": stderr.strip()[:2000],
                                     "when": dt.datetime.now().isoformat(timespec="seconds")}, indent=2, sort_keys=True) + "\n")
        os.replace(str(tmp), str(log_dir / LOG_NAME))
    except OSError:
        pass


@contextlib.contextmanager
def _one_at_a_time(log_dir: Path):
    """Two installs at once (the setup's `--then-start` and a Turn on) take turns: the second finds the job the first loaded."""
    handle = None
    try:
        log_dir.mkdir(parents=True, exist_ok=True)
        handle = open(str(log_dir / LOCK_NAME), "a")
        fcntl.flock(handle, fcntl.LOCK_EX)
    except (OSError, AttributeError):
        pass            # no lock to be had: carry on, the bootout path still ends with one job
    try:
        yield
    finally:
        if handle is not None:
            try:
                fcntl.flock(handle, fcntl.LOCK_UN)
            except (OSError, AttributeError):
                pass
            handle.close()


def install(workspace: Path, python: Path, service: Path, log_dir: Path, runner: Optional[Callable] = None, restart: bool = False) -> dict:
    """Write the agent and load it. {"ok": True} or {"ok": False, "say": plain sentence}.

    A job that already runs this very file, unchanged, with its service running, is left alone, so that Check the address again never stops a
    running service. `restart` skips that rule: a changed address, a Resume and the end of a set-up start the service again, since a running
    service serves the address and the software it was started with, and one that exited cleanly is not started by launchd. Otherwise
    the stale job is unloaded, the install waits until launchd no longer finds it (bootout returns before the job is gone, and a bootstrap
    right after it fails), then loads the agent, and loads it once more after a second if that fails. A failed call leaves its return code and
    error text in `log_dir/launchctl.json`."""
    runner = runner or _run
    path = plist_path()
    try:
        data = plistlib.dumps(make_plist(workspace, python, service, log_dir))
    except (OSError, ValueError, TypeError):
        return {"ok": False, "say": "Garrick could not write the start-up file, so the service will not start by itself."}
    with _one_at_a_time(log_dir):
        try:
            same = path.is_file() and path.read_bytes() == data
        except OSError:
            same = False
        if same and not restart and _runs(_print(runner), path):
            return {"ok": True}
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            log_dir.mkdir(parents=True, exist_ok=True)
            tmp = path.with_name(path.name + ".tmp")
            tmp.write_bytes(data)
            os.replace(str(tmp), str(path))
        except OSError:
            return {"ok": False, "say": "Garrick could not write the start-up file, so the service will not start by itself."}
        _call(runner, "bootout", _domain() + "/" + LABEL)               # a stale copy, if any
        for _ in range(BOOTOUT_POLLS):
            if _print(runner) is None:
                break
            pause(BOOTOUT_STEP)
        code, _, err = _call(runner, "bootstrap", _domain(), str(path))
        if code != 0:
            _note_failure(log_dir, "bootstrap", code, err)
            pause(BOOTSTRAP_RETRY)
            code, _, err = _call(runner, "bootstrap", _domain(), str(path))
            if code != 0:
                _note_failure(log_dir, "bootstrap", code, err)
                return {"ok": False, "say": "The service did not start. Turn remote access off and on again."}
    return {"ok": True}


def remove(runner: Optional[Callable] = None, log_dir: Optional[Path] = None) -> bool:
    """Unload the agent and remove its file. True when nothing is left. With the service's logs folder it takes its turn with an install, so a
    Turn off never lands inside one."""
    with (_one_at_a_time(log_dir) if log_dir is not None else contextlib.nullcontext()):
        _call(runner or _run, "bootout", _domain() + "/" + LABEL)
        try:
            plist_path().unlink()
        except FileNotFoundError:
            pass
        except OSError:
            return False
    return True


def loaded(runner: Optional[Callable] = None) -> bool:
    """Is the job loaded in launchd now? `written()` only says the file is there. A loaded job may have no service running: see `running()`."""
    return _print(runner or _run) is not None


def running(runner: Optional[Callable] = None) -> bool:
    """Is the service running now: the job is loaded and launchd says `state = running`."""
    return _running(_print(runner or _run))
