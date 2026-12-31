# The architecture page's internals

These sections were part of the [architecture page](../../architecture.md) until 0.105.0. They are for those who change Garrick's code, and are not installed.

#### The Garrick App's actions

In the Mac app, its buttons act: they tick, date and add Todo lines, park and wake threads, make, rename and delete projects and threads, and open a piece of work in Claude, Codex or cmux.

Every action, from a button, the Ask box or a skill, goes through `page_action.py` in the status extra, and every one is declared in one table, `DECLARED` in `System/tools/operations.py`. A row per verb names the fields a request may carry, which of them say what the request is, what it may touch, whether it commits, whether a retry is safe, and what must still be true for it to run. Validation is closed: a request that carries a field its verb does not declare is refused, and the field is named. Park, wake and the four Todo verbs, the subset `OPS`, also keep a durable record in `operations.jsonl` in the jobs folder, so a reloaded page can find an action still running or learn how it ended, and so the same request sent again is recognised: joined or answered inside a double click's window, and past it, for as long as any client could still be waiting, asked about rather than done twice. A date or an edit of a Todo line changes the line's key, so its reply names the new one as `new_key`; the record keeps it, so a repeat that is joined to the first request or answered from the record carries it too, and a record written before 0.89.0 has none. That folder is outside the workspace, so the record is never committed; the notes and git stay the record of what changed. A launcher, such as *Claude*, is reported the same honest way: the page says only that it is opening, and the Mac app, which alone knows how it went, says what opened. A Mac app built before that change says nothing back, so the opening line is all there is until it is rebuilt.

#### The view model

The Garrick App does not read your notes to decide what a card means. The core does that, in `System/tools/view.py`, and builds one JSON document of the workspace: `view.build(root)`, also `garrick_lib.view`. `status.py` takes the document and draws it, so a change of wording or layout cannot change what is true, and what is true can be tested without a page. The module reads through `work.py`, the one reader of the piece of work, and offers each piece the verbs of `DECLARED` that apply to it. It writes nothing.

Every record carries its zone. A count is of one zone or one wiki, never two added together. `build(root, scope=["Work"])` holds that zone's records alone, and a zone folder that is a link, or an `Inbox` or a thread folder that leads out of its zone, is left out. What the page still reads for itself, because no core module owns it yet, is named in the document's `left` list.

The shape, with one piece of work and one inbox:

