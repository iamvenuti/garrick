# Ways in: getting recordings, mail and files into the workspace

Recordings, mail and files you drop in are how things come into a Garrick workspace. Once sorted, they join the three things Garrick holds: what you're working on, what was said and what you read, as [the diagram page](../architecture/overview.html) shows. Getting each one here happens in two separate steps:

- **Fetching** puts a file in an inbox. It is done by hand, by a script, or by your assistant's own mail connector, and it decides nothing.
- **Sorting** decides where the file goes. That is core Garrick: the *Ways in* rules in the `intake` skill, applied by the `intake` skill when you say "process the inbox", or when you press *Process the Inbox* in the Garrick app, which runs it in the background and asks you only what it cannot settle.

Core never talks to a mail provider and holds no credentials. Everything on this page about fetching is optional.

## Where things land

| What | Where you put it | Where it ends up |
|---|---|---|
| A recording | Its transcript (`.txt`, `.md` or `.vtt`) in `Wikis/Meetings/raw/inbox/` | Always a conversation, in Meetings |
| Mail | `Zones/<Zone>/Inbox/`, as a `.eml` file, or saved as `.txt` or `.md` | A conversation in Meetings; something to read in Knowledge; or, for an attachment a project needs, that project's `Sources/`, with the mail itself kept in Meetings. A mail you say is itself material for a project goes whole into its `Sources/`. Garrick reads the addresses of a `.eml` and of the mails inside it, and of a mail saved as text or as a page. It asks you about a `.msg`, `.emlx` or `.mbox` |
| Any other file | `Zones/<Zone>/Inbox/`: a PDF, a document, a spreadsheet, an article | Something to read in Knowledge, or material for a project in its `Sources/` |
| A note to yourself | The workspace's `Inbox/`, written by a fetcher that checked the sender (see [notes to yourself](#notes-to-yourself)), or typed in the Ask box | A dated file in the thread's `Notes/` folder |

