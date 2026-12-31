---
name: setup
description: >
  The first run in a new workspace: find out what this Mac has and how the
  user works, write it down so every later session knows, fix what is
  missing on a yes, then hand over to the interview or fill in the resume
  points of the projects already here. Use when the user says "set up
  Garrick", "first run", "get me started", "what else can Garrick do",
  "set up scheduled jobs", "set up a backup", "add an extra", "check my setup", "what do you know about my setup", "I've installed Obsidian" (or cmux, or another
  assistant), "fill in my resume points", "add a rule", "make that a
  rule", "set up notifications", "tell me when a session needs me", "turn
  the band off", "turn the Finder menu off" or "turn the sidebar off", and
  when the check reports a thread with no real resume point yet.
---

# Setup

Garrick was built on one person's Mac, and a new one is never the same: a
different assistant, the app or the terminal, cmux or not.
This skill looks before it assumes. It finds what is installed, asks only what
it cannot find, and writes the answer to `System/setup.md`, so the next
session starts knowing how this user works instead of guessing.

Everything here works spoken or typed, one question per turn, as *Listening
mode* in the `threads` skill describes.

## Where things are

| What | Path |
|---|---|
| What this Mac has | `python3 System/tools/probe.py`. Read-only; sends nothing |
| How the user works, written by this skill | `System/setup.md` |
| Who the user is and who they deal with | `System/context.md`, the `interview` skill's job, not this one's |
| The user's own rules, which win over Garrick's | `System/rules.local.md` |
| A zone's or a wiki's own routing | `AGENTS.local.md`, beside its `AGENTS.md` |
| Resume points not filled in yet | the Resume here block of each live thread, and of each hub that has one: a row that is empty or still a `<...>` prompt |

## "Set up Garrick"

Run each command below as it is written, one at a time, from the workspace
folder: no `cd`, no `;`, `&&`, pipe or heredoc, and look at files with your
file tools, not `cat` or `ls`. A command written this way runs without a
question where the user allowed Garrick's own commands.

1. **Look.** Run `python3 System/tools/probe.py` and read what it found. You
   already know which assistant you are, and whether you run in a desktop app
   or a terminal: don't ask that.
2. **Say it back in one or two sentences**, and only what matters for
   working here. Spoken: "You're in the Claude app, with cmux
   installed, and git saves your history under your own name. Right?"
3. **Ask one thing**, unless the user has already said it: "Will you mostly
   type, dictate, or talk and listen?" Listening means every reply comes in its
   spoken form. Ask nothing else here: what else Garrick can do is offered when
   the user asks, under *What else can Garrick do* below.
4. **Write `System/setup.md`**, or rewrite it if it exists, re-reading it
   first. Facts only, in this shape, and nothing about the user's work or
   parties: that belongs in `System/context.md`.
   ```markdown
   # How I work here

   Checked <D Month YYYY> by the setup skill. Say "check my setup" after installing or removing a tool.

   - **Assistant**: <assistant>, in <its desktop app | a terminal>.
   - **Replies**: <typed | spoken first, for listening>.
   - **Installed**: <what the probe found that Garrick can use: cmux, gh, the other assistant>.
   - **Not installed**: <what Garrick would use but is absent>. Never suggest a step that needs one of these; name the extra that adds it if it would help.
   - **Told of a new Garrick**: <yes, once a day | no | not asked>.
   ```
   Commit it alone in the workspace's own repository, as two commands:
   `git -C . add -- System/setup.md`, then
   `git -C . commit -m "Setup: how I work here"`.
5. **Fix what is missing, on a yes, one at a time:**
   - *git has no name or address*: saving history fails. Ask for the name
     and address to use, and set them with `git config user.name` and
     `git config user.email` in each repository.
   - *git skips the wall check* somewhere: run
     `git config core.hooksPath .git/hooks` in each repository named, after
     saying what it does.
   - Anything else the probe flagged: say what it means, and what it would
     take, then leave it unless the user asks.
