#!/usr/bin/env python3
"""turns.py: a session that Garrick drives, for a chat (#1018): opened and ended through session_start.py's tools, and worked with here.

    send      a prompt, in two steps: the first call sends nothing and gives a value for that session and that exact text; the second, with it, sends once
    read      what the last turn answered, or that it still runs, or what it waits for: three sentences, or the whole text in parts
    cancel    stops the turn that runs, and refuses what waits
    approve   a yes from the owner or no in the chat to one action that waits. A yes counts here only for a file that can be put back

**What a call can say:** a session's id, a prompt, a value, an approval's id, yes or no. Never a path, a flag, a model or a mode. The session's zone was
settled by the names `places` gave, as for a session in the Claude app. Only the connection that opened a session reaches it, in a chat of its zone.

**What this does not prove.** The assistant passes the owner's words on. Garrick cannot check that the owner said them: not the yes to a prompt, and not a
yes in the chat to an action.

Standard library only: it runs on the Python macOS ships.
"""

from __future__ import annotations

import os
import re
import secrets
import subprocess
import sys
import time
import unicodedata
import uuid
from pathlib import Path

sys.dont_write_bytecode = True

from . import common, session_start as ss, turn_copy, turn_engine, turn_record as tr, turn_start, turn_tell, turn_words as words, writes

WAIT = 40                           # seconds a call waits for a turn before it says that it still runs
MOST_PROMPT = 8000                  # characters
PART = 6000                         # characters of the whole answer in one part
GIVE_UP, LOST_SAY = tr.GIVE_UP, tr.LOST_SAY

CODEX_OFF_SAY = "Giving work to a Codex session is off for this connection. The owner can turn it on at the Mac, in Settings, Remote access: it is a switch of its own. Nothing was sent."
OFF_SAY = "Giving work to a session is off for this connection. The owner can turn it on at the Mac, in Settings, Remote access. Nothing was sent."
NO_SESSION = "There is no such session that Garrick drives. session_list gives the ones that are open."
PROMPT_SAY = "That prompt has something in it that Garrick does not pass on: %s. Nothing was sent."
READ_BACK = ("Nothing is sent yet. Read this prompt to the owner now, word for word, and stop: %s. Send it with this confirmation only after the owner says yes "
             "to those words. It works for 10 minutes, once. Garrick cannot check who said yes.")
BUSY_SAY = "That session still works on the prompt before this one. Nothing was sent. session_read tells how it goes, and session_cancel stops it."
NOT_THIS = "That confirmation is not the one of this prompt in this session, or it was used. Nothing was sent. Send the prompt with no confirmation, and read it back again."
LATE_SAY = "That confirmation is older than 10 minutes. Nothing was sent. Send the prompt with no confirmation, and read it back again."
NOTHING_YET = "Nothing was sent to that session yet."
RUNS_SAY = "It is still running. Look again in a moment."
NOT_STARTED = "The turn did not start. Nothing was sent."
NO_TURN = "Nothing runs in that session."
OUTSIDE_SAY = "A yes in this chat is not enough for that action, because it cannot be undone from here. The owner answers %s. A no in this chat is enough."
OPENED_SAY = ("The session %s is open, and nothing was sent to it. Send its first prompt with session_send. Garrick drives it: it does not show in the Claude app. %s")
PREVIEW_SAY = ("This would open a session of Claude Code named %s, in %s, on %s, that this chat gives work to. The prompts and the answers pass through the assistant's "
               "provider. It holds the workspace's rules and its context file, with the names of the parties of every zone. It reads its zone, the pages of the two wikis that the walls let it, "
               "and Garrick's own rules, skills and tools with no question. A web search runs with no question too, and its words go to the search service. Each other action waits for a yes from the owner. %s Garrick cannot check that the owner answered this preview. Nothing is started yet.")

CODEX_PREVIEW_SAY = ("This would open a session of Codex, not of Claude Code, named %s, in %s, on %s, that this chat gives work to. The prompts and the answers pass through the assistant's "
                     "provider and through Codex's. It holds the workspace's rules and its context file, with the names of the parties of every zone. It reads its zone, the Knowledge wiki "
                     "and Garrick's own rules, skills and tools with no question, and what this Mac says of itself: its settings files, name, serial number, network setup, accounts and apps. A command or a "
                     "script that only reads there does not ask. It has no connectors, no web search and no helpers, and its commands reach no network, with a yes or without. Every command that does more, and each other action, waits for a yes from the owner, a page "
                     "of the Meetings wiki too. %s Garrick cannot check that the owner answered this preview. Nothing is started yet.")


