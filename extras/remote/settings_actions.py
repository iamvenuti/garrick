#!/usr/bin/env python3
"""settings_actions.py: the changes Settings makes to remote access, at the Mac.

`run(ws, req)` is the one door. The page-only verb `remote` sends its `action` here: `enable`, `pause`, `resume`, `off`, `pair`,
`zone`, `revoke`, `rename`, `sessions`, `sessions-end` and `switch`. Nothing else changes a switch, a grant or a reach: no tool of the service calls this module, and the verb is
page-only, so a request that came from a chat or a remote client never reaches it.

Each answer is a dict: {"ok": bool, "say": one plain sentence, ...}. `pair` also returns `code` and `seconds`: the code is shown once
and kept only as a hash. A refusal changes nothing.

Runs on the Python that macOS ships (3.9). Standard library only. HOME and GARRICK_REMOTE_HOME are read when called.
"""
from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable, Dict, Optional

sys.dont_write_bytecode = True

ACTIONS = ("enable", "pause", "resume", "off", "pair", "zone", "revoke", "rename", "sessions", "sessions-end", "switch")


def _sib(name: str):
    key = "garrick_remote_" + name
    mod = sys.modules.get(key)
    if mod is None:
        spec = importlib.util.spec_from_file_location(key, str(Path(__file__).resolve().parent / (name + ".py")))
        mod = importlib.util.module_from_spec(spec)
        sys.modules[key] = mod
        try:
            spec.loader.exec_module(mod)
        except BaseException:
            sys.modules.pop(key, None)
            raise
    return mod


def spawn(args, **kw):
    """Start the background setup. A test replaces this."""
    return subprocess.Popen(args, **kw)


def _flag(value: Any) -> bool:
    return value is True or (isinstance(value, str) and value.strip().lower() in ("1", "true", "yes", "on"))


def _no(say: str) -> Dict[str, Any]:
    return {"ok": False, "say": say}


# --------------------------------------------------------------------------- starting the service

def start_if_on(ws: Path, restart: bool = False) -> Dict[str, Any]:
    """Load the start-up agent when remote access is on, the software is installed and an address is set. Otherwise nothing. A service that
    runs is left alone unless `restart`: a changed address, a Resume and the end of a set-up start it again."""
    st, la = _sib("state"), _sib("launchagent")
    if st.status() != "on":
        return {"ok": False, "say": "Remote access is not on."}
    python = st.runtime_python()
    if python is None:
        return {"ok": False, "say": "The service software is not installed yet."}
    if not st.address()["url"]:
        return {"ok": False, "say": "Remote access has no address yet."}
    return la.install(Path(ws), python, Path(ws) / "System" / "remote" / "service.py", st.home() / "logs", restart=restart)


