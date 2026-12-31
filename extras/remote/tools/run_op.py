#!/usr/bin/env python3
"""run_op.py: carries out one prepared operation as a process of its own, and writes the receipt.

    python3 run_op.py STATE_FOLDER OPERATION_ID

The service starts it detached at `execute` and returns at once, because a commit and its wall check can take up to
five minutes, which is longer than a client waits for a tool call. It lives on if the service restarts. It holds
`<id>.run`, a lock the whole run, so that `status` can tell a worker that is gone from one that is slow (as
operations.py does for a click), and it writes the receipt into the operation's record before it ends.

The work is a process of its own again: the workspace's page_action.py as a click runs it, with `--via remote`, or,
for a checkpoint, the thread tool scaffold.py as a session runs it. This module never imports page_action.py.

Standard library only, so that it runs on the Python macOS ships.
"""

from __future__ import annotations

import fcntl
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True

try:
    from . import made as made_by, marks
except ImportError:                 # run as a script of its own, as the worker is: its folder is on the path
    import made as made_by
    import marks

VIA = "remote"
PAGE_PYTHON = "/usr/bin/python3"
RUN_TIMEOUT = 420           # seconds: the lock wait (45), a commit and its wall check (300), and slack
LINE_VERBS = ("todo-done", "todo-undo", "todo-date", "todo-edit", "todo-retire")
JSON_VERBS = ("note-add", "todo-add", "park", "wake")
LIFE_VERBS = ("new-project", "new-thread", "rename", "move", "undo")      # #724: make, rename, move and undo (lifecycle.py)
JSON_VERBS = JSON_VERBS + LIFE_VERBS
JSON_VERBS = JSON_VERBS + ("wrap",)           # the wrap's reply is the page action's, as a park's is
NOTE_VERBS = ("note-copy", "note-edit")       # a note's draft copy and a change to a note the connection made (#994, revise.py)
JSON_VERBS = JSON_VERBS + NOTE_VERBS
LONG_WAY = "It took longer than expected and may or may not have been saved. Check the zone at the Mac before trying again."
WALL_SAYS = "A wall holds some material back from this project, so I have not used it. Nothing was written."   # operations.WALL_REFUSAL
CRASHED = "The save did not finish. Nothing more was done. Check the zone at the Mac before trying again."


ASK = (
    "import json, runpy, sys\n"
    "m = runpy.run_path(sys.argv[1])\n"
    "if not callable(m.get('outcome')) or not callable(m.get('prepare')):\n"
    "    sys.exit(3)\n"
    "print(json.dumps(m['outcome'](sys.argv[2], sys.argv[3], False)))\n")


def core_outcome(ws, repo, op: str):
    """What the workspace's own commit record says became of `op` in `repo`: the receipt as a dict, or None when there is none to read
    (an operations.py without the record's calls, no record of this operation, a repository git cannot read). Run as a process of its
    own, as page_action.py is: the service never loads the core's code into itself."""
    path = Path(ws) / "System" / "tools" / "operations.py"
    if not path.is_file():
        return None
    try:
        done = subprocess.run([python(), "-I", "-c", ASK, str(path), str(repo), op], capture_output=True, text=True, timeout=60,
                              stdin=subprocess.DEVNULL, cwd=str(ws))
        got = json.loads(done.stdout) if done.returncode == 0 else None
    except (OSError, subprocess.SubprocessError, ValueError):
        return None
    return got if isinstance(got, dict) else None


def python() -> str:
    return PAGE_PYTHON if os.access(PAGE_PYTHON, os.X_OK) else sys.executable


HELD_SAY = ("If the note holds actions, they are not on the Todo list, which has changes that are not saved yet. "
            "They stay in the note.")


