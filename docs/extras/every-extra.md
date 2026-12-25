# Every extra

<!-- Generated from extras/*/extra.json by tools/extras_page.py. Change a manifest, then run python3 tools/extras_page.py --write. -->

Each extra says in its own manifest, `extras/<name>/extra.json`, what it needs, how long it takes to set up, what it costs and what leaves your Mac. They are listed here in the order to set them up: each comes after the extras it needs. The setup skill offers them in the same order, and `check.py` runs the health checks each one declares.

| Extra | Needs | Setup | Cost | What leaves this Mac |
|---|---|---|---|---|
| [The Garrick App](../app/overview.md) | python3, Apple's command line tools | About two minutes: the installer puts it in place, and setup, or your assistant later, builds the app | Nothing. A question in the Ask box runs your assistant, which counts against its plan | To the company behind your assistant: a question asked in the Ask box, and what the assistant reads to answer it |
| [Scheduled jobs](scheduled-jobs.md) | python3, Claude Code or Codex | About fifteen minutes a job: copy its plist, edit the paths, load it | Nothing for a script. An assistant job counts against your assistant's plan, capped at 20 dollars a day | To the company behind your assistant: an assistant job's prompt, and what the assistant reads in the workspace to do it; To your online backups: the backup job sends the workspace, each zone and each wiki to the online copy of its history, where it has one, after the wall check |
| [desk, for cmux](cmux.md) | cmux, python3 | About ten minutes, with cmux installed | Nothing from Garrick; cmux is a separate app | Nothing |
| [The zone guard and the other hooks](../../extras/hooks/README.md) | python3, Claude Code or Codex | About five minutes: add the hooks to your assistant's settings | Nothing | Nothing |
| [The Garrick band](../../extras/mods/README.md) | Claude Code | None: the install and the update turn it on | Nothing | Nothing |
| [Mail and Telegram](ways-in.md) | the Garrick App, python3 | About fifteen minutes for mail, and ten for Telegram | Nothing from Garrick. A Telegram request runs your assistant, which counts against its plan | To your mail server: the sign-in that fetches your mail, with imap_fetch.py or notes_mail.py. Nothing is sent from the mailbox; To Telegram: what its notice says, in `extras/fetch/telegram_receiver.py`, its `EXPOSURE`; To the company behind your assistant: a request from the chat, and what the assistant reads to answer it |
| [Remote access](remote-access.md) | the Garrick App, an address | About twenty minutes, in Settings › Remote access | Nothing from Garrick. A relay or a server of your own may charge | To a connected assistant: what its notice says, in `extras/remote/notice.md` and `extras/remote/manifest.json` |

## The Garrick App

The Mac app over your zones, projects and threads: what is open, what waits on you and what the check found, with actions that commit through the same checks as the scripts. [Its page](../app/overview.md) says how to set it up.

- **Needs** python3: runs the helper the app reads and the actions it takes.
- **Needs** Apple's command line tools: make-app.sh builds the app with Swift.
- **Setup:** About two minutes: the installer puts it in place, and setup, or your assistant later, builds the app.
- **Cost:** Nothing. A question in the Ask box runs your assistant, which counts against its plan.
- **Leaves this Mac:** to the company behind your assistant: a question asked in the Ask box, and what the assistant reads to answer it.
- **The check looks for:** the app is built in ~/Applications.

## Scheduled jobs

Runs the check, the backup and an assistant on a schedule through launchd, each with a log, a lock and a watchdog; an assistant job has a spend cap and no tool that sends. [Its page](scheduled-jobs.md) says how to set it up.

- **Needs** python3: runs every job.
- **Needs** Claude Code or Codex: for a job that calls an assistant, and only for that.
- **Setup:** About fifteen minutes a job: copy its plist, edit the paths, load it.
- **Cost:** Nothing for a script. An assistant job counts against your assistant's plan, capped at 20 dollars a day.
- **Secret:** The assistant's sign-in, on a Mac nobody logs in to, kept in the file GARRICK_ENV_FILE names, outside the workspace; otherwise the assistant's own login keychain.
- **Leaves this Mac:** to the company behind your assistant: an assistant job's prompt, and what the assistant reads in the workspace to do it.
- **Leaves this Mac:** to your online backups: the backup job sends the workspace, each zone and each wiki to the online copy of its history, where it has one, after the wall check.
- **The check looks for:** the settings that stop a scheduled job from sending, sharing or deleting anything are in place.

## desk, for cmux

One cmux terminal tab per thread: open, wrap and close a thread's tab by voice or from the Garrick App, with a sidebar that lists the tabs by thread. [Its page](cmux.md) says how to set it up.

- **Needs** cmux: the terminal whose tabs desk opens and closes.
- **Needs** python3: runs desk.
- **Setup:** About ten minutes, with cmux installed.
- **Cost:** Nothing from Garrick; cmux is a separate app.
- **Secret:** The cmux socket password, for the Garrick App's tab buttons, kept in cmux's Settings, and a file only you can read: ~/Library/Logs/garrick-jobs/cmux-socket.password.
- **Leaves this Mac:** nothing.
- **The check looks for:** the desk skill is in place.

## The zone guard and the other hooks

Hooks for Claude Code and Codex: the zone guard checks with you before an edit outside the session's project, the read guard reads results against the walls, and the waiting hook tells the app a session waits. [Its page](../../extras/hooks/README.md) says how to set it up.

- **Needs** python3: runs each hook.
- **Needs** Claude Code or Codex: the assistant that calls the hooks.
- **Setup:** About five minutes: add the hooks to your assistant's settings.
- **Cost:** Nothing.
- **Leaves this Mac:** nothing.
- **The check looks for:** nothing beyond its being installed.

## The Garrick band

A Claude Code mod: the current thread, its status and how full the context is, above the prompt, with buttons to wrap, clear and close. [Its page](../../extras/mods/README.md) says how to set it up.

- **Needs** Claude Code: the band is a Claude Code mod.
- **Setup:** None: the install and the update turn it on.
- **Cost:** Nothing.
- **Leaves this Mac:** nothing.
- **The check looks for:** nothing beyond its being installed.

## Mail and Telegram

The scripts that save mail, and notes you mail to yourself, into the inboxes, and the Telegram receiver: one private chat with your work threads. [Its page](ways-in.md) says how to set it up.

- **Needs** the Garrick App first.
- **Needs** python3: runs the script and the receiver; the receiver runs with /usr/bin/python3, which trusts the macOS Keychain.
- **Setup:** About fifteen minutes for mail, and ten for Telegram.
- **Cost:** Nothing from Garrick. A Telegram request runs your assistant, which counts against its plan.
- **Secret:** The IMAP password, kept in the macOS Keychain, service garrick-imap, under your mail address.
- **Secret:** The Telegram bot's token, kept in the macOS Keychain, service garrick-telegram, account bot.
- **Leaves this Mac:** to your mail server: the sign-in that fetches your mail, with imap_fetch.py or notes_mail.py. Nothing is sent from the mailbox.
- **Leaves this Mac:** to Telegram: what its notice says, in `extras/fetch/telegram_receiver.py`, its `EXPOSURE`.
- **Leaves this Mac:** to the company behind your assistant: a request from the chat, and what the assistant reads to answer it.
- **The check looks for:** the Telegram receiver is loaded.

<a id="remote-access-preview"></a>

## Remote access

Garrick's own service that lets an assistant on a phone or another computer read your workspace and save a note or a Todo action, with a reach you set at the Mac. [Its page](remote-access.md) says how to set it up.

- **Needs** the Garrick App first.
- **Needs** an address: a relay or a server of your own brings the assistant's calls to this Mac.
- **Setup:** About twenty minutes, in Settings › Remote access.
- **Cost:** Nothing from Garrick. A relay or a server of your own may charge.
- **Secret:** The grants of connected assistants, kept in ~/Library/Application Support/Garrick/remote/, which only you can read.
- **Leaves this Mac:** to a connected assistant: what its notice says, in `extras/remote/notice.md` and `extras/remote/manifest.json`.
- **The check looks for:** the service would start: this computer may serve and the address is set; the service is loaded.
