#!/usr/bin/env python3
"""live.py: the read helper of the Garrick App (0.88.0). The line protocol, version 1.

`extras/status/live.py`. One Python process, standard library only. The app starts it as a child and talks to it over its
standard input and output. The helper ends when its input closes. It has no command line for a user, no socket, no lock, no
state file and no log file. It never writes a file, except through the three duties below, and only when the app asks. Diagnostics go to standard error only.

## Transport

- One JSON object per line, UTF-8, ended by a line feed. No line holds a raw line feed (JSON escapes it). The helper writes
  ASCII only (a character outside it as a `\\uXXXX` escape), which is valid UTF-8; the app reads either.
- Standard output carries protocol lines and nothing else. A last line with no line feed is a message cut short by a kill:
  the app drops it.
- A line from the app longer than 4 MiB is refused with the error `too-long`; the helper reads on.
- The protocol version is the integer `1`. It is equal or it is refused: there is no "compatible".

## What the helper never does

It never loads `status.py` (0.98.0: its readers are `status_reads.py`, `status_rows.py` and `context_lines.py`, beside it), never opens a socket and never writes a file of its own. Three duties are the one
exception (0.93.1): the outbox replay, the check's kept result and the release check, which status.py's entry also runs (no page is built since 0.98.0).
Each has an owner in `duties.py`, beside this file, that needs no page build, and the helper runs them only when the app sends
`duties` (below), never on its own. One thing else it does start (0.92.0): the `context`
document, built only while the app names it in `draws`, runs `System/tools/history.py dry-run` (read only, a plan, 15 s at most, 60 s for a
build) for each long note the queue asks about. The plans are kept across builds by the note's path, size and modification time, so
a note that did not change is not planned again. For the one rule of a lock it loads the jobs extra's `job.py`, as the page
does, where that extra is installed. It imports the core readers (`view.py`, `view_menu.py`,
`view_todo.py`, `view_jobs.py`, `view_app.py`, and since 0.90.0 `view_work.py`, `view_sessions.py`, `view_launchers.py`,
`view_inbox.py`, `view_waiting.py` and, since 0.92.0, `view_context.py`) from the workspace's `System/tools`, else from the folder beside the extra,
else from the clone's template, as the status extra finds them.

## App to helper

Every message has a string `type`.

1. `hello`, always first:
   `{"type":"hello","protocol":1,"workspace":"/abs/workspace","jobs":"/abs/jobs-folder"}`.
   `workspace` is the workspace's absolute path. `jobs` is optional: the jobs folder; without it the helper uses the
   environment variable `GARRICK_JOBS_DIR`, else this Mac's default folder, as the status extra does. A message of another type
   before `hello` gets the fatal error `no-hello`. A second `hello` gets the error `bad-hello` and is ignored.
2. `inputs`: the facts only the app knows. Each is an argument to a reader; the helper never reads them from the Mac.
   `{"type":"inputs","sessions":{"/abs/folder":"idle"|"working"},"launchers":["finder","cmux"],"why":{"claude":"Not installed on this computer"},"waiting":[{...}],"drive":false,"warning":{"on":false,"why":[]}}`.
   `sessions` is the open sessions as the app finds them (the cmux extra's tabs, once a minute), as `{resolved folder: state}`, or `null` for no
   cmux extra. `launchers` is the keys of the apps that will work on this Mac, in the order the page offers them. `drive` says
   the desk can act here; an app of 0.96.0 sends none, and the helper then judges it itself by the page's own rule (`status.desk_ready`:
   the cmux extra is installed and finds cmux), so the desk's controls need no page (0.96.0, P6c). `why` is the reason each launcher that will not work gives (0.90.0), as `{key: reason}`; `waiting` is the
   rows the app's once-a-minute watch calls waiting (0.90.0), each an object with an `id`, at most 200. `draws` (0.90.0) names the documents the app draws; one not named is not built, and none is built until it is named (absent: every one but `context` and `settings`, which only a list that names them gets, 0.92.0 and 0.93.0). A document is built when it is newly named; the same list again builds nothing. `warning` is the Status warning (the red dot) as the app judges it, or `null` for no dot; the helper
   uses it only when it cannot judge for itself.
   A field that is present replaces the value the helper holds; a field that is absent keeps it. Before the first `inputs`
   the helper holds `sessions` null, `launchers` empty, `drive` its own judgment and `warning` null. A field of the wrong shape is
   refused with the error `bad-input` naming the field, and the other fields still apply. A change gives the menu document
   a new generation.
3. `wake`: `{"type":"wake"}`. The Mac woke. Every document is read again and sent, changed or not.
4. `reread`: `{"type":"reread","documents":["menu","todo"]}`. The named documents (all of them, when `documents` is absent)
   are read again and sent, changed or not. This is the app's Refresh.

5. `duties` (0.93.1): `{"type":"duties","run":["outbox","check","release"]}`. Run the named duties of `duties.py` once each, in a
   thread, and answer with a `duties` line. `run` absent means all three; a name that is not one is left out. `tidy` (0.97.0) is a
   fourth, run only where the request also says `"asked":true`, which the app sends for a person's Refresh alone; without it, `tidy` is left out. The app
   builds no page (0.97.0): it sends it at its launch of the helper, at Refresh and hourly, and for the outbox alone when the `outbox` document changes. An app
   of before 0.97.0 sent it at its launch of the helper and at each page build it made. One request runs at
   a time: one that comes while another runs is answered `{"type":"duties","busy":true,"kept":true,"ran":{}}` and is kept: its duties run once
   after the running one, together with any other kept request, and answer with a `duties` line of their own (0.94.0). When the app
   quits, the helper finishes the run it has begun, so that a replay is never cut part-way, starts none that was only kept, and writes
   no answer.

Any other `type` gets the error `unknown-message`. A line that is not a JSON object gets the error `bad-line`. Neither ends
the helper.

## Helper to app

1. `hello`, the answer, always the first line on success:
   `{"type":"hello","protocol":1,"identity":"<32 hex digits>","pid":1234}`.
   `identity` is random, new for each start of the helper.
2. `doc`, a document:
   `{"type":"doc","name":"menu","identity":"<the start's identity>","generation":3,"built":"2026-11-22T09:00:00","body":{...}}`.
   `generation` rises by one for each document of that `name` the helper sends under that identity, from `1`. `built` is the
   helper's own local time. `body` is the document.
3. `duties` (0.93.1), the answer to a request: `{"type":"duties","ran":{"outbox":{...},"check":{...},"release":{...}}}`, what each
   duty returned (`duties.run`); `{"type":"duties","busy":true,"kept":true,"ran":{}}` when another request was running. A duty another runner
   holds (the nightly job's run of status.py, or a second app) answers `{"busy":true}` inside `ran`. On a disk that refuses file locks no
   duty runs and each answers `{"no-lock":true}`; the helper also sends the error `no-lock`, once for each run.
4. `error`: `{"type":"error","code":"...","message":"...","fatal":false}`, with other fields where a code says so. The
   message is a plain sentence: no path, no trace.

After `hello`, the helper sends every document, each at generation 1. Then it sends a document when its body differs
from the last body it sent under that name, except after `wake` and `reread`, which always send. A build that fails sends
the error `build-failed` with the field `document`, and no document: the app keeps what it holds, and the helper tries
again at the next trigger.

## The documents

| Name | Body | From |
|---|---|---|
| `menu` | The menu bar icon's document: `api`, `trouble`, `launchers`, `intake`, `zones`; each record with the fields of `view_menu.FIELDS` | `view.menu_reader().menu(root, sessions, launchers, drive, warning)` |
| `todo` | The Todo tab's document: `api`, `today`, `zones`, and `badge` and `unread` (0.117.0), the Dock icon's counts by zone and the place that takes a zone's away; each record with the fields of `view_todo.FIELDS` | `view_todo.tab(root, today)`, `today` from the helper's clock |
| `jobs` | `{"api":1,"files":[[name,size,mtime]...],"beats":[BEAT...],"locks":{"<job>":LOCK},"warning":WARNING}`: the jobs folder's files, the heartbeats and the lock of each job, as `view_jobs` reads them, and the Status warning by `view_status.verdict` (`null` when it could not be judged) | `view.jobs_reader()`, `view.status_reader()` |
| `check` | `{"api":1,"kept":null}` or `{"api":1,"kept":{"workspace":"...","at":...,"result":{...}}}`: the check's kept result as written; and `yours`, `{"errors":n,"warnings":n}` without what stands in Context's closed line, or `null` (#970) | `view.app_reader().kept_check(System/generated/status.check.json)` |
| `work` | Your work and the threads by zone (0.90.0): `api`, `today`, `rows`, `zones`, `left`; each record with the fields of `view_work.FIELDS`, plus optional `effort` and `checks` on live rows with the preview on | `view_work.document(root, today, sessions, drive)` |
| `sessions` | Which sessions are open, and on which row (0.90.0): `api`, `cmux`, `desk`, `open`, `rows` | `view_sessions.document(root, sessions, drive)` |
| `launchers` | Which apps a row can be opened in, and why one cannot (0.90.0): `api`, `installed`, `launchers` | `view_launchers.document(inputs.launchers, inputs.why)` |
| `inbox` | The inbox rows (0.90.0): `api`, `count`, `places`, `text`, `zones`, `act`, `button`, `phrase`, `said`, `run` | `view_inbox.document(root, now, jobs)` |
| `waiting` | The sessions that wait on the user, and the inbox's row (0.90.0): `api`, `rows`, `needs`, `left`, `lead`, `count` | `view_waiting.document(inputs.waiting, now, inbox)` |
| `context` | The Context queue's questions (0.92.0): `api`, `today`, `readable`, `scopes`, `left`, and since 0.97.0 the card's lower part, `lines`, `kept`, `kepthelp`, `tidied`, `overrides`, `wallgo` (`left` is then empty), and since 0.106.0 `state`, `missing` and `look` (#969), and since 0.107.0 `small`, the closed line's rows (#970), and since 0.108.0 `changed`, the places with a question that waits for the check (#947), and since 0.109.0 `copies`, the draft copies to settle (#994); each record with the fields of `view_context.FIELDS`. Built only when the app names it in `draws`: an app that does not name it, or sends no `draws`, never gets it. `readable` false says the queue could not be read (no extra, a failed build), which is not an empty queue | `view_context.document(root, today, source)`, the source being `finding_queue.build_document` over the kept check result |
| `settings` | What Settings shows (0.93.0), one document for all eight sections: `api`, `desk_agent`, `launchers`, `default`, `zones`, `graph`, `graph_place`, `flags`, `release`, `usage_counts`, `walls`, `notifications`, `channels`, `memory`, `machine`, `read_guard`, `remote`, and since 0.107.0 `tidy` (#970). Each is a field of `view_settings.read`; a part that cannot be read is left empty or `null`, as that module says, and never filled with a made-up value. Built only when the app names it in `draws`: an app that does not name it, or sends no `draws`, never gets it. A change under `System/` builds it again; this computer's role (`machine.json`, in the home folder), the assistants' hook settings and the remote service's state do not trigger a build, so the app sends `reread` for `settings` after one of its own saves | `view.settings(root, extras, jobs)`, the jobs being this Mac's launchd agents as the page reads them |
| `tabs` | The window's tab row (0.95.0): `api`, `tabs` (each `{t, l}`: overview, todo where there is a list, status, questions where the Context tab has a place, guide), `add` (each zone's places for a new Todo line, as the page's + dialog offers them) `outbox` (this machine keeps an outbox: the app draws its Todo once the `todo` document says `outboxRead`), `role` (the head's words for this machine's role, "" for solo) and `questions` (the menu's Context counts, as the page gives them, or `null` with no Context tab). Built only when the app names it in `draws`. A note, a setting or the check's kept result builds it again | the page's own functions, in `status_reads.py` since 0.98.0 (`todo_lists`, `questions_data` over the kept check result, `add_projects`, `machine_role`), loaded and never run as a build |
| `outbox` | The zones' outbox folders (0.97.0): `api`, `requests` (each `[zone, file, size, mtime_ns]`, at most 500). Built only when the app names it in `draws`. The app asks for the outbox duty when it changes, since it builds no page that would run it | the folders `Zones/<Zone>/Inbox/.outbox/`, listed |
| `explore` | Explore's own page (0.95.0, P5): `api`, `page` (whether `System/generated/explore.html` is there) and `modified` (its time, in nanoseconds, or `null`). The app's Explore window and graph card take a newer page when this changes, not when the status page loads |
| `status` | What the Status tab shows (0.93.1): `api`, `readable`, `now`, `warning`, `jobs`, `calls`, `check`, `repos`, `wikis`, `left`; each part as `view_status.document` says. A part that cannot be read is empty or `null`, never made up; `readable` false says the document could not be built. Built only when the app names it in `draws`: an app that does not name it, or sends no `draws`, never gets it. The watch does not build it: the app sends `reread` for `status` when it shows the tab, when the jobs or the check change, and once a minute while the tab is shown, as it does for `settings` | `view_status.document(root, jobs, now, agents, holder, agent, model, explain, plain)`, the model being `view.build(only=("repos", "wikis"))` |

What `trouble` in `menu` says is the core's verdict (`view_status.verdict`): a job is critical, the kept check found errors
or failed, or the assistant refused a call today. The helper reads the jobs folder, this Mac's launchd agents folder and the
check's kept result for it, and sends it as the field `warning` of the `jobs` document, so the page and the app use one rule.
The `warning` the app passes in `inputs` is used only when the verdict cannot be read.

The facts the app passes in, never read by the helper: `sessions` and `launchers`. `drive` is the helper's own judgment
(the page's `DK`) unless the app sends one (0.96.0, P6c).

## Ordering: the rule the app applies

The app holds one current `identity` and, for each document name, the generation it applied.

- `hello` answer received: the identity becomes the new one, and every held generation is forgotten. What the app shows
  stays on screen until a document of the new identity replaces it.
- A `doc` is applied only if its `identity` is the current one and its `generation` is higher than the one held for its
  `name`. Otherwise it is dropped.

So a late older document is dropped, a document of an earlier start is dropped, and a restarted helper's first documents
(generation 1, a new identity) are applied. `live.accepts(held, doc)` is the reference.

## What makes the helper read again

| Fact | Source | Reads |
|---|---|---|
| A file that is no note, in a zone (0.113.0) | Some documents count or list every file: the delete warnings' file counts (`tabs`) and the files not committed (`waiting`, `tabs`). So such a file starts a build of those two alone, when it appears, goes or is renamed, and at its first write after a git change. A later write starts none. A note (`.md`), anything in an `Inbox/`, a folder, `.gitignore`, `.gitattributes`, `.example.json`, `.obsidian/app.json` and what a note or inbox link points at count as a note | `waiting`, `tabs` |
| Notes, `Todo.md`, settings | File events on `Zones/`, `Wikis/` and `System/`, except `System/generated/`. Of a `.git` folder only `HEAD`, `index`, `packed-refs`, `config` and `refs/` (0.107.0): not its locks, its logs or its file monitor's cookies | `menu`, `todo`, `work`, `sessions`, `inbox`, `waiting`, `context`, `tabs`, and `settings` for a path under `System/` |
| The queue's own files (0.92.0) | `System/generated/status-later.json`, `status-answers.json`, `status-tidy.json`, watched by name, and the Nurture records in `System/generated/nurture/`, watched as a folder | `context` |
| The inbox run's kept state | `System/generated/status-inbox.json`, watched by that name | `inbox`, `waiting` |
| The check's kept result | `System/generated/status.check.json`, watched by that name | `check`, `menu`, `context`, `tabs`, `waiting`, `settings`, `work` |
| The home server's sign of life (#931) | `System/generated/server-sign.json`, watched by that name: the sync brings it to a laptop copy | `waiting`, `tabs` |
| Explore's page | `System/generated/explore.html`, watched by that name | `explore` |
| Jobs, their runs | The jobs folder, outside the workspace, except the app's own `garrick-app-menu.json` | `jobs`, `menu`, `inbox`, `waiting`, plus `work` for `effort.jsonl` |
| Sessions, launchers, desk, warning | `inputs` from the app, which knows what is installed and what is open (0.90.0: no file event stands for them) | `menu`, and `work` and `sessions` for sessions and desk, `launchers` for launchers, `waiting` for the minute watch's rows |
| What is late | Midnight, by the helper's own timer in local time | everything, sent if changed |
| The Mac woke | `wake` from the app | everything, always sent |

A burst of events (a wrap, a `git gc`) gives one build at a time and at most one a second, and the last change is never
lost. Since 0.113.0 the pause after a build that file events started grows with what it cost (ten times its time, one second
at least, fifteen at most), so that many edited notes cannot hold a core. A message from the app (`inputs`, `reread`, `wake`)
and midnight wait for the one second alone, and a change after a quiet time is read at once. The helper uses file events through CoreServices where it can, and polls the watched folders once a second where it
cannot.

For tests only: the environment variable `GARRICK_LIVE_NOW` (`2026-11-22T23:59:58`) sets the helper's clock. The clock then
runs on from that time at real speed. `GARRICK_LIVE_WATCH=poll` makes the helper poll. `GARRICK_LIVE_SLOW_WRITE=1` writes each
line in four parts with a pause between them, so that a test can kill the helper in the middle of a line.
The app starts the helper with an environment of its own that holds none of these three, so a setting in a user's session cannot move the day the helper judges by.

## Errors

| Code | Fatal | When |
|---|---|---|
| `protocol-mismatch` | yes, exit 3 | The `hello`'s `protocol` is not 1. The message names both versions, and carries `app` and `helper`. The workspace was not read |
| `no-hello` | yes, exit 2 | The first message was not `hello`, or the `hello` had no usable `workspace` |
| `no-readers` | yes, exit 2 | The core readers (`view.py` and the readers beside it) are missing or too old, as in a half finished update |
| `bad-hello` | no | A second `hello` |
| `bad-line` | no | A line that is not a JSON object |
| `too-long` | no | A line over 4 MiB |
| `unknown-message` | no | A `type` the helper does not know |
| `bad-input` | no | A field of `inputs` of the wrong shape; the field is named |
| `build-failed` | no | A document could not be built; its name is in `document` |
| `no-lock` | no | A run of the duties found a disk that refuses file locks (0.94.0): no duty ran |

## How the helper ends

When its input closes, the helper finishes the run of the duties it has begun, if one is in flight (0.94.0), then stops and exits with 0, and writes nothing after. A fatal error is written, then the
helper exits with the code in the table. If the helper is killed, the app sees its output close; a line with no line
feed is dropped. The app starts a new helper: a new identity, and its first documents are applied.
"""
from __future__ import annotations