def _setup_started(ws: Path) -> bool:
    """Start the background setup of the software; True when it was started."""
    st = _sib("state")
    if st.setup_progress()["state"] == "running":
        return True
    try:
        spawn([sys.executable, str(Path(__file__).resolve().parent / "setup_runtime.py"), "--workspace", str(ws), "--then-start"],
              stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        st.write_json(st.SETUP_FILE, {"state": "running", "say": "Setting up the service software. This takes a few minutes."})
        return True
    except OSError:
        return False


# --------------------------------------------------------------------------- the actions

def _enable(ws: Path, req: Dict[str, Any]) -> Dict[str, Any]:
    st, ad = _sib("state"), _sib("address")
    refusal = st.host_refusal(ws)
    if refusal:
        return _no(refusal)
    cfg = st.settings()
    adapter = str(req.get("adapter") or cfg["address"]["adapter"] or "relay")
    if adapter not in ("relay", "own"):
        return _no("Choose a relay or an address of your own.")
    result: Optional[Dict[str, Any]] = None
    if adapter == "own":
        typed = req.get("address") or cfg["address"]["url"]
        result = ad.own_address(typed)
    else:
        result = ad.relay_setup(cfg["port"])
    said = []
    moved = False                                      # a running service serves the address it was started with: a changed one restarts it
    if result["ok"]:
        change = st.set_address(result["url"], adapter, trust_forwarded=_flag(req.get("trust_forwarded")))
        if change["changed"]:
            moved = True
            said.append(ad.CHANGED)
    else:
        return _no(result["say"])                      # no address, or a relay that cannot publish: nothing is turned on
    st.set_status("on")
    if not st.runtime_current():
        said.append("Setting up the service software. This takes a few minutes." if _setup_started(ws)
                    else "The service software could not be set up here.")
    else:
        started = start_if_on(ws, restart=moved)
        if not started["ok"] and result["ok"]:
            said.append(started["say"])
    if not said:
        said.append("Remote access is on.")
    return {"ok": True, "say": " ".join(said)}


def _pause(ws: Path, req: Dict[str, Any]) -> Dict[str, Any]:
    st = _sib("state")
    if st.status() == "off":
        return _no("Remote access is off, so there is nothing to pause.")
    if st.status() == "paused":                        # a second Pause (R7): where it stands, as a success, and nothing changes
        return {"ok": True, "say": "Remote access is already paused."}
    st.set_status("paused")
    return {"ok": True, "say": "Remote access is paused. Nothing gets in until you resume it."}


def _resume(ws: Path, req: Dict[str, Any]) -> Dict[str, Any]:
    st = _sib("state")
    if st.status() == "on":                            # a second Resume (R7): where it stands, as a success, and nothing is restarted
        return {"ok": True, "say": "Remote access is already on."}
    if st.status() != "paused":
        return _no("Remote access is not paused.")
    refusal = st.host_refusal(ws)
    if refusal:
        return _no(refusal)
    st.set_status("on")
    if not st.runtime_current():                       # missing, or older than this release's lock: set it up first
        return {"ok": True, "say": "Remote access is on again. Setting up the service software first. This takes a few minutes."
                if _setup_started(ws) else "Remote access is on again. The service software could not be set up here."}
    started = start_if_on(ws, restart=True)             # a service that exited while paused is started, and one that runs picks up new software
    return {"ok": True, "say": "Remote access is on again." if started["ok"] else "Remote access is on again. " + started["say"]}


def _off(ws: Path, req: Dict[str, Any]) -> Dict[str, Any]:
    st, la, ad, store = _sib("state"), _sib("launchagent"), _sib("address"), _sib("store")
    cfg = st.settings()
    st.set_status("off")
    still = ""
    if not la.remove(log_dir=st.home() / "logs"):      # L1: the app's registration or the start-up file is still there; access stays off
        still = (" What starts the service when you log in could not all be taken back. Turn remote access off again, or switch Garrick's"
                 " service off in Login Items in System Settings.")
    if cfg["address"]["adapter"] == "relay":
        stopped = ad.relay_stop_result(cfg["port"])
        if stopped.get("say"):                          # the relay still publishes, and only the person can fix why (#839)
            still += " The relay still publishes this Mac. " + stopped["say"]
    with store.txn() as db:
        db["pairing"] = {}
    return {"ok": True, "say": "Remote access is off. Your connected assistants stay listed, and none of them can get in." + still}


def _pair(ws: Path, req: Dict[str, Any]) -> Dict[str, Any]:
    st, store = _sib("state"), _sib("store")
    state = st.status()
    if state == "paused":
        return _no("Remote access is paused. Resume it first.")
    if state != "on":
        return _no("Turn remote access on first.")
    if not st.address()["url"]:
        return _no("Remote access has no address yet. Set it up first.")
    waiting = store.waiting_requests()
    asked = str(req.get("request") or "").strip()
    if asked:
        picked = [r for r in waiting if r["id"] == asked]
        if not picked:
            return _no("That sign-in is not waiting any more. Start it again in your assistant, then choose Show a code.")
    elif len(waiting) == 1:
        picked = waiting
    elif not waiting:
        return _no("No sign-in is waiting. Start one in your assistant, then choose Show a code.")
    else:
        return _no("More than one sign-in is waiting. Pick the one you started, then choose Show a code.")
    made = store.make_pairing_code(request=picked[0]["id"])
    if made is None:
        return _no("That sign-in is not waiting any more. Start it again in your assistant, then choose Show a code.")
    code, seconds = made
    return {"ok": True, "say": "Type this code on the page of the sign-in you picked, within five minutes. It works once, for that sign-in only.",
            "code": code, "seconds": seconds}


def _zone(ws: Path, req: Dict[str, Any]) -> Dict[str, Any]:
    ctx, store = _sib("context"), _sib("store")
    gid, name = str(req.get("grant") or ""), str(req.get("zone") or "").strip()
    grant = store.get_grant(gid)
    if grant is None:
        return _no("That connection is not active.")
    known = ctx.zones(ws)
    ctx.carry_over(ws, gid)                                                 # the zones it reached before 0.110.0 first, so that a change of one keeps the others
    ctx.prune_absent(ws, gid)
    grant = store.get_grant(gid) or grant
    held = sorted(ctx._counts(ws, grant, {z["zone"]: z["walled"] for z in known}))   # from the same look at the list as all the rest
    found = [z for z in known if z["zone"].casefold() == name.casefold()]
    if not found:
        return _no("That zone is not in this workspace.")
    zone = found[0]
    read, write = _flag(req.get("read")), _flag(req.get("write"))
    marker = ctx.zone_marker(ws, zone["zone"])
    stored = (grant.get("zones") or {}).get(zone["zone"], {})
    now = stored if zone["zone"] in held else {}                            # an entry from another folder, or from before markers, is off
    turning_on = (read and not now.get("read")) or (write and not now.get("write"))
    reader = grant.get("kind") == "reader"
    if turning_on and reader and write:
        return _no(ctx.READS_ONLY % zone["zone"])
    if turning_on and zone["walled"] and not _flag(req.get("acknowledged")):   # an open zone has no notice of its own
        return _no("Read the notice first. Nothing was changed.")
    if turning_on and zone["walled"] and not _sib("state").notice_for(str(grant.get("kind") or ""), bool(set(held) - {zone["zone"]})):
        return _no("Garrick cannot read what this gives away, so it was not turned on. Update Garrick.")
    if write and "write" not in grant["classes"]:
        return _no("This connection was not allowed to write, so it cannot write in %s." % zone["zone"])
    if (read or write) and not marker:
        if ctx.keeps_no_birth_time(ws, zone["zone"]):                        # the folder is there; the disk gives no creation time for it
            return _no("%s is on a disk that keeps no creation time for folders. Garrick needs it to tell this folder from one made "
                       "again under the same name, so it was not turned on. Keep the zone on a disk that records it, such as the "
                       "Mac's own disk." % zone["zone"])
        return _no("%s could not be read, so it was not turned on." % zone["zone"])
    waits = ctx.carry_waits(ws, gid)
    if waits and (read or write or zone["zone"] not in held):                 # turning one off that it holds always goes, and leaves the rest to come
        return _no(waits)
    names = {z["zone"] for z in known}
    if turning_on and ctx._stamp(ws) is None and not reader and any(z not in names and e.get("several") is not True for z, e in (grant.get("zones") or {}).items()):
        return _no(ctx.NOT_READ)                                              # the change would drop an old entry that a half-saved list only seems to lack
    opened = not zone["walled"] and (turning_on or ctx.was_open(now))          # what the owner agreed to for a walled zone stays agreed while nothing is added
    if not store.set_zone(gid, zone["zone"], read, write, marker=marker, held=held, opened=opened, settled=not waits):
        return _no("That connection is not active.")
    if not (read or write):
        return {"ok": True, "say": "%s is out of reach for this connection." % zone["zone"]}
    return {"ok": True, "say": "%s is now in reach for this connection. Chats that started before this need a new chat." % zone["zone"]}


def _revoke(ws: Path, req: Dict[str, Any]) -> Dict[str, Any]:
    store = _sib("store")
    grant = str(req.get("grant") or "")
    if not store.revoke(grant):
        return _no("That connection is not active.")
    try:
        _sib("tools/session_start").allow(grant, False, _sib("state").home(), end=True)
    except Exception:
        return {"ok": True, "say": "That connection is revoked. Its next call is refused. A Claude Code session it started may still be open: end it in the Claude app."}
    return {"ok": True, "say": "That connection is revoked. Its next call is refused."}


# A switch is turned on after its whole warning was in the open, as a walled zone is (#1072). An app from before 0.116.0 does not say so, and is refused.
READ_FIRST = "Read first what this gives away. If the window shows no Turn on button for it, update the Garrick app. Nothing was changed."


def _sessions(ws: Path, req: Dict[str, Any]) -> Dict[str, Any]:
    """May this connection start a Claude Code session on this Mac (#952)? Off until the owner says so here; turning it off ends none that is open."""
    state, start = _sib("state"), _sib("tools/session_start")
    if not isinstance(req.get("on"), bool):
        return _no("Say on or off.")
    row = next((g for g in state.grants(ws) if g["id"] == str(req.get("grant") or "")), None)
    if row is None:
        return _no("That connection is not active.")
    if req["on"]:
        why = state.host_refusal(ws) or start.cannot(str(row.get("kind") or ""), row.get("classes") or [])
        if why:
            return _no(why)
        if not _flag(req.get("acknowledged")) and not start.allowed(row["id"], state.home()):
            return _no(READ_FIRST)
    start.allow(row["id"], req["on"], state.home())
    return {"ok": True, "say": "This connection can now start a Claude Code session on this Mac, in a zone it can write." if req["on"]
            else "This connection can no longer start a session. One that is open goes on until it is ended."}


def _switch(ws: Path, req: Dict[str, Any]) -> Dict[str, Any]:
    """One of the connection's own switches (switches.ROWS), on or off: `name` is its key."""
    store, switches = _sib("store"), _sib("switches")
    grant, line = store.get_grant(str(req.get("grant") or "")), switches.row(req.get("name"))
    if not isinstance(req.get("on"), bool):
        return _no("Say on or off.")
    if grant is None:
        return _no("That connection is not active.")
    if line is None:
        return _no("Remote access has no such switch.")
    if req["on"] and switches.kind_of(grant) not in line["kinds"]:
        return _no(switches.not_for(line))
    if req["on"] and not _flag(req.get("acknowledged")) and not switches.on(grant["id"], line["key"]):
        return _no(READ_FIRST)
    if not switches.put(grant["id"], line["key"], req["on"]):
        return _no("That could not be changed. Try again in a moment.")
    return {"ok": True, "say": "That is on for this connection now." if req["on"] else "That is off for this connection now."}


def _rename(ws: Path, req: Dict[str, Any]) -> Dict[str, Any]:
    """The owner's name for a connection (#897). No answer repeats it: an answer may be shown or kept where the name does not belong."""
    store = _sib("store")
    if not isinstance(req.get("name"), str):
        return _no("Type a name for the connection.")
    label = store.clean_label(req["name"])
    if len(label) > store.LABEL_MOST:
        return _no("A name is at most %d characters. Nothing was changed." % store.LABEL_MOST)
    if not store.rename(str(req.get("grant") or ""), label):
        return _no("That connection is not active.")
    return {"ok": True, "say": "The name is saved." if label else "The name is removed. The assistant's own name shows."}


def _sessions_end(ws: Path, req: Dict[str, Any]) -> Dict[str, Any]:
    """End the Claude Code sessions a connection has open: those in the Claude app, and those that Garrick drives (#1018), a turn that runs included. It works
    with remote access off or paused too."""
    state, start, turns = _sib("state"), _sib("tools/session_start"), _sib("tools/turn_record")
    row = next((g for g in state.grants(ws) if g["id"] == str(req.get("grant") or "")), None)
    if row is None:
        return _no("That connection is not active.")
    recs = start.open_of(row["id"], state.home())
    driven = turns.of_grant(row["id"], state.home())
    if not recs and not driven:
        return {"ok": True, "say": "It has no session open."}
    for rec in driven:
        turns.tell_end(rec, state.home())                                      # told first: they end while the others are waited for
    stay = start.finish(recs, state.home()) if recs else []
    lost = {r["id"] for r in stay if start.untold(r, state.home())}          # nothing can say whether it runs: no signal, and off the list
    left = {r["id"] for r in stay} - lost
    for rec in recs:
        if rec["id"] not in left:
            start.forget(rec["id"], state.home())          # it is over: no record of it stays
    more, count = turns.finish(driven, state.home()), len(recs) + len(driven)
    if left or more:
        return _no("%d of its sessions did not end yet. Try again in a moment." % (len(left) + len(more)))
    if lost:
        return {"ok": True, "say": "Garrick could not tell whether %s still runs, so it stopped nothing there and took it off the list. Look in the Claude app, under "
                                   "Code, and end it there if it is open." % ("the session" if len(lost) == 1 else "%d of the sessions" % len(lost))}
    return {"ok": True, "say": "Its session is ended." if count == 1 else "Its %d sessions are ended." % count}


_DO: Dict[str, Callable[[Path, Dict[str, Any]], Dict[str, Any]]] = {
    "enable": _enable, "pause": _pause, "resume": _resume, "off": _off, "pair": _pair, "zone": _zone, "revoke": _revoke,
    "rename": _rename, "sessions": _sessions, "sessions-end": _sessions_end, "switch": _switch}


def view(ws) -> Dict[str, Any]:
    """What Settings shows of remote access now: state.py's own view. Settings' page action reads it again after an action (#822)."""
    return _sib("state").view(Path(ws))


def opened(ws) -> None:
    """Settings › Remote access was opened: a session whose holder died and whose connection is gone is ended now, and not at the next call (#984). It
    changes nothing that the view shows, and a failure says nothing."""
    try:
        if _sib("state").installed(Path(ws)):
            _sib("tools/session_start").sweep_beside(_sib("state").home())
    except Exception:
        pass


def run(ws, req) -> Dict[str, Any]:
    """Do one action of remote access. Never raises: a stop is {"ok": False, "say": a plain sentence} and changes nothing it did not say."""
    try:
        ws = Path(ws)
        req = req if isinstance(req, dict) else {}
        action = str(req.get("action") or "")
        if action not in ACTIONS:
            return _no("Remote access has no such action.")
        if not _sib("state").installed(ws):
            return _no("Remote access is not installed in this workspace.")
        return _DO[action](ws, req)
    except Exception:
        return _no("Remote access could not do that. Nothing was changed that you were not told about.")
