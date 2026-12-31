#!/usr/bin/env python3
"""ask.py: the ask box. On for everyone; Settings › Menu bar › *Answer in the
Ask box* switches it off, as `"ask": false` in System/garrick-settings.json.

    python3 ask.py --workspace ~/Garrick ask "open Pricing in Claude"
    python3 ask.py --workspace ~/Garrick ask --json "park Pricing"   each line as it comes, for the app
    python3 ask.py --workspace ~/Garrick warm      start the session, answer nothing
    python3 ask.py --workspace ~/Garrick keep      the app's: start the session if it is not running, hold the lease
    python3 ask.py --workspace ~/Garrick reset     a fresh conversation now
    python3 ask.py --workspace ~/Garrick stop      stop the server and its session
    python3 ask.py --workspace ~/Garrick status    the server, the session's age and its turns
    python3 ask.py --workspace ~/Garrick --list    the workspace list the session is given

Garrick.app sends what is typed in its panel's field, or in the box ⌘G opens,
here. A short request in plain words ("open Pricing", "park the launch
video", "what's open") comes back as one sentence and the actions it took.

**One warm session, cleared every three hours.** A small server keeps one
assistant session open, reached through a socket in the jobs folder that
only you can read. With Claude (GARRICK_HARNESS unset or `claude`) it is one
`claude -p` process in stream-json mode, with no tools, no MCP servers and no
transcript on disk, so a request answers in a second or two and a follow-up
("no, the other one") works. It is sealed, as the answer session below is:
it holds its brief and what each request sends it, and nothing else. A
session older than three hours is replaced before the next request, and the
server exits after three hours with nothing asked of it. Codex has no such
mode: each request is one `codex exec` through agent.py, read-only, given
the last few exchanges again, run in an empty folder outside the workspace
that is removed when it returns, so no AGENTS.md of the workspace's is found.

**Renewed by size (#261, slice E).** Each Claude turn measures its
session's context from the `result` event (measured()). Once either session
holds RENEW_AT of what its tier's model takes (agent.INPUT_SIZE), the reply
says `"refreshed": true` and, once it is sent, both sessions are replaced
and started again, so the next request finds them warm (Asker.renew()).
Only after an exchange that finished: never after a Stop, a cap or a
failure, and never while a question waits for its answer. Nothing is
carried over, no summary either: the new processes start sealed, as every
one does, and are told only `<refreshed/>`, so a follow-up that leans on
what went is asked about, or finds its records again.

**The session starts with the app, belongs to it, and is marked.** With Ask
on, Garrick.app sends `keep` a second after its window shows and every two
minutes after: the server starts the session when it is not running, and
never replaces one that is (the age rule above stays with `warm` and the
requests). Each `keep` holds a lease of LEASE seconds. While it is held, a
session that has died is started again within TICK seconds, once between
two keeps so a CLI that dies as it starts is not started every tick, and by
the next keep after that, each time with one line in ask.log that says so
and nothing else. When the lease lapses (the app crashed, or was
force-quit) the server stops, session and all. The app sends `stop` when it
quits, and `keep` with the flag off stops the server. Every process the
server starts carries MARKER (notifications.BACKGROUND), so the user's
assistant hooks send no notice for it; and none carries `CLAUDECODE` or a
`CMUX_*` variable, and the CLI is the real binary (handoff.find_claude()),
never a terminal's wrapper, so cmux has no record of it. With
`--no-session-persistence` it writes no transcript, so no list Garrick reads
of work sessions shows it. A new process, however it started, is given the
whole workspace list with its first request.

**One connection, read line by line.** A request's reply is JSON lines on
its connection: none or more `{"progress": "<text>"}` while it works, then
exactly one final line, the reply, which always carries `kind`: `command`,
`clarify` or `answer` (`command` where the reply names none). `call()`
hands each progress line to whoever asked, and `--json` prints them as they
come, so the app's window shows what is happening and never waits for the
end to show anything. Asker.progress is what a turn says progress through;
the server points it at the connection for that request only.

**Stop is said on the same connection**, as the line `{"stop": true}`. While a Claude
turn waits on the session, the server listens to the connection too, and on
STOP ends the session process: `claude -p` documents no way to interrupt a
turn in stream-json mode, so the conversation goes with it. The other
session is stopped too, and everything both were told is cleared, as at a
wall: the next request starts a new conversation in fresh sessions, told
the whole list. The final line then
says `"stopped": true`, and nothing the session proposed has run, because
it had proposed nothing yet. When the request had already started afresh
at a wall, the final line says so, with `"reset": "wall"` (#294). A client
that leaves is not a Stop: the turn runs on, as before. `call()` sends STOP when
it is interrupted (Ctrl-C, or the app's Stop, which sends SIGINT). With
Codex the call is ended too, through agent.run()'s `stop`, nothing it said
is kept or carried out, and the exchanges it would send again are cleared,
as at a wall (OnceSession, #261 slice F).

A Claude session that reports an error, its budget spent say, is stopped,
so the next request starts a fresh one. One server per workspace: a lock
beside the socket keeps a second from starting, and a client that hears
nothing for ASK_WAIT seconds stops waiting and says so. That wait covers
the slowest request the server can be given, an action that commits and so
waits for the zone's wall check among them; and a client that gives up all
the same says the change may still be on its way and what to look at, never
just to ask again. ASK_WAIT is operations.py's, from its clock.

**The tier is the scheduled jobs' kind; the caps are Ask's own (#282).** The
session runs on GARRICK_ASK_TIER (`haiku`, or `sonnet`, `opus`), named as a
tier, never a model, as agent.py names them. It loads agent.py's deny
profile, headless-settings.json. Every request is one line in agent.py's
ledger, as job `ask`, and one call against Ask's own caps there,
GARRICK_CAP_ASK_HOUR (60), GARRICK_CAP_ASK_DAY (300) and
GARRICK_CAP_ASK_COST_DAY (20 dollars), never the scheduled jobs': a
morning of asking leaves the night's jobs their budget, and the jobs'
caps reached leave Ask its own. A request past a cap is refused, calls
nothing, and says in plain words which limit it reached and the time it
can answer again (capped()); the variables are for the docs, not the box.
A Claude session as a whole stops at GARRICK_MAX_CALL_USD, and the next
request starts another. ask.py needs agent.py: the scheduled jobs extra's,
in System/jobs/ beside System/status/, else its own.

Without the jobs extra it uses the copy of agent.py and of the deny list
beside this file (#1042); the ledger is the same one, in the jobs folder, so
it goes on where it was when the extra is added.

**One session with Garrick's read tools (#358, #476).** With Claude as the
harness it is how Ask works; Codex gets the fixed pipeline. session_for() returns an AgentSession: one `claude -p`, sealed as the others
are, whose only MCP server is ask_tools.py (search, read, places,
thread_state, owed, propose) and whose `--allowedTools` name those alone. Every
turn goes to it (Asker.converse()), with no command session first; a plain
"open X" or "park X" goes to a session of its own on the small tier
(Asker.plain()). The server applies the wall test to every result
(ask_scope.admits(), the test Asker.admit() uses too) and keeps the
conversation's state in a folder inside the session's sealed home: what it
admitted and handed out, and a latch a wall sets. After each turn Garrick reads
that state: a latched wall stops both sessions, starts them again, and the
reply is the rules' sentence alone (Asker.wall_stop()). A proposal from a
conversation that has read a record is offered as a button (Asker.offered()),
never run; one from a conversation that has read none runs through carry_out(),
as a command always has. With Codex, everything below holds as it did.

**The model proposes, this file disposes.** The session sees only names and
states: each request carries the live projects and threads of every zone,
from their frontmatter, sent again only when it has changed, and `<names>`,
each name the request holds as it was heard and what ask_scope.mentions()
settled it to: a party, a person and their party, a project or a thread.
The session loads no System/context.md or names.md, so an alias or a person reaches it
that way, and only the ones the request names. It answers with JSON
(ask-brief.md). Each action is checked against that list, then:

    open       comes back to the app as a folder to open, in an app the
               request named or the user's default; an app switched off in
               Settings is refused, and the app checks it again. With the
               cmux extra's desk ready (`dk`), cmux opens it as a tab that
               starts the session, as the page's buttons do
    park, wake run through page_action.perform(), as the page's buttons do:
    note-add   a note to yourself ("note for Acme pricing: ..."): a dated file
               in the thread's Notes/ folder, its actions on the zone's Todo
               list, one commit (#569); the reply is *Noted in Acme, Pricing.*
    todo-add   the status field or the line, committed in the zone's
               repository, with the durable record the page's clicks keep,
               and, as any caller's action ends, the one request for the
               page (#344). The reply's `acted` lists each request run with
               its reply, so the app hands them to the page as a click's
               are, and a park from the box moves its row at once

Nothing else: no ticking, no jobs, no settings, nothing sent. What happened
is carried into the next request as `<last-results>`.

**A question is answered from the records, which this file reads (#261,
slice C).** Before a request reaches any session, ask_scope.mentions()
settles the names in it to parties and places, from the list and from
System/context.md; a name that fits two entries is asked about (`kind:
"clarify"`) and nothing is read. For a question about what is *in* the
records the session proposes a `find` instead of actions: a route
(meetings, knowledge, a thread, Garrick's docs) and the words to look for.
ask_scope.scope() checks it against the list, ask_scope.search() reads files
inside that scope only, Sources/ documents through extract.py among them,
and a second session answers from the passages, on GARRICK_ASK_ANSWER_TIER
(`sonnet` unless set). It has no tools and proposes nothing: its reply is
said, never carried out, so text inside a record can never become an
action. It holds nothing but its brief, the list and the records admitted.
Both sessions are sealed alike: no settings but the deny profile
(`--setting-sources ""`), so no CLAUDE.md, rules or context of the user's;
no memory (CLAUDE_CODE_DISABLE_AUTO_MEMORY); and an empty folder outside
the workspace as the working folder, made when the session starts, removed
when it stops (sealed_folder()). The find and its answer are one call
against the caps and one line in the ledger. With Codex a question gets a
plain reply that answers need Claude.

**The wall reset.** Asker.admit() is the only way a record reaches a
prompt, and it adds the parties of what it admits to Asker.seen: a meeting
its `parties:`, a project or a thread its hub's `party:`, Knowledge and the
docs none; the parties a request names are added too, since the answer
session is sent the request. Asker.heard is the same for the command
session, which is sent every request with its `<names>`: the parties each
request names, and those of each place one of its actions named. Each
set is kept for one process, and goes when that process ends or another
takes its place, whichever session it is. Before a request is sent, and again
before anything is read, a party walled from one in `seen` or `heard` (any
party at all, for a question across every zone) stops both sessions and
clears everything they were told: the results, the questions waiting for a
yes, `seen`, `heard`, the records admitted, and which process was given
the list. The new processes get the new request
only, and the reply carries `"reset": "wall"`. A request the box asked
about is never carried across: no reliable test can say that the user's
own words name nothing on the far side. When the answer to its question is
what crosses the wall, or the records it leads to are, nothing of either
is sent to the new processes and nothing is read: the reply says so
(REFILLED), and its `refill` holds the question with the option the
answer settled it to, "Where does Pricing stand? (Pricing in Work)", for
the app to put back in the box. Sent from there, it is a new request like
any other, and settles without the question (#294). A question with no
names reads its zone within one group of parties no wall divides; when a
wall held records back, the answer ends with the rules' sentence for it,
word for word, and says nothing of what it held.

**One zone at a time (#317).** A question about meetings or a thread is
answered inside one zone: the one its names live in, else the window's
(`--zone`, its selector, kept by the app), else the one last answered in.
With names in two zones, or nothing to go on, the box asks which zone, with
the zones as buttons (`zones`, each with its colour), and nothing is read;
the zone picked (`--picked`) settles it. The sessions hold one zone's
records: a window set to another zone, or a question whose names lead to
another, stops both before anything is sent or read, as a wall does, and
the reply says `"reset": "zone"`. The command session is told the window's
zone as `<zone>`, a name only.

**What you owe is listed by Garrick, never told to a session (#316).** A
question about what to do, what is due or overdue, what you owe someone or
what you wait on comes back from the command session as a find with route
`actions`. Garrick reads the zones' Todo lists through the todo skill's own
reader, and each live thread's next step when the request names next actions,
or its Waiting on row when it asks what is waited on,
keeps what falls inside the find's place, the parties the request names and
its period, orders them as the digest does, and says them itself
(Asker.listed()): ten at most in the window, for a period its own items
after three overdue lines, and the first five aloud; the rest comes back as
`more`, for the window to list when "And N more" is clicked (#329). No
session is told the items, so nothing either holds changes and a list may
cover every zone and both sides of a wall, each item labelled with its zone. Meeting pages are never read for it. Codex answers
it too: no model writes it.

**An answer cites its records (#261, slice D).** The answer session replies
with claims, each naming the ids of the records it rests on, and an
`incomplete` field for records that hold only part of the answer (cited()).
Only the ids admitted this turn can be cited: any other, an earlier turn's,
a replaced process's or one made up, is dropped before anything is looked
up, so a citation never names a record outside the scope this turn read.
Only the reply's first JSON object is read, and a reply that looks like one
but does not parse is never shown: its raw text could hold what a refused
citation named, so a fixed sentence is said in its place.
The final line carries `claims`, `sources`, `incomplete` and `after`, the
fixed sentences said after the claims; `say` is the claims and `after`, for
the ear. Each source has its path, title, `date` (when it happened, which
"last time" and "how long ago" are told from) and `imported` (when it was
filed: its `created`, or empty, never guessed from the file's own date).
The app opens a thread's note as its row opens it (`place`), and any other
record in the default app.

**A request sent again is asked about, not done twice.** The record
recognises one that repeats an action it holds (operations.py): past a double
click's window, the action comes back as a question, which goes into
`<last-results>` like any result. When the user says yes, the session sends
the same action again with `"again": true`, and this file adds the `confirm`
that names the action asked about. Only a question from the turn before can
be answered that way; anything else asks again. One line per request
goes in ask.log in the jobs folder, and each action page_action.py runs in
page-actions.log, as from the page. The line holds the time, the op, the
kind of reply, the milliseconds and the tokens, and no request or answer
text: an answer carries what the records say. GARRICK_ASK_LOG_TEXT=1 adds
the first 200 characters of the request, the reply and what was done.

Standard library only, Python 3.9 or later.
"""

from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import hashlib
import importlib.util
import json
import math
import os
import re
import secrets
import select
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
from pathlib import Path
from typing import Dict, List, Optional, Tuple

sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parent
BRIEF = HERE / "ask-command-brief.md"      # the command session's: Codex's
ANSWER_BRIEF = HERE / "ask-answer-brief.md"
AGENT_BRIEF = HERE / "ask-brief.md"        # the one session's (#358): it reads with Garrick's tools, and proposes
TOOLS_SCRIPT = HERE / "ask_tools.py"
TOOLS_SERVER = "garrick"                    # the MCP server's name, which makes a tool's name mcp__garrick__<tool>
JOB = "ask"
SETTING = "ask"      # System/garrick-settings.json: `false` is Settings › Menu bar › Answer in the Ask box, off
DEFAULT_TIER = "haiku"
DEFAULT_ANSWER_TIER = "sonnet"
LOG_TEXT = "GARRICK_ASK_LOG_TEXT"   # =1: ask.log keeps the request's and the reply's text too
CLEAR_AFTER = 3 * 3600      # seconds: a session older than this is replaced, a server idle this long exits
RENEW_AT = 0.6              # of the tier's input (agent.INPUT_SIZE): a session measured this full is renewed
INPUT_FALLBACK = 200_000    # tokens: a tier's input when agent.py names none, an older one beside this file say
SEND_TIMEOUT = 10           # seconds: the server waits this long for a client to take its answer
SERVE_WAIT = 5              # seconds: a second server waits this long for the first to go, then leaves it be
HISTORY = 6                 # exchanges a harness with no warm session is given again
MOST_HEARD = 12             # names a request's <names> block holds
MARKER = "GARRICK_BACKGROUND"   # notifications.BACKGROUND: every process this server starts carries it
LEASE = 10 * 60             # seconds: the server stays up this long after the app's last `keep`
TICK = 15                   # seconds: how often a held lease looks for a dead session, the accept timeout then
IDLE_TICK = 60              # seconds: the accept timeout with no lease
MAX_REQUEST = 2000
MAX_LAST_ANSWER = 4000          # characters of the last answer a request to act is given (#578)
MOST_SOURCES = 8                # the sources listed under it
GONE = ("done",)
STOP = b'{"stop": true}\n'    # said on a request's own connection: stop that request
KINDS = ("command", "clarify", "answer")    # what a final line's `kind` says it is
STOPPED = "Stopped. Nothing was done, and the next request starts a new conversation."
# Stop in a request that had already started afresh at a wall: said so, as
# the reply's "reset" is, for the app's divider (#294).
STOPPED_AFRESH = "Stopped. Nothing was done. The assistant had started afresh at a wall, and the next request starts a new conversation."
# Said when the answer to a question back crossed a wall: nothing of it was sent, and
# the question waits in the box, the reply's `refill`, for the user to send (#294).
REFILLED = "Started afresh at a wall. Your question is back in the box: check it, then send it."
# The same, when what the answer chose is in another zone than the sessions answered in (#317).
REFILLED_ZONE = "Started afresh in another zone. Your question is back in the box: check it, then send it."
APPS = ("claude", "codex", "cmux", "finder")
AGENTS = ("claude", "codex")      # what a cmux tab can start: cmuxlib's AGENTS (#307)
VERBS = ("open", "park", "wake", "todo-add", "note-add", "new-project", "new-thread")
# The app starts with a bare PATH; an assistant's command line usually lives in one of these.
EXTRA_PATH = ("~/.local/bin", "/opt/homebrew/bin", "/usr/local/bin")

