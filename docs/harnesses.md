# Claude Code and Codex

Choose the interface separately from the workspace: [desktop apps](first-steps.md) for a guided start, or [CLI tools](terminal-setup.md) for terminal users. Obsidian and cmux are optional. A provider desktop app is not needed for local CLI work. [Phone access](extras/phone-access.md) differs by provider: Codex's remote voice goes through the ChatGPT desktop app as its host, and Claude Code's Remote Control runs from a terminal session.

Garrick is written for both. No rule or template names either one. The harness-specific pieces are two symlinks per repository, the allow rules the installer offers to write for Claude Code, one warning about `CLAUDE.md` files, described below, the `setup` skill, which names both because setting one of them up is what it does, and the hooks `System/tools/notifications.py hooks --install` adds to each one's own settings so that a session can say it needs you or has finished (see [Notifications](app/settings.md#settings)). Claude Code gets one more, run after it compacts a long conversation: it asks the session to write a [checkpoint](concepts.md#checkpoint) from its summary, only when the thread changed after its last wrap or checkpoint. Nothing else depends on those hooks: without them every other notice still goes.

## The entry point

Every repository the installer creates, the root, `Wikis/`, and each zone, gets an `AGENTS.md`. That file is the one instruction file name this workspace uses. `template/AGENTS.md` says it plainly: never create a `CLAUDE.md` anywhere under the workspace, because Claude Code stops reading every `AGENTS.md` the moment one exists. `System/tools/check.py` enforces this: it flags any `CLAUDE.md` or `CLAUDE.local.md` inside the workspace as an error, and warns about one sitting above the workspace too, since that can block Claude Code from reading `AGENTS.md` here at all. Your own `~/.claude/CLAUDE.md` is left alone.

Claude Code reads `AGENTS.md` natively from version 2.1.277. The Code tab of the Claude desktop app runs the same Claude Code, bundled inside the app, and reads the same `AGENTS.md`, skills and settings: on version 2.1.284 it loaded the workspace's `AGENTS.md`, found the four skills shipping then, and answered "what's open" from the demo. Choose **Local** and the workspace folder itself; [First steps](first-steps.md) has the settings. Codex reads `AGENTS.md` files too, but only from the git repository root down to the folder a session opens in. It won't walk up past a repository boundary to find one. The Codex mode of the ChatGPT desktop app runs the same Codex, bundled inside the app: on version 0.159.2, opened on the demo workspace, it loaded the root `AGENTS.md` and found the same four. Ten skills ship now, and neither run has been made again since. Open the workspace folder itself as the project's source folder, on **This computer**; [First steps](first-steps.md#using-codex-instead) has the settings.

## Your own instructions beside Garrick's

Garrick's instruction files stay as it ships them, and your own rules and routing go in the local file beside each: `System/rules.local.md`, and an `AGENTS.local.md` beside an `AGENTS.md` ([Updating](updating.md#your-rules-and-garricks) has why). Neither assistant knows those names. They reach the assistant the way `System/rules.md` itself does: an `AGENTS.md` the assistant loads on its own tells it to read them. The root `AGENTS.md` names both of the root's, each zone's and wiki's `AGENTS.md` names the root's and its own, and `System/rules.md` names `rules.local.md` again at its top. Each says the local file adds to its Garrick file and wins where the two differ.

Claude Code's `@path` imports would load a file without being asked, but not here. Claude Code 2.1.296 resolved an import written in `AGENTS.md` only when the file sat inside the folder the session was opened in. From a zone or a project folder, every import of a root file counts as external: a session started with `claude -p` drops it, and an interactive one asks for approval in each new folder. Codex reads `AGENTS.md` as plain text and has no imports at all. So Garrick writes the pointer as an instruction, which both assistants read the same way.

## What has been tested

Both assistants read the same files, but that alone does not show they do the same things with them. This table records what has been checked in each one, with the version it was checked on. A row reading *not yet tested* has not been.

