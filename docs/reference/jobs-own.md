# Your own jobs

A job is a script that does the certain part itself and asks the assistant only for judgment. `job.py` runs it with a log, a lock, a time limit and notices. `agent.py` makes the assistant's call.

## How do I write one?

```python
import sys
sys.path.insert(0, "/Users/<you>/Garrick/System/jobs")
import agent

code, answer = agent.run("sonnet", prompt, allow=["Read", "Grep"], cwd=workspace)
if code != 0 or "SWEEP COMPLETE" not in answer:
    sys.exit(code or 3)        # no closing line: the run did not finish its work
agent.report_items(handled)    # how much it did, for the idle alarm
```

In the shell:

```sh
jobs=/Users/<you>/Garrick/System/jobs
out="$(mktemp)"
python3 "$jobs/agent.py" requires gmail || exit $?
python3 "$jobs/agent.py" run --tier sonnet --allow Read --allow Grep \
  --prompt-file sweep-prompt.md --timeout 900 > "$out" || exit $?
grep -qx 'SWEEP COMPLETE' "$out" || exit 3
python3 "$jobs/agent.py" items-from "$out"    # the prompt asked for a line ITEMS <n>
```

- **Choose a size, not a model**: `haiku`, `sonnet` or `opus`. For Codex, `GARRICK_CODEX_MODEL_<TIER>` says which model each one is.
- **Call the assistant only through `agent.py`.** Another way has no limits and no deny list. `job.py check-scripts <plist>` finds such a line.
- **Ask for a closing line, and check for it.** A run that stopped early must not look like one that found nothing.
- **One zone for each call.** The [walls](../principles.md) apply to what it writes.
- **Write outside the zones**, or into an inbox for `intake`. A job decides nothing that a session would have asked you.
- **Log counts and paths, never content.** The app shows the last 30 lines.
- **Report how much it handled**, so that you are told when a job does nothing for a week.

A plain script needs no assistant: put it after `job.py <name> --` in the plist. `launchctl` needs full paths.

## What do I call it?

Letters, digits, hyphens and underscores, as in `acme-digest`. Not `gr-`, which marks Garrick's jobs, and not `agent`. Give the plist a label of its own, and a line that the app shows under the job's name:

```xml
<key>Label</key>
<string>com.acme.digest</string>
...
<key>GARRICK_ABOUT</key>
<string>Sends the Acme digest each morning, with the assistant.</string>
```

For a readable name in Login Items, copy a file of `System/jobs/launchers/` to a folder of yours under the name you want, without "Garrick". Keep it executable, put its full path first in `ProgramArguments`, and load the job again.

## Exit codes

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

A job may add its own. A job that the app calls *Nightly check failed: Recall timed out* takes the name from `GARRICK_JOB_TITLE`, or from its own name, and the reason from its log's last error line, but only when that line holds no path and nothing like a password. An assistant's job never takes its reason from the log.

## How do alerts work?

| Event | Told |
|---|---|
| A failure | At once, again when the code changes, and at most once an hour while it lasts |
| It works again | Once |
| Nothing done for a week | Once a week |
| A code listed in `GARRICK_QUIET_EXITS`, or a skipped run | Never |

They show on this Mac, as [Settings, *Notifications*](../app/settings.md#settings) says. To send them elsewhere, set `GARRICK_NOTIFY_CMD` in the job's plist to a command. It gets the title and the message, and `GARRICK_JOB`, `GARRICK_EXIT` and `GARRICK_NOTIFY_KIND` in its environment. A notice about one zone also gets `GARRICK_ZONE`, and runs in that zone's folder. **Nothing leaves the Mac unless your command sends it.**

```sh
#!/bin/sh
# notify.sh <title> <message>
printf '%s  %s: %s (%s, exit %s)\n' "$(date '+%F %T')" "$1" "$2" "$GARRICK_JOB" "$GARRICK_EXIT" \
  >> "$HOME/Library/Logs/garrick-jobs/notices.txt"
```

A job sends a line of its own with `python3 System/jobs/job.py notify "Digest" "Three open, one due today."`.

## Which settings are there?

Each is an environment variable in the job's plist, under `EnvironmentVariables`. The limits on calls and cost are on [the page before](jobs-assistant.md#what-does-it-spend).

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

`GARRICK_ENV_FILE` is for what should not stand in a plist, such as a sign-in token. Its values win over the plist's. Run `chmod 600` on it: the log warns when other users can read it, and names the settings it read, never their values.

## Why did it not run, or run twice?

- **The Mac slept.** launchd runs a missed job when it wakes. Assistant jobs then take turns.
- **The one before still ran.** This run is skipped, exit 75.
- **`job.py` itself was killed.** Its command may run on. The next run is skipped, then stops it once its time is up. If only parts of it are left, the log gives the line that stops them: `kill -TERM -<group>`.
- **You unloaded it, or shut down.** It stops everything it started, with exit 143 and no notice.
- **Started from a hook**, it dies with the hook. Pass `--detach`.
