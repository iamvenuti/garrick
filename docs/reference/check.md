# The check: what it looks at, and what to do with a finding

Ask "Run the workspace check and explain any findings", or:

```sh
python3 System/tools/check.py
```

It reads and changes nothing. An **error** breaks a rule; a **warning** is something to look at. A clean result means that the checks found nothing, not that nothing crossed a wall: see [coverage and limits](../principles.md#what-the-check-covers).

## Which options are there?

| Option | What it does |
|---|---|
| `--ear` | Three sentences, to be read aloud |
| `--json` | For another program |
| `--quick` | Leaves out the comparison of wording, which takes most of the time |
| `--walls-only` | The wall check alone |
| `--staged` | What is about to be committed: each zone's hook runs this with `--walls-only` |
| `--changed A..B` | The wall check over what those commits changed. It reports and refuses nothing |
| `--install-hooks` | Puts back a missing hook in a zone, a wiki or a repository inside a project |
| `--walls-cases` | Tries the table of wall cases against your own zones |
| `--refusals` | The last 30 days of wall refusals, by kind and day |

It ends with 0 when there is no error, 1 when there is one, 2 when it finds no workspace.

## What does it look at?

<!-- the checks, written by tools/reference_lists.py from the code: run it with --write -->

| Part | A finding says that a page or a file | Who settles it |
|---|---|---|
| Instruction files | is an instruction file that stops Claude Code reading Garrick's own | You decide |
| Instruction drift | is an instruction file that says too much, or differs from what Garrick shipped | Listed |
| Check settings | holds check settings that cannot be read, so a check you switched on may be off | You decide |
| Unfinished install | still holds a blank from the template it was made from | Listed |
| Context | has a row about a zone or a party that cannot be read as it stands | You decide |
| Learned entries | was learned, and does not say where it came from | Listed |
| Zones | lacks a part every zone has | Listed |
| Commit hooks | does not run the wall check before a commit | You decide |
| cmux | has a cmux setting that Garrick expects to be different | Listed |
| Skills | is a skill, or a link to one, that is out of step with the rest | Listed |
| Names | has a name that is hard to say or to tell apart by ear | Listed |
| Projects | is a project page that lacks something Garrick reads | Listed |
| Threads | is a thread note that lacks something Garrick reads | Listed |
| Changed facts | has a changed fact that does not read: no date stands between its two values, or they are the same | Listed |
| Resume points | has a resume point that does not match the thread's files | Listed |
| Deliverables | has a name or a row that Garrick cannot read | Listed |
| Anonymous projects | names a party or a person, in a project that is meant to name nobody | You decide |
| To-do lists | is a to-do list with lines Garrick cannot read well | Listed |
| Questions | is a question page that is not written the way the others are | Listed |
| Decisions | is a decision page that is not written the way the others are | Listed |
| Links | has a link that may lead into another zone | You decide |
| Meeting pages | is a meeting page whose zone or record is not clear | You decide |
| Person pages | is a person's page with a date Garrick cannot read | Listed |
| Walls | points into private material from another zone | You decide |
| Project sources | came by a mail that is not filed yet, so nothing says whose it is | You decide |
| Inboxes | came in and was saved before it was filed, so nothing says whose it is | You decide |
| Knowledge wiki | is in the Knowledge wiki and may hold what somebody told you in confidence | You decide |
| Raw records | is a record that changed after it was filed | You decide |
| Generated files | holds pages that a tool builds out of every zone, and they are kept in the history, or can be | You decide |
| Recall indexes and sessions | holds text of past sessions or a search index, and it was about to be kept in the history | You decide |
| Kept choices | holds choices that are not in the history yet | Listed |
| Review record | has a row in the review record that Garrick cannot read | Listed |
| Updates to merge | differs from what Garrick shipped: something is missing, was changed here, or waits to be merged | You decide |
| Connector tools | has a service that waits for your answer in Settings, so its results are not checked against the walls | You decide |
| Guard hooks | names a read guard that does not run as it should | You decide |
| Machines | says that the workspace is on another computer or in another folder | You decide |
| Extras | is an extra that is installed and not fully set up | Listed |
| Home setting | holds a setting that nothing reads any more | Listed |

<!-- /the checks -->

*You decide* means that the Context tab asks you. *Garrick* means that it tries the fix itself. *Listed* means that it stands in a closed line, with the reason.

## The commit was refused by a wall. What now?

The hook runs in each zone and in `Wikis/`. It names the file and the wall, never the words.

1. Take the material out, and commit again. That is nearly always right.
2. If the refusal is a false alarm, you can let that one through. Only you: an assistant names the file and this command, and stops.

```sh
python3 System/tools/check.py allow Zones/Work/Acme/Notes.md               # lists the file's refusals, each with its id
python3 System/tools/check.py allow Zones/Work/Acme/Notes.md 3f9a1c2b7d
python3 System/tools/check.py allow --remove Zones/Work/Acme/Notes.md 3f9a1c2b7d
```

It works only in a terminal you type in. It holds for that refusal in that file while the file stays as it is: edit the file and the refusal comes back. In a list such as `Todo.md` it holds while nothing more crosses. [Allow once](allow-once.md) says more, with the button in the app.

An application's install path that a walled zone also holds, such as `/Applications/Birch Viewer.app/Contents/MacOS/Birch Viewer`, does not hold a file back. Anything else the check holds back is passed with `check.py allow`, from a terminal.

`git commit --no-verify` skips the check altogether. It is yours alone: your assistant is told never to use it unless you ask.
