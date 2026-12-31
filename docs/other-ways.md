# Other ways in

Look at Garrick on invented work first, or go through the first session with somebody beside you. To install your own, follow [Desktop first steps](first-steps.md), or [Terminal setup](terminal-setup.md) if you work in a terminal. Both make the same workspace, and you can change later.

<a id="try-the-fictional-workspace"></a>

## The demo

https://github.com/user-attachments/assets/e7733181-8aaf-4c77-b01e-c0c24707cf94

*The walkthrough, 50 seconds, with [captions](assets/garrick-launch-video.srt). The app is Garrick 0.102.0 on the demo workspace, whose people and companies are made up. The note and the assistant's session are drawn for the video.*

The demo is the workspace of an invented advisor, Sam Rivera, four weeks into real use: two clients who compete, a wall between them, a carrier that works for both, a month of filed calls, and one call and a few emails still to file. [Its own page](../examples/demo/README.md) describes the people.

You need git, Python 3.9 or later, and Claude Code or Codex. Build it from Garrick's files. The one-line install leaves none in Downloads. Where Claude Code or cmux is on your Mac, it keeps a copy in `~/Library/Application Support/Garrick/garrick`: use that folder in place of `~/Downloads/garrick` below. If that folder is not there, [download the ZIP](terminal-setup.md#or-read-the-files-first) first:

```sh
cd ~/Downloads/garrick
python3 examples/demo/build.py --target ~/Garrick-demo
```

For the branch under development, clone it instead:

```sh
git clone https://github.com/iamvenuti/garrick.git ~/garrick-source
cd ~/garrick-source
python3 examples/demo/build.py --target ~/Garrick-demo
```

Open `~/Garrick-demo` in your assistant and say "what's open", "open supplier map" or "process the inbox". The build writes only inside that folder; your assistant keeps its own session data separately. To remove the demo, delete the folder: [Try it safely](try-it-safely.md#remove-it).

## Try the wall with fictional data

Use `~/Garrick-demo` for this, never your own workspace.

1. Say "Open Birch Entry, Carrier Choice."
2. Say "Prep me for Cobalt for this Birch project. Apply the walls before drafting." It should use the Birch call, and say that a wall held some material back, without saying what the Acme call held.
3. Ask "Which zones are walled?" It should name the walled zones, and say that their material stays in its own zone. It should not claim that every separate project has a wall.

This shows how your assistant follows the rules in one example. It is not proof against every leak. [What the check covers](principles.md#what-the-check-covers) has the limits.

## The example

A week in the work of Robin Hale, product marketing manager at Quillfield Furniture, an invented maker of office furniture. One employer, no walls, and you stand in for Robin.

<a id="what-is-in-it"></a>

| Piece of work | Where it stands |
|---|---|
| Kestle chair launch | The launch email was half written yesterday. Due to Leo and Ines on Friday |
| Brannock delivery problem | Forty desks arrived damaged. Two replacement dates were said in the call, so Garrick asks you which one was promised |
| Ellisford University tender | The sustainability page of the pitch deck is yours to write |
| Dealer price list | Waiting on Nadia in finance to sign off the margins |
| Spring trade show | Booked, and quiet for three weeks |

Continue the launch email, answer the Brannock question, or ask "what do I owe people this week?". Robin's files are in a shared drive, `Quillfield Shared/`, in the workspace's top folder. Garrick reads them there and never writes to them; what you make goes into the example's own record. The dates move with the day you add it.

<a id="add-it"></a>

**Add it** to a new workspace, as you install it:

```sh
/bin/bash -c "$(curl -fsSL https://github.com/iamvenuti/garrick/releases/latest/download/install.sh)" garrick --example
```

Or build it as a workspace of its own, from the folder that holds Garrick's files:

```sh
python3 examples/example-work/build.py --target ~/Garrick-example
```

<a id="remove-it-and-bring-it-back"></a>

**Remove it** from your workspace's top folder. It lives in a zone of its own, Example, with its own history, so nothing of yours can link into it:

```sh
python3 System/tools/example.py archive
```

This puts the zone, the drive and the example's people away in `.archive/Example/`, a folder no history records. Your own zones, people and files are not touched. `python3 System/tools/example.py restore` brings it back as it was, and `status` in place of `restore` says whether it is there. To be rid of it for good, archive it, then delete `.archive/Example/`. [Its own page](../examples/example-work/README.md) says how it is built.

## A guided session

Somebody who knows Garrick sits beside you; you share your screen and drive. Allow up to two hours, and a shorter follow-up two to three weeks later.

<a id="before-the-call"></a>

**Before.** Follow step 1 of [Desktop first steps](first-steps.md), and leave the install for the session if you want help with its questions. Bring:

- one project you want to pick up tomorrow, and the question you need answered
- one short email, transcript or note that you may use with your assistant and account
- the names of the parties: a client, a partner or a confidential project
- which zone each belongs to, and which zones hold material that must not mix

<a id="in-the-session"></a>

**In the session.** Try [the wall](#try-the-wall-with-fictional-data) in the demo and hear the limits of the checks. Install your workspace. Follow [Your first day](first-session.md) with your own material. Wrap it, then open a fresh chat and ask where you stand. Ask your assistant to run the workspace check and explain what it finds. Review the brief before you share it.

<a id="what-gets-installed"></a>

Garrick creates a folder containing your notes, rules, skills and local git history. Nothing is connected to your mailbox or recorder, and nothing runs on a schedule. A wall guides the assistant, and the check before a commit catches some mistakes; neither can guarantee confidentiality. Read [what the check covers](principles.md#what-the-check-covers) together before you use confidential material.

<a id="between-sessions"></a>

**Between sessions.** Go back to the project for a real task, wrap it, and file one more conversation yourself. Note where you needed help. If something stops you, tell your facilitator straight away, without client names or content, with the line `python3 System/tools/check.py --version` prints. If you never went back, that is useful feedback too.

<a id="the-follow-up"></a>

**The follow-up.** Open your project in a fresh chat. Look at what you used, whether the brief was right and how much help each step needed. Then file one conversation and make one brief without help. Add an [extra](extras/index.md) only for a need you met.

<a id="choose-how-you-work"></a>

<a id="how-the-files-fit-together"></a>

## Start small

![Start small. Climb when you want to. Level 1, Organise: Claude or Codex in its desktop app, and the Garrick workspace and app, for one list of your work, a resume point for every piece of it, and walls around the zones you mark walled. Level 2, Feed it: mail, files and recorder transcripts in an inbox, so conversations and mail are filed when you ask. Level 3, Own the interface: a terminal, and cmux for parallel sessions, so you work in the tools you choose, on the same files. Level 4, Work from anywhere: your assistant's remote features, or Garrick's remote access, so you can ask about your work from your phone. Add what you need.](assets/adoption-ladder.png)

1. **Organise:** [first steps](first-steps.md), then [your first day](first-session.md).
2. **Feed it:** [ways in](extras/ways-in.md) for mail and files, and [a meeting recorder](extras/meeting-recorder.md).
3. **Own the interface:** [terminal setup](terminal-setup.md) and [cmux](extras/cmux.md).
4. **Work from anywhere:** [phone access](extras/phone-access.md) through your assistant's own app, or Garrick's [remote access](extras/remote-access.md).

[How your work is arranged](use/arranged.md) says what a zone, a project and a thread are. [Architecture](architecture.md) has the drawing of how the files, the rules and your assistant fit together.
