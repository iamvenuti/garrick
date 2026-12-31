# Extra: the Garrick band, a Claude Code mod

A session opened in a thread folder doesn't know where it is until the assistant has read the thread note. That takes a turn, and the answer scrolls away. When the assistant names a file in a reply, the path is plain text, so you go to Finder and look for it. `garrick-band` fixes both in Claude Code, and spends no tokens until you press one of its buttons.

It is Claude Code only, and on in every install where Claude Code is. Core Garrick never depends on it. It displays what your notes already say and enforces nothing, so a Codex session misses only the display.

## What it shows

Above the prompt, two lines beside the mark:

```
█ ▀▀  Garrick · Work › Acme › Pricing · 42%
█ ██  Wrap  Clear  Close  Finder  Note
```

- The Garrick mark, a 4×2 tile of terminal cells drawn with half blocks, as tall as the two lines, so the terminal needs no image support.
- `Garrick · <Zone> › <Project> › <Thread>`, with the note's `status` named only when it is not active: yellow for parked, grey for done, grey for any other word. An active thread shows no word. Then how full the context window is, as a whole percentage: dimmed up to 60%, red above it, the point where it is time to wrap and clear. It is the status line's own figure, from the mods API's plain usage call, which costs nothing and counts no tokens, and it is read again after every turn. Before a session's first reply, from *Clear* or `/clear` until the new conversation's first reply, and just after a compaction, there is no figure yet, and the band shows none.
- A row of buttons, all at one weight. Click one, or press ctrl+x tab to reach the band and then its letter:
  - *Wrap* (`w`) and *Resume* (`r`) share one slot, which follows the record. *Wrap* asks the assistant to rewrite the Resume here block and add today's dated entry, the rules' "wrap X": it asks nothing and, in Claude Code, runs the wrap in the background so you can leave. *Resume* asks where the thread stands and what comes next, the rules' "open X". The band shows *Wrap* when a turn has begun since the last wrap of the thread finished, and *Resume* after a wrap has finished in this session's last turn, or in a session with no turn yet. A write to the Resume here block by any other route is no wrap and leaves *Wrap* on offer. A wrap that is running shows as *Wrapping…*, with no button, and cannot be started a second time. The band takes the lock itself when you press *Wrap*; a wrap that dies leaves *Wrapping…* showing for up to ten minutes, until its lock expires. A finished or parked thread has neither.
  - *Clear* (`c`) runs `/clear`, which starts a new conversation in the same folder. The band stays. `/resume` brings back the conversation you cleared.
  - *Close* (`q`) ends your work on the thread: it wraps the thread if it needs it, then closes the session where it runs. See [Close](#close).
  - *Finder* (`f`) shows the thread note in Finder, on a Mac.
  - *Note* (`n`) opens the thread note, in the app your Mac opens a `.md` file in. It is offered wherever there is a note. To open notes in another app, make that app your Mac's app for `.md` files. It opens only a plain file: a note that is a symbolic link, a folder or a program is not opened, and the band says so.

  *Finder* and *Note*, here and in the Resume here pane (where *Note* reads *Open the note*), follow Settings › Opening work on the [status page](../../docs/app/settings.md#settings): *Note* only while *Open the note* (`note`) is switched on, *Finder* only while *Reveal in Finder* is. The band reads `launchers` in `System/garrick-settings.json` when the session starts and after every turn. With no `launchers` saved, or a file that does not read, both are offered as above.

  At a project whose hub has no Resume here block because each thread keeps its own, *Wrap* asks the assistant to wrap the thread this session worked on, and the hub too if its status changed. When the session touched no thread, it says so and stops. `/garrick resume` asks where each live thread stands, and `/garrick note` shows every live thread's block. Parked and done threads are left out.

  Where there is no thread note above the folder, such as `System/`, the workspace root or a wiki, there is nothing to resume, wrap or show, so the band offers *Clear*, *Close* and *Finder*, which shows the folder. In a wiki, *Note* opens its `wiki/index.md`.

When the band is older than the workspace, a third, dim line says so: "Old band: Garrick › Settings › About › Update the band, or ask Claude." It is kept to 70 characters, because the desktop app cuts a line that does not fit. *Update the band* is in the Garrick app; where there is no app, ask your assistant. The band reads the `VERSION` file of the Garrick it runs from (two folders above the plugin) and the workspace's `System/garrick-version.json` when the session starts and after every turn, and compares their commits. It says nothing when they match, when a file does not read or names no commit (a clone's `VERSION` names none), or when the band's date is later than the workspace's. `python3 System/tools/check.py --version` and the status page report the same mismatch, with both commits.

The update keeps the copy current. The copy the installer keeps, at `~/Library/Application Support/Garrick/garrick`, is replaced from the newer Garrick by every update that changes the band: the old copy is moved beside it with its commit in the name, never deleted, so the path in your settings stays the same. When the band runs from a release download of your own that sits outside the workspace (its `VERSION` names a commit and the folder is not a git clone), `python3 update.py --apply` lists a step for it: it downloads the release the workspace now runs from GitHub, checks the old copy against the release it names, moves the old copy beside itself with its commit in the name (it never deletes it), and puts the new one in its place, so the path in your settings stays the same. A copy whose files differ from its release, and a clone, are left as they are, and the report prints the command that updates them: `git -C <folder> pull`, or a download and a new path in `~/.claude/settings.json`.

The band does not repeat what the session already shows: no Resume here paragraph, and no echo of your last prompt or the step the assistant is on.

Outside any project it shows the mark and where you are, such as `System` or `Wikis › Meetings`. It reads the note again after every turn, so a wrap shows up straight away.

How the slot is decided, with no model: the band compares the time the last wrap of the thread finished with the time the session's last turn began. A running wrap is known from a lock file the wrap writes in `System/generated/` (`wrap-<note path>.lock`, from `System/tools/wrap_lock.py`) and removes when it ends; a lock older than ten minutes counts as gone. The wrap tool (`System/tools/wrap.py`) writes the time the wrap finished beside the lock (`wrap-<note path>.done`), once the wrap's commit has succeeded, and *Close* reads the same record to know the session was wrapped. A wrap that failed or whose commit was refused makes the tool release the lock with `end --abandon`, which removes it and writes no record, so the band still offers *Wrap*. The note's own modification time is not used, so a job, a checkout or an ordinary edit cannot move the slot. If there is no record, the band offers *Wrap*, which the lock keeps single.

The `[-]` at the band's right end is Claude Code's own: it folds the band, and `[+]` or ctrl+x ctrl+a opens it again. `/garrick hide` takes the band away altogether, and `/garrick` brings it back. `/garrick` always shows the band and never toggles it, because a mod cannot tell whether Claude Code has the band folded. It also works while a turn runs. `/garrick wrap`, `/garrick close`, `/garrick finder` and `/garrick open` do what the buttons do, and bring back a hidden band. With the launcher switched off in Settings, `/garrick open` answers "Opening the note is switched off in Settings › Opening work." and opens nothing, and `/garrick finder` the same for Finder. Two more have no button:

- `/garrick resume` asks the assistant to read the Resume here block and say where the thread stands and what comes next, the rules' "Open X", as saying "open X" does. You get the answer in the conversation, where you can carry on from it.
- `/garrick note` shows the whole Resume here block of the thread note in a pane. It reads the file and sends nothing to the model. The pane draws it as a reply is drawn, with tables and emphasis, and wikilinks and file paths become links that a click opens. Its *Open the note* and *Reveal in Finder* show the whole note.

In the assistant's replies, a path in backticks becomes a link, so Cmd-click opens the file in its default app, or a folder in Finder:

- A span counts as a path when it has a `/` or a file extension, so `claude plugin test` stays plain. Code fences are left alone.
- Absolute and `~/` paths link when the file exists. Anything else is matched against an index of the workspace: a full path, a partial one (`Deliverables/x.xlsx`) or a bare file name. When two files match, the one under the session's folder wins; otherwise the span stays plain, so you never get a dead link.
- A file written in the turn is not in the index yet. The mod looks for it under the session's folder and under each folder above it, up to the workspace root and never higher, so a path written relative to the project or the zone links too. A path with `..` stays plain.
- The index is one `find` over the workspace when the session starts and after every turn. It skips `.git`, a notes app's settings folder, `node_modules`, `__pycache__` and `.trash`, and `find` doesn't follow symlinks, so a cloud folder linked into the workspace is never walked.
- Only the drawing changes. The stored reply keeps its plain text.

How it finds the note: from the folder the session started in (a `cd` the assistant runs in a command does not move it) it walks up to the workspace root, the first folder holding `System/rules.md`. The first folder on the way that holds a note with its own name, `<Folder>/<Folder>.md`, is the thread or project. To show the band it only reads files and the usage figure, and never calls a model. *Wrap*, *Close* (when it needs a wrap) and `/garrick resume` send a prompt in your name, only when you ask. It runs these processes: that `find`; `stat` to check that a note is a plain file; `open` when you press *Finder* or *Note*; `desk close --session <id> --yes` when you press *Close* in cmux.

## Close

*Close* (`q`), or `/garrick close`, is for the end of a day's work on a thread: one press instead of Wrap, waiting, and closing the session by hand.

1. **It wraps first, unless there is nothing to wrap.** A session counts as wrapped when its last turn rewrote the Resume here block (from *Wrap*, `/garrick wrap`, or a turn of your own that did) and no turn has run since. A session with no turn yet, a finished thread, and a folder with no thread note, such as `System/`, have nothing to wrap. Otherwise Close sends the *Wrap* prompt with one addition: the wrap runs in front and asks no question, since the session ends when the note is written, and it goes on only when that turn ends with the block rewritten. While a wrap is already running on the thread (the lock above), Close starts none and closes nothing; press it again once the wrap has landed. At a project kept in threads, it is the live threads' blocks that must change.
2. **It fails closed.** If the wrap ends with a question, an error or an interruption, or leaves the block as it was, the session stays open and a toast says why, as "Not closed: the wrap is waiting on you." Press Close again once it is answered. Close never cuts off a turn that is running: pressed during one, it says it will wait, and wraps when the turn ends. Pressing it again meanwhile does nothing. It acts a moment after the wrap turn has ended, never inside it.
3. **It closes the session where it runs.**

   | Where | What Close does |
   |---|---|
   | cmux | runs `desk close --session <this session> --yes`, so the [desk](../../docs/extras/cmux.md) closes the tab once it sees the session idle (it tries three times, two seconds apart, while the transcript catches up). The tab leaves tomorrow's restore, as with "close the Pricing tab". Needs the `desk` command on your PATH. If the desk refuses, the session stays open and the toast gives its reason. The band takes it to be in cmux when `CMUX_SURFACE_ID` is set, as cmux sets it in each tab |
   | Claude desktop app | wraps, then says "Wrapped. Archive this session from the sidebar." The mods API has no call that ends a session or archives it, so the band does neither |
   | a plain terminal | runs `/exit`; if Claude Code will not run it from a mod, "Wrapped. Type /exit to close this session." |

The conversation is never deleted: `/resume` brings it back, and in the desktop app so does the archive.

## Load it

You need Claude Code 2.1.289 or later. This version was tested on 2.1.295. The mods API is new and may change between Claude Code releases.

It comes on with every install. Where Claude Code is installed (`claude` on the PATH or in its usual places, or a `~/.claude` folder), `install.py` keeps a copy of the Garrick it runs from at `~/Library/Application Support/Garrick/garrick`, outside the workspace, and adds its `extras/mods/garrick-band` to `CLAUDE_CODE_PLUGIN_DIRS` in the `env` block of `~/.claude/settings.json`:

```json
{
  "env": {
    "CLAUDE_CODE_PLUGIN_DIRS": "/Users/you/Library/Application Support/Garrick/garrick/extras/mods/garrick-band"
  }
}
```

Any paths already there are kept, and the file as it was is kept beside it as `settings.json.garrick-backup-<time>`. A settings file that does not read as JSON, such as one with a comment in it, is left as it is, and the installer says what to add by hand. A band your settings already name, from a Garrick you keep yourself, is left as it is. Every update keeps it on: it adds the line if it is missing and refreshes the kept copy. The first update to a Garrick that does this turns the band on once for a workspace that never said, and says so.

To try it in one session without the installer:

```sh
claude --plugin-dir /path/to/garrick/extras/mods/garrick-band
```

To turn it off and keep it off, set `"band": false` in `System/garrick-settings.json`, or ask your assistant to turn the band off, then remove its path from `CLAUDE_CODE_PLUGIN_DIRS`. No install or update adds it again. In a workspace set up on this Mac, `python3 System/tools/check.py` warns when Claude Code is installed, the band is not loaded and it was not turned off.

## Check it

From `extras/mods/`:

```sh
claude plugin validate garrick-band
claude plugin test garrick-band
```

The repository's test suite runs both when `claude` is installed, and CI runs them on the tested version.

## What it needs, costs and sends

<!-- facts: mods, written by tools/extras_page.py from extras/*/extra.json: change the manifest, then run it with --write -->

- **Needs** Claude Code: the band is a Claude Code mod.
- **Setup:** None: the install and the update turn it on.
- **Cost:** Nothing.
- **Leaves this Mac:** nothing.
- **The check looks for:** nothing beyond its being installed.

<!-- /facts: mods -->