import collections
import ctypes
import ctypes.util
import datetime as dt
import hashlib
import importlib.util
import inspect
import json
import os
import queue
import re
import secrets
import stat
import sys
import threading
import time
import traceback
import types
import unicodedata
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Optional, Set, Tuple

sys.dont_write_bytecode = True

PROTOCOL = 1
DOCUMENTS = ("menu", "todo", "jobs", "check", "work", "sessions", "launchers", "inbox", "waiting")
NAMED_ONLY = ("context", "settings", "status", "tabs", "explore", "outbox")      # 0.92.0, 0.93.0, 0.93.1, 0.95.0, 0.97.0: built only when the app names it in `draws`; an app that never names it (and `draws` absent) gets none
OUTBOX_FOLDER = ("Inbox", ".outbox")      # outbox.FOLDER: a zone's drop folder for the requests of a roaming machine (#612)
OUTBOX_MOST = 500                         # the request files the `outbox` document lists at most
ALL = DOCUMENTS + NAMED_ONLY
MAX_LINE = 4 * 1024 * 1024          # a line from the app longer than this is refused
LINE_QUEUE = 4                      # lines read and not yet handled: the reader waits, and the pipe pushes back
MIN_GAP = 1.0                       # at most one build pass a second
MAX_GAP = 15.0                      # the longest pause after an expensive pass that file events started (0.113.0, D10)
PAUSE_FACTOR = 10.0                 # the pause is this many times what that pass took: rebuilding holds at most about a tenth of a core
# What in a zone is read beside notes, by name: the worked example's marker, and what git reads to say which files are not committed.
READ_NAMES = (".example.json", ".gitignore", ".gitattributes", ".git")
FILE_KINDS = ("waiting", "tabs")    # the documents that count or list every file of a zone, notes or not (0.113.0, D9)
MOST_REMEMBERED = 200000            # the files and folders the watch remembers, before it starts again
DEBOUNCE = 0.05                     # a burst of events settles before the pass
TICK = 1.0                          # the poll of the watched trees, and the probe of what exists
CHECK_NAME = ("System", "generated", "status.check.json")
INBOX_NAME = ("System", "generated", "status-inbox.json")       # the last background run of Process the Inbox: watched by name (0.90.0)
EXPLORE_NAME = ("System", "generated", "explore.html")       # Explore's page, which explore.py writes: watched by name (0.95.0, P5)
STEPS_NAME = ("System", "generated", "first-steps.json")            # what was recorded of the first steps (#959): watched by name
SIGN_NAME = ("System", "generated", "server-sign.json")            # the home server's sign of life, which the sync brings to a laptop copy (#931): watched by name
KEPT_NAMES = (CHECK_NAME, INBOX_NAME, EXPLORE_NAME, STEPS_NAME, SIGN_NAME)
# What the Context queue is made of besides notes and the kept check (0.92.0, C1): the page's own files of what is put off, what the night
# could not work in and what it tidied, and the Nurture records, a file a day. Watched by name, or by the folder, and read by `context` alone.
QUEUE_NAMES = (("System", "generated", "status-later.json"), ("System", "generated", "status-answers.json"), ("System", "generated", "status-tidy.json"))
NURTURE_DIR = ("System", "generated", "nurture")
MAX_WAITING = 200                   # the rows of the app's minute watch one `inputs` message may carry
APP_REPORT = "garrick-app-menu.json"     # what the app leaves in the jobs folder each time it fills its menu: not a change the helper reports
APP_REPORTS = (APP_REPORT, ".dat.nosync")      # it, and the names it has while the app's safe save writes it (0.107.0, A4)
# The parts of the view model that `waiting` and `tabs` are made of (view.PARTS without `graph` and `wikis`), built once a pass (0.107.0, A4).
MODEL_PARTS = ("work", "inbox", "system", "todo", "questions", "repos", "example")
# What counts as a change in a repository's own folder: where it stands (HEAD), what is staged (index), its branches and tags, and its config (a remote, a hooks path). Its locks,
# its logs, its objects and its file monitor's cookies come and go with every git command, and no document reads them (0.107.0, A4).
GIT_FILES = ("HEAD", "index", "packed-refs", "config")
GIT_ASIDE = ("objects", "logs", "hooks", "info", "lfs", "fsmonitor--daemon")      # the folders beside them that hold no change
EXIT_NO_HELLO, EXIT_MISMATCH = 2, 3
DUTY_QUIT_WAIT = 330.0                 # seconds: a run in flight is finished at a quit, and the longest is the check's own 300 s limit, with a margin
DUTY_NAMES = ("outbox", "check", "release")      # duties.py's owners of what a page build does in passing (0.93.1)
ASKED_DUTIES = ("tidy",)                          # run only when the request says `asked`: a person's Refresh (0.97.0, decision 5)
WATCHED = ("Zones", "Wikis", "System")
STATES = ("idle", "working")
WHY = ("job-critical", "check-errors", "check-failed", "refused-today")


