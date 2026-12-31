# Extras

Start with [your first day](../first-session.md), and add an extra when you know what it would help you do. Say "add an extra" and your assistant lists the ones this Mac can use, with what each costs and sends. You pick.

All of them are optional. Garrick itself, the folders, the rules, the skills and the check, never depends on one. The installer puts in the Garrick app, because a new workspace opens on it, and turns on the band and the cmux sidebar where Claude Code and cmux are; [Try it safely](../try-it-safely.md#what-is-written-outside-the-folder) says how to keep them off. The rest stay out until you ask for them. [Updating Garrick](../updating.md#extras) keeps the ones you have current. An extra's files come from the copy of Garrick kept in `~/Library/Application Support/Garrick/garrick`. If that folder is not there, download the [ZIP](../terminal-setup.md#or-read-the-files-first) first.

They are in the order to set them up, each after the extras it needs. Each one's own page says how to set it up, what the check looks for and where it keeps a secret.

<!-- the table, written by tools/extras_page.py from extras/*/extra.json: change the manifest, then run it with --write -->

- [The Garrick app](../app/overview.md): The Mac app over your zones, projects and threads: what is open, what waits on you and what the check found, with actions that commit through the same checks as the scripts.
- [Scheduled jobs](scheduled-jobs.md): Runs the check, the backup and an assistant on a schedule through launchd, each with a log, a lock and a watchdog; an assistant job has a spend cap and no tool that sends.
- [desk, for cmux](cmux.md): One cmux terminal tab per thread: open, wrap and close a thread's tab by voice or from the Garrick app, with a sidebar that lists the tabs by thread.
- [The zone guard and the other hooks](../../extras/hooks/README.md): Hooks for Claude Code and Codex: the zone guard checks with you before an edit outside the session's project, the read guard reads results against the walls, and the waiting hook tells the app a session waits.
- [The Garrick band](../../extras/mods/README.md): A Claude Code mod: the current thread, its status and how full the context is, above the prompt, with buttons to wrap, clear and close.
- [Mail and Telegram](ways-in.md): The scripts that save mail, and notes you mail to yourself, into the inboxes, and the Telegram receiver: one private chat with your work threads.
- [Remote access](remote-access.md): Garrick's own service that lets an assistant on a phone or another computer read your workspace and save a note or a Todo action, with a reach you set at the Mac.

| Extra | Needs | Setup | Cost | What leaves this Mac |
|---|---|---|---|---|
| [The Garrick app](../app/overview.md) | python3, Apple's command line tools | About two minutes: an install in Terminal builds the app; where it made none, setup or your assistant builds it | Nothing. A question in the Ask box runs your assistant, which counts against its plan | To the company behind your assistant: a question asked in the Ask box, and what the assistant reads to answer it |
| [Scheduled jobs](scheduled-jobs.md) | python3, Claude Code or Codex | About fifteen minutes a job: copy its plist, edit the paths, load it | Nothing for a script. An assistant job counts against your assistant's plan, capped at 20 dollars a day | To the company behind your assistant: an assistant job's prompt, and what the assistant reads in the workspace to do it; To your online backups: the backup job sends the workspace, each zone and each wiki to the online copy of its history, where it has one, after the wall check |
| [desk, for cmux](cmux.md) | cmux, python3 | About ten minutes, with cmux installed | Nothing from Garrick; cmux is a separate app | Nothing |
| [The zone guard and the other hooks](../../extras/hooks/README.md) | python3, Claude Code or Codex | About five minutes: add the hooks to your assistant's settings | Nothing | Nothing |
| [The Garrick band](../../extras/mods/README.md) | Claude Code | None: the install and the update turn it on | Nothing | Nothing |
| [Mail and Telegram](ways-in.md) | the Garrick app, python3 | About fifteen minutes for mail, and ten for Telegram | Nothing from Garrick. A Telegram request runs your assistant, which counts against its plan | To your mail server: the sign-in that fetches your mail, with imap_fetch.py or notes_mail.py. Nothing is sent from the mailbox; To Telegram: what its notice says, in `extras/fetch/telegram_receiver.py`, its `EXPOSURE`; To the company behind your assistant: a request from the chat, and what the assistant reads to answer it |
| [Remote access](remote-access.md) | the Garrick app, an address | About twenty minutes, in Settings › Remote access | Nothing from Garrick. A relay or a server of your own may charge | To a connected assistant: what its notice says, in `extras/remote/notice.md` and `extras/remote/manifest.json` |

<!-- /the table -->

## More, on pages of their own

- [The cmux sidebar](cmux.md#a-sidebar) lists each workspace's tabs by thread.
- [A meeting recorder](meeting-recorder.md) feeds the inbox of the Meetings wiki.
- [Channels](channels.md): how far the Ask box and a Telegram chat may go, Read, Act or Full, with a send held for your yes. [Telegram](telegram.md) is one private chat for your work threads.
- [Phone access](phone-access.md) uses the assistants' own remote features.
- [The read guard](../read-guard.md) and [the waiting hook](../../extras/hooks/README.md#the-waiting-hook) come with the zone guard. The waiting hook tells Garrick that a session is stopped on a permission prompt, for [Waiting on you now](../app/overview.md#waiting-on-you-now).
- [A desktop toolkit](toolkit.md): Mac apps the author uses beside a workspace. Garrick ships none of them.

Without any of these, a workspace still installs, opens and wraps threads, checks itself, and applies its walls within the [documented limits](../principles.md#what-the-check-covers). What you lose without an extra is on that extra's own page.