6. **Offer the Mac app**, as the last question before you hand over, and
   only where `System/status/app/make-app.sh` is there, this is a Mac, and
   either `~/Applications/Garrick.app` is not there yet or the app there shows
   another workspace (its `Contents/Info.plist` names the folder under
   `GarrickWorkspace`; read it with your file tools). Where it shows another
   one, say which, and that a yes makes it show this one instead. The
   installer put the Garrick App's files in `System/status/`, ran its first
   check and, run by a person in a terminal, made the app; where it did not,
   the app, a window of its own that reads the workspace, is built here, on a yes.
   Ask in one plain sentence: "Shall I make your Garrick home an app on this
   Mac, so it opens from the Dock like any other?" On a yes, say "Making the
   Garrick app now; it takes a minute", then run, from the workspace,
   `System/status/app/make-app.sh --workspace "<this workspace>"`. It
   compiles the app with the Xcode command line tools, downloads nothing,
   and puts it in `~/Applications`, printing its place as its last line.
   Then: "It's in your Applications folder as Garrick. Drag it to the Dock
   to keep it there." Add, as a statement and not a question, that the app
   put Garrick in Finder's right-click menu, on any folder or file of a project
   or a thread, and that you can turn it off. If it fails, say what its last line means in plain
   words. When the last line says there is no Swift compiler, this Mac lacks
   Apple's command line tools, and the app cannot be made until they are
   there. Say so: "Making the app needs Apple's command line tools, and this
   Mac does not have them yet. To get them, run `xcode-select --install` in
   Terminal and follow what Apple shows. Then ask me again to make the app.
   Until then Garrick works here, in your assistant." Name no other way to
   see the home. On a no, leave it there.

   **Turning a part off.** On "turn the band off", "turn the Finder menu
   off" or "turn the sidebar off", set `"band"`, `"finder"` or
   `"cmux-sidebar"` to `false` in `System/garrick-settings.json`, keeping
   every other key, so no install, update or rebuild turns it on again.
   Then say the one step outside the workspace that takes it away now, and
   do not take it yourself: for the band, remove its path from
   `CLAUDE_CODE_PLUGIN_DIRS` in `~/.claude/settings.json`; for the Finder
   menu, switch Garrick off in System Settings, under Login Items &
   Extensions, Extensions, Finder; for the sidebar, run `cmux sidebar
   select` for another one and delete `~/.config/cmux/sidebars/garrick.js`.
   "Turn it on again" sets the key to `true`, and the next update puts it
   back.

   Before you hand over, say once that "what else can Garrick do" lists the
   rest, in one message.

7. **Hand over.** Read `System/context.md` and list the projects:
   - No projects yet, whether or not `System/context.md` names a party: offer
     the short way first, and the interview as the fuller one. "Tell me one
     thing you need to prepare, and I'll set up just enough to do it. Or say
     'interview me' and I'll ask three questions about your work first." Where a
     party other than the user's own affairs is already named, use it: "Tell me
     one thing you need to prepare for <party>, ...". The short way is the
     `meetings` skill's *Nothing there yet*, which asks one question and leaves
     a brief in a thread note; the `interview` skill is the five minutes that
     set up the whole workspace first.
   - Projects whose resume points are still the template's: offer the next
     section. "Three of your threads have no real resume point yet. Shall we
     fill them in? It takes a minute each."
   - Otherwise: "You're set up. Say 'what's open' to see your work."

## "What else can Garrick do"

What "Set up Garrick" does not ask. **Answer in one message**: a short list of
what this Mac can use and does not have yet, one line each. The user picks from
it. Explain and ask about only what they picked, one at a time, each with its
own yes. Until that yes, write nothing.

1. **Look.** Run `python3 System/tools/probe.py`, `python3
   System/tools/notifications.py hooks` and `python3
   System/tools/extra_manifest.py list --workspace .`, and read
   `System/garrick-settings.json`, `System/setup.md` and, where it is there,
   `System/desk.json`. They read only.
2. **List**, from the table below and in its order, each thing that applies
   here and is not already on. One line each: what it does for the user, then
   what it costs and what it sends off this Mac, or "nothing leaves this Mac".
   After the table's own come the extras: each one the manifest lists, in its
   order, that is not installed, whose `requires.extras` are installed, and
   whose `requires.tools` the probe found, with its
   `setup_time`, its `cost` and what it `sends`. One they pick goes to
   *The extras offer*, below. The zone guard is one of them, so say it once. **Leave out remote access.** It is on this list only
   when the user asks for it by name.
