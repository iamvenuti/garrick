# The nightly job

`gr-nightly` runs at 05:15, eight steps in order. Each step runs whatever happened before it, and has a time limit of its own.

| Step | What it does | Limit |
|---|---|---|
| `hooks` | Puts the wall check in each repository that lacks it. A hook of yours is left as it is, and the Context tab asks about it | 30 seconds |
| `nurture` | The full check, and [the fixes with one right answer](#nurturing-the-context-each-night) | 21 and a half minutes |
| `answers` | [Works in the answers](#how-are-my-answers-worked-in) you gave on the Context tab | 10 minutes |
| `tidy` | [Tidies small things](#what-the-night-tidies) | What the steps before left, 20 minutes at most |
| `effort` | Keeps the day's time and cost totals | 5 minutes |
| `recall` | Keeps new sessions and brings [Recall](recall.md) up to date. What does not fit waits for the next night | 3 minutes |
| `nightly.local` | [Your own checks](#can-i-add-checks-of-my-own) | 10 minutes |
| `status` | The app's duties: the check's result, the release check, the graph | 8 minutes |

Without the Garrick app, `answers`, `tidy`, `effort` and `status` are skipped. Any step that fails makes the job red, and the job's panel says which. `nightly.py --only recall` runs one step.

When *Check for updates* is on, the job also asks GitHub whether a newer Garrick is out, and tells you once for each release. It never updates.

## Nurturing the context each night

The `nurture` step runs the [Nurture](nurture.md) fixes that have exactly one right answer, with no assistant: a link broken by a rename, a missing date in a deliverable's name, a thread missing from its hub's list, a status word, a path that leads to one note, a missing `parent:`.

- **Wall, attribution and judgment findings never change overnight.** They wait in the day's report, `System/generated/nurture/`, for you to say "nurture the context". So does a person's link to a workplace.
- **It commits only the files it changed**, by name, after the wall check, hook or no hook. A file with changes not committed is left alone. A refused commit is put back.
- **It cannot read a cloud folder**, so it uses the last saved comparison of [published copies](published.md).
- **With `--digest`** it sends one line in counts: what it fixed, what waits, and which request helps when [the debt](nurture.md#what-is-context-debt) is high. With nothing to say it sends nothing.
- **Nothing fades overnight.** The line can say that pages are old enough to [fade](fading.md).

`--scope Zones/Work` keeps it to one zone or wiki.

## How are my answers worked in?

One assistant call for each answer, the oldest first, for one place at a time, so that no call holds two zones' answers. It reads, writes pages and commits nothing; the step commits the pages that belong to that answer, through the wiki's hooks.

| What happened | What you find |
|---|---|
| Worked in | The question is closed |
| It could not be: a spending limit, an unclear answer, a refused commit | The question again on the Context tab, with the reason |
| Refused by a hook | The pages as they were, with a copy of the refused ones in the wiki's `.git/garrick-put-back/` |
| No time left | It waits for the next night |
| Stopped at the time limit on two nights | The Context tab says that it is too long. Work it in yourself |

A page that somebody else edited meanwhile is neither committed nor put back, and the log says how many.

## What the night tidies

Three things: a note that does not say which thread or project it belongs to, a link whose name both wikis hold, and a project page or thread note that is too long and has sections that can stand alone.

- **The assistant only chooses.** It has no tools, sees only what the page's own zone may see, and answers with numbers. The script writes.
- **It never touches** a long meeting page, a to-do list, the memory index, a raw record, an archive, *State of play*, or a page with a finding about a wall or about whose material it is.
- **Every paragraph is counted** before the commit. If one is missing, or the wall check refuses, the step puts back what it wrote.
- **Your own text wins.** A page that changed meanwhile stays as you saved it. Text saved in the very moment of the commit is in the same change, and the row says so.
- **At most** 10 pages, 10 calls and 3 dollars a night, inside [the limits all jobs share](jobs-assistant.md#what-does-it-spend).

Each page is one commit under *Tidied for you* on the Context tab, with *Undo*. After an *Undo* the page is left alone until it changes. Settings, *Older pages*, *Tidy small things by itself* turns it off.

## Can I add checks of my own?

Yes: an executable file, `System/jobs/nightly.local`. Garrick never ships or changes it. It runs in the workspace, and exit 0 means that all is well.

- Print counts and paths, never a note's text: what it prints goes to the log.
- Call no assistant from it. Write [a job of its own](jobs-own.md) for that.
- If it commits, let the hook run: never `--no-verify`.
- What it leaves running in the background is stopped when it ends.
- A file that is not executable is skipped, and the job shows amber.
