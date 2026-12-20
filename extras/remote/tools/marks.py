"""marks.py: the origin of a remote write, in the words it writes (#734).

A desk session reads what a remote connection wrote, and acts on it with more rights than the connection has. So every word a remote
connection authors carries where it came from, in the content, in words a reader sees:

    a note              its `via` says remote and names the connection (page_action.py reads the name from the worker's environment)
    a Todo line         `(remote: <name>)` at its end, for a new line and for a reworded one
    a wrap              one line at the end of the Resume here block, with the name and the date, and `(remote: <name>)` on each new Todo line
    a checkpoint item   `(remote: <name>)` at the end of its words

A write that a connection makes from a walled zone into an open one, or that reaches a walled zone and writes anywhere else, says so too,
and names the connection. A change that has no words of the connection's own (a tick, a new date, park, wake, a rename, a move, a new
project or thread, undo) has nothing to mark: the zone's own history record names its caller as remote.

The name is the client's own, as Settings shows it, and never the name the owner gave the connection (#897). It is cleaned: letters, digits
and a few marks, at most thirty characters. A name that holds the name of a zone, a party or a path is replaced by "An assistant", because
a client chooses its own name and a mark must never carry the name of a place behind a wall. Standard library only.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True

NAME_MOST = 30
MARK_ROOM = 80                                    # the most a short mark adds to a Todo line: " (remote: <30>, reaches a walled zone)" is 64
FALLBACK = "An assistant"
WRITTEN = "Written remotely by"                  # how a block, a note and the threads skill name it: one phrase
WALLED_SAY = "This connection also reaches a walled zone. Check it at the Mac."
SEPARATORS = {ord(c): " " for c in "/\\~"}           # a path is words, not one long word
OPEN_NAME = re.compile(r"[^\w .'’-]", re.UNICODE)


def table_words(text: str, section: str) -> set:
    """The first cell and the backticked tags of each row of the tables under one heading of System/context.md: a party's name and tag, a
    zone's name. The header row of a table is not a row."""
    out, inside, in_table = set(), False, False
    for raw in text.splitlines():
        if raw.startswith("## "):
            inside, in_table = raw[3:].strip().casefold() == section, False
            continue
        row = raw.lstrip().startswith("|")
        header = row and not in_table
        in_table = row
        if not inside or not row or header or set(raw.replace("|", "").strip()) <= set("-: "):
            continue
        cells = [c.strip() for c in raw.strip().strip("|").split("|")]
        out.add(cells[0].replace("*", "").strip())
        out |= set(re.findall(r"`([^`]+)`", raw))
    return out


def hidden_words(ws) -> list:
    """The words no mark may carry: every zone's name and every party's name and tag, from the workspace as it is now. Read as text, never
    by loading the workspace's own code."""
    ws = Path(ws)
    words = set()
    try:
        words |= {p.name for p in (ws / "Zones").iterdir() if p.is_dir() and not p.name.startswith(".")}
    except OSError:
        pass
    try:
        text = (ws / "System" / "context.md").read_text(encoding="utf-8", errors="replace")
        words |= table_words(text, "zones") | table_words(text, "parties")
    except OSError:
        pass
    return sorted({w.casefold() for w in words if len(w.strip()) >= 3})


def names(word: str, low: str) -> bool:
    """Whether `low` (a name, case folded) holds `word`: anywhere for four characters or more, as a word for three."""
    if len(word) >= 4:
        return word in low
    return bool(re.search(r"(?<![^\W\d_])%s(?![^\W\d_])" % re.escape(word), low))


def clean_name(name, ws) -> str:
    """The connection's name as a mark carries it, or "An assistant"."""
    text = " ".join(OPEN_NAME.sub("", " ".join(str(name or "").translate(SEPARATORS).split())).split())[:NAME_MOST].strip()
    if not text:
        return FALLBACK
    low = text.casefold()
    # A zone, a party or a tag of four characters or more anywhere in the name, glued to letters or not: "Workphone" and "Network" both
    # fall back, which is the side that fails closed. One of three characters only as a word, where a digit and an underscore are edges.
    return FALLBACK if any(names(w, low) for w in hidden_words(ws)) else text


