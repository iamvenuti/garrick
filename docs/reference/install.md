# Install Garrick, and what you get

For a first install, follow [Desktop first steps](../first-steps.md). This page holds the installer's options and what it writes.

Garrick needs macOS, git, Python 3.9 or later, and Claude Code or Codex. Claude Code reads `AGENTS.md` from version 2.1.277 on. If `git --version` fails, run `xcode-select --install`.

## Which command installs it?

| You want | Run |
|---|---|
| Garrick in `~/Garrick`, with nothing downloaded first | the first command below |
| Another folder | the second one |
| To read the files first | `python3 install.py`, in the folder that holds them: `~/Downloads/garrick` for the [ZIP](../terminal-setup.md#or-read-the-files-first), `~/garrick-source` for a clone |
| No questions, for a demo or a guided session | the third one, with a config file |

```sh
/bin/bash -c "$(curl -fsSL https://github.com/iamvenuti/garrick/releases/latest/download/install.sh)"
```

```sh
/bin/bash -c "$(curl -fsSL https://github.com/iamvenuti/garrick/releases/latest/download/install.sh)" garrick --target ~/Elsewhere
```

```sh
python3 install.py --config examples/acme.json --target ~/Garrick-acme
```

The one-line command says what it will do and waits for Return. If git or Python is missing, it asks Apple's installer for the command line tools and waits up to 30 minutes. It downloads `garrick.zip`, compares its SHA-256, runs `install.py` and removes the download. The SHA-256 finds a damaged download; it is no protection if someone else controls the GitHub account. It uses no `sudo`, changes no shell profile, and stops when `~/Garrick` is a workspace already or holds other files. Options for `install.py` go after the word `garrick`. With `--config`, give `--target` too: the command looks at `~/Garrick` unless you name another folder.

To update a workspace you have, say "update Garrick" and see [Updating](../updating.md).

## What does it ask?

Three things: your name, whether the assistant may run [Garrick's own tools and git's safe commands](../approvals.md) without asking each time, and a go-ahead. The go-ahead names the folder, the zones (`Work` and `Personal`, both walled) and the app. An answer that is not yes or no changes them; a no writes nothing. The rest is asked when your work needs it, or say "interview me".

| Option | What it does |
|---|---|
| `--config FILE` | Asks nothing. Keys: `owner`, `zones`, `parties`, `people`, `aliases`, `allow-commands` (yes unless `false`). `examples/acme.json` is a whole example to copy. It builds no app |
| `--example` | Adds [the example](../other-ways.md#the-example). `python3 System/tools/example.py archive` puts it away, `restore` brings it back |
| `--allowlist` | Allows the same commands later, in a workspace you have |
| `--force` | Installs beside files that are there. It still stops at an `AGENTS.md`, `System`, `Zones`, `Wikis`, `.git`, `.gitignore`, `.claude` or `.agents` |

```sh
python3 install.py --allowlist ~/Garrick
```

## Where does it refuse to install?

In your home folder itself; under `~/Documents`, `~/Desktop`, `~/Downloads` or `~/Library`, where macOS keeps scheduled jobs from reading; in the folder Garrick came in; and in a folder with files in it.

## What does it write outside the folder?

Only the parts that come with every install, each after a backup, and never over a value of yours:

| Where the Mac has | It writes | Turn it off, for good |
|---|---|---|
| Claude Code | a copy of Garrick in `~/Library/Application Support/Garrick/garrick`, and the [Garrick band](../../extras/mods/README.md#load-it) in `~/.claude/settings.json` | `"band": false` |
| cmux | [Garrick's sidebar](../extras/cmux.md#a-sidebar) and settings in `~/.config/cmux/cmux.json` | `"cmux-sidebar": false` |
| the Garrick app | the [Finder menu](../app/menu-bar.md#finder) | `"finder": false` |

The switches go in `System/garrick-settings.json`; your assistant can set them for you.

## What do you get?

```
AGENTS.md               entry point for any assistant
.claude/                the skills, and the commands you allowed, for Claude Code
.agents/skills          the skills, for Codex
System/
  rules.md              how the assistant behaves: Garrick's, replaced by each update
  rules.local.md        your own rules, which win; no update touches it
  context.md            who you are, your zones and who you deal with
  retention.md          what keeps a wiki page in use; yours goes in retention.local.md
  briefing.local.md     what a catch-up raises or leaves out, if you want your own
  garrick-settings.json your settings
  templates/ tools/ skills/ garrick-docs/
Wikis/Meetings/         every conversation, empty until you feed it
Wikis/Knowledge/        published material you study
Zones/<Zone>/           a folder for each zone, with AGENTS.md, Todo.md and Inbox/
```

The top folder, `Wikis/` and each zone are separate git repositories, each with a first commit. A wall is a flag on a zone: folders inside one zone make no wall, and neither does a party tag.

If git had no name or address on your Mac, the installer sets yours, with `garrick@localhost`, in these repositories only. To use your own address:

```sh
for repo in . Wikis Zones/*; do git -C "$repo" config user.email "you@example.com"; done
```