3. **Say one line more**: the Garrick band, the Finder menu and the cmux
   sidebar come on by themselves where this Mac can use them, and the user can
   ask you to turn any of them off.
4. **Ask which they want**, by name or number, and stop there. "None" is a
   fine answer.

| Where | The line | On a yes |
|---|---|---|
| Claude Code or Codex, and the hooks line does not say "on" for it | In Claude Code: notices when a session needs you or has finished a long turn, and a checkpoint asked for after a long conversation is compacted. In Codex: the notice after a long turn, and nothing else. Free, and nothing leaves this Mac | *Notices*, below |
| Claude Code, and `~/.claude/settings.json` does not set `cleanupPeriodDays` | Keep Claude Code's transcripts for a year, not 30 days, so that Recall can still find an old session. Nothing leaves this Mac | *Transcripts*, below |
| Claude Code or Codex, and the zone guard is not on | Stop and check with you before I change a file outside the project you opened me in. Nothing leaves this Mac | The zone guard in `extras/hooks/` of the Garrick download: say how, from its README, never change the settings for them |
| Claude Code, and the probe found no commands allowed here | Run Garrick's own tools, and git's status, diff, log, add and commit, without asking you each time. None of them sends anything | *Commands*, below |
| The cmux extra is here (`System/cmux/desk.py`), the probe found `codex`, and `System/desk.json` does not set `agent` | Choose whether a cmux tab starts Claude Code or Codex. With no `claude` here: have a cmux tab start Codex | With both here, ask which. Then `python3 System/cmux/desk.py agent <claude or codex>` |
| `System/garrick-settings.json` does not say | Tell me when a new Garrick is out. It asks GitHub once a day, and sends nothing about your workspace | The `update` skill's *Tell me when a new Garrick is out*, which writes `true` |

**For a user who is listening**, no list: say the first three that apply, in
one sentence, then what they cost and what leaves this Mac, and offer the rest.
"I can tell you when a session needs you, keep your old sessions for a year,
and check with you before I touch another project. All three are free, and
nothing leaves this Mac. Want one of those, or the rest?" Where one of the
three costs or sends something, say which and what.

**What they did not pick is not a *no*.** Ask nothing about it, write no
setting for it, and where `System/setup.md` has a line for it, that line reads
"not asked". It is on the list again the next time they ask. Only a *no* that
the user says is written as one.

**Notices.** Run `python3 System/tools/notifications.py hooks --install`,
which adds Garrick's hooks to the assistant's own settings in your home folder
and keeps every hook already there; `--uninstall` takes them out. It does so
for each of the two that has a folder there, `~/.claude` and `~/.codex`: with
both, say so before the yes. In Codex they tell only of a long turn that
finished: Codex has no event for a session that waits, and none for a
checkpoint. For Codex, then say to run `/hooks` in Codex and trust them. Claude
Code's hooks include the one that asks for the checkpoint. Where its line says "on" and does not
name `SessionStart`, that one is missing: list it alone, and the same command
adds it. Notices go to this Mac, or to a session's own tab in cmux; with a
Telegram chat paired, one message can also go to the user's phone when nobody
is at the Mac, off until turned on. Which ones, and quiet hours, are in
Settings › Notifications: say so, and change nothing there.

**Transcripts.** Claude Code deletes a session's transcript after 30 days
unless told otherwise. Recall copies each session to plain text every night,
but only one that is still there. A yes means setting `cleanupPeriodDays` to
`365` in `~/.claude/settings.json`: say how, never change the settings for
them. Codex keeps its sessions.

**Commands.** A yes means `python3 install.py --allowlist <this workspace>`,
run from the Garrick download, which writes the rules the installer would have
written: say how, never change the settings for them. Once they have run it,
commit the two files it wrote, `.claude/settings.json` and
`System/garrick-settings.json`, in the workspace's own repository.

## The extras offer

For an extra picked from *What else can Garrick do*, and on "what extras are
there", "add an extra", "set up <an extra>", "set up scheduled jobs" or "set
up a backup". Each extra says in its own manifest what it needs, how long it
takes, what it costs and what it sends. When the user names or picks one, such
as scheduled jobs or a backup, go to step 3 for that extra and go on to no
other. Until the user says yes, write nothing and copy nothing.