```json
{"api": 1,
 "zones": [{"name": "Work", "linked": false, "done": 0, "held": [],
            "projects": {"Acme": {"status": "live", "spoken": "", "own": false, "heading": false,
                                  "hub": "Zones/Work/Acme/Acme.md", "party": ["acme"],
                                  "files": 4, "layout": ["split"]}},
            "open_links": [["Pricing"]],
            "todo": {"file": "Zones/Work/Todo.md", "order": ["Inbox", "Soon"],
                     "tasks": [{"file": "Todo.md", "section": "Soon", "key": "0f3a9c21d4b7e855", "text": "Send the memo",
                                "thread": "Pricing", "target": "Pricing", "unsure": false, "due": "2026-11-25",
                                "scheduled": null, "priority": null, "tags": [], "waiting": false, "also": [], "src": null,
                                "line": "- [ ] [[Pricing]]: Send the memo 📅 2026-11-25",
                                "note": "Zones/Work/Acme/Threads/Pricing/Pricing.md", "label": "Pricing",
                                "project": "Acme", "tname": "Pricing",
                                "belongs": "Zones/Work/Acme/Threads/Pricing/Pricing.md", "marked": false, "markable": true}],
                     "done": []},
            "questions": [{"file": "Acme/Needs you/fence.md", "zone": "Work", "ask": "Which fence?", "options": ["Cedar", "Pine"],
                           "asked": "2026-11-20", "own": "", "work": "Acme", "intake": false}],
            "work": [{"id": "Work/Acme/Pricing", "zone": "Work", "project": "Acme", "thread": "Pricing",
                      "shown": "row", "state": "active", "held": false,
                      "note": "Zones/Work/Acme/Threads/Pricing/Pricing.md", "rel": "Acme/Threads/Pricing/Pricing.md",
                      "hub": "Zones/Work/Acme/Acme.md", "party": ["acme"], "updated": "2026-11-02", "spoken": "",
                      "heading": false, "files": 3, "open": 1, "resume": true, "resumed": "2026-11-02", "checkpoint": null,
                      "touched": "2026-11-02",
                      "read": {"block": true, "date": "2026-11-02", "where": "Drafting.", "rows": {}, "entry": null, "about": ""},
                      "actions": ["park", "rename", "move", "delete", "continue", "open", "close"]}]}],
 "today": "2026-11-22",
 "queues": {"inbox": [{"place": "Work", "kind": "zone", "folder": "Zones/Work/Inbox", "count": 2}]},
 "wikis": [{"name": "Meetings", "folder": "Wikis/Meetings", "log": "Wikis/Meetings/wiki/log.md", "count": 12,
            "when": "2026-11-20", "title": "Weekly review", "markdown": false, "page": "wiki/sources/review.md",
            "unread": false}],
 "repos": [{"name": "Work", "folder": "Zones/Work", "dirty": 1, "changes": [["Acme/Acme.md", ["unstaged"]]],
            "unread": false, "since": "2026-11-21T09:12:00", "last": "2026-11-20T17:30:00"}],
 "graph": {"places": [{"name": "Work", "folder": "Zones/Work", "zone": true}],
           "notes": [{"place": "Work", "zone": true, "path": "Zones/Work/Acme/Acme.md", "rel": "Acme/Acme.md", "type": "project",
                      "status": "active", "updated": "2026-11-02", "party": ["acme"], "title": "Acme"}],
           "edges": []},
 "example": null,
 "system": [{"name": "Sys", "notes": ["System/Sys/Sys.md", "System/Sys/Threads/Job/Job.md"]}],
 "left": ["waiting sessions"]}
```

`files`, `open`, `layout` and `open_links` are what the Rename, Move and Delete dialogs say: the files a delete would take, the open lines of the zone's `Todo.md` that link a note, and the layout change a project offers; `open_links` holds only the names of the notes a line links, never its words. `shown` says where the page draws a piece: `row` (live), `parked`, `done` or `hub` (a hub's own resume point beside its threads). A done piece carries no resume fields, as its note is not read. `todo` is the zone's open actions, as the Todo tab draws them: every open line of the zone's notes with the note it names (`note`) and the project and thread of that note, the `## ` headings of its `Todo.md` in order, and the lines ticked on `today`, the day the build counts from. The view model decides which note a line names; the page decides what late means and how a row sorts. A zone folder that is a link has no `todo`, and a note that is a link into another zone or a wiki gives that zone none of the lines it leads to. `questions` is what Garrick asked and waits on, the open files in the `Needs you` folders of the zone, its projects and its threads, oldest first; one put off to a day that has not come is left out, and a project, thread or file that is a link into another zone or a wiki is not read. `wikis` is each wiki's log: how many entries it holds and the newest one, with the page it names, taken from the wiki's own folder; a log that is a link into another zone or a wiki is not read, and a wiki belongs to no zone, so a build limited to some zones holds none. `repos` is what each repository has uncommitted: the root, each zone, the wikis, and a wiki with one of its own; a repository git could not read is `unread`, never clean, a zone folder that is a link has none here, and a build limited to some zones holds those zones' repositories alone. `graph` is what Explore draws: every note of the zones and of the wikis with its place, kind, status, date, parties and title, and the links between notes as pairs of indexes, each pair once. Notes in an `Inbox`, in an archive or raw folder, hidden notes, instructions and what the vault excludes are left out, and so are a zone folder that is a link and a note that is a link into another zone or a wiki; a build limited to some zones holds those zones' notes and no wiki. `example` names the zone the worked example is in, by the `.example.json` marker that zone holds, or is null. `system` lists the projects kept in `System/`, which belong to no zone: the hub note and each thread note, by path, so the page can match a Todo line's link to one; a build limited to some zones holds none of it. The field names are stable: the page, the tests and any later reader build on them.

