#!/usr/bin/env python3
"""state.py: what the remote access extra keeps on this Mac, and what Settings shows of it.

Remote access lets an assistant on a phone work with the workspace over a remote connection. Nothing runs until the
owner turns it on in Settings. This module is the one reader of the extra's own state. Settings (`view_settings.py`)
reads it through `view()`, the service reads it on every call, and `settings_actions.py` changes it.

The state lives in one folder outside the workspace and outside git: `~/Library/Application Support/Garrick/remote/`,
mode 0700, or the folder that GARRICK_REMOTE_HOME names (tests, and the tools' operation store, which keeps its files
in `<state folder>/operations/`). Files that hold a token hash, a code hash or the key behind a handle are mode 0600.
Nothing here is ever written to the workspace.

Runs on the Python that macOS ships (3.9) as well as on the extra's own runtime: standard library only.
"""
from __future__ import annotations

import contextlib
import datetime as dt
import importlib.util
import json
import os
import stat
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

sys.dont_write_bytecode = True

HOME_ENV = "GARRICK_REMOTE_HOME"
DEFAULT_PORT = 8781
LOOPBACK = "127.0.0.1"
STATUSES = ("off", "on", "paused")
SETTINGS_FILE = "settings.json"
LOG_FILE = "service.log"
RUNTIME_DIR = "runtime"
READY_FILE = "ready.json"
SETUP_FILE = "setup.json"
MODE_DIR = 0o700
MODE_FILE = 0o600
NAME = "Remote access"


def sibling(name: str):
    """A module of this extra, by its file, under a name of its own: the extra's names (store, context, address) are
    common ones, and Settings runs in a process that may know others by them."""
    key = "garrick_remote_" + name
    mod = sys.modules.get(key)
    if mod is None:
        path = Path(__file__).resolve().parent / (name + ".py")
        spec = importlib.util.spec_from_file_location(key, str(path))
        mod = importlib.util.module_from_spec(spec)
        sys.modules[key] = mod
        try:
            spec.loader.exec_module(mod)
        except BaseException:
            sys.modules.pop(key, None)
            raise
    return mod


# --------------------------------------------------------------------------- the folder

def home() -> Path:
    """The state folder, read now: GARRICK_REMOTE_HOME, else Application Support under HOME."""
    given = os.environ.get(HOME_ENV)
    if given:
        return Path(given).expanduser()
    base = os.environ.get("HOME") or os.path.expanduser("~")
    return Path(base) / "Library" / "Application Support" / "Garrick" / "remote"


def ensure_home() -> Path:
    """The state folder, made with mode 0700 when it is not there, and set to 0700 when it is."""
    folder = home()
    folder.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(str(folder), MODE_DIR)
    except OSError:
        pass
    return folder