# What a client says when it gives up all the same: the action may yet
# finish, so nothing here invites another one.
GAVE_UP = ("The ask server did not answer in %s. The change may still be on its way: an action that commits waits "
           "for the zone's wall check. Look at the Todo list, or the thread, before you ask again. If it went "
           "through, asking again says so, and asks before doing it a second time.")
NEED_CLAUDE = ("Answers from your records need Claude. With Codex the box does commands: open, park, wake, "
               "make a project or a thread, and add a line to a Todo list.")
# The first thread of a project the request gave none for (#345): a name for the work to start in, and Undo
# takes the whole project away again.
MOST_PARTIES = 8                # buttons under "which party?"; past that the question lists none and the user says it
NOTHING_FOUND = "Nothing in the records answers that."
NOTHING_OPEN = "Nothing is open there."           # an actions list with nothing in it (#316)
INCOMPLETE = "The records hold only part of the answer."     # said for the answer's `incomplete` field
# Said in place of an answer that looks like the claims format but is not one object that parses:
# its raw text may hold an id, a path or a title the citations would have refused.
UNREADABLE = "The answer came back in a form Garrick could not read, so none of it is shown."
MOST_CLAIMS = 3                 # claims an answer says, as ask-answer-brief.md asks


class Bad(Exception):
    pass


class Needs(Bad):
    """A request that needs one more answer before anything is written (#345): the question, and one choice
    per candidate. It is never a refusal; the box asks and nothing is made until it is answered."""

    def __init__(self, question: str, choices: List[dict], keep: bool = True):
        super().__init__(question)
        # `keep`: the request waits for the answer, which is read together with it. A choice that carries the whole
        # request again (which of two projects) keeps nothing, or the first request would name both once more.
        self.question, self.choices, self.keep = question, choices, keep


class Outside:
    """What a request named outside the new work's own name (#345): the party tags, the entries (places), the zone
    it settles (None when it does not), and the request's text, for a spoken form to be found in."""

    def __init__(self, entries, zone, text):
        self.entries, self.zone, self.text = list(entries), zone, text
        self.parties = set().union(*(e.parties for e in self.entries)) if self.entries else set()
        self.zones = {e.zone for e in self.entries if e.zone}


class Stopped(Bad):
    """The request was stopped on its connection, and the session with it."""


class Capped(Bad):
    """Ask's own cap was reached, and nothing was asked: the message is the
    box's, said as it is, with no "That did not work"."""


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_AGENT = None
_PA = None


def agent_path() -> Optional[Path]:
    """agent.py: the scheduled jobs extra's where it is installed (System/jobs/ in a
    workspace, extras/jobs/ in Garrick's source), so there is one ledger of calls, else
    the copy the install and the update put beside this file (#1042). None for neither."""
    for folder in (HERE.parent / "jobs", HERE):
        if (folder / "agent.py").is_file():
            return folder / "agent.py"
    return None


def agent():
    """agent.py, as agent_path() finds it."""
    global _AGENT
    if _AGENT is None:
        path = agent_path()
        if path is None:
            raise Bad("ask needs agent.py, which is missing from %s" % HERE)
        _AGENT = _load("garrick_agent", path)
    return _AGENT


# The sentences of where Ask cannot run; the app's askCannot() says the same ones.
NO_FILES = "Ask is off: some of its files are missing from this workspace. Ask your assistant to update Garrick."
NO_LIST = ("Ask is off: the list of what it must never do, a file of Garrick's, is missing or was changed. "
           "Ask your assistant to put it back.")
NO_ASSISTANT = "Ask is off: %s was not found on this Mac. Install it, and Ask comes on within two minutes."


def cannot() -> Optional[str]:
    """Why Ask cannot run here, in one sentence, or None. Nothing is called where it says why."""
    if agent_path() is None:
        return NO_FILES
    a = agent()
    if a.profile_problem(a.PROFILE):
        return NO_LIST
    h = a.harness()
    if h == "claude":
        given = os.environ.get("GARRICK_CLAUDE")
        found = handoff().find_claude() or (None if given else shutil.which("claude"))
    else:
        found = shutil.which(h)
    return None if found else NO_ASSISTANT % ("Codex" if h == "codex" else "Claude Code")


_HANDOFF = None


def handoff():
    """handoff.py, beside this file: find_claude(), the real CLI and never a wrapper."""
    global _HANDOFF
    if _HANDOFF is None:
        _HANDOFF = _load("garrick_ask_handoff", HERE / "handoff.py")
    return _HANDOFF


def claude_binary() -> str:
    """The `claude` the session runs: handoff.find_claude()'s, which takes
    GARRICK_CLAUDE first and passes over a shell wrapper; GARRICK_CLAUDE as
    given when it names nothing there, so it still wins; else `claude`."""
    found = handoff().find_claude()
    if found is not None:
        return str(found)
    return os.environ.get("GARRICK_CLAUDE") or "claude"


def page_action():
    global _PA
    if _PA is None:
        _PA = _load("garrick_page_action", HERE / "page_action.py")
    return _PA


_SCOPE = None


def scope_lib():
    """ask_scope.py, beside this file: the names in a request, the scope of an answer and the records inside it."""
    global _SCOPE
    if _SCOPE is None:
        _SCOPE = _load("garrick_ask_scope", HERE / "ask_scope.py")
    return _SCOPE


_TOOLS = None


def tools_lib():
    """ask_tools.py, beside this file: the read server the one session is given, and the state it keeps."""
    global _TOOLS
    if _TOOLS is None:
        _TOOLS = _load("garrick_ask_tools", TOOLS_SCRIPT)
    return _TOOLS


# Seconds a turn may take, and a client waits for the server's answer: both
# from operations.py's clock, through page_action.py, which derives the wait
# from the slowest request the server can be given, two turns and an action
# that commits, and the record's lookback from that wait (#137). A shorter
# wait said the server had not answered while the commit was still running,
# and the retry it prompted did the action a second time (#92).
TURN_TIMEOUT = page_action().clock("TURN_TIMEOUT")
ASK_WAIT = page_action().clock("ASK_WAIT")


_ENGINE = None


def engine_lib():
    """engine.py, beside this file: one engine for Ask and the Telegram channel (#571)."""
    global _ENGINE
    if _ENGINE is None:
        sys.path.insert(0, str(HERE))
        _ENGINE = _load("garrick_ask_engine", HERE / "engine.py")
        _ENGINE.ASK_COPY = True
    return _ENGINE


HELD_REQUEST = re.compile(r"(run|cancel) held ([0-9a-f]{8})\Z")
ENGINE_FRESH = 2 * 3600     # seconds: an engine exchange older than this starts a new session


_PREFS = None


def prefs():
    """prefs.py, beside this file: the one way to the choices the page keeps."""
    global _PREFS
    if _PREFS is None:
        _PREFS = _load("garrick_prefs", HERE / "prefs.py")
    return _PREFS


