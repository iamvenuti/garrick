# The wall check: what a commit is refused for, and the known gaps

A git hook runs `check.py --staged --walls-only` before each commit in a zone, in `Wikis/` and in a repository inside a project. A merge that completes on its own is checked the same way.

## What does it refuse?

| In a file of one zone | Example |
|---|---|
| A link, an embed or a symbolic link to a file of another walled zone, or to a Meetings page of one | `[[260310-acme-kickoff]]` |
| The exact path of such a file, wherever it is written | `Zones/Work/Acme/Acme.md` |
| A whole copy of such a file | |
| Eight or more words in a row that such a file or page holds, and that are not common to your own files | a sentence pasted from a call |
| A link to a meeting page or question that names no zone | |
| Anything waiting in a zone's `Inbox/` or in `Wikis/Meetings/raw/inbox/` | |
| A page whose first lines could be read two ways, or whose zone does not exist | `"zone": Work` |
| A Knowledge page that names a zone or a party | |

It names the file and the wall, never the words. [What to do then](check.md#the-commit-was-refused-by-a-wall-what-now).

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