Settings has a document of its own: `view.settings(root)`, from `System/tools/view_settings.py`. It is not part of `build()`, because Settings is the page's and not a zone's, and it names every zone's walled flag, so it never rides in a document built for one zone. It reads the files the page used to read for itself and writes nothing: the choices in `System/garrick-settings.json`, the fade settings, the notice switches, the channels, the read guard's state and log, the flags, and this computer's role. `status.py` draws it. A reader that cannot read its source leaves its field empty or `null`, and the section is drawn as it is when that source is missing. `view.settings(root, only=("flags",))` reads the parts named and no others.

```json
{"api": 1,
 "desk_agent": "claude",
 "flags": {"effort": false},
 "release": {"number": "0.79.0", "installed": "Garrick 0.79.0 ...", "notice_on": false, "notice_every": 1, "stale": []},
 "usage_counts": true,
 "walls": {"flags": {"Work": true, "Personal": true}, "pending": false},
 "notifications": {"settings": {"tell": {"needs-you": true}, "after": 10, "quiet": {"on": false, "from": "22:00", "to": "07:00"}},
                   "tell": [["needs-you", "a session needs me"]], "after_max": 120, "own_way": {}},
 "channels": {"settings": {"ask": {"tier": "sonnet", "effort": "medium", "autonomy": "read"}},
              "capability": {"ok": true}, "names": ["ask", "telegram"], "tiers": ["haiku", "sonnet", "opus"],
              "efforts": ["low", "medium", "high"], "levels": {"ask": ["read", "act", "full"], "telegram": ["read", "act"]},
              "telegram": {"state": "off", "said": "Telegram is not set up.", "last": ""}, "held": []},
 "memory": {"age_said": "...", "wake_said": "...", "error": null, "settings": {"wikis": {}, "kinds": {}, "pins": {}},
            "counts": {"Meetings": {"working": 12, "dormant": 0}}, "full_list": {}},
 "machine": {"role": "solo", "name": "", "server": ""},
 "read_guard": {"state": {"registered": false, "mode": "off", "cross": "deny", "tools": [], "skip": [], "problem": "", "would": {}}, "codex": false}}
```

What stays with the page, because it is this Mac's and no workspace's: which apps are installed, this Mac's launchd agents (the page hands them in, so a notice row can say who sends it), and whether cmux is here. A zone's colour and icon, and each kind of note's colour in Explore, are read for the cards too, so the page reads them once for both.

#### What the App reads on this Mac

Some of what the page shows is this Mac's and no workspace's: the jobs the scheduler runs, and the files the App keeps under `System/`. None of it is in `build()`, so a document built for one zone holds nothing from it. Each has a reader of its own in the core, reached through `view.py`, that reads the same files the page used to read, writes nothing, starts no process and gives its empty value for a file that is missing or does not read, never a path or the text of an error. `status.py` keeps what a state means (late, idle, failed), the words of a row and how it is drawn.

The scheduled jobs are `view.jobs_reader()`, from `System/tools/view_jobs.py`. Each reader takes the folder it reads as its first argument (the jobs folder, or the launch agents folder), as the page's own functions did, and follows no link or `..` that they did not. It does not load the jobs extra: the extra's own lock rule stays with the page, which has it loaded or not. Which job is late or failed, and whether the Status tab carries its red dot, is one rule in `view.status_reader()`, from `System/tools/view_status.py`: the page calls it as it draws the Scheduled jobs card, and the helper calls it to give the menu its dot, so the two always agree.

