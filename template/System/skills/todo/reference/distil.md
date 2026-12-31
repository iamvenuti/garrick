# Todo: distil one thread

Read `../SKILL.md` first: it says where things are, how to answer, and what may cross zones. This file is the procedure.

## Distil: one thread, after a wrap or a filed meeting

The `threads` skill's wrap (step 8) and the `meetings` skill (step 8) run this
in place of appending. It takes **one thread**, its open lines in `Todo.md`,
and the new material: the session, or the filed meeting page. It answers four
questions, in this order.

1. **What is now done?** Tick it. A meeting that settled something ticks its
   line, and the run report names the page as the reason.
2. **What changed?** When the material changes a line's scope, date or person,
   rewrite that line. Never add a second line for the same commitment. The
   line keeps its sources and gains the new one.
3. **What is new?** Add a line only for a new commitment. A step towards a
   commitment already listed folds into that line's text, or goes in the
   thread note.
4. **What no longer holds?** A line the material drops or replaces moves to
   `archive/Todo-expired-<YYYY>.md`, still open, with `superseded by [<short
   title>](…)` at the end. Nothing is deleted, and it can be pasted back as
   any expired line can.

### One line, one commitment

- **A line is something only the user can do, or something a named person is
  waiting for.** Any other step, one an assistant can do in the next session
  among them, goes in the thread note.
- **One line is something a named person will check was done, or a
  deliverable the user owes.** The steps of one deliverable are one line:
  "Bring the price list structure and the royalty framework to the 20
  November call", not three preparation lines.
- **The same commitment** is the test the sweep's fold uses too: the same
  thread, the same person, the same deliverable, whatever the wording.
- **A thread's next step is a line only when it is the user's to remember.**
  The test: if they never reopened this thread, would they still need a
  reminder? Yes: it is one of the thread's lines, marked `#next`, and the
  note's Next action row says the same words, `To-do: <the line's words>`,
  then `Start: <a small first step>` where that helps. No, or it is the
  assistant's or another person's: it stays in the row, in plain words, and
  is on no list. One marked line per thread, never one that is waited on.
  Only a tool writes the mark: the wrap's `next`, *Mark as next* in the app,
  or `python3 System/skills/todo/todo.py next` (`--help` says how).
- **A task of a few minutes gets a line only when someone waits on it and a
  date is set.** Otherwise it folds into a larger line, or stays on the
  meeting page.
- **`Waiting on` only when it blocks a line of the user's.** The line names
  that line's commitment (` — blocks: <its words>`). Other promises stay on the
  meeting page, where `meeting-prep` finds them.
- **A soft cap of five open lines per thread** (`todo-thread-cap` in
  `System/garrick-checks.json`, `0` for none, a number or one per zone).
  Above it, merge before you add, and say so in the report. The cap warns; it
  never drops a line.

### Who may change what

- **`## Inbox` lines of this thread:** Distil applies all four answers itself.
- **Lines the user moved to another section:** Distil proposes. In an attended
  wrap or filing, show each change as a before and after and apply it on the
  user's yes. In a run with nobody to ask (the nightly intake, any headless
  run), the proposal goes to `Zones/<Zone>/.todo-proposals.json`, never
  committed, the line stays as it is, and the zone's digest lists it under
  *Proposed changes*.
- **Lines of another thread:** never. Not read for a change, not reworded, not
  ticked, not retired.
- **Choosing a line's section or date** stays the user's. Distil writes a date
  only when the material gives one.

### The steps

1. Re-read `Todo.md`. Name the thread plainly: the one the user names, or the
   only live thread of the only project whose `party` is among the page's
   parties, as the filing step says. When the material names no thread
   plainly, there is no thread: Distil writes as the append did, opening the
   line with `<Party>: `, and changes no other line.
2. List the thread's open lines (`## Inbox` and the others, by its link), and
   the lines finished lately:
   ```sh
   python3 System/skills/todo/todo.py finished --zone <Zone>
   ```
   It prints the lines ticked, expired or retired in the last 14 days, from
   `Todo.md` and the archives. **An action among them is not new**, whatever its
   wording, and nothing is written on that line. When the material asks for it
   again, after it was finished, add it with `again after <that day>: ` at the
   start of its words. The script does not add a line that says the same action
   as one of these for the same thread unless it starts with `again after`; a
   reworded one it cannot tell, so that is yours to leave out.
   Answer the four questions from the new material against them. Write the
   answers as JSON:
   ```json
   {"thread": "Pricing", "name": "Acme, pricing",
    "source": "[<short title>](../../Wikis/Meetings/wiki/sources/<slug>.md)",
    "done": ["<words of a line>"],
    "changed": [{"line": "<words>", "text": "<the whole new description>", "merge": false}],
    "new": [{"text": "<action>", "date": "YYYY-MM-DD", "waiting": false, "blocks": "<words of the user's line it blocks>"}],
    "retired": [{"line": "<words>", "reason": "<source link, else the call's source>"}]}
   ```
   `thread` is the link label as step 8 writes it (`Pricing`, or
   `Acme/Threads/Pricing/Pricing|Pricing` when two projects share a name); with
   no thread, give `"party"` instead. `merge: true` marks a rewrite that folds
   a step into a line, so the report counts it as merged.
3. **Attended, show before you apply.** Run it as a dry run first, show the
   user the before and after of every line they moved, and wait for the yes:
   ```sh
   python3 System/skills/todo/todo.py distil --zone <Zone> --changes plan.json --dry-run
   ```
   A dry run writes nothing. Inbox lines need no yes.
4. **Apply.** Add `--yes` only when the user has said yes to the moved lines
   shown; without it, or in a headless run (`GARRICK_HEADLESS=1` or
   `GARRICK_BACKGROUND=1`, with or without `--yes`), a moved line is proposed and never changed:
   ```sh
   python3 System/skills/todo/todo.py distil --zone <Zone> --changes plan.json [--yes]
   ```
   It edits `Todo.md` and `archive/` and leaves the commit to the caller,
   whose commit already names both (the wrap's step 11, the meetings skill's
   step 9). It prints the spoken report and any line it could not place: a
   line that no open line of the thread says, or that two say, is skipped and
   named, never guessed. It reaches only the open lines of that thread, matched
   by the full link target; a line with no thread link is reached only by a
   plan with `party`, and only with `--yes`. A phrase matches when it is the
   whole line text or a unique part of at least 12 characters.
5. **Report in the counts**, spoken as the script says it: "Distilled Acme,
   pricing: one added, two merged, one retired." When the thread is over its
   cap, say that you merged before adding.

### "Apply the todo proposals"

```sh
python3 System/skills/todo/todo.py proposals --zone <Zone>
```

lists what waits, each as its line and what would change, and marks one whose
line has gone. Show the list. On the user's yes, apply each through
`page_action.py` (`todo-edit`, `todo-retire` or `todo-done`, above), so each is
one commit with the wall check, then take it off the list:

```sh
python3 System/skills/todo/todo.py proposals --zone <Zone> --drop <id>
```

A proposal the user declines is dropped the same way. Without the status page,
edit the line by hand as its header says, commit `Todo.md` and `archive/` with
the wall check, and drop the proposal.
