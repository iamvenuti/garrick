# Reading and changing over remote access

What a connected assistant can do, inside [the zones you gave it](remote-reach.md).

## What can I ask?

| Ask | It uses | Good to know |
|---|---|---|
| "Where does Pricing stand?" | `thread_state` | The *Resume here* block |
| "What do I owe?", "what are my next actions?" | `owed` | Your to-dos. One next step for each thread when you ask for next actions. Both when you ask for both, each line once |
| "What did Dana say about the quote?" | `search`, `read` | Each result names its source and its date |
| "What is in Acme Review?" "What is in my library?" | `browse` | 20 lines at a time, newest first. It never names what is raw, in an inbox or archived, or an instruction file |
| "Add a to-do", "write a note", "tick it", "move it to Friday", "park it" | `save` | Up to ten changes in one zone, in one call. All are checked first: if one is refused, nothing is saved |
| "Make a project", "rename", "move", "undo", "wrap this" | `prepare`, then `execute` | You see what would change first |
| "Is this name free?" | `check_name` | Writes nothing |

"A to-do" or "a reminder" becomes a line in the Todo list. "A note" becomes a dated note in the thread, with its actions in the list. The answer names which of the two it became, and where. If it is the wrong one, say "remove that to-do": the line is retired, and nothing is deleted.

## What did you really change?

An assistant can say that it saved something when it sent nothing. Ask it "what did you really change?" The answer comes from Garrick's own record: the last ten changes in this chat's zone, for seven days, each saved, undone or not saved. It holds no words of a note. A change in another zone is "in another zone", with no place. A request that was refused leaves no record.

## Which changes show a preview?

A rename and a move: the paths that move, the notes that would be rewritten, and some of the lines. They run only with the value that the preview gave, once, within an hour, and only while nothing has changed since.

**Garrick cannot check that you saw the preview or agreed.** The assistant is told to show it to you and to run it only after you say yes. The value proves only that it was issued with that preview.

| Action | Its limits |
|---|---|
| `new-project`, `new-thread` | A party must be in the Parties table already. A new one is added at the Mac, because it decides which side of a wall a project is on |
| `rename`, `move` | The connection must read and write the zone. The old name is not kept as a heard name |
| `undo` | Takes back a rename, a move, a new project or a new thread that this connection made, while it is the last commit in the zone |
| `wrap` | Writes the resume point, the dated entry, the Todo lines and the mark of the next step in one commit, as at the Mac. It writes no memory pointer |

A name is one folder name: a path, or a link that leads out of the zone, is refused.

A connected assistant chooses the next step only in a `wrap`. To mark a line or take the mark off without one, use the app or a session at the Mac.

## Was it saved?

Each change is a commit through the zone's wall check, as if you pressed the button at the Mac. A checkpoint is the exception: it is a line in the note, which the next wrap saves.

| The answer | What it means |
|---|---|
| A receipt | Saved |
| Still running | Ask for the status |
| A receipt "of the earlier save" | The same request came twice. It was saved once |
| Refused: edits not saved to history, or a wrap is running | Nothing was written. Save or finish at the Mac first |
| It may or may not have been saved | It took more than seven minutes. Look at the Mac |

- **After a stop in the middle**, the next status call reads the zone's history and says once whether the change was saved, was not saved, or cannot be told. It never commits a second time. The five Todo line changes (tick, untick, new date, reword, retire) leave the same record as a note does. A checkpoint makes no commit and has no record.
- **A note is saved even when the Todo list has edits that wait.** Its actions then stay in the note and are not added later: add them at the Mac.
- **A list that stopped half way** is not taken up again. The answer says what was saved; send the rest as a new request.
- **Limits**: a note 4,000 characters, a to-do line 920, a prepared change one hour, a receipt seven days.

## Will the assistant ask me first?

Its app decides that, not Garrick. Look for the permission of each tool, and for the mode of the chat.

| Tools | Advice |
|---|---|
| Those that only read, and `status` and `check_name` | Marked read-only, so an app may run them without asking |
| `save` | Without asking, a note or a to-do is saved with no tap. A mistake is small and can be put back |
| `execute`, `session_start`, `session_send`, `session_approve` | **Keep them on ask.** A rename rewrites every note that links to the thread |

## Every tool and action

<!-- the actions, written by tools/reference_lists.py from the code: run it with --write -->

| From a connected assistant | Which |
|---|---|
| Works now (31) | `browse`, `check-name`, `checkpoint`, `file_link`, `list_files`, `move`, `new-project`, `new-thread`, `note-add`, `note-copy`, `note-edit`, `owed`, `park`, `places`, `read`, `read_file`, `recall`, `rename`, `save_file`, `search`, `thread_state`, `todo-add`, `todo-date`, `todo-done`, `todo-edit`, `todo-retire`, `todo-undo`, `undo`, `upload_link`, `wake`, `wrap` |
| Refused: waits for an approval at the Mac, which does not exist yet (4) | `chase`, `inbox-run`, `intake-answer`, `outbox-drop` |
| Refused: done at the Mac only (26) | `ask-desktop`, `band-update`, `channel-answers`, `close`, `commit-files`, `connected-service`, `copy-discard`, `copy-look`, `copy-replace`, `copy-undo`, `delete`, `hooks-refresh`, `layout`, `machine-role`, `new-project-party`, `note-open`, `open`, `read-guard`, `release-check`, `release-update`, `run`, `session-url`, `settings`, `walls-allow`, `walls-look`, `work-file` |
| Refused: planned for a later release (31) | `answer`, `bring-back`, `continue`, `example`, `files`, `finding`, `fix`, `intake`, `interview`, `knowledge`, `later`, `meetings`, `memory-preview`, `nurture`, `question-answer`, `question-close`, `question-decide`, `question-done`, `question-later`, `question-open-sections`, `question-work`, `setup`, `start`, `stop-using`, `suggestion`, `threads`, `todo`, `todo-next`, `todo-not-next`, `update`, `walls-unallow` |
| Garrick's own, never for an assistant (9) | `count-card`, `files-progress`, `files-stop`, `first-steps`, `jobs-note-hide`, `look-now`, `note-read`, `operations`, `remote` |

<!-- /the actions -->

A refused action is said to be refused, with the place where it is done. The file tools and the session tools are listed only for a connection you turn them on for. `extras/remote/manifest.json` has the reason for each.