```json
{"agents": {"brief": {"agent": true, "env": {"GARRICK_ABOUT": "A morning brief"}, "label": "garrick.brief",
                      "about": "A morning brief", "plist": "/Users/jo/Library/LaunchAgents/garrick.brief.plist",
                      "mtime": 1763000000.0, "timing": {"StartCalendarInterval": {"Hour": 6}}}},
 "heartbeats": [{"name": "brief", "heartbeat": {"job": "brief", "finished": "2026-11-20 09:00:00", "exit": 0}}],
 "runs": [["2026-11-19 09:00:00", 0, false]],
 "steps": [{"step": "effort", "exit": 1}],
 "lock": {"dir": true, "until": "1763000600 4242 1763000000", "mtime": 1763000000.0}}
```

`agents` is the plists that run `job.py`, by job name, with the keys the schedule is read from; `heartbeats`, `runs`, `steps` and `lock` are what one job's files say, each from the file the job's name gives. The page works out the schedule in words and how long before a run is late from `timing`.

The App's own files are `view.app_reader()`, from `System/tools/view_app.py`: what drift.py last found, the installer's version stamp, what the last run of Process the Inbox left, the release notes, the check's kept result, Nurture's record of a day, the check settings and a zone's follow-up records. Each reader takes the folder or the file the page's own reader took. A file the page both reads and writes has its read here and its write in `status.py`: the page still writes the check's kept result, and only reads it through the core.

```json
{"drift": {"files": [{"state": "drifted", "project": "Acme", "file": "Threads/Pricing/memo.docx", "zone": "Work",
                      "here_changed": "2026-11-01", "shared_changed": "2026-11-05", "newer": "shared", "here": "a", "shared": "b"}]},
 "stamp": {"from": "release", "tag": "v0.80.0", "commit": "abc1234"},
 "inbox": {"at": "2026-11-20T09:00:00", "state": "done", "say": "Filed 2 items.", "places": {"Work": {"needs": 1}}},
 "check": {"workspace": "/Users/jo/Garrick", "at": 1763000000.0, "result": {"errors": 0, "warnings": 2}},
 "report": {"standing": [{"kind": "wall", "path": "Zones/Work/a.md:3", "line": "x", "check": "wall"}]},
 "settings": {"todo-chase-days": {"Work": 3}},
 "follow_ups": {"3f0a": {"found": "answered"}}}
```

`inbox`, `check` and `report` are `null` where there is no such file. Whether a kept check result is this workspace's, whether a run of Process the Inbox is recent or still going, and what a record means are the page's. The release notes are read as text.

The menu and the Todo tab have readers of their own too, so the Garrick App can draw them without the page. `view.menu_reader()`, from `System/tools/view_menu.py`, builds the menu bar icon's document: per zone, its live projects and their live threads, each with its name, the name to say, its note, its folder, whether a session is open in it, and what the desk would open; the Status warning (the red dot) and the reasons for it; the launchers; and what waits in the inboxes. It reads the notes through `view.build` and writes nothing. What only the App knows is given to it, never read: the open sessions, the apps that will work on this Mac, whether the desk can act, and the jobs, the check and the ledger that the warning is judged from. `to_menu_data()` maps the document to the shape the page's `menu_data()` has always made, and a test holds the two equal for every mix of launchers, desk and sessions. The Todo tab's document is `view_todo.tab(root, today)`: each zone's groups, the lines in them with the day each counts and whether it is late, the lines ticked today, the counts the tab shows, the follow-ups that are due with what a follow-up found, and the chase days. How a row is sorted inside its group, and the marks and held requests of a roaming machine's outbox, stay with the page: the sort needs the Markdown reader of an extra, and the outbox is this Mac's. A zone's rows come from that zone's notes alone; a zone that is a link has none. `tests/test_contract_menu.py` and `tests/test_contract_todo.py` freeze each document's fields, so one added or removed fails the test, and hold each document to the page's own facts on one frozen clock.

The page gates retired with the page in 0.98.0. `tests/retired_gates.json` names each one, and every test that went with the page's code, with what replaces it: the read helper's documents against the last release's, the app's `--drive` dumps against the last release's app, or the Settings window against the last release's window (`tools/settings_controls.py`). Where nothing replaces a gate, because what it held went with the page, the row says why. `tests/test_retired_gates.py` fails when a test module or tool the last release had is gone with no row.

