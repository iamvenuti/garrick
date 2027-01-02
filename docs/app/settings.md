# Settings and notifications, in detail

Settings is where you choose how the app looks, what it tells you about and what Garrick may do by itself. You can leave everything as it is.

## Settings

Press ⌘, or the cog beside the page's name. Settings opens in a window of its own, the Settings window, with a list of its eight sections on the left.

- **Each change is saved as you make it**, and saves its own row and nothing beside it. A number or a time you type is kept when you press Return, leave the field or close the window. A change that Garrick refuses goes back, and the reason stands beside it.
- **What people change most stands in front.** The rest of each section, but for *Walls*, is one press away under *More choices*. Shut, that line names what in it is not Garrick's default, or what is not working.
- **"This differs from Garrick's default."** stands under a row whose saved value is another one, with *Put back the default*. Two kinds of row do not have it:
  - **A row where the default lets Garrick do or spend more than your choice**: the *Ask box* or *Count which cards I open* when you switched it off, *Tidy small things by itself* and *A search also reads dormant pages* when off, and *Answers* and *How far it may go* when yours is lower. Change the row itself.
  - **A row that Garrick compares with no default**: *Resume in*, *Show the menu*, *Open at login*, *Show a number on the Dock icon*, the shortcuts, your phone, *Walls*, *Remote access*, the colours and icons, and this computer's role.
- **"?"** beside a row says more about it.

| Section | In front | Under *More choices* |
|---|---|---|
| *Opening work* | *Resume in*, *Open with*; *Show the menu*, its *Shortcut*, *Open at login*; *Show a number on the Dock icon* | *Show the menu as* (an icon or a panel), *Right-click menu in Finder*, related notes, the assistant in a new cmux tab, *Apps in the menus* |
| *Ask* | *Ask box*, *Shortcut*, *Answers*, *How far it may go*; Telegram; what waits for your yes | How the box closes, dictation |
| *Notifications* | *Tell me when*, *Quiet hours*, your phone | *Morning summary* |
| *Older pages* | Whether old pages leave everyday answers, what is ready to review, *Tidy small things by itself* | After how many months, what keeps a page, waking, the search, the morning line |
| *Walls* | Each zone, walled or open; *Keep zones apart when reading* | It has none |
| *Remote access* | One next step, the address, each connection | Which way your assistant reaches this Mac, *Check the address again* |
| *Look* | Each zone's colour and icon | The graph, its colours, *Reset view* |
| *About* | The version, updates, this computer's role, the links | The count of cards, the report of the last update, the extras |

### Opening work