def todo_unsaved(ws: str, zone: str) -> bool:
    """Whether the zone's Todo.md has changes git does not hold. A git that cannot answer counts as a yes."""
    try:
        done = subprocess.run(["git", "-C", str(Path(ws) / "Zones" / zone), "status", "--porcelain", "--", "Todo.md"],
                              capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return True
    return done.returncode != 0 or bool(done.stdout.strip())


def origin_of(rec: dict):
    """Who is writing, as the record kept it at prepare (#734). A record that has none is marked as written by "An assistant" (X8)."""
    o = rec.get("origin")
    return o if isinstance(o, dict) and isinstance(o.get("name"), str) and isinstance(o.get("day"), str) else marks.unknown()


def command(ws: str, rec: dict):
    """(argv, the standard input) of one operation. The request is built here from the record's own fields and
    never from anything else: a field the verb does not take is not sent, and `confirm`, `file`, `key` and
    `destination` are never sent by a model. The words a remote connection wrote carry its mark (marks.py)."""
    verb, zone, f = rec["verb"], rec["zone"], rec.get("fields") or {}
    if origin_of(rec):
        f = marks.words(verb, f, origin_of(rec))
    page = str(Path(ws) / "System" / "status" / "page_action.py")
    base = [python(), page, "--workspace", ws, "--via", VIA]
    if verb in LINE_VERBS:
        argv = base + [verb, "--zone=" + zone, "--file=Todo.md", "--line=" + f["line"], "--op=" + rec["id"]]   # the same id the record is read by
        for field in ("date", "text", "reason"):
            if f.get(field) is not None and field in LINE_FIELDS[verb]:
                argv.append("--%s=%s" % (field, f[field]))
        return argv, None
    if verb == "checkpoint":
        req = {"verb": "checkpoint", "zone": zone, "project": f["project"]}
        for field in ("thread", "items", "drop"):
            if f.get(field):
                req[field] = f[field]
        return [python(), str(Path(ws) / "System" / "tools" / "scaffold.py"), "--root", ws, "checkpoint"], json.dumps(req)
    if verb in LIFE_VERBS:
        return base, json.dumps(life_request(rec))
    if verb in NOTE_VERBS:                # the file is the one revise.py found for the id, and never the caller's
        req = {"verb": verb, "zone": zone, "op": rec["id"], "file": rec["note"]["file"]}
        if verb == "note-edit":
            req.update(text=f["text"], seen=f["text_id"], made=rec["note"]["made"])
            if f.get("passage") is not None:
                req["passage"] = f["passage"]
        return base, json.dumps(req)
    if verb == "wrap":                    # the words go in `input`, as the page action reads them; the tool checks them again
        req = {"verb": "wrap", "zone": zone, "op": rec["id"], "project": f["project"],
               "input": {k: f[k] for k in ("resume", "entry", "message", "todo", "checkpoint", "next") if f.get(k) is not None}}
        if f.get("thread"):
            req["thread"] = f["thread"]
        return base, json.dumps(req)
    req = {"verb": verb, "zone": zone, "op": rec["id"]}
    for field in ("project", "thread", "text", "title", "target", "date"):
        if f.get(field) is not None:
            req[field] = f[field]
    return base, json.dumps(req)


LINE_FIELDS = {"todo-done": (), "todo-undo": (), "todo-date": ("date",), "todo-edit": ("text",), "todo-retire": ("reason",)}

# The fields each of those verbs sends to the page action: its own, and no other. `plan`, `confirm`, `heading` and a party's
# adding are never among them: a rename's confirmation is the service's, and is checked before this runs.
LIFE_FIELDS = {"new-project": ("name", "party", "thread"), "new-thread": ("project", "name"), "rename": ("project", "thread", "to"),
               "move": ("project", "thread", "to"), "undo": ("commit",)}
PARTY_SAY = "That party is not one this zone can use. A party is added at the Mac."
PARTY_WORDS = re.compile(r"is not a party tag in System/context\.md|is a party of ")


def life_request(rec: dict) -> dict:
    f = rec.get("fields") or {}
    req = {"verb": rec["verb"], "zone": rec["zone"], "op": rec["id"]}
    for field in LIFE_FIELDS[rec["verb"]]:
        if f.get(field) is not None:
            req[field] = f[field]
    shown = f.get("_plan")
    if rec["verb"] in ("rename", "move") and isinstance(shown, str) and PLAN_DIGEST.fullmatch(shown):
        req["plan_digest"] = shown      # the plan the owner was shown: the core makes it again under the zone's lock, and a different one writes nothing (C5)
    return req


def clean_say(say: str) -> str:
    """The words of the page action, but for the one refusal that lists the parties of every zone: a walled zone's names
    are not read out to a connection that does not reach it."""
    return PARTY_SAY if PARTY_WORDS.search(say or "") else say


PLAN_DIGEST = re.compile(r"[0-9a-f]{64}")
CORE_PLAN_CHANGED = "Not changed: a note was saved after the plan was made. Check it again."       # scaffold.PLAN_CHANGED
PLAN_CHANGED_SAYS = ("What would change is not what the preview showed. Nothing was changed. "
                     "Prepare it again, and show the owner the new preview.")                       # lifecycle.CHANGED


def life_receipt(made: dict, ws: str, rec: dict) -> dict:
    """The receipt of one of those verbs: the words cleaned, and the commit a new project or thread made, which the page
    action's reply does not carry, from the core's own commit record (the trailer on the commit names this operation)."""
    made = dict(made, say=clean_say(made.get("say", "")))
    if not made.get("ok") and made["say"].strip() == CORE_PLAN_CHANGED:
        made["say"] = PLAN_CHANGED_SAYS                    # the extra's own sentence for a plan that is no longer the one shown
    if made.get("ok") and not made.get("commit") and rec["verb"] in ("new-project", "new-thread"):
        got = core_outcome(ws, Path(ws) / "Zones" / rec["zone"], rec["id"])
        if isinstance(got, dict) and got.get("result") == "done" and got.get("commit"):
            made["commit"] = str(got["commit"])[:64]
    return made


def with_state(argv, stdin, env, ws):
    """A checkpoint says what it read last: the hash of the Resume here block and the key of the checkpoint now in the
    note, which scaffold.py compares again at the write. It is read just before the write, never taken from the model."""
    req = json.loads(stdin)
    look = dict(req, read=True)
    for k in ("items", "drop"):
        look.pop(k, None)
    got = subprocess.run(argv, input=json.dumps(look), capture_output=True, text=True, timeout=120, env=env, cwd=ws)
    try:
        state = json.loads(got.stdout)
    except ValueError:
        return stdin
    if isinstance(state, dict):
        req["base"], req["prev"] = state.get("base"), state.get("key")
    return json.dumps(req)


REPEAT_DONE = "This was already done a few minutes ago. Nothing was saved again."
REPEAT_RUNNING = "The same request is still running. Nothing was sent again."


RUNNING_START = "The same request is still running"      # how the page action opens a repeat of a request that has not ended
QUESTIONS = ("Do you want it done a second time?", "Do you want it done a second time once that one ends?")


def repeat_receipt(reply, text: str, code: int = 1):
    """A repeat that the page action's record answers with a question ("Do you want it done a second time?") is a
    plain receipt here: nothing ran, nothing was saved, and no model can answer the question, so none is passed on."""
    asked = isinstance(reply, dict) and (reply.get("state") == "asked" or "again" in reply)
    if isinstance(reply, dict):
        said = str(reply.get("say") or "")
        if not asked:
            return None                  # a reply that parses is decided by its own fields, never by the words a line carries
    else:
        said = text
        if code == 0 or not text.rstrip().endswith(QUESTIONS):
            return None                  # plain text: only a failed run that ends with the fixed question
    return {"ok": False, "say": REPEAT_RUNNING if said.lstrip().startswith(RUNNING_START) else REPEAT_DONE}


HOOK_OPENS = ("Refused:", "Commit refused:", "The wall check did not run:")     # how the wrap tool and the hook open a refusal of the hook


HOOK_ALLOW = ("To let a refusal through",)


def wall_words(say: str) -> bool:
    """Whether a refusal of a wrap is the zone's commit hook: its text names the zone, the note and the way to let it through,
    none of which a remote caller may be told. It is told by the fixed opening the wrap tool gives a refusal of the hook
    (`Refused:`, wrap.py's say_for) or the hook's own, never by a word in the text: a wrap that failed for another reason, and
    says "wall" in its own words, keeps its reason. Any refusal that opens as the hook's does counts, whatever follows it."""
    text = say.lstrip()
    if text.startswith("Failed:"):          # wrap.py reports a hook refusal that git words like its own as `Failed: git did not commit: <hook text>`
        text = text[len("Failed:"):].lstrip()
        if text.startswith("git did not commit:"):
            text = text[len("git did not commit:"):].lstrip()
        return text.startswith(HOOK_OPENS) or any(mark in text for mark in HOOK_OPENS + HOOK_ALLOW)      # the allow line may come first
    return text.startswith(HOOK_OPENS)


def receipt(verb: str, code: int, out: str, err: str) -> dict:
    """What came back, as a receipt: whether it saved, in the words of the tool, and the commit when it names one."""
    out, err = (out or "").strip(), (err or "").strip()
    try:
        first = json.loads(out) if out.startswith("{") else None
    except ValueError:
        first = None
    made = repeat_receipt(first, out if code == 0 else (err or out), code)
    if made is not None:
        return made
    if verb == "checkpoint" or (out.startswith("{") and verb in JSON_VERBS):
        try:
            reply = json.loads(out)
        except ValueError:
            reply = None
        if isinstance(reply, dict):
            say = str(reply.get("say") or "").strip() or ("Done." if reply.get("ok") else "That was refused.")
            made = {"ok": bool(reply.get("ok")), "say": say[:600]}
            if verb == "wrap" and not made["ok"] and wall_words(say):
                made["say"] = WALL_SAYS                     # the hook's own text names the zone and the note it refused
            if verb == "checkpoint":
                made["wrote"] = bool(reply.get("wrote"))
            if reply.get("commit"):
                made["commit"] = str(reply["commit"])[:64]
            return made
    text = out if code == 0 else (err or out)
    undo = re.search(r"--commit ([0-9a-f]{7,40})", text)
    say = text.split("\nTo undo:")[0].strip()
    made = {"ok": code == 0, "say": (say or ("Done." if code == 0 else "That was refused."))[:600]}
    if undo and code == 0:
        made["commit"] = undo.group(1)
    return made


def write(path: Path, rec: dict) -> None:
    tmp = path.with_name(path.name + ".tmp-%d" % os.getpid())
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(rec, f)
    os.replace(str(tmp), str(path))


def keep_checkpoint(state: Path, rec: dict, ws: str) -> None:
    """The note a checkpoint wrote, as it stands now. The note is uncommitted until the next wrap, and the next
    checkpoint may write over it only while it is exactly this."""
    import hashlib
    f = rec.get("fields") or {}
    rel = ("%s/Threads/%s/%s.md" % (f["project"], f["thread"], f["thread"])) if f.get("thread") else "%s/%s.md" % (f["project"], f["project"])
    try:
        sha = hashlib.sha256((Path(ws) / "Zones" / rec["zone"] / rel).read_bytes()).hexdigest()
        file = state / "operations" / "checkpoints.json"
        try:
            data = json.loads(file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        data["%s/%s/%s" % (rec["grant"], rec["zone"], rel)] = sha
        write(file, data)
    except OSError:
        pass


def made_it(receipt_) -> bool:
    return bool(receipt_ and receipt_.get("ok"))


def remember(state: Path, rec: dict, ws: str) -> None:
    """The record of who made the note (made.py), from the commit that the zone's own history holds for this operation. A note with no
    record is one the connection may copy and never edit, so a failure here is quiet."""
    got = core_outcome(ws, Path(ws) / "Zones" / rec["zone"], rec["id"])
    if isinstance(got, dict) and got.get("result") == "done":
        made_by.remember(state, rec, str(got.get("commit") or ""))


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    state, op = Path(argv[0]), argv[1]
    if not re.fullmatch(r"[0-9a-f]{16}", op):
        return 2
    folder = state / "operations"
    path = folder / (op + ".json")
    run = os.open(str(folder / (op + ".run")), os.O_RDWR | os.O_CREAT, 0o600)
    fcntl.flock(run, fcntl.LOCK_EX)                         # held for the whole run, gone with the process
    rec = json.loads(path.read_text(encoding="utf-8"))
    if rec.get("state") != "running":
        return 0
    ws = rec["workspace"]
    argv_, stdin = command(ws, rec)
    keep = ("PATH", "HOME", "LANG", "LC_ALL", "TMPDIR", "USER", "GARRICK_JOBS_DIR", "GIT_CONFIG_GLOBAL", "GIT_CONFIG_NOSYSTEM",
            "GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL")
    env = {k: os.environ[k] for k in keep if k in os.environ}
    held = False
    if rec["verb"] == "note-add":
        held = todo_unsaved(ws, rec["zone"])               # decided here, before the page action runs, as the refusal was before (#737)
        if held:
            env["GARRICK_REMOTE_HOLD_ACTIONS"] = "1"
    if rec["verb"] in ("note-add",) + NOTE_VERBS and origin_of(rec):
        env.update(marks.env(origin_of(rec)))            # the page action writes the note's `via` and its mark from these (#734)
    state_now, made = "failed", None
    try:
        if rec["verb"] == "checkpoint":
            stdin = with_state(argv_, stdin, env, ws)
        done = subprocess.run(argv_, input=stdin, capture_output=True, text=True, timeout=RUN_TIMEOUT, env=env, cwd=ws)
        made = receipt(rec["verb"], done.returncode, done.stdout, done.stderr)
        if held and made.get("ok"):
            made["say"] = (made["say"] + " " + HELD_SAY)[:600]
        if rec["verb"] in LIFE_VERBS:
            made = life_receipt(made, ws, rec)
        state_now = "saved" if made["ok"] else "refused"
    except subprocess.TimeoutExpired:
        state_now, made = "unknown", {"ok": False, "say": LONG_WAY}
    except OSError:
        made = {"ok": False, "say": CRASHED}
    if rec["verb"] == "checkpoint" and made and made.get("ok"):
        keep_checkpoint(state, rec, ws)
    if rec["verb"] in ("note-add", "note-copy") and made_it(made):
        remember(state, rec, ws)
    fresh = json.loads(path.read_text(encoding="utf-8"))
    fresh.update({"state": state_now, "receipt": made, "finished": time.time()})
    fresh.pop("fields", None)                               # the words are kept only while there is work to do
    fresh.pop("would", None)
    fresh.pop("note", None)
    write(path, fresh)
    return 0


if __name__ == "__main__":
    sys.exit(main())
