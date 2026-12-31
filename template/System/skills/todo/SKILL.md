---
name: todo
description: >
  Keep each zone's Todo.md complete and short. Sweeps the actions the Meetings
  pages hold but the list does not into its Inbox, folds repeats into the line already there, then expires what
  nobody triaged, archives what is done and tidies the rest. Use when the user
  says "sweep my actions", "sweep the todo list", "tidy my todo list", "what
  do I owe people", or "what am I waiting on", which also follows up on each
  Waiting on line whose chase day has come. Also Distil, which the wrap and
  the meetings skill run for one thread, "apply the todo proposals" and "review my next steps". The
  jobs extra can run the sweep nightly.
---

# Todo

An action reaches a zone's `Todo.md` only when a skill writes it: the
`meetings` skill when it files a call, the `threads` skill at a wrap. Nothing
goes back over the records afterwards, and nothing takes a line off but a
tick. So an action filed by hand never arrives, a commitment that comes up at
every call arrives five times, and an Inbox nobody reads grows until the good
lines are lost among the weak. This skill closes those three gaps, one zone at
a time. The list's own header says how a line is written; this skill writes
to that, and never against it.

## Where things are

**One command at a time, as written, from the workspace root**: no `cd`, `;`,
`&&`, pipe or here-document, except where a reference gives one, which waits
for a yes. Read files with your file tool, whole, never `cat` or `grep`.

| What | Where |
|---|---|
| The list, per zone | `Zones/<Zone>/Todo.md` |
| When each Inbox and Waiting on line was first seen | `Zones/<Zone>/.todo-seen.json`, never committed |
| What expired, still open | `Zones/<Zone>/archive/Todo-expired-<YYYY>.md` |
| What was done | `Zones/<Zone>/archive/Todo-<YYYY>.md` |
| Changes proposed to lines the user moved, never committed | `Zones/<Zone>/.todo-proposals.json` |
| What Follow up found for each due Waiting on line, never committed | `Zones/<Zone>/.todo-followups.json` |
| The script for the steps that need no reading | `System/skills/todo/todo.py` |

A project about the workspace itself lives in `System/`, in no zone, so it
has no list of its own. Its actions go in the `Todo.md` of the zone the user
works from most, each opening with its thread's link, as
`- [ ] [[Setup]]: rotate the backup key`. Where a zone's list already holds
lines for that project, keep to that zone; otherwise ask which, once. The
check and the status page find the thread in `System/`.

## Which reference to read

Read this file, then only the reference that carries out the request: **whole,
every time, before you act**. The wall rules of that request stand there, and
nowhere else.

| Request | Reference |
|---|---|
| "sweep my actions", "sweep the todo list", "tidy my todo list", the morning summary | `reference/sweep.md` |
| "tick X", "that's done", reopen, date or add one line | `reference/lines.md` |
| "what am I waiting on", "what do I owe people" | `reference/followup.md` |
| "review my next steps", or the check says some are on no list (*Review*) | `reference/lines.md` |
| Distil, after a wrap or a filed meeting (*One line, one commitment*), "apply the todo proposals" | `reference/distil.md` |

A step that names a section of another reference, such as *Tick, reopen, date or add one line*, means: read that reference for it.

## Listening mode

As the `threads` skill's: the answer first, three sentences at most, no
paths, round numbers.

## What this skill does not do

- **It never reads another zone's pages** for this zone's list, and never
  writes one zone's actions into another's.
- **It never rewords, moves or ticks a line the user has triaged**, except as
  Distil allows: on the user's yes, in a session they are in.
- **It never writes a record.** A line is an action someone still has to
  take. Never add a line for work that is already done. Tick a line as it
  was written, `[x]` and its `✅` date and nothing more; the outcome goes in
  the thread note's dated entry, not on the line. `check.py` warns about a
  ticked line the zone's history never held open, about a line longer than
  200 characters, about a thread over its cap, and about a `Waiting on` line
  that names no open line of the user's in its thread.
- **It never deletes a line**, but for the example line a new list is started
  with, which step 6 takes out with the first real action. Expired and done
  lines go to `archive/`, where they can be read and pasted back.
- **It sends nothing.** A digest on the phone is not this skill's to send.
