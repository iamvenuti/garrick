<picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/garrick-mark-on-navy.svg"><img src="docs/assets/garrick-mark.svg" alt="Garrick's mark: a cabinet of three compartments, one of them open" width="96" align="right"></picture>

# Garrick

[![MIT licence](https://img.shields.io/badge/licence-MIT-blue.svg)](LICENSE) ![macOS](https://img.shields.io/badge/platform-macOS-lightgrey.svg)

**Leave any piece of work. Come back to the next action.**

Garrick gives each piece of work a written state: where it stands, what comes next and who it's waiting on. It sits with the work's files, in folders on your Mac that are laid out the same way for every project. Carry on in Claude or Codex.

Free and open source, for macOS, with Claude Code or Codex. **Your first step:** [install it on your Mac](docs/first-steps.md).

![The Overview in the Mac app, light, on the demo workspace. First, Waiting on you now, headed "Two things need you.": 3 late actions in Work, each on a line with the date it was due, and Open the list; then 5 items waiting in the inboxes, with Process the Inbox, Open the Work inbox and Open the Meetings inbox. Below it, Your work: six pieces of work, most recently touched first, each with its next step, when it was touched, its state, Waiting or Late, who it waits on, if anyone, its todo chip, Resume, Open and a wrench that opens its menu.](docs/assets/status-overview.png)

## Why Garrick

Work with an assistant scatters. A decision is in one chat, the file it led to is somewhere else, and two projects have nearly the same name. Each piece moves a little, then waits, on someone else or on you. After a few days it's hard to say which one needs you, or where its latest file is.

Garrick starts from the folders. Your projects are folders on your Mac, and whichever assistant opens one finds the same work in it. Claude Code and Codex can already open a folder. Garrick adds the layout, the written state and one list of everything you have open.

- **Back to where you stopped.** Say "wrap it" when you stop. Your assistant writes down where the work stands, what comes next and who it's waiting on, in a note you can read and correct. The Garrick app lists every piece of work with its next action. Press *Resume* and a new session opens with the request typed in. You press Enter.
- **Everything has a place.** A zone is a side of your life, such as Work. It holds projects, and a project holds its pieces of work, called threads. Sources and finished files go in the same places every time, and your assistant has rules for where to file things, so staying organised depends less on your own discipline.
- **Files and chat, close together.** Right-click a project or a thread in Finder and open it in Claude or Codex. Going the other way, the app shows any piece of work in Finder, and so does a button above the prompt in Claude Code. File paths in Claude Code's replies are links, too.
- **Claude or Codex.** Both read the same files and follow the same rules. You can stop in one and carry on in the other.
- **From your phone.** Turn on remote access for the zones you choose, and you can go through their projects and threads, ask what comes next and save a note. Downloading files is a separate switch. Your Mac has to be awake and online.

If you work on one thing at a time, your assistant's own project is probably enough. If you hold other people's confidences, you can also keep each client in a [walled zone](#what-garrick-keeps-for-you).

It asks something in return. You install it from Terminal, you wrap when you stop, and your assistant reads more at the start of each session. What it reads goes to its provider. Garrick makes its own folder and leaves your existing ones as they are, so you bring in the files you want it to use. It's early, and built from one person's working week.

## Try one piece of work

Allow about 30 minutes, longer if downloads are slow. You paste one command in Terminal, and you need either Claude's desktop app, on a plan with Claude Code access, or Codex in the ChatGPT desktop app.

[Desktop first steps](docs/first-steps.md) takes you from an empty Mac to the Garrick app. Then say this to your assistant, with an invented supplier:

> Help me prepare my next supplier call with Northwind Paper, for Acme.

[Your first day](docs/first-session.md) carries on from there: notes of the call, a brief, and a next action you find again tomorrow. [Other ways in](docs/other-ways.md) has the video, the terminal route, a demo workspace and how the files fit together.

## What Garrick keeps for you

### Your project knows your world, not just your files

Add your meetings and what you read, and any piece of work can draw on them. Both start empty, so you can begin with your files alone. Meetings keeps conversations and correspondence with their sources. Knowledge keeps published material you read.

### The record stays usable

When you ask, Garrick files what came in. It asks before it corrects anything. Finished work steps aside, and you can still find it. [How Garrick keeps context](docs/context.md) shows its five stages: start small, take in, keep true, use within walls and let fade.

### Walls, if you hold confidences

If you hold other people's confidences, put each client in its own walled zone. Your assistant follows the rule, and a check runs before each commit. The check has limits, so review what you share.

This is for advisors, account managers, people working with partners under NDA, and members of a team who handle separate internal projects. For two internal projects to have a wall, put each in its own walled zone, even if both belong to one company. A party tag is an index and holds nothing back.

> Each zone is either **walled** or **open**. What is in a walled zone stays in that zone; what is in an open zone may go anywhere. Knowledge and System reach every zone, and a conversation that touches two walled zones is split before it is filed.

**What the walls mean:** they are rules for the assistant, backed by limited checks before a commit. Separate folders inside one zone do not create a wall; a walled zone does. In supported text files, the check catches links, embeds and paths that point into another walled zone, and files copied whole from one. A clean paraphrase can pass, and so can a name typed by hand across zones. Generated Word, PowerPoint and PDF contents are outside the text scan. The hook does not block chat replies, initial file writes or sending. Review anything you intend to share. [Principles and limits](docs/principles.md#the-threat-model) explain who the check is for and what it reads.

### Ask from your phone

You don't need to be at your desk to know where your work stands. Ask from your phone, by voice where your assistant's app supports it. With Garrick's [remote access](docs/extras/remote-access.md) you can also go through your zones, projects and threads, and download files once you allow it. Your Mac has to be awake and online. [Phone access](docs/extras/phone-access.md) says what each route needs.

## Before you use it at work

At work, use the assistant and account your employer approves. Files stay on your disk, but content the assistant reads goes to its provider. Garrick does not control the provider's retention or training settings.

## Core and extras

Garrick is the installer, workspace template, rules, skills and Python tools. It needs git, Python and an assistant that can read and edit local files and run the tools. The installer also makes the [Garrick app](docs/app/overview.md). [Extras](docs/extras/index.md) include cmux, a meeting recorder, mail fetching, phone access and scheduled jobs; none is required for the first session.

## Status and documentation

[![Tests](https://github.com/iamvenuti/garrick/actions/workflows/tests.yml/badge.svg)](https://github.com/iamvenuti/garrick/actions/workflows/tests.yml) ![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue.svg)

Early, for macOS, and built from one person's working week. See the [changelog](CHANGELOG.md).

- [Desktop first steps](docs/first-steps.md) and [terminal setup](docs/terminal-setup.md).
- [Your first day](docs/first-session.md) and [guided setup](docs/guided-session.md).
- [Command reference](docs/commands.md), [principles and limits](docs/principles.md), and [assistant compatibility](docs/harnesses.md).
- [Concepts](docs/concepts.md), the words Garrick uses; [architecture](docs/architecture.md), how the parts fit together; [how Garrick keeps context](docs/context.md); and [what is enforced, and what is asked](docs/enforced.md).
- [Updating to a newer Garrick](docs/updating.md), keeping what you changed.
- [The demo workspace](examples/demo/README.md) and [the introduction](presentation/index.html), a slide deck you open in a browser from your downloaded copy.

## Contributing

Ask questions and give feedback in [Discussions](https://github.com/iamvenuti/garrick/discussions).

Issues and ideas are welcome; read [CONTRIBUTING.md](CONTRIBUTING.md) first. Report a bypass of a documented check through [SECURITY.md](SECURITY.md), using fictional data.

## Licence

MIT. See [LICENSE](LICENSE).