def off_say(engine) -> str:
    return CODEX_OFF_SAY if engine == "codex" else OFF_SAY


def root() -> Path:
    return common.state_root()


def allowed(grant_id, base=None, engine=None) -> bool:
    return tr.allowed(grant_id, base or root(), engine)


# ------------------------------------------------------------------ the sessions

reap, tell_end = tr.reap, tr.tell_end


def running(base=None) -> list:
    """The sessions that are open, after a look. One with no turn for a day ends, and so does one that does not work and whose connection is gone or does not
    hold its zone as it was: no chat could reach it, and it would keep one of the three places. The copies stay."""
    base, out = base or root(), []
    for rec in tr.sessions(base):
        now = reap(base, rec)
        busy = now.get("state") in tr.BUSY
        if not busy and (time.time() - rec["used"] > tr.IDLE_KEEP or not connection(base, rec) or shut(base, rec)):
            tr.forget(base, rec["id"])
        else:
            out.append(rec)
    turn_copy.tidy(base)
    return out


def connection(base, rec) -> bool:
    """Whether the connection of a session is still there, whatever its switch says: with the switch off its sessions can still be listed and ended."""
    grants = (ss.read(Path(base) / ss.GRANTS) or {}).get("grants")
    return isinstance(grants, dict) and any(ss.who(g) == rec["grant"] and isinstance(v, dict) and not v.get("revoked") for g, v in grants.items())


def shut(base, rec) -> bool:
    """Whether the connection of a session does not hold its zone any more as it did. What cannot be read ends nothing, and neither does a list of zones
    saved a moment ago: one that is being written can show fewer zones than it has."""
    try:
        return tr._sib("context")._stamp(Path(rec["ws"])) is not None and not tr.reaches(base, rec)
    except Exception:
        return False


def mine(s, rec) -> bool:
    return rec["grant"] == ss.who(s.grant_id) and writes.Writes(s).may_write(rec["zone"]) and s.zone_allowed(rec["zone"]) and not common.elsewhere(s, rec["zone"])


def find(s, session):
    return next((r for r in running() if r["id"] == session and mine(s, r)), None) if isinstance(session, str) and tr.ID.fullmatch(session) else None


def whose(rec) -> dict:
    """What an answer says of a session's engine: nothing for Claude Code, as before there was another."""
    return {"engine": rec["engine"]} if rec.get("engine") else {}


def row(rec) -> dict:
    now = tr.turn(root(), rec["id"]) or {}
    return {**whose(rec), "session": rec["id"], "name": rec["name"], "zone": rec["zone"], "driven_by": "garrick", "started": time.strftime("%Y-%m-%d %H:%M", time.localtime(rec["created"])),
            "state": now.get("state") or "ready"}


def can_open(s, plan):
    """The refusal of a start that no session could come from, or None."""
    engine = turn_engine.of(plan)
    why = engine.can(engine.exe() or "")[1]
    return common.refusal("no_codex" if plan.get("engine") else "no_claude", why) if why else None


def preview_say(s, plan) -> str:
    return (CODEX_PREVIEW_SAY if plan.get("engine") else PREVIEW_SAY) % (ss.quoted(plan["name"]), ss.shown(plan["folder"]), plan["mac"], turn_tell.before(s.workspace))


