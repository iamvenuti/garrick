#!/usr/bin/env python3
"""live.py: the read helper of the Garrick App (0.88.0). The line protocol, version 1.

`extras/status/live.py`. One Python process, standard library only. The app starts it as a child and talks to it over its
standard input and output. The helper ends when its input closes. It has no command line for a user, no socket, no lock, no
state file and no log file. It never writes a file. Diagnostics go to standard error only.

## Transport

- One JSON object per line, UTF-8, ended by a line feed. No line holds a raw line feed (JSON escapes it).
- Standard output carries protocol lines and nothing else. A last line with no line feed is a message cut short by a kill:
  the app drops it.
- A line from the app longer than 4 MiB is refused with the error `too-long`; the helper reads on.
- The protocol version is the integer `1`. It is equal or it is refused: there is no "compatible".

## What the helper never does

It never runs `status.py`'s `main`, never replays the outbox, never writes the check's kept result, never starts a release
check, never opens a socket and never writes a file. It imports the core readers (`view.py`, `view_menu.py`,
`view_todo.py`, `view_jobs.py`, `view_app.py`) from the workspace's `System/tools`, else from the folder beside the extra,
else from the clone's template, as `status.py` finds them.

## App to helper

Every message has a string `type`.

1. `hello`, always first:
   `{"type":"hello","protocol":1,"workspace":"/abs/workspace","jobs":"/abs/jobs-folder"}`.
   `workspace` is the workspace's absolute path. `jobs` is optional: the jobs folder; without it the helper uses the
   environment variable `GARRICK_JOBS_DIR`, else this Mac's default folder, as `status.py` does. A message of another type
   before `hello` gets the fatal error `no-hello`. A second `hello` gets the error `bad-hello` and is ignored.
2. `inputs`: the facts only the app knows. Each is an argument to a reader; the helper never reads them from the Mac.
   `{"type":"inputs","sessions":{"/abs/folder":"idle"|"working"},"launchers":["finder","cmux"],"drive":false,"warning":{"on":false,"why":[]}}`.
   `sessions` is the waiting sessions from the app's once-a-minute watch, as `{resolved folder: state}`, or `null` for no
   cmux extra. `launchers` is the keys of the apps that will work on this Mac, in the order the page offers them. `drive` says
   the desk can act here. `warning` is the Status warning (the red dot) as the app judges it, or `null` for no dot.
   A field that is present replaces the value the helper holds; a field that is absent keeps it. Before the first `inputs`
   the helper holds `sessions` null, `launchers` empty, `drive` false and `warning` null. A field of the wrong shape is
   refused with the error `bad-input` naming the field, and the other fields still apply. A change gives the menu document
   a new generation.
3. `wake`: `{"type":"wake"}`. The Mac woke. Every document is read again and sent, changed or not.
4. `reread`: `{"type":"reread","documents":["menu","todo"]}`. The named documents (all of them, when `documents` is absent)
   are read again and sent, changed or not. This is the app's Refresh.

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
3. `error`: `{"type":"error","code":"...","message":"...","fatal":false}`, with other fields where a code says so. The
   message is a plain sentence: no path, no trace.

After `hello`, the helper sends the four documents, each at generation 1. Then it sends a document when its body differs
from the last body it sent under that name, except after `wake` and `reread`, which always send. A build that fails sends
the error `build-failed` with the field `document`, and no document: the app keeps what it holds, and the helper tries
again at the next trigger.

## The documents

| Name | Body | From |
|---|---|---|
| `menu` | The menu bar icon's document: `api`, `trouble`, `launchers`, `intake`, `zones`; each record with the fields of `view_menu.FIELDS` | `view.menu_reader().menu(root, sessions, launchers, drive, warning)` |
| `todo` | The Todo tab's document: `api`, `today`, `zones`; each record with the fields of `view_todo.FIELDS` | `view_todo.tab(root, today)`, `today` from the helper's clock |
| `jobs` | `{"api":1,"files":[[name,size,mtime]...],"beats":[BEAT...],"locks":{"<job>":LOCK}}`: the jobs folder's files, the heartbeats and the lock of each job, as `view_jobs` reads them | `view.jobs_reader()` |
| `check` | `{"api":1,"kept":null}` or `{"api":1,"kept":{"workspace":"...","at":...,"result":{...}}}`: the check's kept result as written | `view.app_reader().kept_check(System/generated/status.check.json)` |

What `trouble` in `menu` says is the app's `warning`, passed as an argument. The helper does not judge a job as late or
critical: that stays with the reader of the rows, and the `jobs` and `check` documents hold the facts the app judges it
from.

The facts the app passes in, never read by the helper: `sessions`, `launchers`, `drive` and `warning`.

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
| Notes, `Todo.md`, settings | File events on `Zones/`, `Wikis/` and `System/`, except `System/generated/` and git's `objects` folders | `menu`, `todo` |
| The check's kept result | `System/generated/status.check.json`, watched by that name | `check` |
| Jobs, their runs | The jobs folder, outside the workspace | `jobs` |
| Waiting sessions, launchers, desk, warning | `inputs` from the app | `menu` |
| What is late | Midnight, by the helper's own timer in local time | everything, sent if changed |
| The Mac woke | `wake` from the app | everything, always sent |

A burst of events (a wrap, a `git gc`) gives one build at a time and at most one a second, and the last change is never
lost. The helper uses file events through CoreServices where it can, and polls the watched folders once a second where it
cannot.

For tests only: the environment variable `GARRICK_LIVE_NOW` (`2026-11-22T23:59:58`) sets the helper's clock. The clock then
runs on from that time at real speed. `GARRICK_LIVE_WATCH=poll` makes the helper poll.

## Errors

| Code | Fatal | When |
|---|---|---|
| `protocol-mismatch` | yes, exit 3 | The `hello`'s `protocol` is not 1. The message names both versions, and carries `app` and `helper`. The workspace was not read |
| `no-hello` | yes, exit 2 | The first message was not `hello`, or the `hello` had no usable `workspace` |
| `bad-hello` | no | A second `hello` |
| `bad-line` | no | A line that is not a JSON object |
| `too-long` | no | A line over 4 MiB |
| `unknown-message` | no | A `type` the helper does not know |
| `bad-input` | no | A field of `inputs` of the wrong shape; the field is named |
| `build-failed` | no | A document could not be built; its name is in `document` |

## How the helper ends

When its input closes, the helper stops and exits with 0, and writes nothing after. A fatal error is written, then the
helper exits with the code in the table. If the helper is killed, the app sees its output close; a line with no line
feed is dropped. The app starts a new helper: a new identity, and its first documents are applied.
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

PROTOCOL = 1
DOCUMENTS = ("menu", "todo", "jobs", "check")
