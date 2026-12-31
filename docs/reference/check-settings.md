# Settings for the check, a project and the length of a note

All of these are optional. Ask your assistant to set one, or edit the file.

## What can a project's hub say?

| Key in the hub's frontmatter | Means |
|---|---|
| `layout: thread-first` | Separate jobs: each thread has its own papers and resume point. `scaffold.py layout` switches it |
| `anonymous: true` | What the project makes names nobody: its deliverables are read for the other parties of its zone and their people. A list, `anonymous: [Cedar Labs]`, adds names |
| `share: <folder>` | Its files also live on a shared drive, so a path that is not here is not reported |

A project about the workspace itself can live in `System/<Project>/`, with `type: project` and no zone.

## What goes in `System/garrick-checks.json`?

| Key | As shipped | Means |
|---|---|---|
| `parent-links` | none | Zones where each note of a project carries `parent:`, a link to its thread or hub |
| `note-links` | none | Zones where hubs and threads name a note as a link, never as a path in backticks |
| `todo-labels` | none | Zones where each open action opens with its thread's link |
| `word-budgets` | `{"root": 800, "other": 1000}` | The most words an `AGENTS.md` may hold; each `AGENTS.local.md` has the same, counted on its own |
| `retired-skills` | none | A skill you retired, and the one that does its job now |
| `raw-accepted` | none | A raw record you changed on purpose, and the commit of that change |
| `as-shipped` | `["System/tools/"]` | Garrick's files that you never change here, by the start of their path |
| `todo-expire-days` | 14 | Days a line that nobody sorted waits before it moves to the expired archive |
| `todo-chase-days` | 7 | Days ahead the sweep sets the day to chase; `0` sets none |
| `todo-thread-cap` | 5 | Open lines one thread should hold; `0` for no cap. No line is ever dropped |
| `todo-inbox-order` | `first-seen` | Or `thread`, by the thread's name |
| `memory` | not set | The folder where your assistant keeps its memory, or a list. For Claude Code it is `memory` under `~/.claude/projects/`, in the folder named for the workspace's path. Without it, no memory is checked or corrected |
| `nurture-weights` | see [Nurture](nurture.md#what-is-context-debt) | What each kind of finding weighs |
| `nurture-threshold` | 40 | The debt above which the morning digest says so |

The four `todo-` keys take one value, or one for each zone: `{"Work": 14, "Personal": 30}`. The check says when the file does not read, or a key or a zone in it does not exist.

## What goes in `System/garrick-settings.json`?

| Key | As shipped | Means |
|---|---|---|
| `history-months`, `note-max-words`, `resume-max-words`, `resume-trim` | 6, 4000, 400, `ask` | [How a note is kept short](wrap.md#how-is-a-note-kept-short) |
| `meetings-concise` | not set | The day you turned the short format of meeting pages on. Pages filed after it are held to `meeting-max-words`, 450 |
| `tidy` | `auto` | Garrick shortens a note or a resume point that is over its limit by itself, one commit each, with *Undo* on the Context tab: after a Refresh you press, and up to ten pages, for up to 3 dollars, in the [nightly run](jobs-nightly.md#what-the-night-tidies). `ask` makes them questions |

With `tidy` on `auto`, Garrick never touches a page you left as it is, a meeting page, a to-do list or the memory index, nor a page or a zone with changes that are not saved yet.
