# Opening a thread, and wrapping it

You say it; your assistant does it. The whole procedure is in `System/skills/threads/SKILL.md`.

## What can I say?

| You say | What happens |
|---|---|
| "Open Acme pricing" | Two sentences: where it stands, and the next action |
| "Wrap Acme pricing", "wrap it", "close X", "hold this", "I'm being interrupted" | Saves where the thread stands. All of these are the same wrap |
| "Close for the day" | Every session used today wraps its own thread. One that is busy or waits for an answer is skipped and named. Nothing is quit |
| "Start the day" | In cmux: open cmux, and each tab comes back in its own session |
| "Is there a thread on freight?" | Looks in every zone, live, parked and finished. It opens and makes nothing |
| "Rename X to Y" | Renames it, its history files and the links to it |

### Also understood

- **"Back"** (or "where was I") resumes the thread whose note was written most recently and is not finished or parked.
- **"What's next"** offers one thing worth doing next.
- **"Catch me up"** says what changed in a zone's threads while you were away.

## What does a wrap do?

Your assistant writes what needs judgment: the *Resume here* block, the dated entry, which to-do lines to add or tick, and which of them is next. One command, `python3 System/tools/wrap.py`, does the rest: it locks the thread, writes the note and the to-do list, moves old entries to history and makes one commit through the zone's wall check. The steps did not change; only who carries them out.

A wrap asks nothing. What you say with it goes in as said: "wrap it, I was leaning towards the lower tier". Claude Code runs it in the background, so you can leave. A second wrap of the same thread cannot start while one runs.

A wrap and the app take turns in a zone. A tick or *Mark as next* that you press while a wrap saves waits for it, and a wrap waits for an action of the app. Each waits 45 seconds, then says that the zone is busy and changes nothing. A wrap whose note changed while it waited is a *conflict*.

## Did it save?

The command ends in one of these. Anything but *saved* puts every file back and leaves nothing of the wrap staged in git. The one exception: when the app or another session saved the list meanwhile, that list stays, so that nobody's tick is lost. The answer then names the lines of this wrap that are still on it. Run the wrap again: a line that is there already is not added twice. A note you edited by hand while the wrap ran stays too, and the answer says so.

| It says | It means | Do |
|---|---|---|
| *saved* | One commit holds it | Nothing |
| *refused* | The wall check stopped the commit | Take the material out, wrap again |
| *conflict* | Another session changed the zone or the note meanwhile | Wrap again |
| *failed* | The reason, in plain words | Fix that, wrap again |

A wrap writes only the thread's note (or the hub), the zone's `Todo.md` and `archive/`, the note's history files, and a pointer in your assistant's memory. That pointer is made of names and a path alone, because every zone's sessions load it.

## Where does the next step go?

| The next step | What the wrap does |
|---|---|
| Is yours to remember | Marks one line of the list `#next`, and writes `To-do: <the line>` in the note |
| Is for your assistant, for somebody else, or only matters when you open the thread | Writes it in the note in plain words. No line of the thread is marked, and each stays on the list |

The list and the note are saved in one commit. The wrap fails, with nothing written, when the words fit no open line or two, when you wait on somebody for that line, or when the same wrap ticks it. The words are the line's own, from its start. A wrap from an older chat, which knows nothing of the mark, still works: its step is a plain one. If it copies a `To-do:` row back, the row stays and nothing is marked that was not.

## When can I not wrap?

- **From another walled zone's folder.** A session opened in a walled zone saves only that zone's work. Wrap from the workspace's top folder or from that zone.
- **A project in `System/`.** A project that lives in `System/` is not wrapped by the command. To wrap it, move it into a zone first.
- **A lock left by a wrap that was killed** stops nothing for long: one older than ten minutes counts as gone. So does a `.wrap-….json` file beside a note: the next open or wrap removes it.

## How is a note kept short?

| Setting, in `System/garrick-settings.json` | As shipped | What it does |
|---|---|---|
| `history-months` | 6 | Older entries move to history files at a wrap; the newest five always stay |
| `note-max-words` | 4,000 | Then the oldest move until the note is under this |
| `resume-max-words` | 400 | A *Resume here* block over this is offered shorter |
| `resume-trim` | `ask` | `ask`: you get a shorter block as a change to accept. With `auto` your assistant writes the shorter block, 75% of the limit (300 words at 400), before it makes the call |

Nothing is lost: `history.py` confirms that each moved line is in a history file, and puts the note back if not. `history.py dry-run` lists what it would move.

## What if a session ended with no wrap?

"Open X" looks for it and asks you before it reads anything. By hand:

```sh
python3 System/tools/recover.py offer --zone Work --project Acme [--thread Pricing]              # one sentence, or nothing
python3 System/tools/recover.py read --zone Work --project Acme [--thread Pricing] --session ID   # after a yes
python3 System/tools/recover.py no --zone Work --project Acme [--thread Pricing] --session ID     # do not offer it again
python3 System/tools/recover.py save < items.json   # the items, through scaffold.py checkpoint
```

It masks secrets and leaves out a session that could have reached another walled zone. That is a wall for what this script gives: a session that can run commands could open the old session itself.
