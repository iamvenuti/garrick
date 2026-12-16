#!/usr/bin/env python3
"""launchagent.py: starts the remote access service when you log in, while remote access is on (preview).

A launch agent, label `garrick.remote`, that runs the extra's own interpreter on `service.py`. It is registered when remote access is
turned on or resumed, and unregistered when it is turned off. Pause leaves it loaded: the service reads the switch on every call, so a
pause closes access at once and a resume needs no restart.

Two ways to register it (#848). First, Garrick.app registers the agent it carries (Contents/Library/LaunchAgents/garrick.remote.plist)
through Service Management, so that Login Items names Garrick: this file runs `Garrick --remote-agent register` and writes the workspace
the agent's program (`agent/garrick-remote`) starts in `agent-workspace`, in the state folder. Only an app in ~/Applications that carries
the agent is asked. Where that cannot be done, the start-up file in `~/Library/LaunchAgents/` is written and loaded, as before, and the
reason, one word from `APP_REASONS`, is kept in `agent.json` for Settings to say in one sentence.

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
APP_ENV = "GARRICK_REMOTE_APP"                  # a test points it at a fake Garrick.app, whose Service Management is a script
AGENT_PLIST = "garrick.remote.plist"            # the agent the app carries, in Contents/Library/LaunchAgents
WORKSPACE_FILE = "agent-workspace"              # the workspace the app's agent starts the service in: one line, in the state folder
HOW_FILE = "agent.json"                         # how the agent was registered last: {"how": "app"} or {"how": "file", "why": reason}
# Why the app did not register the agent: the app's own words (AppRemoteAgent.swift), `not_found` too for an app that does not carry it,
# and `no_app` for no app at all. Never the system's message.
APP_REASONS = ("signature", "denied", "approval", "not_found", "unavailable", "failed", "no_app")


def plist_path() -> Path:
    home = os.environ.get("HOME") or os.path.expanduser("~")
    return Path(home) / "Library" / "LaunchAgents" / (LABEL + ".plist")


def written() -> bool:
    """Is there a start-up item: the file in ~/Library/LaunchAgents, or the app's agent, registered last time."""
    return plist_path().is_file() or how().get("how") == "app"


def launchctl() -> str:
    return os.environ.get(LAUNCHCTL_ENV) or "/bin/launchctl"


def app_bundle() -> Optional[Path]:
    """The Garrick.app that registers the agent: the one a test names, else ~/Applications/Garrick.app, and only when it carries the agent
    and its program (an older app carries neither, and is never asked). /Applications is not looked in: an app there was not built for
    this person's own home folder."""
    app = _app_path()
    contents = app / "Contents"
    if (contents / "Library" / "LaunchAgents" / AGENT_PLIST).is_file() and (contents / "MacOS" / "Garrick").is_file():
        return app
    return None


def _app_path() -> Path:
    given = os.environ.get(APP_ENV)
    if given:
        return Path(given)
    home = os.environ.get("HOME") or os.path.expanduser("~")
    return Path(home) / "Applications" / "Garrick.app"


def _no_app_why() -> str:
    """Why the app was not asked (L1): `not_found` when the app is there and does not carry the agent (built before remote access was added,
    or older than it), `no_app` when there is no app at all."""
    return "not_found" if (_app_path() / "Contents" / "MacOS" / "Garrick").is_file() else "no_app"


def _ask_app(runner: Callable, app: Path, verb: str) -> dict:
    """`Garrick --remote-agent VERB`: {"ok": True, ...} or {"ok": False, "why": one of APP_REASONS}. Its last line is read as JSON, and only
    its `ok`, `state` and `why` are kept; anything else, or an app that cannot be run, is `failed`."""
    try:
        r = runner([str(app / "Contents" / "MacOS" / "Garrick"), "--remote-agent", verb], capture_output=True, text=True, timeout=30)
        lines = [l for l in str(getattr(r, "stdout", "") or "").splitlines() if l.strip()]
        said = json.loads(lines[-1]) if lines else {}
    except (OSError, subprocess.SubprocessError, ValueError):
        return {"ok": False, "why": "failed"}
    if not isinstance(said, dict):
        return {"ok": False, "why": "failed"}
    if said.get("ok") is True and int(getattr(r, "returncode", 1)) == 0:
        state = said.get("state")
        return {"ok": True, "state": state if state in ("enabled", "requires_approval", "not_registered", "not_found") else ""}
    why = said.get("why")
    return {"ok": False, "why": why if why in APP_REASONS else "failed"}


def _state_dir(log_dir: Path) -> Path:
    """The state folder: the logs folder's parent, as settings_actions passes it."""
    return Path(log_dir).parent