| Capability | Claude Code | Codex |
|---|---|---|
| Reads the workspace's `AGENTS.md` | Natively from 2.1.277. The desktop app's Code tab, 2.1.284, loaded it on the demo | The ChatGPT app's Codex mode, 0.159.2, loaded the root `AGENTS.md` on the demo |
| Reads the local files beside Garrick's | 2.1.296, a session opened in a zone and one at the root of a fresh install: both applied a rule from `System/rules.local.md` and one from the zone's `AGENTS.local.md` to a note they were asked to write | 0.162.0-alpha.2, at the root, followed the root `AGENTS.md` to both of the root's local files, though a global instruction file on the test machine sent it to look for them in another folder. In a zone, asked for a one-line note, it read no instruction file but the zone's `AGENTS.md`: neither `System/rules.md` nor a local file. Not yet tested on a larger task |
| Finds the skills | 2.1.284 found the four skills then shipped; ten ship now, and that has not been checked again | 0.159.2 found the four skills then shipped; ten ship now, and that has not been checked again |
| Picks up a thread cold, in a fresh session | 2.1.284 answered "what's open" from the demo. Resuming a thread wrapped by the other assistant: not yet tested | Not yet tested |
| Writes a checkpoint as the work happens | Not yet tested | Not yet tested |
| Reads a checkpoint the other assistant wrote | Not yet tested | Not yet tested |
| Asked for a checkpoint after a compaction (`notifications.py hooks --install`) | 2.1.358: sessions run by a script and compacted with `/compact` wrote it in seven of eight; the eighth stopped at a permission prompt for the command, which nobody was there to answer. Not yet tested with a compaction Claude Code starts itself | No hook: Garrick knows of no event after a compaction. The offer at "open X" covers it |
| Keeps a record that a session with no wrap can be found from | 2.1.358: a session killed while a command ran was found, with the right time. The session was started by a script, not typed | 0.179.0-alpha.5.1: the same |
| First-session approvals, on a clean account | Not yet tested | Not yet tested |
| Unattended jobs | 2.1.287 and 2.1.288: the allow list, the deny profile, the settings sources and the permission mode, checked by hand | 0.160.0: a job that only reads ran read-only, writing nothing and with no connector, browser or web tools. Not yet run end to end through `job.py` |
| Connectors in a job | Not yet tested live | Switched off for a job that only reads (0.160.0). With a job that writes: not yet tested |
| Read guard: records the session's scope at start, decides each read | 2.1.330: written for `SessionStart` and `PreToolUse` on `Read`, `Grep`, `Glob` and `Bash`; a refusal is a permission denial, and a read across a wall can raise the permission prompt. Tested by feeding the hook events, not yet run live in a session | 0.171.0-alpha.13: written for `SessionStart` and `PreToolUse` on `Bash`, which its hook parser accepts; not yet run live. A hook cannot ask, so a read across a wall is refused once and goes through on a second try. Files are read through the shell, which the guard reads on a best-effort basis |
| Connector filter: removes a refused result from a mail or calendar tool's output | 2.1.330: proven, a `PostToolUse` hook replaced a test tool's output before the model saw it | 0.171.0-alpha.13: not possible, the hook output field that replaces a tool's output is refused. No hook is built; its connector results are kept apart by the instructions only |

[Scheduled jobs](extras/scheduled-jobs.md) gives the details of each check. Another assistant counts as supported once it passes the same rows; following `AGENTS.md` alone does not establish it.