- **Resume in**: cmux, Codex or Claude, the app that *Resume* opens. Once you choose one, a click on a name in the menu bar opens there too, and so does *Process the Inbox*. Until you choose, it is the first of Claude, Codex and cmux that is ticked and on this Mac.
- **Open with**: Finder or the note, what *Open* shows. Until you choose, the note.
- **Apps in the menus**: a box for each way to open. An app that cannot work here is grey, with the reason. Choosing an app in *Resume in* ticks it. When the app you chose is not ticked later, Settings says which one *Resume* opens in its place. The [Garrick band](../../extras/mods/README.md) in Claude Code follows the same boxes.
- **cmux does not let Garrick in**: a line says so, with *Show me how*, which opens [the setup steps](../extras/cmux.md#the-socket-password). Garrick never sets cmux's password.
- **Suggest related notes when I open a thread**: up to three notes, on until you switch it off.
- **A shortcut**: click its field, then press the keys. Escape puts the old one back.

#### The number on the Dock icon

**Show a number on the Dock icon** is off until you switch it on. The number is one total for the zones you choose. It never says which zone it comes from. When it is on, three choices show under it:

- **What it counts.** *What needs you today*: to-dos that are late or due today, and people whose chase day has come. Or *Every open to-do*, without the lines that wait on someone. A line waits when it has the tag `#waiting` or stands under *Waiting on*. Both count the lines of the [Todo tab](todo.md) and nothing else.
- **Zones.** One box for each, all ticked at first. A zone you add later is counted too.
- **Keep Garrick in the Dock.** When you close the window, the icon goes away and its number with it. Tick this to keep both. A click on the icon opens the window, and *Quit* still quits.

It changes when a line is ticked, added or dated, in the app or in the file, and when the day changes. At zero there is no number. When Garrick cannot be sure, for example because it cannot read a note in one of the zones, it shows none either, and the row says why: "Garrick cannot read the note Acme in Work. There is no number now."

**macOS has to allow the number.** Garrick asks macOS for permission to send notifications and to put a number on its icon: when you switch the number on, and at the next start if it was on already. Once you have answered, macOS does not ask again. If you allowed Garrick's notifications before, it may ask nothing. While the question is open, the row says "Allow Garrick's notifications when macOS asks."

When macOS does not allow it, the row says: "macOS does not let Garrick show a number. Allow it in System Settings, Notifications, Garrick: Badge application icon." To allow it:

1. Open System Settings, then *Notifications*, then *Garrick*.
2. Switch on *Allow notifications*, if it is off.
3. Switch on *Badge application icon*.
4. Go back to Garrick. The row now says the number, and the icon shows it. You do not have to start Garrick again.

A Focus can hide the number on the icon although the row says that it shows.

With the number off, Garrick asks for nothing more than its notices need.

[Opening work](../reference/app-launchers.md) says what each app does when you press it, and [Menu bar, panel and Finder](menu-bar.md) has the menu.

### Ask

The rows of the [Ask box](ask.md#the-ask-box) come first, then those of a [Telegram chat](../extras/telegram.md), when one is connected. While the *Ask box* is on, Garrick keeps an assistant ready, which uses some of your allowance. *Answers* is *Faster*, *Balanced* or *Fuller*. *How far it may go* is *Read*, *Act* or *Full*, and [Channels](../extras/channels.md) says what each may do. With no Telegram chat connected, there is one line, with *Set up Telegram*. *Waiting for your yes* shows only when something waits.

### Older pages

Old pages leave everyday answers when you approve it. Nothing is deleted. [Fading](../reference/fading.md) has the three grades, how age is counted, what keeps a page and what brings it back.

- **Let old pages leave everyday answers** is one switch for both wikis, or one for each while they differ.
- **"4 pages are ready."** stands with *Review them*, which hands "what would fade" to your assistant. It shows you the list and asks. The button moves nothing.
- **Tidy small things by itself** lets Garrick fix, each night, what is only untidy: up to 10 pages and up to 3 dollars. Off, Context asks you instead.
- **Which pages each kind takes** is not on the page. Ask your assistant, for example "let the reports kind also take pages of type briefing".

### Walls

Each zone stands with *Walled* or *Open*. *Change…* hands the switch to your assistant, which asks you before it makes it. *Keep zones apart when reading* is [the read guard](../read-guard.md): off, on, or on trial in a workspace that chose *Watch* before.

### Remote access

A card says "Reaches Acme and Work.", with the zones that are on, or "It reaches no zone yet." with *Choose its zones*. Each of the [four switches](../reference/remote-reach.md#what-else-can-i-let-it-do) on it has one short sentence, and the whole text under "?".

[Set up remote access and sign in](../reference/remote-setup.md) has the steps, and [What a connection may reach](../reference/remote-reach.md) the zones.

### Look

Give each zone a colour, of sixteen, and an icon, of twelve, so that you can tell zones apart without reading. The colour goes on the zone's name on the Threads card, on the Todo tab and in the graph's list. With the [cmux extra](../extras/cmux.md), the zone's tabs take it too.

Under *More choices*: where Explore's graph is drawn, whether it follows the zone you read, a colour for each kind of note, *Reset colours*, and *Reset view*, which shows every card again, in its first place.

### About

- **The version** the workspace runs, and one line for each thing that an update left to do, with its button or *Ask my assistant*. "All good." means nothing is left.
- **Check for updates** is off until you turn it on, then daily or weekly. It asks GitHub for the newest release and sends nothing about your work. It never updates without you. *Check now* asks once.
- **An old Garrick is said.** While *Check for updates* is off and the installed release is more than 30 days old, *About* and the Status tab say *This Garrick is from 7 November. It does not look for newer ones by itself.*, with *Check now* and *Tell me when one is out*, which turns the check on. The day comes from the release notes on your Mac; nothing is asked of GitHub to show the line.
- **When a newer Garrick is out**, the app offers *Update now* and *Not now*. If Garrick's own files hold changes that are not committed, it lists them and offers *Commit these and update*, *Update the rest* and *Cancel*. An update that changes how zones are walled waits for your yes. [Updating Garrick](../updating.md) says the rest.
- **This computer**: *One computer*, *Home server* or *Laptop copy*, with *Change…*. See [More than one machine](../machines.md).
- **Report a bug**, **Suggest a change** and **Release notes** open GitHub in your browser. Nothing is sent until you submit it there. Use invented names, never a real client's. A way past the wall check goes in a private report, as [SECURITY.md](../../SECURITY.md) says.
- **Report of the last update**, under *More choices*, has the commit, the folders and every file. It holds the names of your files, so read it before you send it to anybody.

`python3 System/tools/check.py --version` says the commit, the day and how Garrick was installed.

### Where are my choices kept?

In `System/garrick-settings.json`, which is committed with your workspace, so they survive an update and a restore. [Check settings](../reference/check-settings.md) lists the keys that the check reads. The app keeps its own (the menu, the shortcuts, open at login, dictation) on this Mac. The role and the read guard's hook are on this Mac too, outside the workspace.

## Notifications

A notice names the zone or the thread and what happened: "Work, Pricing: needs you. Permission asked." It never shows what a note, a meeting or the assistant says. It appears in the corner of the screen, or, for a session in cmux, on that session's tab.

| Notice | When | In quiet hours |
|---|---|---|
| A session needs me | It waits for a permission, an answer or an approval. One notice for each wait | sent |
| A task finished | A session ends a turn that ran 2 minutes or more. Ask your assistant for another number | dropped |
| The morning summary is ready | After the night's sweep: your actions, and what waits in Context. Two boxes while the two choices differ | held |
| A nightly job fails or works again | At once, and at most once an hour while it lasts | held |
| A job is idle | It has run and done nothing for a week. Shown while any box is ticked | held |
| A newer Garrick is out | Once for each release. The box is in *About*, and shows while *Check for updates* is on | held |
| cmux's desk | Its replies when you start or close the day | sent |

- **Quiet hours** are 22:00 to 07:00 until you change them. What is held goes out with the first notice after they end, or at your first prompt.
- **Tell my phone when I am away** is the one notice that leaves this Mac: [one Telegram message](../extras/telegram.md#a-message-when-you-are-away), when a session waits and nobody is at the Mac. It shows once a Telegram chat is connected.
- **Morning summary**, under *More choices*: one for all zones, or one for each.

**To set them up**, say "set up notifications". Your assistant installs hooks in Claude Code or Codex on your yes; `python3 System/tools/notifications.py hooks` says whether they are in, and `hooks --uninstall` takes them out and leaves your other hooks. Codex has no event for a session that waits for you. A hook sends nothing for a session outside the workspace, a scheduled job or the Ask box. To see what a notice looks like: `python3 System/tools/notifications.py test mac`.

cmux posts a notice of its own when a Claude session needs you: switch one of the two off.

## Preview features

*Time and cost per thread* is off by default, and Settings has no row for it. To turn it on, ask your assistant to set `effort` to `true` in `System/garrick-flags.json`:

```json
{"effort": true}
```

On the Overview, *Your work* then shows each thread's recorded time and estimated cost for the last 30 days, such as *1 h 15 min · $2.50 at list price*. Your bill may differ. If a call has no known price, the row says *price unknown*. The row also shows how many errors Garrick can explain in the thread's folder; click the number to see them.

- *Which thread.* The folder a session ran in gives the zone and project; a thread's own folder gives the thread. Otherwise the thread is the one whose `Threads/<X>/` notes the session wrote or edited most, and a project with no thread notes is its own thread. Anything left counts as the project's own work rather than a guess. A session started above the zones is placed by the notes it wrote.
- *Time* is active time: the gaps between messages, with any gap over five minutes left out as idle.
- *Cost* is the list price of the tokens, the measure *Assistant calls* uses. It comes out a little under Claude Code's own count, which also prices small background calls the transcripts do not record. Cache reads dominate the raw token counts. The row shows time and cost.
- *Scheduled jobs* are left out: a headless run is already in *Assistant calls*.
- *History.* The [nightly job](../extras/scheduled-jobs.md#the-nightly-job) runs `effort.py --record` and saves each day's totals in `effort.jsonl` beside the jobs ledger. Without the scheduled jobs extra, run `python3 System/status/effort.py --workspace <your workspace> --record` yourself. The app reads these totals. It shows new work after the next recording.
- *Moved and renamed folders.* On the recording command, `--also OLD` includes work from a previous workspace folder and `--moved OLD=NEW` counts a renamed folder under its present name. You can give each option more than once. The figures use recorded names. If you reuse a name within 30 days, its older figures may still appear.
- The recorder counts Claude Code sessions. It cannot yet read Codex sessions.

A preview feature may still change. When one is released, its flag goes away.

## Counting which cards you open

The app counts which cards of the page you open: a card's name, a day and a number, such as "Threads, 22 November, 3", in `System/garrick-usage.json`. It keeps no path, no name of a project or a thread, no zone and no text. It stays on this Mac, is never committed, and is sent nowhere.

It is on until you switch it off: *Count which cards I open*, in *About*, under *More choices*.
