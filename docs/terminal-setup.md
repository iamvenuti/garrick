# Terminal setup

Use this page to work in a terminal, or to read Garrick's files before you run anything. Claude Code or Codex CLI runs Garrick without a provider's desktop app. The workspace is the same one that [Desktop first steps](first-steps.md) makes, and you can use both on different days.

## Prepare the Mac

You need git, Python 3.9 or later, and one assistant CLI. If git or Python is missing, run `xcode-select --install`, press **Install** in Apple's window, not **Get Xcode**, and wait for it to finish. Check with `git --version` and `python3 --version`. On a Mac your employer manages, the IT team may have to do this.

Install and sign in to [Claude Code](https://code.claude.com/docs/en/setup) or [Codex CLI](https://learn.chatgpt.com/docs/cli), as its page says. Garrick needs Claude Code 2.1.277 or later, which reads `AGENTS.md` by itself. Use an account approved for the material you will process, and look at the provider's data settings first.

## Install with one command

```sh
/bin/bash -c "$(curl -fsSL https://github.com/iamvenuti/garrick/releases/latest/download/install.sh)"
```

[Desktop first steps](first-steps.md#2-paste-one-command) says what it does and what you trust when you run it. Options for the installer go at the end of the same line, after the word `garrick`, for example `garrick --target ~/Elsewhere`.

<a id="try-the-demo-then-install-your-own"></a>

## Or read the files first

To look at the demo workspace before you install your own, see [the demo](other-ways.md#the-demo).

Download the ZIP of the newest release, and the SHA-256 that the release's own `install.sh` holds for it:

```sh
cd ~/Downloads
curl -fLO https://github.com/iamvenuti/garrick/releases/latest/download/garrick.zip
shasum -a 256 garrick.zip
curl -fsSL https://github.com/iamvenuti/garrick/releases/latest/download/install.sh | grep "sha256='"
```

The last two lines show the same 64 characters. Both files come from the same GitHub account, so this finds a damaged download, not an account that somebody took over. Then unpack it, look inside, and run its installer yourself:

```sh
unzip -q garrick.zip
cd ~/Downloads/garrick
python3 install.py
```

macOS may ask whether Terminal may open files in your Downloads folder: click **Allow**. If your browser downloaded and unpacked the ZIP under another name, type `cd ` and drag that folder into Terminal.

For the branch under development instead, clone it:

```sh
git clone https://github.com/iamvenuti/garrick.git ~/garrick-source
cd ~/garrick-source
python3 install.py
```

The installer asks three questions; the [command reference](reference/install.md) explains them. [Try it safely](try-it-safely.md) says what it writes outside the workspace.

## Start

Start your assistant in the folder the installer made, `~/Garrick` by default, and say "set up Garrick". It checks what your Mac has and how you work, and writes that down for every later session. Then follow [Your first day](first-session.md).

The first session asks you to approve the workspace's own scripts and git, unless you allowed them at the install. [The commands it asks to approve](approvals.md) lists what each does. In Claude Code, answer the prompt with the option that stops it asking again for that command in this folder. In Codex, choose an approval setting that lets it work inside the workspace without asking, and still asks before it reaches the internet or works outside the folder.

## Add tools when useful

| Need | Optional tool | How it relates to Garrick |
|---|---|---|
| Work on several threads side by side | [cmux](extras/cmux.md) | Runs separate terminal sessions. Ask each assistant to open the corresponding Garrick thread. |
| Read the notes yourself | [Any app that opens Markdown](extras/toolkit.md) | Opens the same files. It does not enforce confidentiality boundaries. |
| Ask about your work from your phone | [Phone access](extras/phone-access.md) | Connects to an assistant running on the computer that holds your files. What it needs differs by provider. |
| Save selected mail into the inbox | [Ways in](extras/ways-in.md) | Adds fetching once manual filing is useful. |
