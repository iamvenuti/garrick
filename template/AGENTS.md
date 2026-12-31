# Workspace

The entry point for any assistant working here, whatever its brand. Read `System/rules.md` and `System/context.md` before anything else. The first says how to behave, the second who is who. Each is the only copy of what it holds.

This file and `System/rules.md` are Garrick's, as shipped, and an update replaces them. The workspace's own routing and rules are in `AGENTS.local.md` here and `System/rules.local.md`: read each straight after the file it sits beside, when it exists. Each adds to that file and wins where the two differ.

`AGENTS.md` is the only instruction file name in this workspace. Never create a `CLAUDE.md` anywhere under this folder: Claude Code stops reading every `AGENTS.md` once one exists.

## Layout

Three levels of work, two memories, one system folder.

| Path | Holds |
|---|---|
| `System/` | Rules, context, skills and checks. Everything else consumes it |
| `System/generated/` | Pages a tool rebuilds, such as the status page. Its rule is under *Files* in `System/rules.md` |
| `System/interviews/` | The interview skill's records, one per interview |
| `System/setup.md` | How the user works here: their assistant, app and installed tools. Written by the setup skill; read it before suggesting a tool |
| `System/garrick-docs/` | Garrick's own docs, as the installed release ships them. Every update replaces them |
| `Zones/<Zone>/` | One side of life or work. Its own git repository |
| `Zones/<Zone>/<Project>/` | One client, engagement or undertaking. The hub note is named after it |
| `Zones/<Zone>/<Project>/Threads/<Thread>/` | One line of work, with one resume point |
| `Zones/<Zone>/Inbox/` | Mail and files waiting to be sorted. Not a project |
| `Wikis/Meetings/` | Every conversation and mail, from every zone. Who said what, and when |
| `Wikis/Knowledge/` | Published material you study. Usable anywhere |

## Where a question goes

Route every question by its subject, not by the folder the session happens to be open in or the one used last.

- "Where did we land with X", "what did Y say" → `Wikis/Meetings/`.
- "What do I owe them" → their zone's `Todo.md`: the unticked lines for that party or person, or for a thread of one of their projects. A meeting page's actions table is what was agreed at the time, not what is still open.
- "What is X", "what does the research say about Y" → `Wikis/Knowledge/`.
- "What is a wall", "how do I park a thread", or anything else about Garrick itself → `System/garrick-docs/`, from its index, `reference.md`. Answer from those pages and name the page the answer came from.
- "Where am I on X", "open X" → that thread's `Resume here` block.
- A question that could belong to two zones → ask which. Never pick one silently.

`Zones/` and `Wikis/` are separate repositories that the root's `.gitignore` leaves out, so search tools started at the root skip them. Search them by path, naming `Zones/` and `Wikis/` or the zone or wiki concerned. Never search from the root alone.

Every zone and wiki has its own `AGENTS.md`, and may have an `AGENTS.local.md` beside it. Read both before working there, even if your assistant did not load them: each zone is its own git repository, and not every assistant looks inside one. They add to this file and win where they say so.

## Skills

`System/skills/<name>/SKILL.md` holds the procedures. List the folder to see what exists; each file opens with when it applies. An assistant that does not read skills on its own can still open the file and follow it by hand.

## What this file is not

It routes and points. It holds no status, no copy of another file, and no hand-kept list of projects or skills: those go stale here while the real ones move on. The same holds for `AGENTS.local.md`. `System/tools/check.py` warns when either grows or copies, and when this file no longer matches what Garrick shipped.