# --------------------------------------------------------------------------- the rule the app applies

class Held:
    """What the app holds: the current start's identity, the generation applied for each document, and the documents. This is
    the reference for the rule in the protocol's text; the app's own code does the same."""

    def __init__(self):
        self.identity: Optional[str] = None
        self.generations: Dict[str, int] = {}
        self.docs: Dict[str, dict] = {}

    def start(self, identity: str) -> None:
        """The answer to `hello`: a new start replaces everything from the old one. What is on screen stays until a document of
        the new identity replaces it."""
        self.identity = identity
        self.generations = {}

    def accepts(self, doc: dict) -> bool:
        return (isinstance(doc, dict) and doc.get("type") == "doc" and self.identity is not None
                and doc.get("identity") == self.identity and type(doc.get("generation")) is int
                and doc["generation"] > self.generations.get(doc.get("name"), 0))

    def apply(self, doc: dict) -> bool:
        """Apply a document if it is newer than the one held for its name; True when it was applied."""
        if not self.accepts(doc):
            return False
        self.generations[doc["name"]] = doc["generation"]
        self.docs[doc["name"]] = doc["body"]
        return True


def accepts(held: Held, doc: dict) -> bool:
    return held.accepts(doc)


# --------------------------------------------------------------------------- the clock

class Clock:
    """Local time. `GARRICK_LIVE_NOW` (tests only) sets where it starts; it then runs on at real speed."""

    def __init__(self, start: Optional[str] = None):
        self._base = None
        if start:
            try:
                self._base = dt.datetime.fromisoformat(start)
            except ValueError:
                self._base = None
        self._mono = time.monotonic()

    def now(self) -> dt.datetime:
        if self._base is None:
            return dt.datetime.now()
        return self._base + dt.timedelta(seconds=time.monotonic() - self._mono)

    def today(self) -> dt.date:
        return self.now().date()


# --------------------------------------------------------------------------- output