def how(log_dir: Optional[Path] = None) -> dict:
    """How the agent was registered last: {"how": "app"}, {"how": "file", "why": reason}, or {} when that is not known."""
    folder = _state_dir(log_dir) if log_dir is not None else _default_state()
    try:
        got = json.loads((folder / HOW_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(got, dict) or got.get("how") not in ("app", "file"):
        return {}
    if got["how"] == "file":
        return {"how": "file", "why": got.get("why") if got.get("why") in APP_REASONS else "failed"}
    return {"how": "app"}


def _default_state() -> Path:
    given = os.environ.get("GARRICK_REMOTE_HOME")
    if given:
        return Path(given).expanduser()
    home = os.environ.get("HOME") or os.path.expanduser("~")
    return Path(home) / "Library" / "Application Support" / "Garrick" / "remote"


def _write_private(path: Path, text: str) -> bool:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
        os.replace(str(tmp), str(path))
        return True
    except OSError:
        return False


def _note_how(log_dir: Path, how_: dict) -> None:
    _write_private(_state_dir(log_dir) / HOW_FILE, json.dumps(how_, sort_keys=True) + "\n")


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

    def unchanged() -> bool:
        try:
            same = path.is_file() and path.read_bytes() == data
        except OSError:
            same = False
        return same and not restart and _runs(_print(runner), path)

    # The rule above comes first, before the app is asked: where the app refused to register the agent, the file's job runs, and a check
    # that is not a start leaves it running. The app is asked only on a real start (M1).
    with _one_at_a_time(log_dir):
        if unchanged():
            return {"ok": True}
    app = app_bundle()
    why = _no_app_why() if app is None else "failed"
    if app is not None:
        got = _by_app(app, Path(workspace), log_dir, runner, restart)
        if got["ok"]:
            return {"ok": True}
        why = got["why"]
    with _one_at_a_time(log_dir):
        if unchanged():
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
    _note_how(log_dir, {"how": "file", "why": why})
    return {"ok": True}


def agent_refuses(workspace) -> bool:
    """Whether the agent's program (agent/garrick-remote) would exit, running nothing, for this workspace: a path that is not absolute, with a
    newline, or with `..` or `.` in it, and a `System/remote/service.py` that is a link or is not a file (N4). The app's way is then not taken,
    so the start-up file's way runs the service."""
    text = str(workspace)
    if "\n" in text or not text.startswith("/") or "/../" in "/%s/" % text or "/./" in "/%s/" % text:
        return True
    service = Path(text) / "System" / "remote" / "service.py"
    return service.is_symlink() or not service.is_file()


def _by_app(app: Path, workspace: Path, log_dir: Path, runner: Callable, restart: bool) -> dict:
    """The app's way (#848): the workspace written for the agent's program, the start-up file of the other way unloaded and removed, so
    that one job holds the label, then `Garrick --remote-agent register`. {"ok": True} or {"ok": False, "why": reason}; on a refusal the
    caller writes the start-up file as before. With `restart`, a service that runs is started again, and one that is not running is started
    either way, as the other way does."""
    if agent_refuses(workspace):                                # the program would run nothing: the file's way is used (N4)
        return {"ok": False, "why": "failed"}
    with _one_at_a_time(log_dir):
        if not _write_private(_state_dir(log_dir) / WORKSPACE_FILE, str(workspace) + "\n"):
            return {"ok": False, "why": "failed"}
        if plist_path().is_file():
            _call(runner, "bootout", _domain() + "/" + LABEL)
            for _ in range(BOOTOUT_POLLS):
                if _print(runner) is None:
                    break
                pause(BOOTOUT_STEP)
            try:
                plist_path().unlink()
            except OSError:
                pass
        got = _ask_app(runner, app, "register")
        if got["ok"] and got.get("state") == "enabled":
            # launchd may load the job a moment after the register answers (L1): it is asked again before the registration is taken back.
            for _ in range(BOOTOUT_POLLS):
                if _print(runner) is not None:
                    break
                pause(BOOTOUT_STEP)
        if not got["ok"] and got.get("why") == "approval":
            # Waiting for approval in System Settings (L1): taken back, so an approval given later never starts a second job under the label.
            _ask_app(runner, app, "unregister")
        if got["ok"] and (got.get("state") != "enabled" or _print(runner) is None):
            # Registered, and no job loaded: it did not take (0.95.0, after Pause and Resume). Take it back, so that one job holds
            # the label: the start-up file's, which the caller writes.
            _ask_app(runner, app, "unregister")
            got = {"ok": False, "why": "not_found"}
        if not got["ok"]:
            _note_failure(log_dir, "register", 1, got["why"])
            return got
        _note_how(log_dir, {"how": "app"})
        if restart or not _running(_print(runner)):            # a service that exited cleanly is not started again by launchd
            _call(runner, "kickstart", "-k", _domain() + "/" + LABEL)
    return {"ok": True}


def remove(runner: Optional[Callable] = None, log_dir: Optional[Path] = None) -> bool:
    """Unregister the app's agent and unload and remove the start-up file. True when nothing is left. With the service's logs folder it takes
    its turn with an install, so a Turn off never lands inside one."""
    runner = runner or _run
    left = False
    with (_one_at_a_time(log_dir) if log_dir is not None else contextlib.nullcontext()):
        app = app_bundle()
        if app is not None:                                                     # the app's way (#848), then the file's
            got = _ask_app(runner, app, "unregister")
            # macOS 12 has no Service Management for agents (`unavailable`): nothing of the app's way can be there to take back (L1).
            if not got["ok"] and got.get("why") != "unavailable":
                left = True
        _call(runner, "bootout", _domain() + "/" + LABEL)
        try:
            plist_path().unlink()
        except FileNotFoundError:
            pass
        except OSError:
            return False
        folder = _state_dir(log_dir) if log_dir is not None else _default_state()
        for name in (WORKSPACE_FILE, HOW_FILE):
            try:
                (folder / name).unlink()
            except OSError:
                pass
    return not left


def loaded(runner: Optional[Callable] = None) -> bool:
    """Is the job loaded in launchd now? `written()` only says the file is there. A loaded job may have no service running: see `running()`."""
    return _print(runner or _run) is not None


def running(runner: Optional[Callable] = None) -> bool:
    """Is the service running now: the job is loaded and launchd says `state = running`."""
    return _running(_print(runner or _run))