def open_one(s, plan) -> dict:
    """Open a session: a record, and no process. The rules and the read guard are tried now, so that a fault shows before the first prompt. Called under the
    lock of the starts, with the preview spent."""
    base, sid = root(), secrets.token_hex(8)
    marker = next((h[3] for h in getattr(s, "held", ()) if h[0] == plan["zone"]), None)
    rec = {"id": sid, "grant": ss.who(s.grant_id), "ws": str(Path(s.workspace).resolve()), "zone": plan["zone"], "marker": marker, "project": plan["project"], "thread": plan["thread"],
           "name": plan["name"], "created": time.time(), "used": time.time(), "turns": 0, "opened": False, "conversation": str(uuid.uuid4()), **whose(plan)}
    try:
        turn_start.rules(rec["ws"], rec["zone"], rec["project"] or "", rec["thread"] or "")
        hooks = turn_start.guard_folder(rec["ws"], ss.home())
        if not hooks:
            raise turn_start.Stop(turn_start.NO_GUARD_SAY)
        walled = {z["zone"]: z["walled"] for z in tr._sib("context").zones(Path(rec["ws"]))}
        tr.of(base, sid).mkdir(mode=0o700)
        closed = turn_start.closed(base, turn_tell.jobs_dir(), turn_tell.guard_dir(), hooks, ss.home())
        turn_engine.of(rec).trial(base, rec, walled, hooks, tr.of(base, sid), closed, turn_tell.guard_dir())
        rec = tr.keep(base, tr.folder(base) / (sid + ".json"), rec)
        if not tr.still(base, rec):
            tr.forget(base, sid)
            return common.refusal("sessions_off", off_say(rec.get("engine")))
    except turn_start.Stop as e:
        tr.forget(base, sid)
        return common.refusal("not_started", str(e))
    except OSError:
        tr.forget(base, sid)
        return common.refusal("not_started", NOT_STARTED)
    return dict(row(rec), state="started", say=OPENED_SAY % (ss.quoted(rec["name"]), turn_tell.before(s.workspace)))


def finish(rec, base=None, seconds=30) -> bool:
    """End a session: its turn is stopped, and its record goes. False when the turn has not ended yet."""
    return not tr.finish([rec], base or root(), seconds)


# ------------------------------------------------------------------ a prompt

def bad_prompt(prompt) -> str:
    """What keeps a prompt from being passed on, or ""."""
    if not isinstance(prompt, str) or not prompt.strip():
        return "it is empty"
    if len(prompt) > MOST_PROMPT:
        return "it is longer than %d characters" % MOST_PROMPT
    if any(unicodedata.category(c) in ("Cc", "Cf", "Cs", "Co", "Cn", "Zl", "Zp") and c != "\n" for c in prompt):
        return "a character that is not seen"
    if re.search(r"(?:^|[\s(\"'\u201c\u2018])@", prompt):
        return "a word that starts with @, which Claude Code reads as a file to open"
    return ""


def send(s, session, prompt, confirmation=None) -> dict:
    until = time.time() + WAIT                                      # for the whole call: the look at Claude Code, the start and the wait
    if not allowed(s.grant_id) and not allowed(s.grant_id, None, "codex"):
        return common.refusal("sessions_off", OFF_SAY)
    roaming = common.host_refusal(s.workspace)
    if roaming:
        return common.refusal("not_this_mac", roaming)
    rec = find(s, session)
    if rec is None:
        return common.refusal("no_session", NO_SESSION)
    if not allowed(s.grant_id, None, rec.get("engine")):
        return common.refusal("sessions_off", off_say(rec.get("engine")))
    why = bad_prompt(prompt)
    if why:
        return common.refusal("bad_prompt", PROMPT_SAY % (why.replace("Claude Code", "Codex") if rec.get("engine") else why))
    base = root()
    if confirmation in (None, ""):
        if (reap(base, rec) or {}).get("state") in tr.BUSY:
            return common.refusal("still_running", BUSY_SAY)
        return {"state": "read_back", "session": rec["id"], "name": rec["name"], "prompt": prompt, "confirmation": tr.offer(base, rec, prompt), "say": READ_BACK % ss.quoted(prompt)}
    engine = turn_engine.of(rec)
    exe = engine.exe()
    mode, why = engine.can(exe or "")
    if why:
        return common.refusal("no_codex" if rec.get("engine") else "no_claude", why)
    with tr.locked(base):                                           # one send at a time on this Mac: a repeat finds the first one's record
        now, digest = reap(base, rec), tr.prompt_digest(rec["grant"], rec["id"], prompt)
        if now and now["value"] == tr.value_digest(confirmation) and now["prompt"] == digest:
            started = True                                          # the same call again: the turn it started, never a second one
        else:
            why = tr.confirmed(base, rec, prompt, confirmation)
            if why:
                return common.refusal("not_confirmed", LATE_SAY if why == "late" else NOT_THIS)
            if now.get("state") in tr.BUSY:
                return common.refusal("still_running", BUSY_SAY)
            if not tr.still(base, rec):
                return common.refusal("sessions_off", off_say(rec.get("engine")))
            started = launch(base, rec, prompt, digest, tr.value_digest(confirmation), exe, mode, until - time.time())
    if not started:
        return common.refusal("not_started", NOT_STARTED)
    return wait(s, rec, max(0, until - time.time()))


