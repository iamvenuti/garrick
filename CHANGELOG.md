# Changelog

What changed in each release. Dates are when the release was tagged. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow [semantic versioning](https://semver.org/). Releases before 0.96.0 are in [CHANGELOG-older.md](https://github.com/iamvenuti/garrick/blob/main/CHANGELOG-older.md).

## [Unreleased]

## [0.116.0] - 2026-12-31

There is less to read and decide. Settings shows the few things a person changes, and folds the rest. Keeping zones apart when your assistant reads is one switch, and it now lets ordinary work through, so it can stay on. The interview asks three questions, the Status tab opens with only what needs attention, and the long pages of the documentation are short ones.

**What to do once, after the update.** Nothing. If you use a phone with Garrick, the *Pause* button of Remote access is gone: *Turn off* does its work, and *Turn on* brings your connections back. If you liked the full Status tab, tick *Show everything* on it.

### Added

- *Keep zones apart when reading* in Settings, *Walls*, replaces the read guard's page (#1070). It is Off or On. On, your assistant can't open notes or mail from another walled zone, and *What was stopped* counts what it held back in the last seven days without naming a file. It narrows the gap and does not close it: a program your assistant runs can still read a file. Garrick knows the common mail, calendar and chat services, and asks you about one only when it doesn't. A guard on *Watch* stays as it was, as a trial, until you turn it on or off. Codex does not check mail or calendar results, and the page says so. See [The read guard](docs/read-guard.md).
- Where a setting differs from Garrick's default, Settings says so and offers to put the default back (#1072). It doesn't offer this where the default would let Garrick do or spend more than you chose.
- The documentation has [an index](docs/reference.md), which your assistant opens first when you ask it something about Garrick (#1067).

### Changed

- The read guard lets ordinary work through when it is on: moving around the project, listing and searching its files, running Garrick's own tools, and git in your zone. Before, it stopped many commands that never left the zone. A listing of the Meetings wiki, and a commit there, are still stopped from inside a project.
- Every section of Settings but *Walls* keeps in front what people change, and has the rest under *More choices* (#1072). That line names what in it differs from the default. A change saves its own row and nothing else. Nothing you chose before is changed.
- In Remote access, a switch shows one sentence on what it gives away. The whole warning opens when you tick it, and nothing is on until you choose *Turn on* (#1072). A connection's card names the zones it reaches. *Pause* is gone; a workspace that is paused now stays paused until you choose *Resume* or *Turn off*.
- The Status tab shows only what needs attention (#1074). When nothing does, it says "All good." and when Garrick last looked. When Garrick can't tell, for example on a laptop copy, it says that instead. *Show everything* brings all the cards back, and stays on.
- The interview asks what you do, whose information must stay out of your other work, and what you owe next (#1073). When two clients could end up in one zone, it asks about them by name. Every new zone is walled unless you name it as open, and a second job, board seat or business always gets a zone of its own. The short way through setup now follows the same rule: a new client is offered a walled zone when another is already there.
- "What else can Garrick do" answers with one list, and you pick from it (#1073). What you leave alone is not asked about again.
- The five longest pages of the documentation are now short pages with less than half the words, and there are new pages on [what to say](docs/use/say.md), [scheduled jobs](docs/use/jobs.md) and [your phone](docs/use/phone.md) (#1067). Old links still work. Releases before 0.96.0 are in [CHANGELOG-older.md](https://github.com/iamvenuti/garrick/blob/main/CHANGELOG-older.md).

### Fixed

- In Remote access, unticking *Write* and then *Read* quickly could turn *Write* back on.
- A settings file that Garrick can't read is never written over. Every change is refused until the file is repaired.
- A project whose rows the interview or "fill in my resume points" filled in no longer counts as wrapped in *Start here*.

## [0.115.0] - 2026-12-31

You can now install Garrick by pasting one line into Terminal. It checks for git and Python, downloads the newest release and starts the installer. When the app opens, *Start here* begins with a button that starts the setup in Claude or Codex. The README and the first pages of the documentation are shorter.

**What to do once, after the update.** Nothing. The one-line command is for a new install; to update, say "update Garrick" as before.

### Added

- One command installs Garrick (#1065). It says what it will do and waits for Return. If Apple's command line tools are missing, it opens Apple's window for them and waits. It never uses `sudo`, and it leaves a folder that already holds something as it is. The ZIP still works. See [Desktop first steps](docs/first-steps.md).
- *Start here* in the app opens with **Set up Garrick** until the setup is done (#1065). The button starts a new session in your Garrick folder, in Claude or Codex, with the words typed in, and you press Enter to send them. *Copy* is beside it for an assistant in Terminal. With neither app on your Mac, the line links to both downloads.
- [The commands it asks to approve](docs/approvals.md) has a page of its own.

### Changed

- The README is about a third shorter, and a short animation of *Resume* stands above *Why Garrick* (#1062, #1066). The documentation has a [front page](docs/README.md) in the same order as the Guide in the app. The demo, the worked example, the wall exercise and the guided session are together in [Other ways in](docs/other-ways.md). What each extra needs, costs and sends is on that extra's page. Old links to the pages that moved still work.
- Garrick no longer presents Obsidian as part of it (#1063). Setup doesn't ask about it, and its page is gone from the documentation. Your notes are still plain Markdown files, so a vault you open on them keeps working, and an update leaves its settings alone.

### Fixed

- When you start a session on a file from Finder and its cmux tab can't take the file, Garrick's window now comes to the front with the reason (#1064). Before, the window stayed behind cmux.
- When Claude does not start, *Resume* copies the words before it says that they are on the clipboard. It said so before without copying them.

## [0.114.0] - 2026-12-30

Garrick's menu in Finder now shows on files, so you can right-click a PDF in a project and start a session on it. The Status tab says when Garrick runs no backup and no nightly check. If you keep Garrick on two computers, the second one brings its band up to date after an update on the first.

**What to do once, after the update.** Nothing on one computer. On a second one, open Garrick there once the files have synced: from this release on, an update records which computer ran it, and the band follows from that.

### Added

- Right-click a file inside a project or a thread and Finder offers *Garrick*, as it does on a folder (#1055). The session opens the work, is told which file you chose, and asks what to do with it before it changes anything. Several files of one thread open that thread once, and five items is still the limit. In cmux, a tab that is in the middle of a turn, is waiting on a question or has text in its prompt box gets nothing, and Garrick says why the file was not passed on. See [Finder](docs/app/menu-bar.md#finder).
- The *Scheduled jobs* card on the Status tab says when Garrick runs no backup or no nightly check on this Mac, that both are optional, and what to say to add them (#1057). *Not now* hides it for good. A laptop copy never shows it.
- *Why Garrick* has a short section on where Garrick came from.

### Changed

- "Set up scheduled jobs", "set up a backup" and "add an extra" now start the setup skill, which knows where the job files are on an ordinary install (#1057). Before it offers the backup, it looks for a git remote. With none, it tells you that the backup stays on this Mac until you add one.
- The band's line about being out of date is shorter, and names the button that fixes it: *Update the band*, in Settings, *About* (#1056).

### Fixed

- After an update on a home server, the band on a laptop copy stayed on the old release and said so in every session (#1056). The Garrick app on the laptop now updates it, at launch or at *Refresh*, once the sync has finished. It tries once for each release. A band whose files you changed stays as it is.
- The check no longer reports a path on a remote drive, such as `team-share:Shared Projects/…`, as a path in another zone, or a folder whose name only ends as a zone's does (#945). This holds for a path in backticks or in a link. Where the form leaves a doubt, the check still reports it: without the drive's name, `Shared Projects/Acme` is reported when the other zone has a project called Acme.

## [0.113.0] - 2026-12-29

A new user now gets from the download to a finished day without a stop on the way. The installer asks three questions and opens the app, the first task ends in a brief, "wrap it" asks for no approval of a command, and the next morning "open" picks the work up again. A chat on your phone can also give work to a Codex session, and Garrick can tell a fact that changed from one that was wrong.

**What to do once, after the update.** If you use Claude Code, the update allows three more of Garrick's own commands, so that wrapping and opening a thread run them without a question. It does this only where your earlier yes to Garrick's commands still stands unchanged, and its report names them. Codex sessions from a phone are off until you turn them on: open Settings, *Remote access*, and turn on *May give work to a Codex session on this Mac* on the card of each connection that may do it.

### Added

- The installer builds the Garrick app and opens it when you run it yourself in a terminal (#1044). The app adds Garrick to Finder's right-click menu, and the installer says how to turn that off. It leaves an app that belongs to another workspace alone, and "set up Garrick" offers to change it.
- A chat can give work to a Codex session on your Mac, as it can to Claude Code since 0.112.0 (#1018). It has a switch of its own. The session works inside Codex's sandbox. A command that only reads what the session may read runs without a question; anything that needs to leave the sandbox waits for your yes in Telegram or at the Mac. A Codex session has no connectors and no web search, and its commands reach no network, even after a yes. It can read this Mac's own settings files, such as its name, its network setup and the list of its apps. [Give a session work from the chat](docs/extras/remote-access.md#give-a-session-work-from-the-chat) has the rest.
- "X changed to Y", or "since 1 March it's Y", for a value that was right until then (#760). Every live file gets the new value, and one note keeps the earlier one with its day. Pages from before that day stay as they are. "That's wrong, it's Y" still works as before. See [A value that changed](docs/commands.md#a-value-that-changed).
- A page called *Why Garrick* comes first in the Guide, and *Other ways in* holds the install routes that used to crowd the README (#1045).

### Changed

- The installer asks your name, one permission, and whether to go ahead (#1044). It no longer asks about folders, zones, clients and what you do. The last question says where Garrick goes and which zones it makes, and any answer but yes or no lets you change them.
- "Set up Garrick" asks one thing, whether you will mostly type, dictate or talk, and then offers to start your first piece of work. The rest is there when you say "what else can Garrick do" (#1044).
- *Start here* in the app has a fifth step, the brief, which is made from the conversation you just filed (#1045).
- The instructions your assistant reads for a wrap, a checkpoint, filing and the inbox are shorter (#1046). A plain wrap reads about 9,300 tokens of them, down from 11,300, and a checkpoint about 4,750. No rule was dropped.
- The app's helper does less (#1047). While a program keeps writing a file that is not a note, such as a log in a zone, the helper uses about 0.2% of one processor core; it was 10.8%. For a note saved every second it is about 6%, down from about 11%.

### Fixed

- "Wrap it" no longer asks to run a command on a default install (#1041). The assistant writes the words of a wrap to a small file first, and Claude Code asks about that when the session does not accept edits. [Your first steps](docs/first-steps.md) says where to choose *Accept edits*.
- A wrap that starts in the folder of a walled zone is refused when it names another zone. Start it from the workspace's own folder, or in that zone.
- Ask works after a default install, without the scheduled jobs extra (#1042). While it is on, the app keeps one session of your assistant ready in the background, and what you ask for can change your notes. Settings, *Ask*, has the switch and says how much it may do. Where Ask cannot run, because there is no assistant or a file of its own is missing, it is off and says why.
- Setup always ends with a piece of work to open, also when you named a client (#1043).

## [0.112.0] - 2026-12-29

A chat on your phone can now give work to a Claude Code session on your Mac and read you the answer. What the session wants to do waits for your yes, unless it only reads or searches the web. You can also ask what an open session is doing, and get your to-dos without the next actions mixed in.

**What to do once, after the update.** Giving work to a session is off until you turn it on. Open Settings, *Remote access*, and turn on *May give work to a Claude Code session on this Mac* on the card of each connection that may do it. Then refresh the connector in your assistant's app and start a new chat. Pair Telegram and turn on *Tell my phone* if you want to answer away from the Mac: without them, a yes to a command can be given only at the Mac. That needs the new Garrick app. The update quits and opens the app by itself when it can. If its report asks you to, or you updated with the button in the app, quit Garrick and open it again once.

### Added

- A chat can give work to a Claude Code session on your Mac (#1018). You say what you want done, the assistant reads your words back, and after your yes the session does it with your rules, your skills and your connectors. The chat gets the answer, and you can go on in the same session, stop it or end it. This needs Claude Code, and a connection that may write. The session is seen only in the chat, not in the Claude app. The connection's card in Settings counts it and can end it, and *Pause* or *Turn off* stops its work.
- Each action of such a session is checked by Garrick, whatever your Claude Code settings allow. Reading in its zone, in Knowledge and in the Meetings pages the walls allow runs without a question, and so does a short plain web search, whose words go to the search service. A new or changed note waits for your yes, and a yes in the chat is enough. Everything else, such as a deletion, any command that does more than look or the use of a connector, needs your yes in Telegram or at the Mac: a reply to the message that shows the exact action, or the button in the Ask box. A file of another walled zone is refused by its path, whoever says yes, but a command you say yes to can still reach one, so read it first. After 15 minutes with no answer, the action does not run.
- Garrick copies the zone before each prompt and keeps what the session changed or removed for seven days. [Two commands](docs/commands.md#put-back-a-file-that-a-session-changed) list the copies and put one file back. A mail that was sent cannot be put back, and Garrick cannot see what a script does once you let it run. [Give a session work from the chat](docs/extras/remote-access.md#give-a-session-work-from-the-chat) says what this protects and what it does not.
- "What is my session doing?" gets an answer for a session that a chat opened (#1034): working, waiting for you, or finished, with the last thing it did and when. Where the notices for a waiting session are not set up, the answer says that it may not see a permission prompt.

### Changed

- "What are my to-dos?" in a remote chat lists only the lines of your Todo lists, and "what are the next actions?" only the next actions of your threads (#1035). A to-do can be ticked by the words the answer gives. Two identical lines cannot be told apart from a chat, so those are marked to be ticked at the Mac.

### Fixed

- When a project's `Notes` folder is a link, an error in a remote chat no longer shows where the link leads.

## [0.111.0] - 2026-12-28

If you keep your workspace on a home server and a laptop, the laptop now tells you when it has had no sign of the server for more than a day. The rest of this release repairs remote access: which files it lets in, where an upload goes, and names in other capitals.

**What to do once, after the update.** Nothing, if you work on one computer. With a home server and a laptop, update the server. The laptop starts to watch after the server's next nightly job or backup has ended and the sync has brought the first sign.

### Added

- A laptop copy says "No sign of the home server since" and the time, once the last sign is more than 26 hours old (#931). You see it in *Waiting on you now*, in `check.py`, and as a notice: one at first, one a day after that, and one when the server is back. The Garrick app sends the notice, so with the app closed none comes until you open it. A sync that has stopped looks the same from the laptop, so look at the server first and then at the sync. For a planned stop you can silence it until a day you choose, and you can change the 26 hours. [One workspace on more than one machine](docs/machines.md#when-the-home-server-goes-quiet) has both commands.

### Changed

- A file sent through an upload link goes to the folder the link named (#1027). If that folder is gone or was replaced by the time the file arrives, nothing is saved, and the page says why. Before, the file could land in another folder of the same project.
- The check on files from a chat refuses more ways of writing a path to a disk, a share or the web, in a workbook's formula and in a CSV (#1026). No program is known to follow the forms it missed before.

### Fixed

- Remote access no longer refuses some harmless files (#1025): a workbook made with openpyxl that has a link to one of its own sheets, a cell that links to a table, and a CSV line of plain words that opens with a hyphen.
- You can name a project or a thread in any capitals in a remote chat, and the note goes to the right one (#1029). Before, the save failed with an error from git and left a file staged. If two names differ only in their capitals, the chat asks which one you mean.
- A connection that still holds two walled zones from Garrick 0.99.0 or earlier reaches neither of them until you turn one on again. For a moment, while the list of zones was being saved, it could seem to hold one (#1028).

## [0.110.0] - 2026-12-27

A chat on your phone now chooses its zone first, and no zone is in a connection unless you turned it on. Files can go in and out of a chat, both wikis can be browsed by name, and "what did you really change?" is answered from Garrick's own record.

**What to do once, after the update.** Start a new chat: one from before the update is told to. Then open Settings, *Remote access*, *What it may reach*, and look at which zones are on. Your connections keep the open zones they reach today, now with a box of their own. Turn off what a connection does not need.

### Added

- A connection can save a whole file, such as an Excel workbook, into a project or a thread (#1017). Word, PowerPoint, PNG, JPG, CSV and plain text work too. A PDF cannot be saved this way yet: put it in the project's folder at the Mac. A file of about 90 KB goes in with the chat's own request; for one of up to 25 MB, ask for an upload link and send it from your phone. It goes to `Deliverables` where there is one, never replaces a file, and is one commit in the zone. Garrick refuses files with macros, scripts, embedded programs or data connections, and files with a link or a formula that leads to a file on a disk or a share. A link to a web page is let through, a formula that fetches from the web is not. That is not a virus scan. The wall check cannot read inside Office files or pictures, so look at such a file at the Mac before you rely on it.
- "Send me that file" gives a link to the original, a PDF included, with its size and SHA-256 (#951). It works for ten minutes and five downloads.
- Files are off for each connection until you turn them on, on its card in Settings. Whoever has a link can use it while it works, and the assistant's provider sees it. A pause, a revoke, or turning off the zone or the files ends every link at once.
- "What is in my library?" and "what is in this project?" get an answer: a chat can browse projects, threads, folders and both wikis by name, twenty lines at a time (#1019). Meetings shows only the pages of the zone the chat works in.
- "What did you really change?" lists the connection's last ten changes in the chat's zone, with when, where, and whether each was saved, undone or not saved (#1020). An assistant can say that it saved something when it sent nothing. This list comes from Garrick's record, which goes back seven days.

### Changed

- No zone is a default in remote access (#1014). Every zone, open or walled, has the same row on a connection, with Read and Write, and all of them are off on a new connection. A new chat works in no zone: it asks which one, and you say it, even when the connection holds only one. Until then it reads only Knowledge and Garrick's docs. A new zone never joins a connection by itself, and an open zone that becomes walled goes off until you turn it on again. A connection that only reads still reads all its zones at once.
- "Add a to-do" and "make a note" are told apart in what the assistant is told, and the answer says which one it saved and where (#1021).

## [0.109.0] - 2026-12-26

You can now correct a note from your phone. Scheduled jobs have readable names in macOS's Login Items, an update restarts the Telegram service, and Claude Code is asked to save the work of a long session after it compacts the conversation.

### Added

- "Correct that note" works over a remote connection. A note the connection added itself is changed in place. For any other note the assistant makes a draft copy beside it and changes the draft. Your note stays as it is, and it is the one that counts, until you settle the draft at the Mac: on the Context tab, *Drafts to settle* shows what the draft takes out and puts in, with *Replace the original* and *Discard the copy*. Both can be undone. No connection can settle a draft. The note of a thread or a project, `Todo.md`, instruction files, wiki pages and records cannot be copied or changed this way. Garrick keeps its own record of who made which note, starting with this release, so a note you dictated before it can be copied but not changed in place. *Drafts to settle* is in this release's Mac app: build the app after the update to see it (#994).
- After Claude Code compacts a conversation, the session is asked to write a checkpoint, if its thread changed after the last wrap or checkpoint. It works from the summary, and every item stays unconfirmed until you wrap. In eight tries with a real session it wrote the checkpoint seven times. If you already use Garrick's hooks, the update offers this one, and it is added only when you say yes. Garrick knows of no such event in Codex. There, the offer at "open X" still covers a session that ended without a wrap (#932).

### Changed

- Each scheduled job that Garrick ships has its own name in Login Items and in the notice macOS shows, such as *Garrick Fetch* or *Garrick Nightly*. Until now they all showed as *python3*. A job you load from this release's files has its name at once. For a job that is already loaded, the update's full report gives the lines that change it, and the lines to go back, and changes nothing by itself. **Read its warning first:** macOS may ask again for access to a folder, or refuse it. Run the lines while the job is not running, because the first one stops it. A job of your own keeps its name. The scheduled jobs page lists the names, and what stops if you switch one off (#995).
- A slide of a presentation that holds a plain SVG picture can be shown as a picture to a remote chat. If one SVG in the file names something outside itself, or holds a script or anything else Garrick does not know, no slide of that file is shown. Its text can still be read.
- The remote access page no longer lists the saves, the slide pictures and the sessions from a phone as untried. All three were tested on an iPhone.

### Fixed

- An update restarts the Telegram service when it replaced a file the service uses. Before, the service went on with the old code until the next login. The update first waits up to five minutes for a request that is running. If it cannot restart the service, the report gives you the command (#1008).
- Recall keeps the commands of new Codex sessions, with secrets masked. Codex had begun to write them in another form, and Recall kept only the conversation. Sessions already copied are read once more, as long as Codex still has them. A script Recall cannot follow is kept with its strings masked, so a search may not find a command that was put together in a variable. If a script names another walled zone, the session is not copied (#1007).
- Garrick now ends a Claude Code session started from a phone when the small program that ran it has died and you have revoked its connection. It does so when the remote access service starts, or when you open its settings. Before, such a session could go on until another connection asked for something. Garrick stops a process only when it can check that it started it. When it cannot, it stops nothing, and you end the session in the Claude app. The same goes for a session from before this release whose program is gone. Before, a session that Garrick could not check kept one of the three places for good. Now the place is free again after an hour (#984).
- When a wall stops a save and you edit the same note at that moment, the answer gives only the usual sentence about a wall. It could show the check's own line, which names what the wall holds back.
- A long list on the Context tab scrolls. Before, it could make the window taller than the screen.
- Four tests that could fail because of timing, or because of what is installed on the computer, now wait for what they need or bring it themselves (#998).

## [0.108.0] - 2026-12-25

The nightly to-do sweep no longer brings back actions you finished. When you open a thread, Garrick tells you about work a session left without a wrap and offers to save it. The Guide now starts with short pages for everyday use, and a handful of small faults are gone.

### Added

- "Open X" notices work that nobody wrapped. If a session worked on that thread in the last seven days and ended with no wrap or checkpoint after its last change, Garrick says so in one sentence, with the day and the time, and asks if you want a checkpoint from it. Your assistant reads the session only after you say yes. What it takes goes into the thread as a checkpoint: unconfirmed, with the session named in each item, and never into *Resume here* or your to-do list. If you say no, that session is not offered again unless it goes on. This works at the Mac only, for Claude Code and Codex, while the assistant still keeps its record of the session. Your assistant has to look for it: in our tries a small model skipped that step in about half of the opens, and then you hear nothing (#932).
- That offer stops at walls. A script decides before your assistant sees a word. If the session named another walled zone, or a party, a person or a meeting there, or could have read there, you hear once that a wall holds some material back. When in doubt it holds, so a harmless session can be held too. It says nothing about a session that is still running, one a job started, or one too large to look at in time. [Claude Code and Codex](docs/harnesses.md#what-has-been-tested) lists what it does not find.

### Changed

- The first part of the Guide, *Use Garrick*, is now short enough to read: 20 pages, each about a minute, with what you do on each screen and in a normal day, and pictures of the main screens and of how zones, projects and threads fit together. The long text is under *Advanced*, with a page for each screen in place of one page of 53,000 words. An old link to a page still opens it. A link to a section of *Your first session* or *The Garrick App* can open the top of the short page, which leads to the detail.
- *Advanced* opens on a map: a picture of the whole system. Click a part to read about it. Each detailed page about a part shows where it is on the map.
- What only someone changing Garrick's code needs is now in `docs/decisions/` in the repository (#957).
- The Context tab says when a question about one of your wikis changed since the last check: "2 questions changed since the last check." Until now such a question left the tab for up to an hour with no sign. *Check these now* runs the check, and the question comes back when it ends. The number does not count as something that needs you (#947).
- The list of jobs in Status shows each job's title first, with its technical name in the small line below (#992).
- *Leave it as it is* and *Leave it* were one answer with two names. It is *Leave it* everywhere now.
- The changed questions line, the job titles and *Leave it* are in this release's Mac app: build the app after the update to see them.
- The README's video is new: 50 seconds, with the app as it is now. It shows one list of your work, the note a wrap writes, *Resume*, and an action ticked off.

### Fixed

- The nightly to-do sweep no longer puts back actions you ticked days ago. It now gets the lines ticked, expired or retired in the last 14 days, from the list and from its archive, and leaves out an action that matches one, even in other words. An action somebody asks for again after you did it still comes back, and its line starts with "again after" and the date. An action you ticked on the day of its own meeting can come back once this way. A line you ticked without a date gets the date when the nightly run files it, so it stays away too. This check only ever takes out a line the same run added, never one that was already in your list. A wrap and a filed meeting follow the same rule (#993).
- A mail that you file, skip or move in a session closes the question *Process the Inbox* had asked about it. When your answer to such a question leads to another question, the card shows the new one (#991).
- Telegram replies no longer show the `**`, `__` and `#` marks of bold text and headings (#928).
- The drift check refuses a part of an Office file that declares a document type, says that this pair cannot be compared, and goes on with the others. It says the same of a file with a part over 64 MB (#990).
- A full disk no longer cuts short a page that Garrick is rewriting. It puts the old text back if the disk still lets it.
- The nightly sweep's log says how many files besides the to-do list changed while the assistant worked. It does not undo them, because it cannot tell who changed them.
- Two pages of the docs said that only a session opened at the workspace root reads past sessions. A session opened in a zone reads those of its own zone and of open zones, as before.

## [0.107.0] - 2026-12-24

### Added

- At night Garrick tidies small things with your assistant: a note that does not say where it belongs, a link that could mean two pages, and a page that is too long. The assistant only chooses, and a script makes the change and checks that no paragraph is lost. Each fix is one commit. *Tidied for you* lists the newest 40, each with Undo. **This starts by itself after the update if you have the nightly job.** It changes at most 10 pages a night and spends at most 3 dollars, inside the limits all jobs share, and what is left waits for the next night. To turn it off: Settings › Older pages › *Tidy small things by itself*. That switch is in this release's Mac app; until you have built it, put `"tidy": "ask"` in `System/garrick-settings.json` (#970).
- One scheduled job, `gr-fetch`, brings in what is new from every source you declare in `System/fetch-sources.json`: a mailbox, notes you mail to yourself, or a script of your own. It runs each hour and calls no assistant. A source that fails is tried once more and does not stop the others, and the job says which one failed. You load the job yourself; an update never touches your sources file (#976).
- A mail to yourself can be a note. `notes_mail.py` takes it as yours only when the mail server shows that you sent it. Any other mail that carries your address is saved as an ordinary file. Keep that mailbox for mail delivered to it, and never import mail into it (#976).
- `nightly.py --only` runs only the steps you name. A second job, `gr-sessions`, uses it on another computer you work on, so Time and Cost and Recall on that computer have its sessions too. The check warns if you load it beside the nightly job on one computer (#974).

### Changed

- The Context tab asks only what you alone can decide: what crosses a wall, whose something is, which fact is right. What is only untidy stands in one closed line, such as "38 small things Garrick could not tidy", with the reason for each. An older Mac app does not show that line. It counts nowhere as something that needs you. With `tidy` on `ask`, the tab asks as before (#970).
- Garrick asks before it files a mail into Knowledge when its sender, one of its recipients or an address in the header lines of a mail forwarded in it belongs to one of your parties. Every zone can read Knowledge. The scheduled reading job leaves such a mail in the inbox with a question. A newsletter with no such address is still filed with no question.
- The Mac app's helper reads much less when a note changes. On the demo workspace a repeated pass takes about 0.15 seconds of processor time, down from 0.8. The Explore page is written again when you next look at it, and no longer each time a note changes (#938).

### Fixed

- *Process the Inbox* no longer loses a mail when the commit that would file it is refused. The mail goes back to the inbox it came from, and the message counts only what was filed (#975).
- Old `obsidian://` links to any page of either wiki are rewritten. Before, most were left. A relative link now follows its page when the page fades, and again when it comes back (#944).
- A project, a thread or a zone can no longer be called *Claude* or *Agents*. Its note would be a file that assistants read as instructions. The check names a folder that already has one (#982).
- The Office reader refuses a file that declares a document type in any text encoding, UTF-16 included (#983).

## [0.106.0] - 2026-12-24

### Added

- `save`, a tool for an assistant on a remote connection: it saves a note, a to-do change, a park, a wake or a checkpoint in one call instead of three, so a chat that asks before each call asks once. It takes up to ten changes in one zone. All of them are checked before the first one runs, and each has its receipt. A rename and a move still show a preview first (#963).
- A remote chat can list the files of a thread or a project and read their text: PowerPoint with its speaker notes, Word, Excel, PDF, Markdown, text and CSV. It can also show one slide as a picture. It only reads, and the walls are the ones the notes have. A connection you made before this release can do this too, in the zones it already reads. The original file, whole, does not travel yet (#951).
- A Telegram message when a session waits for you and you are away. If the Mac is locked, or has had no input for five minutes, the paired chat gets one message with a link that starts a voice conversation with Claude on your iPhone. It is off until you turn it on in Settings, it needs *A session needs me* on and Garrick open, quiet hours apply, and it never says what a note holds. The Telegram page says how to make the shortcut it needs (#966).
- A remote chat can start a Claude Code session in one zone, on the Mac that serves remote access, and you pick it up in the Claude app. Turn it on in Settings, for each connection. The chat shows you the zone, the folder and the Mac first, and Garrick cannot check that it was you who said yes. The session does nothing until you write to it. What your Claude Code settings allow runs without asking, and the zone's folder is where it starts, not a wall. Three can be open at once, and you can end them from the chat or in Settings (#952).

### Changed

- Your to-do list gets fewer lines. The nightly sweep reads your meetings only and no longer copies each thread's next action, which stays in the thread. A line is something only you can do, or something a named person is waiting for. A line reworded by a wrap or in the app keeps its first date, so it still expires on time; one you edit by hand starts its 14 days again. Lines a wrap adds follow the same rules as the rest. Lines already on your list stay as they are (#939).
- The nightly sweep makes no assistant call when no meeting is new or changed. *What's open* gives the assistant the lines it needs, so it no longer opens each note (#940).
- The `meetings`, `todo` and `intake` skills are split, as `threads` is: your assistant reads a short core and then only the procedure it needs. Filing one mail used to load the instructions for briefings and for the wiki's upkeep too. Every rule about walls stays in the core. If you have changed one of these three files, the update may leave Garrick's version beside yours as a `.new` (#941).
- Remote access is no longer a preview. It stays off until you turn it on (#968).
- The README and the introduction deck start from the written state of each piece of work: where it stands, what comes next and who it's waiting on. The README's *What Garrick keeps for you* now has four parts: your meetings and reading, how the record stays usable, walls, and asking from your phone. The deck loses one slide and has 12.

### Fixed

- The Context tab no longer stays blank. When it has no list, it says why in one sentence and has one button: *Look now*, *Look again* or *Try again*. *Nothing needs you* gives the day of the last look. It lists what needs you in the places Garrick has looked at and names the others. A nightly run that names every zone and both wikis now counts as a look at the whole workspace. Before, it did not, and the tab went blank after a week (#969).
- A remote `prepare` refuses a date that does not exist, and a to-do line that is not on the list. Before, it accepted them and the change failed later (#963).
- The nightly answers step no longer drops the reason it is holding a question when no call ran for that place. A long question behind a slow one now gets its turn on the next night.

## [0.105.0] - 2026-12-23

### Added

- The Overview of a new workspace has a first steps card: ask for something you need, give Garrick one conversation, save where you stand, and come back to it. The first three have the words to say, with *Copy*, the fourth names the button to press, and each links to its place in the Guide. A step ticks itself when the workspace shows it is done, and the worked example does not count. The card goes when all four are done or when you close it, and Settings can bring it back. A workspace that already has saved work never shows it (#959).

### Changed

- After an update, Garrick says "Garrick is now 0.105.0." and then lists only what you have to do, one short line each. If there is nothing to do, it says "All good." The rest is under *Details*. Settings › About keeps the full report of the last update, also after a restart, and `python3 System/tools/release.py update --details` prints it again. When you update from the 0.104.0 app you still see the old report; the new one starts with the update after that (#955).
- An update merges a file that you and Garrick both changed, such as a skill, a doc or a template, as long as the changes do not overlap. The merge is a commit of its own, so `git revert` on that commit gives you back your file and the `.new` beside it. Overlapping changes still wait for you as a `.new`. So do programs (every Python file), hooks, the remote access files, files with changes you have not committed, and a file whose earlier update you took back. A merge can read correctly and still be wrong: *Details* names each merged file and its commit, and the 0.104.0 app names the files in its own report (#956).
- The Guide has two parts. *Use Garrick* is open and holds what you do in the app or say to your assistant. *Advanced* is folded and holds the add-ons, setup, the command line and how Garrick works. Search covers both and lists *Use Garrick* first, and the example is now under *Start here* (#957).
- *When something fails* is a page of its own. The architecture page no longer carries the app's internal documents: they moved to `docs/decisions/` in the repository, and each old heading says where its text went (#957).
- A release's macOS tests can run on the maintainer's own Mac, so they no longer wait for GitHub's macOS machines. Branch pull requests run on Linux only, and their summary names what is left for the release. The workflow that reruns a job without a runner now covers the acceptance run and the wall comparison too (#954).

### Fixed

- *Try it safely* said that the installer changes nothing outside the workspace. It can: with Claude Code or cmux on your Mac, it adds the Garrick band or the sidebar. The page now says what is changed and when, where the backup is, how to turn each part off, and how to install without them (#958).
- The update no longer says that the kept hooks were not copied when the same update had just replaced them. When they do differ, Settings › About has a button that copies them (#955).
- A git worktree inside a zone is no longer reported as a repository the update skipped when its main repository runs this workspace's wall check. When it does not, nothing checks the worktree's commits, and the update says so (#955).

## [0.104.0] - 2026-12-23

### Fixed

- A second computer no longer keeps running an old Garrick.app after an update on the other one. The app now records which version of its code it was built from. When you start it or press *Refresh*, it compares that record with the code in `System/status/app/`. If the code is newer and the last update recorded that same code (so the sync has finished), the app rebuilds itself and reopens. If the sync has not finished, or the app cannot build, it shows one line with the command to run. `check.py` reports the same mismatch. `docs/machines.md` says what the laptop does after an update on the server (#933).
- A CI job that never got a runner is now rerun automatically. The old rerun job never fired, because GitHub marks such a job cancelled, not failed. A separate workflow now watches each test run and reruns it up to three times, and only when every job that failed or was cancelled never got a runner (#943).
- The read guard has its own deadline, so a slow guard no longer holds up your reads. In watch mode a call waits at most about one second, and then goes through. With the guard on, a read goes through at four seconds, and a mail or calendar result is removed. Either way the log says `timed out`. Settings › Walls shows how many calls the guard gave up on in the last seven days, when there were any (#919).
- `check.py`'s warning about an `obsidian://` link now puts the link text in a code span, so a note that quotes the warning, such as a saved health report, is no longer flagged for it. Reports saved before this release keep the old wording: move them to an `archive/` folder, or put the text in code quotes. Nurture still rewrites the link from a report in either form (#937).
- The message about the dictation key names the permission as your macOS names it: *System & App Protection Override* on macOS 27.3, *Accessibility* on other versions, until someone checks them. The message has a button that opens System Settings at the right pane (#946).
- Every page of the Guide opens again. Since 0.95.0, when the Guide moved to a window of its own, a click on a page or a heading in its contents did nothing, and only the page it opened on could be read. The Guide also has *Back* and *Forward* now (`⌘[` and `⌘]`), links to the page before and the page after, and a search that reads the text as well as the titles.
- The Guide's contents have a section *Every day*, second in the list, with the Garrick App's own page, the commands, updating and using more than one Mac. The App's page was the twelfth under *Extras*.

### Changed

- Most of the test suite now runs on Linux in CI, and only the modules that need a Mac run on macOS. A full run asks for four macOS runners instead of ten. Every module still runs on every full run, and the required checks keep their names (#943).
- The read guard and the parked-thread hint start faster. The library loads its mail modules only when it reads mail, and the hint loads the library only when it has to rebuild its cache (#942).
- In Settings, the related-notes switch is drawn grey when Garrick cannot read your settings file, so it no longer looks like you can turn it on. The Remote access section and its page say "Use a separate chat for each zone." as the notice for a second zone does.

## [0.103.0] - 2026-12-22

### Fixed

- The nightly answers step no longer starts a call it has no time to finish. A call starts only when it would get at least 240 seconds, and at least as long as the longest call of that night. Otherwise the answer waits for the next night. The summary says how many went in and how many wait, and the job ends without an error or an alert. A call stopped at the limit counts towards "too long" only when it had the step's full time. The step now has 600 seconds, taken from nurture's, so two ordinary answers fit, and the night as a whole takes no longer (#926).
- A shortcut field in Settings now shows that it is recording: it reads "Press keys…" inside an accent ring. Escape or a click elsewhere puts the stored shortcut back. An empty field reads "Click, then press keys".
- Related notes never hold up the opening of a thread. If the search index is missing or out of date, the open ends with no related notes, and they come back once the index is rebuilt. A note that changed since the last build is left out.

### Added

- Garrick now keeps a list of what it promises not to break without notice: tool commands and flags, the frontmatter keys the tools read, the skills' trigger phrases, the shape of Recall's results and the remote tools. A test fails when an item disappears or changes without a deprecation entry, and a deprecated item keeps working, with a warning, for at least one release. After an update, ask your assistant "what changed for me?" and it names the items you rely on that changed. `docs/updating.md` states the promise (#873).

### Changed

- When Garrick cannot read `System/garrick-settings.json`, the related-notes row in Settings says so, instead of asking you to update the workspace. The reason for a switch now sits under the switch, and a dimmed tick is easier to read in dark mode.
- The notice for a second walled zone says "start a new chat" once.
- The README opens with *Why Garrick*: one list of all your work, notes you can read and correct, and a record that is yours. It no longer compares Garrick with your assistant's memory, and it says what Garrick asks of you. *Who it's for* comes before the ways to start.
- The introduction deck describes *Resume*, the Garrick app, Ask and the wall check as they work now.
- The adoption ladder puts the Garrick App at level 1, where setup offers it, and names remote access at level 4. The picture of two graphs and a tree no longer promises that you never set up the same context twice.

## [0.102.0] - 2026-12-21

### Fixed

- A click on a shortcut field in Settings now starts recording. You can set the shortcut for the menu (*Opening work*), the Ask box and the dictation app (*Ask*). Before, a click did nothing, so no shortcut could be set (#921).

### Added

- ChatGPT on the web can sign in to remote access with the pairing code, as Claude does. Garrick accepts only ChatGPT's published sign-in document with its one return address, as a public client with no secret. The tests use a stand-in; nobody has tried it with the real ChatGPT yet. The Remote access page lists what is not verified and gives a hand check to do first (#915).
- When you open a thread, your assistant can end with up to three related notes, each with its zone or Knowledge. By voice it gives the count first and reads the titles only if you say yes. It writes nothing into a note. It is on by default. To switch it off, clear *Suggest related notes when I open a thread* in Settings › Older pages › More choices, or set `"related": false` under `"memory"` in `System/garrick-settings.json` (#871).

### Changed

- Claude signs in from the same documents and return addresses as in 0.100.0, apps on this computer included.
- When Garrick refuses a sign-in, the browser shows a short page in plain words instead of a line of JSON. The service log records one fixed word for the cause, at most once an hour per cause.
- The notice for a second walled zone says that chats already open lose their handle. The assistant can ask for a new one in the same chat, so start a new chat yourself.
- A connection's card in Settings says where its sign-in returned, such as "Signed in from chatgpt.com". It no longer says "You signed in for".

## [0.101.0] - 2026-12-21

### Added

- Ask your assistant to turn on *Time and cost per thread* to see recorded work over the last 30 days and its cost at list price on each row of *Your work*. The row also shows any findings from its last check (#877).

### Changed

- About explains when the older app is still running, why an update left a modified band alone, and what each extra sends. The Context queue makes the other answers and the keys easier to find.

## [0.100.0] - 2026-12-20

### Added

- One remote connection can now read and write in every walled zone you turn on for it. You turn on each zone by name at the Mac, after its own notice, with Read and Write as separate choices. Each chat works in one walled zone at a time. A call that names another one is refused until the chat changes zone, which the assistant can do when you ask. You no longer need a second connection, which Claude does not allow at the same address (#908).
- When Garrick.app was updated but the old one still runs, Settings › About says so and offers *Restart* (#906).
- Settings › About has *Update the band* when the Garrick band is older than this Garrick (#898).
- `recall.py related <path or id>` lists the notes that a note links to and the ones that link to it, each with its zone. It follows wikilinks and the `project:`, `party:` and `parties:` lines. A link is kept only when both notes are in your scope (#870).

### Changed

- The notice for a second walled zone says that a chat remembers what it read before a change of zone. It advises a new chat for each zone. The handle helps against honest mistakes; it is not a barrier (#908).
- After an update builds Garrick.app again, it asks the open app to quit and opens the new one. If a question is open in Ask, or a dialog is open, the app stays and the report says what to do. The update never forces it to quit (#906).
- `recall.py stats` also counts the links in your scope, and the ones it dropped, without naming them. The first search after the update builds the index again (#870).
- Some sentences are plainer: what a remote connection signed in for, what each extra sends and to whom, why the number keys are off in the Context queue, and why a choice there is off after it failed. Settings calls the cmux way *Resume in cmux*, as the rows do.

### Fixed

- An update that changes remote access starts its running service again on the new files. A service that is paused or off stays so. Before, the phone kept the old release until you chose *Pause* and then *Resume* (#909).
- An update no longer deletes an older copy of Garrick that holds your changes. It removes a copy it set aside only when every file equals the release it came from. It keeps any other copy and names it in the report (#907).

## [0.99.0] - 2026-12-19

### Added

- Every project and thread row on the Threads card and in Your work has two buttons. *Resume* starts or joins a session in the app you chose; *Open* shows the folder in Finder or the note. Each tooltip names its app (#899).
- Settings › Opening work has two choices, *Resume in* and *Open with*, in place of one default. The choice you had is read in the right one of the two, and nothing is written until you change it (#899).
- The Context queue puts five or more findings of one kind in one zone on one card, with the count, a list to open them one by one, and one choice that hands them all to an assistant session. *Not now* puts off the findings that are there, not later ones. A finding about a wall is never grouped and comes first (#900).
- You can name a remote connection, on the sign-in page or later in Settings. Its card shows the assistant's own name, where the sign-in returns to, when it connected and was last used, and a short id. Your name for it appears in no saved note and no log (#897).

### Changed

- The Threads card shows three levels, each one step further in. Everything but *Resume* and *Open* is under a wrench, with *Delete* last and apart, and the details card lists the same items in the same order (#899).
- The find field on the Threads card has an ✕ while it holds text. The ✕ and Escape both empty it (#899).
- *Revoke* asks first, with the connection's name, and says that every device using that sign-in stops (#897).
- Settings › About is shorter: one line for each extra with the full text under "?", one *Check for updates* row with its schedule, *Check now* and the last answer, and one line when the Garrick band is older than this Garrick. A failed check says what to do next (#898).
- The first button of the New thread, New project, Rename and Move dialogs says *Next*, not *Review* (#893).

### Fixed

- When cmux refuses *Resume*, the app says why and offers *Show me how*, which opens the setup steps. A wrong password and a password file that others can read each have their own message, and Settings › Opening work says when cmux does not let Garrick in (#901).
- A wall finding that the quick check does not list is checked again before the Context queue asks about it. It leaves only when a whole check no longer finds it. If the check cannot settle it, the card says so and offers *Check again* and *Skip* (#900).
- The choices in the Context queue are numbered 1, 2, 3 with no gaps, and the keys pick the number shown (#900).
- The Context queue has the keyboard when the next question comes up, so a number picks an answer and does not land in the text field. If another question comes up while you are typing words, the number keys and Return wait until you click that question or press *Use the keys*, and the card says so (#900).
- The Ask window stays whole on its screen, clear of the Dock. It moves up first; if it is still too tall it is cut to fit and the exchange scrolls (#894).
- *The graph follows the zone you read* works again: opening a folded zone on the Threads card moves Explore's graph to it (#895).
- Settings › Remote access shows the full address to give your assistant, with `/mcp`. You can select it or use *Copy* (#896).
- An update now refreshes a Garrick band that was copied from `main` just after a release. Before, it took that copy for one you had changed and left it (#898).

## [0.98.0] - 2026-12-18

### Added

- `recall.py eval <fixture>` runs a set of questions against the index and reports, per question and in total, the rank of the first expected note and whether it is in the top 5 and the top 10. It writes nothing, and two runs give the same numbers (#868).
- A zone session's searches and reads leave one line each in a log beside the zone's index, ignored by git like the index and trimmed to 90 days; `recall.py eval --log` says how often a search was followed by a read of a top result. A session opened at the workspace root writes no log (#868).
- `recall.py search --pack <chars>` returns, for each hit, the part of its note that answers it: a thread's *Resume here* block, or the short part of a wiki page. All of them fit within the limit (#869).
- Each extra has a manifest, `extras/<name>/extra.json`: what it needs, which secrets it uses and where they are kept, its health checks, its setup time and cost, and what leaves the Mac (#872).
- The setup skill offers the extras in the order they depend on each other, with time and cost. `check.py` runs each installed extra's health checks. Settings › About shows each extra as installed, working or not, and what it sends. `docs/extras/every-extra.md` lists them all.

### Changed

- No command builds `status.html` any more. Install, update, the nightly job, `scaffold.py` and `correct.py` run the background duties and Explore's page instead, and finish sooner.
- The first update to 0.98.0 removes the old `System/generated/status.html` and its `.settle` and `.generation` files once, and says so in one line. `--no-graph` and `--no-cmux` still work: the app passes them to Explore, and the update keeps the file that holds them.
- The update removes an app source that Garrick no longer ships, such as `AppPage.swift` and `AppWebView.swift`, when it is unchanged from a release, and says so. A changed copy stays, marked as yours to keep or delete.
- A search's header gives the newest date among its hits, and a hit on a corrected page carries its `superseded:` line (#869).
- On a machine whose outbox could not be read, the Overview's Todo list is held back as the Todo tab's is: it shows no lines to tick, only why.

### Fixed

- *Commit them* works when the jobs extra is not installed (#880).
- A quit while the app keeps a document no longer leaves a digest that does not match its file.

## [0.97.0] - 2026-12-17

### Changed

- The Mac app's main window has no web page in it any more: every tab, the head, the menus and the badges are drawn by the app from its reader, and the app never builds `status.html`; Explore and the Guide keep their own views, and the head says when it was *Updated*, not *Built*.
- One *Refresh* (⌘R) in the head and the View menu replaces Reload and Rebuild: the reader reads everything again and the background duties run, the tidy-ups with them; Open in Browser, Actual Size and the zoom items are gone.
- The duties keep their times with no page build: at launch, at *Refresh*, every hour, and at once when a zone's outbox changes on a machine with an outbox.
- The Context tab draws its lower part itself: the context lines, *Kept by you* and *Tidied for you*, each with its *Undo*.
- In *Waiting on you now*, *Try again* starts the update and shows its answer in Settings, *Commit them* shows its note with an *Undo*, a drifted file's link opens its project unfolded, and a link to a Status card opens that card.
- The app keeps every view it was sent, so a launch draws the last state at once and the head says it may be old; with nothing kept and no reader, the window says "Garrick cannot read this workspace.", with the reason, *Try again* and *Show the log*.
- A dialog with nothing read yet says "Not read yet. Try again in a moment." and writes nothing.
- Choices made in the old status page are no longer read; an update of a workspace older than 0.96.0 says in one line that they were not carried over.
- Settings says that the time and cost of each thread are recorded and not shown (#877).
- `check.py` names each placeholder in a code span, and a placeholder in a note the person wrote, in a finished install, is a warning that says to put it in backticks if it is quoted; a file the installer or `scaffold.py` writes keeps the error (#875).
- `scaffold.py` refuses to write a note that would keep a placeholder.

### Fixed

- *Resume* when remote access is already on says "Remote access is already on.", and *Pause* when it is already paused says "Remote access is already paused.", both as a success.
- *Waiting on you now* shows the rows of the zone in view when that zone changes.
- The app with the 0.96.0 reader draws without the newer parts, and no longer stops because that reader refuses a list it does not know.
- A settings file with a broken character stops the installer with a sentence instead of a traceback.
- Remote access uses the start-up file when Garrick.app would refuse the path, takes back an approval left waiting, and says when Turn off is not available on macOS 12.
- An update keeps only the last old copy of the kept Garrick.
- `check.py` calls `pluginkit` and `defaults` by their full paths.

## [0.96.0] - 2026-12-16

### Changed

- The band, the Finder menu and the cmux sidebar now come on with every install where Claude Code, the Mac app or cmux is installed, and every update keeps them on; the first update to 0.96.0 turns each one on once, and says so, unless the workspace turned it off (#860, #862).
- To keep one of them off, set `"band"`, `"finder"` or `"cmux-sidebar"` to `false` in `System/garrick-settings.json`, or ask your assistant to turn it off; a Finder menu switched off in System Settings also stays off.
- The Finder menu shows on any folder inside a project or a thread, such as `Sources`, and opens the nearest thread or project above it, which the item names, as in *Open Pricing in Claude* (#861).
- The cmux sidebar names a tab *Project* or *Project / Thread* after the folder its session started in (#862).
- `check.py` warns when one of the three is missing and was not turned off, and the setup skill says they are on and how to turn each off instead of asking.
- In the Mac app, *Waiting on you now* takes its rows from the app's own reader: late jobs, the check's errors, late actions, follow-ups, questions, repositories, a newer release, drifted files and spending; while a page is loaded, its buttons are the page's own.
- The tab badges, the desk's controls and the Todo of a machine with an outbox come from the app's reader too, so *Drop it* works with no page; the Todo badge counts the late actions of the zone the Todo list shows.
- The app's own tab and Settings are always the ones shown, and the page's stored layout, thought, theme and graph setting are read once.

### Fixed

- Remote access starts again after Pause and Resume when Garrick.app's registration does not take: it counts the registration only once the job is loaded, and otherwise starts from the start-up file as before (#863).
- The inboxes' row in *Waiting on you now* shows once, and the graph card loads once for each new Explore page.
- While a page is loaded, the head shows the older of the page's time and the reader's.

[Unreleased]: https://github.com/iamvenuti/garrick/compare/v0.57.0...HEAD