1. **Read them.** Run `python3 System/tools/extra_manifest.py list
   --workspace .`: every extra this workspace can see, already in the order
   to set them up, each after the extras it requires, with whether it is
   installed. Reads only; runs nothing. An extra it does not list is
   described in `System/garrick-docs/extras/index.md`, in the same order.
2. **Name them in one message**, one line each with its time, its cost and
   what it sends, in that order, and ask which. Only an extra that is not
   installed, whose `requires.extras` are installed, and whose
   `requires.tools` the probe found. Leave out remote access unless the
   user names it: it is turned on in Settings, at the Mac.
3. **Say the picked one in two sentences:** what it does, then its time and
   cost and what it sends. Spoken: "Scheduled jobs run the check and an assistant
   while you sleep. About fifteen minutes a job; nothing for a script, and
   an assistant job counts against your plan. Want it?" Where a route
   points at a notice, say that the notice comes first, never its words.
4. **On a yes**, follow the extra's `page`, found under
   `System/garrick-docs/` for a page under `docs/`, else in the Garrick
   download. The workspace does not hold an extra's files until it is set
   up; see *Where an extra's files are* below. Say how; never change a
   setting outside the workspace for them. A secret is named with where it is kept, and the user types it at
   the prompt the page gives: never ask for its value in the chat.
5. **On a no**, go on to the next one they picked, and do not offer it again
   in this session.

**Where an extra's files are.** On an ordinary install, a copy of Garrick is
kept at `~/Library/Application Support/Garrick/garrick`, where Claude Code or
cmux is installed; the scheduled jobs' files are its `extras/jobs/`. Use it
only when it is the release the workspace runs: the newest release named in
its `CHANGELOG.md` is the newest in `System/garrick-changelog.md`. An update
replaces the copy while the band or the sidebar is on, so with both off it can
be old. With no copy, or an old one, the files come from the download of the
same release: on `https://github.com/iamvenuti/garrick/releases`, the user
takes `garrick.zip` under that release and unpacks it. Never ask for "your clone": a new user
has none.

**Before the backup job.** It commits and pushes every repository of the
workspace. Look for a remote first: list the remotes git has for the
workspace's root and for each zone and wiki. With none, say before you offer
it that the job then commits on this Mac only, and that a copy elsewhere needs
a private remote, which the user makes.

## "I've installed <a tool>"

Run the probe again and rewrite `System/setup.md` as step 4 of *Set up
Garrick* says, keeping every line of the user's own, then say what changed.
Offer only what the tool adds: for cmux, its row in *The extras offer*; for
another assistant, ask "Which one will you use day to day?" and write the
answer in the **Assistant** line. An app
that only reads or edits notes needs nothing set up: say that the notes are
Markdown files it can open, that it does not apply the walls, and that
Settings › Opening work opens a note in the app macOS has for `.md` files.

## "Set up notifications"

Say the notices line of *What else can Garrick do*, alone, ask for a yes, and
act on it as *Notices* there says. Then say where the rest is chosen: the status
page's Settings › Notifications, in the Mac app. Without the
status page, notices go to this Mac, and never to a phone, until
`notifications` in `System/garrick-settings.json` says otherwise; the status page's docs say
how it reads.

## "Add a rule", "make that a rule"

A rule of the user's own, such as "always answer in Italian" or "never book
a meeting before ten", goes in `System/rules.local.md`, never in
`System/rules.md`: that file and every `AGENTS.md` are Garrick's, and an
update replaces them as shipped. The local file adds to Garrick's and wins
where the two differ.

1. **Say the rule back** in one sentence, in the user's words, and where it
   goes: "I'll add: answer in Italian, under Talking to me. Right?"
2. **On a yes, write it.** Re-read `System/rules.local.md`, then add the rule
   as one line under the heading it would have in `System/rules.md`, such as
   `## Talking to me` or `## Autonomy`, adding the heading when the file
   lacks it. A rule that overrides one of Garrick's names it: "Instead of
   Garrick's twenty-minute estimates: give a range." If the file is missing,
   start it with `# Your rules` and one line saying it adds to `rules.md`.
3. **Routing for one zone or wiki**, such as "questions about invoices go to
   the Money project", goes in that folder's `AGENTS.local.md` instead, made
   the same way, and pointed to by the `AGENTS.md` beside it already.
