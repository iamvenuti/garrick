# Extra: scheduled jobs

Nothing in core Garrick runs on its own. There's no cron entry, no launchd job and no background process installed by `install.py`. Running the check, wrapping a thread, filing a meeting: all of it happens because you or your assistant did it in a session.

Two kinds of thing can run on a schedule, and they need different amounts of care:

- **A script**, such as `System/tools/check.py` or the [mail fetcher](ways-in.md). It does the same thing every time and calls no assistant.
- **An assistant**, given a prompt and nobody to answer its questions. `extras/jobs/` holds what that needs: a runner, a wrapper, a spend ledger with caps, for Claude, a profile that denies the sending, sharing and deleting tools it names, and one example job.

## A script on a schedule

On macOS, a launchd agent is the usual way to run something without a terminal open. A plist that runs `/usr/bin/python3 /Users/<you>/Garrick/System/tools/check.py --json` once a day is the smallest version. launchd does not expand `~` or start in your workspace, so every path in the plist is spelled out in full. This is also why the installer refuses a workspace under `~/Documents`, `~/Desktop`, `~/Downloads` or `~/Library`: macOS stops a scheduled job from reading there. The check fixes nothing on its own; it tells you sooner that something needs fixing. The fetcher, `extras/fetch/imap_fetch.py --config <file>`, runs the same way every few minutes, and only saves mail into a zone's inbox: sorting it still waits for you to say "process the inbox".

### Backing up every repository

A workspace is several repositories (the root, each zone, the wikis), and the one nobody remembered to push is the one that matters. `extras/jobs/backup.py` commits and pushes them all, and calls no assistant. Copied into `System/jobs/` with the rest, it runs through `job.py`, so it has a log, a lock and a watchdog; `launchd/garrick.gr-backup.plist` runs it at 12:30 and 23:30, as the job `gr-backup`. A repository with no remote is committed and not pushed, and the job does not say so: until you add a private remote, the backup is on this Mac only.

For each repository with changes, it stages everything, runs the wall check on what is staged, unstages each file the check refuses, and commits the rest through the repository's own hook. A single walled note never stops a whole zone from being backed up: it stays on disk, uncommitted, and one notice names it, sent again only when the list of held files changes. Then it pushes, never with force, and never after a rebase or a merge: a remote that has moved ahead is left alone, and the run fails so you are told to pull by hand. Offline, it commits and holds every push for the next run. Its exit code is the worst outcome of the run: 0 when everything went, 5 when files were held back, 6 when offline, 1 for a failed commit or push. Set `GARRICK_QUIET_EXITS` to `5 6`, as the plist does, so the two quiet outcomes raise no failure notice; offline for more than three days counts as a failure, so a push that fails for another reason is not quiet forever.

### The nightly job

`extras/jobs/nightly.py` is Garrick's one nightly job, `gr-nightly`. `launchd/garrick.gr-nightly.plist` runs it at 05:15, before the todo sweep, through `job.py`. Only its answers and tidy steps call an assistant, and only when an answer or an untidy page waits. It runs eight steps, in order, and each one runs whatever happened in the steps before it:

