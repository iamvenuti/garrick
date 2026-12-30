# Desktop first steps

Sign in to one assistant, paste one command, press one button, and start. Allow about 30 minutes, longer if downloads are slow. You do not need cmux or a mail connection.

To read the files before you run anything, use [Terminal setup](terminal-setup.md).

<a id="1-choose-one-assistant"></a>

## 1. Get Claude or ChatGPT, and sign in

Install the one you want to use:

| Use | What to install |
|---|---|
| Claude | The [Claude desktop app](https://claude.com/download), on a plan with Claude Code access. You work in its Code tab. |
| Codex | The [ChatGPT desktop app](https://learn.chatgpt.com/docs/app), with Codex enabled for your account and workspace. |

For your employer's material, use an account and an assistant your employer approves. Your files stay on your Mac. What the assistant reads goes to its provider.

Before you use private material on a personal account, turn training off. This does not make the assistant run offline.

- **Claude:** in **Settings > Privacy**, turn off **Help improve Claude**.
- **ChatGPT:** in **Settings > Data Controls**, turn off **Improve the model for everyone**. Codex's own settings have a separate switch about training on full environments: turn that off too.

<a id="2-prepare-git-and-python"></a>

<a id="3-download-and-install-garrick"></a>

## 2. Paste one command

Open Terminal: press Command and Space, type `Terminal`, and press Enter (the Return key). Paste this line and press Enter:

```sh
/bin/bash -c "$(curl -fsSL https://github.com/iamvenuti/garrick/releases/latest/download/install.sh)"
```

It says what it will do and waits for you to press Enter. Then:

1. If your Mac lacks git or Python, Apple's window opens. Press **Install**, not **Get Xcode**, and agree to the licence. This takes 5 to 15 minutes. On a Mac your employer manages, the IT team may have to do it.
2. It downloads the newest Garrick and starts its installer, which asks three things: your name, whether your assistant may run Garrick's own tools without asking each time, and a go-ahead. The go-ahead line says where your workspace goes, normally `Garrick` in your home folder.
3. The Garrick app opens on *Start here*. You can close Terminal.

Work that must stay apart goes in separate walled zones: [what the installer sets up](commands.md#install).

<a id="the-commands-it-asks-to-approve"></a>

[The commands it asks to approve](approvals.md) lists what the second question allows. [Try it safely](try-it-safely.md) says what is written outside the workspace, and how to remove it.

The line runs a script from Garrick's releases on GitHub, so you trust Garrick and GitHub when you paste it. The script checks that its download arrived whole. That check does not protect you if somebody takes over the GitHub account.

<a id="4-open-the-workspace-in-your-app"></a>

## 3. Press the button

On *Start here*, the first line is **Set up Garrick**. Press the button for your assistant. It opens a new session in your Garrick folder, with "Set up Garrick" typed.

Before you press Enter, choose what the assistant may do without asking. The choice is below the box where you type:

- **Claude:** click the mode and choose **Accept edits**. Claude then writes and updates your notes without asking, and still asks before it runs other commands. The app remembers this for the folder.
- **Codex:** choose the setting whose description says that Codex works inside your workspace on its own, but asks before it runs commands outside it or reaches the internet. The names change between versions, so go by the description. If none fits, choose the one that asks more often.

Press Enter. The assistant looks at what your Mac has, asks whether you will type or talk, and offers to set up your first piece of work.

Leave two things alone:

- Don't turn on **Allow bypass permissions mode** in Claude's settings. It lets Claude run anything without asking.
- If the app suggests creating a `CLAUDE.md`, don't. Garrick's instructions are in `AGENTS.md`, and a `CLAUDE.md` in the folder makes Claude stop reading them.

<a id="5-do-one-useful-piece-of-work"></a>

## 4. Start your first day

<a id="6-add-voice-or-another-convenience-later"></a>

Follow [Your first day](first-session.md): one conversation, a brief, and a next action you find again tomorrow. A few notes, typed or [dictated](extras/toolkit.md#dictation), are enough. Your mail, [your phone](extras/phone-access.md) and other [extras](extras/index.md) can wait.

## If something goes wrong

- **Terminal shows an error:** it says what to do. To start again, paste the same line. It does not change a workspace that is already there.
- **There is no Garrick app:** open the folder by hand, as below. "Set up Garrick" offers to make the app.
- **The button opens nothing, or the wrong folder:** press *Copy* beside it, open the folder by hand, and paste the words.
- **The assistant cannot see your work, or does not follow Garrick's instructions:** check that the session runs on this computer, in the whole Garrick folder. Then look for a `CLAUDE.md` in that folder or above it. Find out what uses it before you remove it.
- **The Code tab or Codex is missing:** check your plan and access with the provider or your administrator.
- **To report a problem:** put in the line that `python3 System/tools/check.py --version` prints in the workspace. It says which Garrick you have and how many of its files you changed, never their names.

### Open the folder by hand

Choose the whole `Garrick` folder in your home folder, not a zone inside it.

#### Using Claude

![The Claude app's Code tab, with four places marked in red: the Code tab at the top, New in the sidebar, then Local and the Garrick folder above the box where you type. Below the box the mode reads Auto, which you change to Accept edits.](assets/desktop-code-tab.png)

1. Click the **Code** tab, `</>`, at the top of the window. The chat tab beside it can't see your files.
2. Click **+ New** in the left sidebar.
3. Above the box where you type, click the first button and choose **Local**.
4. Click the folder button beside it and choose your `Garrick` folder. Command, Shift and H jumps to your home folder.
5. Choose **Accept edits**, as in step 3, and say "Set up Garrick".

#### Using Codex instead

![The Codex mode of the ChatGPT app, creating a project: Codex chosen at the top of the sidebar, the project named Garrick, and the Garrick folder added as its source folder on this computer.](assets/codex-app-project.png)

1. At the top of the sidebar, click the mode name and choose **Codex**.
2. Above the box where you type, click **Choose project** and create a new project named `Garrick`.
3. Under **Source folders**, click **Add folder** and choose your `Garrick` folder. Leave **This computer** selected.
4. Click **Create project**.
5. Choose the approval setting, as in step 3, and say "Set up Garrick".
