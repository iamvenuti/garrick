# Command reference

For everyday app use, follow [Desktop first steps](first-steps.md), then [Your first day](first-session.md). For a CLI workflow, start with [Terminal setup](terminal-setup.md). This page is the detailed reference for the installer and workspace tools; your assistant can run them for you.

Requires macOS, Python 3.9 or later, and git. If `git --version` fails, run `xcode-select --install` and wait for it to finish. You also need Claude Code or Codex. Claude Code reads `AGENTS.md` natively from version 2.1.277; `claude --version` tells you which one you have.

## Install

In Terminal, with nothing downloaded first ([Desktop first steps](first-steps.md#2-paste-one-command) goes through it):

```sh
/bin/bash -c "$(curl -fsSL https://github.com/iamvenuti/garrick/releases/latest/download/install.sh)"
```

It says what it will do and waits for Return. If the Mac has no git or Python, it asks Apple's installer for the command line tools and waits for them, 30 minutes at most. It downloads the release's `garrick.zip` into a temporary folder, compares its SHA-256, runs `install.py` from there and removes the folder. The SHA-256 finds a damaged download; it is no protection if someone else controls the GitHub account. The command uses no `sudo`, changes no shell profile, and stops when `~/Garrick` is a workspace already or holds other files. It installs only: for a workspace you have, say "update Garrick". Options go to `install.py` after a name. With `--config`, add `--target` too, even when the file names a `target`: the command looks at `~/Garrick` and speaks of it unless `--target` names another folder. After Return, a `--config` install asks nothing more.

For another folder:

```sh
/bin/bash -c "$(curl -fsSL https://github.com/iamvenuti/garrick/releases/latest/download/install.sh)" garrick --target ~/Elsewhere
```

This way leaves no copy of Garrick in Downloads. Where Claude Code or cmux is installed, the copy at `~/Library/Application Support/Garrick/garrick` is the folder Garrick came in for the commands on this page. If that folder is not there, download the [ZIP](terminal-setup.md#or-read-the-files-first) first.

To read the files before you run anything, run the installer yourself, from the folder that holds Garrick's files. They are in `~/Downloads/garrick` for the [ZIP](terminal-setup.md#or-read-the-files-first) and `~/garrick-source` for a clone:

```sh
python3 install.py
```

This asks three questions, one at a time: your name, whether the assistant may run Garrick's own tools and git's commands that look at or save history without asking each time ([what that allows](approvals.md)), and a go-ahead. Press Enter to accept the default in brackets. The go-ahead line says where the workspace goes (default `~/Garrick`), its zones (`Work` and `Personal`) and that the Garrick app is built and opened; an answer that is not yes or no changes them, and a no writes nothing. A folder name on its own, such as `Garrick-work`, goes in your home folder. What you do, what each zone holds and who you work for are asked when the first piece of work needs them; say "interview me" to be asked about all of it at once. A wall is a flag on a zone: what is in a walled zone stays in that zone, and the installer marks each zone walled. Separate folders inside one zone do not create a wall, and neither does a party tag. Zones added later follow [Another zone](#another-zone). The installer also puts the [Garrick app](app/overview.md)'s files in `System/status/`, runs its first check, and then builds the app and opens it, only for a person at a terminal and never with `--config`; an app that is there for another workspace is left as it is.

To skip the questions (for a demo, a test, or a guided session), pass a config file:

```sh
python3 install.py --config examples/acme.json --target ~/Garrick-acme
```

`examples/acme.json` is a complete fictional setup (an advisor with two clients, Acme Corp and Birch & Co, in a walled zone). Copy it and edit it as a starting point for your own config. Its keys are `owner`, `zones`, `parties`, `people`, `aliases`, and `allow-commands`, the permission question, which is `true` unless the file says `false`, so a config run asks nothing. A config carries more than the questions do: each party's mail domains, a zone's `party` and `new-parties` (a zone is walled unless its `new-parties` is `open` and its party is open), and the people and aliases, all installed as written.

To allow those commands in a workspace already installed, because you answered no or installed before Garrick asked, run this from the folder Garrick came in, with this release's files. It writes the same rules and changes nothing else, and it overwrites neither file:

```sh
python3 install.py --allowlist ~/Garrick
```

To start with something to try Garrick on, add `--example` to either form of the install. It adds [the example](other-ways.md#the-example), Robin Hale's work at an invented furniture maker, as a zone of its own, Example, with its files in `Quillfield Shared/` in the workspace's top folder. `python3 System/tools/example.py archive` puts it away again, and `restore` brings it back.

The installer writes inside the target folder, and outside it only for the parts that come on with every install, each after a backup of any file it changes and never over a value of yours. Where Claude Code is installed, it keeps a copy of this Garrick at `~/Library/Application Support/Garrick/garrick` and loads the [Garrick band](../extras/mods/README.md#load-it) from it through `~/.claude/settings.json`. Where cmux is installed, it links and selects [Garrick's sidebar](extras/cmux.md#a-sidebar) and adds its settings to `~/.config/cmux/cmux.json`. The [Finder menu](app/menu-bar.md#finder) comes on when the app is made. To turn one off and keep it off, set `"band"`, `"finder"` or `"cmux-sidebar"` to `false` in `System/garrick-settings.json`, or ask your assistant. In the workspace, the installer refuses a target that is your home folder, sits under `~/Documents`, `~/Desktop`, `~/Downloads` or `~/Library` (macOS blocks scheduled jobs from reading those), overlaps the folder Garrick came in (that folder, one inside it, or one holding it), or already has files in it. It compares the folders themselves, not their names: on a Mac, `~/garrick` and `~/Garrick` are the same folder. `--force` lets it install next to files that are already there, but it still stops if the folder holds an `AGENTS.md`, `System`, `Zones`, `Wikis`, `.git`, `.gitignore`, `.claude` or `.agents`.

## What you get

```
AGENTS.md               entry point for any assistant
.claude/skills          link to System/skills, for Claude Code
.claude/settings.json   the commands you allowed at install, if you did, for Claude Code
.agents/skills          link to System/skills, for Codex
System/
  rules.md              how the assistant behaves: Garrick's, replaced by each update
  rules.local.md        your own rules, which win over Garrick's; no update touches it
  context.md            who you are and who you deal with, filled in from your answers
  retention.md          what keeps a wiki page in working memory, in plain words: Garrick's; yours goes in retention.local.md
  briefing.local.md     what a catch-up raises and what it leaves out, in plain words, if you want your own: it wins over what briefing.py holds
  garrick-settings.json your settings, and which of those allowed commands are Garrick's
  templates/            the zone, project and thread templates scaffold.py copies
  tools/                scaffold.py, check.py, correct.py, nurture.py, fade.py, recall.py, briefing.py, probe.py, release.py, and garrick_lib.py, which they share
  skills/               threads, intake, meetings, knowledge, todo, nurture, recall, interview, setup, update
Wikis/                  its own git repository
  Meetings/             every conversation, empty until you feed it
  Knowledge/            published material you study, empty until you feed it
Zones/<Zone>/           one folder and one git repository per zone you named
  AGENTS.md
  Todo.md
  Inbox/                mail and files waiting to be sorted; never committed here
```

The root, `Wikis/`, and each zone are separate git repositories, each with a first commit already made. `System/skills` is symlinked into `.claude/skills` and `.agents/skills` in every one of those repositories, so Claude Code and Codex both find the skills wherever a session starts.

If git had no name or email set on your machine, the installer sets your name and the address `garrick@localhost` in these new repositories only. Nothing needs changing. To use your own address instead, run this in the workspace folder. It sets the address in the root, in `Wikis` and in every zone, and wins over any global git setting:

```sh
for repo in . Wikis Zones/*; do git -C "$repo" config user.email "you@example.com"; done
```

## Your first project

A project need not start with a thread. It is one job (the default) or separate jobs. In one job, the hub holds the resume point and every thread uses the project's `Sources/` and `Deliverables/`. In separate jobs, each thread has its own resume point and its own papers, and the hub holds none. A party tag from the Parties table in `System/context.md` is optional: it is an index, not a wall. The commands below use `acme`, which exists in the demo workspace; on your own install, use one of your own tags. From the workspace root:

```sh
python3 System/tools/scaffold.py project --zone Work --name "Acme" --party acme
```

This creates `Zones/Work/Acme/`, with its hub note, `Sources/` and `Deliverables/`. The project is one job: the hub holds the `### Resume here` block, and there is no `Threads/` folder until a thread is added. Add `--thread "Pricing"` to make the first thread at the same time, at `Zones/Work/Acme/Threads/Pricing/Pricing.md`, listed in the hub. A project of separate jobs takes `--separate`:

```sh
python3 System/tools/scaffold.py project --zone Work --name "Marketing" --separate
```

Its hub says `layout: thread-first`, holds no resume point and has no `Sources/` or `Deliverables/` of its own. It lists its threads, and may be made empty: the check does not warn that it has none. A later thread in the same project:

```sh
python3 System/tools/scaffold.py thread --zone Work --project "Acme" --name "Supplier Audit"
```

A thread is asked nothing about its papers: the project decides. In one job the thread folder holds its note and working notes, and what it makes goes in the project's `Deliverables/`. In separate jobs the thread has a `Sources/` and a `Deliverables/` of its own, and its own ledger once something is published. Its own papers are storage, not a wall: sibling threads can still read and link what it keeps. A thread has no choice of its own: a request that names a papers choice for a thread, to `scaffold.py thread` or `scaffold.py layout`, is refused with a sentence that names the project's switch.

### When you ask for work with somebody new

When you ask for work with an organisation your workspace doesn't know, in your own words ("Help me prepare my next supplier call"), your assistant asks one question:

> Acme Corp isn't in your workspace yet. Shall I add it as a party in Work, which means its confidences are yours to keep, and start a Supplier call thread for it?

With more than one zone that could take it, the same question names the other. One yes covers the row in `System/context.md`, its tag, the project and its first thread. You are never asked to invent a tag or a thread name. Mail domains, people, more walls and connected accounts wait until something needs them. Two things it never decides for you:

- **Two of your parties share a name**, when one organisation deals with you in two capacities: "Two of your parties are called Acme Corp: the supplier in Work, and the research client in Consulting. Which one is this call with?"
- **The same organisation in a second capacity.** It asks whether to keep the two apart. A yes puts each in a walled zone of its own, because only a zone holds material apart.

A party can stand for an internal project as well as a company.

### Changing one job or separate jobs later

`scaffold.py layout` switches a project that exists from one to the other, and carries the files. `--split` makes it separate jobs; `--join` makes it one job. `--check` says the plan and writes nothing; a real run makes one commit through the zone's wall check, and a commit that is refused leaves every file and row where it was.

```sh
python3 System/tools/scaffold.py layout --zone Work --project "Acme" --split --check
python3 System/tools/scaffold.py layout --zone Work --project "Acme" --split --check --json
python3 System/tools/scaffold.py layout --zone Work --project "Acme" --split
python3 System/tools/scaffold.py layout --zone Work --project "Acme" --join --check
python3 System/tools/scaffold.py layout --zone Work --project "Acme" --join --resume-from "Pricing"
```

- **Split into separate jobs:** each top-level file goes to the one thread that names it, with its ledger rows, and the hub gets `layout: thread-first`.
- **Join into one job:** each thread's `Sources/` and `Deliverables/` move into the project's, with their ledger rows and the links to them. The hub gets a Resume here block back, opening with the Next action of the thread you name with `--resume-from`; without it, the thread touched last. The other threads' Next actions stay in `Todo.md` as they are.

A Join is the reverse of a Split for papers. A Join moves papers only, the `Sources/` and `Deliverables/` of each thread: a working file a Split gave a thread, such as `Notes/x.md`, stays in that thread's folder, and a Join lists no file for it. A file whose name is already taken in the project's folder moves nothing for that file: it is listed for you to place, and is never renamed or overwritten. The same Join mends a project that is one job but has a thread keeping papers of its own: the check reports it, and the move puts those papers in the project's.

The [Garrick app](app/overview.md) makes the same change from a card, and the Ask box offers it. On a project's card, line 1 shows the layout as a chip, *One job* or *Separate jobs*, beside the party and the state (*Active* or *Parked*, which parks or wakes). Pressing the layout chip offers exactly one action: *Split into separate jobs…* on a project that is one job, and *Join into one job…* on one that is separate jobs. A project that is one job but has a thread keeping papers of its own, while its other threads keep none, also reads *One job*, and its chip opens the Join plan, the fix the check names; where every thread keeps papers, so that they look like separate jobs, it opens the Split plan. No thread's card has one. Choosing it runs `--check` and shows its plan in a dialog: what moves and where, and the files listed for you. A Join also lists each thread's Next action, with the thread touched last chosen, for the hub's Resume here block. Nothing is written until you press *Move them*, which makes the change in one commit through the zone's wall check, with Undo; *Cancel* does nothing. The result line says what moved and that it was committed, or why nothing moved, and the tool's own text sits under *Details*, closed. For the files a Split lists for you, the dialog shows the project's threads to choose from and a button that hands the file and the thread to your assistant as a request; the dialog never places one itself. Ask the Ask box "split Acme into separate jobs" or "join Acme into one job" and it answers with a button that opens the same dialog with the plan. The box never runs the change: only your click on *Move them* does.

A Split moves a file only when exactly one thread note names it, and no other note of the project does. Files that no thread names, or that two notes name, are listed for you to place: Garrick does not guess a thread for them. A file on a share keeps its destination: only the local path in its ledger row changes, so `drift.py` keeps watching it. Links to a moved file follow it. Every move stays inside the project, so inside its zone. Nothing runs on an update: a project that exists keeps its layout and its files until you ask.

The script checks names before it creates anything: letters and digits, spaces, hyphens, apostrophes, `&` and a full stop inside an acronym, nothing a folder could not hold or the spoken grammar already uses, and no name that already exists or sounds too close to a sibling. It refuses with a one-line reason rather than write something broken. A name that does not say how it is said, such as "Q4 Planning", is made and then asked about, so its note can carry the form to hear for it in `spoken:`; `--spoken "fourth quarter planning"` gives it straight away.

With the [Garrick app](app/overview.md) in place, the script then starts a build of its page in the background, so the new project or thread is on the Threads card within seconds; several commands in a row make one build.

The script does not commit. Each zone is its own git repository, so commit there:

```sh
git -C Zones/Work add Acme
git -C Zones/Work commit -m "New project Acme"
```

For a party that is not in the table yet, one command adds it and picks the tag itself, so you never have to invent one:

```sh
python3 System/tools/scaffold.py party --name "Cobalt Freight" --zone Work --what "Supplier"
```

With `--check` it writes nothing and answers in one line: that the party is new and what its tag would be, that it is already there with its tag, its zone and any project that names it, or, where two of your parties share the name, which two they are. A party row goes in `System/context.md`, which belongs to the workspace's own repository, while a project goes in its zone's, so the row is committed on its own first and the project is refused until it is there:

```sh
git add System/context.md
git commit -m "Cobalt Freight added as a party (cobalt)"
```

A party carries no wall: its zone does. `party` takes `--name`, `--zone` and `--what` only. To put a party on a hub or thread note as an index, or take one off, use `label`:

```sh
python3 System/tools/scaffold.py label --zone Work --project Acme --add birch --yes
python3 System/tools/scaffold.py label --zone Work --project Acme --thread Pricing --remove birch --yes
```

Working with an assistant instead of the command line, just ask: "new project Acme for acme in Work, first thread pricing." The `threads` skill asks the one question the script takes as a flag, "One job or separate jobs?", for a new project, and nothing about papers for a new thread; a request that cannot be asked takes the default, one job. It resolves the request, runs the script and commits for you. Naming a project in a request follows the same split: for one job its name alone is enough, and "open Acme" opens the hub's resume point and lists its threads; for separate jobs its name does not say which job is meant, so "open Marketing" asks which thread, naming them, and a question about it searches every thread under it and says which thread each part of the answer comes from. If the party doesn't exist yet, it offers to add a row to `System/context.md` first. A party is an index: a wall belongs to a zone, so work that must stay apart goes in separate walled zones. In the Garrick app, *New project* needs only a name; the party (or *New party…*, which adds it and commits its row on its own first) and the first thread (none unless one is named) are optional.

## Another zone

The installer makes the zones you name at the start. To add one later, run this from the workspace root:

```sh
python3 System/tools/scaffold.py zone "Garden" --holds "The house and the garden"
```

It makes the zone the way the installer does. It copies the zone template in `System/templates/zone/` to `Zones/Garden/`, with its `AGENTS.md`, `Todo.md` and `Inbox/`. The new folder is its own git repository, with a first commit under the same name and address as the rest of the workspace, the skill links for both assistants, and the wall check before every commit. The words after `--holds` go into a new row of the Zones table in `System/context.md`.

The script checks the name first, as it does for a project: it refuses one that can't be said aloud, or that already exists or sounds too close to another zone. It commits the new zone, but not the change to `System/context.md`, which belongs to the workspace's own repository. Commit that from the workspace root:

```sh
git add System/context.md
git commit -m "Zone Garden"
```

A new zone is walled. `--open` makes it open, and `--walled` says so outright. To change the flag of a zone already in the table:

```sh
python3 System/tools/scaffold.py zone --name Garden --walled     # runs the workspace check and lists what now crosses
python3 System/tools/scaffold.py zone --name Garden --open       # says how many files it releases; writes only with --yes
```

With an assistant, just ask: "add a zone called Garden, for the house and the garden." A new zone has no parties yet. Add the ones its work needs to the Parties table, with the new zone in their Zone column.

## Opening and wrapping

Open a terminal in the workspace and start your assistant: `cd ~/Garrick`, then `claude` or `codex`. A zone or `Wikis/` works as a starting folder too; each is its own repository and carries the skill links.

- **"Open Acme pricing"** reads that thread's Resume here block and answers in two sentences: where it stands, and the next action.
- **"Wrap Acme pricing"** (or "close X", "wrap it", and when something cuts in "I'm being interrupted", "hold this" or "hold Acme pricing": all the same wrap) saves where the thread stands. Your assistant writes only what needs judgment: the new Resume here block, the dated entry, which Todo lines to add or tick, and, where it keeps a memory of its own in a folder the command knows (Claude Code's `memory` folder under `~/.claude/projects/`), the path of this thread's entry. The command words that pointer itself, from the zone, project, thread and the note's path, so none of the assistant's words reach a folder every zone's sessions load, and it never rewrites a file that is not its own pointer. The words go in a small file beside the note, `.wrap-` and eight or more random letters and digits, which the command removes as soon as it has read it. One command, `python3 System/tools/wrap.py`, does the rest in order: it takes the lock, rewrites the block so it describes now, adds the dated entry below it, ticks and adds the Todo lines, moves old entries to history, archives the lines ticked on an earlier day, stages those files by name and commits them in that zone's repository through its hooks. A line is ticked as it was written, with its `✅` date and nothing added: what came of it goes in the dated entry, and work that was never on the list gets no line at all. The steps did not change; only who carries them out.
- **The receipt.** The command ends in one sentence, and exits 0 only for the first: *saved*; *refused*, with the zone's hook sentence, when the wall check stopped the commit; *conflict*, when another session changed the zone or the note while the wrap ran; or *failed*, with the reason in plain words. Anything but *saved* puts every file the wrap wrote back, so a second run starts from the note as it was, and your assistant says what happened instead of doing the steps by hand. A wrap never commits in a repository it did not change, and never writes outside the thread's note (or the hub, for a project that keeps its resume point there), its zone's `Todo.md` and `archive/`, the history files beside the note, the lock and finish records, and the memory pointer.
- **A project in `System/`.** A project that lives in `System/` is not wrapped by the command, because a wrap works on a thread or hub inside a zone, and there is no wrap by hand: your assistant says so and stops. To wrap it, move it into a zone first.
- **A wrap from another zone's folder.** A session started in a walled zone's folder saves only that zone's work. A wrap or a checkpoint that names another zone is refused, however the words are given, and nothing is written; do it from a session at the workspace root or in that zone. A session at the root, in `System/` or in an open zone is not limited this way.
- **"Close for the day"** (or "I'm done for today") has every session used today wrap its own thread, one at a time: cmux tabs, other sessions your assistant can reach, and this one. A session that is mid-turn or waiting on a question is skipped and named, and one that cannot be reached is listed with its folder so you wrap it there. You get one line per session: wrapped, with its thread and next action; skipped, with why; or not reachable. Nothing is quit: quitting cmux or an app stays your Cmd+Q.
- **"Start the day"** (or "restore my tabs") needs nothing run where cmux holds your tabs: open cmux, and each tab that ran an assistant comes back in its own session, resumed by cmux. A tab at a bare prompt means cmux never quit; check with `pgrep -l cmux`, quit it, and open it again.
- **No question, and the wrap in the background.** A wrap asks nothing: it starts at once. *Keep in mind* is written from the session, or `nothing`, and what you say with the request ("wrap it, I was leaning towards the lower tier") goes into it as said. Where your assistant can run work in the background (Claude Code can), the wrap runs there and you are free to leave; where it cannot, the wrap runs in front, as it always did. Either way it is the same command, so Claude Code and Codex wrap the same way. A second wrap of the same thread cannot start while one is running. "Close for the day" and the band's *Close* run in front and ask nothing, since they end the session once the wrap has finished.
- **"Is there a thread on freight?"** (or "find freight") looks for the name before you start something: every project and thread in every zone, live, parked or finished, by name and spoken form. It answers with the live ones first and offers to wake a parked one; it never makes or opens anything on its own. The [Garrick app](app/overview.md) has the same search in a box on its Threads card.
- **"Rename X to Y"** takes a thread's history files with it, renaming each, its `parent:` link, its heading and the link line.

A thread that was just created has no history, so opening it only tells you its Resume here block is still blank. Do some work, wrap it, and the next open has something to say.

While a wrap runs, the command holds a small lock file in `System/generated/` (`wrap-<note path>.lock`), which it removes when it ends; a lock older than ten minutes counts as gone, so a wrap that was killed does not block the thread for good. It is never committed. A `.wrap-….json` file beside a note holds the words of a wrap whose command has not run. The command refuses one that is more than ten minutes old, and the next open or wrap of that thread removes it; one whose words do not read stays, and the open names it. The time a wrap finished (`wrap-<note path>.done`) is written only once the wrap's commit has succeeded: a wrap that failed or whose commit was refused releases the lock and records nothing, so the band still offers *Wrap*.

After the new dated entry, the wrap command runs `history.py` on the note: entries older than `history-months` (6) go to history files, then the oldest until the note is under `note-max-words` (4,000); the newest five always stay. It confirms every moved line is in a history file before it finishes, and puts the note back if not. It is part of the wrap's commit. If the Resume here block is over `resume-max-words` (400), `resume-trim` decides what happens. With `auto` your assistant writes the shorter block, 75% of the limit (300 words at 400), before it makes the call, and says so in its reply. With `ask`, the default, it writes the block it wants, the receipt says how many words it is over, and your assistant offers a shorter one as a diff and writes it, as a wrap of its own, only on your yes. The command itself never trims. A note with another session's uncommitted changes is held and said so. The nightly run never trims, whatever the setting says. Park moves old entries first, in a commit of its own, and leaves the block alone.

`history.py` has three actions. `dry-run [--scope PATH]` lists every note it would trim with words before and after, and writes nothing. `apply [NOTE...] [--scope PATH] [--commit MESSAGE]` does the move. `resume NOTE` gives the block's words and limit. A note with no `---` rule under State of play, an unreadable entry date or a history file it did not write is skipped and said.

The full procedure, including how it resolves a mangled or ambiguous name, is `System/skills/threads/SKILL.md`, which names the reference for each request in `System/skills/threads/reference/`.

### Also understood

- **"Back"** (or "where was I") resumes the thread whose note was written most recently and is not finished or parked.
- **"What's next"** offers one thing worth doing next.
- **"Catch me up"** says what changed in a zone's threads while you were away.

## What a project published

A deck or a workbook that leaves the workspace, copied to a shared cloud folder where colleagues read or edit it, gets one row in `Deliverables/published.md`, in its project: the date, the file, where it went, who received it, and which copy counts from now on (`share` when colleagues edit it there, `here` when they only read it). The `threads` skill adds the row when a wrap finishes such a deliverable, and asks who edits it next. A project that has no ledger yet gets one copied from `System/templates/published.md`, so every project's ledger opens with the same shipped explanation rather than one written fresh each time; two projects across a wall are then not quoting each other.

```markdown
| Date | File | Destination | Recipients | Authoritative |
|---|---|---|---|---|
| 2026-10-01 | `260930 - Pricing deck.pptx` | `Decks/Pricing deck.pptx` | Dana, Owen | share |
```

Only the first word of the last cell is read, so a clause may follow it: `share, Dana edits the wording there`. A row is never deleted, since it is the record of what left: when a copy comes off the share, or a newer version takes its place, its date cell becomes `withdrawn 2026-10-14` or `replaced 2026-10-14`, and a file that went out by mail, never onto a share, gets `sent 2026-10-14`. Such a row is history, never compared. A project with `layout: thread-first` keeps one ledger per thread, in `Threads/<Thread>/Deliverables/published.md`.

The file is a path under `Deliverables/`, or from the project's own folder when it is kept elsewhere, such as a thread's working folder (`Threads/Pricing/Shared Notes/Rates.xlsx`). The destination is relative to the folder the hub names in `shared: <link>/<path>`, through a link you make once in the zone's `.shared/` folder (`ln -s "<the provider's folder>" Zones/Work/.shared/team`), which the zone's `.gitignore` keeps out of its history; never write the provider's own path into a note, since it changes when an account or library is renamed. `<link>:<path>` reaches another linked folder, and a destination that is a folder (`Decks/`) holds a copy with the file's own name. `python3 System/tools/drift.py` then compares each file with its shared copy and reports only real differences: an Office file is compared by its content, not its bytes, which a shared library rewrites on every upload. A copy kept online only is never downloaded, only reported as unchecked. A second copy a sync conflict left beside a published file, such as `Terms (1).docx` or one with `conflicted copy` in its name, is reported by its name alone. A row ending in `here` whose copies differ has drifted: someone edited a copy nobody was meant to edit. A row ending in `share` whose copies differ is reported as `behind`, the project's copy behind the share, since that is what the ledger expects once colleagues save there; it is listed after the rest and does not make the command exit 1. With `--save` the Garrick app lists what drifted, and leaves out what is only behind. macOS keeps scheduled jobs out of cloud folders, so run it from a session or the app.

## The check

For app users, ask “Run the workspace check and explain any findings.” The command below does the same. A clean result covers the implemented checks, not a guarantee against every disclosure; see [coverage and limits](principles.md#what-the-check-covers).

```sh
python3 System/tools/check.py
```

Tests the workspace against every rule a machine can check. `python3 System/tools/check.py --walls-cases` instead runs the table of wall cases (`System/tools/walls-cases.md`) against your own Parties and Zones tables, with your tags in place of the fixture's roles, and says which case, if any, your tables answer wrongly. A project whose hub names no `party:` is an error, and the commit hook refuses any file in it until the hub names one (see [Principles](principles.md#one-decision-for-every-point)).

The check covers:

- a `CLAUDE.md` in or above the workspace, which stops Claude Code reading `AGENTS.md`;
- a missing `AGENTS.md` at the root or in a wiki, and instruction files that drift: an `AGENTS.md` or `AGENTS.local.md` past its word budget, `System/rules.md` past 8,000 characters, the same sentence copied into two instruction files, or a hand-written list of skills, or of a zone's projects, that no longer matches the folder, counting Garrick's file and the local one beside it together (warnings);
- one of Garrick's instruction files, `System/rules.md` or an `AGENTS.md`, that differs from what Garrick shipped: your own text belongs in the local file beside it. Also a local file Garrick's does not point to yet, and passages an update's split left to settle (warnings);
- installer placeholders left unfilled (an error: the install did not finish; files git ignores are skipped, and so is a Garrick checkout kept in a project, cloned or unpacked from a release, whose templates hold them by design). The message puts each name in backticks, so a note that keeps the check's output is not read as unfinished. Once the install has finished, a placeholder in the body of a note of your own is a warning, since it may be quoted: put it in backticks. A file Garrick writes, and a note's frontmatter, keep the error. `scaffold.py` refuses to make a project, a thread or a zone whose template would still hold a placeholder once filled, and names it;
- a person in `System/names.md` or `System/context.md` naming a tag that is not in Parties, or a mail domain that is webmail or listed for two parties, or no Aliases table, in `System/names.md` or `System/context.md` (warnings);
- a learned entry that does not say where it came from: a memory entry, in the folder `memory` names in the check settings, with no `source:` or `created:`, or a Learned cell in `System/context.md` or `System/names.md` that does not read as `YYYY-MM-DD, source`; and one whose only source is inbound, a mail, a transcript or a page, which nobody has confirmed (warnings);
- a skill one of the assistants cannot find from the root, a zone or a wiki, through the repository's skill link or your own; two assistants that see different skills in one place; a `model` that names a version rather than a tier; a skill copied from elsewhere whose `VENDORED.md` names no source commit (warnings);
- a zone that is not its own git repository, or has no `AGENTS.md` or `Todo.md`, or no pre-commit wall check, or a pre-commit wall check with no `pre-merge-commit`, `post-merge` or `post-rewrite` beside it (a warning; `--install-hooks` puts it back), or no `Inbox/` (a warning); a git repository inside a project that has a remote and no wall check (a warning; `--install-hooks` adds it);
- a zone or the Wikis repository whose own hooks git skips, because `core.hooksPath` points somewhere else (a warning);
- names that will not work as names, a name that does not say how it is said and whose note gives no `spoken:` form (a warning), or siblings that sound alike;
- project and thread notes missing their frontmatter or required sections, or naming a party that is not in `System/context.md`, or with a status no tool reads (active, parked or done), or a `created` or `updated` date not written YYYY-MM-DD; a hub or thread note renamed `-v2`;
- a hub that does not link one of its threads, or lists a finished one outside `## Finished`, a project of separate jobs with a folder outside its threads, and a project that is one job with a thread keeping `Sources/` or `Deliverables/` of its own (warnings; `scaffold.py layout --join` moves the last one's papers up);
- deliverables without a date prefix, in a project's `Deliverables/`, a thread's own, or their `archive/` (build intermediates, scripts and a `README.md` are left alone);
- a deliverable of an anonymous project that names another party of its zone, one of their people, or a name its hub keeps out, Word, Excel and PowerPoint files included (a warning);
- a link or a path in a live Resume here block, a thread's or a hub's, that leads nowhere (a file in code checked out inside the project counts as there, and a path under `System/generated/` is not checked), or a block still holding the template's prompts, or files added to a project more than two weeks after its resume point was last updated (warnings; parked threads are skipped);
- a line of a live note that writes a link that opens Obsidian, whatever app you chose, named by its file and line (a warning; a wiki's `raw/`, an `archive/` folder and a project's `Sources/` and `Deliverables/` are not read, nor a link in a code span or a code block; [nurture](#nurturing-the-context) offers to write the ones that lead to a file as links to it);
- in a zone's `Todo.md`, an action whose thread link leads nowhere, a date with text after it, the example action the list was started with still there under real ones, an Inbox that grew by more than twenty in a week, a ticked line the zone's history never held open, which is a record of work done or an outcome written onto the tick, a line longer than 200 characters as a reader sees it, a thread with more open lines than its cap (`todo-thread-cap`, five), or a Waiting on line that names no open line of yours in its thread (warnings; a zone with no history of its list is not asked about ticks);
- a link from one zone into another (an error), a note that writes the full path of a cloud-synced folder, and a link to a page name both wikis hold that does not say which (warnings);
- a page in `System/generated/` that is committed (an error), or a root `.gitignore` that does not name that folder (a warning);
- meeting and mail pages missing a zone, or naming two walled zones together (a warning), or with a date not written YYYY-MM-DD;
- person pages without a known party (`party: none` is allowed), or repeating eight or more words from a meeting (a warning);
- in the Meetings wiki, two entity pages naming the same `party:`, subfolders included, or going by one name in their titles, `aliases:` or file names; a person page with no `organisation:` where it could have one, or one that is not exactly `[[wiki/entities/<slug>]]` or leads to no entity page (warnings); and an entity or people page whose sources sit in two walled zones (an error of the walls check, which the commit hook refuses too);
- anything committed from a zone's `Inbox/` (the zone's pre-commit hook refuses it too) or from `Wikis/Meetings/raw/inbox/`, a recording in either instead of its transcript, or a copy left behind after an item was filed;
- a file in a project's `Sources/` that came from mail with no finished page in Meetings: an attachment, found by its exact bytes, or a whole saved mail. A mail intake saved as material (`file-to-project --as-material`) carries its parties in an `X-Garrick-Parties` header instead, an index for mail routing only: no check reads it as a wall;
- a file that carries a walled zone's material into another zone: it links to, embeds or names the path of a file of another walled zone, or a Meetings page of one, or is a copy of one made whole. A link to a meeting page with no zone is an error whatever the walls. The finding names the file and the other zone, never the words that matched;
- a Knowledge page that links into Meetings, or carries `party`, `parties` or a `zone` (a warning);
- a raw record changed after it was filed, unless you accepted that change in the check settings (a rename that leaves its content as it was, or a move into `dormant/raw/` or `archive/raw/` when it fades, is no change);
- a hub or thread note over `note-max-words`, a Resume here block over `resume-max-words`, and, for pages filed after `meetings-concise`, a meeting page over `meeting-max-words`; each names the note and both counts (warnings);
- a `.new` file an update could not merge by itself and left beside one of yours, waiting for you to choose, a version stamp that does not read, or one of Garrick's own tools in `System/tools/` changed here (warnings).

It reports two kinds of finding. An error breaks a rule; a warning is something to look at, such as a deliverable without its date or a project without a party. Plain text by default, grouped by check; add `--ear` for a three-sentence version meant to be read aloud, or `--json` for another program to consume. The exit code is 0 when there is no error, warnings included, 1 when there is at least one, and 2 when no workspace is found.

`--quick` runs every check but one part: the comparison of wording, whether a project file, a person page or a Knowledge page repeats a meeting. That part reads every meeting and project file, and on a workspace with a few hundred meetings it is most of the time a check takes. The commit hook still compares the wording of whatever is committed.

### Check settings

A hub's frontmatter can change what is checked in its project:

| Key | Means |
|---|---|
| `layout: thread-first` | The project is separate jobs: everything sits inside the threads, each with its own `Sources/` and `Deliverables/`; nothing but `Threads/` at the project's top, and no resume point in the hub. `scaffold.py project --separate` makes one, and `scaffold.py layout --split` or `--join` switches a project |
| `anonymous: true` | The project makes things that name nobody: its deliverables are read for the other parties of its zone, their people, aliases and domains. A list, such as `anonymous: [Cedar Labs]`, adds names to keep out |
| `share: <folder>` | The project's files also live on a shared drive. A path in its resume points that is not here is not reported |

A project about the workspace itself can live in `System/<Project>/`, with `type: project` and no zone or party.

`System/garrick-checks.json` holds the rest. It is optional, and so is every key in it:

```json
{
  "parent-links": ["Work"],
  "note-links": ["Work"],
  "todo-labels": ["Work"],
  "word-budgets": {"root": 1000, "other": 1200},
  "retired-skills": {"old-wrap": "threads"},
  "raw-accepted": {"Wikis/Meetings/raw/260310-acme-kickoff.txt": "4f2a91c"},
  "as-shipped": ["System/tools/"],
  "todo-expire-days": {"Work": 14, "Personal": 30},
  "todo-inbox-order": "thread",
  "todo-chase-days": 0,
  "todo-thread-cap": 5,
  "memory": "~/.claude/projects/-Users-sam-Garrick/memory",
  "nurture-weights": {"judgment": 2},
  "nurture-threshold": 60
}
```

- `parent-links`: zones where every note in a project, other than its hub and its `Deliverables/published.md`, carries `parent:`, a link to its thread note or hub, so a graph of the notes attaches it to the project.
- `note-links`: zones where hub and thread notes name another note as a wikilink, never as a path in backticks, which draws no link in the graph.

[Nurturing the context](#nurturing-the-context) fixes two of these on a yes: a path in backticks that leads to exactly one live note becomes `[[<path>]]`, and a note inside a thread's folder gets `parent: "[[<Thread>]]"`. A note at the project's own level could belong to the hub or to any thread, so it waits for you, as does anything under `Deliverables/` or `Sources/`.
- `todo-labels`: zones where every open action in `Todo.md` opens with its thread's link.
- `word-budgets`: the most words the root `AGENTS.md` (`root`) and the others (`other`) may hold; 800 and 1000 otherwise. Each `AGENTS.local.md` has the same budget as the `AGENTS.md` beside it, counted on its own.
- `retired-skills`: a skill you retired, and the one that does its job now. The check reports the old one if its folder comes back, a link to it stays, or an instruction still names it.
- `raw-accepted`: a raw record you changed on purpose, and the commit of that change. Only a later change is reported.
- `as-shipped`: the files Garrick ships that you never change here, by the start of their path; `System/tools/` otherwise. A change to one belongs in Garrick, or the next update leaves its version beside yours.
- `todo-expire-days`: the days an untriaged line waits in a zone's `Todo.md` before the `todo` skill moves it to the expired archive; 14 otherwise. A number, or one per zone.
- `todo-chase-days`: how many days ahead the `todo` skill's sweep sets `⏳`, the day to chase, on a Waiting on line whose source gives none; 7 otherwise. `0` writes none: the line stays untriaged until you date it, and expires after the zone's days if you never do. A number, or one per zone.
- `todo-thread-cap`: how many open lines one thread should hold in a zone's `Todo.md`; 5 otherwise, `0` for no cap. A soft cap: Distil merges before it adds above it, and `check.py` warns about a thread over it, but no line is ever dropped. A number, or one per zone.
- `todo-inbox-order`: how the `todo` skill orders the Inbox. `first-seen` keeps each thread's lines together where the thread first appears; `thread` sorts them by the thread's name, as a Tasks query sorted by description shows them. A word, or one per zone.


- `memory`: the folder where your assistant keeps a memory of its own, or a list of them: absolute, from your home (`~/`), or from the workspace. Garrick does not guess where a harness keeps it. For Claude Code it is the `memory` folder under `~/.claude/projects/`, in the folder named for the workspace's path with each `/` written `-`. Without it, the check reads no memory, and `correct.py` searches none. Every Markdown file in it is an entry, but for an index the harness keeps beside them (`MEMORY.md`, `index.md` or `README.md`).

- `nurture-weights`: what each kind of finding weighs in the [context debt](#context-debt), by kind: `wall` 10, `attribution` 5, `correction` 5, `judgment` 1 and `mechanical` 1 otherwise; a copy behind the share and a page that would fade weigh 0, and a kind not named weighs 1. Name only the kinds you want to change. A weight that is not a number of zero or more is left as shipped.
- `nurture-threshold`: the context debt above which the nightly digest says so; 40 otherwise.
- `tidy`: `auto` (the default) or `ask`. What Garrick does with a note over `note-max-words` and a Resume here block over `resume-max-words`. With `auto`, after a Refresh you asked for in the app, Garrick tidies the page itself: a note's older entries move to history, and the Resume here block is shortened by the one-file background edit, each in one commit that the Context card lists with *Undo*. When a try did not work or left the page still over its limit, the page goes to the closed line of the Context tab with the reason, and nobody is asked. With `auto` the nightly run also tidies up to 10 pages, for up to 3 dollars ([What the night tidies](extras/scheduled-jobs.md#what-the-night-tidies)). A page you left as it is is never touched. A read you did not ask for, the app's own reads and a background process shorten nothing. A tidy-up that finds changes of another session in the page's zone or wiki that are not saved yet, or a page that changed since Garrick read it, changes nothing, and the closed line says so. A meeting page, a to-do list and the memory index are never tidied; with `auto` they stand in the closed line: their text comes from outside, or no background edit reaches them. With `ask`, a note and a Resume here block are questions too, as before. Any other value counts as `ask`.
- `resume-trim`: `ask` (the default) or `auto`. What an attended wrap or Nurture does with a Resume here block over `resume-max-words`: `ask` proposes a shorter block as a diff and writes it on your yes; `auto` trims it by the same rules, to 75% of the limit, and reports what it changed. Any other value counts as `ask`, and a headless run is always `ask`.
- `history-months`, `note-max-words`, `resume-max-words`, `meetings-concise` (a date: the day the concise format was turned on) and `meeting-max-words` (450): how old an entry must be, how long a hub or thread note and a Resume here block may be, and when and how long a meeting page may be. See [Opening and wrapping](#opening-and-wrapping).

The check reports a settings file that does not read, a key it does not know, a zone it names that does not exist, and a memory folder that is not there.

The walls part also runs before every commit. The installer puts a git hook in each zone and in `Wikis/` that runs `check.py --staged --walls-only` on the files being committed, as they are staged, and refuses the commit with one line naming the file and the wall, and ending with the fix for that kind of refusal: usually take the material out and commit again. The first commit in a zone reads every meeting and project file, which on a large workspace takes a while; the hook keeps what it read in the zone's `.git` folder, so after that it reads only what is being committed and what changed since. When a file has one refusal, the line is the whole report for it; when it has several, the hook prints one line with the kind of each (`2 name, 1 link`) and a count. A line with the command that lets a refusal through, once, comes first, written to run from the folder the hook runs in, so the refusals stay the last lines. `check.py allow <path>` lists a file's refusals with their ids; `check.py --staged --walls-only --verbose`, run from the zone folder, prints every refusal on a line of its own. `check.py --changed <revisions>` is the same walls check, read only, over the files the named commits changed (`A..B` is what changed from A to B): the `post-merge` and `post-rewrite` hooks run it after a merge, a fast-forward, a rebase or an amend, and it reports and never refuses. `--after merge|rebase|amend` says what brought them in, which decides how its report says to undo it. `check.py --refusals` prints the last 30 days of wall refusals from `System/generated/walls/refusals.jsonl`, counted by kind, with the days they fell and how many a commit followed within ten minutes; it prints nothing when there is no record, and it runs no check.

A refusal that is a false alarm can be let through once, with a record:

```sh
python3 System/tools/check.py allow Zones/Work/Acme/Notes.md          # lists the file's refusals, each with its id
python3 System/tools/check.py allow Zones/Work/Acme/Notes.md 3f9a1c2b7d
python3 System/tools/check.py allow --remove Zones/Work/Acme/Notes.md 3f9a1c2b7d
```

The allowance is written to `System/walls-allowed.json` and committed in the workspace's own repository, with the day and who wrote it. It holds for that one refusal in that one file, only while the file is as it was allowed: edit the file and the refusal comes back, and an allowance for one refusal does not cover another in the same file. It is written from a terminal you type in (not from a shell with no terminal, as an assistant's is), never by an assistant, and the Garrick app has no button that writes one, only *Remove*: an assistant that meets a refusal names the files and this command, and stops. A refusal about something that could not be read, or a file waiting in an inbox, cannot be allowed. [Allow once](enforced.md#allow-once) has the file's format.

An application's install path that a walled zone also holds, such as `/Applications/Birch Viewer.app/Contents/MacOS/Birch Viewer`, no longer holds a file back: the repeated-wording check does not count a path of one application as words. Anything else the check holds back is passed with `check.py allow`, from a terminal.

`git commit --no-verify` skips the check altogether; it exists for the rare deliberate case, it is yours alone, and your assistant is told never to use it unless you ask.

## Nurturing the context

The check reports and changes nothing, so its warnings pile up until nobody reads them, and the ones nobody reads are the ones that matter later: a meeting page with no parties can't be used in any project, and a link broken by a rename cuts a thread off from its history. Say "nurture the context", or name a scope: "nurture Work", "nurture Acme", "nurture the meetings". The `nurture` skill gathers every finding for that scope from the tools that already exist, and works through them with you, sorted by what a fix needs:

| Kind | Examples | What happens |
|---|---|---|
| Mechanical | a link broken by a rename, with exactly one candidate in the repository's history; a deliverable without its date prefix, dated from the commit that added it; a thread missing from its hub's `## Threads`; a status synonym (`paused` for `parked`); a note path written as code that leads to exactly one live note in its zone, and not into another walled zone, made a wikilink; a link that opens Obsidian, in a live note, written as a relative link to the one file it leads to, not into another walled zone (a link that leads to no file, to a file that is not a note or into another zone stays, and is named; a link in a note that is a symbolic link, has another name for the same file, or sits in a folder that is a link is never written through); a note inside `Threads/<Thread>/` with no `parent:`, given `parent: "[[<Thread>]]"`; a history file's older `parent:` link, written in the current form; the papers a thread of a one-job project keeps of its own, moved into the project's (the Join, one commit with Undo; a name the project has already is left for you to place) | Listed, then applied on one yes, one commit per repository |
| Attribution and category | a meeting page with no zone; a person under no party; a page in the wrong wiki or of the wrong `type`; a thread marked done with no outcome | One line each: a proposed answer and a question. Never a guess across a wall |
| Parked pointer | the memory pointer of a parked or done thread, still in the memory index | Moved to `parked/` in the memory folder and its line taken out of the index, on your yes and never at night; nothing is deleted. A line over 160 characters is judgment |
| Correction | a value written down wrong, which you correct as you go: "that's wrong, it's acmecorp.example" | Every live copy listed as one finding, then corrected on one yes, one commit per repository |
| Wall | a file that links to, embeds or names the path of a file of another walled zone | The file and the wall, never the material; taken out only on your yes |
| Judgment | a stale resume point, a drifted copy, an orphan page, two pages that disagree | Reported, with the page to open |
| Behind the share | a published file whose ledger row ends in `share`, and whose copy here differs from the shared one | Listed last, as low urgency; nothing to fix, and never in the morning digest |
| Fading | wiki pages old enough to leave working memory, or a faded page linked again | How many, per wiki, and what to say; see [Fading](#fading). Nothing moves without a written proposal and your yes |

A note over its cap is a mechanical finding, listed with words before and after, which the nightly run may apply. The Join of a mixed project's papers and the rewrite of links that open Obsidian are applied only on your yes, never at night. `check.py` warns about each line of a live note that writes such a link, with its file and line; the rewrite never touches a wiki's `raw/`, an `archive/` folder, or a project's `Sources/` and `Deliverables/`. `python3 System/tools/nurture.py links` counts them and changes nothing; with `--yes` it rewrites only these. A Resume block over its limit is judgment.

Behind it is one tool, which adds no checks of its own: it runs `check.py --json`, `wiki_lint.py` for both wikis and `drift.py`, and sorts what they find.

```sh
python3 System/tools/nurture.py --scope "Zones/Work"          # list, change nothing
python3 System/tools/nurture.py fix --scope "Zones/Work"      # what the mechanical fixes would change
python3 System/tools/nurture.py fix --scope "Zones/Work" --yes
python3 System/tools/nurture.py correct --scope "Zones/Work" --old acme-corp.example --new acmecorp.example   # add --yes on your yes
```

A scope is a path from the workspace's top: a zone, a project, a thread, or `Wikis/Meetings` or `Wikis/Knowledge`; none means the whole workspace. `--ear` says the list in at most three sentences. `fix --yes` commits in each repository only the files it changed, named one by one, so what another session has not committed stays out of it, and it leaves alone any file that has changes not committed. Each commit goes through the repository's wall check; one it refuses is put back. Every run writes `System/generated/nurture/<YYYY-MM-DD>.md`: what was fixed, what was asked and answered, and what is left. The wikis' *Lint* is unchanged: "lint the meetings" still writes its own report and changes no page, and nurturing a wiki runs it. The lint also lists every line under an *Open* or *Open issues* heading on a page and, on one yes for the whole list, turns each line into a [question file](app/context.md) with the page as its origin, carrying the page's own zone and parties. A page with no zone or parties gets no question, and the lint says why. A line already asked is not proposed again, and no page is changed.

A correction is the one kind no check finds: you give it, answering a finding or saying it outright during a pass. `nurture.py correct` hands it to the same tool as [Correcting a value](#correcting-a-value), so it finds and fixes every copy the same way, and records the copies, the commits and your yes in the day's report. With a scope, a copy in a file of another walled zone, or in one whose zone can't be told, is left out and left alone: the run says the sentence the rules give for a wall, once, and nothing else about it, no file, party or count. A copy in a file another session has changes in is held.

With the [scheduled jobs](extras/scheduled-jobs.md#nurturing-the-context-each-night) extra, the mechanical kind can also be applied every night, with nobody watching. Nothing of the other kinds changes until you are there, and a correction never runs at night.

### Context debt

Each finding a run leaves weighs by its kind, and the sum is the workspace's *context debt*: a wall 10, an attribution question or a correction 5, a judgment finding or a mechanical fix not yet made 1, and a copy behind the share nothing. A mechanical finding stops counting once it is fixed. The weights were set from Nurture's runs on a working workspace, and `nurture-weights` and `nurture-threshold` in the [check settings](#check-settings) change them. Each day's record, `System/generated/nurture/<YYYY-MM-DD>.json`, keeps the debt by kind and by scope, a zone, a wiki or System, so its trend can be read back without running anything: the [Garrick app](app/context.md) shows the figure in one line on its Context card, *Context debt 34, under the threshold of 40*, and the morning digest says it when it is over. A run of the whole workspace measures it; a scoped run, "nurture Work", replaces only its own scope's part of what stood before. When the debt is over the threshold, 40 unless you set another, or has kept rising for a week, the nightly job's morning digest adds one line, such as `Context debt 42, up from 18 last week, mostly attribution in the Meetings wiki. Say "nurture the meetings".` A wall is in the digest whatever the total.

### Reviewing the context

Nurture runs every night, so the way to review the context is to answer what it leaves. Say "review the context with me", or "review the latest audit with me", and the assistant opens the Garrick app's [Context tab](app/context.md#the-context-tab), with the line of the scope you named in front. *Go through them* asks each wiki question, proposed verdict, decision to review and finding one at a time: a wiki question has a field for the answer and *Later* with its day, and a finding you want to talk through has a text field that hands your words to a session. "Nurture the context" stays a spoken command, for a scope the nightly run does not cover or for a run during the day.

A record that an older release left, `System/nurture-review.md`, is read once: each row it deferred to a coming day becomes a *Later* row, and the file is removed in a commit of its own (`nurture.py import-review`, which the nightly run also does). Nothing keeps a record of decisions any more: the day's Nurture report holds each answer.

## Fading

Both wikis only grow, and every question starts by reading their index. So old pages fade out of working memory, by age, kind and use, and stay where a search can still find them. Nothing is deleted.

| Grade | Where, inside the wiki | Who reads it |
|---|---|---|
| Working | `wiki/...`, its raw record in `raw/...`, listed in `wiki/index.md` | every question, briefing and search |
| Dormant | `dormant/wiki/...` and `dormant/raw/...`, listed in `wiki/index-dormant.md` with its date, the day it went dormant and why | a search that reaches back, and says "from older notes" |
| Archived | `archive/wiki/...` and `archive/raw/...`, in no index | only when you ask: "search the archive", "what did we say about pricing in 2025" |

Say "fade the meetings", "fade the library" or "what would fade". The `nurture` skill writes the list of what would go dormant, go to the archive or come back, grouped, each with why, and moves nothing. The first fade on a wiki stops there: read the list, and where it is wrong, change `System/retention.local.md` or the settings. After that, one yes applies exactly what the written list holds and still qualifies. Say "keep X" to keep a page in working memory for good.

```sh
python3 System/tools/fade.py propose --wiki Meetings                   # writes System/generated/fade/Meetings.md; moves nothing
python3 System/tools/fade.py apply --wiki Meetings --id <id>           # the id is at the end of the written proposal
python3 System/tools/fade.py keep --page "Meetings/wiki/sources/260310-acme-kickoff.md"
python3 System/tools/fade.py counts                                    # what each grade holds, and what would move
python3 System/tools/fade.py list --wiki Meetings --grade archived     # every archived page, with its date
```

- **Age** counts from the page's own `date:` (a meeting) or `published:`, else `date:` (reading), or the date its file name starts with, never from when the file was last opened or changed, so filing a page again does not make it young. A date that gives only a month or a year counts from the end of it, and a page with no date never fades by age.
- **Kind** sets the pace. Meetings and mail go dormant at 6 months and to the archive at 18; newsletters and articles at 3 and 12; reports, standards and other reading at 24, and never to the archive. Reading that came by mail counts as a newsletter.
- **Use** pins a page: one linked from a live thread, from a live project's notes or from an open line in a `Todo.md`, or carrying `pinned: true`, never fades. A dormant page linked again from one of those, or linked afresh from a working page, is proposed to come back with the next fade, and comes back on your yes. Opening, reading or quoting a page brings nothing back. An archived page comes back only on "keep".
- **`superseded:`**, a link to the page that replaces it or a short reason, keeps a page out of working memory whatever links it, and it never comes back by use. The reason shows beside it in `index-dormant.md` and in `fade.py list`, and `fade.py propose` names each page it would move for it apart, with the reason, so you can leave one. A page a correction fixed carries `corrected:` instead, which changes nothing about fading.
- **Person, entity and concept pages** never move. Each keeps an `## Earlier` section listing what faded, under two lines the assistant writes. A person page lists a meeting only when every party of the meeting is the person's own, and by its date alone, never its title, since a person page is read on both sides of every wall.
- **Pages that share one record**, the halves of a split call, move together or not at all.

Every grade change is a move: the page and its raw record are renamed, and every link into them, from both wikis and every zone's notes, is pointed at the new path, so nothing breaks: a wikilink, a link that opens Obsidian and a relative Markdown link. Of the page itself only its own relative links are written again, since they are read from where it stands. A link in code, in `raw/` and, for a relative link, in an `archive/` folder stays as written. A link written with a path keeps its spelling around `dormant/` or `archive/`; a bare `[[260310-acme-kickoff]]` gains the path and keeps what it showed. The proposal lists each page's derived copies: the pages that go with it, the notes and ticked actions whose links are pointed at its new path, what stays as written, and the person and entity pages that list it. A note another session is changing holds every move it links, with why. One commit per repository, the wiki's first; a refused one puts everything back.

Where a folder that holds a wiki is an Obsidian vault (the workspace, `Wikis/`, or the wiki itself), the fade adds `dormant/` and `archive/` to that vault's excluded files, after any you set, so faded pages leave the graph and the default search as well as the index. A vault opened later gets them with the next fade, or at once with `python3 System/tools/fade.py filters`. In `.obsidian/`, git leaves out `workspace*.json` and `graph.json` and keeps its other settings in the history. After a file in the vault's `.obsidian/` was changed, reopen the vault, or Obsidian may save its own copy over the change.

The settings are `"memory"` in `System/garrick-settings.json`, and `fade.py settings` prints them merged over the defaults:

```json
"memory": {
  "wikis":  {"Meetings": true, "Knowledge": true},
  "kinds":  {"meetings": {"wiki": "Meetings", "types": ["meeting", "email"], "domains": [], "dormant": 6, "archived": 18}},
  "pins":   {"thread": true, "project": true, "todo": true, "pinned": true},
  "wake":   true,
  "reach":  "dormant",
  "related": true,
  "nightly": {"on": true, "min": 10}
}
```

A kind names a wiki, the page `type`s and domains that belong to it (a page's own `domain:`, the folder its raw file is kept in under `raw/`, or `mail`), and its months; `null` means never, and a kind set to `null` is taken out. `wikis` switches fading off for one; `pins` switches each pin off; `wake` false leaves only "keep" to bring a page back; `reach` set to `working` keeps a search to working pages unless you ask for older ones. The judgment the numbers can't hold, such as "keep anything that sets a price", is in `System/retention.md`, shipped with Garrick, and your own in `System/retention.local.md`, which wins: the skill reads both when it proposes.

Nothing fades overnight. With the [scheduled jobs](extras/scheduled-jobs.md#nurturing-the-context-each-night) extra, the nightly nurture works out the list and, once a wiki's count reaches `nightly.min`, adds one line to the morning digest: "41 meeting pages would go dormant and 9 to the archive. Say "fade the meetings"."

## Correcting a value

When something written down turns out wrong (an address, an account, a name, a share path), say so: "that's wrong, it's acmecorp.example." The `threads` skill runs the correction, which fixes every live copy, not only the one in front of you. During a nurture pass, the `nurture` skill runs the same tool as one of its kinds:

```sh
python3 System/tools/correct.py --old acme-corp.example --new acmecorp.example            # lists every live copy; changes nothing
python3 System/tools/correct.py --old acme-corp.example --new acmecorp.example --apply --why "the domain has no hyphen"
```

It searches your assistant's memory entries (the folder `memory` names in the check settings), `System/context.md`, every hub and thread note, each zone's `Todo.md`, and the pages of both wikis. The listing gives each file and line, and changes nothing; `--json` gives it to another program. With `--apply`, your one yes, it writes the new value in place of the old in each of them, re-reading each file first, and commits once per repository, staging only the files it changed. A memory kept outside the workspace is changed and not committed. Before each commit the staged walls check (`check.py --staged --walls-only`) runs in that repository, a wiki or the root as much as a zone, hook or no hook. When it refuses, that repository's files are put back as they were and nothing there is committed; the run names the refusing check and the paths, and says when the cause is a page's form, a check that did not finish, or a file another session has staged there.

The old value is matched as written, never inside a longer word, and a hit that is right where it is, such as a misheard form in Aliases, is kept with `--leave <path>`. Live files show only the new value, with no "was" trail: git has the old one. A raw record is never edited. One that holds the old value is listed, and each wiki page resting on it gets `corrected:` in its frontmatter, with the date and the right value, when its own text held the old one and was fixed, or `superseded:` when the correction could not fix it; either way a line at its end says its record holds a value corrected since, and the right one. A corrected page fades and wakes by the ordinary rules. Then the Meetings index is rebuilt, and the Garrick app's page if you have it.

### A value that changed

A corrected value was never right. A value that changed was right until a day: "Acme moved to Birch Street", "since 1 March it's Dana". Say it that way, and the pages from before that day stay as they are.

```sh
python3 System/tools/correct.py --changed --old "14 Mill Lane" --new "3 Birch Street" --date 2026-03-01                    # lists the notes that could be the home
python3 System/tools/correct.py --changed --old "14 Mill Lane" --new "3 Birch Street" --date 2026-03-01 --home "Zones/Work/Acme/Acme.md"   # preview
```

Add `--apply` to the second command to write. With no `--date` it is today, and a day still to come is refused. The *home* is the one note where the fact belongs: a hub, a thread note, `System/context.md` or `System/names.md`. You name it; Garrick never picks it, also when only one note could be it. The home gets the new value and, under `## Changed facts`, one line: `- 3 Birch Street since 2026-03-01; 14 Mill Lane until then`. The next change of the same fact replaces that line.

Every other live file gets the new value and no line. Raw records, history files, the wiki pages from before that day and the entries that open with an earlier date are not changed and not marked. Some lines are listed for you to decide and not changed: an entry or a page from that day itself or with no date that can be read, and any line that has a date somewhere in it, stands under a heading with one, or is a quotation. An open action with a due date is one of these. The preview shows every line; read the ones in your hubs and thread notes before you say yes. It does not look at working notes, or at what is in Sources, Deliverables and the inboxes. Each repository has its own commit and wall check, as for a correction. `check.py` warns when a line under `## Changed facts` has two values and no date that reads, or the same value twice.

## Recall

Plain text search returns every line that matches, in no order, and a common word in your work matches thousands. Say "what did we decide about the retry flag", "when did we fix the export error" or "find where we talked about renewals", and the `recall` skill runs `System/tools/recall.py`, which searches an index and gives back the ten best files with a date, a source, a snippet and a path. The routing in `AGENTS.md` still comes first: "where did we land with X" goes to Meetings. A result is a pointer, and the assistant opens the file before it states a fact from it.

```sh
python3 System/tools/recall.py build                     # bring every index up to date; --rebuild makes them again
python3 System/tools/recall.py search "invoice export retry" [--scope S] [--after 2026-06-01] [--zone Work] [--wiki Meetings] [--sessions] [--archived] [--raw] [--limit 10]
python3 System/tools/recall.py read ID [--scope S]       # the text of a result, when its id is in your scope index
python3 System/tools/recall.py related PATH_OR_ID [--limit 25]   # the notes a note links, and the ones that link it
python3 System/tools/recall.py related THREAD_PATH --on-open [--voice]  # one line or nothing
python3 System/tools/recall.py stats                     # your scope index: how many files and links it holds
python3 System/tools/recall.py search "pallet forecast" --pack 4000   # each hit's Resume here block or a page's concise part
python3 System/tools/recall.py eval questions.json       # the Recall test: at what rank each question's answer came
python3 System/tools/recall.py eval --log                # how often a search was followed by a read of a top result
python3 System/tools/recall.py extract [--limit SECONDS] # write new Claude Code and Codex sessions to .sessions/
```

- **The command takes a scope, never a folder.** `search`, `read`, `related` and `stats` use the scope of the project, zone or root the process really runs in (symlinks followed). `--scope` may name that scope and no other; only a session at the root may name any. `--root` changes nothing about it. Where the environment names the folder the session was opened in (`CLAUDE_PROJECT_DIR`), the scope is the narrower of that and the current folder, and a folder outside it searches nothing. `GARRICK_RECALL_SCOPE` can only narrow a root session to another scope; it never widens a project session. A bare working folder at the root, in `System/` or at a zone's top is never the root scope: the root scope needs `CLAUDE_PROJECT_DIR` naming the root, as the harness sets it for a session opened there. A shell-capable assistant session can still read files directly or set its own environment, so this is a wall for what Recall returns, not for the session's own reads. A project whose hub names no party, a zone's top level and a place no zone owns hold no scope and read nothing.
- **One scope index per scope a session can hold**: one for the root scope, which is made in memory and never written to disk (a file of every zone's rows could be opened by any session), and one for each zone (`Zones/<Zone>/.recall.sqlite`). `build` removes any index file that is no current scope's and makes the others again from the files, so a file left over from before a flag changed does not keep walled rows. Each holds the notes of its zone and the Meetings and Knowledge rows that its scope may read, and none else; a past session goes in the index of the zone it was opened in, of any zone that may read that one, and of the root scope; one opened at the root or in `System/`, or that worked in another zone's folder, is read by the root scope only. They are caches, never committed: delete every one and `build` makes them again. An index never sits in a cloud-synced folder; one that would is kept in memory.
- **What a result carries.** The header ends with the newest date among the hits (`newest source: 3 November 2026`), so an answer built from old notes does not read as current. A hit on a superseded page carries its `superseded:` line. `--pack CHARS` gives each hit the part of its note that answers, all inside CHARS: a thread note's *Resume here* block, a wiki page's concise part, another note's title and lead.
- **The Recall test and the search log.** `eval FILE` runs a list of questions, each with the scope to ask in and the notes that answer it, and says whether an answer is in the top 5 and the top 10; it writes nothing. Each search and read from a zone's own session adds one line to `Zones/<Zone>/.recall.sqlite.log`, beside the index, and only when git ignores that file. A root session writes no log, even when it names a zone's scope. Lines older than 90 days go. `eval --log` reads it.
- **Nothing to install.** It uses the SQLite in Python's standard library. When that SQLite has no FTS5 the tool says so and searches plain text, which ranks less well.
- **The wall is at the store.** `zone_of()` says which zone a record belongs to and `may_flow()` says whether the scope may read it, the same two the commit hook asks; Recall has no wall test of its own. A scope index holds only the rows `may_flow()` admitted, so a walled row is not in the file and cannot rank, count, order or be quoted. Nothing is filtered after a search. A file that changes is admitted or dropped again before the next search, and an index that drops a file it still finds on disk is made again, so none of its text stays in the file. A record with no zone (a Meetings page without its `zone:`, a zone's `Todo.md` outside its own zone) is in no scope index but the root's. A Meetings page of another walled zone is not in a zone scope; the open zones are in every scope. Knowledge crosses every wall; a Knowledge page that names a zone is not published and is in no zone scope. A session at the workspace root or in `System/` reads the root scope, every zone. `read ID` answers only for an id in your scope index, and answers an id that is not there the same way whether it is unknown or walled. The count in the answer is what you may read.
- **When you open a thread**, your assistant can suggest up to three related notes. It checks links in both directions and searches for the thread name. Each title comes with its zone or Knowledge. By voice, you hear the number first and choose whether to hear the titles. If nothing fits, the answer ends as usual. The check saves nothing. It reads the search index as a search or the nightly run last built it, and never waits to build one: with no ready index, or for a note changed since, it suggests nothing. Suggestions are on by default. To turn them off, set `"related": false` under `"memory"` in `System/garrick-settings.json`. Any value that is not `true`, and a settings file that cannot be read, also turn it off.
- **Links between notes.** `related` lists the notes a note links and the ones that link it, each with its zone and which way the link goes, at most 25 each way unless `--limit` says more. A link is a `[[wikilink]]` outside code, or a `project:`, `party:` or `parties:` line; a party leads to its entity page in Meetings. A raw record or a past session has no links, and a link to one is not kept. Each scope index keeps a link only when both notes are in it. Any other link is dropped before it reaches the disk, and `stats` counts the dropped ones, in the notes your scope holds, without naming one or saying why. A name is looked up among the notes of your scope alone, so a note behind a wall changes nothing here, whether it exists or not. A link whose name fits two notes of your scope leads to neither: write it with its path, or with a wiki's name in front. `build`, `related` and `stats` work the links out again each time, so a note that appears, moves or is deleted changes them with no edit of the note that links it. A search does not use the links: its results and their order are the same with or without them.
- **Names and near spellings.** Before the query, a word or a run of up to three words that settles to a party, person or alias in `System/context.md` or `System/names.md` is searched in every spelling the tables give, with and without spaces (`acme corp`, `acmecorp`). A word the scope has no row for is widened to near spellings through a second FTS5 table with the `trigram` tokenizer, which the SQLite of macOS carries; where it does not, the tool does without it and does not fail.
- **Ranking.** The words become an OR of quoted words, ranked by BM25 on `unicode61` with accents folded and no stemmer, so it works in any language. A second pass over raw chunks of about 4,000 characters (raw records and session text) is merged in by reciprocal rank fusion (`k` 60, the raw list at half weight). A small bonus favours recent items, and a page with `superseded:` counts half.
- **Pages first, the raw record when no page answers.** A raw record, such as a full transcript, is indexed as chunks, but a search ranks pages only, since a page already holds what the call decided. When no page matches, the search goes to the raw chunks and marks each result "from the raw record". `--raw` puts the chunks back in the ranking for one search, and Ask's `search` has the same choice. A wiki sets its own default with `"recall": {"raw": "fallback" | "always" | "never"}` in `Wikis/<Wiki>/schema.json`, `fallback` unless it says otherwise: a library of frozen reports, whose raw record is the only copy of the text, can choose `always`. For the Knowledge wiki that file is also its layout declaration: a `schema.json` made only for `recall` makes `check.py` hold the wiki's source pages to the layout it declares, Garrick's default fields unless the file says otherwise, so expect the check to start reporting against them. Raw chunks are rows of the same scope index, so the walls apply to them as to a page, and `read` still reads them.
- **The grades of [Fading](#fading) hold.** Working pages are searched first. Dormant pages join when the working ones fall short, if the `reach` setting allows it, and the answer says "from older notes". Archived pages join only with `--archived`.
- **No scheduler.** Before each search the tool refreshes its scope index from the files changed since the last one, by modified time and size, and by what a file takes from another (a hub's party, the page that cites a raw record).
- **Past sessions.** Claude Code deletes its transcripts after 30 days unless `cleanupPeriodDays` says otherwise, and the `setup` skill offers to raise it. `recall.py extract` writes what the user said, what the assistant said and each command it ran, a Codex session's scripts included, with its exit status as one short line after it where the transcript gives one, (of a script whose calls cannot all be read, only the commands written in place are kept: every other string in it is masked, so a command built in a variable is not found by its words) to `<YYMMDD> - <session id>.md` (it carries no project: what a session read can be known only from what it typed, and a command can reach another project in more ways than any reading of it can name; a workspace path that names no place drops the session) in the gitignored `.sessions/` folder of the zone the session was opened in. Tool output and everything loaded into the session (rules, context, memory index) are left out, and anything shaped like a key, a token or a password is masked. A session opened in a zone searches the past sessions of that zone and of open zones; one opened at the workspace root searches all of them; and a `project:` line in an older session file is not trusted. A session opened at the root or in `System/` goes to `System/.sessions/`. A session whose folder cannot be placed plainly goes nowhere, and so does a Codex session one of whose scripts names, as a path, another walled zone; a copy made before stays as it was. A Codex session copied before its scripts were read is read once more while its transcript is there. Each `.sessions/` folder keeps `index.json`, which says for each transcript the size and the time it had when its copy was written, and the copy's file name, and no text. The extract looks at every transcript's size and time first and reads only the ones that are new or have grown, newest first; a missing or unreadable index means it reads them all, as it did before. With `--limit SECONDS` a run that reaches the limit stops before it reads the next transcript: if it wrote any session it says `partial, N written, the rest next night` and exits 0, and if it wrote none it exits 124. With the [scheduled jobs](extras/scheduled-jobs.md#the-nightly-job) extra, the nightly job extracts new sessions and builds the indexes.
- **The check** reports an index or a `.sessions/` file that is staged or committed.

## Recover work from a session nobody wrapped

"Open X" runs this by itself and asks you before it reads anything.

```sh
python3 System/tools/recover.py offer --zone Work --project Acme [--thread Pricing]              # one sentence, or nothing
python3 System/tools/recover.py read --zone Work --project Acme [--thread Pricing] --session ID   # after a yes
python3 System/tools/recover.py no --zone Work --project Acme [--thread Pricing] --session ID     # do not offer it again
python3 System/tools/recover.py save < items.json   # the items, through scaffold.py checkpoint
```

## Put back a file that a session changed

A session that [a chat gave work to](extras/remote-access.md#give-a-session-work-from-the-chat) works on a zone that was copied before each prompt. The copy keeps what changed or went, for seven days. Nothing is written over: when a file has that name now, move it away first, or take the old one from the path the answer gives.

```sh
python3 System/remote/tools/turn_copy.py list ~/"Library/Application Support/Garrick/remote"                   # each copy and its files
python3 System/remote/tools/turn_copy.py back ~/"Library/Application Support/Garrick/remote" COPY "FILE"       # one file, as it was
```

## The two memories

`Wikis/Meetings/` and `Wikis/Knowledge/` are empty after install. Their schemas (what a page needs, where raw material goes, what must never cross between them) are in each folder's own `AGENTS.md`.

Everything comes in through an inbox. Drop a transcript from any recorder (a `.txt`, `.md` or `.vtt` file, not the audio) into `Wikis/Meetings/raw/inbox/`, and mail (a `.eml` file, or the message saved as `.txt` or `.md`) or any other file into a zone's `Inbox/`. Then say "process the inbox". The `intake` skill sorts each item by the *Ways in* rules in `System/rules.md`: a conversation goes to Meetings, through the `meetings` skill; something to read goes to Knowledge, through the `knowledge` skill; material for a project goes into that project's `Sources/`, with the mail it came in kept in Meetings. It asks for the zone, the parties or the project when they are not obvious, goes by the mail domains in the Parties table, and records any you teach it. Ways to fetch mail into an inbox without doing it by hand are in [ways in](extras/ways-in.md).

You can also hand over a link, a PDF or pasted text and say "read this": the `knowledge` skill freezes the original into `raw/` and writes the pages. "Prep me for Acme" and "what does my library say about X" read them back. Old pages [fade](#fading) out of working memory, and a question reaches back for them, saying so.

"Compact the meetings": `compact.py plan` says how many pages and words it would change. A pilot of about ten pages waits for your yes, then batches of about fifty with one commit each. It skips `pinned: true`, and works from the page, never the raw record.
