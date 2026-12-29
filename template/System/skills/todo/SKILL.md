---
name: todo
description: >
  Keep each zone's Todo.md complete and short. Sweeps the actions the Meetings
  pages hold but the list does not into its Inbox, folds repeats into the line already there, then expires what
  nobody triaged, archives what is done and tidies the rest. Use when the user
  says "sweep my actions", "sweep the todo list", "tidy my todo list", "what
  do I owe people", or "what am I waiting on", which also follows up on each
  Waiting on line whose chase day has come. Also Distil, which the wrap and
  the meetings skill run for one thread, and "apply the todo proposals". The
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
`&&`, pipe or here-document, which wait for a yes. Read files with your file
tool, whole, never `cat` or `grep`.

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

Read this file, then only the reference that carries out the request.

| Request | Reference |
|---|---|
| "sweep my actions", "sweep the todo list", "tidy my todo list", the morning summary | `reference/sweep.md` |
| "tick X", "that's done", reopen, date or add one line | `reference/lines.md` |
| "what am I waiting on", "what do I owe people" | `reference/followup.md` |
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

## The wall rules of the references

Each stands in its reference too, where it applies. It is also here, so that no wall rule depends on a reference being opened.

### From Sweep: "sweep my actions", in `reference/sweep.md`

1. **Which zone.** The one named, or the one the session is in. Never two in
   one pass: each zone is its own list and its own repository.

3. **Read what may hold actions**, in this zone only: the Meetings pages whose
   `zone` is this one, from the last 30 days (`Wikis/Meetings/wiki/sources/`),
   each one's actions table. A thread's note is not read. Never the
   `### Checkpoint` block beside its Resume here block: what is in there is
   unconfirmed, and the wrap that folds it in files its lines. Its
   `Next action` stays in the note, where the App and "what's open" read it.

8. **Commit**, in the zone's repository, `Todo.md` and `archive/` by name:
   ```sh
   git -C "Zones/<Zone>" add -- Todo.md archive/
   git -C "Zones/<Zone>" commit -m "<Zone>: actions swept; 3 added, 2 folded, 4 expired"
   ```
   The wall check runs on it as on every commit in the zone.

### From The morning summary, in `reference/sweep.md`

The nightly sweep sends it, not this skill (the jobs extra, with `--digest`).
`notifications.morning` in `System/garrick-settings.json` says which: `"each"`,
or no key, is one Todo summary for each zone, as `todo.py digest` prints it;
`"all"`, which only a new workspace's setup writes, is one morning brief after
every zone has swept: what needs the user today across the zones, in the order
`System/tools/next_up.py` ranks the band's picks, eight lines at most, then
each zone's count of the rest, or "Nothing needs you today.". A line names
zone, thread and what is due, as the band does; it never quotes a note or a
meeting. A zone with a route of its own keeps its own summary and is not in the
brief. To show what this morning's brief would say, with the jobs extra in:
```sh
python3 System/jobs/todo_sweep.py --workspace . --zone Work --zone Personal --print-brief
```
It sweeps nothing and sends nothing. Run it only when the user asks, and name
only the zones this session may read: each zone's thread names and Todo words
land in the conversation, so a session for one project names its own zone
alone. What it prints stays in the conversation. Never change `notifications.morning` by
hand for the user: it is Settings › Notifications, *Morning summary*.

### From Tick, reopen, date or add one line: "tick X", "that's done", in `reference/lines.md`

A single line is not a sweep. Where `System/status/page_action.py` exists
(the status page is installed), change it through that and edit nothing by
hand: the same code the page's buttons and the Ask box run, so the edit, the
commit with the wall check and the page's rebuild happen the same way
wherever the request started.

`todo-edit` keeps the line's thread, tags, sources and dates, and refuses words
another open line of the thread already has. `todo-retire` moves the line, still
open, to the expired archive with `superseded by` and the source at the end; it
deletes nothing. Each is one commit through the wall check, as a tick is.

It prints one sentence. A line that is not there, or that two lines say, is
refused in one line and nothing is written: give more of the line. `todo-undo`
reopens a line ticked today. Without the status page, edit the line by hand as
the header says and commit `Todo.md` with the wall check, as a sweep does in
step 8. A sweep itself (steps 1 to 8) is unchanged, and keeps writing by hand:
it is many lines and one commit, and the page picks it up at the next rebuild.

### From Follow up: "what am I waiting on", in `reference/followup.md`

1. **Find the evidence, in code.** No model reads anything yet:
   ```sh
   python3 System/skills/todo/todo.py followup --zone <Zone> --json
   ```
   For each open `Waiting on` line whose `⏳` day is today or past, and which
   no follow-up has looked at since the line last changed, the script looks at
   this zone's own Meetings pages filed since the line was first seen, each
   one the wall permits this zone to read, and the items in this zone's
   `Inbox/` whose sender names the line's person, by any form
   `System/context.md` lists for them. A line with no evidence is recorded as
   *no sign*, and nothing more is asked of anyone. A person who is also known
   in another zone is matched only inside this zone. The result goes to
   `Zones/<Zone>/.todo-followups.json`: the line, the result, the source and the
   day it looked. Todo.md is not changed.

### From Distil: one thread, after a wrap or a filed meeting, in `reference/distil.md`

lists what waits, each as its line and what would change, and marks one whose
line has gone. Show the list. On the user's yes, apply each through
`page_action.py` (`todo-edit`, `todo-retire` or `todo-done`, above), so each is
one commit with the wall check, then take it off the list:

A proposal the user declines is dropped the same way. Without the status page,
edit the line by hand as its header says, commit `Todo.md` and `archive/` with
the wall check, and drop the proposal.
