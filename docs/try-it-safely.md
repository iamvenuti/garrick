# Try it safely

You don't have to commit to anything to see how this works.

## Install into a new folder

```sh
python3 examples/demo/build.py --target ~/Garrick-demo
```

Run it from a folder that holds Garrick's files. Where Claude Code or cmux is on your Mac, the install keeps them in `~/Library/Application Support/Garrick/garrick`. With neither, download the [ZIP](terminal-setup.md#or-read-the-files-first), which unpacks to `~/Downloads/garrick`. A clone is in `~/garrick-source`. It builds, at `~/Garrick-demo`, the workspace of a fictional advisor about four weeks into real use: Sam Rivera, two clients who compete, a wall between them, a carrier that works for both, a few projects with their threads, a month of filed meetings, and one call and a few emails still waiting to be filed. Run `cd ~/Garrick-demo`, start Claude Code or Codex there, and try "what's open", "open supplier map", "process the inbox" or "prep me for Cobalt" from inside a Birch thread. [The demo's README](../examples/demo/README.md) describes the world. It is a real workspace; only the people in it are invented.

For a first look at one person's ordinary work instead, one employer and no walls, build [the example](example.md): `python3 examples/example-work/build.py --target ~/Garrick-example`. It is the one a new workspace can start with, through `install.py --example`, and it comes out again in one step.

To start from an empty workspace instead, with only the demo's parties and walls filled in (this one is a real install, so read *What is written outside the folder* below), run `python3 install.py --config examples/acme.json --target ~/Garrick-empty` and follow [Your first project](commands.md#your-first-project).

<a id="nothing-in-your-home-config-is-written"></a>

## What is written outside the folder

The demo and example builders above write only inside the folder you name. Your own install writes your workspace into the folder you give it. Outside that folder it makes the Garrick app, and it turns on a few parts for the tools this Mac has. It turns those parts on when you install, and again at each update.

| Part | Turned on where | What it changes | Turn it off |
|---|---|---|---|
| The Garrick band, a line above Claude Code's prompt | Claude Code is on this Mac | Keeps a copy of Garrick at `~/Library/Application Support/Garrick/garrick`, and adds one entry to `~/.claude/settings.json` that loads the band from it | `"band": false` |
| The Garrick sidebar in cmux | cmux is on this Mac | Uses the same copy. Adds the link `~/.config/cmux/sidebars/garrick.js`, adds its settings to `~/.config/cmux/cmux.json`, and selects it in cmux only if no other custom sidebar is selected | `"cmux-sidebar": false` |

Before it changes a file that is already there, it puts a copy beside it, named `settings.json.garrick-backup-<date and time>` or `cmux.json.garrick-backup-<date and time>`. It never replaces a value of yours. A file it cannot read, or one that is a link, is left as it is, and it says so.

To turn a part off, ask your assistant ("turn the band off"), or put the setting from the table in `System/garrick-settings.json` in your workspace. If the setting is there already, change its value. That stops every later install and update from turning it on again. It does not remove what is already there: [Remove it](#remove-it) says how.

To install without any of them, and without the app, set `GARRICK_NO_OUTSIDE=1` for that one command. With the one-line install, put it before `/bin/bash` in the same way:

```sh
GARRICK_NO_OUTSIDE=1 python3 install.py
```

An update turns the parts on again unless you set `GARRICK_NO_OUTSIDE=1` for the update too, or set the line from the table to `false`.

**The Garrick app.** The install makes it when you run it in Terminal: it puts `Garrick.app` in `~/Applications`, the Applications folder of your own account, opens it, and switches on its entry in Finder's right-click menu (`"finder": false` keeps that off). An app that is there for another workspace is left as it is. Where the install made no app, setup offers it, or you can ask your assistant later. An extra's files come from the kept copy of Garrick in the table above. With neither Claude Code nor cmux on the Mac there is none, and they come from the [ZIP](terminal-setup.md#or-read-the-files-first). Add-ons you turn on later, such as scheduled jobs or the read guard, each say what they change on their own page.

<a id="your-existing-setup-is-untouched"></a>

## Your existing setup

Your projects, your notes, your skills and your assistant's other settings are not moved or changed. The only changes to your own settings are the ones in the table above, and a demo or example build makes none of them. A demo workspace at `~/Garrick-demo` and a real one at `~/Garrick` (or wherever you choose) sit side by side. They share only what your assistant loads in every folder: its version, and your own settings, instructions and connectors.

The installer checks every path before it writes into the folder you gave it. It also refuses some folders outright: your home folder or any folder above it; anywhere under `~/Documents`, `~/Desktop`, `~/Downloads` or `~/Library`, because macOS blocks scheduled jobs from reading those; and the folder Garrick came in, anywhere inside it, or a folder that holds it, so your workspace and the download never mix.

<a id="remove-it-by-deleting-the-folder"></a>

## Remove it

For a demo or an example, delete its folder:

```sh
rm -rf ~/Garrick-demo
```

That removes everything it made.

For your own install, deleting the workspace folder leaves the parts above behind. To take them back:

1. Open `~/.claude/settings.json` and remove the Garrick band's path from `CLAUDE_CODE_PLUGIN_DIRS`. The backup beside it shows the file as it was before. Do not copy the backup over the file if you have changed your settings since.
2. Delete `~/.config/cmux/sidebars/garrick.js`, choose another sidebar in cmux, and remove from `~/.config/cmux/cmux.json` the settings Garrick added. The backup beside it shows what was there before.
3. Delete the folder `~/Library/Application Support/Garrick`. Do this after step 1, so that Claude Code does not look for a band that is gone.
4. If there is a Garrick app, drag `Garrick.app` from `~/Applications` to the Trash.
5. If you turned on add-ons, such as scheduled jobs, turn each one off as its page says.

## One honest caveat

Claude Code and Codex each keep their own session history, in their own folders, outside any workspace: conversation transcripts, cached state, whatever their harness stores for itself. Deleting `~/Garrick-demo` removes the workspace and everything it holds, but it does not clear that history. If you want no record anywhere that you tried this, you'd need to clear the assistant's own session data separately, the same way you would for any other project you'd asked it to work on.
