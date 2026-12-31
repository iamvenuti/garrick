# The read guard's rules

[The read guard](../read-guard.md) says how to turn it on and use the first week. This page is how it decides. It is one hook, `extras/hooks/read_guard.py`, and it asks `decide()` in `garrick_lib.py` of the workspace. The commit hook (`check.py`), Recall and Nurture call `may_flow()` directly, the rule that `decide()` is built on.

## What may a session read?

| Opened in | It reads |
|---|---|
| A zone or a project | its zone, open zones, Knowledge, and Meetings pages of those zones |
| A wiki | that wiki, and what no zone owns |
| The workspace's top folder or `System/` | everything, and nothing is logged |

## How does it judge a call?

| Call | Rule |
|---|---|
| `Read` | By where the file is, and where a link really leads; the stricter answer stands |
| `Grep`, `Glob` | Refused over a wiki or a folder of several zones, with a pointer to `recall.py search`. Allowed inside the session's own zone |
| A shell command | By the plain paths in it. One with a variable, a substitution or an open quote is allowed, and logged as unread |
| Ordinary work in a command | Goes ahead when every part of it is on a short list in the hook, judged from the folder the `cd` before it leads to: a list of the top folder, `Zones` or `Wikis`; git's `status`, `add`, `commit`, `push`, `pull` and `fetch` in the workspace's own repository; `git add` of named files, `push` and `fetch` in the wikis; `recall.py search`; reading what the session may read |
| A mail or calendar result | Each item by its own addresses. What belongs behind a wall is taken out, with every count beside it |
| A page with no zone, or a Knowledge page that names one | Refused |
| The guard's own folder | Refused. A write there is refused by the zone guard in every mode |

## When does something get through?

- **On trial**, always: it logs and lets each call pass. A workspace that chose *Watch* before 0.116.0 is on trial until you press *Turn on* or *Turn off*.
- **A program that opens a file by itself.** The guard reads the call before it runs, so a script the assistant starts is not seen inside.
- **A command inside another one**, such as `bash -c`, a file named without its folder through a link, and a search of the folder above the workspace.
- **An error in a read check** lets the read through, and the log says so. An error on a mail result, when **On**, takes the result out.
- **A scheduled job** is logged and never refused.
- **Codex cannot replace a tool's output**, so its mail and calendar results are kept apart by the instructions only. Codex cannot ask either: it refuses once, and lets the same read through on a second try.
- **A service on no list** is not filtered. The check names it.
- **A failure that Claude Code reports apart** from a tool's result is not filtered.
- **When it is slow**: see [When the guard is slow](../read-guard.md#when-the-guard-is-slow).

## Which settings does it read?

In `System/garrick-settings.json`; Settings, *Walls* writes them for you.

| Key | Values |
|---|---|
| `read-guard` | `enforce` is **On**. `warn` is on trial. Not there: **Off** in Settings, and a guard registered by hand only watches |
| `read-guard-cross-zone` | `ask`: a read across a wall asks you, in place of a refusal. A page with no zone is refused all the same |
| `connector-tools`, `connector-tools-skip` | The services it checks, and those it leaves alone |

## What does the log hold?

`read-guard.log`, in the guard's folder beside the jobs' folder: the time, the tool, the decision, the zone and project of the session, and the file's path from the workspace with its zone. Never what a file or a message says, a party or a title. It stays on this Mac.

## Is the guard I run this release's?

The check looks each night at the hooks in `~/.claude/settings.json` and `~/.codex/hooks.json`, and gives one warning for each guard:

| It finds | Do |
|---|---|
| Another version | "Replace the Garrick download you keep with this release's" |
| A path inside the workspace, one that does not exist, or one that is not a full path | "Point the hook at the Garrick download you keep, as the hooks page says" |

With a path that does not exist, no guard runs at all.
