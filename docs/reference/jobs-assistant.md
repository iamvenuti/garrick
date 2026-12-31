# A job with an assistant: what it may do, and what it spends

A job that calls your assistant has nobody to answer its questions. So it gets the tools it needs and no others, and the ways out of the Mac are closed as far as they can be.

## What may it do?

| | Claude Code | Codex |
|---|---|---|
| Tools | Only those the job lists, and those your own settings allow | Chosen by the sandbox |
| Sending, sharing, deleting, publishing, the web, the browser | Refused by a deny list, `System/jobs/headless-settings.json`. A deny beats an allow | No deny list. A job that only reads runs **read-only**, with connectors, plugins, the browser and web search off |
| Files | Never `System/`, `.git/`, the assistants' settings or your jobs, with Claude's own file tools | A job that writes is held to its working folder, **with the connectors that you have set up** |
| Your own settings | Allow rules in `~/.claude/settings.json` and the workspace's `.claude/settings.json` do reach a job. A project's `settings.local.json` does not | Ignored by a job that only reads |

If you have a connector that the list does not name, add its sending tools: `mcp__<server>__<tool>`. The list names the Gmail, Google Calendar, Google Drive and Notion ones. Keep them for a connector you do not use too: a deny costs nothing. A core of it cannot go: with an entry missing, every Claude job stops with exit 64 until it is back.

## What can still get out?

- **Shell rules are best effort.** Each looks at how a command starts, so `git -C . push` or `/bin/rm` gets past it, and a shell command that writes a file is not held by the rules on edits. Give a job no shell when it does not need one.
- **What the job reads goes to the company behind your assistant**, as in a session.
- **Codex with a job that writes** can use your connectors, so it can send. Give such a job to Claude, or remove the connector.

Garrick's own jobs commit through each repository's wall check. The todo sweep adds lines only under *Inbox* and *Waiting on*, where nothing is decided until you look; its follow-up changes no line.

## What does it spend?

Before each call Garrick counts the calls and their cost. At a limit the call is refused, with exit 8, and no assistant starts.

| Variable | Default | Limit |
|---|---|---|
| `GARRICK_CAP_CALLS_DAY` | 48 | calls in the last 24 hours |
| `GARRICK_CAP_CALLS_HOUR` | 12 | calls in the last hour |
| `GARRICK_CAP_COST_DAY` | 20 | dollars in the last 24 hours |
| `GARRICK_MAX_CALL_USD` | 5 | dollars for one Claude call, after which Claude stops and the call exits 8 |

[Ask](../app/ask.md) has limits of its own, so a morning of questions leaves the night its budget:

| Variable | Default | Limit on Ask |
|---|---|---|
| `GARRICK_CAP_ASK_HOUR` | 60 | requests in the last hour |
| `GARRICK_CAP_ASK_DAY` | 300 | requests in the last 24 hours |
| `GARRICK_CAP_ASK_COST_DAY` | 20 | dollars in the last 24 hours |

Set one to 0 to remove it.

- **The cost is an estimate** at list prices. On a subscription it says how much you use, not what you pay.
- **Codex reports no cost**, so only the limits on calls hold it. The app shows *unknown*.
- **A call that was stopped** counts with an estimate from its time.

`python3 System/jobs/agent.py ledger` prints the last 24 hours: job, assistant, cost and any tool it was refused. The record, `ledger.jsonl`, stays in the jobs folder for 60 days and holds no prompt and no file name. Under Codex the prompt and what it read are kept too, in `<job>.transcript.log` beside the log.

## How does it sign in?

It uses your own sign-in. Before the job starts, Garrick asks the assistant whether it is signed in, and again five minutes later after a no; then the job stops with exit 4. Open the assistant once and sign in.

On a Mac where nobody logs in, put the token in a file that [`GARRICK_ENV_FILE`](jobs-own.md#which-settings-are-there) names. A token does not bring claude.ai's connectors with it.

A job can ask first whether a connector is there: `agent.py requires gmail` ends with exit 6 when it is not.