4. **Commit it alone** in the repository that holds it:
   `git add -- System/rules.local.md && git commit -m "Rules: <the rule, short>"`.

## "Fill in my resume points"

A thread made from the template, or brought in from another folder, starts
with prompts in angle brackets where its resume point should be. One that the
interview made has empty rows for what nobody said. Every cold resume trusts
that block, so a prompt left there is worse than nothing: it looks like an
answer.

1. **Find them yourself.** Read the Resume here block of every live thread
   note, `Zones/<Zone>/<Project>/Threads/<Thread>/<Thread>.md`, and of every
   project's hub that has one. Leave out a thread or project that is parked or
   done, and the worked example. Take each block where *Where it stands* says
   nothing, or where a row is empty or still a `<...>` prompt. The check is no help here: it
   reports the prompts and passes over an empty row. One thread at a time,
   most recently changed first. In a session of a walled zone, look in that
   zone alone.
2. **Ask only about what is missing**, one per turn, in plain words. A row that
   says something is not asked again, "nobody" and "none" included, and neither
   is anything the user already said:
   - "Where does <Thread> stand?"
   - "What's the next thing to do on it, and whose is it?" If the answer
     would take more than two minutes to start, ask for the first step of it.
   - "Are you waiting on anyone?"
   - "Is there a deadline?"
   - "Anything about it that's only in your head?" (the *Keep in mind* row;
     "nothing" is a fine answer)
   The live artifact and how to rebuild it: read the thread's folder and
   propose them ("the live file looks like `Deliverables/<file>`; right?"),
   rather than asking. With no file there, write "none yet".
3. **Write it in the note itself**, not with `wrap.py`, which takes no empty
   row: put the answers in the Resume here block, set `updated:` to today, add
   today's dated entry as the first one under the rule, and commit the note by
   name in its zone. The entry says exactly
   `**<today, as 8 January 2027>.** Resume point filled in.`: it tells Garrick
   that this was no wrap. Never invent an answer the user didn't
   give: write "none" or "nobody" where they said so. Where they skipped one,
   the row stays empty, and it is asked the next time they say this.
4. After each one: "Next is <Thread>. Or stop here?" Stop whenever the user
   says so.

## "The workspace is on more than one machine"

Only when the user says it: a server that holds the workspace and a laptop that keeps a copy, say. Ask which role
this machine has, one question: **One computer** (everything happens here, and the default), **Home server** (holds
the workspace that counts, runs the sessions and the jobs) or **Laptop copy** (a copy that only receives). Tell the
user to set it in Garrick.app: Settings, *About*, *This computer*, *Change…*. The dialog says what changes on this computer and
asks for a yes, and a laptop copy asks for the server's name. Where there is no app, show the one command to run
themselves, in a terminal, with their own values (the role names there are `solo`, `server` and `roaming`):

    python3 System/tools/machine.py set --role <role> --name <this machine> --server <the server> --workspace <the workspace's path>

`python3 System/tools/machine.py` says the role now. **Never write `~/.config/garrick/machine.json` with an edit tool.**
The role is the user's to set, and the zone guard refuses an edit tool's write to that file, a guard against a mistaken edit and no lock: a shell command can still change it. The mail, bridge certificate and Telegram files in that folder are written as before. Say why in one sentence.
Then point to `System/garrick-docs/machines.md` for the sync rules, the drop folders and
the outbox: the role file says nothing about which sync tool to use, and this skill installs none. Say in one line
what a laptop copy changes, since it is the surprise: no job runs there, no commit is made there, and a write outside the
drop folders is refused.

## Never

- Never install, download, sign in to or configure an app for the user.
  Say what it would take and leave it. The notification hooks and the
  Garrick app, built on this Mac from the workspace's own `System/status/`,
  are the two exceptions, and each only on the yes its question asks for.
- Never write the user's work, parties or anything said in confidence into
  `System/setup.md`.
- Never edit `System/rules.md` or an `AGENTS.md`: the user's rules and
  routing go in the `.local.md` file beside it.
- Never change a git setting, a resume point or any other file without the
  yes this skill asks for.
- Never send anything off the machine. The probe and this skill only look,
  and a test notice is sent from the status page, by the user.
  Switching on the release notice is the user's yes to one request a day
  to GitHub, made later by the status page, never by this skill.
