# The map

This picture shows every part of Garrick and how they work together. In the Guide, click a part to read about it. Each *Reference* page about a part has a small copy of the picture at the top, with that part lit, so you can see where you are.

![Garrick's solution architecture. On your Mac, a frame named Garrick holds the Garrick app, the agent framework, the Garrick runtime, the record, remote access, the inbox and scheduled jobs. Beside it on the Mac are the Claude or Codex app, cmux or a terminal, and Tailscale, and below it the harness. Outside the Mac are your phone or a computer, what comes in, and the model. The Garrick app opens sessions in the Claude or Codex app and in cmux, and both run the harness. The agent framework is loaded into the harness, which reads and writes the record and calls the model. The Garrick app and remote access read through one path and write through another, and each write is one commit. Three shields on the edge of the record mark the wall check.](architecture/solution.png)

The colour of a box says who owns it: blue is Garrick, sand is somebody else's program, green is yours. The light ground is your Mac, and everything on the dark ground is outside it. A magenta line is a write. The three shields are the wall check, which runs when a change is saved, whoever made it. It has [known gaps](reference/wall-check.md#the-wall-checks-known-gaps). The same drawing [opens in a browser](architecture/solution.html), in dark mode too.

## The Garrick app

What you see and press. It shows what the record holds, and opens your work in Claude, Codex or cmux.

Read: [Overview](app/overview.md), [Cards](reference/app-cards.md), [Buttons, receipts and Undo](reference/app-buttons.md), [Opening work](reference/app-launchers.md), [The app and its window](reference/app-window.md), [Todo](app/todo.md), [Context](app/context.md), [Status](app/status.md), [Ask](app/ask.md), [Explore](app/explore.md), [Settings and notifications](app/settings.md), [Menu bar, panel and Finder](app/menu-bar.md), [When something fails](when-something-fails.md), [Set up the app by hand](app/setup.md).

## Where you work

The Claude or Codex app, cmux or a terminal. Each runs the same thing underneath: the harness, which is your assistant's own program. The harness does the work and calls the model, which runs in the cloud.

Read: [Claude Code and Codex](harnesses.md), [cmux](extras/cmux.md), [a desktop toolkit](extras/toolkit.md).

## Agent framework

Garrick's part of your assistant: the rules it follows, what it knows about you, the skills and tools it uses, and the guards that stop some mistakes. Every session loads them from your workspace. The wall check on a save is the exception: git runs it, not the harness.

Read: [commands](commands.md), [zones, projects and threads](reference/projects.md), [opening and wrapping](reference/wrap.md), [published files](reference/published.md), [the check](reference/check.md), [check settings](reference/check-settings.md), [commands it asks to approve](approvals.md), [what is enforced, and what is asked](enforced.md), [the wall check](reference/wall-check.md), [allow once](reference/allow-once.md), [the read guard](read-guard.md), [the read guard's rules](reference/read-guard-rules.md).

## Garrick runtime

What the App and remote access go through. A read changes nothing. Each write is one saved change, whether you press a button on the Mac or ask from your phone. The Garrick app and remote access have a reader each, drawn here as one read path.

Read: [the actions an assistant can call](app/actions.md), [the architecture in layers](architecture.md).

## The record

Your files: your zones with their projects and threads, and the two wikis, Meetings and Knowledge. They are ordinary text files on your Mac, with their history in git.

Read: [concepts](concepts.md), [principles](principles.md), [how Garrick keeps context](context.md), [recall](reference/recall.md), [nurture](reference/nurture.md), [corrections](reference/corrections.md), [fading](reference/fading.md).

## Inbox

Where mail, calls and files land first. Nothing goes into the record until it is sorted.

Read: [ways in](extras/ways-in.md), [a meeting recorder](extras/meeting-recorder.md).

## Scheduled jobs

What Garrick does while you are away, such as tidying at night. A job can start your assistant, or only run a script.

Read: [scheduled jobs](extras/scheduled-jobs.md), [the nightly job](reference/jobs-nightly.md), [a job with an assistant](reference/jobs-assistant.md), [your own jobs](reference/jobs-own.md).

## Remote access

How you reach Garrick from your phone or another computer. It is off until you switch it on. Tailscale can publish it, or an address of your own.

Read: [remote access](extras/remote-access.md), [set it up and sign in](reference/remote-setup.md), [what a connection may reach](reference/remote-reach.md), [what leaves the Mac](reference/remote-privacy.md), [reading and changing](reference/remote-actions.md), [notes, drafts and marks](reference/remote-notes.md), [files](reference/remote-files.md), [a session in the Claude app](reference/remote-sessions.md), [work given from the chat](reference/remote-work.md), [Codex from the chat](reference/remote-codex.md), [Telegram](extras/telegram.md), [channels](extras/channels.md), [phone access](extras/phone-access.md), [more than one machine](machines.md).

## Set up and add-ons

Not a part of the picture: how to install Garrick, try it, update it and add to it.

Read: [other ways in](other-ways.md), [desktop first steps](first-steps.md), [terminal setup](terminal-setup.md), [install options, and what you get](reference/install.md), [try it safely](try-it-safely.md), [updating](updating.md), [extras](extras/index.md).
