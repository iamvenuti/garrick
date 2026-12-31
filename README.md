<picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/garrick-mark-on-navy.svg"><img src="docs/assets/garrick-mark.svg" alt="Garrick's mark: a cabinet of three compartments, one of them open" width="96" align="right"></picture>

# Garrick

[![MIT licence](https://img.shields.io/badge/licence-MIT-blue.svg)](LICENSE) ![macOS](https://img.shields.io/badge/platform-macOS-lightgrey.svg)

**Leave any piece of work. Come back to the next action.**

Garrick gives each piece of work a written state: where it stands, what comes next and who it's waiting on. It sits with the work's files, in folders on your Mac that are laid out the same way for every project. Carry on in Claude or Codex.

Free and open source, for macOS, with Claude Code or Codex. **Your first step:** [install it on your Mac](docs/first-steps.md).

<picture><source media="(prefers-reduced-motion: reduce) and (prefers-color-scheme: dark)" srcset="docs/assets/readme-resume-still-dark.png"><source media="(prefers-reduced-motion: reduce)" srcset="docs/assets/readme-resume-still.png"><source media="(prefers-color-scheme: dark)" srcset="docs/assets/readme-resume-dark.webp"><img src="docs/assets/readme-resume.webp" alt="Resuming a piece of work, on the demo workspace. The Garrick app shows Your work, 6 pieces, most recent first, each with its next step. The pointer goes to Freight Terms and presses Resume. A new session opens in Claude with the request already typed: open Freight Terms. Enter is pressed. The assistant's answer begins: Freight Terms: the options brief for Dana is drafted with three options, and it is due tomorrow, Friday 1 January, with or without Cobalt's written offer. Next action, due today: test the 1,200-pallet quarterly commitment against Dana's forecast, then finish the brief. Keep in mind: you lean to a two-year term if the forecast holds, and the fuel surcharge in the draft is August's. Cobalt's offer is late. Marta Quill's written offer was due yesterday, and the note does not record it. The commitment is above last year's volume. 1,200 a quarter is 4,800 pallets a year; Acme shipped 4,470 with Cobalt last year. The three percent option needs about 7% growth. If Dana's forecast does not come today, I can run the test on last year's volume and mark it as provisional." width="100%"></picture>

<sub>The app and a real session, on invented work. The wait for the answer is cut, and the pointer is drawn in.</sub>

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

- [Install Garrick](docs/first-steps.md)
- [Your first day](docs/first-session.md)
- [All the documentation](docs/README.md)

## What Garrick keeps for you

> Each zone is either **walled** or **open**. What is in a walled zone stays in that zone; what is in an open zone may go anywhere. Knowledge and System reach every zone, and a conversation that touches two walled zones is split before it is filed.

<a id="your-project-knows-your-world-not-just-your-files"></a><a id="the-record-stays-usable"></a><a id="walls-if-you-hold-confidences"></a><a id="ask-from-your-phone"></a>If two clients must not mix, put each in its own walled zone. Separate folders inside one zone make no wall. A wall is a rule for your assistant, with a limited check before each commit. A clean paraphrase can pass, and the check does not stop chat replies or anything you send. Review what you share. [What the check covers](docs/principles.md#what-the-check-covers).

## Before you use it at work

At work, use the assistant and account your employer approves. Files stay on your disk, but content the assistant reads goes to its provider. Garrick does not control the provider's retention or training settings.

## Status and documentation

[![Tests](https://github.com/iamvenuti/garrick/actions/workflows/tests.yml/badge.svg)](https://github.com/iamvenuti/garrick/actions/workflows/tests.yml) ![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue.svg)

<a id="core-and-extras"></a>Early, and changing often: see the [changelog](CHANGELOG.md).

## Contributing

Ask in [Discussions](https://github.com/iamvenuti/garrick/discussions). For issues and ideas, read [CONTRIBUTING.md](CONTRIBUTING.md) first. Report a bypass of a documented check through [SECURITY.md](SECURITY.md), using invented data.

## Licence

MIT. See [LICENSE](LICENSE).
