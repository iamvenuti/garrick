# Todo: sweep

Read `../SKILL.md` first: it says where things are, how to answer, and what may cross zones. This file is the procedure.

## Sweep: "sweep my actions"

1. **Which zone.** The one named, or the one the session is in. Never two in
   one pass: each zone is its own list and its own repository.
2. **Re-read `Todo.md` now.** Another session may be writing to it.
3. **Read what may hold actions**, in this zone only: the Meetings pages whose
   `zone` is this one, from the last 30 days (`Wikis/Meetings/wiki/sources/`),
   each one's actions table. A thread's note is not read. Never the
   `### Checkpoint` block beside its Resume here block: what is in there is
   unconfirmed, and the wrap that folds it in files its lines. Its
   `Next action` stays there too, until that wrap applies *One line, one
   commitment* to it.
4. **Keep only what someone can act on**: one named owner and a concrete
   verb. A row owned by "the team" or by nobody, or one that restates a
   decision, stays on its page.
   - The user owns it: a line for `## Inbox`.
   - A named person owes the user something: a line for `## Waiting on`,
     with `#waiting` and `⏳` a day to chase (a week out when the page
     gives none, or the days `todo-chase-days` in `System/garrick-checks.json`
     sets; `0` writes none, and the line waits for the user's own).
5. **Fold repeats.** Before adding a line, compare it with every open line,
   the lines ticked, expired or retired in the last 14 days (most are no longer
   in `Todo.md`: `python3 System/skills/todo/todo.py finished --zone <Zone>`
   prints them, from the archives too) and the rest of this batch, by the
   test Distil uses (*One line, one commitment*, below): two lines are the
   same commitment when they share the thread, the person and the deliverable,
   whatever the wording. The sweep adds only what neither caller wrote: a
   step that belongs to a line already open is folded, never a line of its own. A match is not added: the source goes on
   the line already there, as `(also in [<short title>](../../Wikis/Meetings/wiki/sources/<slug>.md))`,
   the link `ingest.py link` prints (the `meetings` skill's step 8), and that
   is the only change this skill makes to an existing line. A source is a
   relative link to the page's file, never an `obsidian:` link; one
   written before as `[[<slug>]]` or `obsidian:` stays as it is.
   **An action that is one of the finished lines, whatever its wording, is not
   added, and nothing is written on that line.** Only when a page dated after
   the day it was finished asks for it again, add it, and start the action with
   `again after <that day>: `, as Distil does. The nightly sweep hands the
   assistant these lines itself, at most 20,000 bytes of them, the newest. Its
   script also takes out a line the assistant adds that says the same action,
   for the same thread, unless it starts with `again after`. The script cannot
   tell a reworded action, so only the assistant leaves that one out.
6. **Append only, and only under `## Inbox`** (and `## Waiting on` for step
   4's second kind), each line opening with its thread as the `meetings`
   skill's step 8 says. A line the user moved to another section is never
   reworded, moved or ticked.
   **The example line goes with the first real action.** A list nobody has
   written to yet may hold one, in `<angle brackets>`, to show the shape; delete
   it in the same edit that writes the first real line. It is a task like any
   other, so anything that counts open actions counts it, and `check.py`
   warns while a real action and the example sit in one list.
7. **Expire, archive, tidy**:
   ```sh
   python3 System/skills/todo/todo.py all --zone <Zone>
   ```
   It moves Inbox lines nobody triaged in 14 days (or the days the zone sets
   as `todo-expire-days` in `System/garrick-checks.json`), and `Waiting on`
   lines left as long with no day to chase, to the expired archive,
   still open, so any can be pasted back: a relative source link in a
   moved line is written again from `archive/`, so it still leads to its
   page, and a line pasted back into `Todo.md` takes one `../` off it; moves lines ticked before today to the
   year's archive; and moves dates written mid-line to the end, keeping the
   Inbox in thread order: each thread where it first appears, or by the
   thread's name when `todo-inbox-order` is `thread`.
8. **Commit**, in the zone's repository, `Todo.md` and `archive/` by name:
   ```sh
   git -C "Zones/<Zone>" add -- Todo.md archive/
   git -C "Zones/<Zone>" commit -m "<Zone>: actions swept; 3 added, 2 folded, 4 expired"
   ```
   The wall check runs on it as on every commit in the zone.

Spoken: "Work's list: three new actions from this week's calls, two repeats
folded, four old ones set aside. Nothing is due today." Written: each added
line, each fold, and the counts.

## The morning summary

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