class Emitter:
    """Writes protocol lines to standard output, one lock, one line at a time. Nothing else is ever written there."""

    def __init__(self, fd: int = 1, slow: bool = False):
        self.fd, self.lock, self.slow = fd, threading.Lock(), slow

    def send(self, message: dict) -> None:
        data = (json.dumps(message, ensure_ascii=True, separators=(",", ":"), default=str) + "\n").encode("ascii")
        with self.lock:
            view, step = memoryview(data), (max(1, len(data) // 4) if self.slow else len(data))
            while view:
                n = os.write(self.fd, view[:step])
                view = view[n:]
                if self.slow and view:
                    time.sleep(0.4)        # tests only: a wide window to kill the helper in the middle of a line


def say(text: str) -> None:
    """A diagnostic: standard error only."""
    try:
        sys.stderr.write("live: %s\n" % text)
        sys.stderr.flush()
    except (OSError, ValueError):
        pass


# --------------------------------------------------------------------------- the readers

class Readers:
    """The core readers, loaded from the workspace's own System/tools, else beside the extra, else the clone's template."""

    def __init__(self, ws: Path):
        here = Path(__file__).resolve().parent
        homes = [ws / "System" / "tools", here.parent / "tools", here.parent.parent / "template" / "System" / "tools"]
        self.view = None
        for tools in homes:
            src = tools / "view.py"
            if not src.is_file():
                continue
            spec = importlib.util.spec_from_file_location("garrick_view_live", str(src))
            mod = importlib.util.module_from_spec(spec)
            sys.modules["garrick_view_live"] = mod
            try:
                spec.loader.exec_module(mod)
            except BaseException:
                sys.modules.pop("garrick_view_live", None)
                continue
            if all(hasattr(mod, n) for n in ("menu_reader", "jobs_reader", "app_reader", "status_reader", "_todo")):
                self.view = mod
                break
        if self.view is None:
            raise FileNotFoundError("view.py")
        self.menu = self.view.menu_reader()
        self.todo = self.view._todo()
        self.jobs = self.view.jobs_reader()
        self.app = self.view.app_reader()
        self.status = self.view.status_reader()
        for name in ("work", "sessions", "launchers", "inbox", "waiting", "context"):      # 0.90.0: a workspace whose view.py has none builds no such document
            make = getattr(self.view, name + "_reader", None)
            setattr(self, name, make() if callable(make) else None)


class Inputs:
    """What only the app knows. The helper holds it and passes it on as arguments; it never reads it from the Mac."""

    def __init__(self):
        self.sessions: Optional[Dict[str, str]] = None
        self.launchers: List[str] = []
        self.why: Dict[str, Optional[str]] = {}
        self.waiting: List[dict] = []
        self.drive: Optional[bool] = None     # None: the helper judges it (0.96.0, P6c); a bool the app sent wins
        self.warning: Optional[dict] = None
        self.draws: Optional[List[str]] = None      # the documents the app draws (0.90.0); None: every one. A document not drawn is not built.

    def update(self, message: dict) -> List[str]:
        """Apply the fields of an `inputs` message; the names of the fields that were refused."""
        bad = []
        if "sessions" in message:
            s = message["sessions"]
            if s is None or (isinstance(s, dict) and all(isinstance(k, str) and v in STATES for k, v in s.items())):
                self.sessions = dict(s) if s else s
            else:
                bad.append("sessions")
        if "launchers" in message:
            v = message["launchers"]
            if isinstance(v, list) and all(isinstance(x, str) for x in v):
                self.launchers = list(v)
            else:
                bad.append("launchers")
        if "why" in message:
            v = message["why"]
            if isinstance(v, dict) and all(isinstance(k, str) and (x is None or isinstance(x, str)) for k, x in v.items()):
                self.why = dict(v)
            else:
                bad.append("why")
        if "waiting" in message:
            v = message["waiting"]
            if isinstance(v, list) and len(v) <= MAX_WAITING and all(isinstance(x, dict) and x.get("id") is not None for x in v):
                self.waiting = [dict(x) for x in v]
            else:
                bad.append("waiting")
        if "drive" in message:
            if isinstance(message["drive"], bool):
                self.drive = message["drive"]
            else:
                bad.append("drive")
        if "draws" in message:
            v = message["draws"]
            if isinstance(v, list) and all(isinstance(x, str) and x in ALL for x in v):
                self.draws = list(v)
            else:
                bad.append("draws")
        if "warning" in message:
            w = message["warning"]
            if w is None or (isinstance(w, dict) and isinstance(w.get("on"), bool) and isinstance(w.get("why"), list)
                             and all(x in WHY for x in w["why"])):
                self.warning = {"on": w["on"], "why": list(w["why"])} if w else None
            else:
                bad.append("warning")
        return bad


def jobs_folder(given: Optional[str]) -> Path:
    if given:
        return Path(given)
    set_to = os.environ.get("GARRICK_JOBS_DIR")
    if set_to:
        return Path(set_to).expanduser()
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Logs" / "garrick-jobs"
    return Path.home() / ".local" / "state" / "garrick-jobs"


class Builder:
    """Builds the four documents. Reads; never writes."""

    def __init__(self, ws: Path, jobs: Path, readers: Readers, inputs: Inputs, clock: Clock):
        self.ws, self.jobs, self.readers, self.inputs, self.clock = ws, jobs, readers, inputs, clock
        self._holder = False
        self.plans: dict = {}       # the Context queue's long-note plans across builds, by path, size and mtime (0.92.0)
        self.passes = 0             # the build pass under way: what needs attention is built once in it for `waiting` and `tabs` (L8)
        self._trouble: Optional[tuple] = None
        self._model: Optional[tuple] = None         # the view model of the pass under way, shared the same way (0.107.0, A4)
        self.troubles_built = 0     # how often `status.attention` ran, for the tests (L8)

    def build(self, name: str) -> dict:
        return getattr(self, "_" + name)()

    def holder(self):
        """The jobs extra's own lock rule (`job.holder`), where the extra is installed, as the page loads it: a run whose job.py
        lives holds its lock whatever the time on it says. None where it is not there or does not load."""
        if self._holder is False:
            self._holder = None
            here = Path(__file__).resolve().parent
            for folder in (self.ws / "System" / "jobs", here.parent / "jobs"):
                if (folder / "agent.py").is_file():
                    sys.path.insert(0, str(folder))
                    try:
                        import job  # noqa: F401
                        self._holder = getattr(job, "holder", None)
                    except Exception:
                        self._holder = None
                    break
        return self._holder

    def extra(self) -> bool:
        """Whether the jobs extra is installed, where the page looks for it (its agent.py): the refusal count reads the ledger only then."""
        here = Path(__file__).resolve().parent
        return any((f / "agent.py").is_file() for f in (self.ws / "System" / "jobs", here.parent / "jobs"))

    def verdict(self) -> Optional[dict]:
        """The Status warning, by the core's one rule (`view_status.verdict`), read from the jobs folder, this Mac's launchd agents
        folder and the check's kept result; None when it cannot be read."""
        agents = Path.home() / "Library" / "LaunchAgents"
        try:
            return self.readers.status.verdict(self.ws, self.jobs, self.clock.now(), agents, self.holder(), self.extra())
        except Exception:
            say("could not judge the jobs: %s" % traceback.format_exc())
            return None

    def drive(self) -> bool:
        """Whether the desk can act here: what the app said, else the page's own rule (`DK`: the cmux extra is installed and finds
        cmux, `status_reads.desk_ready`), read beside this file (0.96.0, P6c). A fault is False: no desk control."""
        if self.inputs.drive is not None:
            return self.inputs.drive
        try:
            return bool(self.reads().desk_ready())
        except Exception:
            return False

    def _menu(self) -> dict:
        i = self.inputs
        warning = self.verdict()
        return self.readers.menu.menu(self.ws, sessions=i.sessions, launchers=i.launchers, drive=self.drive(),
                                      warning=warning if warning is not None else i.warning)

    def _todo(self) -> dict:
        doc = self.readers.todo.tab(self.ws, today=self.clock.today())
        try:
            self.outbox_parts(doc)
        except Exception:
            say("could not read the outbox's requests: %s" % traceback.format_exc())       # no `outboxRead`: the app's Todo pane says the outbox could not be read
        return doc

    def outbox_parts(self, doc: dict) -> None:
        """What the page's Todo tab adds on a machine that keeps an outbox (0.96.0, P6d), from the page's own reads (`status.machine_role`,
        `outbox.pending_marks`, `outbox.held_requests`): on a roaming machine each line's tick or untick still waiting for the server (`waits`),
        and on a roaming machine or the server the requests the server held, each with what was asked, the line as it was and the lines that
        read nearest to it now (`held`). `outboxRead` says they were read, so the app may draw such a machine's Todo. Read only."""
        status = self.reads()
        role = status.machine_role(self.ws)
        if role in ("server", "roaming"):
            ob = status.outbox_mod()
            for z in doc.get("zones", []):
                waits = ob.pending_marks(self.ws, z["zone"]) if role == "roaming" else {}
                nexts = ob.pending_next(self.ws, z["zone"]) if role == "roaming" else {}
                for row in [r for g in z.get("groups", []) for r in g.get("rows", [])] + list(z.get("done", [])):
                    row["waits"], row["waitsNext"] = waits.get(row.get("key"), ""), nexts.get(row.get("key"), "")
                held = [dict(h, role=role) for h in ob.held_requests(self.ws, z["zone"])]
                if held:
                    z["held"] = held
        doc["outboxRead"] = True

    def _jobs(self) -> dict:
        folder, files = self.jobs, []
        try:
            for entry in sorted(os.scandir(folder), key=lambda e: e.name)[:2000]:
                try:
                    st = entry.stat()
                except OSError:
                    continue
                if entry.is_file() and entry.name != APP_REPORT:     # the app's own note of what it drew is no job's file
                    files.append([entry.name, st.st_size, int(st.st_mtime)])
        except OSError:
            pass
        beats = self.readers.jobs.heartbeats(folder)
        locks = {b["name"]: self.readers.jobs.lock(folder / (str(b["name"]) + ".lock")) for b in beats}
        return {"api": 1, "files": files, "beats": beats, "locks": locks, "warning": self.verdict()}

    def _check(self) -> dict:
        kept, yours = self.readers.app.kept_check(self.ws.joinpath(*CHECK_NAME)), None
        rule = getattr(self.readers.status, "yours", None)          # a core of before 0.107.0 has none: the app then says the check's own counts
        if rule is not None and isinstance(kept, dict) and isinstance(kept.get("result"), dict):
            mine = rule(self.ws, kept["result"])
            yours = {k: mine.get(k) or 0 for k in ("errors", "warnings")}
        return {"api": 1, "kept": kept, "yours": yours}

    def _work(self) -> dict:
        i = self.inputs
        today = self.clock.today()
        doc = self.readers.work.document(self.ws, today=today, sessions=i.sessions, desk=self.drive())
        try:                                    # the Start here card's steps (#959); a core with none leaves the card as it was
            doc["steps"] = self.readers.view.first_steps(self.ws)
        except Exception:
            doc.pop("steps", None)
        try:                                    # and whether "Set up Garrick" was done (#1065): a core with none gives none, and the card has no line for it
            doc["setup"] = self.readers.view.set_up(self.ws)
        except Exception:
            doc.pop("setup", None)
        try:
            if not self.readers.view.settings(self.ws, only=("flags",))["flags"].get("effort"):
                return doc
        except (AttributeError, KeyError, TypeError):     # an older core with no preview flags
            return doc
        try:
            effort = beside("effort")
            figures = effort.recorded(self.jobs / effort.STORE, today)
            singles = effort.single_threads(self.ws) if figures else {}
        except Exception:
            say("recorded time and cost could not be read")
            figures, singles = {}, {}
        try:
            status = self.reads()
            errors = status.explained_errors(kept_result(status, self.ws, self.clock.now()))
        except Exception:
            say("the last check's findings could not be read")
            errors = {}
        for row in doc["rows"]:
            project = (row["zone"], row["project"])
            thread = singles.get(project, "") if row["note"] == row.get("hub") else row["thread"]
            label = figures.get((*project, thread))
            if label:
                row["effort"] = label
            if errors:
                folder = Path(row["note"]).parent.as_posix() + "/"
                checks = [e["what"] + " " + e["fix"] for e in status.errors_in(errors, folder, row["note"] == row.get("hub"))]
                if checks:
                    row["checks"] = checks
        return doc

    def _sessions(self) -> dict:
        i = self.inputs
        return self.readers.sessions.document(self.ws, i.sessions, self.drive())

    def _launchers(self) -> dict:
        i = self.inputs
        return self.readers.launchers.document(i.launchers, i.why)

    def _inbox(self) -> dict:
        return self.readers.inbox.document(self.ws, now=self.clock.now(), jobs=self.jobs)

    def _waiting(self) -> dict:
        doc = self.readers.waiting.document(self.inputs.waiting, self.clock.now(), inbox=self._inbox())
        whole = self.page_needs()
        if whole is not None:          # 0.96.0, P6a: every row the page's card has, so nothing is left to the page
            seen = [r for r in whole["all"] if not r["nz"] or r["nz"] == whole["view"]]
            n = len(doc.get("rows") or []) + len(seen)
            doc = dict(doc, all=whole["all"], zones=whole["zones"], view=whole["view"], left=[], count=n, lead=self.readers.waiting.lead_said(n))
        return doc

    def page_needs(self) -> Optional[dict]:
        """*Waiting on you now* whole (0.96.0, P6a): what the page's card listed from its records, built by `status_rows.py` (`attention`,
        `needs_you`, `followup_entries`, `question_needs`, loaded beside this file) from the check's kept result, never a run of the check. Each
        row is sent as its data reads (`status_rows.row_said`, 0.98.0, P7i), with the request each button sends; no HTML is drawn or read. None on
        any fault: the app then keeps what it holds."""
        try:
            status = self.reads()
            if not hasattr(status, "attention"):
                return None
            ws, now = self.ws, self.clock.now()
            today = now.date()
            link = status.Links(ws)
            model = self.model(status, today)
            C = kept_result(status, ws, now)
            attn, detail, _, _ = self.trouble(status, now, C, model, link)
            lists = status.todo_lists(ws, link, today, model)
            needs = status.needs_you(attn, lists, today, detail, True, status.followup_entries(ws, lists, link, today)) \
                + status.question_needs(ws, today, model)
            zones = tuple(status.threads(ws, model))
            view = ("Work" if "Work" in zones else zones[0]) if zones else None
            return {"all": [status.row_said(n, zones) for n in needs], "zones": list(zones), "view": view}
        except Exception:
            say("could not read the rows of Waiting on you now: %s" % traceback.format_exc())
            return None

    def model(self, status, today):
        """The view model `waiting` and `tabs` are both made of, built once in a build pass (0.107.0, A4), as `trouble` is, and without the
        parts neither shows: the graph, which reads every note, and the wikis."""
        kept = self._model
        if self.passes and kept is not None and kept[0] == (self.passes, today):      # outside a pass (a test's own call) it is built anew
            return kept[1]
        got = status.view_model(self.ws, MODEL_PARTS, today)
        self._model = ((self.passes, today), got)
        return got

    def trouble(self, status, now, C, model, link):
        """What needs attention, as the page lists it (`status.attention`), with the jobs and the calls it was read from. Read only.
        Built once in a build pass (L8, 0.97.0): `waiting` and `tabs` both ask in the same pass, and the second takes the first's."""
        if self.passes and self._trouble is not None and self._trouble[0] == self.passes:      # outside a pass (a test's own call) it is built anew
            return self._trouble[1]
        got = self._trouble_now(status, now, C, model, link)
        self._trouble = (self.passes, got)
        return got

    def _trouble_now(self, status, now, C, model, link):
        self.troubles_built += 1
        agent = getattr(self, "status_agent", None) or status.load_agent(self.ws)
        self.status_agent = agent
        sched = status.launchd_jobs()
        J, L = status.jobs(self.jobs, now, sched), status.ledger(agent, self.jobs, now, sched)
        attn, detail = status.attention(self.ws, now, C, J, L, status.inboxes(self.ws, model), status.repos(self.ws, model), link)
        return attn, detail, J, L

    def badges(self, status, now, C, model, link, lists, questions: bool) -> Dict[str, dict]:
        """Each tab's one badge, as the page draws it (0.96.0, P6b): on Todo the late actions of the zone the list opens on, on Status the
        troubles that show on a card that tab holds (critical when one failed), counted by the page's own rule (#711). The Overview, the Context
        tab (the count of one place, which the app draws itself) and the Guide carry none. `b` is the number, `w` its words, `c` critical."""
        out: Dict[str, dict] = {}
        late_by = {z["zone"]: z["late"] for z in lists}
        late = late_by.get("Work" if "Work" in late_by else next(iter(late_by), ""), 0)
        if late:
            out["todo"] = {"b": str(late), "w": "%d%s" % (late, " action is late" if late == 1 else " actions are late"), "c": True}
        attn, _, J, L = self.trouble(status, now, C, model, link)
        troubled = [(k, "repos" if isinstance(h, dict) or h.startswith("https://") else "waiting-now" if h.startswith("file:") else h.lstrip("#"), t)
                    for k, t, h in attn]
        on_context = questions               # the Checks card sits under the findings it explains (#443): then its trouble is no item of Status
        ids = {"repos", "wikis"} | ({"jobs"} if J else set()) | ({"calls"} if L else set()) | (set() if on_context else {"checks"})
        on_status = [t for t in troubled if t[1] in ids]
        if on_status:
            n = len(on_status)
            out["status"] = {"b": str(n), "w": "%d%s" % (n, " thing needs attention" if n == 1 else " things need attention"),
                             "c": any(t[0] == "critical" for t in on_status)}
        return out

    def _context(self) -> dict:
        """The Context queue's questions (0.92.0, C1). The core's reader names the document; the questions are the status extra's, built
        from the page's own functions, so the extra and its readers (`status_reads.py`, 0.98.0) load here and nowhere else. The kept check result is read, and the
        check is never run. Any fault is the document that says the queue cannot be read, never an empty one."""
        reader = self.readers.context
        if reader is None:
            return {"api": 1, "today": self.clock.today().isoformat(), "readable": False, "scopes": [], "left": [], "lines": [], "kept": [],
                    "kepthelp": {"text": "", "details": ""}, "tidied": [], "overrides": [], "wallgo": "", "changed": [], "copies": []}
        return reader.document(self.ws, self.clock.today(), source=self.context_source)

    def _settings(self) -> dict:
        """What Settings shows (0.93.0, S1), as the core's `view_settings.read` reads it: the choices, the notices, the channels, the
        fade settings, the walls, the read guard, remote access, this computer's role. The reads are the page's own and write nothing.
        This Mac's launchd agents are read for the notice rows, as the page reads them, through the folder the helper's HOME names."""
        jobs = {}
        try:
            jobs = self.reads().launchd_jobs()
        except Exception:
            jobs = {}
        doc = self.readers.view.settings(self.ws, Path(__file__).resolve().parent, jobs)
        # G3 (#872), extras-0980's one hunk here: the extras rows of Settings › About, from extra_manifest.py beside the core reader.
        # It reads files and the check's kept result; it runs no command. No reader, or one that trips: no rows, never a fault.
        try:
            spec = importlib.util.spec_from_file_location("garrick_extra_manifest_live",
                                                          str(Path(self.readers.view.__file__).parent / "extra_manifest.py"))
            manifests = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(manifests)
            doc["extras"] = manifests.settings_rows(self.ws)
        except Exception:
            doc["extras"] = []
        return doc

    def _status(self) -> dict:
        """What the Status tab shows (0.93.1, T1): the jobs, the assistant's calls, the check, the repositories and the wikis, as the core's `view_status.document` reads
        them. The jobs extra's agent module (the caps and the ledger's reader), the page's explanation of an error finding and its plain words for a title are
        the page's own (in `status_reads.py` since 0.98.0), loaded here and nowhere else. A fault is the document that says it cannot be read, never an empty one."""
        reader = self.readers.status
        if reader is None or not hasattr(reader, "document"):
            return {"api": 1, "readable": False, "left": ["jobs", "calls", "check", "repositories", "wikis"]}
        status = self.reads()
        ws = self.ws

        def explain(finding):
            said = status.explained(finding)
            return dict(said, fixed_by=status.nurture_fix(ws, finding)) if said else None
        unreadable = {"api": 1, "readable": False, "left": ["jobs", "calls", "check", "repositories", "wikis"]}
        # What the page's explanation kept from an earlier build is dropped here, by the helper itself (0.95.0, L6), so *Fix* follows what Nurture knows
        # now whatever reader the workspace has; `fresh` is passed only to a reader that takes it. The reader is called inside the `try`: a fault in a
        # reader of an older release (one that does not know an argument) is the document that says it cannot be read, never the last one kept on screen.
        status._NURTURE.pop(ws, None)
        try:
            model = self.readers.view.build(ws, only=("repos", "wikis"))
            more = {"drifted": status.drifted(ws)} if hasattr(reader, "drift_rows") else {}      # a reader of this release; an older one draws no drift
            agent = getattr(self, "status_agent", None) or status.load_agent(ws)          # loaded once: each load puts the jobs folder on `sys.path` again
            self.status_agent = agent
            if "fresh" in inspect.signature(reader.document).parameters:
                more["fresh"] = lambda: status._NURTURE.pop(ws, None)
            return reader.document(ws, self.jobs, self.clock.now(), Path.home() / "Library" / "LaunchAgents", self.holder(), agent, model, explain,
                                   status.plain_title, **more)
        except Exception:                                # a fault in what is read, or in the reader, is the document that says it cannot be read
            traceback.print_exc(file=sys.stderr)
            return unreadable

    def _tabs(self) -> dict:
        """The window's tab row (0.95.0, P1): which tabs there are, in the page's order and with its words, the places a new Todo line can
        go in each zone, and whether this machine keeps an outbox (a roaming or server machine, whose Todo the app draws once the outbox is read). Each is
        decided by the page's own functions, loaded here and never run as a build, so the app needs no page to turn its tabs on. Each tab
        carries its badge (0.96.0, P6b: `badges`); a tab with no `b` key had its badge left to the page, because they could not be read."""
        status = self.reads()
        ws, now = self.ws, self.clock.now()
        today = now.date()
        link = status.Links(ws)
        model = self.model(status, today)
        lists = status.todo_lists(ws, link, today, model)
        kept = kept_result(status, ws, now)     # the kept result: the check never runs here
        qdata = status.questions_data(ws, kept, today, link)
        questions = qdata is not None
        tabs = [{"t": "overview", "l": "Overview"}] + ([{"t": "todo", "l": "Todo"}] if lists else []) + [{"t": "status", "l": "Status"}] \
            + ([{"t": "questions", "l": "Context"}] if questions else []) + [{"t": "guide", "l": "Guide"}]
        try:
            marks = self.badges(status, now, kept, model, link, lists, bool(qdata))
        except Exception:
            say("could not read the tabs' badges: %s" % traceback.format_exc())
            marks = None               # the page's badges stand, while one is loaded
        for t in tabs:
            if marks is not None:
                t.update(marks.get(t["t"], {"b": "", "w": "", "c": False}))
        T = status.threads(ws, model)
        projects = status.add_projects(T)
        add = {}
        for z in lists:          # the + dialog's tree of each zone the list shows (add_tree): a project, then each of its threads; "No thread" is no place
            rows = sorted(projects.get(z["zone"], []), key=lambda r: (bool(r["parked"]), r["name"].casefold()))
            add[z["zone"]] = [x for r in rows for x in [r["name"]] + [r["name"] + "/" + t["name"] for t in r["subs"]]]
        # P2: the head's role (the page's header words for a machine that is not solo, "" for solo) and the menu's Context counts (the page's `questions`).
        return {"api": 1, "tabs": tabs, "add": add, "outbox": status.machine_role(ws) != "solo", "role": status.machine_said(ws),
                "questions": status.questions_mod().counts_of(qdata) if qdata else None, "manage": self._manage(status, T, link, today)}

    def _manage(self, status, T: dict, link, today) -> dict:
        """What the six dialogs ask for (0.95.0, P2), as the page's GarrickManageRead, GarrickManageAlike and GarrickManageSounds read it from
        its own data: each zone's projects, headings and parties (`zones`, the page's manage data, for an app that acts), the zones in order,
        the card data (`mg`) of each project and thread that has a card with one, keyed "zone\tproject\tthread" and taken where the page
        takes it (a project's live card before its parked one), and every name Find looks through, in the order its results come (`names`).
        Read only: nothing here writes."""
        zones = status.manage_data(T, status.workspace_context(self.ws), True)["zones"]
        cards: Dict[str, list] = {}
        for zone, data in T.items():
            for rs in (data["rows"], data["parked"]):
                groups: Dict[str, list] = {}
                for r in rs:
                    groups.setdefault(r["project"], []).append(r)
                for project, items in sorted(groups.items(), key=lambda kv: kv[0].casefold()):
                    alone = len(items) == 1 and items[0]["note"] == items[0]["hub"]
                    if not alone and items[0]["hub"]:
                        subs = sorted({r["thread"] for r in items if r["note"] != r["hub"]})
                        kept = data.get("projects", {}).get(project, {})
                        cards.setdefault("%s\t%s\t" % (zone, project), [
                            zone, project, "", kept["files"], status.view_reader(self.ws).open_naming(data["open_links"], set(subs) | {project}),
                            subs, kept["layout"]])
                    for r in items:
                        if r["note"] != r["hub"] and not r.get("held"):
                            cards.setdefault("%s\t%s\t%s" % (zone, project, r["thread"]),
                                             [zone, project, r["thread"], r["files"], r["open"], [], []])
        rank = {"live": 0, "parked": 1, "done": 2}
        items = status.find_items(T, link, False, today)
        names = [{k: it[k] for k in ("n", "k", "p", "z", "s", "sp", "psp") if k in it} for it in items]
        names.sort(key=lambda h: (rank.get(h["s"], 3), find_fold(h["n"]), find_fold(h.get("p") or ""), find_fold(h["z"])))
        return {"zones": zones, "order": list(zones), "cards": cards, "names": names}

    def _outbox(self) -> dict:
        """The zones' outbox folders (0.97.0, P7a): each request file waiting there, by zone, name, size and time. The app asks for the outbox duty
        when this changes, so a server applies a roaming machine's request when it arrives, as the build the helper's change asked for did until
        0.96.0. Reads the folders only; writes nothing."""
        found = []
        zones = self.ws / "Zones"
        try:
            names = sorted(e.name for e in os.scandir(str(zones)) if e.is_dir(follow_symlinks=False))
        except OSError:
            names = []
        for zone in names:
            try:
                for e in sorted(os.scandir(str(zones.joinpath(zone, *OUTBOX_FOLDER))), key=lambda e: e.name):
                    if e.name.endswith(".json") and e.is_file(follow_symlinks=False):
                        st = e.stat(follow_symlinks=False)
                        found.append([zone, e.name, st.st_size, st.st_mtime_ns])
            except OSError:
                continue
        return {"api": 1, "requests": found[:OUTBOX_MOST]}

    def _explore(self) -> dict:
        """Explore's own page (0.95.0, P5): whether it is there and when it was written. The app's Explore window and graph card load a
        newer one when this changes, so they follow the page a build writes, not the status page's load. `stale` (0.96.0, P6f) says a note
        changed after the page was written, or there is no page while a note changed (`notes`, when this helper last saw one change): the app
        then has explore.py write it, unless a build of the status page is coming. Reads one stat; writes nothing."""
        notes = getattr(self, "notes_at", None)
        try:
            st = os.stat(str(self.ws.joinpath(*EXPLORE_NAME)))
        except OSError:
            return {"api": 1, "page": False, "modified": None, "notes": notes, "stale": notes is not None}
        return {"api": 1, "page": True, "modified": st.st_mtime_ns, "notes": notes, "stale": notes is not None and notes > st.st_mtime_ns}

    def context_source(self, root, today):
        here = Path(__file__).resolve().parent
        fq = self.sibling("garrick_live_finding_queue", here / "finding_queue.py")
        doc = fq.build_document(root, self.reads(), self.clock.now(), plans=self.plans)
        # A core of before 0.108.0 beside this extra reads an exact set of fields: it is not handed the one it does not name (#947).
        if "changed" not in getattr(self.readers.context, "FIELDS", {}).get("context", ()):
            doc.pop("changed", None)
        # The same for the draft copies to settle (#994).
        if "copies" in getattr(self.readers.context, "FIELDS", {}).get("context", ()):
            doc["copies"] = self.draft_copies(root)
        else:
            doc.pop("copies", None)
        return doc

    def draft_copies(self, root):
        """The open draft copies of every zone, as the Context tab lists them (#994): names, who made it and what became of the original, and no
        word of a text. Reads only; what cannot be read is left out."""
        out = []
        try:
            nc = self.sibling("garrick_live_note_copies", Path(__file__).resolve().parent / "note_copies.py")
            zones = sorted((z for z in (Path(root) / "Zones").iterdir() if z.is_dir() and not z.is_symlink() and not z.name.startswith(".")), key=lambda z: z.name.lower())
        except Exception:
            return out
        for zone in zones:
            try:
                found = nc.copies(zone)
            except Exception:
                continue
            for rel, _ in found:
                try:
                    out.append(nc.row(zone, rel))
                except Exception:
                    continue
        return out

    def reads(self):
        """What the status extra reads, as one namespace (0.98.0, P7i): `status_reads.py`, the Context card's lines (`context_lines.py`,
        which finding_queue.py reads back) and the rows of Waiting on you now (`status_rows.py`), each loaded beside this file once, by the
        name their own loader gives them, so every reader shares one copy of what they keep. `status.py`, the page, is never loaded."""
        got = getattr(self, "_reads", None)
        if got is None:
            got = types.SimpleNamespace()
            for name in ("status_reads", "context_lines", "status_rows"):
                got.__dict__.update({k: v for k, v in vars(beside(name)).items() if not k.startswith("__")})
            self._reads = got
        return got

    def sibling(self, key: str, path: Path):
        """A module beside this file, loaded once and never run."""
        mod = sys.modules.get(key)
        if mod is None:
            spec = importlib.util.spec_from_file_location(key, str(path))
            mod = importlib.util.module_from_spec(spec)
            sys.modules[key] = mod
            try:
                spec.loader.exec_module(mod)
            except BaseException:
                sys.modules.pop(key, None)
                raise
        return mod


# --------------------------------------------------------------------------- the status extra's readers

def beside(name: str):
    """A module of the status extra beside this file (status_reads.py, status_rows.py, context_lines.py), loaded once for this folder under
    the name the modules give each other (`_beside`), so the helper and the rows share one copy of each. Never run."""
    here = Path(__file__).resolve().parent
    key = "garrick_beside_%s_%s" % (name, hashlib.sha1(str(here).encode("utf-8")).hexdigest()[:12])
    mod = sys.modules.get(key)
    if mod is None:
        spec = importlib.util.spec_from_file_location(key, str(here / (name + ".py")))
        mod = importlib.util.module_from_spec(spec)
        sys.modules[key] = mod
        try:
            spec.loader.exec_module(mod)
        except BaseException:
            sys.modules.pop(key, None)
            raise
    return mod


def kept_result(status, ws: Path, now) -> Optional[dict]:
    """The check's kept result, as a build that does not run the check reads it (`status.check` with `reuse`), here and never run. The page
    names the workspace as its build was given it; a helper or a writer given the same folder by another path (a link, `/var` for
    `/private/var`) reads that result too, and not "no check result yet"."""
    store = status.check_file(ws / "System" / "generated" / "status.html")
    C = status.check(ws, store, 1, now)
    if C and C.get("pending"):
        try:
            said = json.loads(store.read_text(encoding="utf-8")).get("workspace")
            if isinstance(said, str) and said != str(ws) and os.path.samefile(said, ws):
                C = status.check(Path(said), store, 1, now)
        except (OSError, ValueError, AttributeError):
            pass
    return C


def find_fold(s: str) -> str:
    """The page's Find order (its `fold`): `&` said as "and", accents and apostrophes gone, lower case."""
    s = unicodedata.normalize("NFD", str(s).replace("&", " and ")).lower()
    return re.sub("[\u0300-\u036f'\u2018\u2019`]", "", s)


def canon(body) -> str:
    return json.dumps(body, sort_keys=True, ensure_ascii=True, separators=(",", ":"), default=str)


# --------------------------------------------------------------------------- the watch

def ignored(rel: Tuple[str, ...]) -> bool:
    """Whether a path (its parts below the workspace) is left out of the watch: System/generated, but for the check's kept
    result, and what in a `.git` folder is no change (`git_change`)."""
    if rel[:2] == ("System", "generated"):
        return rel not in KEPT_NAMES and rel not in QUEUE_NAMES and rel[:3] != NURTURE_DIR
    return ".git" in rel[:-1] and not git_change(rel[rel.index(".git") + 1:])


def git_change(inside: Tuple[str, ...]) -> bool:
    """Whether a path inside a `.git` folder (its parts below it) can be a change: HEAD, index, packed-refs, or anything in refs/ but
    a lock. A linked worktree and a submodule keep the same files in a folder of their own, below worktrees/ and modules/, and those count
    too. The folders on the way to one count, so that the poll goes into them."""
    if inside[0] in ("worktrees", "modules"):
        for i in range(2, len(inside)):                  # a submodule's name may hold a slash, so its folder may be more than one down
            if inside[i] in GIT_FILES + ("refs", "worktrees", "modules"):
                return git_change(inside[i:])
            if inside[i] in GIT_ASIDE:
                return False
        return not inside[-1].endswith(".lock")
    if inside[0] == "refs":
        return not inside[-1].endswith(".lock")
    return len(inside) == 1 and inside[0] in GIT_FILES


class Classifier:
    """Which documents a changed path concerns.

    In a zone, a file that is no note matters only to what counts or lists files (0.113.0, D9): the classifier remembers, per
    folder, which names it has seen, and which files were written since git last changed, so that a program writing one file again
    and again starts one build and not one a second."""

    def __init__(self, ws: Path, jobs: Path):
        self.ws, self.jobs = Path(os.path.realpath(ws)), Path(os.path.realpath(jobs))
        self.seen: Dict[str, Dict[str, int]] = {}       # a folder -> {name: its inode for a folder, 0 for a file}
        self.written: Set[str] = set()
        self.links: Set[str] = set()                    # what a note's or an inbox's link in a zone points at: read, whatever its name

    def forget(self) -> None:
        """What was remembered is no longer sure (events were dropped, or the watch starts again)."""
        self.seen, self.written = {}, set()

    def scan_links(self, folder: Optional[str] = None) -> None:
        """Note the real paths that links named as notes, or lying in an Inbox, point at, under `folder` (the zones by default)."""
        for here, dirs, files in os.walk(folder or str(self.ws / "Zones")):
            dirs[:] = [d for d in dirs if d not in (".git", "node_modules")]
            inbox = "inbox" in [x.casefold() for x in Path(here).parts[len(self.ws.parts):]]
            for f in files + dirs:
                if (inbox or f.lower().endswith(".md")) and os.path.islink(os.path.join(here, f)):
                    self.links.add(os.path.realpath(os.path.join(here, f)))

    def read_by_name(self, p: str, rel: Tuple[str, ...]) -> bool:
        """Whether a path in a zone is one a document reads the content of, or an Inbox's."""
        name = rel[-1]
        return (name.lower().endswith(".md") or name in READ_NAMES or rel[-2:] == (".obsidian", "app.json")
                or "inbox" in [x.casefold() for x in rel[2:-1]] or p in self.links)

    def zone_change(self, p: str, rel: Tuple[str, ...]) -> Optional[Set[str]]:
        """What a path in a zone concerns: None for what concerns every document a note does; else the set of documents, which is
        empty when nothing a document shows can have changed."""
        if ".git" in rel[:-1]:            # `ignored` has left only what is a change: what was clean may be written again
            self.written = set()
            return None
        if os.path.islink(p) and (rel[-1].lower().endswith(".md") or "inbox" in [x.casefold() for x in rel[2:-1]]):
            self.links.add(os.path.realpath(p))
        if self.read_by_name(p, rel):
            return None
        if len(self.written) + len(self.seen) > MOST_REMEMBERED:
            self.forget()
        folder, name = os.path.dirname(p), os.path.basename(p)
        try:
            st = os.lstat(p)
        except OSError:
            st = None
        ino = st.st_ino if st is not None and stat.S_ISDIR(st.st_mode) else 0
        known = self.seen.get(folder)
        first = known is None
        if first:                       # the first change in this folder: what it held before is unknown, so it counts
            known = {}
            try:
                with os.scandir(folder) as found:
                    for e in found:
                        known[e.name] = e.inode() if e.is_dir(follow_symlinks=False) else 0
            except OSError:
                pass
            self.seen[folder] = known
        was = known.get(name)
        if st is None:
            known.pop(name, None)
            self.written.discard(p)
            if was is None and not first:
                return set()            # made and gone again, as an editor's temporary file is
            if was == 0:
                return set(FILE_KINDS)
            self.under(p)
            return None
        known[name] = ino
        if ino:
            if was == ino and not first and p in self.written:
                return set()
            self.written.add(p)
            self.under(p)
            self.scan_links(p)
            return None
        if not first and was == 0 and p in self.written:
            return set()
        self.written.add(p)
        return set(FILE_KINDS)

    def under(self, path: str) -> None:
        """A folder came, went or was replaced: what was remembered inside it is forgotten."""
        head = path + os.sep
        self.seen = {k: v for k, v in self.seen.items() if k != path and not k.startswith(head)}
        self.written = {k for k in self.written if not k.startswith(head)}

    def kinds(self, path: str) -> Set[str]:
        p = Path(os.path.realpath(path)) if not os.path.isabs(path) else Path(path)
        try:
            rel_jobs = p.relative_to(self.jobs)
            if len(rel_jobs.parts) == 1 and rel_jobs.name.startswith(APP_REPORTS):
                return set()
            return {"jobs", "menu", "inbox", "waiting"} | ({"work"} if rel_jobs.parts == ("effort.jsonl",) else set())
        except ValueError:
            pass
        try:
            rel = p.relative_to(self.ws).parts
        except ValueError:
            return set()
        if not rel or rel[0] not in WATCHED or ignored(rel):
            return set()
        if rel == CHECK_NAME:
            return {"check", "menu", "context", "tabs", "waiting", "settings", "work"}   # the check's errors are a row of Waiting on you now (0.96.0, P6a); Settings' extras rows read it
        if rel == INBOX_NAME:
            return {"inbox", "waiting"}
        if rel == EXPLORE_NAME:
            return {"explore"}
        if rel == SIGN_NAME:
            return {"waiting", "tabs"}
        if rel == STEPS_NAME:
            return {"work"}
        if rel in QUEUE_NAMES or rel[:3] == NURTURE_DIR:
            return {"context"}
        if rel[0] == "Zones" and len(rel) > 2:
            narrow = self.zone_change(str(p), rel)
            if narrow is not None:
                return narrow
        kinds = {"menu", "todo", "work", "sessions", "inbox", "waiting", "context", "tabs"}
        if rel[0] == "Zones" and rel[2:4] == OUTBOX_FOLDER:
            kinds = kinds | {"outbox"}          # a zone's outbox folder: the app asks for the outbox duty when it changes (0.97.0, P7a)
        return kinds | {"settings"} if rel[0] == "System" else kinds       # a choice is kept under System/; a note never changes Settings (0.93.0)


class PollWatcher:
    """The fallback: stat the watched trees once a second and report what changed. Never writes."""

    name = "poll"

    def __init__(self, roots: List[str], callback: Callable[[str], None], skip: Callable[[str], bool], files: Iterable[str] = ()):
        self.roots, self.callback, self.skip, self.files = roots, callback, skip, list(files)
        self._stop = threading.Event()
        self._thread = None
        self._seen = self.scan()

    def scan(self) -> Dict[str, Tuple[int, int]]:
        seen: Dict[str, Tuple[int, int]] = {}
        stack = list(self.roots)
        while stack:
            folder = stack.pop()
            try:
                entries = list(os.scandir(folder))
                seen[folder] = (0, 0)            # that it is there: its time changes with every file in it, one left out of the watch too, and a file is reported by its own path
            except OSError:
                continue
            for e in entries:
                if self.skip(e.path):
                    continue
                try:
                    if e.is_dir(follow_symlinks=False):
                        stack.append(e.path)
                    else:
                        s = e.stat(follow_symlinks=False)
                        seen[e.path] = (s.st_mtime_ns, s.st_size)
                except OSError:
                    continue
        for path in self.files:                  # a file in a folder the walk leaves out, watched by its name
            try:
                s = os.stat(path)
                seen[path] = (s.st_mtime_ns, s.st_size)
            except OSError:
                pass
        return seen

    def poll_once(self) -> List[str]:
        now = self.scan()
        changed = [p for p in set(now) | set(self._seen) if now.get(p) != self._seen.get(p)]
        self._seen = now
        return changed

    def start(self) -> None:
        def run():
            while not self._stop.wait(TICK):
                try:
                    for p in self.poll_once():
                        self.callback(p)
                except Exception:
                    say("poll failed: " + traceback.format_exc(limit=1).strip().splitlines()[-1])
        self._thread = threading.Thread(target=run, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()


class FSEventsWatcher:
    """File events through CoreServices, by ctypes, on a thread of its own. `available()` says whether it can run here; anything
    that goes wrong makes the helper use the PollWatcher instead."""

    name = "fsevents"
    SINCE_NOW = 0xFFFFFFFFFFFFFFFF
    FLAGS = 0x00000002 | 0x00000010          # NoDefer | FileEvents
    MUST_SCAN = 0x00000007                   # MustScanSubDirs | UserDropped | KernelDropped
    UTF8 = 0x08000100

    @staticmethod
    def available() -> bool:
        return sys.platform == "darwin" and bool(ctypes.util.find_library("CoreServices"))

    def __init__(self, roots: List[str], callback: Callable[[str], None], skip: Callable[[str], bool]):
        if not self.available():
            raise OSError("no FSEvents here")
        self.roots, self.callback, self.skip = roots, callback, skip
        self.lost: Optional[Callable[[str], None]] = None       # told of a folder whose events were dropped or coalesced
        self.cf = ctypes.CDLL(ctypes.util.find_library("CoreFoundation"))
        self.cs = ctypes.CDLL(ctypes.util.find_library("CoreServices"))
        cf, cs = self.cf, self.cs
        vp = ctypes.c_void_p
        cf.CFStringCreateWithCString.restype = vp
        cf.CFStringCreateWithCString.argtypes = [vp, ctypes.c_char_p, ctypes.c_uint32]
        cf.CFArrayCreate.restype = vp
        cf.CFArrayCreate.argtypes = [vp, ctypes.POINTER(vp), ctypes.c_long, vp]
        cf.CFRunLoopGetCurrent.restype = vp
        cf.CFRunLoopRun.restype = None
        cf.CFRunLoopStop.argtypes = [vp]
        cf.CFRelease.argtypes = [vp]
        cs.FSEventStreamCreate.restype = vp
        self.cb_type = ctypes.CFUNCTYPE(None, vp, vp, ctypes.c_size_t, vp, ctypes.POINTER(ctypes.c_uint32), ctypes.POINTER(ctypes.c_uint64))
        cs.FSEventStreamCreate.argtypes = [vp, self.cb_type, vp, vp, ctypes.c_uint64, ctypes.c_double, ctypes.c_uint32]
        cs.FSEventStreamScheduleWithRunLoop.argtypes = [vp, vp, vp]
        cs.FSEventStreamStart.argtypes = [vp]
        cs.FSEventStreamStart.restype = ctypes.c_bool
        for n in ("FSEventStreamStop", "FSEventStreamInvalidate", "FSEventStreamRelease"):
            getattr(cs, n).argtypes = [vp]
        self.mode = vp.in_dll(cf, "kCFRunLoopDefaultMode")
        self._cb = self.cb_type(self._on_events)       # kept, so it is never collected while the stream runs
        self._stream = None
        self._loop = None
        self._ready = threading.Event()
        self._error: Optional[str] = None
        self._thread = None

    def _on_events(self, stream, info, count, paths, flags, ids):
        try:
            arr = ctypes.cast(paths, ctypes.POINTER(ctypes.c_char_p))
            for i in range(count):
                raw = arr[i]
                if raw is None:
                    continue
                p = os.fsdecode(raw)
                if flags[i] & self.MUST_SCAN and self.lost:
                    self.lost(p)
                elif not self.skip(p):
                    self.callback(p)
        except Exception:
            say("fsevents callback failed")

    def start(self) -> None:
        def run():
            cf, cs = self.cf, self.cs
            try:
                strings = [cf.CFStringCreateWithCString(None, r.encode("utf-8"), self.UTF8) for r in self.roots]
                arr_t = ctypes.c_void_p * len(strings)
                array = cf.CFArrayCreate(None, arr_t(*strings), len(strings), None)
                self._stream = cs.FSEventStreamCreate(None, self._cb, None, array, self.SINCE_NOW, 0.1, self.FLAGS)
                if not self._stream:
                    raise OSError("FSEventStreamCreate failed")
                self._loop = cf.CFRunLoopGetCurrent()
                cs.FSEventStreamScheduleWithRunLoop(self._stream, self._loop, self.mode)
                if not cs.FSEventStreamStart(self._stream):
                    raise OSError("FSEventStreamStart failed")
            except Exception as exc:
                self._error = str(exc) or exc.__class__.__name__
                self._ready.set()
                return
            self._ready.set()
            cf.CFRunLoopRun()
            cs.FSEventStreamStop(self._stream)
            cs.FSEventStreamInvalidate(self._stream)
            cs.FSEventStreamRelease(self._stream)

        self._thread = threading.Thread(target=run, daemon=True)
        self._thread.start()
        self._ready.wait(5)
        if self._error or not self._ready.is_set():
            raise OSError(self._error or "FSEvents did not start")

    def stop(self) -> None:
        if self._loop:
            self.cf.CFRunLoopStop(self._loop)
            if self._thread:
                self._thread.join(2)


def make_watcher(roots: List[str], callback, skip, mode: Optional[str] = None, files: Iterable[str] = ()):
    """The FSEvents watcher where it can run, else the polling one. `mode` is "poll" to force the fallback (tests, and a Mac
    where FSEvents fails)."""
    if mode != "poll" and FSEventsWatcher.available():
        try:
            w = FSEventsWatcher(roots, callback, skip)
            w.start()
            return w
        except Exception as exc:
            say("file events not available (%s); polling" % exc)
    w = PollWatcher(roots, callback, skip, files)
    w.start()
    return w


# --------------------------------------------------------------------------- the helper

def pause(cost: float) -> float:
    """The least time from the start of a pass that took `cost` seconds to the start of the next one that file events ask for."""
    return min(MAX_GAP, max(MIN_GAP, PAUSE_FACTOR * cost))


class Helper:
    def __init__(self, emitter: Emitter, clock: Clock, watch_mode: Optional[str] = None):
        self.out, self.clock, self.watch_mode = emitter, clock, watch_mode
        self.events: "queue.Queue[tuple]" = queue.Queue()
        self.lines: "queue.Queue[tuple]" = queue.Queue(maxsize=LINE_QUEUE)
        self.inputs = Inputs()
        self.identity = secrets.token_hex(16)
        self.generation: Dict[str, int] = {n: 0 for n in ALL}
        self.last: Dict[str, str] = {}
        self.dirty: Set[str] = set()
        self.forced: Set[str] = set()
        self.ws = self.jobs = self.builder = self.classifier = self.watcher = None
        self.exists: Tuple[bool, ...] = ()
        self.duty_lock, self.duty_busy, self.duty_kept, self.duty_thread, self.closing = threading.Lock(), False, set(), None, False
        self.pass_starts = collections.deque(maxlen=64)      # when each build pass began (monotonic), for the tests of the rate

    # ---- input
    def read_input(self) -> None:
        stream = sys.stdin.buffer
        while True:
            try:
                line = stream.readline(MAX_LINE + 1)
            except (OSError, ValueError):
                line = b""
            if not line:
                self.feed(("eof",))
                return
            if len(line) > MAX_LINE and not line.endswith(b"\n"):
                while True:                      # drop the rest of a line too long to hold
                    rest = stream.readline(MAX_LINE)
                    if not rest or rest.endswith(b"\n"):
                        break
                self.feed(("long",))
                continue
            self.feed(("line", line))

    def feed(self, item: tuple) -> None:
        """Hand an input item to the loop. The queue of items is short, so a reader that is ahead waits here, and the pipe fills and
        holds the sender back; a token tells the loop one is there, and there are never more tokens than items."""
        self.lines.put(item)
        self.events.put(("input",))

    @staticmethod
    def parse(line: bytes) -> Optional[dict]:
        try:
            obj = json.loads(line.decode("utf-8"))
        except (UnicodeDecodeError, ValueError, RecursionError):
            return None
        return obj if isinstance(obj, dict) else None

    def error(self, code: str, message: str, fatal: bool = False, **more) -> None:
        self.out.send(dict({"type": "error", "code": code, "message": message, "fatal": fatal}, **more))

    # ---- start
    def start(self) -> int:
        threading.Thread(target=self.read_input, daemon=True).start()
        first = self.lines.get()
        if first[0] == "eof":
            return 0
        hello = self.parse(first[1]) if first[0] == "line" else None
        if hello is None or hello.get("type") != "hello":
            self.error("no-hello", "The first message must be hello.", True)
            return EXIT_NO_HELLO
        want = hello.get("protocol")
        if type(want) is not int or want != PROTOCOL:       # the integer 1 alone: not 1.0, not true
            self.error("protocol-mismatch", "The app speaks protocol %s and the helper speaks protocol %d." % (want, PROTOCOL),
                       True, app=want, helper=PROTOCOL)
            return EXIT_MISMATCH
        ws = hello.get("workspace")
        if not isinstance(ws, str) or not os.path.isabs(ws) or not os.path.isdir(ws):
            self.error("no-hello", "The hello names no workspace folder.", True)
            return EXIT_NO_HELLO
        jobs = hello.get("jobs")
        if "\0" in ws or (isinstance(jobs, str) and "\0" in jobs):
            self.error("no-hello", "The hello names a folder with a character a path cannot hold.", True)
            return EXIT_NO_HELLO
        self.ws = Path(ws)
        self.jobs = jobs_folder(jobs if isinstance(jobs, str) and os.path.isabs(jobs) else None)
        try:
            readers = Readers(self.ws)
        except Exception:
            self.error("no-readers", "The workspace has no reader of its notes that this helper can use.", True)
            return EXIT_NO_HELLO
        self.builder = Builder(self.ws, self.jobs, readers, self.inputs, self.clock)
        try:
            self.classifier = Classifier(self.ws, self.jobs)
        except (ValueError, OSError):
            self.error("no-hello", "The hello names a folder the helper cannot use.", True)
            return EXIT_NO_HELLO
        self.out.send({"type": "hello", "protocol": PROTOCOL, "identity": self.identity, "pid": os.getpid()})
        self.watch()
        self.dirty |= set(DOCUMENTS)
        self.forced |= set(DOCUMENTS)
        return -1

    def roots(self) -> Tuple[List[str], Tuple[bool, ...]]:
        paths = [self.ws / n for n in WATCHED] + [self.jobs]
        have = tuple(p.is_dir() for p in paths)
        return [os.path.realpath(p) for p, h in zip(paths, have) if h], have

    def watch(self) -> None:
        if self.watcher:
            self.watcher.stop()
            self.watcher = None
        roots, self.exists = self.roots()
        if not roots:
            return

        def skip(path: str) -> bool:
            p = Path(path)
            try:
                rel = p.relative_to(self.classifier.ws).parts
            except ValueError:
                return False
            return bool(rel) and rel[0] in WATCHED and ignored(rel)

        def changed(path: str) -> None:
            kinds = self.classifier.kinds(path)
            if kinds:
                self.events.put(("fs", kinds))

        self.classifier.forget()
        self.classifier.scan_links()
        self.watcher = make_watcher(roots, changed, skip, self.watch_mode, [str(self.classifier.ws.joinpath(*n)) for n in KEPT_NAMES + QUEUE_NAMES + (NURTURE_DIR,)])

        def lost(path: str) -> None:            # the events under a folder were dropped or merged: read everything again
            self.classifier.forget()
            self.events.put(("fs", set(ALL)))

        if hasattr(self.watcher, "lost"):
            self.watcher.lost = lost

    # ---- the loop
    def mark(self, names: Iterable[str], force: bool = False) -> None:
        names = set(names)
        self.dirty |= names
        if force:
            self.forced |= names

    def handle(self, line: bytes) -> None:
        msg = self.parse(line)
        if msg is None:
            return self.error("bad-line", "That line is not a JSON object.")
        kind = msg.get("type")
        if kind == "hello":
            self.error("bad-hello", "The hello was already received.")
        elif kind == "inputs":
            drawn_before = set(self.inputs.draws if self.inputs.draws is not None else DOCUMENTS)
            bad = self.inputs.update(msg)
            for field in bad:
                self.error("bad-input", "The input %s has the wrong shape." % field, field=field)
            fields = [k for k in msg if k != "type" and k not in bad]
            if fields:
                self.mark(["menu"])
                if {"sessions", "drive"} & set(fields):
                    self.mark(["work", "sessions"])
                if {"launchers", "why"} & set(fields):
                    self.mark(["launchers"])
                if "waiting" in fields:
                    self.mark(["waiting"])
                if "draws" in fields:                  # only a document that is newly drawn is built again; the same list builds nothing
                    self.mark(set(self.inputs.draws or []) - drawn_before, force=True)
        elif kind == "duties":
            self.duties(msg.get("run"), msg.get("asked") is True)
        elif kind == "wake":
            self.mark(ALL, force=True)
        elif kind == "reread":
            names = msg.get("documents")
            if names is None:
                names = ALL
            self.mark([n for n in names if n in ALL] if isinstance(names, list) else ALL, force=True)
        else:
            self.error("unknown-message", "The helper does not know that message.")

    # ---- the page build's three duties, run when the app asks (0.93.1): duties.py owns them; the helper only starts them
    def duties(self, asked, person: bool = False) -> None:
        """Run the duties the app named (all three when it names none), once each and one request at a time. A request that
        comes while one runs is answered `busy` with `kept`, and its duties run after it, once, together with any other kept
        request (L2). The answer to a run is the `duties` line, with what each did. `tidy` (0.97.0) is run only where the request
        says `asked` (a person's Refresh, `person`); named without it, it is left out."""
        allowed = DUTY_NAMES + (ASKED_DUTIES if person else ())
        names = [n for n in (asked if isinstance(asked, list) else DUTY_NAMES) if n in allowed]
        with self.duty_lock:
            if self.duty_busy:
                self.duty_kept |= set(names)
                return self.out.send({"type": "duties", "busy": True, "kept": True, "ran": {}})
            self.duty_busy = True

        def work() -> None:
            todo, first = names, True
            while todo:
                if not first:
                    with self.duty_lock:
                        # A kept request starts only if the app is still there, decided under the lock the quit takes (0.95.0, L7): a quit that came
                        # after the last answer and before this point starts nothing; one that comes after it finds a run in flight and waits for it.
                        if self.closing:
                            self.duty_busy = False
                            return
                first = False
                ran = {}
                try:
                    spec = importlib.util.spec_from_file_location("garrick_live_duties", str(Path(__file__).resolve().with_name("duties.py")))
                    mod = importlib.util.module_from_spec(spec)
                    spec.loader.exec_module(mod)
                    ran = mod.run(self.ws, todo, asked=True) if any(n in ASKED_DUTIES for n in todo) else mod.run(self.ws, todo)
                except Exception:
                    say("the duties did not run: %s" % traceback.format_exc())
                    ran = {n: {"failed": True} for n in todo}
                with self.duty_lock:
                    # The kept request runs after this one, unless the app has gone: a quit finishes the run it began and starts no other.
                    kept, self.duty_kept = [n for n in DUTY_NAMES + ASKED_DUTIES if n in self.duty_kept], set()
                    if self.closing:
                        kept = []
                    if not kept:
                        self.duty_busy = False
                if self.closing:
                    return
                try:
                    if any(d.get("no-lock") for d in ran.values() if isinstance(d, dict)):
                        say("no duty ran: this disk does not allow file locks")
                        self.error("no-lock", "No duty ran: this disk does not allow file locks.")
                    self.out.send({"type": "duties", "ran": ran})
                except (OSError, ValueError):
                    pass
                todo = kept

        self.duty_thread = threading.Thread(target=work, daemon=True)
        self.duty_thread.start()

    def build_pass(self) -> None:
        drawn = self.inputs.draws
        names, forced = [n for n in ALL if n in self.dirty and (n in drawn if drawn is not None else n not in NAMED_ONLY)], set(self.forced)
        self.dirty.clear()
        self.forced.clear()
        if self.builder is not None:
            self.builder.passes += 1          # one pass: what needs attention is built once for every document in it (L8)
        for name in names:
            try:
                body = self.builder.build(name)
                text = canon(body)
            except Exception:
                say("could not build %s: %s" % (name, traceback.format_exc()))
                self.error("build-failed", "The %s document could not be built." % name, document=name)
                continue
            if name in forced or self.last.get(name) != text:
                self.last[name] = text
                self.generation[name] += 1
                self.out.send({"type": "doc", "name": name, "identity": self.identity, "generation": self.generation[name],
                               "built": self.clock.now().replace(microsecond=0).isoformat(), "body": body})

    def run(self) -> int:
        code = self.start()
        if code >= 0:
            return code
        last_pass, first_dirty = float("-inf"), None
        cost, urgent = 0.0, True          # what the last pass that file events started took, and whether the app or the clock asked
        today = self.clock.today()
        next_tick = time.monotonic() + TICK
        while True:
            if self.dirty and first_dirty is None:
                first_dirty = time.monotonic()
            gap = MIN_GAP if urgent else pause(cost)
            due = max(first_dirty + DEBOUNCE, last_pass + gap) if first_dirty is not None else None
            wake = next_tick if due is None else min(due, next_tick)
            try:
                event = self.events.get(timeout=max(0.0, wake - time.monotonic()))
            except queue.Empty:
                event = None
            if event and event[0] == "fs":
                self.mark(event[1])
                if "todo" in event[1] and self.builder is not None:        # a note changed: Explore's page may now be older than its notes (P6f)
                    self.builder.notes_at = time.time_ns()
                    self.mark(["explore"])
            elif event and event[0] == "input":
                try:
                    item = self.lines.get_nowait()
                except queue.Empty:
                    item = None
                if item and item[0] == "eof":
                    return self.finish()
                if item and item[0] == "long":
                    self.error("too-long", "That line was too long.")
                elif item and item[0] == "line":
                    self.handle(item[1])
                    urgent = urgent or bool(self.dirty)
            if time.monotonic() >= next_tick:
                next_tick = time.monotonic() + TICK
                if self.clock.today() != today:          # midnight: what is late changes with no file
                    today = self.clock.today()
                    self.mark(ALL)
                    urgent = True
                if self.roots()[1] != self.exists:       # a folder the watch needs came or went
                    self.watch()
                    self.mark(ALL)
                    urgent = True
            gap = MIN_GAP if urgent else pause(cost)
            if self.dirty and first_dirty is not None and time.monotonic() >= max(first_dirty + DEBOUNCE, last_pass + gap):
                last_pass, first_dirty = time.monotonic(), None
                self.pass_starts.append(last_pass)
                self.build_pass()
                if not urgent:
                    cost = time.monotonic() - last_pass
                urgent = False

    def finish(self) -> int:
        """The app has gone (its input closed). A run of the duties in flight is finished, so that a replay is never cut part-way
        (its request would be marked failed and done again); a request that was only kept starts nothing, and nothing is written."""
        with self.duty_lock:
            self.closing = True
        if self.watcher:
            self.watcher.stop()
        thread = self.duty_thread
        if thread is not None:
            thread.join(DUTY_QUIT_WAIT)
        return 0


def main(argv=None) -> int:
    emitter = Emitter(slow=os.environ.get("GARRICK_LIVE_SLOW_WRITE") == "1")
    helper = Helper(emitter, Clock(os.environ.get("GARRICK_LIVE_NOW")), os.environ.get("GARRICK_LIVE_WATCH"))
    try:
        return helper.run()
    except BrokenPipeError:
        return 0
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    code = main()
    try:
        sys.stdout.flush()
    except (OSError, ValueError):
        pass
    os._exit(code)
