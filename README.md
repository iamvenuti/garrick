<picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/garrick-mark-on-navy.svg"><img src="docs/assets/garrick-mark.svg" alt="Garrick's mark: a cabinet of three compartments, one of them open" width="96" align="right"></picture>

# Garrick

[![Tests](https://github.com/iamvenuti/garrick/actions/workflows/tests.yml/badge.svg)](https://github.com/iamvenuti/garrick/actions/workflows/tests.yml) [![MIT licence](https://img.shields.io/badge/licence-MIT-blue.svg)](LICENSE) ![macOS](https://img.shields.io/badge/platform-macOS-lightgrey.svg) ![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue.svg)

**Leave any piece of work. Come back to the next action.**

Garrick gives each piece of work a written state: where it stands, what comes next and who it's waiting on. You see them all on one list, correct what's wrong, and carry on in Claude or Codex.

Garrick is free and open source, for macOS. It runs on Claude Code or Codex, in their desktop apps or a terminal.

## Why Garrick

Claude and Codex make it easy to have many pieces of work open at once. Each one moves a little, then waits, on someone else or on you. After a few days it's hard to say which one needs you, or what you were about to do in it.

If you work on one thing at a time, your assistant's own project memory is probably enough. Garrick is for people who keep several going:

- **Each piece of work has a written state.** Say “wrap it” when you stop. Your assistant writes down where the work stands, what comes next, who it's waiting on and what to keep in mind. It's a briefing, not a replay of the chat.
- **You see them all before you open a chat.** The [Garrick app](docs/extras/status-page.md) lists every piece of work with its next action. Press *Resume* and a new session opens in Claude's or Codex's desktop app with the request typed in. You press Enter.
- **You can correct it, and it's yours.** The state is a plain Markdown file on your Mac, and Claude and Codex can both read it. What the assistant reads still goes to its provider. Your own folders stay as they are, and updates keep your edits.

If you hold other people's confidences, you can also keep each client in a [walled zone](#what-garrick-keeps-for-you).

It asks something in return. You install it from Terminal, you wrap when you stop, and your assistant reads more at the start of each session. It's early, and built from one person's working week.

![The Overview in the Mac app, light, on the demo workspace. First, Waiting on you now, headed "Two things need you.": 3 late actions in Work, each on a line with the date it was due, and Open the list; then 5 items waiting in the inboxes, with Process the Inbox, Open the Work inbox and Open the Meetings inbox. Below it, Your work: six pieces of work, most recently touched first, each with its next step, when it was touched, its state, Waiting or Late, who it waits on, if anyone, its todo chip, Resume, Open and a wrench that opens its menu.](docs/assets/status-overview.png)

## Who it's for

People who already use Claude or Codex every day and run several lines of work at once: a few projects, partners and internal asks, put down and picked up all day.

At work, use the assistant and account your employer approves. Files stay on your disk, but content the assistant reads goes to its provider. Garrick does not control the provider's retention or training settings.

## Start small

![Start small. Climb when you want to. Level 1, Organise: Claude or Codex in its desktop app, and the Garrick workspace and app, for one list of your work, a resume point for every piece of it, and walls around the zones you mark walled. Level 2, Feed it: mail, files and recorder transcripts in an inbox, so conversations and mail are filed when you ask. Level 3, Own the interface: Obsidian to browse and cmux for parallel sessions, so you work in the tools you choose, on the same files. Level 4, Work from anywhere: your assistant's remote features, or Garrick's remote access, so you can ask about your work from your phone. Add what you need.](docs/assets/adoption-ladder.png)

1. **Organise:** [first steps](docs/first-steps.md), then [your first useful session](docs/first-session.md).
2. **Feed it:** [ways in](docs/extras/ways-in.md) for mail and files, and [a meeting recorder](docs/extras/meeting-recorder.md).
3. **Own the interface:** [terminal setup](docs/terminal-setup.md), [Obsidian](docs/extras/obsidian.md) and [cmux](docs/extras/cmux.md).
4. **Work from anywhere:** [phone access](docs/extras/phone-access.md) through your assistant's own app, or Garrick's [remote access](docs/extras/remote-access.md).

## Choose how you work

Both routes use the same files, rules and skills. You can change routes later.

| If you prefer… | Start here | What you need |
|---|---|---|
| A normal app window, with help setting up if wanted | [Desktop first steps](docs/first-steps.md), or a [guided session](docs/guided-session.md) | Claude's desktop app in its Code tab, or Codex in the ChatGPT desktop app. Terminal is used for installation; daily work happens in the app. |
| A terminal and tools you choose yourself | [Terminal setup](docs/terminal-setup.md) | Claude Code or Codex CLI. A provider's desktop app is optional. Add Obsidian for browsing or cmux for several sessions when useful. |

Already set up? [Your first useful session](docs/first-session.md) takes one conversation through filing, a brief and a saved next action. Start with one project; add the rest as you need it.

[Phone access](docs/extras/phone-access.md) is optional for either route. For example, Codex remote voice on iPhone can answer from your Garrick workspace while your laptop is at home, awake and connected. That route needs the ChatGPT desktop host app even if you normally work in a terminal.

## What Garrick keeps for you

### Your project knows your world, not just your files

Add your meetings and what you read, and any piece of work can draw on them. Both start empty, so you can begin with your files alone.

![Context is all you need. Articles and reports are ingested into Knowledge, a graph of what you read, linked by topic. Recordings and mail are ingested into Meetings, a graph of what was said, linked by who and what. Your files sit in a folder tree, what you're working on by subject: Work and Personal, projects inside, sources and deliverables inside a project. Your assistant draws on all three. Two graphs and a tree: what you read, what was said and what you're working on.](docs/assets/two-graphs-and-a-tree.png)

Meetings keeps conversations and correspondence with their sources. Knowledge keeps published material you read. Claude Code and Codex can read the same record; their private chat history and app settings are separate.

### The record stays usable

When you ask, Garrick files what came in. It asks before it corrects anything. Finished work steps aside, and you can still find it. [How Garrick keeps context](docs/context.md) shows its five stages: start small, take in, keep true, use within walls and let fade.

### Walls, if you hold confidences

If you hold other people's confidences, put each client in its own walled zone. Your assistant follows the rule, and a check runs before each commit. The check has limits, so review what you share.

This is for advisors, account managers, people working with partners under NDA, and members of a team who handle separate internal projects. For two internal projects to have a wall, put each in its own walled zone, even if both belong to one company. A party tag is an index and holds nothing back.

> Each zone is either **walled** or **open**. What is in a walled zone stays in that zone; what is in an open zone may go anywhere. Knowledge and System reach every zone, and a conversation that touches two walled zones is split before it is filed.

**What the walls mean:** they are rules for the assistant, backed by limited checks before a commit. Separate folders inside one zone do not create a wall; a walled zone does. In supported text files, the check catches links, embeds and paths that point into another walled zone, and files copied whole from one. A clean paraphrase can pass, and so can a name typed by hand across zones. Generated Word, PowerPoint and PDF contents are outside the text scan. The hook does not block chat replies, initial file writes or sending. Review anything you intend to share. [Principles and limits](docs/principles.md#the-threat-model) explain who the check is for and what it reads.

### Ask from your phone

You don't need to be at your desk to know where your work stands. Set up [phone access](docs/extras/phone-access.md) and ask from your phone, by voice where your assistant's app supports it. Your Mac has to be awake and online. Garrick's own [remote access](docs/extras/remote-access.md) limits what the phone may see, and is off until you turn it on.

At your desk, use your app's voice features or dictation. Garrick supplies the naming and reply conventions; the app supplies the microphone and voice connection.

## Try the fictional workspace

https://github.com/user-attachments/assets/54996021-8e82-4c7e-b5be-fe9be6f3167e

*The walkthrough, 54 seconds, with [captions](docs/assets/garrick-launch-video.srt). Recorded in Garrick 0.51.0 on the demo workspace, whose people and companies are made up. Since then the button is called Resume, and it types the request for you to send.*

On a Mac with git, Python 3.9+ and Claude Code or Codex ready:

```sh
git clone https://github.com/iamvenuti/garrick.git ~/garrick-source
cd ~/garrick-source
python3 examples/demo/build.py --target ~/Garrick-demo
```

That clone gives you `main`, the branch under development; [Desktop first steps](docs/first-steps.md) installs the newest release instead.

Open `~/Garrick-demo` in your chosen app or terminal assistant and say “what's open”. The [first-session guide](docs/first-session.md#try-the-wall-with-fictional-data) gives you a short wall demonstration. The demo builder writes only inside that target folder; your assistant keeps its own session data separately. [Try it safely](docs/try-it-safely.md) explains removal.

When you want your own, run `python3 install.py` in `~/garrick-source`. It asks one question at a time and writes into a new folder, `~/Garrick` by default. The [command reference](docs/commands.md) documents each command.

## How the files fit together

A **zone** is a side of your life, such as Work or Personal, with its own folder and git history. A **project** holds one undertaking. A **thread** is a line of work inside it, with one resume note. Meetings and Knowledge hold the source material those projects can draw on under the rules.

<details>
<summary>See the workspace diagram and optional tools</summary>

![Garrick as a shell around Claude Code or Codex, in four layers, coloured by who owns each box: Garrick, third-party tools, your content, or what comes in. On top, the Garrick App navigates your zones, projects and pieces of work, and opens a piece of work where you work: the Claude or Codex desktop app, or cmux with a terminal tab per piece of work. You work on the record, plain files you own: your pieces of work, each with its resume point, Meetings and Knowledge. Three sources feed it: what you're working on goes into your pieces of work, what was said into Meetings, and what you read into Knowledge, with documents, mail, transcripts and articles filed there for you. Underneath, Claude or Codex is the model doing the work across the whole record, and it reads the rules first. The rules and the walls apply to all of the record, and the commit check runs on every zone's commits.](docs/architecture/overview.png)

Download the [diagram page](docs/architecture/overview.html) and open it in a browser for the same drawing, in dark mode too, with a note on each layer. cmux is optional. Meetings and Knowledge start empty, so you can bring only your files and add the other two later.

</details>

## Core and extras

Garrick is the installer, workspace template, rules, skills and Python tools. It needs git, Python and an assistant that can read and edit local files and run the tools. The Garrick App is packaged as an extra, but every new workspace gets its files, and setup offers to build it.

[Extras](docs/extras/index.md) include Obsidian, cmux, a meeting recorder, mail fetching, phone access, scheduled jobs and the Garrick App, which shows where every thread stands, in a Mac app. Add one when it solves a problem you have; none is required for the first session.

## Status and documentation

Early, for macOS, and built from one person's working week. See the [changelog](CHANGELOG.md).

- [Desktop first steps](docs/first-steps.md) and [terminal setup](docs/terminal-setup.md).
- [Your first useful session](docs/first-session.md) and [guided setup](docs/guided-session.md).
- [Command reference](docs/commands.md), [principles and limits](docs/principles.md), and [assistant compatibility](docs/harnesses.md).
- [Concepts](docs/concepts.md), the words Garrick uses; [architecture](docs/architecture.md), how the parts fit together; [how Garrick keeps context](docs/context.md); and [what is enforced, and what is asked](docs/enforced.md).
- [Updating to a newer Garrick](docs/updating.md), keeping what you changed.
- [The demo workspace](examples/demo/README.md) and [the introduction](presentation/index.html), a slide deck you open in a browser from your downloaded copy.

## Contributing

Ask questions and give feedback in [Discussions](https://github.com/iamvenuti/garrick/discussions).

Issues and ideas are welcome; read [CONTRIBUTING.md](CONTRIBUTING.md) first. Report a bypass of a documented check through [SECURITY.md](SECURITY.md), using fictional data.

## Licence

MIT. See [LICENSE](LICENSE).
