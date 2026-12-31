# Extra: cmux, one terminal tab per thread

This is an optional extension of the [terminal route](../terminal-setup.md). Run Claude Code or Codex CLI inside it; no provider desktop app is required for local work. [Phone access](phone-access.md) is a separate matter, and what it needs differs by provider.

cmux is a Mac terminal built for running several assistant sessions side by side, one per tab. That maps onto Garrick's model: a tab for each thread you are working on, started in the thread's folder, with the thread's conversation in it. The cmux extra, `extras/cmux/`, adds a skill and a command, both called `desk`, that keep it that way for you: by voice, typed, or from the [Garrick app](../app/overview.md).

## What it adds

- **"Open Pricing"** opens a tab in the Pricing thread's folder, in a cmux workspace named after its zone, with a session named "Acme Review, Pricing" that starts on "open Pricing" and answers in two sentences. If the tab is already open, desk brings it forward instead, and sends the phrase only when the session there is idle.
- **"Close Pricing"** has the session in that tab wrap the thread, then closes the tab. "Close the Pricing tab" closes it without a wrap.
- **`desk focus --session <id>`** brings the tab running that session forward, the same surface focus `open` makes for a tab already there. The Garrick app's *Go to it* on the Overview's *Waiting on you now* card runs it.
- **The band's Close button** (`q`, or `/garrick close`) does "close Pricing" from inside the session: it wraps the thread if it needs it, then runs `desk close --session <this session> --yes` once the turn has ended, so the desk sees the tab idle. A wrap that ends with a question, an error, or the Resume here block unchanged leaves the tab open and the band says so, and Close never acts while a turn runs. It is part of the [Garrick band](../../extras/mods/README.md#close), which needs the `desk` command on your PATH.
- **"Close for the day"** has every session used today wrap its own thread, one at a time, and quits nothing. The cmux tabs come from desk (`desk status --today --json`) and are asked with `desk wrap`; Claude sessions outside cmux, the Claude desktop app's included, are asked through Claude Code's peer sessions, from the session you said it in. A Codex app session cannot be reached, so it is listed with its folder and you wrap it there. The list comes from the app's session files: the first line of each of today's `~/.codex/sessions/<year>/<month>/<day>/rollout-<id>.jsonl` holds the session's id, folder and `originator`, and a session whose `originator` is `Codex Desktop` is the app's. A session that is mid-turn or waiting on a question is skipped and named. You get one line per session: wrapped, with its thread and next action; skipped, with why; or not reachable. Quitting cmux or an app stays your Cmd+Q. The backup `before_quit` used to run is the [jobs extra's](scheduled-jobs.md) nightly run.
- **"Start the day"** or **"restore my tabs"** is opening cmux: it resumes each tab that ran an agent in that agent's session itself (its setting `terminal.autoResumeAgentSessions`, on by default). desk does nothing here. If a tab comes back at a bare prompt, cmux never quit: its process survived Cmd+Q. Check with `pgrep -l cmux`, quit it for real and open it again.
- **"What tabs are open"** lists them: workspace, tab, assistant, idle or working, folder.
- **A zone's colour.** A zone given a colour in the Garrick app's [Settings › Look](../app/settings.md#settings), kept in `System/garrick-settings.json` and committed with the workspace, colours its cmux workspace: desk sets it with `cmux workspace-action --action set-color` each time it opens a tab in one of the zone's projects or threads. A tab at the workspace root, in a wiki or in System takes no colour, and neither does a tab sent to another workspace with `--workspace`. Changing a colour in Settings recolours the zone's workspace if it is open, and taking one away clears it. `desk colour` does the same by hand: with zones named, it colours each one's workspace, or clears it when the zone has no colour; with none named, it colours every zone that has one and clears nothing. cmux has no workspace icon, so its own tab bar shows the colour alone.
- **Notices on the right tab.** With the notification hooks in (Settings › Notifications in the [Garrick app](../app/settings.md#settings)), a session in cmux that needs you, or has finished a long turn, posts its notice on its own tab rather than the Mac's corner, with no switch for it.

desk works with Claude Code and Codex sessions alike. It tells idle from working by reading each session's own transcript, never the tab's title, and it refuses to close or wrap under a session that is mid-turn or waiting on a question, or one whose transcript it cannot read. A Claude Code tab with no prompt since it started or was cleared with `/clear` has no transcript yet; desk reads it as `empty`, idle with nothing to wrap, and closes it without one. A wrap can take minutes, so each tab is checked again the moment its wrap is sent, and one that has started a turn since, or stopped on a question, gets nothing typed into it. Before it closes or wraps, it says what it would do and waits for you to say yes. cmux 0.65 and later ask for confirmation before closing a tab whose assistant still runs. desk answers that once with `--force`, only for a tab it found idle and only when the terminal's foreground, read just before, is the tab's own assistant's process group and nothing else (cmux names Claude Code by its version number, so desk matches by process id). A tab with a background job, a dev server or a `!` command running leaves the tab open, and desk says what is running so you can close it by hand. Older cmux closes without the flag.

`desk open <thread> --prompt <text>` on a tab that is already open pastes the prompt as one piece and submits it with the key cmux picks for that assistant, in one call, so its line breaks, accents and backslashes arrive as you wrote them. Just before, desk asks cmux what the prompt box holds and reads the transcript again. A tab that is mid-turn, waiting on a question, holding a draft or a dialog, or whose state cannot be read gets nothing. desk says 'submitted' when cmux says the submit key was sent, and 'accepted' only when the session's transcript then holds a new prompt with exactly that text. Neither means the assistant has finished. If cmux stops answering after the prompt may have arrived, or pastes it but does not send the submit key, desk says so and does not send it again. A prompt over 4 KiB is refused with a sentence and nothing is sent: cmux 0.65.2 refuses requests that large.

These phrases are in the `desk` skill, and the `threads` skill carries out the wrap and the open behind each. Without the extra, "close X" is a wrap done from the session you are in, "close for the day" asks the Claude sessions it can list and names the rest, and "open X" opens the thread there.

## Set it up

You need cmux and `python3`. desk lives in your workspace, like the Garrick app, so [updating Garrick](../updating.md#extras) updates it with the rest.

1. Copy the command and its library into your workspace as `System/cmux/`, and the skill into `System/skills/`, so your assistants find it. Then commit both in the workspace root's repository:

   ```sh
   mkdir -p ~/Garrick/System/cmux
   cp /path/to/garrick/extras/cmux/*.py /path/to/garrick/extras/cmux/desk.example.json ~/Garrick/System/cmux/
   cp -R /path/to/garrick/extras/cmux/desk ~/Garrick/System/skills/
   ```

2. Put the command on your PATH, so the skill can run it by name:

   ```sh
   ln -s ~/Garrick/System/cmux/desk.py ~/.local/bin/desk
   ```

   A `desk` linked to a Garrick download instead, as these steps once said, still works. The next update points it at the workspace's copy, and says so before it does.

3. Optionally, copy `extras/cmux/desk.example.json` to `System/desk.json` in your workspace and change what you need. Every setting is optional:

   | Setting | What it does | Default |
   |---|---|---|
   | `workspaces` | The cmux workspace each zone's tabs go to; `neutral` is for System and the wikis | each zone's own name, and *System* |
   | `skip` | Folder names desk passes over | `archive`, `Archive`, `Inbox` |
   | `aliases` | Heard names, on top of the Aliases table in `System/names.md` | none |
   | `agent` | The assistant a new tab starts: `claude` or `codex`. The Garrick app's Settings › *Opening work* sets it too, under *More choices*, as *Assistant in a new cmux tab*, and so does `desk agent codex` | `claude` |
   | `socket_password_file` | Where the cmux socket password is kept (below) | `cmux-socket.password` in the jobs folder |

desk finds the workspace the way the other tools do: `--workspace`, or `GARRICK_WORKSPACE`, or the folder you are in, or `~/Garrick`.

Run `desk status` to check it can see cmux. `desk status --records` reads only cmux's own records on disk, with no tab names, never cmux's socket and never its password: it is how the Mac app finds the sessions that are open, once a minute.

A new tab starts the assistant `agent` names only when its command is installed: on the PATH desk was started with, in the folders the two assistants install to, or as your own shell finds it. When it is not there, desk says so and opens nothing, rather than a tab whose command fails. A wrap sent to a tab is worded for the assistant running in it: `/threads wrap it` for Claude Code, the same request in words for Codex.

## From the Garrick app

When desk is asked to open a folder with a prompt and a tab there is idle, the prompt goes to that tab; if it is mid-turn, nothing is sent; if desk cannot read its state, as with a session cmux remembers whose transcript is gone, a new tab starts on the prompt.

With the extra in `System/cmux/`, beside the Garrick app in `System/status/`, the [Garrick app](../app/overview.md)'s buttons can open and close a thread's tab through `System/status/page_action.py`. "Close for the day" is said to a session, not pressed. Those buttons run desk from outside cmux, which cmux turns away until its socket is in password mode.

Once the page says the desk is ready (the extra and cmux), everything in Garrick.app that opens cmux goes through desk, so the tab starts the assistant instead of waiting at a prompt with the phrase on the clipboard:

| Where | What the tab starts on |
|---|---|
| *Open in cmux* on a card, in the graph's panel, and a thread's name when cmux is the default | "open Acme Review, Pricing" |
| A cmux icon in the menu bar menu or the panel, and a row's name when cmux is the default | the same |
| *Process the Inbox*, in the menu and the panel, when the background run is not available and cmux is the assistant | "process the inbox", in a tab at the workspace root |
| The menu's or the panel's field, with Ask switched off in Settings and cmux the assistant | the words you typed, at the workspace root |
| Ask, opening a project or thread in cmux | "open Acme Review, Pricing" |

*Process the Inbox* runs in the background first, with no tab: cmux is the fallback, not the route. A tab opens only when Ask is set to *Read*, the assistant is not Claude, or the background assistant is not available.

A tab at the workspace root goes to the *System* workspace (the `neutral` setting), named for what it does: *Inbox* for *Process the Inbox*, and the first few words of anything else it starts on, so two of them are told apart and "close the Inbox tab" works. Opened by hand without a name, it is *Workspace*, never the folder's name. desk opens the root only when given its full path, so a heard name never lands there. If a tab is already open in that folder, desk brings it forward, and sends the words only when its session is idle. Without the desk, each of these opens the folder in cmux with the phrase on the clipboard, as before.

## The socket password

cmux's control socket accepts only processes cmux itself started. Inside a cmux tab, desk needs nothing more. From the Mac app, or anything else outside cmux, cmux refuses with *Access denied - only processes started inside cmux can connect*. The app then says *cmux does not let Garrick open tabs yet.*, and its *Show me how* opens this page here.

To let them in, switch cmux to password mode:

1. In cmux, open **Settings › Automation**, set socket access to password, and set a password.
2. Save the same password in a file only you can read. With the password on the clipboard:

   ```sh
   mkdir -p ~/Library/Logs/garrick-jobs
   (umask 077; pbpaste > ~/Library/Logs/garrick-jobs/cmux-socket.password)
   ```

   desk refuses the file if anyone else can read it.
3. Check: `desk reach`, from a terminal outside cmux, says *cmux answers.* It asks cmux once and changes nothing. In the app, the line beside cmux in Settings › *Opening work* is gone.

desk passes the password to cmux in its environment, as cmux's own `CMUX_SOCKET_PASSWORD`, never on a command line, where other processes could read it. Choose one of eight characters or more, with a digit in it: cmux's own words in an error could give away a shorter one or a plain word, so desk then leaves them out. If `CMUX_SOCKET_PASSWORD` is already set, desk uses that instead of the file; `GARRICK_CMUX_PASSWORD_FILE` or `socket_password_file` names another file.

Keep the password in cmux's Settings, not in `cmux.json`. cmux moves it out of that file into Settings on its own, and a move that goes wrong leaves password mode on with no password, which refuses every client, cmux's own command included.

The trade: any process running as you that can read the file can type into every terminal cmux has open. To undo it, set socket access in **Settings › Automation** back to cmux processes only, and delete the file. The Garrick app's tab buttons are then refused again, and everything inside cmux works as before.

## When cmux brings its tabs back

cmux resumes agent sessions itself. Each terminal that ran an agent keeps a resume binding in cmux's session file: the exact `claude --resume <id>` or `codex resume <id>` command, its folder and its permission mode. With `terminal.autoResumeAgentSessions` on, its default in `~/.config/cmux/cmux.json`, cmux runs those commands when it reopens after a quit, with nothing from Garrick involved. desk neither records nor restores anything.

A tab that comes back at a bare prompt means cmux never quit: its process survived the Cmd+Q, so there was no reopen. Check with `pgrep -l cmux`, quit it for real, and open it again. If `terminal.autoResumeAgentSessions` is `false`, nothing resumes the tabs: set it back to `true`. To resume one by hand, type the assistant's own command in the tab's folder:

- Claude Code: `claude --resume <id>`, or `claude --continue` for the most recent conversation.
- Codex: `codex resume <id>`, or `codex resume --last`.

Whatever came back, "open [thread]" rebuilds the context from the thread's resume point, so a fresh session loses nothing the work depends on.

## A sidebar

cmux's own sidebar describes each workspace by its git branch and each tab by its full path. In a Garrick workspace the branch is almost always `main`, and the paths are long. `extras/cmux/garrick-sidebar.js` replaces it with what you want to see: each cmux workspace by name with its unread count, and under it one line per tab, named by its work: *Project* for a session started in a project or a folder of it, and *Project / Thread* for one started in a thread or below, so two projects with a thread of the same name are told apart. The name comes from the folder the tab's agent started in, by the rule desk uses to open a project or a thread. Outside a project, a tab keeps its title, and a tab titled by a path, or by the program in it (Claude Code, Codex, a shell), shows the last part of its folder instead. Each tab's dot is blue while its agent is working, orange when it has an unread notification, and grey otherwise. A finished turn alone does not colour it. A workspace with a colour in cmux, such as a zone's that desk set, has a bar of it before its name. The zone's icon is not drawn there: the sidebar cannot read the file that names it. Click a workspace to select it, or a tab to focus it. Garrick's mark sits on top. It opens nothing: the Garrick app is the one place the page opens, and the app has no link a sidebar can follow to show its window.

It comes on with every install. Where cmux is installed, `install.py` keeps a copy of the Garrick it runs from at `~/Library/Application Support/Garrick/garrick`, outside the workspace, links `~/.config/cmux/sidebars/garrick.js` to its `extras/cmux/garrick-sidebar.js`, and selects it with `cmux sidebar select garrick`, unless you already have another sidebar selected: then yours stays, and the installer says how to switch. It also adds the settings the sidebar is drawn for to the `sidebar` block of `~/.config/cmux/cmux.json`: `"branchLayout": "inline"`, `"pathLastSegmentOnly": true` and `"notificationMessageLineLimit": 1`. It adds only a key that is missing, so a value of yours stays, keeps the file as it was beside it as `cmux.json.garrick-backup-<time>`, and keeps your comments. A file it cannot read is left as it is, and it says so. A file of yours already at `sidebars/garrick.js` is left as it is too.

Every update keeps it on: it refreshes the kept copy, moving the old one beside it, so the link names the new release, and puts back the link or a setting that is missing. Only the last old copy is kept: an older one an earlier update moved there is removed. The first update to a Garrick that does this turns the sidebar on once for a workspace that never said, and says so. In a workspace set up on this Mac, `python3 System/tools/check.py` warns when cmux is installed and the sidebar is not linked, or cmux shows its own sidebar in place of it, unless you turned it off. Another sidebar you selected is yours, and the check says nothing of it.

By hand, for a Garrick you keep elsewhere:

```sh
mkdir -p ~/.config/cmux/sidebars
ln -s /path/to/garrick/extras/cmux/garrick-sidebar.js ~/.config/cmux/sidebars/garrick.js
cmux sidebar select garrick
```

`cmux sidebar validate garrick` checks it. Right-click the sidebar button to switch back to cmux's own, which can still drag workspaces into another order; this one cannot yet. The sidebar reads only what cmux tells it about its own workspaces and tabs: it has no access to files, so it does not read thread notes. It is drawn in the mark's dark-ground colours, since cmux does not tell a sidebar whether it is light or dark.

## Take it out

Delete `System/cmux`, `System/skills/desk`, the `desk` link and `System/desk.json`, and switch the socket back as above. Nothing else in the workspace refers to them.

To take the sidebar away and keep it away, set `"cmux-sidebar": false` in `System/garrick-settings.json`, or ask your assistant to turn the sidebar off. Then run `cmux sidebar select` for another one, or right-click the sidebar button, and delete `~/.config/cmux/sidebars/garrick.js`. No install or update puts it back. The keys the installer added to `cmux.json` stay; its backup beside the file holds the file as it was.

## What it needs, costs and sends

<!-- facts: cmux, written by tools/extras_page.py from extras/*/extra.json: change the manifest, then run it with --write -->

- **Needs** cmux: the terminal whose tabs desk opens and closes.
- **Needs** python3: runs desk.
- **Setup:** About ten minutes, with cmux installed.
- **Cost:** Nothing from Garrick; cmux is a separate app.
- **Secret:** The cmux socket password, for the Garrick app's tab buttons, kept in cmux's Settings, and a file only you can read: ~/Library/Logs/garrick-jobs/cmux-socket.password.
- **Leaves this Mac:** nothing.
- **The check looks for:** the desk skill is in place.

<!-- /facts: cmux -->

## What you lose without it

Nothing about Garrick itself. One thread at a time, in whatever terminal or terminal tab you already use, works exactly the same: the resume point lives in the thread note, not in cmux's session state, so closing a plain terminal and opening a new one loses you nothing that "open [thread]" doesn't put straight back in front of you. What you lose is a tab per thread kept for you, and each wrap done in its thread's own session.