What stays with the page, and why. The sessions that wait for you (`waiting_rows`): they are read from this Mac's assistant transcripts by `agents_working.py`, the extra's own reader, which the Mac app also uses to keep the Mac awake; it reads no folder of the workspace, and a core module cannot import an extra, so the view model names it in `left`. Where the workspace is, and the zone names the page lists while the core's tools are older than the page (`workspace_find.py`): these run before any view model exists and must work when it is missing, so they are the extra's, by design, not the core's. The module sits in the same folder as `status.py`, updates with it, and loads nothing from a folder before that folder is known to be a workspace. What the page writes and reads back itself stays with it: the page, the flags it was built with, and the check's kept result (its read is the core's). Beside `status.py`, the extra's other modules still read zones, wikis and notes, each for its own job and none for the view model: `questions_panel.py` and `finding_queue.py` (the Context card: the wikis' open questions, the file a finding names), `page_action.py` (the notes and `Todo.md` an action edits), `todo_lines.py` (the lines of a zone's notes, for ticking and editing), `outbox.py` (a roaming machine's queued Todo requests), `your_work.py` (where a new piece of work may go: the zones, the worked example's marker, the hubs put away), `work_files.py` (a folder of your own that a piece of work points at), `inbox_run.py` (the inboxes, and the links in `Zones/.shared`), `ask.py`, `ask_tools.py` and `ask_scope.py` (what an answer in Ask may read), `engine.py` and `hold.py` (the folder an exchange is bound to, and the target of a held write), `channels.py` (the zone names), and `effort.py` and `handoff.py` (session transcripts, and the working folders in them). `guide.py` reads Garrick's own docs. `status.py` reads no zone, wiki or note itself; it still resolves the path of a wiki page it links to and of a thread's folder it compares with the open sessions, which lists nothing and opens no file. The jobs extra's own files (its agent module, its ledger and its deny list) and the check's own program are read by the code that owns them.

#### The read helper

The Mac app reads the menu's and the Todo tab's documents through one helper, `extras/status/live.py`, so that the menu bar icon and the panel stay current with the window closed. The app starts the helper as a child process and talks to it over its standard input and output, one JSON object per line, and the helper ends when its input closes. It is standard library only and has no socket, no lock, no state file and no log file: it reads, and writes nothing of its own. It calls the readers described above (`view.menu_reader()`, `view_todo.tab`, the jobs reader and the reader of the check's kept result) and never runs the page's own build. Three things a page build does in passing have an owner of their own in `extras/status/duties.py`, which needs no page build: the outbox replay, the check's kept result and the release check (which reaches the network only when the release notice is on and due). With the app open, the helper runs them when the app asks, at the helper's start and at each page build the app makes (the check once at the app's start: when no page exists yet, the first build runs it and the helper's request leaves it out), one request at a time (a request that comes while one runs is kept and run once after it), and each duty under a lock of its own in `System/generated/` so that a second runner skips a duty that is running. Quitting the app does not cut a run in flight: the helper finishes it. On a disk that refuses file locks no duty runs, and the helper says so in one line. With the app closed, the nightly job's page build runs them, as before. With no app and no jobs extra, nobody runs them: a workspace that has neither has no outbox replay, no fresh check result and no release check until a page is built by hand. A page build still does all three itself; that stays until the page goes. What tells it to read again is file events on `Zones/`, `Wikis/` and `System/` (not `System/generated/`, and not git's object folders), the check's kept result by name, the jobs folder, what the app sends it, and midnight and wake. A burst of events gives one build at a time and at most one a second. Each start has an identity and each document has its own generation, so a late or older document is dropped and a restarted helper's first documents are applied. The first message names the protocol version, and a helper that does not speak it ends without reading the workspace. The whole protocol is in the module's text. The menu's red dot is the core's own verdict on late and failed jobs, the kept check and refused calls (`view_status.py`), which the helper reads from the jobs folder, this Mac's launchd agents folder and the check's kept result, and which the page uses too. The app draws the menu and the panel from the helper's `menu` document, and from the page's own message until a first document has come, or where the helper is missing, too old or too new. A change in a document asks for a page build, so the web tabs follow, and a helper that is not running leaves the old rule: a page more than 30 minutes old is rebuilt at launch and when the app comes forward. When the helper stops, the app shows the documents it kept and says they may be old, starts it again at most once a minute, three times in a row (a helper that stayed up for five minutes has its tries back), and then waits for Refresh or the next launch. Actions work as before, because they never went through it.

#### What the App counts

The App counts which cards are opened, in `System/garrick-usage.json`: a card id, a day and a count, written by the status extra (`status.py` owns the file, through `page_action.py`'s `count-card`) and never committed. `System/tools/usage.py` reads it, with the operations journal and the App's action log, and prints the report. The setting `usage-counts` in `System/garrick-settings.json` turns it off. See [Counting which cards you open](../../app/settings.md#counting-which-cards-you-open).

### How an action is recorded and settled

Every action that makes a commit (a park, a rename, a Todo tick, a note, a wrap, a write from a remote assistant) has its own record, and that record is written before the commit and closed after it. The Garrick App, a session and the remote access extra all go through the same code in `System/tools/operations.py`, so they leave the same record.

**What the record holds.** An operation id, the verb, the zone, a hash of what was asked, the commit the zone was at when the action began, who sent it, the times and where it got to. It holds none of your words: no note text and no Todo line text. It sits in the git folder of the repository the action changes, `.git/garrick-ops/`: the zone's own, or, for an answer to a finding, the zone's or wiki's the page is in. It travels with that repository and is never committed. A call names one repository, so an action in one zone never reads another zone's records, and what a stopped action left is settled and reported by the Mac app (`operations`), which keeps what is in flight for every window, or by the page itself where the app is older; a session, the ask box or a remote assistant gets nothing from it and marks nothing. A copy of the action's id and hash also goes into the commit's message as two last lines, `Garrick-Op` and `Garrick-Payload`, for every commit Garrick's page makes itself and for a rename, a move, a layout change and a deletion. A commit another tool makes on the action's behalf carries no such lines: Garrick then trusts it only while it is still in the history. Git's own history is the proof of whether the commit was made. A commit someone made by hand with the two lines is taken as the action's own.

**What happens in each case.** When an action ends, Garrick settles its record from git: one commit carries this id and this hash, so it is done, and the record names that commit; or none does and the zone is where it was, so it is not done. If Garrick was stopped in the middle (the Mac slept, the process was killed, the power went), the next run, or the next time the page asks what is running, does the same reading from git and says what it found, once:

- the commit is there: it was done, with that commit named;
- the commit is not there and nothing else changed: it was not done, and you can do it again;
- anything else, such as a commit with that id but another hash, two commits with it, a zone that something else changed in the meantime, or a repository Garrick cannot read: Garrick says it cannot tell, names the commit it found, and runs nothing.

**One action, one commit.** Sending the same action again with the same id gives back the first answer and makes no second commit. The same id with different words is refused. Git decides, not the file: before an action runs, Garrick reads the repository's history for a commit that already carries its id, so a record edited back to its start, or deleted, cannot make a done action run again when its commit carries the id. A few commits carry no id (the answer to a finding, an undo, a wall allowance); for those the record is the only evidence. A record that is damaged or in the wrong place no longer matches its seal and nothing runs on it. The seal catches that, not a record written on purpose.

**What you see.** If Garrick stopped in the middle of something, the page, when it asks what is running, gets a plain sentence for it, and shows it for the actions it keeps a list for: it went through, it did not and nothing changed, or it cannot tell and which commit to look at. Software older or newer than this one on the same workspace keeps working: the side that lacks the record carries on as before, without it.