def read_json(name: str, default: Any = None) -> Any:
    """A JSON file of the state folder; `default` when it is missing or does not read."""
    try:
        return json.loads((home() / name).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def write_json(name: str, data: Any, mode: int = MODE_FILE) -> Path:
    """A JSON file of the state folder, written whole and replaced in one step, with the mode set before the name
    exists, so a secret is never readable by another user, not even for a moment."""
    folder = ensure_home()
    target = folder / name
    fd, tmp = tempfile.mkstemp(prefix=name + ".", suffix=".tmp", dir=str(folder))
    try:
        os.fchmod(fd, mode)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(json.dumps(data, indent=2, sort_keys=True) + "\n")
        os.replace(tmp, str(target))
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise
    return target


def mode_of(path: Path) -> int:
    return stat.S_IMODE(os.stat(str(path)).st_mode)


# --------------------------------------------------------------------------- the switch and the address

def settings() -> Dict[str, Any]:
    """The switch, the port and the address, as kept. A file that does not read, or a value that is not one of the
    known ones, reads as off: nothing is served."""
    data = read_json(SETTINGS_FILE, {})
    data = data if isinstance(data, dict) else {}
    status = data.get("status") if data.get("status") in STATUSES else "off"
    port = data.get("port")
    port = port if isinstance(port, int) and not isinstance(port, bool) and 1 <= port <= 65535 else DEFAULT_PORT
    address = data.get("address") if isinstance(data.get("address"), dict) else {}
    url = address.get("url") if isinstance(address.get("url"), str) else ""
    adapter = address.get("adapter") if address.get("adapter") in ("relay", "own") else ""
    return {"status": status, "port": port, "limits": sibling("limits").clean_limits(data.get("limits")),
            "address": {"url": url if adapter else "", "adapter": adapter if url else "",
                        "trust_forwarded": address.get("trust_forwarded") is True,
                        "set": str(address.get("set") or "")}}


def _save(data: Dict[str, Any]) -> None:
    write_json(SETTINGS_FILE, data)


def status() -> str:
    return settings()["status"]


def limits() -> Dict[str, int]:
    """The calls a minute, the records a day and the request size (in kilobytes) that one connection may use: settings at the Mac, with
    defaults that a normal voice session never reaches (limits.py). A value that is missing or out of bounds is the default."""
    return settings()["limits"]


def set_limits(values: Dict[str, Any]) -> Dict[str, int]:
    """Keep the limits given; the others stay as they are. ValueError, with the bounds in words, for a value out of them."""
    lim = sibling("limits")
    data = settings()
    for key, (low, high) in lim.BOUNDS.items():
        if key in values:
            v = values[key]
            if not (isinstance(v, int) and not isinstance(v, bool) and low <= v <= high):
                raise ValueError("%s is a number between %d and %d." % (key.replace("_", " "), low, high))
            data["limits"][key] = v
    _save(data)
    return data["limits"]


def port() -> int:
    return settings()["port"]


def set_status(value: str) -> None:
    if value not in STATUSES:
        raise ValueError("The state is off, on or paused.")
    data = settings()
    data["status"] = value
    _save(data)


def set_port(value: int) -> None:
    if not (isinstance(value, int) and not isinstance(value, bool) and 1024 <= value <= 65535):
        raise ValueError("The port is a number from 1024 to 65535.")
    data = settings()
    data["port"] = value
    _save(data)


def address() -> Dict[str, Any]:
    return settings()["address"]


def set_address(url: str, adapter: str, trust_forwarded: bool = False, today: Optional[str] = None) -> Dict[str, Any]:
    """Keep the address, once. Returns {"changed": bool, "previous": the old address or ""}. The address is the issuer and
    the resource of the sign-in, so a change is reported and never silent."""
    if adapter not in ("relay", "own"):
        raise ValueError("The address comes from a relay or is your own.")
    data = settings()
    previous = data["address"]["url"]
    data["address"] = {"url": url, "adapter": adapter, "trust_forwarded": bool(trust_forwarded),
                       "set": today or dt.date.today().isoformat()}
    _save(data)
    return {"changed": bool(previous) and previous != url, "previous": previous}


def clear_address() -> None:
    data = settings()
    data["address"] = {}
    _save(data)


# --------------------------------------------------------------------------- the runtime

def runtime_dir() -> Path:
    return home() / RUNTIME_DIR


def runtime_python() -> Optional[Path]:
    """The extra's own interpreter, once the install finished and left its ready note; None before."""
    ready = read_json(RUNTIME_DIR + "/" + READY_FILE) if (runtime_dir() / READY_FILE).is_file() else None
    py = runtime_dir() / "python" / "bin" / "python3"
    if isinstance(ready, dict) and ready.get("ok") is True and py.is_file():
        return py
    return None


def lock_hash() -> str:
    """The SHA-256 of the extra's own package lock. The runtime records the lock it was made from; a newer lock (a security fix shipped between
    releases) makes the runtime out of date."""
    import hashlib
    try:
        return hashlib.sha256((Path(__file__).resolve().parent / "requirements.lock").read_bytes()).hexdigest()
    except OSError:
        return ""


def runtime_current() -> bool:
    """Is the runtime the one this extra's lock describes?"""
    ready = read_json(RUNTIME_DIR + "/" + READY_FILE) if (runtime_dir() / READY_FILE).is_file() else None
    return runtime_python() is not None and isinstance(ready, dict) and ready.get("lock") == lock_hash() != ""


def setup_progress() -> Dict[str, Any]:
    """What the background setup of the runtime says: {"state": "idle"|"running"|"failed"|"done", "say": text}."""
    data = read_json(SETUP_FILE, {})
    data = data if isinstance(data, dict) else {}
    state = data.get("state") if data.get("state") in ("running", "failed", "done") else "idle"
    return {"state": state, "say": str(data.get("say") or "")}


# --------------------------------------------------------------------------- the grants, as Settings lists them

def grants(ws: Optional[Path] = None) -> List[Dict[str, Any]]:
    """Each connected assistant: its id, its name, its classes, the day it connected and the day it was last used. Never a
    token, a code or a hash. Revoked grants are not listed."""
    try:
        return sibling("store").listing()
    except Exception:
        return []


# --------------------------------------------------------------------------- the host

def _machine(ws: Path):
    """machine.py of the workspace: this computer's role."""
    import importlib.util
    path = Path(ws) / "System" / "tools" / "machine.py"
    spec = importlib.util.spec_from_file_location("garrick_remote_machine", str(path))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def role(ws: Path) -> str:
    """solo, server or roaming. A machine file that cannot be read means solo, as machine.py says; machine.py that cannot be
    loaded means roaming: nothing is offered where the host cannot be told."""
    try:
        return str(_machine(ws).role())
    except Exception:
        return "roaming"


def host_refusal(ws: Path) -> str:
    """"" when this computer may serve remote access; otherwise the plain reason it may not."""
    if role(ws) == "roaming":
        return ("This computer is set up as a roaming computer, so it cannot serve remote access. "
                "Turn it on at the Mac that holds your workspace.")
    return ""


def installed(ws: Path) -> bool:
    return (Path(ws) / "System" / "remote" / "service.py").is_file()


# --------------------------------------------------------------------------- what Settings shows

def steps(ws: Path, cfg: Dict[str, Any], host: str) -> List[Dict[str, Any]]:
    """Each setup step and whether it is done, in the order the owner meets them."""
    prog = setup_progress()
    ready = runtime_current()
    out = [{"key": "on", "text": "Remote access is turned on", "done": cfg["status"] == "on"},
           {"key": "software", "text": "The service software is installed",
            "done": ready, "note": prog["say"] if prog["state"] in ("running", "failed") else
            ("The service software has a newer version to install." if runtime_python() is not None and not ready else "")},
           {"key": "address", "text": "Your address is set", "done": bool(cfg["address"]["url"])},
           _service_step(cfg, ws),
           {"key": "assistant", "text": "An assistant is connected", "done": bool(grants(ws))}]
    return out


NOT_RUNNING = "The service is not running. Turn remote access off and on again."
# Why Login Items names the service python3 and not Garrick (#848): Garrick.app could not register the agent it carries, so the start-up file
# was written as before. One sentence for each reason launchagent.py keeps, and nothing of the system's own message.
NAMED_PYTHON = {
    "signature": "Login Items lists it as python3: macOS did not accept this Mac's own signature of Garrick.app for it.",
    "denied": "Login Items lists it as python3: Garrick is not allowed in System Settings, General, Login Items.",
    "approval": "Login Items lists it as python3: allow Garrick in System Settings, General, Login Items, then choose Turn off, then Turn on.",
    "not_found": "Login Items lists it as python3: this Garrick.app is older than remote access, so update Garrick, then choose Turn off, then Turn on.",
    "unavailable": "Login Items lists it as python3: this version of macOS cannot register it for Garrick.",
    "failed": "Login Items lists it as python3: Garrick.app could not register it.",
    "no_app": "Login Items lists it as python3: Garrick.app is not in the Applications folder of your home folder.",
}
BEFORE_UPDATE = "The service runs the software from before the update. Choose Turn off, then Turn on."


def _service_step(cfg: Optional[Dict[str, Any]] = None, ws: Optional[Path] = None) -> Dict[str, Any]:
    """"The service starts when you log in": done when the service is running (launchd holds the job and says `state = running`), not when the
    file is there or the job is loaded (#822). While remote access is on, a start-up file whose service is not running says so; a paused one
    is not expected to run, and says nothing."""
    step = {"key": "service", "text": "The service starts when you log in", "done": _agent_running()}
    if not step["done"] and (cfg or settings())["status"] == "on" and _agent_written():
        step["note"] = NOT_RUNNING
    elif step["done"] and ws is not None and _older_than_files(ws):
        step["note"] = BEFORE_UPDATE
    elif step["done"]:
        why = _agent_how().get("why")
        if why:
            step["note"] = NAMED_PYTHON.get(why, NAMED_PYTHON["failed"])
    return step


def _last_start() -> Optional[float]:
    """When the service last wrote its `service started` line, from the tail of its own log; None where that cannot be told."""
    try:
        path = home() / LOG_FILE
        with open(str(path), "rb") as handle:
            handle.seek(0, os.SEEK_END)
            handle.seek(max(0, handle.tell() - 65536))
            lines = handle.read().decode("utf-8", "replace").splitlines()
        for text in reversed(lines):
            try:
                row = json.loads(text)
                if row.get("tool") == "service" and row.get("outcome") == "started":
                    return dt.datetime.fromisoformat(str(row["t"])).timestamp()
            except (ValueError, TypeError, KeyError, AttributeError):
                continue
    except OSError:
        pass
    return None


def _older_than_files(ws: Path) -> bool:
    """Whether a program file of the extra in this workspace is newer than the service's last start: an update copied it and left the running
    service on the old code. False wherever either time is not known."""
    try:
        started = _last_start()
        if started is None:
            return False
        folder = (Path(ws) / "System" / "remote").resolve()
        newest = max((p.stat().st_mtime for p in folder.rglob("*.py") if "tests" not in p.relative_to(folder).parts), default=0.0)
        return newest > started + 1
    except Exception:
        return False


def _agent_running() -> bool:
    try:
        return bool(sibling("launchagent").running())
    except Exception:
        return False


def _agent_how() -> Dict[str, Any]:
    try:
        return sibling("launchagent").how() or {}
    except Exception:
        return {}


def _agent_written() -> bool:
    try:
        return bool(sibling("launchagent").written())
    except Exception:
        return False


def zone_rows(ws: Path) -> List[Dict[str, Any]]:
    """Each zone and whether it is walled, as the workspace's own zone function reads it."""
    try:
        return sibling("context").zones(ws)
    except Exception:
        return []


def second_notice() -> str:
    """What Settings shows before a walled zone is turned on for a writing connection that holds another zone already (#908), or "" when it cannot be read."""
    try:
        return (Path(__file__).resolve().parent / "notice-second.md").read_text(encoding="utf-8").strip()
    except Exception:
        return ""


def reader_notice() -> str:
    try:
        return (Path(__file__).resolve().parent / "notice-reader.md").read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def notice_for(kind: str, others: bool) -> str:
    """The notice a walled zone is turned on after: a reader's own, the second one beside another zone the connection holds, else the first. "" when
    it cannot be read: then nobody can have read it, and nothing is turned on."""
    if kind == "reader":
        return reader_notice()
    if others:
        return second_notice()
    try:
        return (Path(__file__).resolve().parent / "notice.md").read_text(encoding="utf-8").strip()
    except OSError:
        return ""


LAST_WRITES = 5
WRITE_STATES = {"saved": "Saved", "refused": "Not saved", "failed": "Not saved", "unknown": "Not known"}


def last_writes(gid: str, most: int = LAST_WRITES) -> List[Dict[str, str]]:
    """The last writes of one connection, newest first, from the receipts the service keeps in its operations folder (they stay seven days):
    when, what kind of change, in which zone, and whether it was saved. Never the words of the change or of the receipt. Empty where the
    folder cannot be read."""
    import hashlib
    key = hashlib.sha256(str(gid).encode("utf-8")).hexdigest()[:12]
    out = []
    try:
        for path in (home() / "operations").glob("*.json"):
            rec = read_json("operations/" + path.name, None)
            if not isinstance(rec, dict) or rec.get("grant") != key or rec.get("state") not in WRITE_STATES:
                continue
            done = float(rec.get("finished") or 0)
            if not done:
                continue
            out.append((done, {"when": dt.datetime.fromtimestamp(done).strftime("%Y-%m-%d %H:%M"), "verb": str(rec.get("verb") or "")[:40],
                               "zone": str(rec.get("zone") or "")[:40], "state": WRITE_STATES[rec["state"]]}))
    except Exception:
        return []
    return [row for _, row in sorted(out, key=lambda r: r[0], reverse=True)[:most]]


def view(ws: Path) -> Dict[str, Any]:
    """The whole of what Settings shows for remote access: one JSON-serialisable record. It reads, but for two things: a connection from before
    0.110.0 gets the zones it reached (context.carry_over), and an entry that can never count again goes.

    A connection's zones are in `zones`, a row for each. `reach`, which an app from before 0.110.0 draws, has the walled ones only: that app
    says of every open zone in it that it is always in reach, which is not so any more."""
    ws = Path(ws)
    if not installed(ws):
        return {"installed": False, "name": NAME}
    cfg = settings()
    refusal = host_refusal(ws)
    notice = notice_for("", False)
    rows = []
    try:
        for g in grants(ws):
            sibling("context").prune_absent(ws, g["id"])
    except Exception:
        pass
    for g in grants(ws):
        reach = []
        try:
            reach = sibling("context").reach_rows(ws, g["id"])
        except Exception:
            reach = []
        notice_of = {}
        if g.get("kind") != "reader":                      # a writing one shows the second notice for each walled zone beside another zone it holds (#908)
            on = {z["zone"] for z in reach if z.get("read") or z.get("write")}
            second = second_notice()
            # "" where it cannot be read: the window then offers no Turn on, and never shows the ordinary notice in its place
            notice_of = {z["zone"]: second for z in reach if z.get("walled") and on - {z["zone"]}}
        reach = [dict(z, notice=notice_of[z["zone"]]) if z["zone"] in notice_of else z for z in reach]
        row = dict(g, zones=reach, reach=[z for z in reach if z.get("walled")], writes=last_writes(g["id"]), sessions=session_switch(g),
                   switches=switch_rows(g))
        if g.get("kind") == "reader":                      # a connection that only reads shows its own notice before a walled zone is turned on (#735)
            row["notice"] = reader_notice()
        rows.append(row)
    return {"installed": True, "name": NAME, "status": cfg["status"], "port": cfg["port"],
            "address": dict(cfg["address"], connector=sibling("address").connector(cfg["address"]["url"])), "role": role(ws), "refusal": refusal, "can_enable": not refusal,
            "steps": steps(ws, cfg, refusal), "grants": rows, "notice": notice,
            "pairing": pairing_state(), "requests": waiting_requests(), "limits": cfg["limits"]}


def switch_rows(g: Dict[str, Any]) -> List[Dict[str, Any]]:
    """The connection's switches (switches.ROWS), each off where it cannot be read."""
    try:
        return sibling("switches").shown(g, home())
    except Exception:
        return []


def session_switch(g: Dict[str, Any]) -> Dict[str, Any]:
    """Whether this connection may start a Claude Code session (#952), why it cannot be turned on, or "", and how many it has open, both kinds. Reads; writes nothing."""
    try:
        start = sibling("tools/session_start")
        return {"on": start.allowed(g["id"], home()), "cannot": start.cannot(str(g.get("kind") or ""), g.get("classes") or []),
                "open": len(start.open_of(g["id"], home())) + len(sibling("tools/turn_record").of_grant(g["id"], home()))}
    except Exception:
        return {"on": False, "cannot": "Garrick cannot read this setting now. Try again in a moment.", "open": 0}


def _ago(seconds: float) -> str:
    n = max(0, int(seconds)) // 60
    return "less than a minute ago" if n < 1 else ("%d minute%s ago" % (n, "" if n == 1 else "s"))


def waiting_requests() -> List[Dict[str, Any]]:
    """The sign-in requests that wait for the owner, oldest first, as Settings lists them: a short id, the name the client gave and when
    the request started. No link, no state and no code. Empty where they cannot be read."""
    try:
        now = time.time()
        return [{"id": r["id"], "name": r["name"], "started": _ago(now - r["made"])} for r in sibling("store").waiting_requests(now)]
    except Exception:
        return []


def pairing_state() -> Dict[str, Any]:
    """Whether a pairing code waits, and for how many more seconds; never the code."""
    try:
        return sibling("store").pairing_state()
    except Exception:
        return {"waiting": False, "seconds": 0}