def launch(base, rec, prompt, digest, value, exe, mode, seconds=GIVE_UP) -> bool:
    """Spend the confirmation, write the turn down, and hand the prompt to a holder of its own. Under the lock of the sessions."""
    where, n = tr.of(base, rec["id"]), rec["turns"] + 1
    for p in list(where.glob("a-*.json")) + [where / "ask.json", where / "text.txt", where / "cancel"]:
        try:
            p.unlink()
        except OSError:
            pass
    rec = tr.keep(base, tr.folder(base) / (rec["id"] + ".json"), dict(rec, turns=n, used=time.time()))
    tr.put_turn(base, rec["id"], {"n": n, "state": "starting", "prompt": digest, "value": value, "started": time.time(), "ended": 0, "pid": 0, "began": "", "tool": "", "why": "",
                                  "say": "", "changes": ""})
    env = dict(ss.environment(), PYTHONDONTWRITEBYTECODE="1", GARRICK_REMOTE_HOME=str(base), **{k: os.environ[k] for k in turn_tell.KEPT[1:] if os.environ.get(k)})
    try:
        got = subprocess.run([ss.PYTHON if os.access(ss.PYTHON, os.X_OK) else sys.executable, str(Path(__file__).resolve().parent / "turn_hold.py"), "hold", str(base), rec["id"], str(n),
                              exe, mode], input=prompt.encode("utf-8"), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env, cwd="/", start_new_session=True, timeout=min(GIVE_UP, max(5, seconds)))
        begun = got.returncode == 0
    except (OSError, subprocess.SubprocessError):
        begun = tr.held(base, rec["id"])
    if not begun:
        with tr.locked(base, rec["id"]):
            now = tr.turn(base, rec["id"]) or {}
            if now.get("state") == "starting" and not tr.held(base, rec["id"]):
                tr.put_turn(base, rec["id"], dict(now, state="failed", why="start", say=NOT_STARTED, ended=time.time()))
    return begun


def wait(s, rec, seconds=None) -> dict:
    """The state of a session's turn, once it is over or waits for a yes, or after WAIT seconds as it is."""
    base, until = root(), time.time() + (WAIT if seconds is None else seconds)
    while time.time() < until:
        now = reap(base, rec)
        if now.get("state") not in tr.BUSY or (now["state"] == "waiting" and open_approvals(base, rec)):
            break
        time.sleep(0.2)
    return state(s, rec)


# ------------------------------------------------------------------ what a chat is told

def open_approvals(base, rec) -> list:
    return [a for a in tr.approvals(base, rec["id"]) if tr.waits(base, rec["id"], a)]


def where_said(s, a) -> str:
    asked = a["message"] and not a["mac_only"]
    return "by replying yes to the message in Telegram that shows it, or at the Mac, in Garrick" if asked else "at the Mac, in Garrick"


