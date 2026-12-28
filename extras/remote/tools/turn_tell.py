#!/usr/bin/env python3
"""turn_tell.py: how the owner hears that a session that Garrick drives needs a yes, or has finished (#1018).

**The question** goes to the owner's own Telegram chat with the whole action in it, in one message, when Telegram is paired, runs, and is switched on for the
phone (Settings, Notifications). A reply of `yes` to that message releases that one action. An action that turn_words keeps for the Mac is not sent: the
message then says only that something waits there.

**The notice** goes through the jobs extra's `job.notify`, to the ways the owner has turned on: the zone's name, and nothing of the action.

Nothing here decides anything, and a way that fails costs only that way: the approval waits at the Mac all the same.

Standard library only: it runs on the Python macOS ships.
"""

from __future__ import annotations

import importlib.util
import io
import json
import os
import sys
from pathlib import Path

sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parent
try:
    from . import turn_record as tr, turn_words as words
except ImportError:
    if str(HERE) not in sys.path:
        sys.path.insert(0, str(HERE))
    import turn_record as tr
    import turn_words as words

KEPT = ("GARRICK_REMOTE_HOME", "GARRICK_JOBS_DIR", "GARRICK_TELEGRAM_CONFIG")      # what the holder needs of the service's environment, and Claude Code does not get
ASK = "%s wants to %s.\n\n%s\n\nReply yes to this message to let it, once. Reply no to refuse. With no answer in 15 minutes it does not run."
AT_MAC = "%s waits for your yes to an action that only the Mac can show whole. Answer there, in the Ask box of Garrick, within 15 minutes."
NEEDS, FINISHED = "A session needs your yes", "A session has finished"
ONLY_MAC_SAY = "Telegram is not set up to ask you, so an action that cannot be undone can be confirmed only at the Mac, in the Ask box of Garrick."
NOWHERE_SAY = "Telegram is not set up to ask you, and the Ask box is switched off at the Mac, so nobody can confirm an action that cannot be undone: it does not run."
BOTH_SAY = "An action that cannot be undone waits for your yes in Telegram or at the Mac: a yes in this chat is not enough for it."
SILENT_SAY = "No notice is turned on, so nothing tells you when the session needs a yes. Ask here."


def jobs_dir() -> Path:
    given = os.environ.get("GARRICK_JOBS_DIR")
    return Path(given).expanduser() if given else Path(os.environ.get("HOME") or os.path.expanduser("~")) / "Library" / "Logs" / "garrick-jobs"


def guard_dir() -> Path:
    return jobs_dir().parent / "garrick-read-guard"


def _load(name, *places):
    for src in places:
        if src.is_file():
            if str(src.parent) not in sys.path:
                sys.path.append(str(src.parent))
            key = "garrick_turn_" + name
            if getattr(sys.modules.get(key), "__file__", "") == str(src):
                return sys.modules[key]
            spec = importlib.util.spec_from_file_location(key, str(src))
            mod = importlib.util.module_from_spec(spec)
            sys.modules[key] = mod
            spec.loader.exec_module(mod)
            return mod
    return None


def _status(ws, name):
    return _load(name, Path(ws) / "System" / "status" / (name + ".py"))


def _notices(ws):
    return _load("notifications", Path(ws) / "System" / "tools" / "notifications.py")


def telegram(ws):
    """(delivery module, the pairing) when a question can go to Telegram and be answered there, else None."""
    try:
        delivery, state, notices = _status(ws, "telegram_delivery"), _status(ws, "channel_state"), _notices(ws)
        if not delivery or not state or not notices or not hasattr(delivery, "send_exact") or notices.settings(Path(ws)).get("phone") is not True:
            return None
        pair = delivery.pairing(Path(ws))
        return (delivery, pair) if pair and state.row()["state"] == "running" else None
    except Exception:
        return None


def notice_on(ws) -> bool:
    try:
        lib = _notices(ws)
        return bool(lib and lib.wanted(lib.settings(Path(ws)), "needs-you"))
    except Exception:
        return False


def ask_on(ws) -> bool:
    """Whether the Mac shows its Ask box, which holds the dialog: as the app reads the setting."""
    try:
        return json.loads((Path(ws) / "System" / "garrick-settings.json").read_text(encoding="utf-8")).get("ask") is not False
    except (OSError, ValueError, AttributeError):
        return True


def before(ws) -> str:
    """What the chat is told before a start: where a yes that a chat cannot give is given, and that nothing tells when nothing does."""
    there = telegram(ws)
    return (BOTH_SAY if there else ONLY_MAC_SAY if ask_on(ws) else NOWHERE_SAY) + ("" if there or notice_on(ws) else " " + SILENT_SAY)


def notice(ws, zone, event, title) -> bool:
    """One notice through job.notify, with the zone's name and nothing else."""
    try:
        job = _load("job", Path(ws) / "System" / "jobs" / "job.py")
        log = io.StringIO()
        if job is not None:
            os.environ["GARRICK_WORKSPACE"] = str(ws)
            return bool(job.notify("message", title, "In %s." % zone, log=log, zone=Path(ws) / "Zones" / zone, event=event))
        lib = _notices(ws)
        return bool(lib and lib.send(event, title, "In %s." % zone, zone=Path(ws) / "Zones" / zone, root=Path(ws), log=log))
    except Exception:
        return False


def asked(root, rec, a) -> None:
    """Tell the owner of one action that waits."""
    ws, there = rec["ws"], telegram(rec["ws"])
    if there and a["way"] == "outside":
        delivery, pair = there
        try:
            name = " ".join(words.seen(rec["name"])[0].split())
            text = AT_MAC % name if a["mac_only"] else ASK % (name, a["what"], a["exact"])
            if words.units(text) > 4096:
                text = AT_MAC % name
            token = delivery.keychain_token()
            sent = delivery.send_exact(delivery.Bot(token, pair["base"]), pair["chat"], text) if token else 0
            if sent and not a["mac_only"] and text != AT_MAC % name:
                tr.settle(root, rec["id"], a["id"], message=sent)
                _status(ws, "hold").note_approval(rec["id"], a["id"], rec["zone"], a["digest"], a["ends"], sent)
        except Exception:
            pass
    notice(ws, rec["zone"], "needs-you", NEEDS)


def finished(root, rec, state) -> None:
    if state != "cancelled":
        notice(rec["ws"], rec["zone"], "finished", FINISHED)
