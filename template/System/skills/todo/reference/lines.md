# Todo: one line

Read `../SKILL.md` first: it says where things are, how to answer, and what may cross zones. This file is the procedure.

## Tick, reopen, date or add one line: "tick X", "that's done"

A single line is not a sweep. Where `System/status/page_action.py` exists
(the status page is installed), change it through that and edit nothing by
hand: the same code the page's buttons and the Ask box run, so the edit, the
commit with the wall check and the page's rebuild happen the same way
wherever the request started.

```sh
python3 System/status/page_action.py todo-done --zone <Zone> --line "<the line's text, or enough of it to be the only one>"
python3 System/status/page_action.py todo-undo --zone <Zone> --line "<text>"
python3 System/status/page_action.py todo-date --zone <Zone> --line "<text>" --date <YYYY-MM-DD, or ->
python3 System/status/page_action.py todo-add  --zone <Zone> --text "<action>" [--target "<Project>/<Thread>"] [--date <YYYY-MM-DD>]
```

Two more change a line's words or take it off the list, and Distil uses them:

```sh
python3 System/status/page_action.py todo-edit   --zone <Zone> --line "<text>" --text "<the whole new description>"
python3 System/status/page_action.py todo-retire --zone <Zone> --line "<text>" --reason "[<short title>](<link>)"
```

`todo-edit` keeps the line's thread, tags, sources and dates, and refuses words
another open line of the thread already has. `todo-retire` moves the line, still
open, to the expired archive with `superseded by` and the source at the end; it
deletes nothing. Each is one commit through the wall check, as a tick is.

The executor commits the whole `Todo.md`. A hand edit of your own still
waiting in it would go into that commit under the tick's message, so before
the call run `git -C "Zones/<Zone>" status --porcelain -- Todo.md`: if it lists
the file, commit your edit first (stage by name), or make the call first and
the edit after.

It prints one sentence. A line that is not there, or that two lines say, is
refused in one line and nothing is written: give more of the line. `todo-undo`
reopens a line ticked today. Without the status page, edit the line by hand as
the header says and commit `Todo.md` with the wall check, as a sweep does in
step 8. A sweep itself (steps 1 to 8) is unchanged, and keeps writing by hand:
it is many lines and one commit, and the page picks it up at the next rebuild.
