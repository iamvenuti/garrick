# Other ways in

## Try the fictional workspace

https://github.com/user-attachments/assets/e7733181-8aaf-4c77-b01e-c0c24707cf94

*The walkthrough, 50 seconds, with [captions](assets/garrick-launch-video.srt). The app is Garrick 0.102.0 on the demo workspace, whose people and companies are made up. The note and the assistant's session are drawn for the video.*

On a Mac with git, Python 3.9+ and Claude Code or Codex ready:

```sh
git clone https://github.com/iamvenuti/garrick.git ~/garrick-source
cd ~/garrick-source
python3 examples/demo/build.py --target ~/Garrick-demo
```

That clone gives you `main`, the branch under development; [Desktop first steps](first-steps.md) installs the newest release instead.

Open `~/Garrick-demo` in your chosen app or terminal assistant and say “what's open”. The [first-session guide](first-session-in-detail.md#try-the-wall-with-fictional-data) gives you a short wall demonstration. The demo builder writes only inside that target folder; your assistant keeps its own session data separately. [Try it safely](try-it-safely.md) explains removal.

When you want your own, run `python3 install.py` in `~/garrick-source`. It asks three questions and writes into a new folder, `~/Garrick` by default. The [command reference](commands.md) documents each command.


## Start small

![Start small. Climb when you want to. Level 1, Organise: Claude or Codex in its desktop app, and the Garrick workspace and app, for one list of your work, a resume point for every piece of it, and walls around the zones you mark walled. Level 2, Feed it: mail, files and recorder transcripts in an inbox, so conversations and mail are filed when you ask. Level 3, Own the interface: Obsidian to browse and cmux for parallel sessions, so you work in the tools you choose, on the same files. Level 4, Work from anywhere: your assistant's remote features, or Garrick's remote access, so you can ask about your work from your phone. Add what you need.](assets/adoption-ladder.png)

1. **Organise:** [first steps](first-steps.md), then [your first day](first-session.md).
2. **Feed it:** [ways in](extras/ways-in.md) for mail and files, and [a meeting recorder](extras/meeting-recorder.md).
3. **Own the interface:** [terminal setup](terminal-setup.md), [Obsidian](extras/obsidian.md) and [cmux](extras/cmux.md).
4. **Work from anywhere:** [phone access](extras/phone-access.md) through your assistant's own app, or Garrick's [remote access](extras/remote-access.md).

## Choose how you work

Both routes use the same files, rules and skills. You can change routes later.

| If you prefer… | Start here | What you need |
|---|---|---|
| A normal app window, with help setting up if wanted | [Desktop first steps](first-steps.md), or a [guided session](guided-session.md) | Claude's desktop app in its Code tab, or Codex in the ChatGPT desktop app. Terminal is used for installation; daily work happens in the app. |
| A terminal and tools you choose yourself | [Terminal setup](terminal-setup.md) | Claude Code or Codex CLI. A provider's desktop app is optional. Add Obsidian for browsing or cmux for several sessions when useful. |

Already set up? [Your first day](first-session.md) takes one conversation through filing, a brief and a saved next action. Start with one project; add the rest as you need it.

[Phone access](extras/phone-access.md) is optional for either route. For example, Codex remote voice on iPhone can answer from your Garrick workspace while your laptop is at home, awake and connected. That route needs the ChatGPT desktop host app even if you normally work in a terminal.

## How the files fit together

A **zone** is a side of your life, such as Work or Personal, with its own folder and git history. A **project** holds one undertaking. A **thread** is a line of work inside it, with one resume note. Meetings and Knowledge hold the source material those projects can draw on under the rules.

<details>
<summary>See the workspace diagram and optional tools</summary>

![Garrick as a shell around Claude Code or Codex, in four layers, coloured by who owns each box: Garrick, third-party tools, your content, or what comes in. On top, the Garrick app navigates your zones, projects and pieces of work, and opens a piece of work where you work: the Claude or Codex desktop app, or cmux with a terminal tab per piece of work. You work on the record, plain files you own: your pieces of work, each with its resume point, Meetings and Knowledge. Three sources feed it: what you're working on goes into your pieces of work, what was said into Meetings, and what you read into Knowledge, with documents, mail, transcripts and articles filed there for you. Underneath, Claude or Codex is the model doing the work across the whole record, and it reads the rules first. The rules and the walls apply to all of the record, and the commit check runs on every zone's commits.](https://raw.githubusercontent.com/iamvenuti/garrick/main/docs/architecture/overview.png)

Download the [diagram page](https://github.com/iamvenuti/garrick/blob/main/docs/architecture/overview.html) and open it in a browser for the same drawing, in dark mode too, with a note on each layer. cmux is optional. Meetings and Knowledge start empty, so you can bring only your files and add the other two later.

</details>