def flag_on(ws: Path) -> bool:
    """Whether the Ask box answers: yes, unless the workspace's settings say `"ask": false`
    (Settings › Menu bar). A missing or unreadable file, and any other value, leave it on. The
    flags file is not read: a leftover `"ask"` line there does nothing."""
    try:
        data = json.loads((ws / "System" / "garrick-settings.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return True
    return not (isinstance(data, dict) and data.get(SETTING) is False)


def agent_on(ws: Path) -> bool:
    """Whether Ask is the one session with Garrick's read tools (#358, #476): with Claude as the harness.
    Codex is the fixed pipeline."""
    return agent().harness() == "claude"


def desk_ready(ws: Path) -> bool:
    """Whether cmux opens through the cmux extra's desk, as status.py's page
    decides it: the extra beside the page, cmux installed."""
    pa = page_action()
    try:
        pa.cmux_desk()
    except pa.Refused:
        return False
    return True


def launcher_on(ws: Path, app: str) -> bool:
    """Whether Settings › Opening work has this app switched on, read as
    status.py's shared_launchers() reads the choices the workspace keeps
    (prefs.FILE): {name: true or false}, a name left out being on, or a list
    of the names on, with 0.79.0's two rows for Claude or Codex read as one
    (#682). Nothing saved, or nothing that reads: every app is on."""
    on = prefs().read(ws).get("launchers")
    merge = getattr(prefs(), "launchers_merged", None)
    if merge:
        on = merge(on)[0]
    if isinstance(on, dict):
        return on.get(app, True) is True
    if isinstance(on, list):
        return app in on
    return True


def tier(name: str = "GARRICK_ASK_TIER", default: str = DEFAULT_TIER) -> str:
    chosen = os.environ.get(name, default).strip().lower() or default
    if chosen not in agent().TIERS:
        raise Bad("%s is %r; use %s" % (name, chosen, ", ".join(agent().TIERS)))
    return chosen


def answer_tier() -> str:
    """The answers' tier: a second session, since one `claude -p` runs one model."""
    return tier("GARRICK_ASK_ANSWER_TIER", DEFAULT_ANSWER_TIER)


# ---------------------------------------------------------------- the workspace list


def status_of(note: Path) -> str:
    head = note.read_text(encoding="utf-8", errors="replace")[:3000]
    m = re.match(r"---\n(.*?)\n---", head, re.S)
    s = re.search(r"(?m)^status:\s*(\S+)", m.group(1)) if m else None
    return inert(s.group(1).strip("\"'").lower()) if s else "active"     # it goes into <workspace>


def scan(ws: Path) -> Dict[str, Dict[str, dict]]:
    """{zone: {project: {"status": s, "threads": {thread: status}}}} for every
    live project in every zone: a folder with a hub note of its own name, and
    its thread notes. Frontmatter only; nothing from a note's body."""
    out = {}
    zones = ws / "Zones"
    for zone in sorted((z for z in zones.iterdir() if z.is_dir()), key=lambda p: p.name.casefold()) if zones.is_dir() else []:
        if zone.name.startswith((".", "_")):
            continue
        projects = {}
        for folder in sorted((p for p in zone.iterdir() if p.is_dir()), key=lambda p: p.name.casefold()):
            hub = folder / (folder.name + ".md")
            if folder.name.startswith((".", "_")) or folder.name == "archive" or not hub.is_file():
                continue
            s = status_of(hub)
            if s in GONE:
                continue
            threads = {}
            for t in sorted((folder / "Threads").glob("*/"), key=lambda p: p.name.casefold()):
                note = t / (t.name + ".md")
                if note.is_file() and status_of(note) not in GONE:
                    threads[t.name] = status_of(note)
            projects[folder.name] = {"status": s, "threads": threads}
            if re.search(r"(?m)^layout:[ \t]*[\"']?thread-first\b", hub.read_text(encoding="utf-8", errors="replace")[:3000]):
                projects[folder.name]["heading"] = True      # no resume point of its own: its threads are the work
        out[zone.name] = projects
    return out


def render(names: Dict[str, Dict[str, dict]]) -> str:
    lines = []
    for zone, projects in names.items():
        lines.append("%s:" % zone)
        for p, r in projects.items():
            ts = "; ".join(t + ("" if s == "active" else " (%s)" % s) for t, s in r["threads"].items())
            lines.append("- %s [%s]%s%s" % (p, r["status"], " separate jobs" if r.get("heading") else "", " threads: " + ts if ts else ""))
    return "\n".join(lines)


def spoken(names: Dict[str, Dict[str, dict]], zone: str, project: str, thread: Optional[str]) -> str:
    """The shortest name that is unique, as the threads skill says it: the
    thread alone, then project and thread, then the zone as well."""
    if thread is None:
        same = sum(project in ps for ps in names.values())
        return project if same == 1 else "%s, %s" % (zone, project)
    taken = [(z, p) for z, ps in names.items() for p, r in ps.items() if thread in r["threads"] or p == thread]
    if len(taken) == 1:
        return thread
    if sum(p == project for _, p in taken) == 1:
        return "%s, %s" % (project, thread)
    return "%s, %s, %s" % (zone, project, thread)


# ---------------------------------------------------------------- the answer, checked


def parse(text: str) -> Tuple[str, list]:
    """The JSON object in the answer, fence or no fence: (say, actions)."""
    m = re.search(r"\{.*\}", text or "", re.S)
    if not m:
        raise Bad("the answer held no JSON")
    try:
        obj = json.loads(m.group(0))
    except ValueError as e:
        raise Bad("the answer's JSON did not parse: %s" % e)
    if not isinstance(obj, dict):
        raise Bad("the answer was not one JSON object")
    say = obj.get("say") if isinstance(obj.get("say"), str) else ""
    do = obj.get("do") if isinstance(obj.get("do"), list) else []
    return say.strip(), do


def wanted(text: str) -> Optional[dict]:
    """The `find` the answer proposes, when it is a question for the records,
    or None. Whatever it holds is checked by ask_scope.scope() before anything is read."""
    m = re.search(r"\{.*\}", text or "", re.S)
    try:
        obj = json.loads(m.group(0)) if m else None
    except ValueError:
        return None
    return obj["find"] if isinstance(obj, dict) and "find" in obj else None


def first_object(text: str) -> Optional[dict]:
    """The first complete JSON object in a reply, fence or no fence, and
    nothing after it: None when the reply holds none that parses."""
    start = (text or "").find("{")
    if start < 0:
        return None
    try:
        obj, _ = json.JSONDecoder().raw_decode(text, start)
    except ValueError:
        return None
    return obj if isinstance(obj, dict) else None


def asks_back(text: str, said_: str, do: list) -> bool:
    """Whether a reply is a question for the user, which a renewal waits on:
    it says so (`"asks": true`, as both briefs ask), or, failing that, it
    does nothing and what it says ends in a question mark."""
    obj = first_object(text)
    if obj is not None and obj.get("asks") is True:
        return True
    return not do and said_.rstrip().endswith("?")


# What makes a reply that did not parse look like the answer's JSON: an
# object's opening brace before a key, or one of the format's keys in quotes.
# "The insurance claims rose" or "at {draft} stage" are plain words.
LOOKS_JSON = re.compile(r"""\{\s*["']|["'](?:claims|cite|say|incomplete|asks)["']""")


# A sentence that says something did not happen, or is not in the records:
# "there was no meeting with Acme after 3 March", "Acme has not been in touch
# since April", "Dana never followed up", "that was the last time you spoke",
# "the records end on 20 April". Said from part of the matches, it is a fact
# about the records given, not the records (#315). What someone would not do,
# wanted, asked or refused ("Theo would not sign until after the board") is
# not one. No list of words is ever complete, so an answer from part of the
# matches always says that it holds only part of the answer as well.
_EVENTS = (r"(?:meetings?|records?|mentions?|calls?|conversations?|interactions?|contacts?|entries|entry|pages?|"
           r"notes?|updates?|news|discussions?|mails?|emails?|messages?|sessions?|visits?)")
_NO_EVENT = re.compile(r"\b(?:no|not\s+any|none\s+of\s+the)\s+(?:other\s+|further\s+|later\s+|newer\s+|more\s+recent\s+|"
                       r"new\s+|subsequent\s+|recorded\s+)?" + _EVENTS + r"\b", re.I)
_NEGATION = re.compile(r"\b(?:not|never|no|nobody|nothing|none|neither|nor)\b|n't\b", re.I)
_LATER = re.compile(r"\b(?:since|after|afterwards?|again|later|newer|any\s*more|follow(?:ed|s)?\s+up|c[ao]me\s+back|"
                    r"in\s+touch|in\s+contact|heard\s+from|hear\s+from)\b", re.I)
_FINAL = re.compile(r"\bthe\s+(?:last|final)\s+time\b|\b(?:records?|pages?|notes?)\s+(?:end|ends|stop|stops)\b", re.I)
_LAST = re.compile(r"\b(?:last|latest|final|most\s+recent)\b", re.I)
_WILL = re.compile(r"\b(?:would|wouldn't|will|won't|want|wants|wanted|ask|asks|asked|refuse|refuses|refused|agree|agrees|"
                   r"agreed|said\s+no|says\s+no|plan|plans|planned|intend|intends|intended|prefer|prefers|preferred|wish|"
                   r"wishes|wished|until)\b", re.I)
_CLAUSE = re.compile(r"[.;!?]+|,\s*(?:and|but|then|so)\b|\s+(?:and|but)\s+then\b", re.I)


def absent(text: str) -> bool:
    """Whether a claim says that something did not happen, or that nothing
    more is recorded, which a part of the matches cannot show (#315): a "no"
    before an event ("no later meeting"), the last time or the records'
    end, or, in one clause, a negation or "last" beside a word of time going
    on ("since", "again", "followed up", "in touch"), unless that clause is
    about what someone would, wanted, asked or refused to do."""
    for clause in _CLAUSE.split(text or ""):
        if _NO_EVENT.search(clause) or _FINAL.search(clause):
            return True
        if (_NEGATION.search(clause) or _LAST.search(clause)) and _LATER.search(clause) and not _WILL.search(clause):
            return True
    return False


def cited(text: str, allowed: Dict[str, dict], partial: bool = False) -> Tuple[List[dict], str, bool]:
    """An answer's claims, each with the ids of the records it rests on, what
    an answer with no claims says, and whether the records hold only part of
    the answer: (claims, say, incomplete). Only the reply's first JSON object
    is read. An id not in `allowed`, the records retrieved this turn, is
    dropped and never looked up; a claim keeps its words with no id left. A
    reply that is not such an object is said as it stands when it is plain
    words, and never when it looks like one: its raw text could hold what
    a refused citation named, so UNREADABLE is said in its place.

    `partial` is a turn given fewer records than matched (#315): a record
    it was not given may exist, so a claim that something did not happen,
    or that nothing more is recorded (absent()), is dropped, and the answer
    is incomplete whatever it said. Plain words said as they stand are held
    to the same."""
    obj = first_object(text)
    if obj is None:
        plain = (text or "").strip()
        if partial and absent(plain):
            return [], "", True
        return [], (UNREADABLE if LOOKS_JSON.search(plain) else plain), False
    claims, dropped = [], False
    for c in obj.get("claims") if isinstance(obj.get("claims"), list) else []:
        if not isinstance(c, dict) or not isinstance(c.get("text"), str) or not c["text"].strip():
            continue
        words = " ".join(c["text"].split())
        if partial and absent(words):
            dropped = True
            continue
        cite = c.get("cite") if isinstance(c.get("cite"), list) else []
        ids = [i for i in dict.fromkeys(x for x in cite if isinstance(x, str)) if i in allowed]
        claims.append({"text": words, "ids": ids})
    claims = claims[:MOST_CLAIMS]               # the brief's three at most; the rest are neither said nor cited
    say = obj.get("say") if isinstance(obj.get("say"), str) and not claims else ""
    say = (say or "").strip()
    if partial and absent(say):
        say, dropped = "", True
    return claims, say, obj.get("incomplete") is True or dropped


def share_marks(claims: List[dict]) -> List[dict]:
    """When consecutive claims rest on the same one record, only the last of them shows its marker: the others carry
    `mark: false`, which the window reads. The words and the ids of every claim stay as they were said (#579)."""
    for i, c in enumerate(claims[:-1]):
        if len(c.get("ids") or []) == 1 and c["ids"] == claims[i + 1].get("ids"):
            c["mark"] = False
    return claims


def work_name(value, what: str) -> str:
    """A name the request gives a new project or thread, as page_action.field() reads one: text on one line, not
    an option. Whether it is a name that will do is scaffold.py's to say, in check-name, before anything is written."""
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > 80 or "\n" in value \
            or value.strip().startswith("-"):
        raise Bad("no %s given" % what if value is None else "not a %s: %r" % (what, value))
    return value.strip()


def party_names(rows: Dict[str, dict], tags: List[str]) -> List[str]:
    """The parties as a question names them: by name, with the tag after it where two rows of the zone share one."""
    said = {t: (rows[t].get("party") or t) for t in tags}
    return [said[t] if sum(v == said[t] for v in said.values()) == 1 else "%s (%s)" % (said[t], t) for t in tags]


def named_parts(named) -> Tuple[set, Optional[list]]:
    """What a request named, outside the new work's own name: the party tags, and the entries (places) when
    ask_scope's Mentions came, else None. A plain set of tags is a request that named no place."""
    if named is None:
        return set(), None
    if hasattr(named, "parties") and hasattr(named, "entries"):
        return set(named.parties), list(named.entries)
    return set(named), None


def project_party(a: dict, zone: str, ws: Path, named) -> str:
    """The party tag of a new project (#345), or Needs, or Bad. It is only ever a tag System/context.md holds, of this
    zone, that the request itself named (a party, its tag or alias, a person, a project): never the session's own
    pick, and never one that was made up. None, or several, named: the box asks, one choice per candidate, and
    nothing is written. A party that is not there yet is refused with one line: adding one decides which side of a
    wall material lands on, so it is done in a session."""
    rows = scope_lib().lib(ws).load_context(ws).get("parties", {})
    here = sorted((t for t, r in rows.items() if r.get("zone") == zone), key=str.casefold)
    if not here:
        raise Bad("No party is set up in %s yet. Add one in a session first: a party decides which side of a wall "
                  "material lands on." % zone)
    said, _ = named_parts(named)
    heard = sorted((t for t in said if t in here), key=str.casefold)
    elsewhere = sorted((t for t in said if t in rows and t not in here), key=str.casefold)
    if elsewhere and not heard:             # it named a party, and that one is of another zone: said so, not a list of this zone's
        raise Bad("%s is a party of %s, not of %s" % (rows[elsewhere[0]].get("party") or elsewhere[0],
                                                      rows[elsewhere[0]].get("zone") or "no zone", zone))
    given = a.get("party")
    tag = None
    if isinstance(given, str) and given.strip():
        wanted = given.strip().strip("`").casefold()
        tag = wanted if wanted in rows else next(
            (t for t in here if str(rows[t].get("party") or "").casefold() == wanted), None)
        if tag is None:
            raise Bad("%s is not a party in System/context.md. Add it in a session first: a party decides which side "
                      "of a wall material lands on." % given.strip()[:60])
        if rows[tag].get("zone") != zone:
            raise Bad("%s is a party of %s, not of %s" % (rows[tag].get("party") or tag, rows[tag].get("zone") or "no zone",
                                                          zone))
    if tag is not None and heard == [tag]:
        return tag
    if tag is None and len(heard) == 1:
        return heard[0]
    candidates = heard or here              # the parties it named, however many; none named: every party of the zone
    labels = party_names(rows, candidates)
    name = work_name(a.get("name"), "name")
    question = "Which party is %s for: %s?" % (name, ", ".join(labels[:-1]) + " or " + labels[-1] if len(labels) > 1 else labels[0])
    if len(candidates) > MOST_PARTIES:
        question = "Which party is %s for in %s? Say its name." % (name, zone)
        raise Needs(question, [])
    raise Needs(question, [{"label": label, "request": label} for label in labels])


def spoken_in(a: dict, named) -> Optional[str]:
    """A spoken form the session proposes, kept only when the request holds those words (word for word, any case):
    the form is the user's to choose, so one the session made up is dropped, and the box asks (#345)."""
    given, text = a.get("spoken"), getattr(named, "text", "")
    if isinstance(given, str) and given.strip() and text and \
            re.search(r"(?<!\w)%s(?!\w)" % re.escape(given.strip()), text, re.I):
        return given.strip()
    return None


def new_work(a: dict, zone: str, names: Dict[str, Dict[str, dict]], ws: Path, named) -> Tuple[str, dict]:
    """new-project and new-thread (#345), as page_action.py takes them. The zone is the request's; a thread's
    project is one it named in that zone, and only one; a project's party is project_party()'s. Names are
    work_name()'s, and scaffold.py's check-name runs before the request does."""
    name = work_name(a.get("name"), "name")
    spoken = spoken_in(a, named)
    extra = {"spoken": spoken} if spoken else {}
    if a["verb"] == "new-thread":
        project = a.get("project")
        if not isinstance(project, str) or project not in names[zone]:
            raise Bad("no project %r in %s" % (project, zone) if project is not None else "new-thread names a project")
        _, places = named_parts(named)
        asked = list(dict.fromkeys((e.zone, e.project) for e in places or () if e.kind == "project"))
        if len(asked) > 1:                          # two projects named: whichever the session picked is not the request's
            labels = [p for _, p in asked]
            raise Needs("Which project is the thread %s for: %s?" % (name, ", ".join(labels[:-1]) + " or " + labels[-1]),
                        [{"label": p, "request": "new thread %s in %s" % (name, p)} for p in labels], keep=False)
        if (zone, project) not in asked:
            # The session's pick is not the request's: the project (and so its zone and its party) must be one the
            # request itself named, outside the new thread's own name; else it asks, and nothing is written.
            raise Needs("Which project is the thread %s for? Name it, as in \"new thread %s in %s\"." % (name, name, project), [])
        return "act", dict({"verb": "new-thread", "zone": zone, "project": project, "name": name}, **extra)
    settled = getattr(named, "zone", zone) if hasattr(named, "text") else zone
    if settled is None:
        raise Needs("Which zone is the project %s for? Say it, as in \"new project %s in %s\"." % (name, name, zone), [])
    if settled != zone:
        raise Bad("The request is for %s, not %s: say which zone the project %s is for" % (settled, zone, name))
    # One job, with no thread, unless the request says so: separate jobs only when the request holds the words.
    item = {"verb": "new-project", "zone": zone, "name": name, "party": project_party(a, zone, ws, named)}
    if a.get("thread") is not None:
        item["thread"] = work_name(a["thread"], "thread")
    if a.get("heading") is True and re.search(r"\bseparate jobs\b", getattr(named, "text", "") or "", re.I):
        item["heading"] = True
    return "act", dict(item, **extra)


def proposal(a, names: Dict[str, Dict[str, dict]], ws: Path, named=None) -> Tuple[str, dict]:
    """One proposed action, checked against the workspace list: ("act", a
    page_action request) or ("launch", what the app opens). Raises Bad, or
    Needs where the request must be answered first. `named` is what the
    request named outside the new work's own name (ask_scope's Mentions, or a
    set of party tags): a new project's party, and a new thread's project, must
    be among it."""
    if not isinstance(a, dict):
        raise Bad("an action that is not an object")
    verb = a.get("verb")
    if verb not in VERBS:
        raise Bad("not something the box does: %r" % (verb,))
    zone, project, thread = a.get("zone"), a.get("project"), a.get("thread")
    if not isinstance(zone, str) or zone not in names:
        raise Bad(scope_lib().no_zone(zone, names))
    if verb in ("new-project", "new-thread"):
        return new_work(a, zone, names, ws, named)
    if project is not None and (not isinstance(project, str) or project not in names[zone]):
        raise Bad("no project %r in %s" % (project, zone))
    if thread is not None and (project is None or not isinstance(thread, str) or thread not in names[zone][project]["threads"]):
        raise Bad("no thread %r in %s" % (thread, project or zone))
    if verb == "todo-add":
        text = a.get("text")
        if not isinstance(text, str) or not text.strip():
            raise Bad("a Todo line with no text")
        date = a.get("date") or "-"
        if date != "-" and (not isinstance(date, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date)):
            raise Bad("not a date: %r" % (date,))
        target = "-" if project is None else project if thread is None else "%s/%s" % (project, thread)
        return "act", {"verb": "todo-add", "zone": zone, "text": text.strip(), "target": target, "date": date}
    if verb == "note-add":
        text, title = a.get("text"), a.get("title")
        if not isinstance(text, str) or not text.strip():
            raise Bad("a note with no text")
        if title is not None and (not isinstance(title, str) or len(title) > 200):
            raise Bad("not a title for a note")
        if project is None:             # a note is about one place: asked, never guessed
            raise Needs("Where does the note about %s go? Name the project or the thread." % (" ".join(text.split()[:6])), [])
        if thread is None and names[zone][project]["threads"]:
            many = list(names[zone][project]["threads"])
            raise Needs("Which thread of %s is the note about: %s?" % (project, ", ".join(many[:-1]) + " or " + many[-1] if len(many) > 1 else many[0]), [])
        item = {"verb": "note-add", "zone": zone, "project": project, "text": text.strip()}
        if thread is not None:
            item["thread"] = thread
        if title and title.strip():
            item["title"] = " ".join(title.split())
        return "act", item
    if project is None:
        raise Bad("%s names a project" % verb)
    if verb in ("park", "wake"):
        if thread is None:          # the whole project: its hub, which holds every thread in it
            return "act", {"verb": verb, "zone": zone, "project": project}
        return "act", {"verb": verb, "zone": zone, "file": "%s/Threads/%s/%s.md" % (project, thread, thread)}
    app = a.get("app") or ""
    if app and app not in APPS:
        raise Bad("no app %r" % (app,))
    if app and not launcher_on(ws, app):
        raise Bad("%s is switched off in Settings" % app_said(app))
    # The assistant a cmux tab starts, for this open only (#307): the desk's
    # own setting, desk-agent, is left as it is.
    agent = a.get("agent") or ""
    if agent and agent not in AGENTS:
        raise Bad("a cmux tab starts Claude or Codex, not %r" % (agent,))
    if agent and app != "cmux":
        raise Bad("only cmux is told which assistant to start; %s is not" % (app_said(app) if app else "the default"))
    if agent and not launcher_on(ws, agent):
        raise Bad("%s is switched off in Settings" % app_said(agent))
    if thread is None and names[zone][project].get("heading") and names[zone][project]["threads"]:
        # Separate jobs are no one job: the project's name alone does not say which one is meant, so it asks, naming them.
        many = list(names[zone][project]["threads"])
        raise Needs("Which thread of %s: %s?" % (project, ", ".join(many[:-1]) + " or " + many[-1] if len(many) > 1 else many[0]),
                    [{"label": t, "request": "open %s" % spoken(names, zone, project, t)} for t in many[:5]], keep=False)
    folder = ws / "Zones" / zone / project
    if thread is not None:
        folder = folder / "Threads" / thread
    name = spoken(names, zone, project, thread)
    # The note, so that an open with no app does what clicking the row does,
    # whatever Settings picks for it: the thread's note, or the project's hub (#307).
    item = {"app": app, "folder": str(folder), "phrase": "open " + name, "name": name,
            "note": str(folder / (folder.name + ".md"))}
    if thread is not None:      # what the row's Open in Claude continues (#180)
        item["oc"] = [zone, "%s/Threads/%s/%s.md" % (project, thread, thread)]
    if agent:
        item["agent"] = agent
    return "launch", item


def app_said(app: str) -> str:
    """An app's name as a line says it: cmux as it writes itself, the others capitalised."""
    return app if app == "cmux" else app.capitalize()


def opening(item: dict) -> str:
    """What was done, for an open: "Opening Pricing in cmux with Codex"."""
    said = "Opening " + item["name"]
    if item.get("app"):
        said += " in " + app_said(item["app"])
    if item.get("agent"):
        said += " with " + app_said(item["agent"])
    return said


# ---------------------------------------------------------------- the session


def measured(usage) -> int:
    """The context a turn's `result` event measures: everything the model
    was given, the input read from the cache and written to it included."""
    usage = usage if isinstance(usage, dict) else {}
    return sum(usage.get(k) for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")
               if isinstance(usage.get(k), int))


def cost_of(event: dict) -> Optional[float]:
    v = event.get("total_cost_usd")
    return float(v) if isinstance(v, (int, float)) else None


def bill(entries) -> None:
    """One ledger line for one request, however many turns it took: a find
    and its answer are one call against the caps (#261). Each entry is a
    turn's (start, tier, outcome, seconds, exit code), as ClaudeSession.last
    holds it; the line takes the last turn's tier."""
    entries = [e for e in entries if e]
    if not entries:
        return
    a = agent()
    costs = [e[2]["cost_usd"] for e in entries if isinstance(e[2].get("cost_usd"), (int, float))]
    turns = [e[2]["turns"] for e in entries if isinstance(e[2].get("turns"), int)]
    outcome = {"turns": sum(turns) if turns else None, "cost_usd": sum(costs) if costs else None,
               "denied": sorted({d for e in entries for d in e[2].get("denied") or []}),
               "subtype": entries[-1][2].get("subtype")}
    a.append_ledger(a.ledger_path(), a.ledger_entry(entries[0][0], JOB, entries[-1][1], outcome,
                                                    sum(e[3] for e in entries), max(e[4] for e in entries)))


def capped(reached: dict, now: Optional[float] = None) -> str:
    """What the box says at Ask's cap: which limit, and the minute it can
    answer again, rounded up so a request at that minute goes through. A
    time tomorrow says so. No variable is named: the app has no place to set
    one, and the docs say which they are."""
    now = time.time() if now is None else now
    if reached.get("clears") is None:           # a cap set below zero: it clears only when it is changed
        what = {"calls_hour": "requests an hour", "calls_day": "requests a day"}.get(reached["cap"], "spending a day")
        return "Ask's limit on %s is set below zero, so it answers nothing until that limit is changed." % what
    at = math.ceil(reached["clears"] / 60) * 60
    when = time.strftime("%H:%M", time.localtime(at))
    if time.localtime(at)[:3] != time.localtime(now)[:3]:
        when = "tomorrow at " + when
    else:
        when = "at " + when
    n = reached["limit"]
    if reached["cap"] == "cost_day":
        limit = "spending limit of $%g a day" % n
    else:
        limit = "limit of %g request%s %s" % (n, "" if n == 1 else "s", "an hour" if reached["cap"] == "calls_hour" else "a day")
    return "Ask has reached its %s. It can answer again %s." % (limit, when)


def check_caps(tier_: str) -> None:
    """Refuse the request, with one refused line in the ledger and nothing
    asked, when Ask's own caps are reached. The scheduled jobs' calls in the
    ledger do not count, and Ask's do not count against them (#282)."""
    a = agent()
    ledger, now = a.ledger_path(), time.time()
    reached = a.cap_reached(a.read_ledger(ledger, now), now, a.caps(a.ASK), a.ASK)
    if reached:
        a.append_ledger(ledger, a.ledger_entry(now, JOB, tier_, {}, 0, a.EXIT_CAP, refused=reached["reason"]))
        raise Capped(capped(reached, now))


def sealed_folder(ws: Path) -> Path:
    """An empty folder of a session's own, outside the workspace, for it to
    run in: from there no instruction file, project setting or memory keyed
    to a folder of the workspace is found. The caller removes it."""
    home = Path(tempfile.mkdtemp(prefix="garrick-ask-")).resolve()
    root = Path(ws).resolve()
    if home == root or root in home.parents:
        shutil.rmtree(str(home), ignore_errors=True)
        raise Bad("the temporary folder is inside the workspace, so no session was started")
    return home


class ClaudeSession:
    """One `claude -p` kept open in stream-json mode, every request counted against Ask's caps in agent.py's ledger."""

    remembers = True

    def __init__(self, ws: Path, tier_: str, brief: Path = BRIEF):
        self.ws, self.tier, self.brief = ws, tier_, brief
        # Sealed, the command session and the answer session alike: each
        # holds its brief and what it is sent, and nothing else. No settings
        # but the deny profile, so no CLAUDE.md, rules or context of the
        # user's; no memory; and a folder of its own, empty and outside the
        # workspace, made when it starts and removed when it stops, so nothing
        # is keyed to the workspace either.
        self.home = None
        self.last = None            # the last turn's ledger entry, when its caller writes the line
        self.proc = None
        self.pending = b""          # what was read past the last whole line
        self.started = 0.0
        self.turns = 0
        self.spent = 0.0            # what the session has cost so far, as Claude reports it
        self.context = 0            # the context its last turn measured (measured())
        self.watch = None           # the connection a turn listens to for STOP, while one is asked on it

    def alive(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def stop(self, at_once: bool = False) -> None:
        """Ends the process: its input closed, so it finishes and goes; or, at
        once, mid-turn, which is a Stop, ended and not waited on."""
        if self.proc is not None:
            try:
                if at_once:
                    self.proc.terminate()
                else:
                    self.proc.stdin.close()
                self.proc.wait(timeout=2 if at_once else 5)
            except Exception:
                self.proc.kill()
                self.proc.wait()
            for pipe in (self.proc.stdin, self.proc.stdout):
                try:
                    pipe.close()
                except OSError:
                    pass
        if self.home is not None:
            shutil.rmtree(self.home, ignore_errors=True)
            self.home = None
        self.proc, self.turns, self.spent, self.pending, self.context = None, 0, 0.0, b"", 0

    def command(self) -> List[str]:
        a = agent()
        problem = a.profile_problem(a.PROFILE)
        if problem:
            raise Bad("the deny profile %s %s, so nothing was asked" % (a.PROFILE.name, problem))
        cmd = [claude_binary(), "-p", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose",
               "--model", self.tier, "--tools", "", "--strict-mcp-config", "--no-session-persistence",
               "--permission-mode", "default", "--settings", str(a.PROFILE),
               "--setting-sources", "",
               "--system-prompt", self.brief.read_text(encoding="utf-8")]
        budget = a._number("GARRICK_MAX_CALL_USD", a.DEFAULT_MAX_CALL_USD)
        if budget > 0:
            cmd += ["--max-budget-usd", "%g" % budget]
        return cmd

    def start(self) -> None:
        self.stop()
        cmd = self.command()
        self.home = sealed_folder(self.ws)
        env = dict(os.environ, CLAUDE_CODE_DISABLE_AUTO_MEMORY="1")
        try:
            self.proc = subprocess.Popen(cmd, cwd=str(self.home), env=env, stdin=subprocess.PIPE,
                                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        except OSError:
            self.stop()
            raise Bad("claude is not installed, or not on PATH")
        self.started = time.time()

    def fresh(self) -> bool:
        """Whether the next turn starts a new process, which knows nothing yet."""
        return not self.alive() or time.time() - self.started > CLEAR_AFTER

    def ready(self) -> None:
        if self.fresh():
            self.start()

    def full(self) -> bool:
        """Whether the context its last turn measured has reached RENEW_AT of
        what the tier's model takes, so the next exchange wants a new process."""
        sizes = getattr(agent(), "INPUT_SIZE", None)
        size = sizes.get(self.tier) if isinstance(sizes, dict) else None
        if not isinstance(size, int) or isinstance(size, bool) or size <= 0:
            size = INPUT_FALLBACK
        return self.alive() and self.context >= RENEW_AT * size

    def line(self, deadline: float) -> str:
        """The session's next line of output. Read from the pipe itself, so a
        line already read along with the one before is never waited for.
        Listens to the request's connection too: STOP there ends the session."""
        fd = self.proc.stdout.fileno()
        while b"\n" not in self.pending:
            watch = [self.watch] if self.watch is not None else []
            ready, _, _ = select.select([fd] + watch, [], [], max(0.0, deadline - time.time()))
            if not ready:
                self.stop()
                raise Bad("the session took too long and was stopped; ask again")
            if watch and watch[0] in ready:
                said = stop_said(watch[0])
                if said is None:
                    self.watch = None           # the client left: the turn runs on, as before
                elif said:
                    self.stop(at_once=True)
                    raise Stopped("stopped")
            if fd not in ready:
                continue
            chunk = os.read(fd, 65536)
            if not chunk:
                self.stop()
                raise Bad("the session ended; the next request starts a new one")
            self.pending += chunk
        line, self.pending = self.pending.split(b"\n", 1)
        return line.decode("utf-8", "replace")

    def turn(self, text: str, cap: bool = True, record: bool = True) -> Tuple[str, dict]:
        """One message and its result: (text, usage). Refused, calling nothing,
        past a cap, unless `cap` is off for the second turn of one request.
        With `record` off the turn's ledger entry is left in `last`, for the
        caller to write as part of the request's one line, error or not."""
        self.last = None
        if cap:
            check_caps(self.tier)
        self.ready()
        start = time.time()
        self.proc.stdin.write((json.dumps({"type": "user", "message": {"role": "user", "content": text}}) + "\n").encode("utf-8"))
        self.proc.stdin.flush()
        try:
            while True:
                line = self.line(start + TURN_TIMEOUT)
                try:
                    event = json.loads(line)
                except ValueError:
                    continue
                if isinstance(event, dict) and event.get("type") == "result":
                    break
        except Stopped:
            # A call all the same, against the caps: what it cost so far is not reported.
            self.last = (start, self.tier, {"subtype": "stopped"}, time.time() - start, 1)
            if record:
                bill([self.last])
            raise
        self.turns += 1
        self.context = measured(event.get("usage"))
        # The cost Claude reports runs for the whole session; the ledger wants this request's.
        total = cost_of(event)
        cost = None if total is None else (total - self.spent if total >= self.spent else total)
        if total is not None:
            self.spent = total
        denied = sorted({d.get("tool_name") for d in event.get("permission_denials") or [] if isinstance(d, dict)} - {None})
        code = 1 if event.get("is_error") else 0
        self.last = (start, self.tier, {"turns": event.get("num_turns"), "cost_usd": cost, "denied": denied,
                                        "subtype": event.get("subtype")}, time.time() - start, code)
        if record:
            bill([self.last])
        if code:
            self.stop()             # a spent budget would refuse every turn after it; the next request starts afresh
            raise Bad("the assistant reported an error: %s; the next request starts a new session"
                      % (event.get("subtype") or "unknown"))
        return event.get("result") or "", event.get("usage") or {}


class AgentSession(ClaudeSession):
    """The one session of a conversation (#358): a `claude -p` sealed as the
    others are, given Garrick's read server (ask_tools.py) as its only MCP
    server and only those tools. Every turn goes to it. The server runs as
    the session's child and keeps the conversation's state in a folder of
    the session's own, inside its sealed home: what it has admitted and
    handed out, and the latch a wall sets. This side writes the zone and the
    zones the requests named (`in.json`) and reads the rest after each turn.
    The folder goes with the process, so a reset, a renewal or a new
    process starts a conversation that has nothing in it."""

    def __init__(self, ws: Path, tier_: str, brief: Path = AGENT_BRIEF):
        super().__init__(ws, tier_, brief)
        self.zone = None            # the zone the window answers in, for the server's first call
        self.told = set()           # the zones the requests named, and the places the proposals did: the server holds them too
        self.state_dir = None
        self.proposals = 0          # how many propose lines were read already
        self.held_seen = 0          # how many wall holds the server had counted when the last answer was built

    def command(self) -> List[str]:
        cmd = super().command()
        allowed = ",".join("mcp__%s__%s" % (TOOLS_SERVER, t) for t in tools_lib().TOOLS)
        return cmd + ["--mcp-config", str(self.state_dir / "mcp.json"), "--allowedTools", allowed]

    def start(self) -> None:
        self.stop()
        self.home = sealed_folder(self.ws)
        self.state_dir = self.home / ".garrick-ask"
        self.state_dir.mkdir(mode=0o700)
        self.told, self.proposals = set(), 0
        args = [str(TOOLS_SCRIPT), "serve", "--workspace", str(self.ws), "--state", str(self.state_dir)]
        if self.zone:
            args += ["--zone", self.zone]
        (self.state_dir / "mcp.json").write_text(json.dumps(
            {"mcpServers": {TOOLS_SERVER: {"command": sys.executable, "args": args}}}), encoding="utf-8")
        try:
            cmd = self.command()
        except Bad:
            self.stop()
            raise
        env = dict(os.environ, CLAUDE_CODE_DISABLE_AUTO_MEMORY="1")
        try:
            self.proc = subprocess.Popen(cmd, cwd=str(self.home), env=env, stdin=subprocess.PIPE,
                                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        except OSError:
            self.stop()
            raise Bad("claude is not installed, or not on PATH")
        self.started = time.time()

    def stop(self, at_once: bool = False) -> None:
        super().stop(at_once)
        self.state_dir, self.told, self.proposals, self.held_seen = None, set(), 0, 0

    def tell(self, zone: Optional[str], zones=()) -> None:
        """The zone and the zones the server holds besides what it admitted, written for its next call."""
        if self.state_dir is None:
            return
        self.told |= set(zones)
        tmp = self.state_dir / "in.json.tmp"
        tmp.write_text(json.dumps({"zone": zone, "zones": sorted(self.told)}), encoding="utf-8")
        os.replace(str(tmp), str(self.state_dir / "in.json"))

    def state(self) -> dict:
        """What the server saved: its latch, the zones it admitted and the records it handed out. {} when none."""
        if self.state_dir is None:
            return {}
        try:
            data = json.loads((self.state_dir / "out.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    def held(self) -> set:
        """The zones this conversation holds: what the server admitted and what the requests named."""
        return set(self.state().get("seen") or []) | self.told

    def proposed(self) -> List[dict]:
        """The actions proposed since the last call, in order."""
        if self.state_dir is None:
            return []
        out = []
        try:
            lines = (self.state_dir / "proposals.jsonl").read_text(encoding="utf-8").splitlines()
        except OSError:
            return []
        for line in lines[self.proposals:]:
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if isinstance(row, dict) and isinstance(row.get("action"), dict):
                out.append(row["action"])
        self.proposals = len(lines)
        return out


class OnceSession:
    """A harness with no warm session: one agent.py call per request,
    read-only, with the last few exchanges given again. Each call runs in an
    empty folder of its own outside the workspace, removed when it returns,
    so Codex finds no AGENTS.md or project setting of the workspace's.

    What it holds is its history, the exchanges it sends again, so it takes
    part in every reset the Claude sessions take part in (#261, slice F):
    stop() clears them at a wall, at a zone, at New conversation and at Stop,
    and `started` moves with each start(), so what Asker keeps of the
    process (`heard`) goes with them. Stop is heard while the call runs:
    agent.run() ends it (EXIT_STOPPED), nothing it said is kept or carried
    out, and the request ends as a Claude one does, both sessions cleared."""

    remembers = False
    last = None                     # agent.run() writes its own ledger line

    def __init__(self, ws: Path, tier_: str):
        self.ws, self.tier = ws, tier_
        self.history: List[Tuple[str, str]] = []
        self.started = 0.0
        self.turns = 0
        self.watch = None           # the connection a call listens to for STOP, while one is asked on it
        self.heard_stop = False     # STOP was heard during the call under way: what makes it stopped, not its exit code

    def stopped(self) -> bool:
        """Whether STOP came in on the request's connection, looked at
        without waiting; a client that left is not a Stop, and is no longer watched."""
        if self.heard_stop:
            return True
        if self.watch is None:
            return False
        try:
            ready, _, _ = select.select([self.watch], [], [], 0)
        except (OSError, ValueError):
            self.watch = None
            return False
        if not ready:
            return False
        said = stop_said(self.watch)
        if said is None:
            self.watch = None
        self.heard_stop = bool(said)
        return self.heard_stop

    def alive(self) -> bool:
        return bool(self.history)

    def fresh(self) -> bool:
        return True                 # every call is given the whole list

    def stop(self) -> None:
        self.history, self.turns = [], 0

    def start(self) -> None:
        self.stop()
        self.started = time.time()

    def ready(self) -> None:
        if time.time() - self.started > CLEAR_AFTER:
            self.start()

    def turn(self, text: str, cap: bool = True, record: bool = True) -> Tuple[str, dict]:
        self.heard_stop = False
        if cap:
            check_caps(self.tier)
        self.ready()
        before = "".join("<earlier-request>\n%s\n</earlier-request>\n<earlier-answer>\n%s\n</earlier-answer>\n" % h
                         for h in self.history[-HISTORY:])
        prompt = BRIEF.read_text(encoding="utf-8") + "\n\n" + before + text
        home = sealed_folder(self.ws)
        try:
            # Codex prints the prompt: no transcript of it unless LOG_TEXT is 1, as for ask.log (#293).
            code, out = agent().run(self.tier, prompt, allow=(), cwd=home, job=JOB,
                                    transcript=os.environ.get(LOG_TEXT) == "1", stop=self.stopped)
        finally:
            shutil.rmtree(str(home), ignore_errors=True)
        if self.heard_stop:                 # Stop was said, whatever the code (130 is an interrupt's too)
            self.heard_stop = False
            self.stop()                     # nothing of the call is kept: the request ends here, as with Claude
            raise Stopped("stopped")
        if code == agent().EXIT_CAP:
            check_caps(self.tier)           # reached since the check above: says when it clears
            raise Bad("the call passed its spending limit for one call and was stopped")
        if code:
            raise Bad("%s exited %d" % (agent().harness(), code))
        request = re.search(r"<request>\n(.*?)\n</request>", text, re.S)
        self.history.append((request.group(1) if request else text, out.strip()))
        self.turns += 1
        return out, {}


def session_for(ws: Path):
    h = agent().harness()
    if h not in agent().HARNESSES:
        raise Bad("GARRICK_HARNESS is %r; use claude or codex" % h)
    if agent_on(ws):
        return AgentSession(ws, answer_tier())     # one session for the conversation, with Garrick's read tools (#358)
    return (ClaudeSession if h == "claude" else OnceSession)(ws, tier())


def heard_names(named, ctx: dict) -> str:
    """The command session's `<names>` block: each name the request holds,
    as it was heard, and what ask_scope.mentions() settled it to, from the
    list, System/context.md's Parties and System/names.md's People and Aliases. The session
    is sealed and loads no context, so this is how a mangled name, an alias
    or a person reaches it. Names, kinds and zones only: never a role, a
    domain or anything from a note."""
    parties = ctx.get("parties", {})
    lines = []
    for _, _, words, means in getattr(named, "heard", None) or []:
        said = []
        for e in means:
            if e.kind == "party":
                d = "the party %s" % e.label + (" in %s" % e.zone if e.zone else "")
            elif e.kind == "person":
                of = ", ".join(sorted(parties.get(p, {}).get("party") or p for p in e.parties))
                d = "the person %s" % e.label + (", of %s" % of if of else "")
            elif e.kind == "project":
                d = "the project %s in %s" % (e.project, e.zone)
            else:
                d = "the thread %s of %s in %s" % (e.thread, e.project, e.zone)
            if d not in said:
                said.append(d)
        line = "- %s: %s" % (json.dumps(" ".join(words.split()), ensure_ascii=False), "; ".join(said))
        if said and line not in lines:
            lines.append(line)
    return "<names>\n%s\n</names>" % "\n".join(lines[:MOST_HEARD]) if lines else ""


class Asker:
    def __init__(self, ws: Path, session=None):
        self.exchanges = {}         # the engine's exchange of each zone (#571)
        self.ws = ws
        self.session = session
        self.sent = None            # the hash of the list the session was last given
        self.told = None            # the `started` of the process last given the whole list
        self.results = ""           # what the last actions did, for the next turn
        self.last_answer = None     # the last answer's text, sources and zone, for a request that acts on it (#578)
        self.asked = {}             # each request the last turn was asked about: the action to confirm
        self.answers = None         # the second session, which answers from records: started on the first question
        self.answer_sent = None     # its `sent` and `told`, as above
        self.answer_told = None
        self.seen = set()           # the zones the answer process holds: its records' (admit()), its requests'
        self.seen_for = None        # the `started` of the process `seen` describes
        self.heard = set()          # the zones the command process has been told of: requests' names, actions' places
        self.heard_for = None       # the `started` of the process `heard` describes
        self.passages = []          # each record admitted to that process, its id and path
        self.unclear = None         # a request the box asked about, waiting for the answer that settles it
        self.question = None        # that request as first asked about, before any answer that settled nothing
        self.afresh = None          # "wall" or "zone": a reset ran during the request under way, whatever ends it
        self.zone = None            # the zone of the conversation: its last request's, its records' (#317)
        self.last_zone = None       # the zone last answered in, kept across resets: a zone name, never material
        self.zone_question = None   # a question asked about its zone, waiting for one
        self.named_parties = set()  # the party tags the request under way named: a new project's party is one of them (#345)
        self.window_zone = None     # the zone the window answers in, for a new project's zone
        self.heard_text = ""        # that request as the names were read from it, with any earlier one it answers
        self.asking = False         # whether the last reply was a session's own question for the user
        self.ctx = {}               # System/context.md, as garrick_lib reads it, for this request
        self.refreshed = set()      # the sessions renewed by size, "command" and "answer", not yet told so
        self.quick = None           # the small tier's session for a plain "open X" or "park X" (#358)
        self.progress = lambda text: None

    def ask(self, request: str, today: Optional[dt.date] = None, zone: Optional[str] = None,
            picked: bool = False) -> dict:
        """One request. `zone` is the zone the window answers in (#317), its
        selector's: a question about meetings or a thread names its own, or
        is answered in this one. `picked` says the user chose that zone for
        this very question, with a zone's button after "Which zone?": it
        then settles the question's zone, whatever zones its names live in."""
        self.afresh = None
        if not flag_on(self.ws):
            return off()
        held = HELD_REQUEST.match(request.strip())
        if held:                                    # the dialog's Run it and Cancel (#571): the owner's own click
            return self.held_answer(held.group(1), held.group(2))
        self.asking = False                         # this request answers it, or asks something else
        if self.session is None:
            self.session = session_for(self.ws)
        sc = scope_lib()
        lib = sc.lib(self.ws)
        if lib is None:
            raise Bad("ask needs garrick_lib.py in System/tools/")
        self.ctx = lib.load_context(self.ws)
        names = scan(self.ws)
        window = zone if isinstance(zone, str) and zone in names else None
        picked = window if picked else None         # a zone the user chose for this question, which settles it
        if self.zone_question is not None:          # "Which zone?", asked of the request before (#317)
            waiting, self.zone_question = self.zone_question, None
            chosen = sc.zone_answer(request, names)
            if chosen is not None and picked is None:   # answered by a zone, typed: the question, asked in it
                request, window, picked = waiting, chosen, chosen
        # The names first, before any session hears the request: one that
        # fits two entries is asked about, and nothing is read or sent.
        earlier = self.unclear
        if earlier is None:
            self.question = None
        heard = request if earlier is None else earlier + "\n" + request
        named = sc.mentions(self.ws, heard, names, self.ctx, lib, answer=None if earlier is None else len(earlier) + 1)
        if named.question:
            self.unclear = heard[-MAX_REQUEST:]
            if earlier is None:
                self.question = self.unclear
            return clarify(named.question)
        self.unclear = None
        offered = self.layout_offer(request, named, names, window)
        if offered is not None:                     # a change of layout (#604): the dialog is offered, nothing is run
            return offered
        # A wall between what the request names and what either session
        # holds, or a window now set to another zone than the one the
        # sessions answered in (#317): both start afresh before it is sent.
        # The names win (#520): the one zone they settle, when it is not the window's, is the zone of this question
        # in the one-session path, before any session is sent it. The wall check is first and unchanged: a
        # conversation that holds another walled zone is reset at the wall, never moved.
        moved = False
        if (isinstance(self.session, AgentSession) and picked is None and len(named.zones) == 1
                and not self.crosses(named.zones)):
            (target,) = named.zones
            here_ = window or self.zone or self.last_zone
            if target in names and here_ is not None and target != here_:
                window, moved = target, True
        reset = "wall" if self.crosses(named.zones) else "zone" if (moved or self.moves(window)) else None
        if reset:
            first = self.question or earlier
            self.progress("Starting a fresh session")
            self.reset()
            self.afresh = reset
            if earlier is not None:                 # an answer: nothing of it, or of its question, is sent (#294)
                out = self.refilled(first, request, named, names, reset)
                out["reset"] = reset
                if window is not None:
                    self.zone = window
                return out
        if window is not None:                      # every request, a command too, is sent in the window's zone
            self.zone = self.last_zone = window
        if isinstance(self.session, AgentSession) and earlier is None and self.engine_wanted(request):
            return self.act_engine(request, names, window or (next(iter(named.zones)) if len(named.zones) == 1 else None))
        if isinstance(self.session, AgentSession):  # one session for the conversation, with Garrick's read tools (#358)
            out = self.converse(request, heard, earlier, named, names, today, window)
            if reset and not out.get("reset"):
                out["reset"] = reset
            return out
        listing = render(names)
        sent = hashlib.sha1(listing.encode("utf-8")).hexdigest()
        # A process other than the one last told knows nothing: after a reset,
        # a warm that replaced an aged session, or a restart, the hash alone
        # would leave it with no names at all.
        whole = sent != self.sent or self.session.fresh() or self.session.started != self.told
        if self.session.remembers and self.session.fresh():
            # The turn starts a new process, which was told none of what the
            # last actions did nor asked any question waiting for a yes.
            self.results, self.asked, self.last_answer = "", {}, None
        parts = ["<today>%s</today>" % (today or dt.date.today()).isoformat(),
                 "<workspace>\n%s\n</workspace>" % listing if whole else "<workspace unchanged/>"]
        if "command" in self.refreshed:             # renewed by size: what it said before is gone
            parts.append("<refreshed/>")
        here = window or self.zone or self.last_zone
        if here:                                    # the zone the window answers in: a name, never material (#317)
            parts.append("<zone>%s</zone>" % inert(here))
        if self.results:
            parts.append("<last-results>\n%s\n</last-results>" % self.results)
        block = self.last_answer_block(here)
        if block:                                   # "this", "it", "the summary" in a request to act (#578)
            parts.append(block)
        if earlier is not None:                     # the request the box asked about, which this one answers
            parts.append("<earlier-request>\n%s\n</earlier-request>" % earlier[:MAX_REQUEST])
        known = heard_names(named, self.ctx)
        if known:                                   # the names it heard, settled: the session loads no context
            parts.append(known)
        parts.append("<request>\n%s\n</request>" % request[:MAX_REQUEST])
        turns = []
        try:
            try:
                try:
                    text, usage = self.session.turn("\n".join(parts), record=False)
                finally:
                    turns.append(getattr(self.session, "last", None))
                    self.hear(named.zones)              # whatever became of the turn, the process was sent it
                self.sent, self.told = sent, self.session.started
                self.refreshed.discard("command")
                find = wanted(text)
                if find is not None:
                    out, again = self.answer(heard, find, named, names, today, turns, usage,
                                             asked=0 if earlier is None else len(earlier) + 1, window=window,
                                             picked=picked)
                    reset = reset or again
                else:
                    bill(turns)
                    turns = []
                    say, do = parse(text)
                    if not do and re.search(r"\balready open", say, re.I) and self.session.remembers:
                        # It cannot know what is open; the brief says so, and this holds it to that once more.
                        # Part of a request already counted: never refused by the cap mid-request (#282).
                        text, usage = self.session.turn("<correction>You cannot know what is open. Send the open "
                                                        "action for the request above; never answer \"already "
                                                        "open\".</correction>", cap=False)
                        say, do = parse(text)
                    self.asking = asks_back(text, say, do)
                    self.named_parties, self.heard_text, self.window_zone = set(named.parties), heard, window
                    out = self.carry_out(say, do, names, usage)
            finally:
                bill(turns)
        except Stopped:
            # Stop ends the process it was heard in; the other goes too, and
            # everything both were told, so the next request starts a new
            # conversation, as STOPPED says.
            self.stop()
            raise
        if reset:
            out["reset"] = reset
        return out

    def layout_offer(self, request: str, named, names, window: Optional[str] = None) -> Optional[dict]:
        """A request to switch a project between separate jobs and one job (#604, #632): "split Acme into separate
        jobs", "join Acme into one job". Code reads it, never a model, and the answer offers the page's dialog with the
        plan (a button that carries the change, for the app to open). It never runs `layout`: that verb is the page's
        own button, and the box has nothing that calls it. There is no change for a thread: a project's switch is the
        only one. None for any other request, or one that does not settle to one place, which goes on as before. Only a
        place in the window's zone (the zone the user picked, or the window's) is named or offered; with no window,
        only when one zone holds every place the request names. A place in another zone is left to the normal path,
        which holds the wall logic."""
        say = " ".join(request.split())
        verb = re.search(r"\b(split|join|make|turn|change|convert|set|put|move)\b", say, re.I)
        split = re.search(r"\bseparate jobs?\b", say, re.I)
        join = re.search(r"\b(one job|a single job)\b", say, re.I)
        if not verb or sum(bool(x) for x in (split, join)) != 1:
            return None
        # The places the names settled to, and the names of this workspace's own projects and threads the request holds
        # as whole words: a project called as a party is is a place all the same. More than one is not settled.
        places = list(dict.fromkeys(named.places))
        for z, projects in names.items():
            for pname, rec in projects.items():
                if re.search(r"(?<![\w])%s(?![\w])" % re.escape(pname), say, re.I) and (z, pname, None) not in places:
                    places.append((z, pname, None))
                for tname in rec["threads"]:
                    if re.search(r"(?<![\w])%s(?![\w])" % re.escape(tname), say, re.I) and (z, pname, tname) not in places:
                        places.append((z, pname, tname))
        if window is not None:
            places = [p for p in places if p[0] == window]
        elif len({p[0] for p in places}) > 1:
            return None
        threads = [p for p in places if p[2] is not None]
        whole = [p for p in places if p[2] is None]
        if threads or len(whole) != 1:
            return None
        zone, project, _ = whole[0]
        rec = names.get(zone, {}).get(project)
        if rec is None:
            return None
        who = spoken(names, zone, project, None)
        folder = self.ws / "Zones" / zone / project / "Threads"
        kept = any((folder / t / k).is_dir() for t in rec["threads"] for k in ("Sources", "Deliverables"))
        if split and rec.get("heading"):
            return dict(reply("%s is separate jobs already." % who), choices=[])
        if join and not rec.get("heading") and not kept:
            return dict(reply("%s is one job already." % who), choices=[])
        change = {"zone": zone, "project": project}
        if split:
            change["heading"] = True
            what = "%s becomes separate jobs, and each file goes to the one thread that names it" % who
        else:
            change["join"] = True
            what = "%s becomes one job, and each thread's papers move up into the project's" % who
        out = reply("I can change that: %s. Files that cannot go without a guess stay where they are and are listed for you. "
                    "Open the plan to see what would move. Nothing moves until you say so there." % what)
        out["choices"] = [{"label": "Review the change", "layout": change}]
        out.update({"acted": [], "usage": {}})
        return out

    def engine_wanted(self, request: str) -> bool:
        """Whether this request goes to the engine (#571): it asks for work in the records (file, tick, make, move, edit,
        send, delete...), and Ask's autonomy is Act or Full and the assistant passed the capability check. A question is
        answered by Ask's own session with its citations, and a plain command keeps its fast path; the engine never
        takes either. Code decides this, never a model."""
        eng = engine_lib()
        if not eng.channels.wants_action(request):
            return False
        return eng.channels.effective(self.ws, "ask")["autonomy"] != "read"

    def act_engine(self, request: str, names, zone: Optional[str]) -> dict:
        """One request through the engine, in one zone: the zone is the window's or the one the request names; with
        neither, the box asks which. A send, share or delete comes back as a held action with Run it and Cancel."""
        if zone is None or zone not in names:
            return clarify("Which zone is this for: %s?" % " or ".join(names))
        eng = engine_lib()
        ex = self.exchanges.get(zone)
        if ex is None or time.time() - ex.get("started", 0) > ENGINE_FRESH:
            ex = self.exchanges[zone] = {"id": "ask-%s-%s" % (hashlib.sha1(zone.encode("utf-8")).hexdigest()[:6], secrets.token_hex(3)),
                                         "started": time.time()}
        self.progress("Working in %s" % zone)
        got = eng.run(self.ws, "ask", request, zone, ex)
        ex["session"] = got.get("session")
        out = {"kind": "command", "say": got["say"], "done": [], "launch": [], "ok": got.get("ok", False), "acted": [],
               "choices": [], "engine": {k: got.get(k) for k in ("tier", "effort", "autonomy", "deep")}}
        out["usage"] = {k: (got.get("usage") or {}).get(k) for k in ("input_tokens", "output_tokens", "cache_read_input_tokens")}
        if got.get("held"):
            e = got["held"][0]
            hold = eng.hold
            out["say"] = (got["say"] + " " if got["say"] else "") + hold.say(e)
            out["held"] = [{"id": h["id"], "what": h["what"], "where": h["where"]} for h in got["held"]]
            out["choices"] = [{"label": "Run it", "request": "run held %s" % e["id"]}, {"label": "Cancel", "request": "cancel held %s" % e["id"]}]
            out["kind"] = "clarify"
        return out

    def held_answer(self, what: str, hid: str) -> dict:
        """The owner's yes or no to a held action: Run it runs it once, Cancel drops it."""
        eng = engine_lib()
        if what == "cancel":
            return reply(eng.hold.cancel(hid))
        return reply(eng.hold.run(hid, self.ws, lambda w, rec: eng.execute_held(w, rec)))

    def moves(self, zone: Optional[str]) -> bool:
        """Whether answering in `zone` leaves the zone the sessions were last
        sent a request in, or read records in (#317): a new conversation, as
        at a wall, so not even a command's <last-results> crosses zones."""
        return zone is not None and self.zone is not None and zone != self.zone

    def zone_for(self, find: dict, named, names, window: Optional[str]) -> Tuple[Optional[str], object]:
        """The one zone a question about meetings or a thread is answered in
        (#317), and where it came from: ("Work", "question") when every name
        it holds and the zone it says ("in Work") all live in one zone; else the window's zone, or the one last answered
        in ("window"); else the only zone there is ("only"). (None, "two")
        when its names live in two zones, (None, "none") with nothing to go
        on: the box asks which, and nothing is read. For two, the second
        item is the zones, in order."""
        zones = set(named.zones)
        z = find.get("zone")
        if isinstance(z, str) and z in names:
            zones.add(z)
        if len(zones) > 1:
            return None, sorted(zones, key=str.casefold)
        if zones:
            return zones.pop(), "question"
        for zz in (window, self.zone, self.last_zone):
            if zz in names:
                return zz, "window"
        if len(names) == 1:
            return next(iter(names)), "only"
        return None, "none"

    def which_zone(self, request: str, zones: List[str], named_two: bool) -> dict:
        """The question back for a zone (#317): one line, and the zones as
        buttons, each with its colour from Settings › Zones. Nothing has been
        read; the question waits in `zone_question` for a zone, typed or
        clicked, and `retry` is it, for the app to send again in the zone
        picked."""
        self.zone_question, self.unclear, self.question = request[-MAX_REQUEST:], None, None
        out = clarify(scope_lib().which_zone(zones, named_two))
        out["zones"] = [{"zone": z, "color": zone_colour(self.ws, z)} for z in zones]
        out["retry"] = request[-MAX_REQUEST:]
        return out

    def answer(self, request: str, find: dict, named, names, today: Optional[dt.date], turns: list,
               usage: dict, asked: int = 0, window: Optional[str] = None,
               picked: Optional[str] = None) -> Tuple[dict, Optional[str]]:
        """A question, answered from the records inside its scope by the second
        session: (the reply, the reset that ran, "wall" or "zone", or None).
        Its turn goes in `turns`, so the request is one line in the ledger.
        What it says is said; it never carries out an action, whatever a
        record holds. `asked` is where the request sent last begins in
        `request`, after a request the box asked about; `picked`, the zone
        the user chose when the box asked which. A question about
        meetings or a thread is answered inside one zone (zone_for()), and
        reading in another zone than the sessions hold starts them afresh
        first, as a wall does."""
        sc = scope_lib()
        lib = sc.lib(self.ws)
        self.results, self.asked, self.last_answer = "", {}, None
        if isinstance(find, dict) and isinstance(find.get("zone"), str) and find["zone"] in names \
                and not sc.zone_named(request, find["zone"]):
            # A zone the request never names as a zone is the session's, copied from <zone>, or a
            # common word read as one ("the work on the pallet"): Garrick chooses the zone (#317).
            find = {k: v for k, v in find.items() if k != "zone"}
        if isinstance(find, dict) and find.get("route") == "actions":
            out = self.listed(request, find, named, names, today, asked)
            out["usage"] = {k: (usage or {}).get(k) for k in ("input_tokens", "output_tokens", "cache_read_input_tokens")}
            return out, None
        if not self.session.remembers:
            return reply(NEED_CLAUDE), None
        self.progress("Finding the records")
        if isinstance(find, dict) and find.get("order") is None and sc.wants_recent(request):
            find = dict(find, order="recent")       # a question about the last or since, however the find put it (#315)
        zoned, why = None, None
        if isinstance(find, dict) and find.get("route") in sc.ZONED and (find.get("zone") is None or find.get("zone") in names):
            zoned, why = (picked, "window") if picked else self.zone_for(find, named, names, window)
            if zoned is None:                       # two zones, or none to go on: asked, and nothing read (#317)
                two = isinstance(why, list)
                return self.which_zone(request, why if two else list(names), two), None
            if why == "question" and zoned == window:
                why = "window"                      # the window shows it already: nothing to say
            find = dict(find, zone=zoned)
            if isinstance(find.get("project"), str) and find["project"] not in names.get(zoned, {}):
                # The session's place, from a question before or its own guess, never chooses
                # the zone: a project outside the zone answered in is left out of the find.
                find = {k: v for k, v in find.items() if k not in ("project", "thread")}
        try:
            where = sc.scope(self.ws, find, named, names, self.ctx, lib)
        except sc.Unclear as e:
            self.unclear = request[-MAX_REQUEST:]
            if not asked:
                self.question = self.unclear
            return clarify(str(e)), None
        except sc.Refused as e:
            raise Bad(str(e))
        reset = ("wall" if self.crosses({where.zone} if where.zone else set(), where.every)
                 else "zone" if self.moves(zoned) and not self.afresh else None)     # one reset a request: the names' own already ran
        if reset:                                   # before anything is read
            first = self.question or request[:asked - 1]
            self.progress("Starting a fresh session")
            self.reset()
            self.afresh = reset
            if asked:                               # an answer: nothing is read, and nothing more sent (#294)
                return self.refilled(first, request[asked:], named, names, reset), reset
        if zoned is not None:                       # the sessions now answer in this zone, and the window follows
            self.zone = self.last_zone = zoned
        records, back, matched = sc.choose(sc.search(self.ws, where, self.ctx, lib), self.holding(), self.ctx, lib)
        if not records and not self.passages:       # nothing to read, and nothing read before it
            out = reply(self.wall() if back else NOTHING_FOUND, "answer")
            out.update(claims=[], sources=[], after=[out["say"]], incomplete=False)
            return self.in_zone(out, zoned, why), reset
        if self.answers is None:
            self.answers = ClaudeSession(self.ws, answer_tier(), ANSWER_BRIEF)
        self.progress("Reading %d record%s" % (len(records), "" if len(records) == 1 else "s"))
        self.answers.ready()
        if self.answers.started != self.seen_for:   # a new process: what the last one held went with it
            self.seen, self.passages, self.seen_for = set(), [], self.answers.started
        listing = render(names)
        sent = hashlib.sha1(listing.encode("utf-8")).hexdigest()
        whole = sent != self.answer_sent or self.answers.started != self.answer_told
        before = len(self.passages)                 # the ids admitted from here on are this turn's
        parts = ["<today>%s</today>" % (today or dt.date.today()).isoformat(),
                 "<workspace>\n%s\n</workspace>" % listing if whole else "<workspace unchanged/>"]
        you = sc.user_name(self.ws)
        if you:                                     # the user's own name, so a record that names them is "you" (#316)
            parts.append("<you>%s</you>" % inert(you))
        if "answer" in self.refreshed:              # renewed by size: the records it held are gone
            parts.append("<refreshed/>")
        parts += ["<request>\n%s\n</request>" % request[-MAX_REQUEST:],
                  self.admit(records, {z for r in records for z in r["zones"]}, matched, where.order)]
        self.seen |= named.zones                    # it is sent the request too, and so the names in it
        self.answers.watch = getattr(self.session, "watch", None)     # Stop is heard in either session
        try:
            text, more = self.answers.turn("\n".join(parts), cap=False, record=False)
        finally:
            self.answers.watch = None
            turns.append(self.answers.last)
        self.answer_sent, self.answer_told = sent, self.answers.started
        self.refreshed.discard("answer")
        # Only this turn's records may be cited: an id from an earlier turn, a
        # process since replaced or nowhere at all is refused, and leaves no
        # trace in the reply (#261, slice D).
        this_turn = {p["id"]: p for p in self.passages[before:]}
        claims, rest, incomplete = cited(text, this_turn, partial=matched > len(records))
        share_marks(claims)
        self.asking = asks_back(text, " ".join([c["text"] for c in claims] + [rest]), [])
        after = []
        partial = matched > len(records)
        if not claims and not rest and not partial:  # no answer at all
            after.append(NOTHING_FOUND)
        elif incomplete or partial:
            # From part of the matches every answer says so, whatever is left of it: no
            # list of words catches every way of saying nothing happened after (#315).
            after.append(INCOMPLETE)
            incomplete = True
        if back:
            after.append(self.wall())
        say = " ".join(s for s in [c["text"] for c in claims] + [rest] + after if s)
        out = reply(say, "answer")
        ids = [i for c in claims for i in c["ids"]]
        out.update(claims=claims, after=after, incomplete=incomplete,
                   sources=self.sources([this_turn[i] for i in dict.fromkeys(ids)], names))
        out["usage"] = {k: sum(u.get(k) or 0 for u in (usage or {}, more or {}))
                        for k in ("input_tokens", "output_tokens", "cache_read_input_tokens")}
        answered = zoned or where.zone or self.zone
        # Recorded only when every walled zone the cited records sit in is the zone it is recorded under: a question
        # across every zone, a mixed answer, or a record whose zone cannot be told records nothing (#578).
        held = {r["path"]: r["zones"] for r in records}
        cited_in = [held.get(s["path"]) for s in out["sources"]]
        clean = (not where.every and None not in cited_in
                 and sc.walled_zones(self.ctx, {z for zs in cited_in for z in zs}, lib) <= {answered})
        self.last_answer = {"text": say, "zone": answered, "sources": out["sources"]} if answered and say and clean else None
        return self.in_zone(out, zoned, why), reset

    def last_answer_block(self, here: Optional[str]) -> str:
        """The last answer as the command session is given it, `<last-answer>`: its words and the records it cited, only
        when it was given in the zone the request is sent in. A reset, a zone change, New conversation and Stop clear it
        with `<last-results>`; a renewal by size resends it, in the same zone only (#578)."""
        got = self.last_answer
        if not got or not here or got.get("zone") != here:
            return ""
        lines = ["- %s (%s%s)" % (inert(" ".join(str(s.get("title") or s.get("path") or "").split()))[:120], inert(s.get("path") or ""),
                                  ", " + s["date"] if s.get("date") else "") for s in got.get("sources") or []]
        body = inert(got["text"])[:MAX_LAST_ANSWER]
        return "<last-answer>\n%s%s\n</last-answer>" % (body, "\nSources:\n" + "\n".join(lines[:MOST_SOURCES]) if lines else "")

    # ------------------------------------------------------------ the one session (#358)

    PLAIN_VERB = re.compile(r"^\s*(?:please\s+)?(?:open|park|wake|unpark)\b", re.I)
    PLAIN_FILLER = {"the", "a", "my", "project", "thread", "please", "in", "on", "with", "app", "claude", "codex", "cmux",
                    "finder", "mux", "terminal", "again"}
    CITED = re.compile(r"\[\s*(r\d+-[0-9a-f]{4}(?:\s*,\s*r\d+-[0-9a-f]{4})*)\s*\]")

    def plain(self, request: str, named) -> bool:
        """Whether a request is a plain "open X" or "park X" and nothing else: the verb, then names the list settles to a
        project or a thread, and an app. Such a request goes to the small tier (#358); any other, a follow-up, a
        question, a second clause, goes to the conversation's session."""
        m = self.PLAIN_VERB.match(request)
        if not m or len(request) > 160 or "\n" in request:
            return False
        if not any(e.kind in ("project", "thread") for e in named.entries):
            return False
        keep, at = [], m.end()
        for start, end, _, _ in sorted(named.heard, key=lambda h: h[0]):
            if start >= at:
                keep.append(request[at:start])
                at = max(at, end)
        keep.append(request[at:])
        words = re.findall(r"[\w']+", " ".join(keep).lower())
        return all(w in self.PLAIN_FILLER for w in words)

    def converse(self, request: str, heard: str, earlier: Optional[str], named, names, today: Optional[dt.date],
                 window: Optional[str]) -> dict:
        """Every turn of the conversation, to one session that reads with Garrick's tools (ask_tools.py). Garrick
        checks each result before the session sees it; a result that crossed a wall latched the server, and the
        session is stopped and the rules' sentence said, with nothing the turn said or proposed (wall_stop()). A
        plain "open X" or "park X" goes to the small tier's session instead, which holds no conversation."""
        here = window or self.zone or self.last_zone
        quick = earlier is None and self.plain(request, named)
        if quick:
            if self.quick is None:
                self.quick = AgentSession(self.ws, tier())
            sess = self.quick
            lib = scope_lib().lib(self.ws)
            if sess.alive() and scope_lib().crosses(self.ctx, named.zones, sess.held(), lib):
                sess.stop()                         # its own conversation, ended at a wall as the other is
        else:
            sess = self.session
        sess.zone = here
        if sess is self.session and sess.fresh():
            self.results, self.asked, self.last_answer = "", {}, None       # a new process was told none of what the last actions did
        sess.ready()
        sess.tell(here, named.zones)
        parts = ["<today>%s</today>" % (today or dt.date.today()).isoformat()]
        if sess is self.session and "command" in self.refreshed:
            parts.append("<refreshed/>")
        if here:
            parts.append("<zone>%s</zone>" % inert(here))
        if sess is self.session and self.results:
            parts.append("<last-results>\n%s\n</last-results>" % self.results)
        if earlier is not None:
            parts.append("<earlier-request>\n%s\n</earlier-request>" % inert(earlier[:MAX_REQUEST]))
        known = heard_names(named, self.ctx)
        if known:
            parts.append(known)
        parts.append("<request>\n%s\n</request>" % inert(request[:MAX_REQUEST]))
        turns = []
        try:
            self.progress("Asking")
            if sess is not self.session:
                sess.watch = getattr(self.session, "watch", None)
            try:
                text, usage = sess.turn("\n".join(parts), record=False)
            finally:
                turns.append(sess.last)
                if sess is not self.session:
                    sess.watch = None
            if sess is self.session:
                self.refreshed.discard("command")
            state = sess.state()
            props = sess.proposed()
            if not state.get("wall") and self.crossing(set(state.get("seen") or []) | set(sess.told)):
                state["wall"] = True            # what was admitted and what was named hold a wall between them
            if state.get("wall"):
                bill(turns)
                turns = []
                return self.wall_stop()
            out = self.reply_from(sess, text, usage, state, props, names, here)
        except Stopped:
            self.stop()
            raise
        finally:
            bill(turns)
        return out

    def crossing(self, held: set) -> bool:
        """Whether a conversation holds two walled zones (admitted or named)."""
        lib = scope_lib().lib(self.ws)
        return scope_lib().crosses(lib.load_context(self.ws), held, (), lib)

    def wall_stop(self) -> dict:
        """A wall stopped the conversation: both sessions are stopped and everything they held cleared, the session
        started again, and the reply is the rules' sentence word for word and nothing else, with no text the turn
        produced and no proposal (#358). The reply carries `"reset": "wall"`."""
        self.progress("Starting a fresh session")
        self.reset()
        self.afresh = "wall"
        said = self.wall()
        out = reply(said, "answer")
        out.update(claims=[], sources=[], after=[said], incomplete=False, reset="wall")
        return out

    def claims_of(self, text: str, handed: dict, names) -> Tuple[List[dict], List[dict]]:
        """The session's text as the window shows it: one claim for each line, its record markers taken out and
        turned into the ids of the records they name, and those records as sources (path, title and both dates). Only an id
        the server handed out in this conversation counts; any other is dropped with its marker, so a citation
        never names a record the conversation did not read."""
        claims, order = [], []
        for raw in str(text or "").splitlines():
            line = raw.strip()
            if not line or line.startswith("```"):
                continue
            ids = []
            for m in self.CITED.finditer(line):
                for i in re.split(r"\s*,\s*", m.group(1)):
                    if i in handed and i not in ids:
                        ids.append(i)
            clean = re.sub(r"\s*" + self.CITED.pattern, "", line).strip()
            if clean:
                claims.append({"text": clean, "ids": ids})
                order += [i for i in ids if i not in order]
        cited_ = [{"id": i, **{k: handed[i].get(k) or "" for k in ("path", "title", "date", "imported")}} for i in order]
        return share_marks(claims), self.sources(cited_, names)

    def offered(self, props: List[dict], names) -> List[dict]:
        """A button for each proposal that passes the same checks an action does (proposal()): what it would do, and
        the request the app runs when it is clicked, as the page's button would run it. An open is a request sent
        again, which the box does as a plain one. Nothing here runs anything (#358)."""
        out = []
        for a in props:
            try:
                kind, item = proposal(a, names, self.ws, None)
            except (Bad, Needs):
                continue
            if kind == "launch":
                phrase = item["phrase"] + (" in " + app_said(item["app"]) if item.get("app") else "")
                out.append({"label": "Open " + item["name"] + (" in " + app_said(item["app"]) if item.get("app") else ""),
                            "request": phrase})
                continue
            name = spoken(names, a["zone"], a.get("project"), a.get("thread")) if a.get("project") else a["zone"]
            verb = item["verb"]
            label = ("Add to the %s Todo list: %s" % (a["zone"], item.get("text")) if verb == "todo-add"
                     else "Note in %s" % name if verb == "note-add" else "%s %s" % (verb.capitalize(), name))
            out.append({"label": label, "act": {k: v for k, v in item.items() if k not in ("confirm", "op")}})
        return out

    def reply_from(self, sess, text: str, usage: dict, state: dict, props: List[dict], names, here: Optional[str]) -> dict:
        """The final line for a turn that stayed inside the walls. The text is the answer, in the shape the
        question needed, its cited lines the claims. A proposal from a turn, or a conversation, that has read no
        record runs as an action from the box always has, through page_action's checks (carry_out()). One from a
        conversation that has read a record is shown as a button the user clicks: what a record says never
        becomes an action (#358)."""
        handed = state.get("handed") or {}
        claims, sources = self.claims_of(text, handed, names)
        used = {k: (usage or {}).get(k) for k in ("input_tokens", "output_tokens", "cache_read_input_tokens")}
        said = " ".join(c["text"] for c in claims)
        zones = {a["zone"] for a in props if isinstance(a, dict) and isinstance(a.get("zone"), str)
                 and a.get("project") in names.get(a["zone"], {})}
        if props and not handed and not state.get("text_seen"):
            out = self.carry_out(said, props, names, usage)
            self.asking = asks_back(text, said, [])
        else:
            after = []
            if not claims and not props:
                after.append(NOTHING_FOUND)
            held = int(state.get("held_back") or 0)
            if held > sess.held_seen:
                after.append(self.wall())           # a wall held records back: the rules' sentence, and nothing of what
            sess.held_seen = held
            out = reply(" ".join([said] + after).strip(), "answer")
            out.update(claims=claims, after=after, incomplete=False, sources=sources, usage=used,
                       listed=len(claims) > 1)
            buttons = self.offered(props, names)
            if buttons:
                out["choices"] = buttons
                self.results = "Offered to the user as buttons, not done: " + "; ".join(b["label"] for b in buttons)
            self.asking = asks_back(text, said, [])
        if zones:
            sess.tell(here, zones)
        if here:
            out["zone"] = here
        return out

    @staticmethod
    def in_zone(out: dict, zone: Optional[str], why: Optional[str]) -> dict:
        """An answer read inside one zone (#317): the reply carries `zone`,
        for the window's selector to follow, and, when the question's own
        names chose it over what the window shows, says so first: "In
        Work: ..."."""
        if zone is None:
            return out
        out["zone"] = zone
        if why == "question":
            lead = "In %s: " % zone
            if out.get("claims"):
                out["claims"][0] = dict(out["claims"][0], text=lead + out["claims"][0]["text"])
            elif out.get("after"):
                out["after"] = [lead + out["after"][0]] + out["after"][1:]
            out["say"] = lead + out["say"]
        return out

    def listed(self, request: str, find: dict, named, names, today: Optional[dt.date], asked: int = 0) -> dict:
        """What the user owes, or waits on, said by Garrick itself (#316):
        the open Todo lines, or each live thread's next step when the question
        names next actions (ask_scope.kinds_asked(), #1082), inside the find's place, the parties the request
        names and its period, in the digest's order (ask_scope.actions()).
        The window lists MOST_ACTIONS at most, for a period its own items
        after MOST_LATE overdue lines (ask_scope.listing()), and `say`, for
        the ear, the first MOST_SAID of them; each names the count of the rest. The
        rest comes back as `more`, from the same reading, for the window to
        list when "And N more" is clicked (#329). No session is told any of
        it, and nothing it holds changes: not `seen`, not `heard`, not the
        records admitted, not `<last-results>`. So a list may hold both sides of a wall, each item
        labelled with its zone, and no wall resets for it. Meeting pages are
        never read for it. Each item cites the note it came from, opened as
        an answer's records are."""
        sc = scope_lib()
        lib = sc.lib(self.ws)
        day = today or dt.date.today()
        try:
            where = sc.scope(self.ws, find, named, names, self.ctx, lib)
        except sc.Unclear as e:
            self.unclear = request[-MAX_REQUEST:]
            if not asked:
                self.question = self.unclear
            return clarify(str(e))
        except sc.Refused as e:
            raise Bad(str(e))
        self.progress("Reading the Todo lists")
        # to-dos, unless the words name next actions (#1082); what is waited on is the lines and the threads' own rows
        found = sc.actions(self.ws, where, names, self.ctx, lib, day, "both" if where.waiting else sc.kinds_asked(request))
        period = bool(where.until) and not where.waiting
        shown, rest = sc.listing(found, period, today=day)
        claims, cited_ = [], []
        for n, it in enumerate(shown + rest, 1):
            aid = "a%d" % n
            claims.append({"text": sc.action_said(it, names, day), "ids": [aid]})
            title = it["thread"] or it["project"] or "%s Todo list" % it["zone"]
            cited_.append({"id": aid, "path": it["note"], "title": title, "date": it["date"], "imported": ""})
        claims, later = claims[:len(shown)], claims[len(shown):]
        sources = self.sources(cited_, names)
        sources, later_sources = sources[:len(shown)], sources[len(shown):]
        if not shown:
            after, say = [NOTHING_OPEN], NOTHING_OPEN
        else:
            after = [sc.more_said(rest, day)] if rest else []
            # For the ear (`say`), the window's first MOST_SAID, in its order, and the count of the rest.
            left = (shown + rest)[sc.MOST_SAID:]
            say = " ".join([c["text"] for c in claims[:sc.MOST_SAID]] + ([sc.more_said(left, day)] if left else []))
        out = reply(say, "answer")
        out.update(claims=claims, after=after, incomplete=False, listed=True, sources=sources)
        if rest:
            # The rest of the same reading, for the window to list under the answer when its
            # "And N more" is clicked (#329): no new request, and no session told anything.
            out["more"] = {"said": after[0], "claims": later, "sources": later_sources}
        self.asking = False
        return out

    def refilled(self, earlier: str, said: str, named, names, why: str = "wall") -> dict:
        """The reply when the answer to a question back crossed a wall (#294),
        once both sessions are reset: nothing of the request or its question
        has been sent to them, and nothing is. Its `refill` is the question
        with the option the answer settled it to, in brackets, for the app to
        put back in the box and the user to send: "Where does Pricing stand?
        (Pricing in Work)". Sent, it is a new request like any other, and
        mentions() reads the brackets as the answer. The option as the question
        offered it comes first, then the answer as typed; each is used only
        when, read back so, it settles every name as the answer did. The text
        is the user's own, and goes to the app alone: never to a session, a
        log or a file."""
        sc = scope_lib()
        lib = sc.lib(self.ws)
        body = earlier.rstrip()
        tries = []
        for o in (getattr(named, "option", None), " ".join(said.split())):
            if o and "(" not in o and ")" not in o and o not in tries:
                tries.append(o)
        refill = "%s (%s)" % (body, tries[0]) if tries else body
        for o in tries:
            text = "%s (%s)" % (body, o)
            got = sc.mentions(self.ws, text, names, self.ctx, lib)
            if not got.question and got.zones == named.zones and got.parties == named.parties:
                refill = text
                break
        out = clarify(REFILLED if why == "wall" else REFILLED_ZONE)
        out["refill"] = refill
        return out

    def sources(self, cited_: List[dict], names) -> List[dict]:
        """What the window shows and opens for each record cited: its path
        in the workspace, its title, when it happened (`date`) and when it
        was filed (`imported`). A thread's note opens as its row opens it
        (`place`, what the app's run() takes); anything else opens in the
        default app. Built from records admitted this turn only, or from
        the items of an actions list Garrick made itself (#316)."""
        out, desk = [], None
        for p in cited_:
            src = {k: p[k] for k in ("id", "path", "title", "date", "imported")}
            updated = scope_lib().updated_of(self.ws, p["path"])
            if updated:                              # a hub or thread note: when it last changed, shown in place of its filing
                src["updated"] = updated
            parts = p["path"].split("/")
            if (len(parts) == 6 and parts[0] == "Zones" and parts[3] == "Threads" and parts[5] == parts[4] + ".md"
                    and parts[4] in names.get(parts[1], {}).get(parts[2], {}).get("threads", {})):
                zone, project, thread = parts[1], parts[2], parts[4]
                name = spoken(names, zone, project, thread)
                src["place"] = {"n": name, "w": name, "f": str(self.ws / "Zones" / zone / project / "Threads" / thread),
                                "oc": [zone, "/".join(parts[2:])]}
                desk = desk_ready(self.ws) if desk is None else desk
                if desk:
                    src["place"]["dk"] = 1
            out.append(src)
        return out

    def admit(self, passages: List[dict], zones, matched: Optional[int] = None, order: Optional[str] = None) -> str:
        """The only way a record reaches a prompt (#261, section 3): the
        passages as `<records>`, each with an id, and their zones added to
        `seen`, the zones whose material the answer process holds. A
        passage of no zone, Knowledge or the docs, adds none. Refuses what a
        wall divides from what the process holds: the reset runs before
        anything is read, so this never happens unless that order breaks.
        The tag says how many records matched, how many it was given and in
        what order (#315): `<records matched="71" given="8" order="recent">`,
        so the answer knows a record it was not given may exist. `matched`
        counts only what a wall left it free to read (ask_scope.choose())."""
        lib = scope_lib().lib(self.ws)
        held = self.holding()
        adding = set(zones) | {z for r in passages for z in r["zones"]}
        if not scope_lib().admits(self.ctx, held, adding, lib):
            raise Bad("a wall stands between these records and what the session holds, so none was read")
        self.seen |= adding
        given = len(passages)
        rows = ['<records matched="%d" given="%d"%s>' % (max(matched if isinstance(matched, int) else given, given), given,
                                                        ' order="%s"' % attr(order) if order else "")]
        for r in passages:
            rid = "r%d" % (len(self.passages) + 1)
            self.passages.append({"id": rid, "path": r["path"], "title": r.get("title") or "",
                                  "date": r.get("date") or "", "imported": r.get("imported") or ""})
            rows.append('<record id="%s" path="%s"%s%s%s>' % (
                rid, attr(r["path"]), ' date="%s"' % attr(r["date"]) if r.get("date") else "",
                ' imported="%s"' % attr(r["imported"]) if r.get("imported") else "",
                ' thread="%s"' % attr(r["thread"]) if r.get("thread") else ""))
            rows += [inert(r["text"]), "</record>"]
        rows.append("</records>")
        return "\n".join(rows)

    def holding(self) -> set:
        """The zones either process holds: those whose records the answer
        process was given, and those the command process was told of. Each
        set goes once its own process has ended or another has taken its
        place, and only that one: the other process still holds its own.
        What the last actions did, and the questions waiting for a yes, were
        said to the command process, so they go with it too."""
        if isinstance(self.session, AgentSession):
            if not self.session.alive():
                self.results, self.asked, self.last_answer = "", {}, None
                return set()
            return self.session.held()
        s = self.answers
        if s is None or not s.alive() or s.started != self.seen_for:
            self.seen, self.passages = set(), []
        c = self.session
        if c is None or not c.alive() or c.started != self.heard_for:
            self.heard = set()
            self.results, self.asked, self.last_answer = "", {}, None
        return self.seen | self.heard

    def hear(self, zones) -> None:
        """What the command process is told of: the zones a request named,
        or that of a place one of its actions named, kept for the process
        that holds them. A process other than the one `heard` describes
        knows none of it, so the set starts again with it."""
        s = self.session
        if s is None:
            return
        if s.started != self.heard_for:
            self.heard, self.heard_for = set(), s.started
        self.heard |= set(zones)

    def crosses(self, zones, every: bool = False) -> bool:
        """Whether reading in these zones needs fresh processes first: a
        second walled zone beside what either process holds, or, for
        a question across every zone, any zone held at all."""
        held = self.holding()
        if every:
            return bool(held)
        return scope_lib().crosses(self.ctx, zones, held, scope_lib().lib(self.ws))

    def reset(self) -> None:
        """New conversation, and the wall reset: both sessions stopped and
        everything they were told cleared, as stop() does. The command
        session starts again at once, as `reset` always did; the answer
        session on the next question."""
        self.stop()
        if self.session is not None:
            self.session.start()

    def stop(self) -> None:
        """Both sessions stopped, and everything they were told cleared: what
        the last actions did, the questions waiting for a yes, the parties
        either process held and the records admitted, a request asked about,
        and which process was given the list, so the next is given all of
        it. A Codex session's history is what it was told, and goes too."""
        for s in (self.answers, self.session, self.quick):
            if s is not None:
                s.stop()
        self.results, self.asked, self.last_answer, self.unclear, self.asking = "", {}, None, None, False
        self.question = None
        self.zone, self.zone_question = None, None      # last_zone stays: a zone's name, the window's default
        self.seen, self.seen_for, self.passages = set(), None, []
        self.heard, self.heard_for = set(), None
        self.sent = self.told = self.answer_sent = self.answer_told = None
        self.refreshed = set()

    def due(self) -> bool:
        """Whether a session is full enough to renew (#261, slice E): a warm
        one that measured RENEW_AT of its tier's input at its last turn. Never
        while a question waits for its answer, a name asked about, an action
        asked to be done again, or a session's own question back (asks_back()):
        the renewal waits for the answer. Never with Ask switched off."""
        if self.unclear is not None or self.zone_question is not None or self.asked or self.asking \
                or not flag_on(self.ws):
            return False                            # switched off: nothing is started, renewed or not
        return any(getattr(s, "remembers", False) and getattr(s, "full", lambda: False)()
                   for s in (self.session, self.answers, self.quick) if s is not None)

    def renew(self) -> None:
        """Renewal by size, after a completed exchange: both sessions
        replaced together through reset(), which clears all that stop()
        clears, and started again at once, so the next request finds them
        warm. Nothing is carried over: not the results, the questions
        waiting, the parties either process held (`seen`, `heard`), the
        records or a summary of any of it, so a renewal can never carry material
        across a wall. Each new process is told only that the conversation
        was refreshed (`<refreshed/>`), so a follow-up that leans on what went
        is asked about, or finds its records again."""
        answering = self.answers is not None and self.answers.alive()
        self.reset()
        if answering:
            self.answers.start()
        self.refreshed = {"command", "answer"} if answering else {"command"}

    def named_outside(self, a: dict, names):
        """What the request named, apart from the new project's or thread's own name (#345). The proposed name must be
        in the request word for word (any case, on word boundaries); it is taken out, and only what is left names a
        party, a project or a zone. A party or a project spoken right up against the name, or over it, is not read as
        named, since the session may have split one name in two. An Outside, or None when the request cannot be read
        plainly, which asks and writes nothing."""
        name = a.get("name") if isinstance(a, dict) and a.get("verb") in ("new-project", "new-thread") else None
        if not isinstance(name, str) or not name.strip() or not self.heard_text:
            return None
        text = self.heard_text
        pattern = re.compile(r"(?<!\w)%s(?!\w)" % re.escape(name.strip()), re.I)
        span = pattern.search(text)
        if span is None:
            return None
        try:
            sc = scope_lib()
            lib = sc.lib(self.ws)
            rest = sc.mentions(self.ws, pattern.sub(" ", text), names, self.ctx, lib, answer=None)
            full = sc.mentions(self.ws, text, names, self.ctx, lib, answer=None)
        except Exception:
            return None
        if rest.question or full.question:
            return None
        apart = set()                               # what the full request names away from the name, with a word between
        for start, end, _, means in full.heard:
            gap = text[end:span.start()] if end <= span.start() else text[span.end():start] if start >= span.end() else None
            if gap is not None and re.search(r"\w", gap):
                apart.update(means)
        entries = [e for e in rest.entries if e in apart]
        zones = [z for z in names if sc.zone_named(pattern.sub(" ", text), z)]
        if len(zones) > 1:
            return None
        zone = zones[0] if zones else self.window_zone
        if zone is None:
            held = {e.zone for e in entries if e.zone}
            zone = held.pop() if len(held) == 1 else None
        return Outside(entries, zone, text)

    def how_said(self, pa, item: dict) -> List[str]:
        """The lines in which scaffold.py asks how a name is said, from page_action.py's check-name; none when the name
        says it (or a form was given). Nothing is written (#345)."""
        req = {"verb": "check-name", "kind": "project" if item["verb"] == "new-project" else "thread"}
        req.update({k: v for k, v in item.items() if k != "verb"})
        out, _, _ = pa.perform(self.ws, req, pa.ops_lib(self.ws), via="ask")
        return [l.strip() for l in str(out.get("say") or "").splitlines()[1:] if l.strip()] if out.get("ok") else []

    def name_refused(self, pa, item: dict) -> str:
        """scaffold.py's own refusal of the name a new project or thread would have, in its words, or "" when it
        will do (#345): page_action.py's check-name, which writes nothing. The same check the page's dialog runs."""
        req = {"verb": "check-name", "kind": "project" if item["verb"] == "new-project" else "thread"}
        req.update({k: v for k, v in item.items() if k != "verb"})
        out, _, why = pa.perform(self.ws, req, pa.ops_lib(self.ws), via="ask")
        return "" if out.get("ok") else (why or out.get("say") or "that name will not do")

    def undo_choice(self, pa, item: dict) -> Optional[dict]:
        """An Undo for the project or thread just made (#345): a button that runs page_action.py's `undo`, as the
        page's toast does. Only while the creation is the zone's last commit, which is what scaffold.py's undo
        requires; None otherwise, and nothing is offered that would be refused."""
        made = ("New project %s (%s)%s" % (item["name"], item["party"],
                                            ", first thread %s" % item["thread"] if item.get("thread") else "")
                if item["verb"] == "new-project" else "%s: new thread %s" % (item["project"], item["name"]))
        try:
            zone = pa.zone_dir(self.ws, item["zone"])
            _, subject = pa.git(zone, "log", "-1", "--format=%s")
            code, head = pa.git(zone, "rev-parse", "--short", "HEAD")
        except Exception:
            return None
        if code != 0 or subject.strip() != made:
            return None
        if pa.git(zone, "status", "--porcelain", "--untracked-files=no")[1].strip():
            return None                     # a hub left uncommitted: scaffold.py's undo would refuse
        return {"label": "Undo", "act": {"verb": "undo", "zone": item["zone"], "commit": head.strip()}}

    def wall(self) -> str:
        """System/rules.md's sentence for a wall that held something back, as
        operations.py holds it (#172): this file keeps no copy of its own."""
        said = page_action().wall_refusal(self.ws)
        if not said:
            raise Bad("a wall held records back, and this workspace's operations.py has no sentence to say so")
        return said

    def revive(self) -> bool:
        """Start a warm session that is not running: never replace a live one.
        True when it started one."""
        s = self.session
        if s is None or not s.remembers or s.alive():
            return False
        s.start()
        return True

    def carry_out(self, say: str, do: list, names, usage=None) -> dict:
        if do and not flag_on(self.ws):             # switched off while the session was answering
            return off()
        pa = page_action()
        done, launch, ok = [], [], True
        acted = []                  # each request run, with its reply, for the page to move the row at once (#344)
        desk = None
        asked, questions = {}, []
        needs, choices = None, []
        for a in do:
            try:
                kind, item = proposal(a, names, self.ws, self.named_outside(a, names))
            except Needs as e:                      # one more answer, then it is made; until then nothing is written (#345)
                needs = needs or e
                continue
            except Bad as e:
                done.append("Refused: %s" % e)
                ok = False
                continue
            if item.get("verb") in ("new-project", "new-thread"):
                # Before anything is written: a party walled from one either process holds is refused here, never
                # made and then noticed (#345). The request's own names reset at a wall before it was sent, so
                # this only holds when that did not: fail closed.
                if self.crosses({item["zone"]}):
                    try:
                        done.append(self.wall())             # the rule's sentence alone
                    except Bad as e:
                        done.append("Refused: %s" % e)
                    ok = False
                    continue
            if item.get("verb") == "new-project":    # a place not there yet: the zone it is in is what the session heard
                self.hear({item["zone"]})
            elif a.get("project") is not None:      # its place goes back to the session in <last-results>
                self.hear({a["zone"]})
            if kind == "launch":
                desk = desk_ready(self.ws) if desk is None else desk
                if desk:
                    item["dk"] = 1           # the app opens cmux through the desk, the session started
                elif item.get("agent"):      # without the desk, cmux opens the folder and starts nothing
                    done.append("Refused: cmux starts an assistant only through the cmux extra's desk")
                    ok = False
                    continue
                launch.append(item)
                done.append(opening(item))
                continue
            same = canon(item)
            if a.get("again") is True and same in self.asked:
                item["confirm"] = self.asked[same]  # the user said yes to the question about it
            if item["verb"] in ("new-project", "new-thread") and not item.get("spoken"):
                how = self.how_said(pa, item)        # a name that does not say how it is said: asked, not made without it
                if how:
                    if how[0].startswith(item["name"]):
                        needs = needs or Needs("How is %s said? Say the words it is heard as, such as \"fourth quarter "
                                               "planning\" for Q4 Planning." % item["name"], [])
                    else:
                        done.append("Refused: " + " ".join(how) + " Make it in a session, with its spoken form.")
                        ok = False
                    continue
            if item["verb"] in ("new-project", "new-thread"):
                no = self.name_refused(pa, item)     # scaffold.py's own words for a name that will not do, before anything is made
                if no:
                    pa.audit(item, False, no, via="ask")
                    done.append("Refused: " + no)
                    ok = False
                    continue
            out, logged, why = pa.perform(self.ws, item, pa.ops_lib(self.ws), via="ask")
            good = bool(out.get("ok"))
            if good and item["verb"] in ("new-project", "new-thread"):
                undo = self.undo_choice(pa, item)
                choices += [undo] if undo else []
            if good and not out.get("again") and out.get("state") != "running":
                # Its own op, so the page never takes this reply for the answer to a click of its own in the zone (#344)
                acted.append({"request": dict({k: v for k, v in item.items() if k not in ("confirm", "op")},
                                              op="ask-" + secrets.token_hex(8)), "reply": out})
            said = why or out.get("say") or ""       # a refusal in its own words, as before the record
            pa.audit(item, good, logged or said, via="ask")
            if out.get("again"):                    # done already: asked, not done again
                asked[same] = out["again"]
                questions.append(out["say"])
                done.append(out["say"])
            elif good or said == pa.wall_refusal(self.ws):
                done.append(said)                   # a wall's refusal is the rule's sentence, with nothing added (#172)
            else:
                done.append("Refused: " + said)
            ok = ok and good
        self.asked = asked
        self.results = "\n".join(done)             # not the question: it may name parties a wall keeps apart
        if questions and len(questions) == len(do):
            say = questions[0]                      # what the session said it did did not happen: the question did
        if needs:                                   # asked, with the request kept to be answered, as a name that fits two is
            if needs.keep:
                self.unclear = self.heard_text[-MAX_REQUEST:]
                self.question = self.question or self.unclear
            self.asking = False
            return {"kind": "clarify", "say": needs.question, "done": done, "launch": launch, "ok": ok, "acted": acted,
                    "choices": needs.choices,
                    "usage": {k: (usage or {}).get(k) for k in ("input_tokens", "output_tokens", "cache_read_input_tokens")}}
        return {"kind": "command", "say": say, "done": done, "launch": launch, "ok": ok, "acted": acted,
                "choices": choices, "usage": {k: (usage or {}).get(k) for k in ("input_tokens", "output_tokens", "cache_read_input_tokens")}}


def zone_colour(ws: Path, zone: str) -> str:
    """A zone's colour from Settings › Zones, one of cmux's sixteen names as
    page_action.py checks them, or "" for none: the zone's button takes it (#317)."""
    zones = prefs().read(ws).get("zones")
    given = zones.get(zone) if isinstance(zones, dict) else None
    colour = given.get("color") if isinstance(given, dict) else None
    named = {c.lower(): c for c in getattr(page_action(), "ZONE_COLOURS", ())}
    return named.get(colour.lower(), "") if isinstance(colour, str) else ""


def canon(item: dict) -> str:
    """A request as the record would recognise it again, for matching a yes to
    the question it answers: everything it carries but its own ids."""
    return json.dumps({k: v for k, v in item.items() if k not in ("op", "confirm")}, sort_keys=True, ensure_ascii=False)


def off() -> dict:
    return {"kind": "command", "say": "Ask is off. Switch it on in Settings, under Menu bar, Answer in the Ask box.",
            "done": [], "launch": [], "ok": False}


def reply(say: str, kind: str = "command") -> dict:
    """A reply that did nothing: the line protocol's final line (#261), `kind` always set."""
    return {"kind": kind, "say": say, "done": [], "launch": [], "ok": True}


def clarify(question: str) -> dict:
    """One question about a name or a scope, asked before anything is read or done."""
    return reply(question, "clarify")


# The tags a message is built from: a record's own text never opens or closes one,
# with a space after its "<" or before its "/" either.
_TAGS = re.compile(r"<\s*(?=/?\s*(?:records?|request|earlier-request|workspace|names|today|last-results|last-answer|correction"
                   r"|refreshed|you|zone)\b)", re.I)
# Characters that show nothing: a tag with one inside it still reads as the tag.
_UNSEEN = re.compile("[\u00ad\u034f\u180e\u200b-\u200f\u2060-\u2064\ufeff]")


def inert(text: str) -> str:
    """A record's text, unable to open or close a tag of the message: folded
    first (NFKC, so a full-width "＜" or letter is the plain one), with the
    characters that show nothing taken out, then every "<" that starts a
    tag's name written as "&lt;"."""
    return _TAGS.sub("&lt;", _UNSEEN.sub("", unicodedata.normalize("NFKC", text)))


def attr(value: str) -> str:
    return str(value).replace("&", "&amp;").replace('"', "&quot;").replace("<", "&lt;")


# ---------------------------------------------------------------- the server


def sock_path(ws: Path) -> Path:
    """One server per workspace, its socket in the jobs folder."""
    return agent().jobs_dir() / ("ask-%s.sock" % hashlib.sha1(str(ws).encode("utf-8")).hexdigest()[:8])


def log(line: str) -> None:
    try:
        folder = agent().jobs_dir()
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / "ask.log"
        agent().rotate(path)
        with path.open("a", encoding="utf-8") as f:
            f.write("%s  %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), line))
    except (OSError, Bad):
        pass


def stop_said(conn) -> Optional[bool]:
    """What came in on a request's connection while it ran: None when the
    client has gone, else whether it said STOP."""
    try:
        data = conn.recv(4096)
    except OSError:
        data = b""
    if not data:
        return None
    said = False
    for line in data.splitlines():
        try:
            msg = json.loads(line.decode("utf-8", "replace"))
        except ValueError:
            continue
        said = said or (isinstance(msg, dict) and msg.get("stop") is True)
    return said


def request_line(conn) -> bytes:
    """The request, its first line. Read a byte at a time, so a STOP sent
    straight after it stays on the connection for the turn to hear."""
    got = bytearray()
    while len(got) < 64 * 1024:
        b = conn.recv(1)
        if not b or b == b"\n":
            break
        got += b
    return bytes(got)


def log_line(request: str, out: dict) -> str:
    """ask.log's line for one request: the op, the kind of reply, whether a
    wall reset ran, whether the sessions were renewed after it, how it ended when not well (`stopped` by Stop, `capped`
    by Ask's cap, `not ok` otherwise), the milliseconds and the tokens. No request or answer
    text, since an answer carries what the records say, unless LOG_TEXT is 1."""
    if out.get("stopped"):
        how = " stopped"                    # by Stop, which is not a failure (#283)
    elif out.get("capped"):
        how = " capped"                     # by Ask's own cap, and nothing was asked (#282)
    else:
        how = "" if out.get("ok", True) else " not ok"
    line = "ask %s%s%s%s %d ms %s" % (out.get("kind", "-"), " reset" if out.get("reset") else "",
                                      " refreshed" if out.get("refreshed") else "",
                                      how, out.get("ms", 0), json.dumps(out.get("usage", {})))
    if os.environ.get(LOG_TEXT) == "1":
        line += "  %s  ->  %s %s" % (json.dumps(request[:200], ensure_ascii=False),
                                     json.dumps(out.get("say", ""), ensure_ascii=False),
                                     json.dumps(out.get("done", []), ensure_ascii=False))
    return line


def send(conn, out: dict) -> None:
    """The answer, to a client that may have gone: a closed or stuck
    connection costs that answer, never the server."""
    try:
        conn.settimeout(SEND_TIMEOUT)
        conn.sendall((json.dumps(out, ensure_ascii=False) + "\n").encode("utf-8"))
    except OSError:
        pass


def serve(ws: Path) -> None:
    """The server, unless another holds the workspace's lock: then it has
    started, or is on its way out, and this one leaves its socket alone."""
    path = sock_path(ws)
    path.parent.mkdir(parents=True, exist_ok=True)
    pa = page_action()
    with contextlib.ExitStack() as stack:
        try:
            stack.enter_context(pa.held(path.with_suffix(".lock").name, wait=SERVE_WAIT))
        except pa.Refused:
            return
        serve_locked(ws, path)


def serve_locked(ws: Path, path: Path) -> None:
    have = [p for p in os.environ.get("PATH", "").split(os.pathsep) if p]
    os.environ["PATH"] = os.pathsep.join(have + [os.path.expanduser(p) for p in EXTRA_PATH if os.path.expanduser(p) not in have])
    # Every process started from here is the app's background session: marked,
    # so the hooks stay quiet, and out of reach of the cmux tab or the session
    # this server may have been started from.
    os.environ[MARKER] = "ask"
    for k in [k for k in os.environ if k == "CLAUDECODE" or k.startswith("CMUX_")]:
        del os.environ[k]
    if path.exists():                           # a server that died without taking it away
        path.unlink()
    srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    old = os.umask(0o077)
    try:
        srv.bind(str(path))
    finally:
        os.umask(old)
    mine = path.stat().st_ino
    srv.listen(8)
    asker = Asker(ws)
    last = time.time()
    leased = None                               # when the app last sent `keep`
    kept = False                                # whether a dead session is started again
    try:
        while True:
            if leased is not None:
                if time.time() - leased > LEASE:   # the app has gone without a word
                    log("lease lapsed; stopped")
                    break
            elif time.time() - last >= CLEAR_AFTER:
                break
            if kept and asker.session is not None and asker.session.started and not asker.session.alive():
                # Once between keeps: a CLI that dies as it starts is not started
                # again every tick, and the app's next keep tries again.
                kept = False
                try:
                    if asker.revive():
                        log("session restarted")
                except Bad as e:
                    log("session not restarted: %s" % e)
            srv.settimeout(TICK if leased is not None else IDLE_TICK)
            try:
                conn, _ = srv.accept()
            except socket.timeout:
                continue
            last = time.time()
            with conn:
                conn.settimeout(5)
                try:
                    msg = json.loads(request_line(conn).decode("utf-8", "replace") or "{}")
                except (ValueError, OSError):
                    continue
                if not isinstance(msg, dict):
                    continue
                conn.settimeout(None)
                op, t0 = msg.get("op"), time.time()
                try:
                    if op == "ask":
                        # This connection only: its progress lines, and its STOP heard mid-turn.
                        if asker.session is None and flag_on(ws):
                            asker.session = session_for(ws)
                        if asker.session is not None:
                            asker.session.watch = conn
                        asker.progress = lambda text, c=conn: send(c, {"progress": str(text)})
                        try:
                            zone = msg.get("zone") if isinstance(msg.get("zone"), str) and msg.get("zone") else None
                            out = asker.ask(str(msg.get("text", ""))) if zone is None else \
                                asker.ask(str(msg.get("text", "")), zone=zone, picked=msg.get("picked") is True)
                        finally:
                            asker.progress = lambda text: None
                            if asker.session is not None:
                                asker.session.watch = None
                    elif op == "warm":
                        if asker.session is None:
                            asker.session = session_for(ws)
                        asker.session.ready()
                        out = {"say": "Ready."}
                    elif op == "keep":
                        if asker.session is None:
                            asker.session = session_for(ws)
                        leased, kept = time.time(), True
                        before = asker.session.started
                        if asker.revive() and before:
                            log("session restarted")
                        out = {"say": "Kept.", "leased": True}
                    elif op == "reset":
                        asker.reset()
                        out = {"say": "A fresh conversation."}
                    elif op == "status":
                        s = asker.session
                        out = {"pid": os.getpid(), "session": bool(s and s.alive()), "turns": s.turns if s else 0,
                               "age_min": round((time.time() - s.started) / 60) if s and s.alive() else None,
                               "leased": leased is not None}
                    elif op == "stop":
                        path.unlink()
                        send(conn, {"say": "Stopped."})
                        break
                    else:
                        out = {"say": "Unknown op %r." % (op,), "ok": False}
                except Stopped:                         # Asker.ask() has stopped both sessions
                    out = {"kind": "command", "say": STOPPED_AFRESH if asker.afresh else STOPPED, "done": [], "launch": [],
                           "ok": False, "stopped": True}
                except Capped as e:                     # Ask's own limit: said plainly, nothing asked (#282)
                    out = {"kind": "command", "say": str(e), "done": [], "launch": [], "ok": False, "capped": True}
                except Bad as e:
                    out = failing({"say": "That did not work: %s." % e, "done": [], "launch": [], "ok": False, "failed": True},
                                  "ask-failed")
                except Exception as e:  # a bug must still say so, and the server carry on
                    out = failing({"say": "Something went wrong: %s: %s." % (type(e).__name__, e), "done": [], "launch": [],
                                   "ok": False, "failed": True}, "ask-stopped")   # part of an action may have run: no resend
                if out.get("kind") not in KINDS:
                    out["kind"] = "command"
                if op == "ask" and asker.afresh:
                    # A reset ran before the request stopped, was capped or failed:
                    # the app draws its divider all the same (#294), at a wall or a zone (#317).
                    out["reset"] = asker.afresh
                # Renewal by size, after a completed exchange only: said with
                # the reply, done once it is sent, so nobody waits for it. Never
                # after a wall reset, whose sessions are new already.
                try:
                    if op == "ask" and not any(out.get(k) for k in ("stopped", "capped", "failed", "reset")) \
                            and asker.due():
                        out["refreshed"] = True
                except Exception as e:          # a fault here never costs the reply
                    log("renewal not decided: %s: %s" % (type(e).__name__, e))
                out["ms"] = round((time.time() - t0) * 1000)
                if op == "ask":
                    log(log_line(str(msg.get("text", "")), out))
                send(conn, out)
                if out.get("refreshed"):
                    try:
                        asker.renew()
                    except Exception as e:      # the next request starts a session, as after any failure
                        log("session not renewed: %s" % e)
    finally:
        asker.stop()
        srv.close()
        try:
            if path.stat().st_ino == mine:      # never the socket of a server started since
                path.unlink()
        except FileNotFoundError:
            pass


def how_long(seconds: float) -> str:
    """A length of time as page_action.how_long() says it, so the box and the
    page read the same. Said, never printed as a number of seconds."""
    return "%d minutes" % round(seconds / 60) if seconds >= 120 else "%d s" % round(seconds)


@contextlib.contextmanager
def stop_on_interrupt(conn):
    """While a request waits, an interrupt (Ctrl-C, or the app's Stop, which
    sends SIGINT) says STOP on its connection, once, and the wait goes on for
    the final line, which says what stopped. Only the main thread can hear one."""
    if threading.current_thread() is not threading.main_thread():
        yield
        return
    said = []

    def heard(signum, frame):
        if not said:
            said.append(True)
            try:
                conn.sendall(STOP)
            except OSError:
                pass
    old = signal.signal(signal.SIGINT, heard)
    try:
        yield
    finally:
        signal.signal(signal.SIGINT, old)


def failing(out: dict, code: str) -> dict:
    """A failed reply with its row of page_action.py's FAILURES as "plain" (#511): the box says that sentence and its one
    next step, and keeps `say`, the tool's own words, under Details. The reply is otherwise as it was."""
    try:
        out["plain"] = page_action().plain_failure(code)
    except Exception:
        pass                            # no table: the box says what it said before
    return out


def call(ws: Path, op: str, text: str = "", start: bool = True, progress=None, zone: Optional[str] = None,
         picked: bool = False) -> Optional[dict]:
    """One op to the workspace's server, starting it first if asked and needed:
    its final line, each progress line before it handed to `progress`.
    `zone` is the window's, sent with a request (#317)."""
    path = sock_path(ws)
    for attempt in range(100):
        c = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            c.connect(str(path))
            break
        except (FileNotFoundError, ConnectionRefusedError):
            c.close()
            if not start:
                return None
            if attempt == 0:
                subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "--workspace", str(ws), "serve"],
                                 stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                 start_new_session=True)
            time.sleep(0.1)
    else:
        return failing({"say": "The ask server did not start.", "ok": False}, "ask-start")
    reply, heard = None, False
    with c, (stop_on_interrupt(c) if op == "ask" else contextlib.ExitStack()):
        until = time.time() + ASK_WAIT         # the whole wait, however many lines come in it
        try:
            c.settimeout(ASK_WAIT)
            said = dict({"op": op, "text": text}, **({"zone": zone, "picked": picked} if zone else {}))
            c.sendall((json.dumps(said) + "\n").encode("utf-8"))
            lines = c.makefile("rb")
            while reply is None:
                c.settimeout(max(0.05, until - time.time()))
                raw = lines.readline()
                if not raw:
                    break
                try:
                    msg = json.loads(raw.decode("utf-8", "replace"))
                except ValueError:
                    continue
                if isinstance(msg, dict) and "kind" not in msg and isinstance(msg.get("progress"), str):
                    heard = True
                    if progress is not None:
                        progress(msg["progress"])
                    continue
                reply = msg if isinstance(msg, dict) else {}
        except socket.timeout:
            return failing({"say": GAVE_UP % how_long(ASK_WAIT), "ok": False}, "ask-silent")
        except OSError:
            pass
    if reply is None and heard:                 # it was working on it: never asked a second time
        return failing({"say": "The ask server stopped before it answered.", "ok": False, "failed": True}, "ask-stopped")
    if reply is None and start and op != "stop":     # reached a server on its way out
        time.sleep(0.3)
        return call(ws, op, text, start, progress, zone, picked)
    return reply or {}


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="The status app's ask box: a request in plain words, answered and acted on.")
    ap.add_argument("--workspace", required=True)
    ap.add_argument("--json", action="store_true", help="print the answer as JSON lines, each as it comes, for the app")
    ap.add_argument("--list", action="store_true", help="print the workspace list the session is given")
    ap.add_argument("--zone", help="the zone the window answers in (#317): a question names its own, or is answered here")
    ap.add_argument("--picked", action="store_true", help="the user chose --zone for this question, after \"Which zone?\"")
    ap.add_argument("op", nargs="?", choices=("ask", "warm", "keep", "reset", "stop", "status", "serve"))
    ap.add_argument("words", nargs="*")
    args = ap.parse_intermixed_args(argv)       # `ask --zone Work -- the words`, as the app sends it (#317)
    ws = Path(args.workspace).expanduser().resolve()
    if not (ws / "System" / "rules.md").is_file() or not (ws / "Zones").is_dir():
        out = {"say": "Not a Garrick workspace.", "ok": False}
    elif args.list:
        print(render(scan(ws)))
        return 0
    elif args.op == "serve":
        serve(ws)
        return 0
    elif args.op == "keep" and not flag_on(ws):
        try:
            call(ws, "stop", start=False)       # switched off: the app's next keep frees the process
        except Bad:
            pass
        out = off()
    elif args.op in ("ask", "warm") and not flag_on(ws):
        out = off()
    elif args.op in ("ask", "warm", "keep") and cannot():
        out = {"say": cannot(), "ok": False}
    else:
        try:
            if args.op == "ask":
                text = " ".join(args.words).strip()
                said = (lambda line: print(json.dumps({"progress": line}, ensure_ascii=False), flush=True)) if args.json else None
                out = call(ws, "ask", text, progress=said, zone=args.zone, picked=args.picked) if text \
                    else {"say": "Ask what?", "ok": False}
            elif args.op in ("warm", "keep", "reset", "status"):
                out = call(ws, args.op, start=args.op in ("warm", "keep")) or {"say": "Not running."}
            elif args.op == "stop":
                out = call(ws, "stop", start=False) or {"say": "Not running."}
            else:
                ap.print_usage()
                return 2
        except Bad as e:
            out = failing({"say": "That did not work: %s." % e, "ok": False}, "ask-failed")
    if args.json or args.op == "status":
        if out.get("kind") not in KINDS:
            out["kind"] = "command"                 # the final line always says what it is
        print(json.dumps(out, ensure_ascii=False))
    else:
        print(out.get("say", ""))
        for m in out.get("done", []):
            print("  " + m)
        if out.get("refill"):                       # the question to send again (#294): shown, never sent
            print("  " + out["refill"])
    return 0 if out.get("ok", True) else 1


if __name__ == "__main__":
    sys.exit(main())