def wanted(s, a) -> dict:
    """One action that waits, as a chat is told of it."""
    spoken = a["what"] + ", which only the Mac shows whole" if a["mac_only"] and a["why"] == "odd" else words.spoken(a)
    out = {"approval": a["id"], "action": spoken, "minutes_left": max(1, int((a["ends"] - time.time() + 59) // 60)), "yes_in_this_chat": a["way"] == "chat"}
    if a["way"] == "chat":
        out["exact"] = a["exact"]
    out["say"] = ("It waits for a yes from the owner to %s. Its whole text is in `exact`: say what it holds, and read it out when the owner asks. Ask the owner now, and pass the "
                  "answer on with session_approve." % spoken if a["way"] == "chat" else
                  "It waits for a yes from the owner to %s. %s" % (spoken, OUTSIDE_SAY % where_said(s, a)))
    return out


def state(s, rec, whole=False, part=1) -> dict:
    base = root()
    now = reap(base, rec)
    out = {**whose(rec), "session": rec["id"], "name": rec["name"], "state": now.get("state") or "ready"}
    if not now:
        return dict(out, say=NOTHING_YET)
    if now["state"] in tr.BUSY:
        waits = [wanted(s, a) for a in open_approvals(base, rec)]
        if waits:
            return dict(out, state="waiting", waiting=waits, say=" ".join(w["say"] for w in waits[:1]) + (" %d more wait too." % (len(waits) - 1) if len(waits) > 1 else ""))
        return dict(out, state="running", say=RUNS_SAY)
    text = tr.text_of(base, rec["id"])
    ended = [a for a in tr.approvals(base, rec["id"]) if a["state"] in ("late", "no", "ended", "changed", "yes")]
    not_run = "%d action%s had no yes in time or got a no, and did not run." % (len(ended), "" if len(ended) == 1 else "s") if ended else ""
    if whole:
        parts = max(1, (len(text) + PART - 1) // PART)
        part = part if isinstance(part, int) and 1 <= part <= parts else 1
        return dict(out, text=text[(part - 1) * PART:part * PART], part=part, parts=parts, say="Part %d of %d of the answer." % (part, parts) if text else "It gave no text.")
    short, more = words.three(text) if text else ("", False)
    return dict(out, say=" ".join(x for x in (now["say"], short, not_run, now["changes"]) if x) or "It ended with no answer.", more=more)


STATUS = {"done": "Its last prompt is done.", "failed": "Its last prompt ended with an error.", "cancelled": "Its last prompt was stopped.", "stopped": "Garrick stopped its last prompt.",
          "lost": "Its last prompt ended by itself."}


def status(rec) -> dict:
    return {**whose(rec), **_status(rec)}


def _status(rec) -> dict:
    """What a session is doing, for session_status: no word of a prompt, an answer or an action. What waits for the owner comes first."""
    base = root()
    now = reap(base, rec)
    if now.get("state") not in tr.BUSY:
        return {"state": now.get("state") or "ready", "say": STATUS.get(now.get("state"), "It waits for its first prompt.")}
    waits = open_approvals(base, rec)
    if waits:
        n = len(waits)
        return {"state": "waiting", "say": "It waits for a yes from the owner to %s. session_read says to what." % ("one action" if n == 1 else "%d actions" % n)}
    tool = {"tool": "a connector's tool" if now["tool"].startswith("mcp__") else now["tool"]} if now.get("tool") else {}
    return dict({"state": "running", "say": "It is working."}, **tool)


def read(s, session, whole=False, part=1) -> dict:
    rec = find(s, session)
    if rec is None:
        return common.refusal("no_session", NO_SESSION)
    if (tr.turn(root(), rec["id"]) or {}).get("state") in tr.BUSY:
        wait(s, rec)
    return state(s, rec, whole is True, part)


def cancel(s, session) -> dict:
    rec = find(s, session)
    if rec is None:
        return common.refusal("no_session", NO_SESSION)
    base = root()
    if reap(base, rec).get("state") not in tr.BUSY:
        return {"session": rec["id"], "name": rec["name"], "state": "ready", "say": NO_TURN}
    tell_end(rec, base)
    until = time.time() + 30
    while tr.held(base, rec["id"]) and time.time() < until:
        time.sleep(0.1)
    return state(s, rec) if not tr.held(base, rec["id"]) else {"session": rec["id"], "name": rec["name"], "state": "ending", "say": "It was told to stop and has not stopped yet."}


def approve(s, session, approval, answer) -> dict:
    """The owner's word in the chat on one action. Yes only for what can be undone; no for any."""
    rec = find(s, session)
    if rec is None:
        return common.refusal("no_session", NO_SESSION)
    if answer not in ("yes", "no"):
        return common.refusal("bad_answer", "The answer is yes or no. Nothing was done.")
    base = root()
    a = tr.approval(base, rec["id"], approval)
    if a is None:
        return common.refusal("not_waiting", tr.NOT_WAITING)
    counts, say = tr.answer(base, rec["id"], approval, answer == "yes", "chat")
    if not counts:
        return common.refusal("needs_the_owner", OUTSIDE_SAY % where_said(s, a)) if say == tr.OUTSIDE_NEEDED else common.refusal("not_waiting", say)
    until = time.time() + 5                                          # the holder takes it up within a moment: the state that follows is the one after it
    while time.time() < until and not (tr.approval(base, rec["id"], approval) or {"taken": True}).get("taken") and tr.held(base, rec["id"]):
        time.sleep(0.1)
    return dict(wait(s, rec, 10), answered=answer)
