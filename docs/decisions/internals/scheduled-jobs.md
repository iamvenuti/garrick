# Scheduled jobs: design and code notes

## What it spends

From a script, `agent.caps("jobs")` and `agent.caps("ask")` read each set, and `agent.cap_reached(entries, now, limits, budget)` says which limit stops the next call and when it clears. A call counts against the budget of its job (`agent.budget_of(job)`): `ask` for the Ask box, `jobs` for any other. So `ask`, like `agent`, is not a name a scheduled job can take: `job.py` refuses it.

## What the Garrick App reads

| File | What it holds |
|---|---|
| `<job>.heartbeat.json` | The last run: `job`, `started`, `finished`, `finished_ts`, `exit`, `seconds`, `ok` (exit 0 or quiet), `quiet`, `reason` (the words for a failure, or empty), `items`, `idle_days`, `idle`, `agent` (whether it ran with `--agent`), `no_call` (an `--agent` run that exited 0 and added no line to the ledger), `failing_since`, `renamed_from` and `renamed_at` for a job of Garrick's whose plist sets `GARRICK_RENAMED_FROM` (the old name, and the first run under the new one), and `steps` for a job made of several, as the nightly job is: each step's `step`, `exit`, `seconds` and last lines (`tail`), or `skipped` and why. A script reports its steps with `agent.report_steps()`, which writes them to `GARRICK_STEPS_FILE` |
| `<job>.lock/` | Present while a run holds it. Its `until` file reads `<until> <pid> <started>`, then `<group> <group started>` once the command runs, in seconds since 1970. The lock is held while `job.py` lives, past its `until` too. Once `job.py` has gone, it is held while the command's process group still runs, until its `until`; the next fire then stops the group and takes the lock. A lock whose `job.py` and command have both gone is held by nobody |
| `<job>.alert.json` | Present while the job is failing: `exit`, `since` (the first failed run) and `alerted` (the last notice) |
| `<job>.idle-alert` | When the last idle notice went |
| `<job>.log` | One line a run, `===== <finished>  <job>  exit <code>  (<seconds>s) =====`, with `  quiet` before the closing `=====` when the exit was quiet, or `skipped` in place of the exit |
| `agent.lock/` | The lock all assistant jobs share, written the same way |

`job.py status` gives each job `running`, `lock` (its `pid`, `started` and `until`), `heartbeat`, `failing` (`exit`, `since`, `notified`), `idle_notified` and `log`, and the shared lock as `assistant_lock`. A job of Garrick's renamed in 0.49.0 is listed under its new name once a run under it has recorded the rename (its plist sets `GARRICK_RENAMED_FROM`, and the heartbeat keeps `renamed_from` and `renamed_at`, its first run under the new name), with `renamed_from`, the old name, and the newer of the two heartbeats. An old heartbeat from after that first run is not Garrick's, and stays listed under the old name.
