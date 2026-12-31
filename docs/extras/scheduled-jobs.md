# Extra: scheduled jobs

Garrick runs nothing on its own until you load a job. A job does by night what you can ask for by day, so that a problem waits hours and not weeks.

## Which jobs are there?

| Job | When | What it does | Calls your assistant |
|---|---|---|---|
| `gr-nightly` | 05:15 | [Eight steps](../reference/jobs-nightly.md): the check, [the safe fixes](../reference/jobs-nightly.md#nurturing-the-context-each-night), your answers worked in, small tidy-ups | Only when an answer or an untidy page waits |
| `gr-todo-sweep` | 05:45 | Actions from calls into `Todo.md`, follow-ups, the morning summary | Yes |
| `gr-reading-sweep` | 06:00 | Files mail kept for reading into Knowledge. Mail from a party waits for you | Yes |
| `gr-whats-open` | 06:30 | A brief of open threads for each zone, kept outside the workspace. The example job | Yes, with no tool |
| `gr-notes` | Every hour | [Files your notes to yourself](#notes-processed-hourly) | When a note needs reading |
| `gr-fetch` | Every hour | [Brings in what waits at your sources](ways-in.md#one-job-that-fetches-everything) | No; a source may start a job that does |
| `gr-backup` | 12:30, 23:30 | [Commits and pushes every repository](#backing-up-every-repository) | No |
| `gr-sessions` | 05:30 | Keeps this computer's sessions. Only for [a second computer](../machines.md#two-computers-that-both-run-sessions), never beside `gr-nightly` | No |

[Telegram](telegram.md) has a service of its own, `garrick.gr-telegram`, always on. The label of a job is `garrick.` and its name. `gr-` marks Garrick's jobs, so give [your own](../reference/jobs-own.md) another name.

## How do I set one up?

Say "set up scheduled jobs" to your assistant. By hand:

1. **Copy `extras/jobs/`** of the release you run into your workspace as `System/jobs/`, and commit it. The copy is in `~/Library/Application Support/Garrick/garrick`, or in `garrick.zip` on the [releases page](https://github.com/iamvenuti/garrick/releases).
2. **Run the example once**, from the workspace. The brief lands in `~/Library/Logs/garrick-jobs/briefs/`.
   ```sh
   python3 System/jobs/job.py gr-whats-open --agent --cwd ~/Garrick -- \
     python3 System/jobs/whats_open.py --workspace ~/Garrick --zone Work
   ```
3. **Copy its plist** from `System/jobs/launchd/` to `~/Library/LaunchAgents/`. In the copy, replace `/Users/&lt;you&gt;/Garrick` with your workspace's full path and each other `&lt;you&gt;` with your macOS user name. Set `GARRICK_HARNESS` to `claude` or `codex`. launchd does not expand `~`.
4. **Load it**: `launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/garrick.gr-whats-open.plist`. To stop a job, use `bootout` in place of `bootstrap`.
5. **See what it did** on the *Status* tab, or with `python3 System/jobs/job.py status` and `agent.py ledger`.

A job that leaves no log at all was not started: read `<job>.launchd.log` in the jobs folder, or `launchctl print gui/$(id -u)/garrick.<job>`. The workspace cannot be in Documents, Desktop, Downloads or Library, because macOS keeps jobs from reading there.

An update brings `System/jobs/` up to date and never touches `~/Library/LaunchAgents`.

## How am I told that a job failed?

[Settings, *Notifications*](../app/settings.md#settings) says which notices show on this Mac. A failure is told at once, and at most once an hour while it lasts; a recovery once. A job that has done nothing for a week is told as idle. To send a notice elsewhere, see [Alerts](../reference/jobs-own.md#how-do-alerts-work).

## Backing up every repository

`gr-backup` commits and pushes the workspace, each zone and each wiki. It calls no assistant.

- **Until you add a private remote, the backup is on this Mac only**, and the job does not say so. Make a private repository on GitHub or another host, and say "set up a backup".
- A file that the wall check refuses stays on disk, not committed, and one notice names it. The rest of the zone is still backed up.
- It never pushes with force, and never merges. When the online copy is ahead, the run fails, so that you pull by hand.
- Offline, it commits and pushes at the next run. More than three days offline counts as a failure.
- Exit 5 means files held back, 6 offline, 1 a commit or push that failed.

## Notes processed hourly

`gr-notes` files the [notes to yourself](ways-in.md#notes-to-yourself) that wait in the inboxes, by what each one means:

| The note | What happens |
|---|---|
| A clear decision, correction, finished action or status, with a clear place | Filed in the thread's `Notes/`. One change goes into the thread's own note, with a link to the source, and its to-do lines are ticked or added |
| An idea, or something unclear | Filed for review. The thread's state stays as it is |
| No clear place | It stays in the inbox, with one question, asked once |
| It contradicts newer work | Filed for review. The state stays as it is |

The assistant has no tools here and sees one zone's notes. Code makes every write, through the zone's wall check, and a note's text cannot make it run or send anything. A thread that is being wrapped, or changed by another session, is never edited: the note waits an hour, and after two tries goes to review.

## The names in Login Items

macOS shows each of Garrick's jobs under a name of its own in *System Settings*, *General*, *Login Items & Extensions*:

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

**Jobs that show as *python3*** were loaded before Garrick had these names. An update gives the lines that change them, and the lines to go back. It offers them for a plist that runs a job under the job name Garrick ships it with. A plist that starts another program, one laid out so that the lines would not be safe, and a job of your own are left as they are: the report names the first two. If a job stops working after the change, put `/usr/bin/python3` back as the first string of its `ProgramArguments` and load it again. A job with a name from before 0.49.0, such as `nurture` or `backup`, keeps working, and the report has the lines that rename it.

## On more than one machine

Load the jobs on the one machine that holds the workspace. On a laptop copy, `job.py` refuses to run and the check reports a job that is loaded there. See [One workspace on more than one machine](../machines.md) and [When the home server goes quiet](../machines.md#when-the-home-server-goes-quiet). A Mac that sleeps runs nothing; a job it missed runs when it wakes.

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

Nothing about correctness. The check finds the same problems when you run it, and you can ask for every brief in a session. The difference is how long a problem waits.

## Where is the rest?

<a id="a-script-on-a-schedule"></a>

<a id="set-it-up"></a>

<a id="garricks-jobs-and-yours"></a>

<a id="see-them-on-one-page"></a>

The tables above.

<a id="the-nightly-job"></a>

<a id="what-the-night-tidies"></a>

<a id="nurturing-the-context-each-night"></a>

[The nightly job](../reference/jobs-nightly.md)

<a id="an-assistant-on-a-schedule"></a>

<a id="what-an-unattended-assistant-may-do"></a>

<a id="what-it-spends"></a>

[A job with an assistant](../reference/jobs-assistant.md)

<a id="write-your-own-job"></a>

<a id="exit-codes"></a>

<a id="being-told"></a>

<a id="other-settings"></a>

<a id="what-the-garrick-app-reads"></a>

<a id="limits"></a>

[Your own jobs](../reference/jobs-own.md)
