# The wall check: what a commit is refused for, and the known gaps

A git hook runs `check.py --staged --walls-only` before each commit in a zone, in `Wikis/` and in a repository inside a project. A merge that completes on its own is checked the same way.

## Which files does it read?

- **Every text file of a project**, and the pages of both wikis.
- **The files of a zone that are in no project**: those at the top of the zone, such as `Todo.md` and `AGENTS.local.md`, those in `archive/`, and those in a folder whose name starts with a dot or an underscore. A file with no ending, or one that is not a note, is read too when it holds text.

It leaves out what waits in `Inbox/`, what git ignores, a copy of Garrick's own source, and what Garrick itself writes into every zone.

Each file counts twice: as the one that uses something, and as the one something is taken from. A file of a zone that is in no project never clears a copied line, whichever zone it is in.

## What does it refuse?

| In a file of one zone | Example |
|---|---|
| A link, an embed or a symbolic link to a file of another walled zone, or to a Meetings page of one | `[[260310-acme-kickoff]]` |
| The exact path of such a file, wherever it is written | `Zones/Work/Acme/Acme.md` |
| A whole copy of such a file | |
| Eight or more words in a row that such a file or page holds, and that are not common to your own files | a sentence pasted from a call |
| A link to a meeting page or question that names no zone | |
| A path into an assistant's folder, when only a project of another walled zone holds the file | `.claude/skills/pricing/SKILL.md` |
| Anything waiting in a zone's `Inbox/` or in `Wikis/Meetings/raw/inbox/` | |
| A page whose first lines could be read two ways, or whose zone does not exist | `"zone": Work` |
| A Knowledge page that names a zone or a party | |

It names the file, the line and the wall, never the words. A whole copy has no line. [What to do then](check.md#the-commit-was-refused-by-a-wall-what-now).

## What about a list that changes every day?

`Todo.md` is one file with many lines, so an allowance for it holds for how much crosses and from which files, not for the file as it is. Edit the rest of the list as you like. One more copied line, a line from another file, or a link where there was a copied line is refused again. The full check goes on naming the line, as *allowed*. In a project's note an allowance ends at the next change of the note. [Allow once](allow-once.md) has the rest.

A finished line that moves to `archive/`, and a project that is put away there, bring nothing new over a wall, so they are not refused again. A foreign line added on the way is.

## The wall check's known gaps

The check is for an honest writer's mistakes, as [the threat model](../principles.md#the-threat-model) says. It does not catch everything. A clean result means the implemented checks found nothing, not that nothing crossed.

| Kind | What passes |
|---|---|
| Names | No name is matched. A client's name typed into a file of another zone is not caught, in any spelling |
| Wording | A clean paraphrase. Wording moved rather than copied: only git history shows where it came from |
| Wording | A run of words that files of three zones or more hold: it counts as stock |
| Files | The contents of Word, PowerPoint and PDF. A document copied by hand into `Sources/`, or an attachment that was edited. An exact copy of a mail attachment is caught |
| Links | A link to a file that does not exist, or that Obsidian would not open |
| Paths | A path to a folder. A path built from a shell variable. A path in plain prose, unless it names a Meetings page |
| Paths | A name with shell signs in it, or of more than eight words, after a command. Quote it, or write its project |
| Repositories | Any change in one with no hook. The workspace's top folder has none |
| Resume points | A path in one that lands in another zone. Only the full check reports it |
| Merges | A fast-forward, a rebase and a cherry-pick bring commits in before a hook can refuse. After a merge, a rebase or an amend, a hook reports what crossed and how to undo it, and changes nothing. After a cherry-pick none does |
| First write | The hook runs at a commit. It does not stop a file from being written, a chat reply or anything sent |

- **To undo what a merge brought in**: `git reset --hard ORIG_HEAD` after a merge or a rebase, `git reset --soft HEAD@{1}` after an amend. The first also drops changes that are not committed, so look at `git status` before.
- **A hook of your own is never replaced.** The check warns, and gives the line to add to it.
- **By design** it does not read a form made to pass: a look-alike letter, an escaped name, a path in parts. See [SECURITY.md](../../SECURITY.md#what-is-not-a-vulnerability).
- **Git skips the hook** when `core.hooksPath` points elsewhere, or with `--no-verify`. The check warns about the first.

## Many notes repeat the same words. Is it a leak?

Perhaps only an old template. When hubs of two walled zones were made from one note template, its text reads as copied words. The Context tab then asks one question: *“Cedar” in Work repeats wording from 10 projects of Home. The same wording is in 10 notes of this zone, so it may be text from an old note template.*

- *It is an old template*: your assistant puts a copy in `System/templates.local/`, where its words are common to every zone, or takes the text out of the notes.
- *Show me the findings one by one*: it lists them by file and zone.

Neither changes a file by itself, and no commit passes that did not pass before.