The two checkpoint rows are what no code can settle. A [checkpoint](concepts.md#checkpoint) is written by the assistant while the work happens, so whether one appears at all depends on the assistant following `System/rules.md` and the `threads` skill; the tool only refuses a badly made one. **No host close event is used, by either assistant.** Claude Code has session-end and stop hooks and Codex has a turn-end notification, and none of them is any use here: none fires when a session is killed, a terminal closed or a lid shut, which are the cases a checkpoint exists for, and none can hold a conversation, so none could supply the words a decision has to be recorded in. The checkpoint is written in the turn where the thing happened, while the assistant still has it. What that leaves uncovered is listed under [Checkpoint](concepts.md#checkpoint).

**A session that ended with no wrap** can still be found from the transcript its assistant kept. "Open Acme pricing" looks for one, and says one sentence with the day and the time: "A session here ended on Tuesday 6 October at 18:40 with work nobody wrapped: want a checkpoint from it?" Nothing from the session is read to you, or by the assistant, before you say yes. Then what was made, decided or left half done goes in as an unconfirmed checkpoint, and each item names the session it came from. On a yes, every such session of the thread is read, not only the last one. On a no, that session is not offered again unless it goes on.

| | Claude Code | Codex |
|---|---|---|
| Where the transcript is | `~/.claude/projects/` | `~/.codex/sessions/` |
| What Garrick takes from it | What was said, the commands, and the files written, each with its time | The same |
| How it knows a job from a person's session | The record says how the session was started | The same |
| How it knows the session still runs | Claude Code lists its running sessions; a transcript that changed in the last 15 minutes counts as running too | The 15 minutes only |

What it does not find:

- **A session your assistant did not look for.** The search is a step of the `threads` skill, so it runs only when the assistant reads that skill's page on opening a thread. In scripted tries before 0.108.0, a small model skipped the page in about half of the opens, and then nothing was said.
- **A transcript the assistant no longer keeps.** Both keep them on this Mac, and Garrick makes no copy for this. When the assistant deletes one, or you do, that session cannot be recovered. Claude Code deletes old ones by itself, after the number of days its `cleanupPeriodDays` setting gives.
- **A session whose last change to the thread is more than seven days old**, or older than the last wrap or checkpoint.
- **A session on another machine**, or one you ask about from the phone or over a remote connection. This works at the Mac only.
- **A session whose record does not say that a person started it.** Garrick leaves it out and says nothing.
- **A session that is too large.** A transcript over 128 MB is not opened. The search also stops after a second and a half and then says nothing, which a session of some 30 MB with thousands of commands can reach.
- **A session that a wall holds.** If it named another walled zone, or a project, a party, a person or a meeting there, or ran a command that could have read there without saying so, you hear once that a wall holds some material back. Garrick holds a session when it is in doubt, so some harmless ones are held as well: a search of the whole zone, for example, or of the whole workspace.

What the wall there cannot see, as in Recall: a session that reached another walled zone by a path that its record does not show. A script that was on the disk before the session, or a connector that names no place, can do that. In a script that the session wrote and ran, the wall follows the usual ways up: `..` in a variable, `dirname`, `.parent`. It can miss one that the script works out in another way, such as a function that calls itself, a path that arrives as an argument, or an encoded text. If nothing in the session names the other zone, it is offered.

One known difference bears on reading one: a Codex session opened inside a zone has read only that zone's `AGENTS.md` (0.162.0-alpha.2, in the row above), so a session that never reaches `System/rules.md` has not been told to write or read a checkpoint at all. Until that row is rechecked, treat a checkpoint as something the assistant you are using may not know about.

## Why each zone is its own git repository

Zones never mix in storage. Giving each zone its own repository makes that true of the history as well: a commit can't span Work and Personal, and a zone can be backed up, moved or handed over without taking the others with it.

The price is that an assistant which stops at a repository's root sees less from inside a zone. Codex is one. A Codex session opened anywhere inside `Zones/Work` reads `Zones/Work/AGENTS.md`, because that is its repository's root file. It does not reach the workspace root's `AGENTS.md`, `System/rules.md` or `System/context.md`, because those sit in a different repository.

That's why each zone's `AGENTS.md`, from `template/System/templates/zone/AGENTS.md`, opens with an explicit pointer: "Before anything else, read `../../AGENTS.md`, `../../System/rules.md` and `../../System/context.md`: an assistant started in this folder may not load them on its own." `Wikis/AGENTS.md` carries the same line, pointing one level up. Claude Code reads instruction files in the folders above as well, past the repository boundary. The pointer is there for an assistant that stops at the boundary, and costs the other nothing to follow.

## More than one machine

A workspace can live on a server and travel on a laptop. That setup has its own roles and sync rules: see [One workspace on more than one machine](machines.md).

## Skill discovery

Claude Code looks for skills in `.claude/skills`, and Codex in `.agents/skills`, walking from the session's folder up to its repository root. Since a Garrick workspace is several repositories, not one, the installer creates both symlinks, pointing at the one real `System/skills` folder, in every repository: the root, `Wikis/`, and each zone. Open a session anywhere in the workspace, in either harness, and it finds the same skills, because it's the same folder, linked in from wherever it needs to be reachable.

## What this buys you

Nothing in `System/rules.md`, `System/context.md`, the templates, or the skills refers to either assistant by name. The three-level hierarchy, the wall checks, the resume points, none of it is implemented as a Claude Code feature or a Codex feature; all of it is plain files and a few Python scripts that don't care which one is reading them. Moving from one to the other, or running both against the same workspace on different days, preserves the files and local git history.

## Switching assistants

Both assistants read the same `AGENTS.md` files, the same skills and the same notes, so either can pick up work the other left.

- **Finish one session before you start the other assistant in the same folder.** Two assistants writing the same notes at once can overwrite each other's changes. Wrap the thread first, with "wrap Acme pricing": its resume point and the git history then hold where the work stands.
- **Conversation history stays with the assistant that recorded it.** Neither can open the other's conversations. Each resumes its own with its own command, typed in the folder the session ran in: `claude --resume <id>`, or `claude --continue` for the most recent conversation; `codex resume <id>`, or `codex resume --last`.
- **"Open Acme pricing" works in either.** It rebuilds the context from the thread's Resume here block, which both read, so a fresh session in the other assistant starts where the last one wrapped.

App settings and permissions also belong to each assistant separately. Set them once in each: [First steps](first-steps.md) has both. The installer writes allow rules for Claude Code alone, because it is the one of the two with a permission file of its own per workspace; Codex's approval setting belongs to your account, so the installer only says which to choose.