def unknown(today=None) -> dict:
    """The origin of a record that has none (prepared before this was kept, and run after an update): a connection nobody can name."""
    return {"name": FALLBACK, "walled": False, "outside": False, "day": today or dt.date.today().isoformat()}


def walled_held(session) -> set:
    """The walled zones a connection holds, in lower case: every one, whichever this chat works in."""
    return {str(h[0]).casefold() for h in session.held} | {str(m[0]).casefold() for m in session.marks}


def origin(session, zone, ws, today=None) -> dict:
    """What a record keeps of who is writing: the name, whether the connection reaches a walled zone and writes outside it, and the
    day. `zone` is the zone written. What counts is what the connection holds, not the zone this chat works in (#908): a chat with no zone
    chosen says it too, and so does a write into one walled zone by a connection that holds another."""
    held = walled_held(session)
    walled = bool(held)
    outside = bool(held - {str(zone).casefold()})
    day = today or dt.date.today().isoformat()
    name = clean_name(getattr(session, "name", ""), ws)
    if name == FALLBACK:                              # names that fall back must not read alike: the short form of the id the receipts use (N3)
        name = "%s %s" % (FALLBACK, hashlib.sha256(str(getattr(session, "grant_id", "")).encode("utf-8")).hexdigest()[:4])
    return {"name": name, "walled": walled, "outside": outside, "day": day}


def line(o) -> str:
    """The visible line of a block or a note: who, and when, and the walled mark where a walled connection wrote outside its zone."""
    out = "%s %s on %s." % (WRITTEN, o["name"], o["day"])
    return out + (" " + WALLED_SAY if o.get("outside") else "")


def tail(o) -> str:
    """The short mark at the end of a Todo line or a checkpoint item."""
    return " (remote: %s%s)" % (o["name"], ", reaches a walled zone" if o.get("outside") else "")


def marked(text, o) -> str:
    """`text` with the short mark at its end, once."""
    text = str(text).rstrip()
    return text if text.endswith(tail(o).strip()) else text + tail(o)


def env(o) -> dict:
    """What the worker hands the page action for a note: the name, and the line a note carries in its body (empty where the write
    is not a walled connection's outside its zone)."""
    return {"GARRICK_REMOTE_CONNECTION": o["name"], "GARRICK_REMOTE_DAY": o["day"],
            "GARRICK_REMOTE_MARK": (line(o) if o.get("outside") else "")}


def words(verb, fields, o):
    """The fields of a request with the mark put on the words the connection wrote: a copy, never the record's own."""
    f = {k: (dict(v) if isinstance(v, dict) else list(v) if isinstance(v, list) else v) for k, v in fields.items()}
    if verb in ("todo-add", "todo-edit") and isinstance(f.get("text"), str):
        f["text"] = marked(f["text"], o)
    if verb == "todo-retire" and isinstance(f.get("reason"), str):
        f["reason"] = marked(f["reason"], o)              # the reason is written after the retired line (X9)
    if verb == "wrap":
        resume = dict(f["resume"])
        resume["stands"] = "%s\n\n%s" % (str(resume["stands"]).rstrip(), line(o))
        f["resume"] = resume
        if isinstance(f.get("entry"), str):
            f["entry"] = "%s\n\n%s" % (f["entry"].rstrip(), line(o))        # the dated entry too (X9)
        todo = f.get("todo")
        if isinstance(todo, dict) and todo.get("add"):
            f["todo"] = dict(todo, add=[marked(x, o) for x in todo["add"]])
    if verb == "checkpoint":
        items = []
        for item in f.get("items") or []:
            item = dict(item)
            key = "said" if item.get("said") else "text" if item.get("text") else None
            if key:
                item[key] = marked(item[key], o)
            items.append(item)
        if items:
            f["items"] = items
    return f
