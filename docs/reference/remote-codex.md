# Codex from the chat

Say "in Acme Review, let Codex tidy the notes on pricing". It works as [a Claude Code session](remote-work.md) does, with the same limits, the same questions and the same copy of the zone. This page is what differs. When you name neither, you get Claude Code.

## How do I turn it on?

Tick *Give a Codex session work and read its answer here* on the connection's card, read the warning, and press *Turn on*. It is a switch of its own: the yes for Claude Code does not count for Codex. Codex must be on this Mac, signed in, at version 0.180.0-alpha.5.1 or newer.

## What can it reach?

| | |
|---|---|
| Reads with no question | The zone, Knowledge, and the same files of `System/` as Claude Code. Garrick does not see such a command first |
| Reads too | What this Mac says of itself: `/etc`, `/Library/Preferences`, its name, serial number, network, account names and apps. A setting there can hold a licence key. **What it reads goes to the company behind Codex** |
| Waits for a yes | Every command that writes, or reads anything else. A page of Meetings of its own zone, each time. One of another walled zone is refused |
| Closed, also after a yes | Other walled zones, open zones the connection does not hold, `System/.sessions/`, `System/generated/`, the inboxes, keys and passwords, Garrick's own folders, those of Codex, Claude Code and SSH, and the zone's `.git` |
| Has none | Connectors, web search, helpers, and any network for its commands. So it cannot send a mail or push |

Garrick tries each closed place and the network before it sends a prompt, and starts nothing when one opens.

## How does it change a note?

- **One note at a time.** A patch that changes several files, moves one or deletes one is declined. Codex can ask to run a command for that, which waits in Telegram or at the Mac.
- **The note must be what you agreed to.** If it changed since the question, the change does not run. If it holds anything else afterwards, the turn stops, the answer names the file, and the copy stays seven days.
- **A note with a hidden line end** is changed only with a yes outside the chat, because Garrick could not show you for certain which line changes.

Your `~/.codex/AGENTS.md` and your own Codex skills are loaded, as in any Codex session of yours.

## Why does it not start?

| The answer names | Why |
|---|---|
| A file in `~/.codex/rules/` or `.codex/rules/` | It lets a command run without asking. Rules that ask or forbid are fine |
| A `config.toml` in a `.codex` folder of the workspace, of `Zones/` or of the zone | Codex would take settings from it |
| A temporary folder | A workspace in `/private/tmp` or `/private/var/tmp` gets no Codex session |
| Codex itself | It is missing or too old |

## What does this not hold?

- A command can find out whether a file with a name it guesses is there in a closed zone, though not what is in it.
- A yes to a command is also a yes to a program that it leaves running, which can go on after the turn.
- A zone that you add while a turn runs is closed only from the next prompt.