1. **hooks**: the wall check, in every zone, in `Wikis/` and in each repository inside a project that lacks one, through the workspace's own `System/tools/check.py --install-hooks`. It writes the four hooks a repository is missing, so the Context card never asks about them. A hook that is yours, in the place of one of Garrick's, is left as it is: the step still passes, and the card asks about that one. Without `check.py` the step is skipped.
2. **nurture**: Context Nurture's mechanical fixes, as the next section says. Its `--scope` and `--digest` go in the plist as they always did. This step runs `check.py` in full, the only full check of the night.
3. **answers**: `extras/jobs/work_in.py`, which works in the answers you gave to the Context card's questions that still wait to be worked in. Closing the queue asks for that at once; this step is what is left, so an answer you gave and never pressed anything for is worked in overnight. It makes one assistant call for each answer, the oldest first, and none for a place with nothing waiting. Each call names its own question and its own place only ("work in the answer in Work"), so no call ever holds two zones' answers, and says which tools it has: it looks with Read, Grep and Glob, the shell runs only the page's `question-work` and `question-done`, and it never waits for a file to change or runs the lint, and each answer is committed when its call ends: a call stopped at the step's limit loses only its own question, every answer worked in before it stays, and what is left waits for the next night in the same order. It goes through `agent.py`, so the scheduled jobs' own caps (`GARRICK_CAP_CALLS_DAY`, `GARRICK_CAP_CALLS_HOUR`, `GARRICK_CAP_COST_DAY`) and deny profile hold it, and it adds none. A call writes pages and commits nothing; the step commits what that call changed, by name, in that wiki's repository, through its hooks, and, if a hook refuses, puts back only the pages `question-work` listed for that answer, after copying them to the wiki repository's `.git/garrick-put-back/` folder. A page another writer edited while the call ran is neither committed nor put back. An answer it could not work in (a cap reached, no answer from the assistant, an unclear answer, a refused commit) comes back on the Context card as a question with the reason; the file `System/generated/status-answers.json` holds a code and a day for each place, never a path, a title or an answer. A call starts only when the time the step has left for it is at least 240 seconds, and at least as long as the longest call of that run took; an answer that does not fit waits for the next night, and the step still exits 0. A question whose call is stopped at the step's limit on two runs, each time with at least nine tenths of the step's allowance (one stopped with less, behind a slow answer, is called first the next night), is held as too long: the Context card says so in plain words, the next night skips it and works the others, and it comes back to the step once you work it in yourself (the file keeps a short hash of the question, never its path or its title). A call's commit holds only the pages `question-work` lists for that answer, with the question's own file and the raw answer it cites; any other path the wiki has changed meanwhile is left exactly as it is, and the line of the place says how many (`2 other changed paths in the wiki left as they are`), never which. A listed page that was already changed before the call is committed only if the call changed it; otherwise it is left as it is, and the line says how many (`1 listed page already changed before the call left as it is`). A call stopped while it runs makes the step exit 124, so the nightly summary says `answers exit 124` and the job shows red; the line of the place says it was stopped. When the step starts no further call because it would not fit, no call was stopped: the step exits 0, the Context card asks nothing about the answers that wait for the next night, and each place's line says how many were worked in and how many are left (`Work: 3 worked in, 1 left`), each count of that one place. Without the Garrick app the step is skipped.
4. **tidy**: `extras/jobs/tidy.py`, which tidies pages nobody needs to be asked about (see [What the night tidies](#what-the-night-tidies)). Without the Garrick app the step is skipped.
5. **effort**: `System/status/effort.py --record`, which keeps each day's totals for the [Effort view](../app/settings.md#preview-features) after Claude Code has deleted the transcripts they came from. It takes the `--also` and `--moved` arguments the plist gives it, the same ones `status.py` takes.
6. **recall**: `System/tools/recall.py nightly`, which writes the sessions Claude Code and Codex kept since the last run into the gitignored `.sessions/` folders (see [Recall](../commands.md#recall)), then brings Recall's search indexes up to date. It reads only new or grown transcripts, newest first. A run that reaches its time budget after writing sessions is reported as `partial`, and does not fail the job; the rest are written the next night. Without the tool the step is skipped.
7. **nightly.local**: the workspace's own nightly checks, `System/jobs/nightly.local`, run in the workspace when that file exists and is executable. Garrick never ships or changes that file. Without it the step is skipped, and that is not a fault. A file that is there but not executable is skipped too: the job stays green, the step says `skipped: not executable (chmod +x …)`, and the job's row on the card turns amber until you fix it.
8. **status**: `System/status/status.py --same-flags`, the status extra's duties: the outbox replay, the check's kept result, so the app shows the workspace after the night's fixes, and the release check; then Explore's page. It builds no page (0.98.0), and its one line in the log says what ran. It runs even when a step before it failed. With the Mac app open its helper runs the same duties, and with no app and no jobs extra nobody does ([architecture](../architecture.md)).

Each step has a time limit of its own (30 seconds for hooks, 21 and a half minutes for nurture, 10 for the answers, 5 for effort, 3 for recall, 10 for `nightly.local`, 8 for the status duties), so a step that hangs is stopped with exit 124 and the rest still run. The tidy step has no limit of its own: it gets the time the steps before it left unused, at most 20 minutes, and is skipped when that is under 3, so the steps after it always keep their whole limits. The limits add up to at least 2 minutes less than the job's hour, so a slow night is ended by a step's own limit, not by the watchdog. Each step runs in a process group of its own, so stopping it stops everything it started, a `git commit` included, and nothing of it goes on outside the job's lock to meet the todo sweep at 05:45. Its output, standard error included, goes to the job's log as it comes. When the job itself is stopped (`launchctl bootout`, a logout, a shutdown), `nightly.py` stops the step under way within two seconds, before `job.py` would kill it, and records the step's process group in the jobs folder, with the time the step started, so `job.py` stops that group too even if `nightly.py` is killed outright, and only while its first process is still that step; a record left by a run that died some other way is taken away, never acted on; a step that ignores SIGTERM is not left behind. The plist gives the job `--timeout 3600`. The job exits 0 when every step did and 1 when any did not, so any failed step turns the job red. Each step's own exit code, its seconds and its last ten lines go into the heartbeat as `steps`, and the reason a failed run gives names the step and its code: "exited 1 after 61s; nightly.local (exit 2) failed". The job's panel in the Garrick app lists the steps of its last run. A step that failed that night shows the job in red, on the *Scheduled jobs* card and as a dot on the Status tab, once the job's heartbeat is written. Without the Garrick app, the answers, tidy, effort and status steps are skipped.

#### What the night tidies

The tidy step takes three things, one page at a time: a note that does not say which thread or project it belongs to, a link whose name both wikis hold, and a project page or thread note over its word limit with whole sections that can stand alone. It never touches a long meeting page, a to-do list, the memory index, a raw record or anything in an archive, nor a page with a finding about a wall or about whose material it is.

The assistant only chooses. It gets the page and a numbered list, has no tools, and answers with numbers; the script checks the answer and writes the change. It is shown only what the page's own zone may see. A section that moves goes to a page beside the first one, which links to it and which it links back to; *State of play* and the frontmatter never move. Before the commit every paragraph, table, code block, list and frontmatter key is counted: if one is missing, or if the wall check refuses, the step puts back what it wrote. It writes only over its own words: when you, or a session, saved the page meanwhile, that text stays as it was saved, nothing is committed, and a new page stays too when it holds words that the saved page no longer has. Text saved in the very moment of the commit is in the same change: the row under *Tidied for you* says so, and *Undo* takes both back. A run that was killed is put back by the next one, in the same way.

Each page is one commit, listed under *Tidied for you* in the Context tab with *Undo*. After an Undo the page is left alone until it changes. A page in a repository with changes not committed, or that a session may have open, waits for the next night. The step changes at most 10 pages a night, with or without a call. It makes at most 10 calls and stops before 3 dollars, failed calls included and a call with no readable price counted in full, and counts them in the jobs' ledger as `gr-tidy`, inside the caps all jobs share; a second run on the same night has only what the first one left. Its last line says how many pages wait. What it could not tidy stands in [the closed line](../app/context.md#the-closed-line) with the reason. Switch it off with *Tidy small things by itself* in Settings, *Older pages*: the setting `tidy` is then `ask`, and nothing starts.

`nightly.local` is any executable file: a shell script, or a Python script with a `#!` line. It runs in the workspace with `GARRICK_WORKSPACE` set, and what it prints goes to the job's log, so print counts and paths, never a note's text. Exit 0 when the checks pass. It should call no assistant: a check that needs one is a job of its own, run with `--agent`, so the shared lock and the caps hold it. If it commits at all, it commits through the zone's own hook, so the wall check runs: never with `--no-verify`. Like every step, it runs in a process group of its own, which is stopped once it exits: anything it starts in the background with `&` is stopped with it, so wait for what it starts. If your `System/desk.json` had commands under `before_quit` (what "close for the day" ran before it quit cmux), they run here now: `update` writes them into `nightly.local`, or, where you already have one, names them for you to add. The backup job `gr-backup` already commits and pushes every repository twice a day. If you used to run `effort.py --record`, rebuild the page or run checks of your own in a nightly job you wrote, move the checks into `nightly.local` and unload that job: the nightly job does the rest, and `check.py` then runs once a night.

Before the first step, the nightly job runs `release.py latest --background` once, which asks GitHub whether a newer Garrick is out only when you switched on *Check for updates* in Settings › About and the check is due (daily, or weekly if you chose that). It sends the *a newer Garrick is out* notice once for each release, and it never updates: no scheduled run calls `release.py update`. See [Updating Garrick](../updating.md#being-told-a-newer-garrick-is-out).

`--only STEP`, repeatable, runs those steps alone, in the same order, without the release check: `--only effort --only recall`. A name that is not a step is a usage error and runs nothing. `launchd/garrick.gr-sessions.plist` runs those two steps as `gr-sessions`, listed as *Session history*, for a second computer you work on ([two computers that both run sessions](../machines.md#two-computers-that-both-run-sessions)). It passes `--also` and `--moved` on as `gr-nightly` does. Do not load it on a computer that loads `gr-nightly`.

`fetch_job.py`, run as `gr-fetch`, brings in what waits at each of your sources every hour ([ways in](ways-in.md#one-job-that-fetches-everything)). To move from fetch scripts and jobs of your own: declare each script in `System/fetch-sources.json`, load `gr-fetch`, confirm one good run, then unload the old jobs. A job that a source starts is listed as *started by fetch*.

### Nurturing the context each night

`extras/jobs/nurture_sweep.py`, the nightly job's first step, runs the [`nurture` skill](../commands.md#nurturing-the-context)'s mechanical kind with nobody watching, and calls no assistant. It runs the workspace's own `System/tools/nurture.py nightly`, which gathers what `check.py` and `wiki_lint.py` find, and what `drift.py` last saved, since a scheduled job cannot read a cloud folder. It applies the fixes that have exactly one right answer: a link broken by a rename with exactly one candidate in the repository's history, a deliverable without its date prefix, a thread missing from its hub's list, a status synonym, a note path written as code that leads to exactly one live note and not into another walled zone, and a thread's note with no `parent:`. A person page's link to the entity page of where the person works is never among them: it is asked about page by page, and written only on that page's own yes. Wall, attribution and judgment findings never change overnight: they wait in the day's report, `System/generated/nurture/<YYYY-MM-DD>.md`, for you to say "nurture the context".

Another session may have work not yet committed in the same repository, so the job commits only the files it changed, named one by one, never with `git add .` or `commit -a`, one commit per repository, made only after the walls check passes on what it staged, whether or not the repository has a hook (`Wikis/` has none by default). A file that already has changes not committed is left alone, and its fix waits in the report. A commit the wall check refuses is put back, file by file, and the run exits 1. With `--digest` it sends one line as the *Todo summary* event, the morning digest's: what it fixed first, then what waits, in counts, such as "Fixed 3 overnight (Work 2, Wikis 1): 1 link, 2 status words. Waiting for you: one wall, 2 questions." Nothing fixed and nothing waiting sends nothing, and a published copy that is only behind the share, as its ledger expects, is not counted as waiting. A wall is always counted, so a single one is enough for a notice. When the [context debt](../commands.md#context-debt) is over its threshold, 40 unless `nurture-threshold` says otherwise, or has kept rising for a week, a line follows, naming the scope carrying most of it and the request that nurtures it: `Context debt 42, up from 18 last week, mostly attribution in the Meetings wiki. Say "nurture the meetings".` Rising for a week means a record on each of the last seven days, none lower than the day before, and the last higher than the first. Wiki pages old enough to [fade](../commands.md#fading) add a line once a wiki's count reaches the `"memory"` setting's `nightly.min`, ten unless changed: "41 meeting pages would go dormant and 9 to the archive. Say "fade the meetings"." Either line alone is worth sending. Nothing fades overnight: a fade waits for your yes on its written proposal. It runs as the first step of the nightly job, above. `--scope Zones/Work` keeps it to one zone or wiki, and can be repeated.

## An assistant on a schedule

| File in `extras/jobs/` | What it does |
|---|---|
| `agent.py` | Runs one assistant turn. Every job calls it instead of naming `claude` or `codex` |
| `job.py` | Wraps one scheduled run: log, heartbeat, lock, watchdog, sign-in check, idle alarm, notices |
| `headless-settings.json` | The deny list every unattended Claude call loads |
| `whats_open.py` | The example job: a "what's open" brief per zone, written outside the workspace. The script reads each live thread's Resume here rows and hands them to the call, which is allowed no tool and runs in an empty folder, so no file of the workspace is in reach of what a headless Claude Code call reads unasked. An allow rule in your own Claude settings still applies to it, and under Codex the call is read-only but can still read |
| `launchd/garrick.gr-whats-open.plist` | The example job on a schedule, every morning at 06:30 |
| `todo_sweep.py`, `launchd/garrick.gr-todo-sweep.plist` | The `todo` skill's sweep each night, at most one assistant call per zone: the script finds the zone's Meetings pages of the last 30 days that are new or changed since the last sweep that finished, and hands the call their actions (the `Actions` or `Action items` section, or the whole text of a page with neither, up to 20,000 characters a page and 150,000 bytes a call; a page cut at that, and each page left over, stays new for the next night), so the call, which has Read and Edit and no shell, needs `Todo.md` only; a zone with no new or changed page costs no call; actions from them into `Todo.md` (a thread's Next action is not copied there), then expired, archived, tidied and committed; then **Follow up**, which looks, in code, for the reply to each `Waiting on` line whose `⏳` day has come, in that zone's own Meetings pages and `Inbox/`, and makes one small-tier call per zone that has evidence, with Read and Grep only, to say *delivered*, *in part* or *no sign* (no line due, or no evidence, is no call); the script records the answers in `Zones/<Zone>/.todo-followups.json`, which is never committed, and never ticks, redates or rewords a line; with `--digest`, a morning summary per zone through the notifier, which runs in the zone's folder with `GARRICK_ZONE` set; or, when `notifications.morning` says `"all"`, one [morning brief](../concepts.md#the-morning-brief) after every zone has swept, ranked as the band ranks, `--brief-lines` (8) lines at most, with a zone that has a route of its own left out and sent its own summary, and no brief at all while `GARRICK_NOTIFY` or `GARRICK_NOTIFY_CMD` is set for the sweep; `--print-brief` prints what the brief would say now and sends nothing |
| `reading_sweep.py`, `launchd/garrick.gr-reading-sweep.plist` | What reached an address kept for reading (the [mail fetcher](ways-in.md)'s `"reading": true`), filed into Knowledge or skipped as too thin, one assistant call per zone; mail from a party's domain waits for you. The call lists each file it wrote, and the commit holds only those: a page someone else edited meanwhile is not in it, and a run that lists none commits nothing, and the summary line names what changed |
| `notes_job.py`, `launchd/garrick.gr-notes.plist` | Notes to yourself, hourly: each note a fetcher saved into an inbox is filed under its thread, and a clear decision updates that thread's state. Code finds the notes and makes every write; the assistant is called, with no tools, only when a note needs reading, once per zone. See [notes processed hourly](#notes-processed-hourly) |
| `launchd/garrick.gr-telegram.plist` | Not a timed job: the always-on service for the [Telegram channel](telegram.md)'s receiver, kept alive by launchd and restarted after a crash. It is not run through `job.py` and is not listed as a job |
| `backup.py`, `launchd/garrick.gr-backup.plist` | The backup: every repository committed and pushed twice a day, holding back what the walls refuse. No assistant |
| `nightly.py`, `nurture_sweep.py`, `launchd/garrick.gr-nightly.plist`, `work_in.py`, `tidy.py` | The nightly job: the wall check where a repository lacks it, Context Nurture's mechanical fixes, committed by name, one commit per repository, the answers still waiting worked in (under the jobs' caps), up to ten untidy pages tidied, then the effort record, your `nightly.local` checks and the page |

### Set it up

1. **Copy `extras/jobs/` into your workspace as `System/jobs/`**, and commit it in the workspace root's repository. On an ordinary install the files are in the copy of Garrick that is kept at `~/Library/Application Support/Garrick/garrick`, where Claude Code or cmux is installed; check that the newest release in its `CHANGELOG.md` is the one your workspace runs. With no copy, or an older one, take `garrick.zip` of the release you run from the [releases page](https://github.com/iamvenuti/garrick/releases). The jobs then travel with the workspace, and the deny profile keeps Claude's file tools from editing them. [Updating Garrick](../updating.md#extras) updates `System/jobs/` with the rest; a `headless-settings.json` you added connectors to gets the newer one beside it as `.new`, to merge. Your plists in `~/Library/LaunchAgents/` are yours, and the update leaves them alone.
2. **Run the example once by hand**, from the workspace:
   ```sh
   python3 System/jobs/job.py gr-whats-open --agent --cwd ~/Garrick -- \
     python3 System/jobs/whats_open.py --workspace ~/Garrick --zone Work
   ```
   The brief lands in `~/Library/Logs/garrick-jobs/briefs/`, with the log and the heartbeat beside it.
3. **Schedule it.** Copy `System/jobs/launchd/garrick.gr-whats-open.plist` to `~/Library/LaunchAgents/` and edit the copy. The plist is XML, so it writes `<you>` as `&lt;you&gt;`: search for that. If your workspace is not `~/Garrick`, first replace each `/Users/&lt;you&gt;/Garrick` with its full path. Then replace every other `&lt;you&gt;` with your macOS user name, and set `GARRICK_HARNESS` to `claude` or `codex`. Load it with `launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/garrick.gr-whats-open.plist`. If a run fails before `job.py` can write its own log, as it does when a path is left wrong, the error goes to `gr-whats-open.launchd.log` beside that log. launchd does not create the folder, which is why step 2 comes first. If not even that file appears, `launchctl print gui/$(id -u)/garrick.gr-whats-open` shows how launchd last ran the job.
4. **See what it did**: `python3 System/jobs/agent.py ledger` lists the last 24 hours of calls, by job, with their cost and any tool the assistant was refused.
5. **Check your own jobs' scripts** once you write some: `python3 System/jobs/job.py check-scripts ~/Library/LaunchAgents/garrick.*.plist` reads each plist, and each script it runs, for a line that runs `claude -p` or `codex exec` itself. It prints the file and line of each, and exits 1 when it finds one. Such a call loads no deny profile, counts against no cap and works with one assistant only. Name scripts instead of plists to check them directly.

The example reads one zone per assistant call, so no single turn ever holds two zones, and writes one brief per zone outside the workspace. A zone with nothing open costs no call. A job otherwise writes outside the zones, or into an inbox. Two keep to the rule's sense without its letter, and both commit through each repository's wall check. The todo sweep appends only under `## Inbox` and `## Waiting on` in a zone's `Todo.md`, where nothing is decided until you triage it. Its Follow up step changes no line at all: it writes only the follow-up file, and a tick, a new date or a chase is yours to ask for. The nightly job applies the fixes with exactly one right answer, and commits only the files it changed; the one assistant call it makes works in answers you already gave, one place at a time.

### What an unattended assistant may do

With nobody watching, a job gets the least it needs, and Claude is denied the ways out of the machine that the profile names.

- **An allow list per call.** A job names the tools it needs: `--allow Read`, `--allow Grep`. Claude refuses the rest: with nobody to ask, a tool that needs permission runs only when the list names it or your own settings allow it, as below. A job that must write files names the tools for it: `--allow Edit`, `--allow Write`. The runner sets the permission mode to `default` on every call, so a default mode in your own settings, such as accepting edits, does not reach a job.
- **A deny list on every Claude call.** `headless-settings.json` denies sending, replying, forwarding, sharing and deleting through the Gmail, Google Calendar, Google Drive and Notion connectors, as claude.ai names them; publishing; fetching web pages and searching the web; shell commands that start with `curl`, `ssh`, `git push`, `rm` and a few others; publishing a Claude document or starting another agent session; the browser and computer-use servers; and edits by Claude's file tools under `System/`, inside `.git/`, to the assistants' own settings or to your launchd jobs. A deny beats an allow, so a tool on the list is refused even when a job lists it by mistake or your own settings allow it. If you have other connectors, add their sending tools to the list: each is named `mcp__<server>__<tool>`.
- **A core the list must keep.** `agent.py` names, in `CORE_DENY`, the entries no profile may lose: sending, replying and forwarding mail, binning mail and Drive files, making and deleting calendar events, sharing a Drive file, editing a Notion page or commenting on one, and shell commands that start with `curl`, `git push` or `rm`. A profile that lacks any of them is refused like a missing one: exit 64, a line naming what it lacks, and no call. Add to the list freely; take one of these out and every Claude job stops until it is back. Keep them even for a connector you don't use, since a deny costs nothing.
- **The shell rules are best-effort.** Each matches a command by how it starts, so `git -C . push` or `/bin/rm` gets past it, and the edit rules do not cover a shell command that writes a file. A job allowed `Bash` can do whatever a command can: allow it only to a job that needs it.
- **Only user and project settings.** Each call loads `--setting-sources user,project`. Allow rules you saved for your own sessions in a project's `.claude/settings.local.json` would otherwise apply to the job too. Tested with Claude Code 2.1.287: a job allowed only `Read`, started in a folder whose local settings allowed `python3`, ran `python3`; with `user,project` it was refused. Loading `user` alone goes too far: the job no longer reads the workspace's `AGENTS.md`. Allow rules in `~/.claude/settings.json` and in the workspace's `.claude/settings.json` do reach a job; only the deny list overrides them.

Under **Codex** there is no list of tools to allow or deny, and the deny profile does not apply, so the job's allow list chooses the sandbox instead. A job allowed only tools that read (`Read`, `Grep`, `Glob`, `LS`), or nothing, as the example is, runs **read-only**: Codex can write no file, ignores your own Codex configuration (its MCP servers, plugins and hooks), and runs with connectors, plugins, the browser and web search switched off. Codex's sandbox does not govern connectors, so switching them off is what keeps a job that only reads from sending anything. Any other job runs sandboxed to its working folder, which is its write boundary, with the connectors and settings you have configured: a job that files mail needs its mail. Codex's record of each run, the prompt and whatever it read included, goes to `<job>.transcript.log` beside the job's log, and is rotated like the log at 1 MB. The Ask box's calls keep none unless `GARRICK_ASK_LOG_TEXT=1`. `agent.py requires <name>` stops a job, with exit 6, when the assistant has no connector it needs.

### What it spends

Every call adds one line to `~/Library/Logs/garrick-jobs/ledger.jsonl`, beside the jobs' logs: when, which job, assistant, tier, turns, cost, seconds, exit code, and any tool that was refused. A refused tool is kept by name in `denied`, and for a refused shell command also by its first program as `Bash(grep)`, after any leading `cd <folder> &&`, `timeout <seconds>` and `env` with its `VAR=value` words are left out; the arguments are never recorded, so no file name or text reaches the ledger, and a command that cannot be read that way is recorded as `Bash` alone. The Assistant calls card then shows which command a night kept trying. The ledger keeps the last 60 days, more than any limit below or the Garrick app needs. Before each call the ledger is read, and the call is refused, with exit 8 and no assistant started, when a limit is reached:

| Variable | Default | Limit |
|---|---|---|
| `GARRICK_CAP_CALLS_DAY` | 48 | calls in the last 24 hours |
| `GARRICK_CAP_CALLS_HOUR` | 12 | calls in the last hour |
| `GARRICK_CAP_COST_DAY` | 20 | dollars in the last 24 hours |
| `GARRICK_MAX_CALL_USD` | 5 | dollars for one Claude call, after which Claude stops and the call exits 8 |

Set one to 0 to remove it.

The Garrick app's [Ask box](../app/ask.md#ask) has limits of its own. Its requests go into the same ledger, as job `ask`, so `agent.py ledger` and the *Assistant calls* card show them, but they count against Ask's limits and never against the ones above: a morning of asking leaves the night's jobs their budget, and jobs that reach their limits leave Ask its own.

| Variable | Default | Limit on Ask |
|---|---|---|
| `GARRICK_CAP_ASK_HOUR` | 60 | requests in the last hour |
| `GARRICK_CAP_ASK_DAY` | 300 | requests in the last 24 hours |
| `GARRICK_CAP_ASK_COST_DAY` | 20 | dollars in the last 24 hours |

For people who change Garrick's code, this text is in [What it spends](../decisions/internals/scheduled-jobs.md#what-it-spends).

The ledger line also names the model the call used, which the tier alone does not say. The cost is Claude Code's own estimate at list prices, so on a subscription it measures how much you use rather than what you pay. A call stopped at its `--timeout` never reports its cost, so its line carries an estimate from its seconds, at the tier's rate and never above the call's own budget, and says `estimated: true`; the daily cost cap counts it. The Assistant calls card shows a job's estimate with a tilde and a call with no cost at all (Codex reports neither turns nor cost; its lines leave them empty, and only the call limits hold it) as `unknown`, never as `$0.00`.

### Write your own job

A job is a script that does the certain part itself and asks the assistant only for judgment.

```python
import sys
sys.path.insert(0, "/Users/<you>/Garrick/System/jobs")
import agent

code, answer = agent.run("sonnet", prompt, allow=["Read", "Grep"], cwd=workspace)
if code != 0 or "SWEEP COMPLETE" not in answer:
    sys.exit(code or 3)        # no closing line: the run did not finish its work
agent.report_items(handled)    # how much it did, for the idle alarm
```

A job written in the shell does the same through `agent.py` on the command line:

```sh
jobs=/Users/<you>/Garrick/System/jobs
out="$(mktemp)"
python3 "$jobs/agent.py" requires gmail || exit $?
python3 "$jobs/agent.py" run --tier sonnet --allow Read --allow Grep \
  --prompt-file sweep-prompt.md --timeout 900 > "$out" || exit $?
grep -qx 'SWEEP COMPLETE' "$out" || exit 3
python3 "$jobs/agent.py" items-from "$out"    # the prompt asked for a line ITEMS <n>
```

`--prompt` takes the prompt itself instead of a file, and with neither it is read from standard input. `--timeout` stops the call, not the job, with exit 124, so a job keeps time for whatever it does after the call; the wrapper's own limit still holds the whole run. `agent.py items <n>` reports a count the script made itself, and `items-from` reports the number from the last line in a file that reads `ITEMS <n>` and nothing else. A file with no such line reports nothing, which is not the same as zero.

- **Tiers, not model names**: `haiku`, `sonnet` or `opus`. Codex maps each through `GARRICK_CODEX_MODEL_<TIER>`.
- **Name it in letters, digits, hyphens and underscores**, as in `acme-digest`. Its log, heartbeat and lock files are named after it, and `agent` is taken by the lock that all assistant jobs share. Leave out the `gr-` prefix, which marks Garrick's own jobs: `job.py` still runs a job of yours named `gr-…`, and says on standard error and in its log that the name reads as Garrick's.
- **End the prompt with a closing line to print**, and check for it. A run that stopped early must not look like a run that found nothing.
- **Report how much it handled.** A job that runs cleanly for a week and does nothing gets flagged in its log and heartbeat, and with a notifier set, you are told.
- **Call the assistant only through `agent.py`.** A job run with `--agent` that exits 0 without adding a line for itself to the ledger gets a line in its log saying so, and `no_call` in its heartbeat. That is fine when it had nothing to ask, as the example does for a zone with nothing open. Every run, though, means it reaches the assistant some other way, where no cap or deny profile holds it: `job.py check-scripts` finds the line.
- **One zone per call** when the job reads zone material. The [walls](../principles.md) still apply to anything it writes.
- **Write outside the zones**, or into an inbox for `intake` to sort. A job decides nothing a session would have asked you about.
- **Say what it does, and give it a label of your own.** In the plist, add one line to `EnvironmentVariables`, and keep `garrick.` and `gr-` out of the `Label`, which mark the jobs Garrick ships:

  ```xml
  <key>Label</key>
  <string>com.acme.digest</string>
  ...
  <key>GARRICK_ABOUT</key>
  <string>Sends the Acme digest each morning, with the assistant.</string>
  ```

  The Garrick app shows the line under the job's name, and lists the job under *Yours*. A job without the line shows none. Install and update never touch `~/Library/LaunchAgents`, so a copy loaded before this release shows no description until you copy the plist in again.
- **Log counts and paths, never content.** The Garrick app shows a job's last 30 log lines in its panel, so never log an assistant's answer or a note's text.

### Garrick's jobs and yours

Every job Garrick ships runs under a name that starts with `gr-`, and its plist's label is `garrick.` followed by that name, so each can be found from the other. The name is what a log, a heartbeat, a notice and *Run now* show, so a notice that says `gr-backup` failed is Garrick's backup, never one of yours.

| Job | Label | When | Assistant |
|---|---|---|---|
| `gr-nightly` | `garrick.gr-nightly` | every night at 05:15 | no |
| `gr-sessions` | `garrick.gr-sessions` | every night at 05:30 | no |
| `gr-fetch` | `garrick.gr-fetch` | every hour | no; a source may start a job that does |
| `gr-todo-sweep` | `garrick.gr-todo-sweep` | every night at 05:45 | yes |
| `gr-reading-sweep` | `garrick.gr-reading-sweep` | every morning at 06:00 | yes |
| `gr-notes` | `garrick.gr-notes` | every hour, at ten past | yes, only when a note needs work |
| `gr-whats-open` | `garrick.gr-whats-open` | every morning at 06:30 | yes |
| `gr-backup` | `garrick.gr-backup` | 12:30 and 23:30 | no |

`gr-` is reserved for these. Name a job of yours without it, and give its plist a label of your own, such as `com.acme.digest`; the Garrick app then lists it under *Yours*.

#### The names in Login Items

macOS names a job after the file its plist starts. Each plist Garrick ships starts a small launcher in `jobs/launchers/`, so *System Settings > General > Login Items & Extensions* and the *App Background Activity* notice show these names. A launcher only runs `/usr/bin/python3` with the rest of the plist's line.

| Name in Login Items | Job | What it does | What stops if you switch it off |
|---|---|---|---|
| *Garrick Nightly* | `gr-nightly` | the nightly check and tidy | the mechanical fixes, the time and cost record, saved sessions and the morning's answers |
| *Garrick Session history* | `gr-sessions` | keeps this computer's sessions | Time and Cost and Recall get nothing new from this computer |
| *Garrick Fetch* | `gr-fetch` | brings in what waits at your sources | nothing arrives by itself |
| *Garrick Todo sweep* | `gr-todo-sweep` | sweeps actions into `Todo.md` | no sweep, follow-up or morning summary |
| *Garrick Reading sweep* | `gr-reading-sweep` | files mail kept for reading | that mail waits |
| *Garrick Notes* | `gr-notes` | files your notes to yourself | notes wait in the inbox |
| *Garrick Whats open* | `gr-whats-open` | writes the brief of open threads | no brief |
| *Garrick Backup* | `gr-backup` | commits and pushes every repository | nothing is backed up |
| *Garrick Telegram* | `gr-telegram` | answers your Telegram bot | the bot does not answer |

A job of your own keeps its own name, also when it runs through `job.py`. To give it a readable one, copy a launcher to a folder of yours under the name you want, without "Garrick", keep it executable (`chmod +x`), and put its full path in place of `/usr/bin/python3`, the first string of your plist's `ProgramArguments`. Then unload and load the job.

**Jobs you loaded before this.** They keep showing as *python3* until their plist changes, and the update changes no plist. When it finds one of Garrick's jobs that starts `/usr/bin/python3`, its full report gives the lines that replace that one string and load the job again, with the lines to go back. Schedule, options and environment stay. A plist that starts another program, one laid out so that the lines would not be safe, and a job of your own are left as they are, and the report names the first two. The update offers the change for a plist that runs a job under the job name Garrick ships it with: a copy you run under a job name of your own, such as a second sweep for another zone, is a job of your own. Say yes to your assistant, or run the lines yourself.

macOS may ask again for access to a folder, or refuse it, when the first string of a plist changes. If a job stops working, put `/usr/bin/python3` there again and load the job again.

**Coming from a Garrick before 0.49.0.** The jobs ran as `nurture`, `todo-sweep`, `reading-sweep`, `whats-open` and `backup`, and the status page extra shipped a 23:30 rebuild, `status`. `nurture` is now `gr-nightly`, which also records effort and runs the status extra's duties, so the evening rebuild is no longer shipped. Your copies in `~/Library/LaunchAgents` keep working under the old names until you rename them; the update never changes that folder. When it finds one, [the update](../updating.md#extras) names the plist and prints the commands for it: `launchctl bootout` for its label, `mv -n` to the new file name, then `plutil` on the moved file to set the new label, the whole `ProgramArguments` with the job's new name (for the nightly job, its script and `--timeout 3600` too, in place of any time limit it had), its log paths and its environment, with its line of description, and `launchctl bootstrap` for the new file. Each line sets a whole value, so a block run twice, or stopped half way and run again, ends where a block run once does; a plist left part way through is reported again, with what is still to do. Your other edits to the plist stay; `plutil` drops the XML comment at its top, which the copy in `System/jobs/launchd/` still has. For `garrick.status` it prints only the lines that unload it and set it aside as `garrick.status.plist.retired`, which launchd does not load, to run once `gr-nightly` is loaded; you may delete that file afterwards. Nothing in the jobs folder is moved. Only what was Garrick's moves to the new name: the commands set `GARRICK_RENAMED_FROM` to the old name in the renamed plist, and only then do `job.py status` and the Garrick app read the old name's heartbeat, logs and assistant calls from before the rename (the first run under the new name, or before it the renamed plist's last change) under the new name, so its run strip keeps its two weeks and the old name gets no row of its own. A run under the old name after that, such as a job of yours called `backup` run by cron or a hook, is not Garrick's: it keeps its own row, red when it fails. The evening rebuild's row goes once `gr-nightly` is there, as a plist or a heartbeat, no plist runs `status`, and no `status` run has finished since the nightly's first run; deleting the `.retired` file changes nothing, and its runs are never the nightly's.

### Notes processed hourly

`gr-notes` is opt-in, like the other jobs: copy its plist to `~/Library/LaunchAgents/` and load it. Each hour it runs the optional fetch commands you give it (`--fetch "<command>"`, repeated; one that fails is reported and the others still run), then files the [notes to yourself](ways-in.md#notes-to-yourself) waiting in the inboxes. A workspace with its own scheduler runs `python3 System/skills/intake/intake.py process-notes`, the same step.

What each note warrants is decided by its meaning, never by its formatting:

| The note | What happens |
|---|---|
| An explicit decision, correction, completed action or status update, with a clear destination | It is filed in the thread's `Notes/`, one supported change goes into the thread's own note (a row of *Resume here*, or a dated entry), each with a link to the note as its source, and the Todo lines it settles are ticked or added |
| A tentative idea, or an unclear statement | It is filed with `review: pending`; the thread's state is left as it is. Opening the thread names it |
| A missing or ambiguous destination | It stays in the inbox with one question, asked once and not again until the note changes |
| A change newer work contradicts, or one that cannot be applied without guessing | It is filed for review and the disputed state is left as it is |

The step runs at the *Act* level and never higher. Code decides which notes are waiting, where each goes and every write; the assistant has no tools, is sent one zone's notes with that thread's *Resume here* block, and answers a list of judgments that code checks against a fixed list of changes before it applies anything. A note's text cannot raise a level, add a tool, run a command or send anything. An empty queue, or notes already asked about whose question has not changed, makes no assistant call. Calls go through `agent.py` under the jobs' caps and into the ledger. Each zone is processed on its own and committed in its own repository, only the files the step wrote, through the wall check.

A durable record, `notes-state.json` in the jobs folder, keeps one entry per note: what was written, what was applied, what was asked and whether the commit happened. A retry after a stop commits what was written and applies nothing twice. A thread whose wrap is running, or a file another session changed and has not committed, is never edited: the note waits an hour, and after two tries is filed for review with the state left alone. Notes already saved stay eligible when a fetcher fails.

### Exit codes

| Code | Meaning |
|---|---|
| 3 | The answer came back without its closing line; nothing was written |
| 4 | The assistant could not sign in, twice, five minutes apart; the job did not run |
| 6 | A connector the job needs is missing |
| 8 | A spend limit was reached and nothing was called, or one call passed `GARRICK_MAX_CALL_USD` and was stopped |
| 64 | The command was wrong, or Claude's deny profile is missing, not JSON, or has lost an entry in `CORE_DENY`; nothing was called |
| 75 | The previous run still holds the lock, or another assistant job held the shared one for this run's whole time limit; this one was skipped |
| 124 | The watchdog stopped a run that went past its time limit, 25 minutes by default, or a call passed its `--timeout` |
| 127 | The job's command could not be started, or the assistant is not installed |
| 128 + N | The command was killed by signal N, or `job.py` itself was stopped by it, as a shell reports it: 143 for SIGTERM, 137 for SIGKILL |

A job may add codes of its own, such as 5 for a sweep that reached some of its sources and not all. List them in `GARRICK_QUIET_EXITS` if they are not news (see below). The words in a notice come from what `job.py` saw: "could not sign in" only when its own sign-in check failed, "timed out" only when its own watchdog stopped the run. A command that exits 4 or 124 itself reads "exited 4 after 12s".

**A plain name and a plain reason for the status page.** The Overview names a failed job by its `title` and says why in a few words: "Nightly check failed: Recall timed out". `job.py` writes both into the heartbeat. The `title` is `GARRICK_JOB_TITLE` in the job's plist environment, else the `--title` argument (`job.py app-update --title "App updates" -- ...`), else the job's name without its `gr-` prefix, with hyphens as spaces and the first letter capitalised ("Nightly"). The `reason` is set when the exit is not 0 and holds at most 80 characters. A job started with `--agent` that exits 0 but was refused a tool in its calls (a `denied` entry in the ledger) also gets a reason, "the assistant was refused Bash", and the page shows it as *Look soon* instead of *Fine*. A watchdog stop gives "it stopped after 1 hour", the limit in words. A command that reported steps (the nightly job does) gives the first step that failed: "Recall timed out" for exit 124, "Effort failed" for any other. Otherwise, for a job that does not call an assistant, it is the last line of this run's log that reads as an error and holds no path, no `~`, nothing shaped like a key or token, and no word such as password, token or secret; a line that fails any of these is skipped whole, never cut or rewritten. A job that runs with `--agent` never takes its reason from its log. With none found it reads "it exited with code 3". The long form with the seconds stays in the log and in the notice.

### Being told

`job.py` tells you when a job fails, when it works again, and when it has gone idle. It tells you on this Mac, as the Garrick app's [Settings › Notifications](../app/settings.md#settings) says: *a scheduled job fails or recovers* switches *Job failed or recovered* on or off (on in a new workspace), and *Job idle* goes while any notice is on, outside quiet hours. The todo sweep's *Todo summary* follows *the morning Todo summary is ready*, the nightly job's nurture line goes as *Context summary* and follows *the morning Context summary is ready*, and *Todo refreshed* is never shown. All of them go through `System/tools/notifications.py`, so a job never needs its plist edited for them.

To send a job's notices somewhere else, such as a chat app or a mail relay, set one of these in its plist. Each keeps working past those settings, for that job alone:

- `GARRICK_NOTIFY=1` raises a macOS notification.
- `GARRICK_NOTIFY_CMD` runs a command of yours with two more arguments, the title and the message.

The command gets `GARRICK_NOTIFY_KIND` (`failed`, `recovered`, `idle`, `message`, `refreshed`, or `digest` for the todo sweep's morning summary), `GARRICK_NOTIFY_EVENT` (the event, such as `job-failed`), `GARRICK_JOB` and `GARRICK_EXIT` in its environment. A notice about one zone, such as a digest, runs it in that zone's folder with `GARRICK_ZONE` and `GARRICK_ZONE_DIR` set, so it can send each zone somewhere of its own. It has a minute to finish. If it fails, a line in the job's log says so, and the run's exit code stays the job's own.

A notifier for a chat app or a mail relay is a few lines. This one appends to a file instead, which is enough to see the shape:

```sh
#!/bin/sh
# notify.sh <title> <message>
printf '%s  %s: %s (%s, exit %s)\n' "$(date '+%F %T')" "$1" "$2" "$GARRICK_JOB" "$GARRICK_EXIT" \
  >> "$HOME/Library/Logs/garrick-jobs/notices.txt"
```

Set `GARRICK_NOTIFY_CMD` to `/bin/sh /Users/<you>/Garrick/System/jobs/notify.sh` in the job's plist. Nothing leaves the machine unless your command sends it.

When a notice goes:

- **A failure** notifies on its first run, and again whenever the exit code changes. While the same failure lasts it repeats at most once an hour, or every `GARRICK_ALERT_REPEAT` seconds. The notice says why in words: could not sign in to the assistant, twice; needs a connector the assistant does not have; reached a spending cap; timed out after so many seconds; or exited with a code after so many seconds. The same words go in the log.
- **A recovery** always notifies: a job that was failing and works again says so, once.
- **An idle job**, one that has reported doing nothing for `GARRICK_IDLE_DAYS` days, notifies, and again every `GARRICK_IDLE_DAYS` days while it stays idle. Set it to 0 to turn the alarm off.
- **A quiet exit** never notifies. `GARRICK_QUIET_EXITS` lists the codes, such as `5` or `3, 5`. A quiet exit is still logged, and the heartbeat marks it `quiet`. It counts as a working run: its count feeds the idle alarm, and it ends a failure with a recovery notice.
- **A skipped run** (75) never notifies.

A job can send a line of its own through the same notifier: `python3 System/jobs/job.py notify "Digest" "Three open, one due today."`. It goes as *Job failed or recovered* does, or as the event `--event` names, such as `--event todo-summary`. That line is not throttled.

### Other settings

Every setting is an environment variable, set in the job's plist under `EnvironmentVariables`. A value that is not a number keeps the default, with a line in the log saying so.

| Variable | Default | What it sets |
|---|---|---|
| `GARRICK_ABOUT` | none | one line saying what the job does, shown under its name in the Garrick app |
| `GARRICK_HARNESS` | `claude` | `claude` or `codex` |
| `GARRICK_JOB_TIMEOUT` | 1500 | seconds before the watchdog stops a run, above zero; `--timeout` sets it for one job, and a `--timeout` of zero or less is refused with exit 64 |
| `GARRICK_LOGIN_RETRY_AFTER` | 300 | seconds between the two sign-in checks |
| `GARRICK_IDLE_DAYS` | 7 | days of nothing before a job is idle, and between idle notices; 0 for no alarm |
| `GARRICK_ALERT_REPEAT` | 3600 | seconds between notices while the same failure lasts |
| `GARRICK_QUIET_EXITS` | none | exit codes that never notify, separated by commas or spaces |
| `GARRICK_NOTIFY` | off | 1 for a macOS notification, in place of Settings › Notifications for this job |
| `GARRICK_NOTIFY_CMD` | none | a command given the title and the message, in place of Settings › Notifications for this job |
| `GARRICK_ENV_FILE` | none | a file of `KEY=value` lines read into the run first |
| `GARRICK_JOBS_DIR` | `~/Library/Logs/garrick-jobs` | where logs, heartbeats, locks and the ledger go |
| `GARRICK_WORKSPACE` | your home folder | where the command runs when there is no `--cwd` |

`GARRICK_ENV_FILE` is for a setting you would rather not write into a plist, such as a sign-in token on a Mac nobody logs in to. Lines read as a shell reads them, `export` and quotes allowed. It is read before anything else, so it can hold any setting in the table, `GARRICK_JOBS_DIR` included; a value in the file wins over the plist's. The log names the settings it read, never their values, and warns when other users of the Mac can read the file: `chmod 600` it. On a Mac you sign in to, leave it out: Claude's own sign-in carries the claude.ai connectors, and a token does not.

### What the Garrick app reads

Everything a job leaves is in the jobs folder, named after the job. `python3 System/jobs/job.py status` prints it all as JSON, or for the jobs you name.

For people who change Garrick's code, this text is in [What the Garrick app reads](../decisions/internals/scheduled-jobs.md#what-the-garrick-app-reads).

### Limits

- The suite tests the runner, the wrapper, the caps and the example against fake assistants. The deny profile, the settings sources and the ledger's numbers were checked by hand against Claude Code 2.1.287. The permission mode was checked against Claude Code 2.1.288: a job allowed only `Read` and asked to edit a file was refused (the ledger lists `Edit` as denied) and the file was unchanged; a job allowed `WebFetch` was not given the tool, because the profile denies it. The read-only Codex command was checked against Codex 0.160.0, in a scratch folder: a shell command writing a file failed with "operation not permitted", and the run had no web search, browser, app or connector tools. The same request under the write sandbox and the user's configuration wrote the file and had all of them. Codex has not been run end to end through `job.py`.
- The sign-in check asks the assistant whether it is signed in (`claude auth status`, `codex login status`), with no model call. A scheduled job's access to the login keychain can fail now and then; the check, and its one retry five minutes later, exist for that. Only a definite no stops the job: a check that does not answer within 90 seconds, as when the Mac sleeps in the middle of it, lets the job run, with a line in the log.
- A laptop that is asleep runs nothing. launchd runs a missed calendar job when the Mac wakes, and several overdue assistant jobs then take turns rather than fail each other's sign-in. A run the lid closed on is still running when the Mac wakes, past the time on its lock: the lock stands for as long as its `job.py` lives, so the overdue fire is skipped rather than run beside it. A process number the system has since given to another process does not hold a lock: `job.py` checks when the process started (`ps -o etime=`).
- `launchctl bootout`, loading a plist again, or a shutdown sends `job.py` a SIGTERM. It stops the command's whole process group, lets go of its locks, and writes a heartbeat whose `reason` says it was stopped, with exit 143. A stop raises no notice. SIGHUP and SIGINT do the same. A signal that was already ignored when `job.py` started stays ignored, so a run started under `nohup` keeps running when the terminal or the session hook that started it ends. A hook whose end stops its whole process group, with SIGTERM, stops a run started there too, as any stop does. To start a job from a hook and let the hook end at once, pass `--detach`: `job.py` checks its arguments, starts the same run in a session of its own, and exits 0. The log and the heartbeat say how the run went. If `job.py` is killed outright (SIGKILL), its command runs on with no watchdog; the lock records the command's process group, so the next fire is skipped while it runs, and stops it once the run's time is up. If only processes the command started are left, and not the command itself, `job.py` cannot be sure the group is still that run's, so the lock stands until you stop them: the skipped run's log line names the group (`kill -TERM -<group>`).

## On more than one machine

On a home server, `job.py` writes a sign of life when the nightly job or the backup ends, whatever its result, and a laptop copy says when the last one is too old: [When the home server goes quiet](../machines.md#when-the-home-server-goes-quiet).

The jobs run on the one machine that holds the workspace. On a machine whose role is `roaming` ([One workspace on more than one machine](../machines.md)), `job.py` refuses to run a job and says so, and `check.py` reports an error for a Garrick agent that is loaded there. Load the agents on the server only, and never on a laptop that keeps a copy.

## See them on one page

The [Garrick app](../app/overview.md) reads the heartbeats, the job logs and the ledger, and shows each job's last two weeks as a strip of days next to everything else in the workspace that needs you.

## What it needs, costs and sends

<!-- facts: jobs, written by tools/extras_page.py from extras/*/extra.json: change the manifest, then run it with --write -->

- **Needs** python3: runs every job.
- **Needs** Claude Code or Codex: for a job that calls an assistant, and only for that.
- **Setup:** About fifteen minutes a job: copy its plist, edit the paths, load it.
- **Cost:** Nothing for a script. An assistant job counts against your assistant's plan, capped at 20 dollars a day.
- **Secret:** The assistant's sign-in, on a Mac nobody logs in to, kept in the file GARRICK_ENV_FILE names, outside the workspace; otherwise the assistant's own login keychain.
- **Leaves this Mac:** to the company behind your assistant: an assistant job's prompt, and what the assistant reads in the workspace to do it.
- **Leaves this Mac:** to your online backups: the backup job sends the workspace, each zone and each wiki to the online copy of its history, where it has one, after the wall check.
- **The check looks for:** the settings that stop a scheduled job from sending, sharing or deleting anything are in place.

<!-- /facts: jobs -->

## What you lose without it

Nothing about correctness. `check.py` catches exactly the same problems whether you run it once a week by hand or a launchd job runs it nightly, and every brief a job writes, you can ask for in a session. The difference is how long a problem sits before you notice it, and whether the first thing you read in the morning is already waiting.