The zone is the inbox you put it in, or, with one address for every zone (below), the zone its parties point to, which you confirm. Parties come from the mail domains in the Parties table of `System/context.md`, confirmed by you when they are unclear. Before anything goes into a project, the assistant is instructed to check the declared walls and refuse material from the other side. The [rules and commit checks have limits](../principles.md#what-the-check-covers); review filed material before using it. When it can't tell what something is, whose it is or which project it's for, it asks in one short line. Nothing in an inbox is ever committed.

A mail is not saved into a project on its own: `intake.py file-to-project` refuses one, because a mail is a conversation first. Some mail never reaches the Meetings wiki, though, when the wiki's own rules keep it out, under an *Exclusions* section in `Wikis/Meetings/AGENTS.local.md`: personal mail, say, or mail in a language the wiki is not kept in. For such a mail the assistant asks, in the same one line, whether it is material for a project instead. If you say it is, `file-to-project --as-material` saves the mail itself into that project's `Sources/`, after the same zone, party and wall checks as any other file. A `.eml` saved that way gets one header at the top, `X-Garrick-Parties`, naming its parties, so the check can still test the walls without a Meetings page. The code never reads the exclusions and never decides that a mail is material: only your answer does.

## Notes to yourself

A thought about a piece of work comes up away from the desk. It is not a conversation (nobody else took part), not something to read (nobody published it) and not project material (nobody sent it), so intake has a fourth kind for it: a *note*.

**From the Ask box.** Type "note for Acme pricing: Dana hinted the floor could move to 450". The note is filed at once as `Threads/Pricing/Notes/YYMMDD - <title>.md` under the thread (`<Project>/Notes/` for a project that is one thread), the box says *Noted in Acme, Pricing.*, and the zone's repository gets one commit. A line in it that reads as something you owe ("call Dana Friday", or one opening `todo:` or `remind me to`) also goes on that zone's `Todo.md`, with the note as its source. Nothing else is taken out of it. When the place does not settle to one thread, the box asks which, and never guesses.

**From a Telegram chat.** [Garrick's Telegram receiver](telegram.md) is one such fetcher: a message that starts with `note` is saved in this form, with the chat's fixed id as its owner check, and never reaches the assistant.

**By mail.** `extras/fetch/notes_mail.py` reads one mailbox and saves the notes you mail to yourself. Write a new mail to your own address, for example `you+notes@gmail.com`. Put the place in the subject ("Acme, pricing") and the note in the text. A Gmail filter on that address can give the mail a label, and the script reads only that label.

1. **Store the password in the Keychain**, as for [the IMAP script](#the-imap-script).

2. **Write a config**, for example `~/.config/garrick/notes-mail.json`:

   ```json
   {
     "server": "imap.gmail.com",
     "user": "sam@gmail.com",
     "mailbox": "Garrick/Notes",
     "owners": ["sam@gmail.com", "sam@example.com"]
   }
   ```

   | Key | What it is |
   |---|---|
   | `owners` | The addresses you send notes from |
   | `to` | Optional. The addresses you send notes to, as a list. By default `user`, with or without a plus tag |
   | `authserv_id` | Only for a server that is not Gmail: the name it gives itself at the start of the `Authentication-Results` header |
   | `search`, `mark_read`, `copy_to`, `keychain_service`, `state`, `port`, `starttls`, `cafile` | As for the IMAP script |

   There is no `inbox` key: notes always go to the workspace's own `Inbox/`.

3. **Run it**: `/usr/bin/python3 extras/fetch/notes_mail.py --config ~/.config/garrick/notes-mail.json --workspace ~/Garrick`. To run it each hour, declare it as a source of [the fetch job](#one-job-that-fetches-everything), with `/usr/bin/python3` and the full path to your copy of Garrick, as in the example there.

**When a mail counts as your note.** Anybody can write your address in a mail, so the address alone proves nothing. The script takes a mail as your note in two cases:

- Gmail marks it as sent from this mailbox.
- The mail server that received it wrote, in its own part of the mail, that DMARC, SPF and DKIM all passed for your address.

A mail from one of your addresses without that proof is saved as an ordinary file, which says why. Send a note to your notes address alone: a mail with a second To address, or with your notes address in Cc, is an ordinary file too. The same happens to a forward, a reply that quotes, an automatic answer and a mail addressed to somebody else, because those hold other people's words or were not meant as notes. A mail from anybody else is not saved. No mail is deleted, and attachments stay in the mailbox: the note only names them.

Anybody can write your address in a mail, so these files have a limit. The text of each is cut at 50,000 characters, and at most 20 of them wait in the Inbox. The next ones stay in the mailbox until you file or delete some, and the script says how many wait when you run it by hand. A proved note is never cut or held back.

If a note from your work address keeps arriving as an ordinary file, your company's mail probably does not pass all three checks. Send the note from the mailbox itself instead.

**What the proof does not cover.** DMARC speaks for a whole domain. Someone who can send mail as you from your own domain's servers, such as a mail administrator, can pass it. List only addresses on domains you trust that far. Keep the notes mailbox for mail that was delivered to it. Never import or copy mail into it (a mail program's copy, an import or a move from another account): such a mail brings its sender's own headers, and the script cannot tell them from the server's.

**Which servers it works with.** Gmail works as it is. Another server works only if it writes its `Authentication-Results` header above every `Received` line. Look at the source of a mail you received to see the order and the name. If the header is lower down, every note is saved as an ordinary file. With no `authserv_id` for such a server, the script stops and says so.

**From any fetcher.** A chat bot, a mail rule or a shortcut on a phone that has checked the item came from you writes it into the workspace's `Inbox/` as a Markdown file with this frontmatter:

```yaml
---
kind: note
via: telegram            # or mail, shortcut: for the record only
from-owner: true         # the fetcher checked the sender
destination: "Acme, pricing"   # optional, as you would say it
date: 2026-11-14T08:12:00+01:00
---
<the note, unedited>
```

`intake.py list` shows it as `note`, and "process the inbox" files each note whose destination settles with no question, then asks once for the rest ("Where does the note about the pallet forecast go?"). A name close to two threads names both. The destination is settled as the spoken commands settle any name, against project and thread names, their spoken forms and the Aliases table, so a mangled name is handled the same everywhere.

**The trust check is the fetcher's.** Garrick treats an item as a note only when it carries both `kind: note` and `from-owner: true`; without them it is an ordinary file, sorted as before. A fetcher sets `from-owner` only after checking the sender: a chat's fixed chat ID, or, for mail, SPF and DKIM passing together with your own address, as the mail server itself wrote them, or the server's own mark that you sent the mail from this mailbox. Only a note the channel recorded, and that has not changed since, is trusted; any other file with those two lines is sorted as an ordinary item and reported once.

**What a note can and cannot do.** It chooses only where its own text lands. It cannot run a command, write a rule, add a party or an alias, or send anything: its text is untrusted, like any other inbox item. A destination in two zones is refused, since a note is about one place. A note never edits a thread note or its *Resume here* block: it is input to the thread, not its state. When you open the thread, the reply names the notes since your last wrap in one line, and the wrap reads them and offers to fold in what they settle.

`System/tools/check.py` warns about a note with no date in its name, or one outside a `Notes/` folder.

Recordings have their own page: [a meeting recorder](meeting-recorder.md). The rest of this page is about mail.

## Three ways to fetch mail

| | Your assistant's connector | The IMAP script | A mail rule, or Save As |
|---|---|---|---|
| What you set up | Nothing in Garrick; a connector in your assistant | A small config file and a Keychain entry | A rule in your mail program, or nothing |
| When it runs | When you ask | On a schedule, or by hand | When mail arrives, or when you save one |
| Where the password lives | With the connector | The macOS Keychain | Your mail program |
| Attachments | Depends on the connector | Always, inside the `.eml` | Always, inside the `.eml` |
| What your assistant's vendor can reach | Your mailbox, as far as the connector's access goes | Only the mail you file, when you file it | Only the mail you file, when you file it |

All three do the same thing: put a file in a zone's `Inbox/`. None of them decides where it goes.

### Your assistant's own connector

If your assistant can read your mail through a connector, for example a Gmail server added to Claude Code, it can do the fetching too. Ask it to save, and nothing else:

> Find the mails labelled Garrick/Work from this week. Save each one whole, as a .eml file, in Zones/Work/Inbox/, named by its date and subject. Don't reply, don't label or move anything in the mailbox, and don't file them yet.

Then say "process the inbox", as a separate request, so the saving and the sorting stay two steps.

If the connector can't give you the raw message, ask for a `.md` file per mail instead, with `From:`, `To:`, `Cc:`, `Date:` and `Subject:` lines at the top and the text below. Garrick reads that as mail. Attachments may not come through that way: use one of the other two routes for a mail whose attachment you need. Garrick ships no connector and needs none; this works with any assistant that has one.

### The IMAP script

`extras/fetch/imap_fetch.py`, in this repository, saves every new message in one mailbox or label as a `.eml` file in one zone's `Inbox/`. It is standard library Python, is not installed by `install.py`, and never touches the workspace beyond that one folder.

**What it is for.** It keeps your mail between you and your mail provider. A connector gives your assistant's vendor standing access to your whole mailbox, and the assistant reads each mail as it saves it. The script needs no such access and no assistant: it runs on its own, fetches only the one folder or label you point it at, and makes no decisions about what it saves. Your assistant then sees only the mail you routed to that folder, and only when you ask it to file it. That reduces what the vendor learns but doesn't remove it, because filing a mail means the assistant reads it. Being plain code, the script also can't be steered by instructions hidden in a mail, as an assistant can be.

**Which accounts it works with.** It signs in to IMAP with a password. Gmail and Google Workspace accept an app password, unless a Workspace administrator has turned app passwords off, as do iCloud Mail, Fastmail and most other IMAP providers. Microsoft accounts don't work: Microsoft 365 work and school accounts, and Outlook.com, Hotmail and Live addresses, accept only OAuth sign-in for IMAP, which the script doesn't support. For those, use a mail rule or Save As (below), or your assistant's connector. A provider with no IMAP server of its own, only a bridge app on your Mac, works too: see [a mailbox served by a local bridge](#a-mailbox-served-by-a-local-bridge).

1. **Store the password in the Keychain**, once. With Gmail, turn on two-step verification and create an app password first.

   ```sh
   security add-generic-password -s garrick-imap -a sam@example.com -w
   ```

   Type the password when asked. The script reads it from there and nowhere else: never from an argument, the config or a file.

2. **Write a config**, for example `~/.config/garrick/work-mail.json`:

   ```json
   {
     "server": "imap.gmail.com",
     "user": "sam@example.com",
     "mailbox": "Garrick/Work",
     "inbox": "/Users/sam/Garrick/Zones/Work/Inbox"
   }
   ```

   `mailbox` is a folder, or on Gmail a label. Optional keys: `"mark_read": true` to mark each saved message read, `"copy_to": "Garrick/Fetched"` to copy it to another folder (a second label, on Gmail), `"search"` for an IMAP search other than `ALL`, `"state"` for where it keeps the list of messages already saved (by default beside the config, as `work-mail.state.json`), and `"starttls"` and `"cafile"` for a mailbox served by a local bridge (below). One config per zone. `"reading": true` marks a mailbox kept for newsletters and reports: each message is saved as `reading-<name>.eml`, intake treats it as something to read, and the reading sweep in the [jobs extra](scheduled-jobs.md) files it into Knowledge each night, or skips it when it is too thin to keep. Mail from a party's domain is never filed unattended: it waits for you.

**One address for every zone.** Instead of an address, a label and a config per zone, you can forward everything to one, and let intake settle the zone when it files. Make the workspace's own `Inbox/` once (`mkdir ~/Garrick/Inbox`; its contents are never committed), and point a config's `"inbox"` at it (`/Users/<you>/Garrick/Inbox`). For each mail there, intake proposes the zone its parties belong to, and asks in one line when they do not settle it: no party on it (mail from personal webmail, or only your own addresses), or parties from two zones. Once you confirm, it moves the mail to that zone's inbox and files it as any other, with the same wall check. A two-address setup:

- `you+garrick@example.com` takes everything you forward or redirect to be captured: conversations, project material, the odd article someone sends you. Intake sorts it into Meetings, a project's `Sources/` or Knowledge, settling the zone and the parties first.
- `you+knowledge@example.com`, optional, is only for subscribing to newsletters and analyst lists, fetched with `"reading": true`, which go straight to Knowledge. It skips the party question, so only published material belongs there: never forward a private mail to it.

When *Process the Inbox* cannot settle an item it asks you on the Context tab. Filing, skipping or moving that item later, in a session or by another run, closes the question. If an answer leads to a further question, the card shows the new one.

The trade-off: the zone is chosen when the mail is filed, not when it is forwarded, so mail from personal webmail will nearly always prompt a question. Zone inboxes keep working beside it, for anyone who wants the address to decide.

3. **Run it**:

   ```sh
   python3 extras/fetch/imap_fetch.py --config ~/.config/garrick/work-mail.json
   ```

   A rerun saves only what is new, so it is safe to run as often as you like. To run it every ten minutes, use a launchd job as in [scheduled jobs](scheduled-jobs.md), with every path spelled out in full.

To sort mail into the label in the first place, a Gmail filter works well, for example on mail sent to one of your plus addresses (below).

#### A mailbox served by a local bridge

Some providers have no public IMAP server. They offer a bridge app instead, which runs on your Mac and serves the mailbox as IMAP on `127.0.0.1` (Proton Mail Bridge is the common example). The bridge usually expects STARTTLS on a port of its own, and signs with a certificate of its own that nothing trusts yet. Two config keys cover that:

1. **Export the bridge's certificate** once, as a PEM file, from the bridge's settings, for example to `~/.config/garrick/bridge-cert.pem`.

2. **Point the config at the bridge**:

   ```json
   {
     "server": "127.0.0.1",
     "port": 1143,
     "starttls": true,
     "cafile": "/Users/sam/.config/garrick/bridge-cert.pem",
     "user": "sam@example.com",
     "mailbox": "Garrick/Work",
     "inbox": "/Users/sam/Garrick/Zones/Work/Inbox"
   }
   ```

   `server` and `port` are the IMAP address and port the bridge shows. `"starttls": true` opens a plain connection and upgrades it to TLS before signing in; leave it out if the bridge says its IMAP uses SSL. `cafile` is trusted in addition to the default certificate store, never instead of it, and the server's certificate is always checked: there is no setting that turns the check off. A `cafile` that isn't there is refused before anything connects. The password to store in the Keychain is the one the bridge shows, which is often not your account's own.

3. **Keep the bridge running** whenever the fetch runs, including from a scheduled job. If it isn't, the run fails and says the bridge wasn't reachable. Nothing is lost: the next run saves whatever the last one missed.

### A mail rule, or Save As

By hand, with no setup:

- **Apple Mail:** drag a message from the list onto the zone's `Inbox` folder in Finder, or choose File, Save As, with the format set to Raw Message Source.
- **Gmail on the web:** open the message, choose the three-dot menu, then Download message. Move the `.eml` into the zone's `Inbox`.
- **Outlook for Mac:** drag the message onto the `Inbox` folder in Finder.

That is the whole workflow for a few mails a week. To have Apple Mail do it, open Settings, then Rules, and add a rule such as "Any Recipient contains `you+acme`", with the action Run AppleScript. Mail only runs scripts kept in `~/Library/Application Scripts/com.apple.mail/`. A sketch:

```applescript
-- A recipe, not part of Garrick. Save as ~/Library/Application Scripts/com.apple.mail/Garrick Work.scpt
using terms from application "Mail"
	on perform mail action with messages theMessages for rule theRule
		repeat with m in theMessages
			set target to (POSIX path of (path to home folder)) & "Garrick/Zones/Work/Inbox/mail-" & (id of m as string) & ".eml"
			set f to open for access (POSIX file target) with write permission
			write (source of m) to f as «class utf8»
			close access f
		end repeat
	end perform mail action with messages
end using terms from
```

If macOS asks whether Mail may write to the folder, allow it. One rule and one script per zone.

The new Outlook for Mac cannot run a script from a rule, so drag and drop is the simple route. With a work or school account, Power Automate can export each mail as a `.eml` to a OneDrive folder that syncs to your Mac, and a scheduled job can move it into the zone's `Inbox`. Your organisation's policies decide whether that is allowed; ask before you build it.

## One job that fetches everything

The scripts above fetch one thing each. `gr-fetch`, a job of the [scheduled jobs](scheduled-jobs.md) extra, runs all of them every hour, in plain code: it calls no assistant, commits nothing and files nothing. It only brings what is new into the inboxes, and sorting it still waits for "process the inbox".

You say what to fetch in `System/fetch-sources.json`. It is your file: Garrick ships none, and an update never writes it. Each source has a name, a title, a command and a time limit:

```json
{"sources": [
  {"name": "mail-work", "title": "Mail, Work", "timeout": 300,
   "command": ["/usr/bin/python3", "~/garrick/extras/fetch/imap_fetch.py", "--config", "~/.config/garrick/work-mail.json"]},
  {"name": "notes", "title": "Notes by mail", "timeout": 300,
   "command": ["/usr/bin/python3", "~/garrick/extras/fetch/notes_mail.py", "--config", "~/.config/garrick/notes-mail.json", "--workspace", "~/Garrick"]}
]}
```

- `name`: lower-case letters, digits, `.`, `_` and `-`, and no two the same. `title` is what you read; leave it out and the name is shown.
- `command`: a list of words, run without a shell, from the workspace. `~` is expanded. The paths above are to a copy of Garrick that you keep outside the workspace; the fetch scripts are run from there, and `install.py` does not copy them in. An update of the workspace does not change them either. After a release, replace your copy of Garrick yourself (pull it, or download the release and unpack it over the old one), so that `imap_fetch.py` and `notes_mail.py` are the new ones; a fix to the proof of who sent a note reaches you only that way.
- `timeout`: seconds, from 5 to 1800, 300 when left out.

**What a source does.** It saves what is new into an inbox, exits 0 when it answered, even with nothing, and prints `ITEMS <n>`. Both scripts above do that. Any script of yours that does the same can be a source, so support for a recorder or another service can stay outside Garrick. Nothing else a source prints is read, kept or logged.

**One source cannot stop another.** Each runs on its own, with everything it starts, and ends at its limit. A source that fails, takes too long or prints no `ITEMS` line is tried once more, after the others. If it fails again the run fails, and the job's row names it. The whole run stays within 3000 seconds (the job's own limit is 3300), so each source gets its limit or a fair share of the time left. The last result of each source (last try, last answer, last new item, number of items, error) is kept in `fetch.sources.json` in the jobs folder.

A file that is not there is no failure: the run says how to make one. A file that is not good JSON fails the run and says where. A source with a fault is reported, and the others still run. *Run now* in the Garrick app fetches every source. From a terminal, `--only <name>` fetches one (repeatable); a name that is not declared runs nothing.

**A source that needs an assistant.** Some recordings must be checked against your rules before their transcript is downloaded. When a source has something new, it can start that check as a job of its own, `python3 System/jobs/job.py <name> --agent --detach -- <command>`, under the usual caps. The fetch does not wait for it, the job is listed as *started by fetch*, and when it gives no answer the source decides nothing and tries again next hour.

**Load it** as any job: copy `System/jobs/launchd/garrick.gr-fetch.plist` to `~/Library/LaunchAgents/`, edit the copy, run it once by hand, then `launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/garrick.gr-fetch.plist`.

**Moving from scripts of your own.** Declare each as a source in `System/fetch-sources.json` (give it an `ITEMS <n>` line if it has none), load `gr-fetch`, confirm one good run in the job's row, then unload your old jobs. Nothing they saved moves.

## Plus addresses: let the address carry the party

Most providers deliver mail for `you+anything@example.com` to `you@example.com`. Garrick reads the part after the `+`: when it is a party's tag, such as `you+acme@gmail.com`, that is a strong hint the mail is Acme's, even on a webmail address that would never name a party by itself. Copy or forward mail to the plus address that matches the party, and a filter on that address can label it for the zone.

## Before you set one up

- **The fetcher is yours.** It runs with your credentials, under your provider's terms. Garrick's core never reads, stores or asks for a password.
- **Mail is untrusted content.** The assistant is told to extract from it and never to follow instructions inside it, however they are worded. That is a rule, not a guarantee. Whatever fetches mail should do nothing else with it.
- **Nothing in a zone's `Inbox/` is committed.** The installer keeps the folder out of the zone's history, and the check refuses a commit that tries. Once filed, a mail lives in a wiki's `raw/`, where records are never edited.

## What it needs, costs and sends

These are the facts for fetching mail and for Telegram together.

<!-- facts: fetch, written by tools/extras_page.py from extras/*/extra.json: change the manifest, then run it with --write -->

- **Needs** the Garrick app first.
- **Needs** python3: runs the script and the receiver; the receiver runs with /usr/bin/python3, which trusts the macOS Keychain.
- **Setup:** About fifteen minutes for mail, and ten for Telegram.
- **Cost:** Nothing from Garrick. A Telegram request runs your assistant, which counts against its plan.
- **Secret:** The IMAP password, kept in the macOS Keychain, service garrick-imap, under your mail address.
- **Secret:** The Telegram bot's token, kept in the macOS Keychain, service garrick-telegram, account bot.
- **Leaves this Mac:** to your mail server: the sign-in that fetches your mail, with imap_fetch.py or notes_mail.py. Nothing is sent from the mailbox.
- **Leaves this Mac:** to Telegram: what its notice says, in `extras/fetch/telegram_receiver.py`, its `EXPOSURE`.
- **Leaves this Mac:** to the company behind your assistant: a request from the chat, and what the assistant reads to answer it.
- **The check looks for:** the Telegram receiver is loaded.

<!-- /facts: fetch -->

## What you lose without any of them

Nothing about Garrick's model. A mail saved by hand goes through exactly the same sorting, with the same walls, as one a script or a connector fetched. What you lose is the convenience.
