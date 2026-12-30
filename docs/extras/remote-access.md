# Extra: remote access

<a id="extra-remote-access-preview"></a>

Remote access lets an assistant on your phone, or on another computer, work with your workspace over a remote connection. It can read a thread, answer follow-up questions, and save a note or an action, by voice where the assistant supports voice. The workspace stays on your Mac. Nothing is served until you turn remote access on in Settings, at the Mac.

It is separate from [phone access](phone-access.md), which uses your assistant provider's own remote features and gives the phone the same reach as the desktop session. Remote access is Garrick's own service, with its own sign-in and its own limits on what a phone may see.

You can sign in from Claude, from ChatGPT, or from an app that returns the sign-in to this computer. What the connection reads goes to that assistant's provider. A connection reaches no zone until you turn that zone on for it in Settings. To keep a zone private, leave it off.

## What it does now

A connected assistant gets eight read tools: `places`, `thread_state`, `search`, `read`, `owed`, `browse`, `list_files` and `read_file`. `owed` takes a `kind`: the to-do lines, the next actions, or both, which is what it gives without one. A to-do line can be ticked by the words it gives, and one that cannot is marked. For a small change, or a few at once, it gets `save`. For the rest it gets three tools that work together: `prepare`, `execute` and `status`. `check_name` says whether a name is free. Three tools move a whole file, and are listed only for a connection you turn files on for: `save_file`, `upload_link` and `file_link` (see [Whole files](#whole-files)). Four are listed only for a connection that may [give a session work](#give-a-session-work-from-the-chat): `session_send`, `session_read`, `session_cancel` and `session_approve`. Five more tools, for a [Claude Code session](#start-a-claude-code-session) on the Mac, are listed only for a connection you turn them on for: `session_preview`, `session_start`, `session_list`, `session_end` and `session_status`. The others serve nineteen actions: a note, a draft copy of a note, a change to a note the connection made, the six Todo actions, park, wake, checkpoint and wrap, and six that check a name, make a project or a thread, rename, move and undo. Everything else is listed below with the release that plans it, so a partial service is never mistaken for a complete one. Of the verbs, 19 work now, 26 are done at the Mac only and never from a remote assistant, 4 wait for your approval (which does not exist yet, so they are refused), 8 are internal and 20 are planned for a later release. *At the Mac* means what it says: wall looks and allowances, the read guard, the computer's role, connected services, channel answers, settings, updates, starting a job, committing files, a project's layout, a new party, delete, settling a draft copy, and the verbs that open something on the Mac. A remote assistant that asks for one is told it is done at the Mac. No release plans to serve them.

<!-- manifest -->
| What | Kind | Disposition | Planned | Why |
|---|---|---|---|---|
| `check-name` | verb | Served | now |  |
| `checkpoint` | verb | Served | now |  |
| `move` | verb | Served | now |  |
| `new-project` | verb | Served | now |  |
| `new-thread` | verb | Served | now |  |
| `note-add` | verb | Served | now |  |
| `note-copy` | verb | Served | now |  |
| `note-edit` | verb | Served | now |  |
| `park` | verb | Served | now |  |
| `rename` | verb | Served | now |  |
| `todo-add` | verb | Served | now |  |
| `todo-date` | verb | Served | now |  |
| `todo-done` | verb | Served | now |  |
| `todo-edit` | verb | Served | now |  |
| `todo-retire` | verb | Served | now |  |
| `todo-undo` | verb | Served | now |  |
| `undo` | verb | Served | now |  |
| `wake` | verb | Served | now |  |
| `wrap` | verb | Served | now |  |
| `recall` | skill | Served | now | Answered by the read tools. |
| `browse` | read tool | Served | now |  |
| `list_files` | read tool | Served | now |  |
| `owed` | read tool | Served | now |  |
| `places` | read tool | Served | now |  |
| `read` | read tool | Served | now |  |
| `read_file` | read tool | Served | now |  |
| `search` | read tool | Served | now |  |
| `thread_state` | read tool | Served | now |  |
| `file_link` | file tool | Served | now | Off for a connection until the owner turns files on in Settings. |
| `save_file` | file tool | Served | now | Off for a connection until the owner turns files on in Settings. |
| `upload_link` | file tool | Served | now | Off for a connection until the owner turns files on in Settings. |
| `chase` | verb | Owner approval | in a later release | Drafts a message to a person who owes an answer. |
| `inbox-run` | verb | Owner approval | in a later release | Files the contents of an inbox. |
| `intake-answer` | verb | Owner approval | in a later release | Answers a question about where a filed item belongs. |
| `outbox-drop` | verb | Owner approval | in a later release | Drops a queued action for good. |
| `ask-desktop` | verb | At the Mac |  | Opens the desktop app with a question. It opens at the Mac. |
| `band-update` | verb | At the Mac |  | Replaces software on this computer. It is done at the Mac. |
| `channel-answers` | verb | At the Mac |  | Changes how a channel answers. It is changed at the Mac. |
| `close` | verb | At the Mac |  | Closes a tab on this computer. It closes at the Mac. |
| `commit-files` | verb | At the Mac |  | Commits files that the owner has not reviewed. It is done at the Mac. |
| `connected-service` | verb | At the Mac |  | Turns a connected service on or off. It is changed at the Mac. |
| `copy-discard` | verb | At the Mac |  | Settling a draft copy is the owner's, on the Context tab at the Mac. |
| `copy-look` | verb | At the Mac |  | Settling a draft copy is the owner's, on the Context tab at the Mac. |
| `copy-replace` | verb | At the Mac |  | Settling a draft copy is the owner's, on the Context tab at the Mac. |
| `copy-undo` | verb | At the Mac |  | Settling a draft copy is the owner's, on the Context tab at the Mac. |
| `delete` | verb | At the Mac |  | Deletes a project or a thread for good. It is done at the Mac. |
| `hooks-refresh` | verb | At the Mac |  | Replaces the guard hooks on this computer. It is done at the Mac. |
| `layout` | verb | At the Mac |  | Changes how a project is laid out. It is changed at the Mac. |
| `machine-role` | verb | At the Mac |  | Sets the role of this computer. It is set at the Mac. |
| `new-project-party` | verb | At the Mac |  | Adds a party, which decides which side of a wall a project is on. It is added at the Mac. |
| `note-open` | verb | At the Mac |  | Opens a note on this computer. It opens at the Mac. |
| `open` | verb | At the Mac |  | Opens a tab on this computer. It opens at the Mac. |
| `read-guard` | verb | At the Mac |  | Changes what an assistant may read. It is changed at the Mac. |
| `release-check` | verb | At the Mac |  | Looks for a new Garrick. It is run at the Mac. |
| `release-update` | verb | At the Mac |  | Replaces the software that serves the request. It is done at the Mac. |
| `run` | verb | At the Mac |  | Starts a scheduled job on this computer. It is started at the Mac. |
| `session-url` | verb | At the Mac |  | Opens a session in an app on this computer. It opens at the Mac. |
| `settings` | verb | At the Mac |  | Changes the workspace settings. They are changed at the Mac. |
| `walls-allow` | verb | At the Mac |  | Changes what a wall lets through. Only the owner decides that, at the Mac. |
| `walls-look` | verb | At the Mac |  | Shows the words a wall holds back. Only the owner sees them, at the Mac. |
| `work-file` | verb | At the Mac |  | Opens a file of the work on this computer. It opens at the Mac. |
| `answer` | verb | Not yet | in a later release |  |
| `bring-back` | verb | Not yet | in a later release |  |
| `continue` | verb | Not yet | in a later release |  |
| `example` | verb | Not yet | in a later release |  |
| `files` | verb | Not yet | in a later release |  |
| `finding` | verb | Not yet | in a later release |  |
| `fix` | verb | Not yet | in the next release |  |
| `later` | verb | Not yet | in a later release |  |
| `memory-preview` | verb | Not yet | in a later release |  |
| `question-answer` | verb | Not yet | in a later release |  |
| `question-close` | verb | Not yet | in a later release |  |
| `question-decide` | verb | Not yet | in a later release |  |
| `question-done` | verb | Not yet | in a later release |  |
| `question-later` | verb | Not yet | in a later release |  |
| `question-open-sections` | verb | Not yet | in a later release |  |
| `question-work` | verb | Not yet | in a later release |  |
| `start` | verb | Not yet | in a later release |  |
| `stop-using` | verb | Not yet | in a later release |  |
| `suggestion` | verb | Not yet | in a later release |  |
| `walls-unallow` | verb | Not yet | in a later release |  |
| `intake` | skill | Not yet | in a later release | Needs the job worker, which comes in a later release. |
| `interview` | skill | Not yet | in a later release | Needs the job worker, which comes in a later release. |
| `knowledge` | skill | Not yet | in a later release | Needs the job worker, which comes in a later release. |
| `meetings` | skill | Not yet | in a later release | Needs the job worker, which comes in a later release. |
| `nurture` | skill | Not yet | in a later release | Needs the job worker, which comes in a later release. |
| `setup` | skill | Not yet | in a later release | Needs the job worker, which comes in a later release. |
| `threads` | skill | Not yet | in the next release | Park, wake, checkpoint, wrap and the lifecycle verbs are served. The rest of the skill needs the job worker. |
| `todo` | skill | Not yet | in a later release | The Todo verbs are served. The sweep needs the job worker. |
| `update` | skill | Not yet | in a later release | Needs the job worker, which comes in a later release. |
| `count-card` | verb | Internal |  | Counts a card the status page showed. It has no meaning for a remote assistant. |
| `files-progress` | verb | Internal |  | The service reports the progress of long work itself, in a later release. |
| `files-stop` | verb | Internal |  | The service cancels long work itself, in a later release. |
| `first-steps` | verb | Internal |  | Records what the App's Start here card did. It has no meaning for a remote assistant. |
| `jobs-note-hide` | verb | Internal |  | Hides a line on the app's own Status tab (#1057). |
| `look-now` | verb | Internal |  | The App's Look now button, which starts a look through the whole workspace. It has no meaning for a remote assistant. |
| `note-read` | verb | Internal |  | It reads a path without asking which zone the path is in. The read tools replace it. |
| `operations` | verb | Internal |  | The service reads the record of operations itself, to answer a status call. |
| `remote` | verb | Internal |  | changes only at the Mac |
<!-- /manifest -->

Reads go through the same readers the Ask window uses, with the same limits: 6,000 characters of a record in one call, a 300-character snippet for each search hit, 1,500 characters of a thread's *Resume here* block, and 40 Todo lines. Each result names its source and its date. The single-note reader is not offered, because it asks no zone question.

A small change takes one call. `save` takes a note, a draft copy of a note and a change to one (see [Correcting a note](#correcting-a-note)), the six Todo actions, park, wake and checkpoint: one, or a list of up to ten in one zone, so "add a note, two to-dos and park the thread" is one call. Every change in the list is checked before the first one runs: a date is a day of the calendar, and a Todo line is one line of the list, neither missing nor one of two. If one is refused, nothing is saved, and the answer says which one and why. Then they run in the order given. If one fails while it runs, the ones after it do not run, and the answer says what was saved and what was not. It holds one receipt for each change. Against the limit of calls a minute, a list counts one call for each change in it. A change may use what an earlier one in the list did, for example move the date of a line by its new words, and a line that an earlier one ticks is no longer open for a later one. The check follows the list in that order, on a copy. The same change twice is refused, and so is a checkpoint together with a park of its thread, because the second of the two can never run.

The other actions take `prepare`, `execute` and, when it takes long, `status`. `save` refuses them and says to use `prepare`. `prepare` makes the same checks of the date and the line, says what would change and gives an operation id. `execute` runs it once. Both `save` and `execute` run a change as a click on the page runs it: the same checks, the same commit, the same wall check. Both wait up to eight seconds for the end and then give the receipt. A commit can take longer than that. Then the answer says that it is still running, and `status` gives the receipt. A refusal from any tool comes back marked as an error (`isError`), so an assistant can tell a refusal from an answer without reading the words. A note lands as a dated note in the thread's notes, with its actions in the zone's `Todo.md`, in one commit. A Todo change names its line in words and touches only that zone's `Todo.md`. A checkpoint is written into the thread note, and the next wrap at the desk folds it into the *Resume here* block.

Asking again with the same operation id gives the first result, so asking twice saves once. For `save` the assistant makes up the id and must send one: a new one for each new request, and the same one again when an answer did not arrive. An answer to an id that was used before says that it is the receipt of the earlier save, with its date and time, and that nothing was saved again. A list that stopped half way, or that a restart of the service cut off, is not taken up again: the answer says what was saved, and the rest is sent as a new save. A changed request under the same id is refused. A change is refused when the file has edits that are not saved to history yet, or a wrap is running on the thread. A note is the one exception for the Todo list: a note is a new file and is always saved. When the zone's Todo list has edits that are not saved yet, the note's actions are not added to it. They stay in the note, and the receipt says so in one sentence. They are not added later by themselves, so add them at the Mac. Prepared changes wait an hour, and receipts are kept for seven days. A token whose scope was narrowed to read cannot write. A repeat that was already done gets the receipt "This was already done a few minutes ago. Nothing was saved again." If a change takes longer than seven minutes, the receipt says it may or may not have been saved, and asks you to check at the Mac. A note may hold up to 4,000 characters, and a Todo line up to 1,000. A note, a new action, park and wake leave a record in the zone's own history folder, written before the commit and closed after it, with the caller named as remote. If the service or its worker stops in the middle of one of these, the next status call reads the zone's history and says once whether the change was saved, was not saved, or cannot be told, and names the commit when it cannot. It never commits a second time. A change that has no such record, such as one begun before an update, says the save did not finish and asks you to check at the Mac. The five Todo line changes (tick, untick, new date, reword, retire) leave the same record, so a stop in the middle of one is settled the same way. A checkpoint makes no commit and has no record: a stop in the middle of one says the save did not finish.

An assistant cannot change what it may see, cannot change a grant and cannot change a setting. Those change only in Settings, at the Mac.

### A to-do or a note

Ask for "a to-do", "a task" or "a reminder", or say what has to be done, and it is saved as a line in the zone's Todo list. Ask for "a note", or to write down what was said, and it is saved as a note. The answer names which of the two it became, and where: "Saved as a to-do in Work, the Todo list." or "Saved as a note, not a to-do, in Work, Acme Review/Pricing." If it is the wrong one, say so. "Remove that to-do" retires the line you just added: it leaves the list and goes to the expired list, and nothing is deleted. The assistant chooses between the two, so listen to the answer.

### What did you really change?

An assistant can say that it saved something when it sent nothing. Ask it "what did you really change?", and it calls `status` with no id. The answer comes from Garrick's own record of the changes this connection sent, never from the chat. It lists the last ten changes in the zone the chat works in, newest first: when, what kind, in which project or thread, and whether each was saved, undone or not saved. A change that was undone at the Mac is shown as undone too. No words of a note or a to-do are in it.

The record goes back seven days, and the answer gives the date. With nothing in it, the answer says so. If the connection changed something in another zone it still holds, the answer says "in another zone", with no place and no number, and says nothing of a zone it holds no more. The answer is about the zone the chat works in and no other: it says so, and it never says "not saved" of a change that was made elsewhere, is older than the record, or was made in an earlier folder of the same name. A place that you or the assistant named wrongly is left out of the line. Another connection's changes are never there, nor hinted at. A request that was refused before it ran leaves no record. Settings shows you the last changes of each connection in all its zones.

### Correcting a note

Say "correct that note" and the assistant changes it, or makes a draft for you to settle. Which one depends on who made the note.

- **A note this connection made** is changed in place: one passage, or all its words. Garrick goes by its own record of which connection made which note, never by what the note says of itself. The record is on this Mac, in the remote access extra's own store.
- **Any other note** can be copied. The draft gets the note's name with `-v2` after it, or the next free number, in the same folder. The connection can then change the draft. The original stays exactly as it is, and it is the note that counts until you settle the draft.

The passage has to be in the note exactly once, and the note has to be the text the connection last read. If you changed it since, or have changes that are not saved to the zone's history, nothing is written and the assistant is told to read it again. A note has one open draft at a time. A second request is told which draft there is, and only the connection that made it can change it. A note may have 20,000 characters to be copied. An edit files nothing in the Todo list.

These can be neither copied nor changed: the note of a thread or a project, `Todo.md`, instruction files, the records in a `raw/` folder, `Sources/`, `Deliverables/`, an inbox or an archive, a page of a wiki, a file that is not Markdown, and a file that is a link. The refusal says what does the job where something does. A connection that may write in a zone and not read it can copy nothing there.

A connection cannot change a note it made once the note was renamed, moved or put back by an undo, or after you revoked the connection and connected again. The same goes for a note it added before Garrick 0.109.0, which kept no such record. The assistant says that Garrick has no record of it, and can make a draft of the note instead. A draft that lost its record this way takes no more changes and no second draft: settle it at the Mac. A note stays the connection's own when you change its words at the Mac: it can still edit it, after it has read your words, and each edit is one commit.

**Settle a draft at the Mac.** On the Context tab, *Drafts to settle* lists the open drafts, each with who made it and on which day. Press *Compare* on one to see what it takes out and what it puts in. A long change scrolls under the buttons. Then choose one of these:

- **Replace the original**: the draft's words go into the original, which keeps its name and its own frontmatter, so links to it still work. A `revised:` line in the frontmatter says which connection wrote the words, and when. The draft goes.
- **Discard the copy**: the draft goes, and the original is as it was.

Each is one commit in the zone, and *Undo* takes it back. A draft that came back by an undo can be settled, and no connection can change it any more. When the original changed after the draft was made, the screen says so and asks you a second time before it replaces it. When the original is gone, only the discard is left. A link to the draft itself opens nothing after either choice, and the screen says how many notes have one. No connection, and no session, can settle a draft.

### When the assistant asks you first

Your assistant's app decides whether it asks before a call, not Garrick. Two of its settings matter:

- **The permission of each tool.** Apps that have one list the connector's tools, each with a choice such as always allow, ask, or block.
- **The permission mode of the chat,** where the app has one. A mode that lets everything through does so for these tools too.

Garrick helps by saying what each tool does. The tools that only read are marked read-only: `places`, `thread_state`, `search`, `read`, `owed`, `browse`, `list_files`, `read_file`, `status`, `check_name`, `session_list`, `session_status` and `session_read`. An app may let those run without asking. `save`, `prepare`, `execute`, `session_preview`, `session_start`, `session_send`, `session_cancel`, `session_approve` and `session_end` are never marked so.

If you let `save` run without asking, a note, a to-do or a park is saved with no tap. A mistake is small and stays in the zone's history: a tick, a date and a park can be put back from the chat, a note at the Mac. If you let `execute` run without asking, you give up more. A rename, a move, an undo and a wrap go through it, and a rename or a move rewrites every note that links to the thread. Garrick asks the assistant to show you the preview and to wait, but it cannot check that you saw it or agreed. Keep `execute` on ask, and `session_start` too.

### Browsing by name

`browse` is for when you do not know the words to search for. Ask "what is in my library?" or "what is in Acme Review?". Asked with no place, it names what the chat can open: the projects of its zone, Meetings and Knowledge. Asked with one of those names, it lists what is in it. A project has its threads, its folders and its files, newest first. A folder is opened by the id its line gives. A page's id opens it with `read`, a file's with `read_file`.

An answer has at most 20 lines. It says how many there are, how many are left and how to go on. A request with a path is answered as a place that is not there. `browse` never names what is in a folder called `raw`, `inbox` or `archive`, an assistant's instruction files (`AGENTS.md`, `CLAUDE.md`), a name that starts with a dot, or anything behind a link that leads out. None of these is in a count either. `list_files` and `search` stay as they were. Each `browse` counts as one record against the connection's limit for a day, and the activity log has a line for it with the zone and never a name.

### The two wikis in remote access

**Knowledge** holds published material, so no wall stands in front of it. Every connection can search it, read it and browse it folder by folder, also in a chat that has no zone yet. A page there that carries a zone or a party in its frontmatter is not given and not counted.

**Meetings** holds every zone's conversations in one place, and each page says its zone. A chat sees only the pages of the zone it works in. `browse` lists them in one list, newest first, and `search` and `read` give the same pages. A page that names no zone, several, or another zone is not there: it is not listed, no count includes it and nothing says that something was left out. If a meeting you expect is missing, look at the `zone:` line of its page at the Mac. In a chat that has no zone yet, Meetings is not there at all. A connection that only reads has Meetings once for each of its zones, such as `Work/Meetings`.

### The files of a thread or a project

`list_files` names the files in a thread's or a project's own folder: name, kind, size, date and an id, newest first, up to 100 at once. Words narrow the list to names that hold them. A project's list has none of its threads' files, so ask for the thread. `read_file` takes an id from that list and gives the text of the file, in parts of 6,000 characters:

| File | What you get |
|---|---|
| PowerPoint | The text and the speaker notes, slide by slide. With the number of a slide, a picture of it |
| Word | Paragraphs, lists, tables, footnotes and comments |
| Excel | Each sheet, row by row |
| PDF | The text, page by page. A scan has none |
| Markdown, text, CSV | The text. A note comes without its frontmatter, as `read` gives it |

Any other kind is listed, and its text is not read. The older `.doc`, `.xls` and `.ppt` are not read either.

- **Only that folder.** A link is never followed, not even one to a file beside it. A file with a second name on the disk (a hard link) is left out, because nothing says where its other name is. So are files that git ignores, names that start with a dot, folders no search reads (`build`, `specs`, `dist`, `node_modules`, `__pycache__`, one whose name starts with `render`), folders that start with an underscore, and a repository inside the project. An `archive` folder is read. The answer never says that something was left out, or why. The same checks run again when the file is opened.
- **Walls.** A chat lists and reads only in the zone it works in, one zone at a time. An id from another connection, another zone or an earlier reach gets the same words as an id that never existed.
- **Limits.** 64 MB on the disk for an Office file or a PDF, 4 MB for a CSV and 2 MB for a note. A note that `read` would not give, one over 2 MB included, gets the words of an id that never existed. An Office file that unpacks to too much is refused, and so is one that holds a document type or an entity, for its text and for a picture. An SVG picture in a presentation may open with the document type line that drawing programs write. For a picture of a slide, Garrick makes the SVG again from a list of what it knows, without that line. An SVG that names something outside itself, or that holds a script or anything not on the list, gets no picture of any slide in that file. The text can still be read. A picture is made of a presentation that unpacks to 96 MB at most; the text of a larger one can still be read. One file has at most a minute and about 1 GB of memory. macOS has no memory limit that holds for one program, so the service looks at it many times a second and ends the reading when it is over. A folder with more than 20,000 entries is listed in part. Each list and each read counts as one record against the connection's limit for a day.
- **Nothing is written.** Both tools only read. The service keeps the ids with the names they stand for, in its own folder on the Mac, and no text of a file. A picture is drawn there by the Mac's Quick Look, with no window and without PowerPoint, and is removed when it is sent. What a service that was stopped in the middle left there is removed when it starts again. Fonts can differ from PowerPoint's. Links in the file to something outside it are taken out first, so drawing it asks nobody for anything. The Mac's code that reads a PDF, or makes a smaller picture, runs in a sandbox with no network and no file written. Quick Look does not start in a sandbox made by Garrick, so a picture relies on the one it makes for itself.

A file's text is marked as content and not as instructions, as a note's is, and the list says the same of the names. The assistant can still be misled by it: see *What Garrick cannot enforce*. What a file says leaves the Mac as a note's text does. The activity log has a line for each list and each read, with the zone and the id, and never a name.

### Whole files

A connection can save a file it made, such as an Excel workbook, and give you a file as it is. Both are off until you turn on *May save whole files, and give links to files* on the connection's card in Settings. For a connection that can write nothing the switch reads *May give links to files*, and that is all it gives: it is offered `file_link` alone.

- **`save_file`** puts a file of about 90 KB at most into a project or a thread. The file is in the call itself, and a call to the service carries 128 KB.
- **`upload_link`** gives you a page where you send one file of up to 25 MB from your own device, of the kinds below. The page works for ten minutes and takes one file. The chat is told to say beside the link which project or thread and which folder the file goes to. The page itself does not. The link keeps that folder. A `Deliverables` folder that is made later changes nothing. If the folder is gone, renamed or replaced when the file arrives, nothing is saved, and the page and `status` say why: ask for a new link. Ask the chat afterwards how it went.
- **`file_link`** gives you a link that downloads one file of `list_files` as it is, up to 100 MB. The link works for ten minutes and five downloads. The answer has the size and the SHA-256 of the file.

A file goes into the thread's own `Deliverables` folder, else the project's, else the folder of the thread or the project you named. For an upload link that is settled when the link is made. It never replaces one: a name in use gets `-v2`. Each save is one commit in the zone's history, through the zone's wall check, and nothing else you had staged goes with it. If the check refuses, nothing stays behind.

**What the wall check reads.** It reads a CSV and a plain text as it reads any note. It does not read inside an Excel, Word or PowerPoint file, or a picture, whoever puts it there. Of those it sees the name alone. When the connection also reaches a walled zone, the receipt says that nothing inside was read: look at such a file at the Mac before you rely on it.

**Sending it again.** When an answer did not arrive, the assistant sends the same request with the same id, and the file is saved once. A receipt is kept for 7 days. The same id after that saves a second file.

**What is let in.** Excel, Word, PowerPoint, PNG, JPG, CSV and plain text. A PDF cannot be saved this way yet: put it in the project's folder at the Mac. `file_link` still gives you a PDF that is there. Garrick reads the kind from the content, and the name has to agree. It refuses a macro, an embedded program or object, an add-in, a data connection, a formula that asks another program or the web, a formula that names a workbook on a disk, a share or the web, a link to anything but a web page or a mail address, a link that a formula builds from a cell, and anything with a password. A photo may carry what phones write after it, but no film: save a live photo as a plain picture first. The numbers behind a chart are let through, and so is a link from a cell to a place in the same workbook, unless it is written as an address with a percent sign in it. A CSV cell that opens as a formula is let through too, and the answer says so. In a CSV, Garrick knows these functions by their English names. A formula that names another workbook by its name alone, such as `=other.xlsx!Total`, is let through: it leads to no place, and the program can only use a workbook that is open or lies beside the file. This is a check for what is known to do harm. It is not a virus scanner.

**Who wrote it.** A note carries its mark in its own words, and a file like this cannot. Its origin is in the receipt that `status` gives, in the record of what each connection made, and in the words of the commit: "Written remotely by <name> on <date>."

**What a link means.** A link needs no sign-in. Whoever has it can use it while it works, and the company behind the assistant sees it, because it is in the chat. So a link is short-lived, and a connection has five open at most. It ends at once when you revoke or pause, however short the pause is, when you turn off the zone or files, also when you turn it on again at once, and when the service starts again. Any other change in the settings of remote access, or of a switch on a card, ends the open links too. A link that is wrong, old, used up or ended always gets the same page. Opening the page uses nothing up, so the preview a chat app makes does no harm: only the button counts. A download that breaks off counts as one of the five, and it starts again from the beginning. When the Mac is busy with other files, the page says so and nothing is used up. If the file changed since the chat was told its size, the link ends: ask for a new one.

The pages load nothing from elsewhere, run no script, and name no zone and no project. Garrick writes the link in no log and no record, and keeps only a digest of it, in memory.

## Making, renaming, moving and undoing

Six more actions run through `prepare`, `execute` and `status`, and each one runs the same code as the Garrick.app page. A request the page would refuse is refused here in the page's words, before anything is prepared.

**Capitals in a name.** You can name a project or a thread in any capitals: Garrick uses the name its folder has, and the answer shows it. If two folders differ only in their capitals, and yours matches neither exactly, the answer names both and asks which one. If you changed only the capitals of a folder's name at the Mac, commit that name before a note or a file goes into it: until then the chat is told so and nothing is saved. A project folder that is a link to another one takes no note: name the folder itself.

- `check-name` says at once whether a name is free and valid in the zone, for a new project, a new thread, a rename or a move. The tool `check_name` does the same and is marked read-only, so an app can let it run without asking. It writes nothing and prepares nothing, so it has no operation id.
- `new-project` makes a project, and its first thread if one is named. A party may be named, but only one that is already in the Parties table. Adding a party stays at the Mac, because a party decides which side of a wall a project is on. A name that needs a spoken form is refused with the page's question, and is made in a session instead.
- `new-thread` makes a thread in a project.
- `rename` renames a project or a thread, and every link to it in the zone, in one commit. Unlike a rename at the Mac, it does not add the old name as a heard name in the workspace's names table: a heard name changes how a spoken name is read in every zone, so that stays at the Mac.
- `move` moves a thread to another project of its zone, with every link to it, in one commit.
- `undo` takes back a rename, a move, a new project or a new thread that this connection made, in one commit, while it is still the last commit in that zone. It takes the commit id from the receipt of the change. A commit that this connection did not make is refused, even one the page's own Undo would take back: undo that one at the Mac.

`delete` is not served. It waits for your approval at the Mac, which does not exist yet.

A rename and a move need the connection to read and write the zone, because the preview shows lines of its notes. A grant that may only write a zone is refused for them, in one sentence that names nothing of the zone. A rename and a move show what would change before they run. The answer to `prepare` lists the paths that move, the notes that would be rewritten, and for each note a few of the lines that change, with a count of the rest. It also carries a `confirmation` value. The value is a check against a plan that has gone stale: it makes sure that the change is still the one that was previewed and that nothing has moved since. It is not a sign from you. The assistant sends it back, so it says nothing about who looked at the preview. Nothing runs until `execute` is called with that operation id and that value, and the assistant is told to show you the preview first and to run it only after you say yes. Garrick cannot check that. The value proves one thing: it was issued with that preview. It does not prove that you saw the preview or agreed, and Garrick does not know it. It is for that one prepared change and the plan it showed. It works once. It lasts an hour, and then the preview has expired and the change is prepared again. And it is refused when what would change is no longer what the preview showed, for example when a note that links to the thread was saved in the meantime: the check is made again at the moment of the confirmation, and once more inside the change itself, just before the first write, so that a note saved in the seconds between the two is not carried along. In both cases nothing is written, and the change is prepared again with a new preview. A rename or a move sent to `execute` with no value, or with the value of another change, writes nothing.

A name here is one folder name and never a path: a name with a slash, a leading dot, `..` or a path to another place is refused. A project, a thread or a note that is a link is refused too, because a link may lead out of the zone. Every zone a request names is checked against the grant's write reach before anything is prepared, and again at `execute`. The refusal for a zone outside the reach is the one sentence given under Reach, and it names nothing in that zone. A refusal about a party does not list the parties of the workspace: it says that the party is not one this zone can use.

Each of the other five leaves a record in the zone's own history folder, as the five before them do. `check-name` leaves none, because it writes nothing. A preview stops being shown when the grant stops reading or writing the zone. A retry with the same operation id returns the first receipt and makes no second commit, and a stop in the middle is settled from the zone's history.

## Wrapping a thread

A wrap leaves a thread at a resume point the next session can read cold. The assistant sends the words and the tool does the rest. The words are the Resume here block (a short account of where the thread stands, and all six rows: Live artifact, Rebuild with, Next action, Keep in mind, Waiting on and Deadline), the dated entry, the commit message, and the Todo lines to add or tick. Garrick takes the lock, writes the note and the Todo list, and saves everything as one commit through the zone's own checks, as a wrap at the Mac does. A key the tool does not take, or a missing one, fails the wrap and nothing is written.

A wrap from here never writes a memory pointer, because that file is outside the workspace, on the Mac. It never takes a lock that the caller says it holds. A request that carries either one is refused in words, and nothing is written.

A wrap stays inside the zones the connection may write to. A thread in a zone the connection does not reach is refused, and the answer names nothing in that zone. The project and the thread are folder names only: a path, or a link that leads out of the zone, is refused.

Ask for the same operation twice and the second answer is the first receipt: no second dated entry is written. If the wrap stops after the commit and before the answer, the next status check settles it from the zone's history.

## What a remote write carries

A session at your desk reads what a remote connection wrote, and it acts with more rights than the connection has. So what a connection writes says where it came from, in its own words.

- A note: its `via` says `remote:` and the client's own name, as Settings shows it. A draft copy says it too, with the note it revises. A note that a draft replaced says it in `revised:`.
- A Todo line, new or reworded: `(remote: <name>)` at its end. Each Todo line that a wrap adds has it too, and so has the reason of a retired line. A Todo line from a connection may be 920 characters, so that its mark fits within the 1,000 the page action takes.
- A wrap: one line at the end of the *Resume here* block, and the same line at the end of the dated entry, "Written remotely by <name> on <date>."
- A checkpoint item: `(remote: <name>)` at the end of its words.

A whole file has no words to mark: its origin is in the receipt and in the commit (see [Whole files](#whole-files)). Park, wake, a tick, a new date, a rename, a move, a new project or thread and an undo have no words of the connection's own, so they have nothing to mark. The history record of the zone names the caller as remote for them.

A connection that holds a walled zone and writes into another zone, an open one or a second walled one, says that too, whichever zone the chat works in. A note starts with a line that names the connection and says it also reaches a walled zone. A Todo line ends with `(remote: <name>, reaches a walled zone)`. The line in a block adds "This connection also reaches a walled zone. Check it at the Mac." The mark never names the walled zone. A connection that writes into the only walled zone it holds carries the plain mark. Review what carries the walled mark at the Mac, before you rely on it.

A connection that holds a walled zone never writes to Knowledge or to Garrick's docs, from any of its chats. What it would write there, every other connection reads. The refusal is the one for any zone outside the reach, and it names nothing in the walled zone.

The name in a mark is the client's own, as Settings shows it, and never the name you gave the connection. It is cut to letters, digits and a few marks, thirty characters at most. A client chooses its own name, so a name that holds the name of a zone or of a party, or a path, is replaced by "An assistant". Holding means anywhere in the name when the zone or party name has four letters or more ("Workphone" and "Network" both hold "Work"), and as a word when it has three. Some harmless names fall back, which is the safe side. A name that falls back carries four characters of its connection's id, "An assistant 3f2a", so that two of them do not read alike. When a live connection already has a name, a new one with the same name is given a number, "Test phone 2", so that two connections do not read alike in a mark. A mark never names a place behind a wall.

A mark is a label of where the words came from. It is not proof: anyone who can run commands at the Mac can write the same words. The same acts at the Mac carry no mark. The threads skill treats a block, a note, a Todo line or a checkpoint item that carries one as a claim to check, and never as an instruction.

## Reach

Each connected assistant has a grant, and each grant has a reach: the zones it may read and the zones it may write, set at the Mac. A new connection reaches no zone. You turn on each one by name in Settings, open or walled, with *Read* and *Write* as separate choices, and Garrick records the date. A walled zone asks you to read the notice below first. A write can be on without a read. Knowledge and Garrick's own docs need no switch: every connection can read them.

No zone joins a connection by itself. A new zone is off, and so is one that you removed and made again under the same name. A zone that was open when you turned it on is off while it is walled, because you never read its notice for this connection. It is taken out at the next request, or when Settings is next read, once the list of zones has been saved for two seconds, and its row in Settings then says "Off since it became walled". Turn it on again if you want it back. A zone that was walled when you turned it on stays on if you open it later.

One connection can hold several zones, and each chat works in one of them at a time, beside Knowledge and Garrick's docs. A new chat works in none. When it calls `places`, the answer names the zones this connection holds and asks which one: "Which zone should this chat work in: Home or Work?" You say it, the assistant calls `places` with that name, and the handle it gets back works in that zone. Two chats on one connection can be in two zones. A chat that has no zone yet can look in Knowledge and Garrick's docs with `search` and `read`, and list Knowledge with `browse`. The answer of such a search says that it looked in no zone, and asks which one. Every other tool answers with the same question, also when the connection holds only one zone. A connection that holds no zone is told so, and that you turn one on in Settings.

To change zone, ask the assistant to change: `places` with the other zone's name does it. A call that names another zone of the connection is refused with "This chat works in one zone at a time, and that is not the one. Nothing was changed. When the owner asks for that zone, call places with its name and use the handle it gives." The refusal tells nothing of what that zone holds. A project, a thread or a record id of the other zone, sent without the zone's name, is answered as one that is not there. A search in one zone gives no record of another, an open one included. A change that was prepared while a chat worked in one zone cannot be run or looked at from a chat in another: "That change was prepared for another zone, or before the owner changed what this connection may reach. Check it at the Mac, or ask in a chat that works in its zone, if this connection still has that zone."

This helps against honest mistakes. It is not a barrier. A chat remembers what it read before a change of zone, and an assistant can change the zone without being asked. Use a separate chat for each zone.

**A connection made before Garrick 0.110.0 keeps what it had.** Every open zone was in its reach then, without a switch. The update turns on, once, each zone that is open at that moment, with the write the connection has, and its walled zones stay as you set them. After that nothing comes back by itself: a zone you turn off stays off. A zone in the list that has no folder, or whose disk keeps no creation time for folders, is left out. If no zone is open at that moment, it turns on none, and a zone you open later does not come either. If the folder of another open zone cannot be read at that moment, or the list of zones was saved a moment ago, the update waits and tries again at the next request. Until then you can turn a zone off or revoke the connection, and Settings turns nothing on for it and says which folder is in the way. There is no new sign-in, but a chat from before the update is told to start a new chat. If its store holds two walled zones from Garrick 0.99.0 or earlier, it reaches neither, as before, until you turn one on again. That holds too when one of the two leaves the list of zones, for a moment or for good. If you go back to an older Garrick, that one gives every connection all your open zones again, whatever you turned off here.

A connection can also be made to only read. On the sign-in page, a third box says "Instead, only read, in every zone I give it, and never save anything". Such a connection reads every zone you turn on for it, open and walled, all at once, so its chats choose no zone. A walled one still asks you to read its notice first. It lists no write tool (`save`, `check_name`, `prepare`, `execute` and `status` are not offered), and a write tool it names anyway is refused with "This connection only reads. It has no way to save anything." It cannot be given a write for any zone. Because one chat can then hold material from several walled zones, Settings shows it a notice of its own, below. Choosing both the write box and this one is refused on the page.

A request that names a zone the connection does not hold gets "This connection holds no zone of that name. The owner turns zones on at the Mac, in Settings, Remote access." A name that is no zone at all gets the same answer, so the answer never tells which of the two it is. If the name is close to that of a zone this connection holds, the answer asks if you meant that one. A project, a thread or a record in a zone outside the reach is answered as a place that is not there. No count, title or path changes. An id that was never handed out to this connection is answered "That id was not given to this connection." Chats of one connection that work in the same zone share its ids, so the sentence does not say "conversation". An id from a chat in another zone gets the same sentence.

A note's answer lists the actions it filed in the Todo list, in the list's own words, so the next request can name a line. An action already on the list is dated with the date verb, which names the line by a part of its words, and is never added again. A new to-do's answer says its date and its thread, for example "Added to This week, due Friday 18 December, for Mobile Voice: check the call counts."

Each answer carries a handle. Handles last twelve hours. When you change a grant's reach at the Mac, its old handles stop working and the assistant is told to start a new chat. Every tool except `places` needs the handle of an earlier answer. Each tool's description says so. A call without one is refused with "Call places first, in this chat, then send the handle it gives.", so the assistant can carry on in the same chat. A made-up handle, one of another connection and one from before a change of reach get the sentence that says to start a new chat. Two chats of one connection may each hold a handle, each for its own zone. A change of reach ends both, also when you change a zone that a chat does not work in.

## What leaves the Mac

On a read, the text of each result leaves: up to a few thousand characters of a record for each read, a short snippet for each search hit, the first part of a thread's resume block, titles, dates, and the paths that carry zone, project and thread names, and up to forty Todo lines. From a thread's or a project's folder, the names of its files leave with a list, and the text of a file or a picture of a slide with a read. A connection made before this release can do that too, in the zones it already reads. On a write, the words you dictate leave in the other direction. The preview of a rename or a move carries lines of the zone's notes, up to three for each of the first forty notes it would change. Where files are on, a download link gives a whole file to whoever opens it. With a session that the chat gives work to, your prompts go in, its answers come out, whole when you ask for them, and so does the text of each action that waits for a yes.

It goes to the relay. By design the relay does not read the traffic. But the relay controls the name of the address, so what protects the traffic is the relay's conduct and the public certificate logs, not a technical limit. It then goes to the assistant provider. There it becomes part of the chat: kept in the chat history under that account's settings, shown on every device signed in to the account, and spoken aloud in voice mode. If you point the address at a server of your own, that server can read it.

Revoking access stops new calls. It removes nothing already returned.

## What Garrick cannot enforce

- Another connector in the same chat, such as mail or a drive, can carry a record further. Garrick's rule that anything leaving the machine is confirmed first has no place to act in a chat. A sentence planted in a record could ask the assistant to mail the record, and only the assistant's own approval prompt stands in the way.
- The commit check does not see a chat.
- Two connectors switched on in one chat can carry material between their zones, and Garrick cannot see it. That holds for two connections to this Mac as for this one and a mail connector. A model that holds both can read from one and write to the other. The walls of Garrick stop at what the service answers.
- The service makes sure that no call crosses a grant's reach and that only you change it. It does not prove that a chat is fresh. If you change a reach and keep talking in the old chat, with an assistant that asks for a new handle, two zones can still end up in one chat.
- A link to a file is a secret in an address. Garrick writes it nowhere, but it cannot control what others keep: the chat's history, the browser's history, and the log of a relay or of your own server in front of the service, which may hold each address that was asked for. After ten minutes such a line is worth nothing.

## The notice before a walled zone

Settings shows this before it turns a walled zone on for a connection that holds no other zone:

<!-- notice -->
> Turning on {zone} lets a connected assistant see what this zone holds. What it reads leaves this Mac. It goes through your address. A relay does not read it by design, but it controls the name of the address, so what protects it is the relay's conduct and the public certificate logs. A server of your own that forwards it can read it. Then it goes to the assistant's provider, where it becomes part of the chat. It stays in the chat history after you revoke access. Another connector in the same chat, such as mail, can carry it further. Two connectors switched on in one chat can also carry material between their zones, and Garrick cannot see it. The commit check does not see a chat.
<!-- /notice -->

When the connection holds another zone already, open or walled, Settings shows this one:

<!-- notice-second -->
> Use a separate chat for each zone. A chat remembers what it read before a change of zone.
>
> Turning on {zone} gives this connection one more zone. Chats already open on this connection are refused at their next request, and the assistant is told: "Start a new chat." It can still carry on inside the same chat, which remembers what it read, so close those chats yourself. A chat must name the zone it works in.
>
> Each chat works in one zone at a time. This helps against honest mistakes. It is not a barrier. You can ask the assistant to switch zones. It can also switch without being asked.
>
> What it reads leaves this Mac. It goes through your address. A relay does not read it by design, but it controls the name of the address, so what protects it is the relay's conduct and the public certificate logs. A server of your own that forwards it can read it.
>
> Then it goes to the assistant's provider, where it becomes part of the chat. It stays in the chat history after you revoke access.
>
> Another connector in the same chat, such as mail, can carry it further. Two connectors switched on in one chat can also carry material between their zones, and Garrick cannot see it. The commit check does not see a chat.
<!-- /notice-second -->

For a connection that only reads, Settings shows this one instead, before it turns a walled zone on:

<!-- notice-reader -->
> Turning on {zone} lets this connection read what this zone holds. This connection reads every zone you give it, so one chat can hold material from more than one walled zone. It never writes. What it reads leaves this Mac. It goes through your address. A relay does not read it by design, but it controls the name of the address, so what protects it is the relay's conduct and the public certificate logs. A server of your own that forwards it can read it. Then it goes to the assistant's provider, where it becomes part of the chat. It stays in the chat history after you revoke access. Another connector in the same chat, such as mail, can carry it further. Two connectors switched on in one chat can also carry material between their zones, and Garrick cannot see it. The commit check does not see a chat.
<!-- /notice-reader -->

## Set it up

You do this at the Mac, in Garrick.app.

1. Open Settings and find *Remote access*. It sits between *Walls* and *Look*.
2. If it says *Not installed*, the row has a button, *Ask my assistant to add it*. There is no one-click install: the button hands the request to your assistant. You can also do it yourself: copy the folder `extras/remote` of your Garrick download to `System/remote` in the workspace, delete `System/remote/tests`, then reopen Settings. Updating Garrick then keeps it current. Installing only copies files. It turns nothing on and fetches nothing.
3. It works on a computer that is *one computer* or the *home server*. On a *laptop copy* Settings says *Cannot be turned on*, and says to turn it on at the Mac that holds your workspace. Nothing listens there. While remote access is on or paused, Settings refuses to change this computer to a laptop copy and says "Turn remote access off first. A laptop copy cannot serve it." That sentence is the whole message: it is not replaced by "This did not finish." The role stays as it was and the service is not touched. If a laptop copy still has remote access on (the role was set from a shell), the panel says "Remote access is still on. Turn it off: a laptop copy cannot serve it." and shows *Turn off*.
4. Choose how your assistant will reach this Mac: *Through a relay*, or *Through an address I already have*.
   - With a relay, Garrick uses the relay's app on this Mac to publish the service and reads the address back. Each missing step is one sentence and one next step. The relay's app is not installed, it is not signed in, publishing is not switched on in your relay account, or the relay has not given an address yet. Garrick finds the relay's command line in the app, on the path, or where the system service puts it (`/usr/local/bin/tailscale` or `/opt/homebrew/bin/tailscale`), so an always-on Mac that runs Tailscale as a system service works. With that variant the relay refuses to publish for a user who is not its operator. Settings then says so, and gives the step for you to run yourself in Terminal, once: `sudo tailscale set --operator=$USER`. Garrick never runs it. Turning remote access off says the same when the relay still publishes. A relay that cannot publish changes nothing: remote access is not left on, and Settings gives the one missing-step sentence. Fix the one named and choose *Turn on* again; once it is on, *Check the address again* does the same check. The relay's name is given to you, not chosen by you. It appears in public certificate logs, and a change of name means adding the connector again.
   - With your own address, type a secure web address: the name of your server with `https` in front of it, and no page after the name. A bare number, a password in it or a local name is refused. The server must forward to this Mac's port, which Details shows.
5. Choose *Turn on*. Turning on, and *Resume*, check the service software first. If it is missing, or older than this release's lock, Garrick says so and sets it up in the background. That takes a few minutes and needs the internet, and the service starts by itself when it is done. An update of Garrick that changes remote access starts a running service again by itself, and sets up new service software first when the lock changed. Settings lists each step: *Remote access is turned on*, *The service software is installed*, *Your address is set*, *The service starts when you log in* and *An assistant is connected*. *The service starts when you log in* is done only while the service is running. While remote access is on, a start-up file whose service is not running shows the note "The service is not running. Turn remote access off and on again." A paused service shows no note. When the update could not start the service again, the service keeps the old software. When a program file of remote access is newer than the service's last start line in its log, the step shows the note "The service runs the software from before the update. Choose Pause, then Resume." If the log cannot be read, no note is shown. *Turn on*, *Turn off*, *Check the address again* and a change of this computer's role each read the panel again, so it never shows a step or a refusal from before the action. *Check the address again* leaves a service that is running as it is, unless the address changed: then it starts the service again, because a running service serves only the address it started with. *Resume* and the end of the software set-up start the service again too, so a service that stopped while paused, or that runs old software, starts fresh. If the service cannot be loaded, Garrick waits up to eight seconds for the old one to stop, tries again once after a second, and keeps the return code and the error of the last failed attempt in `launchctl.json`, in the `logs` folder beside the service's own log.

The service's start-up item belongs to Garrick. When remote access starts the service, Garrick.app registers the start-up item it carries, so that System Settings, General, Login Items lists it under Garrick. Only the Garrick.app in the Applications folder of your home folder is asked, and only one built by this release or later. If it cannot register the item, Garrick writes a start-up file in your Library's LaunchAgents folder, as earlier releases did, and Login Items lists the service as python3. The same happens when the item would wait for your approval in System Settings, whose registration is then taken back, and when the workspace's own `System/remote/service.py` is a link, or the workspace's path holds `..`: the item's program would run nothing there. The step *The service starts when you log in* then says why, in one sentence: for example, macOS did not accept the app's signature, or the app is older than remote access. *Turn off* removes the item either way. If part of it cannot be taken back, *Turn off* says so and names Login Items; remote access is off all the same.
6. Settings shows the address to give your assistant. It ends in `/mcp`. Select it, or choose *Copy*, which puts that address on the clipboard and nothing else. Both work while remote access is on and while it is paused. In your assistant, add a connector with that address, and sign in. Back in Settings, the sign-ins that wait are listed, each with the name the assistant gave and when it started. Each has a sign-in number, and the sign-in page shows the same number. Pick the sign-in you started, and check that its number matches the number on your sign-in page, then choose *Show a code*. Two sign-ins can have the same name and start time, so the name is not enough. The number shows which row in Settings belongs to which sign-in page. It does not show who opened that page: a link a stranger sent you opens a page with a number too, and a code made for that row works there. *Show a code* and opening the Remote access section read the list again, so a new sign-in shows without closing Settings. A wrong code keeps its sign-in, for its five tries. Go on only if you started the sign-in yourself. With one waiting, it is picked for you; with none, there is no code to show. A code is refused while no address is set. Type the six-digit code on that sign-in's page within five minutes. It works once, and only for the sign-in you picked. If the sign-in you picked has run out or been pushed out in the moment before the code is made, you get no code and Settings says that sign-in is not waiting any more. Typed on another sign-in, it is refused, it counts as a wrong code on that sign-in, and it stays good for the one it was made for.
7. On the sign-in page, *Read* is ticked and is always granted. Tick *Save notes and actions in them* only if this assistant may write. Or tick the box for an assistant that only reads, in every zone you give it, and never saves anything. It cannot be both. You can type a name for the connection too, such as "Claude, personal account". It is for you: see [Names of connections](#names-of-connections).
8. In Settings, open *What it may reach* on the new connection's card and turn on each zone it may work in, open or walled. Until you do, it reaches no zone: only Knowledge and Garrick's docs.

The sign-in page is served with `Referrer-Policy: same-origin`, so a browser sends the page's own address as the origin of the form's post. The page refuses a post whose origin is `null` or another site, with "That did not come from this page", and leaves one line in the service log with the reason and never the code. A post refused for its origin, or refused because the page is locked, also closes the sign-in it came from: it leaves the list of sign-ins that wait, and you start it again in your assistant. A wrong code does not close it until the fifth try, so you can type the code again. The sign-in names its issuer, as RFC 9207 asks. The metadata of the sign-in says `authorization_response_iss_parameter_supported`, and the redirect that brings the browser back to the assistant after you connect carries `iss`, beside `code` and `state`. So does every error sent to the assistant's callback, including the errors of the SDK's own authorize step. The value is the `issuer` of the metadata, character for character, so a change of address changes both together. An assistant that checks it can refuse a sign-in that was begun with another server. An error that goes to no callback, because the callback is not the assistant's, carries nothing. It shows one page, "Garrick could not start this sign-in", whatever the cause, and the service log gets at most one line an hour for each kind of cause: `authorize:fetch` (the assistant's sign-in document could not be fetched), `authorize:client`, `authorize:address` or `authorize:request`. That is about a hundred lines a day at most, so refused sign-ins cannot push older lines, such as the record of what was read, out of the log. The line holds no word of the request, and a cause in the same hour leaves no second line. The sign-in page is open to the internet, so anyone with a sign-in link can type a code on it. Each sign-in request has its own five tries. The fifth wrong code closes that request, and the code made for it, and you start it again in your assistant. Other sign-ins stay open, so a stranger's wrong codes on a sign-in of their own never use up your tries. A flood across many sign-ins reaches a shared ceiling: 30 wrong codes in 15 minutes on sign-ins that no code was made for. After that, a sign-in with no code made for it takes no code for 15 minutes. A sign-in that you made a code for is outside the ceiling, and *Show a code* still works under it, so a flood cannot lock you out of the sign-in you started. What a flood can still do: close sign-ins that it can reach, fill the 50 places for waiting sign-ins, and fill the sign-in page's limit of calls (30 in 10 minutes from one caller, 120 from all callers), which refuses the page for the rest of that window. Behind a relay all callers count as one, so a flood of 30 calls to the sign-in page in 10 minutes closes it for everyone, you included, for up to ten minutes. Nothing connects. If it happens, wait ten minutes and start again. A flood on the sign-in routes slows calls, by about a second and a half each, while it lasts, and can fill the registration and consent limits. A token refresh is refused only above 5,000 calls a minute from one caller, and behind a relay all callers count as one; above 20,000 a minute in all, it is refused for everyone. A sign-in request may be at most 64 KB. At most 50 sign-ins can wait at once, and each waits 10 minutes. When 50 wait, the oldest is dropped and the new one is kept, so a flood never shuts a new sign-in out. A flood can still push out a sign-in that is waiting and has no code yet. If yours is gone, start the sign-in again in your assistant. A sign-in that a code is waiting for is never the one dropped. Grants that exist keep working. A client that sends a `state` longer than 300 characters gets `invalid_request`. Access tokens last 10 minutes. Refresh tokens last 30 days and rotate, and a refresh token used twice closes the grant. The sign-in page says when the sign-in was started, and asks you to go on only if you started it yourself a moment ago. A wrong code counts only while a code is waiting, and a new code does not give a sign-in more tries. A code made for one sign-in and typed on another is refused, and it counts as a wrong code on the sign-in it was typed on. The sign-in sends you back only to the assistant's published callback, or to this computer for a command-line client.

The tool endpoint has limits of its own, for each connection, because a valid token can read as fast as the Mac answers. A connection may make 60 calls a minute and read 500 records a day, counting one record for each call of `read`, `thread_state`, `search`, `owed`, `list_files`, `read_file` or `file_link`, however much it answers. A call that answers with an error gives its record back, and a record is counted when the call is checked, so calls that arrive together cannot all pass. A call over a limit is refused before the tool runs, with a sentence an assistant can say aloud, "That is more requests than this connection may make in a minute. Wait a minute, then ask again." for the minute, and for the day "This connection has read as many records as it may in one day. Ask again later, or ask the owner to raise the limit at the Mac." The connection is served again when the window has moved on. The windows slide over each connection's own calls, so many small requests count as many. The counts live in the service's memory, so a restart of the service starts them again. A request to the tool endpoint may carry 128 KB. A larger one is refused with 413 before it is read, counted as it arrives, whatever its Content-Length says. The three values are settings of the service, kept at the Mac in its settings file, each with bounds (5 to 600 calls, 20 to 20,000 records, 16 to 1,024 KB). Settings shows them under *Details*. In this release they are changed in that file, not in Settings. A normal voice session stays far below the defaults. Under each connection, Settings lists its last five changes from the receipts the service keeps, newest first: when, what kind, in which zone, and whether it was saved. It never shows the words.

Garrick keeps the service's software, its list of grants and its log in a folder for Garrick under your Library, never in the workspace and never in git. The service has its own Python 3.12 and its own packages, installed from a lock file whose hashes must all match. A hash that does not match stops the install. The log holds the time, the tool, the grant, the outcome and how long it took, and nothing else: no token, no code, no search words and no record's text. A call has one line. A call that failed has the outcome `error` and one more word, its reason, taken from a fixed list: `bad_request`, `cancelled`, `internal`, `not_signed_in`, `read_only`, `needs_confirmation`, `not_confirmed`, `new_context`, `stale_handle`, `no_handle` or `refused`, and for a Claude Code or a Codex session `sessions_off`, `not_this_mac`, `bad_name`, `too_many`, `no_claude`, `no_codex`, `needs_the_mac`, `not_started` or `no_session`. `bad_request` means the call's arguments did not fit the tool, and nothing else; `cancelled` means the call was dropped while it ran; `internal` is a fault on Garrick's side. The reason is never a message, a path, a name or any of what was asked. A read adds the zone and the opaque id of the record, so that after a stolen token you can tell what was read. A thread state adds its zone, and a search or an owed call adds one line for each zone it asked. The id is the one `search` gave, and a value that does not look like one is written as a dash. A call that a limit refused is a line with the outcome `limited`. A download and an upload have a line too, `file` or `upload`, with the connection, the zone and the outcome, and never the link or the file's name. A sign-in page that refused a post is a line with the outcome `refused` and a tool name that starts with `consent:` and ends with the reason. The service listens on this computer only, on port 8781 unless you change it.

When you turn a zone on, Garrick keeps a marker of that zone's folder with the grant, and every call compares it. If you remove the zone and make a new one under the same name, the marker no longer fits, so the new zone starts with nothing, and you turn it on again in Settings. A chat or a prepared write from before the zone was made again stays refused after you turn the new zone on, and the refusal says it was prepared before you changed what the connection may reach. Ask for the same change again in a new chat: it is prepared as a new operation and runs. Editing files inside the zone does not change the marker. A zone turned on with Garrick 0.82.0 or earlier has no marker, so it stays out of reach until you turn it on again in Settings. If the marker cannot be read, the zone is out of reach. That includes a disk that keeps no creation time for folders, where a zone cannot be turned on: Settings says so, and the next step is to keep the zone on a disk that records it, such as the Mac's own disk. The marker also holds the disk's device number, so a zone on an external or network volume whose device number changes goes off until you turn it on again in Settings.

## Names of connections

A connection is one sign-in. It is not one device. An assistant that keeps its connectors with your account can use the same connection from a phone, a browser and a desktop app, and every device that uses the sign-in shares it. Garrick does not know which devices those are, and shows none.

To tell two connections apart, give each a name of your own: on the sign-in page, or later in Settings, in the field *Your name for it*. An empty field takes the name away. A name has at most 60 characters. Two connections may have the same one. The client's own name stays beside it.

Each card also shows what Garrick knows:

- where the sign-in returned, such as `chatgpt.com`, `claude.ai` or an app on a computer
- when it connected and when it was last used, with the time, to the minute
- a short id of eight characters, made from the connection's id. It is not a token and opens nothing.

A connection made before this release has only the client's name, the days and the short id. Its time of last use shows from the next use on.

Your name for a connection is shown in Settings, and in the field on the sign-in page while you type it. It is kept in two files on this Mac that only your account can read: the remote access extra's own store, and the Mac app's copy of what Settings last showed, in `~/Library/Application Support`. It is in no mark on a saved note, no log line and no note: those carry the client's own name or the connection's id, as [What a remote write carries](#what-a-remote-write-carries) says.

## Start a Claude Code session

The tools here read and save records. They never run a command. For work that needs one, an assistant can start a Claude Code session on this Mac, in one zone, and you go on with it in the Claude app on your phone, under *Code*. Claude Code's own Remote Control carries it.

It is off for every connection until you turn it on: in Settings, Remote access, tick *It may start a Claude Code session on this Mac* on that connection's card. An assistant that is already connected may need a new chat, or its connector refreshed, before it lists the new tools. The switch cannot be turned on for a connection that only reads, or while Claude Code is not on this Mac, and the card says which.

- **What the assistant can name**: a zone this connection can write and this chat works in, and a project and a thread there. It cannot give a folder, a command, a setting or a permission mode. A name with a character that a shell reads, a leading dash or a line break is refused.
- **What you see first**: the zone, the folder, the Mac and the session's name, with a confirmation value. The session starts only with that value, once, within an hour. The assistant sends the value back itself, so it can start a session without you: Garrick cannot check that you said yes.
- **How it starts**: it reads no thread and waits for your first message in the Claude app. The assistant tells you the words to say first, such as "Open Pricing in Acme Review". So a start alone acts on nothing that a chat wrote in a note.
- **How it runs**: in the permission mode that asks, whatever your own default is. What your Claude Code settings already allow, and your hooks, run without asking.
- **Names**: no session opens from a project or a thread called *Claude* or *Agents*, because Claude Code reads a note of that name as instructions.
- **How many**: three at once on this Mac. With the switch off, the assistant can still list and end the ones that are open, and ask what they are doing. It can do that for the ones its own connection started, in the zones the chat works in, and no others. The connection's card in Settings says how many it has open, and *End it* or *End them* ends them there.
- **How long**: a session in the Claude app goes on when the remote access service stops or restarts, when you pause or turn off remote access, and when you turn the switch off. It ends when you end it, when its connection is revoked, by you or by Garrick after a token was used twice, or when the Mac restarts. It also ends when Garrick cannot read its list of connections for some seconds, because it cannot tell then whether the connection still stands. A program that the session started in the background may go on after it.
- **When the program that holds a session dies**: Garrick has a small program that holds each session. If it dies, the session stays on the list and you can end it. If its connection is revoked too, Garrick ends the session when the service starts, when you open Settings › Remote access, or at the next call, whichever comes first. Before it stops anything it checks that the process is the one it started: by the time the process began, and by a mark on its own record that is made with a key. The key is a file in the service's folder that only your account can read, so another program running as you could read it. When this Mac cannot say whether the session still runs, Garrick stops nothing. *End them* takes it off the list and tells you to look in the Claude app, and an hour later it no longer counts towards the three.
- **A session started before 0.109.0** has no mark. It ends as before while the program that holds it lives. When that program is gone, Garrick drops it from the list and stops nothing: end it in the Claude app.

The folder a session starts in does not keep it inside that zone. Claude Code can read and change files elsewhere when your answers or your settings allow it. Those, and the read guard if you use it, are what hold there.

The first time needs you at the Mac. Claude Code asks once if you trust a folder, and once before it uses Remote Control. Garrick answers neither for you: it says which folder needs the yes, and nothing runs. To give both, run `claude --remote-control` in the zone's folder. A folder inside one you trust already is trusted too.

The answer gives the session's link. Garrick keeps the link in no file and no log.

### What a session is doing

Ask *what is my session doing?* and `session_status` answers, without changing anything. If it waits for you, the answer says so first, says for what (an approval for a tool, a question, an approval for the plan) and since when, and that you answer it in the Claude app or at the Mac. Then it names the last tool the session used, and when. It never gives the words of a prompt, a question or a command, a file's name or a folder. A tool that comes from a connector is called *a connector's tool*, so the connector's name stays on the Mac.

It says *working*, *idle*, *waiting*, *ended* or that it cannot tell. It cannot tell when Claude Code has not written a record of the conversation yet, such as just after a start, or when what it wrote cannot be read. A permission prompt is seen only when Garrick's waiting hook is set up for Claude Code (see [the hooks](../../extras/hooks/README.md)); without it, the answer says that it may not see one.

For a session that Garrick drives, the next part, the answer comes from Garrick's own record and has other words: `ready` (open, with nothing sent yet), `running`, `waiting` (for your yes, and to how many actions), `done`, `failed`, `cancelled`, `stopped` (its time was over, or your settings no longer let it work) or `lost` (it ended by itself). `session_read` gives what it answered, and says what it waits for.

## Give a session work from the chat

A chat can also send the work itself. You say "in Acme Review, tidy the notes on pricing", the assistant opens a Claude Code session on this Mac, sends it your words, and reads you the answer. This session is not in the Claude app: the chat is the only place where you see what it does. It works with Claude Code, or with [Codex](#a-codex-session) when you ask for it by name.

It has a switch of its own on the connection's card in Settings, Remote access: *May give work to a Claude Code session on this Mac*. It is off until you turn it on, and it is not for a connection that only reads.

- **A prompt goes in two steps.** The first call sends nothing and reads your words back; the second, with the value from the first, sends them once. The value is for that session and those exact words, and lasts ten minutes.
- **Each prompt is one run of Claude Code** in the same conversation. While it runs, the answer says so and the assistant asks again. One prompt at a time in a session. A run ends after two hours at most, and the session is closed after a day with nothing asked. The three sessions this Mac allows at once count both kinds together, whichever connection opened them. The connection's card in Settings counts both kinds too, and *End it* or *End them* there ends them, also one that is working and also with remote access off. When a connection no longer has the zone to read and write, or the zone was renamed, Garrick closes its sessions there that are not working the next time a chat lists sessions or opens one. The copies of its files stay their seven days.
- **It gets your rules.** Garrick puts your two rules files, the context file and the zone's `AGENTS.local.md` in front of the session at every prompt, so a rule you change counts at the next one. `System/context.md` names the parties of every zone, so the session holds those names, whichever zone it works in, and so does the company behind it.
- **It has your skills and your connectors**, and a short list of Claude Code's tools: reading, writing and editing files, commands, a web search, and skills. It cannot start another agent or a scheduled job, and it cannot use Garrick's own tools to say yes to itself. The [read guard](../enforced.md) is on for it, in the mode that refuses, whatever you have set for yourself. With no read guard that this release knows on the Mac, no session starts.
- **The folder must be one that Claude Code trusts** already, as for a session in the Claude app.

### What waits for your yes

What your Claude Code settings allow does not count here: Garrick decides each action, by the exact action and not by what the session says about it.

| The action | What happens |
|---|---|
| Reading a file of its zone, a page of the two wikis that the [read guard](../enforced.md) lets it, your skills, and in `System/` only `rules.md`, `rules.local.md`, `context.md`, `skills/`, `tools/`, `templates/` and `garrick-docs/`; a plain `ls`, `find` or `grep` there, the Meetings wiki left out; loading a skill | It runs |
| A web search of at most 400 plain characters | It runs with no question. Its words go to the search service, so they leave this Mac. A session that was misled by a text it read could put words of its zone, or a name from the context file, into one, up to 400 characters each time |
| Writing a new note, or editing one, in its zone (a `.md`, `.txt`, `.csv` or `.tsv` file) | It waits for your yes, and a yes in the chat is enough: Garrick has a copy |
| Any other command; a file of another kind; a note too long or odd for the chat to show; reading anything else of the workspace, such as `System/names.md`, the workspace's `Inbox/` or an open zone; every use of a connector; a web search that is long or has odd characters in it | It waits for your yes in Telegram or at the Mac. A yes in the chat does not count |
| Writing an instruction file, a rule, a setting of Claude Code, or something that starts by itself on the Mac | The same, and the question says that this is what it changes, before the path |
| Reading or writing a file of another walled zone; `System/.sessions/` and `System/generated/`, which hold the words of every zone; keys and passwords; Garrick's own folders, the hooks' files and the file that says which Telegram chat is yours; a command that names one of those folders; a tool that is not on the list | It is refused, whoever says yes |

A no in the chat is always enough. An action waits for 15 minutes; with no answer it does not run. A yes counts once, for that exact action.

Only the Mac can show some actions whole, and only there you can say yes to them: a text over 3,000 characters, or one with a tab, two empty lines in a row, or a word in another alphabet such as Greek or Cyrillic.

When an action that the Ask box shows ends elsewhere, the box says how: nobody answered in time, where it was answered and with what, or that the work was stopped. Where the record cannot tell, it says that Garrick does not know whether it ran.

At the Mac, one sentence under the action says what Garrick can tell about it, such as that it can delete files or that it leaves the Mac. No warning is not a good sign: Garrick sees the words of a command, not what it does. Read the action itself.

**In Telegram** you get a message with the whole action in it. Reply *yes* to that message. A *yes* that is no reply, or a reply to another message, does nothing. The message leaves this computer: it holds the exact command or the exact words of a mail, and Telegram's servers see it. Garrick uses this way when Telegram is [paired](telegram.md), its receiver runs, and *Tell my phone* is on in Settings, Notifications. An action that is too long for one message, or that holds characters you could not see or could mistake, is not sent: the message says that it waits at the Mac.

**At the Mac** the action shows in the [Ask box](../app/ask.md), above the field, with its exact text and the buttons *Yes, this once* and *No*. With Ask switched off and no Telegram there is no place for that yes, and the start of a session says so. Where Ask cannot run, because no assistant is found on the Mac or the list of what Ask must never do is missing or changed, the Ask box does not open either: the action waits for a yes on Telegram, and with none it lapses after its 15 minutes.

You also get a notice, "A session needs your yes" and "A session has finished", in the ways you have turned on. It names the zone and nothing else. With no way turned on the start says so.

**Garrick cannot check who said yes in a chat.** The assistant passes it on. So a yes there releases only what Garrick can put back.

### A Codex session

Say "in Acme Review, let Codex tidy the notes on pricing", and the assistant opens a Codex session in place of one of Claude Code. When you name neither, you get Claude Code.

- **It has a switch of its own**: *May give work to a Codex session on this Mac*, on the same card. It is off until you turn it on. The yes for Claude Code does not count for Codex, and the other way round.
- **Codex must be on this Mac**, used and signed in at least once, and at version 0.180.0-alpha.5.1 or newer. If it is missing or too old, the assistant says so and starts nothing. The folder need not be one that Codex trusts.
- **The same rules decide.** A new note or an edit of one waits for a yes, and a yes in the chat is enough. A patch that changes several files, moves one or deletes one is declined; Codex can ask to run a command for that, which waits in Telegram or at the Mac. The question shows the session's name with *(Codex)* after it.
- **A note with a hidden line end is changed only with a yes outside the chat.** Pasted text can hold a character that some programs show as a new line and others do not. Garrick could not show you for certain which line changes, so it declines the patch, and Codex can ask with a command. A change to a note with Windows line ends is asked about at the Mac only.
- **The file has to be what you agreed to.** Garrick looks at the note just before your yes counts: if it changed since the question, the change does not run and the turn goes on. It looks again when Codex says that the change is done: if the note holds anything else than you were shown, the turn stops, the answer names the file, and the copy from before the prompt stays for seven days.
- **Your `~/.codex/AGENTS.md` is loaded into the session, and your own Codex skills belong to it**, those in `~/.agents/skills` too, as in any Codex session of yours.
- **Commands run in a closed space.** At each prompt Garrick gives Codex a list of what it may read: the zone, the Knowledge wiki, and in `System/` the same files as for Claude Code. A command or a script that only reads there runs with no question, and Garrick does not see it first. Every command that leaves that space waits for your yes: one that writes, or that reads anything else.
- **What this Mac says of itself is open to it too**: its settings files, such as `/etc` and `/Library/Preferences`, its name, serial number, network setup, account names and the list of its apps. A profile that left these out ran no command when it was tried. A program's settings there can hold a licence key. What a session reads of them goes to the company behind Codex.
- **Some places stay closed after a yes too**: other walled zones, open zones that the connection does not hold, `System/.sessions/`, `System/generated/`, the inboxes, keys and passwords, Garrick's own folders, and the folders of Codex, Claude Code and SSH. The zone's own `.git` is closed as well. Garrick tries each of them, and the network, before it sends a prompt, and starts nothing when one opens.
- **It has no connectors, no web search and no helpers, and its commands reach no network**, with your yes or without. So it cannot send a mail or push to git. Your words, its answers and what it reads go to the company behind Codex.
- **A page of the Meetings wiki waits for your yes** each time, and the read guard still refuses one of another walled zone.
- **Your own Codex rules can stop it.** If a file in `~/.codex/rules/`, or in a `.codex/rules/` folder of the workspace, lets a command run without asking, no Codex session starts, and the answer says which file. Rules that ask or forbid are fine.
- **Settings for Codex in the workspace stop it.** With a `config.toml` in a `.codex` folder of the workspace, of `Zones/` or of the zone, no prompt goes in, because Codex would take settings from it when you trust the folder. A workspace in a temporary folder, `/private/tmp` or `/private/var/tmp`, gets no Codex session either.
- **What it does not hold.** A command can find out whether a file with a name it guesses is there in a closed zone, though not what is in it. A yes to a command is also a yes to a program that it leaves running, which can go on after the turn. While a turn runs, a zone that you add to the workspace is not yet closed to a command that you say yes to: that starts with the next prompt.
- **Garrick makes no commit** after a prompt, for Codex or for Claude Code, and tells Codex not to try one. The copy below is what puts a file back.

The limits on the number of sessions, the time, the 15 minutes for a yes and the copy of the zone are the same as for Claude Code, and the three sessions count both.

### Putting a file back

Before each prompt Garrick makes a copy of the zone as it was, on the same disk, in the service's folder and not in Time Machine. After it, the copy keeps only what changed or went, for seven days, and the answer names those files. [Two commands](../commands.md#put-back-a-file-that-a-session-changed) list the copies and put one file back.

The copy holds the zone. What an action you said yes to did somewhere else, such as a mail that was sent, cannot be put back.

### What this does not hold

A program that you let run runs as you. It can read what you can read, the key that marks the service's records with it, and could then write a yes of its own. So read the action before you say yes to a command, a script most of all: Garrick shows the command, not what the script does. A command that names one of the refused folders is stopped; a script that opens it by itself is not seen.

A command that you let run can also leave a program behind that goes on after you stop the turn or end the session, when it starts that program apart from itself. And where the zone holds a link to another place, what a command does behind the link is not in the copy: the answer says so.

## Pause, revoke and turn off

In Settings:

- *Pause* closes access at once, with no restart. Nothing is uninstalled and every grant stays. *Resume* opens it again. A second *Resume* says "Remote access is already on." and a second *Pause* "Remote access is already paused.": neither is an error, and neither changes anything.
- *Revoke*, on a connected assistant, asks first, with the connection's name and short id. Then it removes that grant, and its next call is refused. Every device that used that sign-in stops. Your other connections go on working, one from the same assistant too.
- *Turn off* removes the start-up agent and clears a code that is waiting. Your connected assistants stay listed, and none of them can get in.

*Pause* and *Turn off* also stop the work of a [session that Garrick drives](#give-a-session-work-from-the-chat), within a few seconds, and what waited for your yes does not run. A command that already runs is cut off in the middle, so look at what it had done. The session itself stays open, so after *Resume* the chat can go on in it. A session in the Claude app is not stopped by either: end it on the connection's card.

Each of them blocks the very next call. They do not take back what an assistant already read. Under *What it may reach*, each zone has *Read* and *Write* boxes, open and walled. An open zone goes on when you tick one. For a walled one, ticking shows its notice, as above, and the zone is turned on only when you choose *Turn on*.

## When the Mac cannot answer

If the Mac is off or asleep, you see the assistant's own error, not a sentence from Garrick. Nothing in Garrick can answer for an absent host. A laptop sleeps when its lid is shut. After a power cut, a Mac with FileVault serves nothing until someone logs in at it. The service starts at login and keeps running while remote access is on. The start-up file names Garrick.app as the app it belongs to, so that macOS can list the service under Garrick, and not under *python3*, in *Login Items & Extensions* and in its notice about background activity.

## What is not verified yet

- **Correcting a note from a phone.** The tests make, change and settle drafts through the service's own tools. Nobody has yet said "correct that note" on a real phone, or counted how many times the assistant's app asks.
- **Giving a session work, with the real Claude Code.** The tests use a stand-in for it, and none of them calls the real one. These points are for the first try on a real Mac:
  - The help of the Claude Code you have names every option that Garrick needs. If one is missing, no session starts and the answer says which.
  - An action that your own Claude Code settings allow still waits for your yes.
  - Garrick's own hook runs before Claude Code asks, and Claude Code runs a changed command as Garrick changed it.
  - The next prompt goes on in the same conversation, your skills load, and a command after a `cd` you said yes to starts in the zone's folder again.
  - The message on a real phone shows the whole action, and a reply of *yes* there releases it.

## Known limits

- **The caller's address.** Whether a relay passes it on is treated as not known, so the sign-in limits cannot rely on it: behind a relay all callers count as one. With an address of your own, passing it on is off by default.
- **Changes at the assistant's side.** Garrick's tests use saved copies of the sign-in documents that ChatGPT and Claude publish, and never reach their sites. If one of them changes its document, a sign-in can be refused until Garrick follows.
- **ChatGPT's site has to be reachable.** A ChatGPT connection renews its sign-in every ten minutes, and for that the service needs ChatGPT's published sign-in document. It keeps the document for an hour, then gets it again. When this Mac cannot reach chatgpt.com, the connection stops when that hour is over, and it cannot renew until the site can be reached. The same holds for a Claude connection that signs in with a published document.
- **Only read and write.** A sign-in that asks for any permission other than `read` and `write` is refused.
- **A slide's picture.** A slide with many fonts, charts or pictures may be drawn differently from PowerPoint.

## What is not in this release

Approvals from the phone, switching a reach from the phone, delete, adding a party, owner-only operations and long jobs. Sign-in with a passkey comes in a later release.

## What it needs, costs and sends

<!-- facts: remote, written by tools/extras_page.py from extras/*/extra.json: change the manifest, then run it with --write -->

- **Needs** the Garrick app first.
- **Needs** an address: a relay or a server of your own brings the assistant's calls to this Mac.
- **Setup:** About twenty minutes, in Settings › Remote access.
- **Cost:** Nothing from Garrick. A relay or a server of your own may charge.
- **Secret:** The grants of connected assistants, kept in ~/Library/Application Support/Garrick/remote/, which only you can read.
- **Leaves this Mac:** to a connected assistant: what its notice says, in `extras/remote/notice.md` and `extras/remote/manifest.json`.
- **The check looks for:** the service would start: this computer may serve and the address is set; the service is loaded.

<!-- /facts: remote -->

## What you lose without it

Only the service. Everything else in Garrick works without it, and nothing here changes when it is off.
