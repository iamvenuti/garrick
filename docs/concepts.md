# Concepts

The words Garrick uses, and what each one means. The rules, the skills and the other pages use them as defined here. For how the parts fit together, see [Architecture](architecture.md); for which protections are code and which are rules, see [What is enforced, and what is asked](enforced.md); for how what the workspace holds is taken in, kept true, used and let fade, see [How Garrick keeps context](context.md).

## The repository and your workspace

### The Garrick repository

The Garrick repository is what you download or clone: the installer, the template a workspace is made from, the extras, these pages and the tests. You do not work in it. You install from it, and later update from a newer copy of it.

### Your workspace

Your workspace is the folder the installer makes from that template, `~/Garrick` by default, and the one you open your assistant in. It holds your notes, your own rules and your own copy of Garrick's tools and skills. It records which Garrick it was made from in `System/garrick-version.json`, so an [update](#update) can tell what you changed from what Garrick wrote. See [What you get](reference/install.md#what-do-you-get).

## Where work lives

### Zone

A side of your life or work, such as Work or Personal, in `Zones/<Zone>/`. Each zone is its own git repository, with its own `Todo.md` and `Inbox/`. Nothing moves or is copied between zones unless you ask, and no note links into another zone. See [Zone, project, thread](principles.md#zone-project-thread).

### Project

One client, engagement or undertaking inside a zone, in `Zones/<Zone>/<Project>/`. It names its party, keeps material received in `Sources/` and what is made for it in `Deliverables/`, and holds its threads in `Threads/`. A project is one job or separate jobs. In one job, the hub keeps the resume point and every thread uses the project's papers. In separate jobs, the hub has no resume point and no papers of its own: each thread has its own resume point and papers. A project needs no thread to start with. `scaffold.py project` makes either kind, and `scaffold.py layout` switches it later, either way: see [Your first project](reference/projects.md).

### Thread

One line of work inside a project, in `Threads/<Thread>/`, with a note of the same name. A thread divides a project's work, or, in a project of separate jobs, is a job of its own. The project decides where its papers are: in one job a thread uses the project's `Sources/` and `Deliverables/`, and in separate jobs it keeps its own. A thread's own papers are storage, not a wall, and the check and the ledger read them whatever the layout. Every thread has one resume point, in its note. You name a thread by the shortest name that is unique: "pricing", or "Acme, pricing" when two projects have one.

### Piece of work

The word the Garrick App's *Your work* list uses for a thread, and the only unit it shows. Underneath, a piece of work is a project with one thread; a project with several live threads shows one row for each, with the zone and project in grey above the thread's name in bold. "Thread" is the word in the rules and in these pages, for someone who splits a piece of work.

### Spoken form

The `spoken:` line in a hub or thread note's frontmatter: how a name that does not say how it is said is heard, such as `spoken: fourth quarter planning` for Q4 Planning. A request matches it as well as the name. `scaffold.py` asks for one when a project or thread name needs it, and refuses a zone name that cannot be said aloud, since a zone has no note to carry one. A thread's name alone is enough where only one thread has it; otherwise say the project first, "Supplier Review, Next Call". See [Voice](../template/System/skills/threads/reference/lifecycle.md#the-rules-behind-this-request) in the `threads` skill.

### Hub note

The project's own note, named after it: `<Project>/<Project>.md`. It says what the project is and whose it is, in `party:`, and links every thread, under `## Threads` while it is live and `## Finished` once it is done. A project that is one job also keeps its resume point here, in a `### Resume here` block, for as long as the main line goes on, and its threads sit beside it. *Your work* and the briefings read the hub's block next to each thread's. The owner closes it as an `### Outcome` when the main line ends. Its frontmatter can also change what the check reads in the project: see [Check settings](reference/check-settings.md).

## Picking a thread back up

### Resume here

The `### Resume here` block at the top of a thread note's `## State of play` section. It says where the thread stands, the live artifact and how to rebuild it, the next action, what to keep in mind, who it waits on and the deadline. "Open X" reads it back in two sentences; "wrap X" rewrites it so it describes now and adds a dated entry below it, leaving the older entries as they are. A fresh chat should answer from this block without being told again; if it can't, ask it to check the workspace instructions and the note before you give it more material. See [One resume point per thread](principles.md#one-resume-point-per-thread).

### Checkpoint

The `### Checkpoint` block a session writes under [Resume here](#resume-here) as the work happens, so a session that ends without a wrap can still be resumed. Three things fire one and nothing else: a file saved for the thread, a decision stated in words that decide, or the next action changing. It holds what was made, what was decided and in whose words, what is only being considered, what is left half done, and the actions to file; everything in it is **unconfirmed**, and only a wrap or a finish confirms anything. It never touches the Resume here block above it, never writes the zone's [`Todo.md`](#todomd), and carries no meeting material. "Open X" reads it back as unconfirmed beside the confirmed point; the next wrap folds it in and removes it. `scaffold.py checkpoint` is the one thing that writes it.

What a checkpoint does not cover, and nothing pretends otherwise:

- work done after the last checkpoint and before the session ended. "Open X" says the time the checkpoint covers, so the gap is visible rather than claimed. At the Mac, "open X" also offers a checkpoint from that session while its transcript is still there: see [Claude Code and Codex](harnesses.md#what-has-been-tested);
- a session in which none of the three things happened: there is nothing to record and no block;
- an assistant that does not load the rule. It is asked, not enforced: see [What is enforced, and what is asked](enforced.md), and [Claude Code and Codex](harnesses.md#what-has-been-tested) for what has been checked in each;
- a workspace installed before the tool existed. The assistant says so once, and "wrap it" before you leave is what saves the place;
- another machine. The block is not committed and zones are not pushed, so it stays on the machine that wrote it.

No host's close event is used for any of it: none of them fires on a crash, a killed terminal or a closed lid, and none can hold a conversation, so none could supply what an item needs.

### Next action

The row of the Resume here block that names the single next thing, small enough to start in two minutes, and whose it is. Each thread has one, and Garrick takes it from the first of these that is there:

1. **A to-do you marked as next.** A line of the zone's [`Todo.md`](#todomd) with the tag `#next`. The row then says the same words, `To-do: Send Dana the price sheet`, and may add `Start: open the draft`.
2. **A plain step in the row**, for your assistant or another person, or one that matters only when you open the thread. It is on no list.
3. **"No next step chosen"**, when neither is there, as after you tick the marked line.

Would you still need a reminder if you never opened this thread again? Then it is a to-do. A line you wait on is never the next step.

### Keep in mind

The row for what is only in your head: a decision half made and why, a doubt, or nothing. It is what a cold resume would otherwise lose. A wrap writes it from the session, and from what you say with the request ("wrap it, I doubt the second option"); it asks nothing.

### Status

Every hub and thread note carries `status:` in its frontmatter, with one of three values. `active` is live work. `parked` is set aside and not finished: the note keeps its block and its links, and drops out of "what's open" until "wake X". `done` is finished: its Resume here block becomes `### Outcome`, and the hub lists it under `## Finished`. A parked project parks every thread in it, and the check reports any other value. See [Threads](../template/System/skills/threads/reference/lifecycle.md#the-rules-behind-this-request) in the `threads` skill.

### Wrap and Resume

One way to save a thread's place, and one way back. A wrap (also said "I'm being interrupted", "hold this" or "hold Acme pricing") asks nothing. Your assistant writes the words that need judgment, the new Resume here block, the dated entry and the actions, and one command, `System/tools/wrap.py`, rewrites the block, adds the entry, files the actions and commits, then answers with a receipt: saved, refused (with the hook's sentence), conflict or failed. Only *saved* means that the commit was made; a commit is history saved on your Mac, and sending anything needs a yes of its own. Where the assistant can run work in the background it does, so you can leave at once. The note's last write is the only record of where you were, so there is nothing else to keep right. The *back* rule of `next_up.py` rests on the note's modification time: a job or a checkout that touches a note can move it. Whether a wrap has landed is a separate record: a wrap holds a lock file in `System/generated/` while it runs, so it cannot be started twice, and writes the time it finished beside it, which the band and Close read. See [Opening and wrapping](reference/wrap.md).

### History file

`history/<Note> history <YYYY>-Q<n>.md`, beside a hub or thread note. It holds the dated entries the note moved out, whole and unchanged, one file for each calendar quarter, under a heading and its frontmatter (`type: history`, no `status:`). The note keeps its newest five entries and one line that links the files. `history.py` moves them, at the wrap and when a thread is parked. See [Opening and wrapping](reference/wrap.md).

## Zones and walls

> Each zone is either **walled** or **open**. What is in a walled zone stays in that zone; what is in an open zone may go anywhere. Knowledge and System reach every zone, and a conversation that touches two walled zones is split before it is filed.

### Wall

A zone's flag, **Walled**, `yes` or `no`, in the Zones table. A file belongs to the zone it sits in; a Meetings page carries one `zone:`. Material of a walled zone goes only into that zone. A conversation that touches two walled zones waits for your yes, then is cut in the inbox: one file per zone. A filed record is never edited; a part used alone becomes an extract with its own zone. The assistant is asked to follow this, and the [wall check](#the-wall-check) refuses some mistakes at commit. See [One memory, walled use](principles.md#one-memory-walled-use).

### Party

An organisation or person whose confidences you hold. Each has a tag, one lowercase word, which a project or thread may carry in `party:` and a meeting page in `parties:`, as an index: "what did Acme say" finds its pages. A party carries no wall; its zone does. See [When you ask for work with somebody new](reference/projects.md#when-you-ask-for-work-with-somebody-new).

### The Zones table

The table in `System/context.md` that lists every zone: its name, what it holds and whether it is walled. A new zone is walled. *Change…* in Settings › Walls changes the flag, through your assistant.

### The Parties table

The table in `System/context.md` that lists every party: its name, what it is, its zone, its tag and the mail domains that name it. A listed domain names its party and zone when mail comes in; personal webmail never does. It routes mail and holds the names that voice input is matched against.

### People

The table in `System/names.md` of the people who come up, one row per person, by name. The Party cell is context and may be empty. It holds names for voice input; no check reads it as a wall.

### Aliases

The table in `System/names.md` that maps names your dictation gets wrong to what they mean. The assistant matches every proper noun against Parties, People and Aliases before acting on it. See [Voice](../template/System/rules.md#voice) in the rules.

### `System/names.md`

The file that holds People and Aliases, so that [`System/context.md`](#systemcontextmd), which every session loads, stays short ([#653](https://github.com/iamvenuti/garrick/issues/653)). See [People and Aliases](updating.md#people-and-aliases).

### `System/context.md`

Who you are and who you deal with: Me, Zones and Parties. The Zones table says what each zone holds and whether it is walled or open. It is yours, filled in from your answers at install, and every session reads it.

### Learned entry

Something one session wrote down and later sessions read as fact: a memory entry, or a row added to a table in `System/context.md`. Each says where it came from: `user`, `file:<path>` or `inbound:<raw path>`. A domain or a destination waits for your yes, and what only a mail or a page said is never kept as a belief until you confirm it. See [Autonomy](../template/System/rules.md#autonomy) in the rules.

### Correction

What "that's wrong, it's Y" does: `System/tools/correct.py` lists every live copy of the wrong value and on your one yes fixes them all, one commit per repository. A raw record is never edited: the page that rests on it gets `corrected:`, with the date and the right value, when its own text was fixed, and `superseded:` when the correction could not fix it. A corrected page fades and wakes by the ordinary rules, and what pins it still holds. See [Correcting a value](reference/corrections.md).

## The two wikis

### The Meetings wiki

`Wikis/Meetings/`: every conversation and mail exchange, from every zone, one page each, with its zone and its parties. A page without both is unfinished, and nothing on it may be used in any project until it has them. It keeps everything in one place, and the walls decide where its material may be used. Its schema is in its [`AGENTS.md`](../template/Wikis/Meetings/AGENTS.md).

### The Knowledge wiki

`Wikis/Knowledge/`: published material you read, such as articles, reports and newsletters. Its pages carry no parties, because what they hold carries nobody's confidence, so it can be used in any project.

### Wiki questions

When an ingest or a lint finds something only you can answer, such as who decides, or which of two figures holds, it writes the question as a file in the wiki's `questions/` folder, `<YYMMDD> - <slug>.md`, and adds no line to the page. A question has the form of a short ask with one answer per option, plus `origin:`, the raw record that raised it, and `pages:`, the pages the answer would change. A Meetings question also carries the zone and parties of the pages it comes from, and the walls read it as they read a page. A Knowledge question carries neither, as nothing in Knowledge does. The schemas are in each wiki's `AGENTS.md`.

You answer in your own words, in one line, and pick one of four outcomes. The **Context tab** in the Garrick app does it (see [the Context tab](app/context.md#the-context-tab)), and so does the command line, with `page_action.py` in `System/status/`. Either way each write is one transaction: after it, `check.py` and the wiki lint are counted again, and if any count is worse every file goes back as it was, byte for byte, and a file the write made is removed:

- **Answer** (`question-answer`) files your sentence first, word for word, with the question and the date, as `raw/answers/<YYMMDD> - <slug>.md` in the same wiki. Only then does the question say `status: answered` and `answer:` point at that record. A raw answer is never edited, and a name already taken is never written over: the next free one is used, or the action refuses. If the question cannot be updated after the record is filed, the record stays and the error is said.
- **Later** (`question-later`) puts it off to a day you give, `status: later` and `later:`.
- **Close** (`question-close`) is for a question with nothing to work in, `status: closed`.
- **Record as a decision** (`question-decide`) is for an answer that settles something. In one transaction it files your sentence as the raw answer, then writes a decision page, `wiki/decisions/<YYMMDD> - <slug>.md` in the Meetings wiki, with `status: valid`, your words under *Decision*, and the question's zone and parties copied exactly, never widened. A decision page has four sections: *Decision*, *Assumptions*, *Options turned down* and *Revisit when*. The assistant may fill in the assumptions and the options it can see, each marked as proposed, and may flag a decision whose revisit condition may be met, with its reason. It never changes `status:`: only you mark a decision `superseded` or `withdrawn`, and a later rewrite reads a settled decision as settled. `check.py` warns when a commit changes a decision's `status:` with no raw answer dated the same day. A Knowledge question has no zone and no parties, so it cannot be recorded as a decision.

Nothing else changes. The pages change in a step of their own: say "work in the questions", and the `meetings` or `knowledge` skill reads each answered question (`question-work`), changes the pages in its `pages:`, cites the raw answer, and sets `status: done` (`question-done`). A Meetings page is changed only if it is in the question's own zone: one in another walled zone, one with no zone or not readable plainly is not changed, and the answer says that a wall held something back, in the rule's words, without naming it. A question whose pages sit in two walled zones is refused with the same sentence, and nothing is written. A Knowledge question has no zone, so every page it names may change. A Meetings raw answer carries its question's zone, and the walls read it as they read the question.

### Concise page

A meeting or mail page in one shape: one line on who was there and how long, `## Key points` as short bullets, `## Actions`. About 350 words. The raw record keeps the rest.

### `raw/`

Each wiki keeps the record as it arrived in `raw/`, such as a transcript, a mail or a frozen copy of a page, and writes its pages in `wiki/`. Nothing in `raw/` is edited, and the check reports a raw record that is gone or no longer holds what it held when it was filed. A page that fades takes its raw record with it, renamed and unchanged.

### Fading

Old pages leave working memory by age, kind and use, and stay findable: *working* pages are in `wiki/` and its index; *dormant* ones in `dormant/wiki/`, listed in `wiki/index-dormant.md`, read when a search reaches back and says so; *archived* ones in `archive/wiki/`, read only when you ask. A page a live thread, a live project or an open action links, or one carrying `pinned: true`, which "keep X" writes, never fades; one carrying `superseded:` never comes back by use. "Fade the meetings" writes the list and moves nothing, and a yes moves exactly that list, rewriting every link so nothing breaks. Nothing is deleted. See [Fading](reference/fading.md).

### `System/retention.md`

The judgment about what to keep that the months in the settings can't hold, in plain words: "a meeting where a decision was taken outlives one that only exchanged updates". Garrick's, replaced by each update; yours goes in `System/retention.local.md`, which wins.

## Keeping the record true

### Changed fact

A value that was right until a day, and is another since. `correct.py --changed` puts the new value in every live file, and keeps the earlier one with its day in one note only, the fact's home, under `## Changed facts`. Pages and entries from before that day stay as they are, and a line that may tell of an earlier day is listed for you. See [A value that changed](reference/corrections.md#it-was-right-and-it-changed-what-do-i-say).

### Nurture

"Nurture the context", or "nurture Work" for one scope: the `nurture` skill gathers what `check.py`, `wiki_lint.py` and `drift.py` found and sorts it by what a fix needs. Mechanical fixes, such as a link broken by a rename, are applied on one yes, one commit per repository; an attribution is asked one line at a time; a wall finding names the file and the wall, never the material; a judgment is left alone, with the page to open. It adds no checks of its own. See [Nurturing the context](reference/nurture.md).

### Context debt

What a Nurture run leaves, weighed by kind: a wall finding 10, an attribution question or a correction 5, a judgment finding or a mechanical fix not yet made 1. A run of the whole workspace measures it, and a scoped run updates only its own scope's part. Each day's figure is kept in `System/generated/nurture/`, and the Garrick App's Context card shows the figure of the last run. Before the first run there is no figure at all. See [Context debt](reference/nurture.md#what-is-context-debt).

### The template hint

A wall finding that says a note may repeat the text of an old note template, from counts alone ([#662](https://github.com/iamvenuti/garrick/issues/662)). When one note repeats wording from four or more projects of one other walled zone, and every shared run is also held by four or more files of the note's own zone, Nurture shows one finding for the note, not one for each project. It names the other zone and two numbers, never the words or a project. It answers with what to do: put a copy of the template in `System/templates.local/`, or take the template text out of the notes. The wall check does not change: the findings stand until the wording is common or gone. See [A template from before Garrick](reference/wall-check.md#many-notes-repeat-the-same-words-is-it-a-leak).

## What comes in

### Ways in

The routes material takes into the workspace: recordings, mail and files you drop in. Getting an item here is fetching, by hand, by a script or by your assistant's own connector, and it decides nothing. Where each item goes is decided by the [Ways in](../template/System/skills/intake/SKILL.md#the-rules-for-where-things-go) rules, one item at a time. See [Ways in](extras/ways-in.md).

### Inbox

Where everything lands first: a recording's transcript in `Wikis/Meetings/raw/inbox/`, and mail and any other file in a zone's `Inbox/`. An inbox is never a project, and nothing in one is committed: the pre-commit hook refuses it.

### Intake

The skill that empties the inboxes, started by "process the inbox", or by the Garrick App's *Process the Inbox* button, which runs it in the background and turns each question into a row of *Waiting on you now*. It files a conversation into Meetings, something to read into Knowledge and material for a project into that project's `Sources/`, and asks when the zone, a party or the project is unclear. Confirm the source, the date and the zone when it asks: naming a party on a page does not wall it, its zone does. Read the page against the original, and correct mistakes then. See [The two memories](commands.md#the-two-memories).

### Brief

What "prep me for X" puts together before a meeting: the Meetings pages for that party or person, newest first, and what is still open with them in the zone's `Todo.md`, checked against the walls of the project it is for. It answers in the conversation and writes nothing, unless you say yes to saving it in the project's `Deliverables/`. The `meetings` skill makes it.

A brief made from a conversation you have just filed is different: "prepare a brief for the supplier call and save it". The brief goes into the thread note, the one place the next session looks: your words under *The ask*, the brief under *State of play*, and the Resume here block filled in, with the filed page as its source and the one thing due as the next action, which is also a line in your zone's `Todo.md`. A separate file in `Deliverables/` is offered rather than written. Check the brief against its source, and review it before you share it: the commit check catches only certain kinds of leak.

## Actions

### `Todo.md`

Each zone's one list of open actions, one line each. A line starts with `- [ ]`, then opens with its thread's link and ends with its dates: `📅` when it is due, or `#waiting` and `⏳` for the day to chase something you wait on. The tag `#next`, written exactly so, marks a thread's [next action](#next-action); `#nextweek` or `#next/x` is a tag of your own. A thread note says where the work stands and is not a to-do list; the `todo` skill sweeps actions the records hold into the list's Inbox section and tidies the rest. The list holds actions, never records: a line is ticked as it was written, what came of it goes in the thread note's dated entry, and work that was never on the list gets no line. Lines ticked before today move to the zone's `archive/`, at the nightly sweep and at every wrap.

### The morning brief

One message after the nightly sweep that lists what needs you today across your zones, best first, in the order the band ranks its picks, so its first line is the band's first pick. It is the `morning-brief` event, the *Morning summary* notice, and it follows the switch of the morning Todo summary. It lists eight lines at most, then how many more each zone holds; a quiet day says "Nothing needs you today.", and a zone whose sweep did not finish says its list is as it stood. A line names the zone, the thread and what is due, as the band does, and never quotes a note or a meeting. `notifications.morning` in `System/garrick-settings.json` chooses it: `"all"` sends the one brief, `"each"` (or no key, as in a workspace made before 0.80.0) sends one Todo summary for each zone. Only a new workspace's setup writes `"all"`. A zone with a route of its own (`GARRICK_NOTIFY` or `GARRICK_NOTIFY_CMD` for the sweep, or an older file's per-zone choice) keeps its own summary and is never in the brief. See [Scheduled jobs](extras/scheduled-jobs.md).

## Instructions

### Garrick's rules, and yours

`System/rules.md` is Garrick's: how the assistant behaves, as shipped, and each update replaces it. `System/rules.local.md` is yours: it adds to Garrick's and wins where the two differ, and no update touches it. See [Garrick's rules, and yours](principles.md#garricks-rules-and-yours).

### The `.local` files

Each of Garrick's instruction files has a local file beside it for your own text: `rules.local.md` beside `rules.md`, and `AGENTS.local.md` beside an `AGENTS.md`. Garrick never ships, lists or changes them, so an update never has to merge your words into its own. The check warns when one of Garrick's files differs from what it shipped, and the update's split moves your text across: see [Updating](updating.md#your-rules-and-garricks).

### `AGENTS.md`

The entry point any assistant reads, at the workspace root, in each zone, in `Wikis/` and in each wiki. The root one sends the assistant to `rules.md` and `context.md`, and each zone's or wiki's adds what holds only there. They are Garrick's, as shipped; never create a `CLAUDE.md` in the workspace, since Claude Code stops reading every `AGENTS.md` once one exists.

### Decision note

The short written decision behind a concept: the concept in one sentence, the concepts it touches, what was measured (or why nothing could be), and what would show it is wrong. A pull request that adds a heading to this page, or changes the first sentence under one, must link its decision note in its description, and a check refuses the merge without one. It is for people who change Garrick, not for those who use it. Decided in [#654](https://github.com/iamvenuti/garrick/issues/654). See [A decision note](../CONTRIBUTING.md#a-decision-note).

## Tools and assistants

### Skill

A procedure written in Markdown, `System/skills/<name>/SKILL.md`, which the assistant follows when a request matches it: `threads` for "open X" or "wrap it", `intake` for "process the inbox". Both supported assistants find the same skills, through links in `.claude/skills` and `.agents/skills`. See [the skills](architecture.md#the-skills).

### Tool

A Python script in `System/tools/`, standard library only, for what code does better than an assistant: `check.py`, `scaffold.py` and the others. Tools move, parse, check and list; they never choose where a thing goes. See [the tools](architecture.md#the-tools).

### Harness

The assistant program that runs the model and works on your files: Claude Code or Codex, in its desktop app or a terminal. No rule, template or skill names either one, so the same workspace opens in both. See [Assistant compatibility](harnesses.md).

### The interview

The `interview` skill, the opening move in a new workspace: "interview me". It asks three questions, one at a time: what you do and for whom, whose information must stay out of your other work, and what you owe someone next. When you name two or more clients or partners, it also asks whether it may use what one tells you when it helps you with another. Unless you clearly say yes, each gets a walled zone of its own. So does a second role, paid or not, such as a board seat or a business beside your job. The suppliers and customers you meet through a job stay with that job. It keeps a record in `System/interviews/` as it goes, and never writes there what somebody told you in confidence. Then it proposes, in a few lines, the zones and who belongs in each, the projects, the actions, and what it still does not know. It sets up only what you say yes to, and changes nothing about a zone you already have. Allow five minutes. Say "stop" when you have said enough. Nothing needs it: you can start with one piece of work instead.

### Setup

The `setup` skill, the first run: "set up Garrick". It finds out what your Mac has and how you work, writes it to `System/setup.md` so every later session knows, fixes what is missing on a yes, then hands over to the interview, or fills in the resume points of the projects already there. "Add a rule" and "set up notifications" are its too.

### Listening mode

How the assistant answers when you are listening: when you say so, or the request came in by voice. The answer comes first, in three sentences at most, with no tables, code, file paths or links read out, and numbers rounded. The detail is offered rather than given. See [Voice](../template/System/rules.md#voice) in the rules.

### The parked pointer folder

The `parked/` folder inside your assistant's memory folder, where a parked thread's memory pointer waits until the thread is woken ([#664](https://github.com/iamvenuti/garrick/issues/664)). Parking moves the pointer there and takes its line out of the memory index, which every session loads whole; waking moves both back; finishing deletes it. See [The memory index](context.md#the-memory-index).

### Remote access

The optional extra that serves the workspace to an assistant on a phone or another computer, over a remote connection. It is off until you turn it on in Settings, at the Mac. Decided in [#695](https://github.com/iamvenuti/garrick/issues/695). See [Remote access](extras/remote-access.md).

### Grant

One connected assistant's standing permission to use remote access: its name, whether it may read, write or both, and its reach. You create one by typing a pairing code from the Mac, and you list and revoke them in Settings. Decided in [#697](https://github.com/iamvenuti/garrick/issues/697). See [Revoke and turn off](extras/remote-access.md#pause-revoke-and-turn-off).

### Handle

A short token that each remote answer carries, so that record ids and retries from one chat stay apart. A handle works only while the grant's reach is the one it was made under. After you change the reach at the Mac, an old handle is refused with "start a new chat". It is an aid, not a wall. Decided in [#698](https://github.com/iamvenuti/garrick/issues/698). See [Reach](reference/remote-reach.md).

### Relay

The service that gives the Mac one public address, so that an assistant in the cloud can reach it. In this release the relay carries the traffic and does not read it, by design, because the connection ends on the Mac. It controls the name of the address, though, so what protects the traffic is the relay's conduct and the public certificate logs. You may use an address of your own instead, and then the server behind it can read what passes. Decided in [#696](https://github.com/iamvenuti/garrick/issues/696). See [What leaves the Mac](reference/remote-privacy.md).

### Reach

The zones a grant may read and the zones it may write, set at the Mac. It starts as Knowledge and Garrick's docs, with no zone. A zone joins only when you turn it on by name, open or walled, a walled one after a notice, and no tool an assistant can call changes it. Decided in [#698](https://github.com/iamvenuti/garrick/issues/698). See [Reach](reference/remote-reach.md).

## Checks and guards

### The check

`python3 System/tools/check.py`, which tests the workspace against every rule a machine can check and lists errors and warnings. Run by hand, it is a report: it changes nothing and stops nothing. See [The check](reference/check.md).

### The wall check

The part of the check about walls. Each zone's pre-commit hook runs it as `check.py --staged --walls-only` and refuses a commit whose files link to, embed or name the path of a file of another walled zone, or copy one whole. It has limits and known gaps: see [What the check covers](principles.md#what-the-check-covers) and [What is enforced](enforced.md).

### `System/generated/`

The folder the tools write their pages into, such as the Garrick App's page, Nurture's daily reports and what Continue keeps of each session. It belongs to the tools: never edit a file there or file anything there, and never commit it. The next build replaces what is there, and the check reports a generated page that is committed.

### The zone guard

An optional hook for Claude Code and Codex. Before the assistant edits a file outside the project the session was opened in, it stops once so the assistant asks you. It is a reminder, not a gate, and a shell command that writes a file is not covered. See [the zone guard](../extras/hooks/README.md).

### The guard hooks check

The check that warns when a guard hook your assistant runs is not this release's ([#685](https://github.com/iamvenuti/garrick/issues/685)). It reads the assistants' settings for the zone guard and the read guard, and says when one runs another version's file, runs from inside the workspace, or names a path that does not exist, each with one step to fix it. It is quiet when no guard is registered, and the nightly run shows it like any other check. See [the guard hooks check](reference/read-guard-rules.md#is-the-guard-i-run-this-releases).

### The parked-thread hint

An optional hook for Claude Code that adds one line to a session when your request may belong to a parked thread, since a parked thread's pointer is no longer in the memory index ([#664](https://github.com/iamvenuti/garrick/issues/664)). It names only threads the session may see: its own zone's, an open zone's, and any zone's from the workspace root. See [the parked-thread hint](../extras/hooks/README.md#the-parked-thread-hint).

## Extras

### Extras

Optional tools the repository ships in `extras/` for a workspace to take on, such as the Garrick App, scheduled jobs, desk and the zone guard. Core Garrick never depends on any of them. The installer puts in one, the Garrick App's; the rest you add yourself. See [Extras](extras/index.md).

### The Garrick App

The one frontend of a workspace: the control panel over your zones, projects and threads, shown in the Mac app, and not where the work happens, since it opens a piece of work in the app you work in. It is the Mac app, which draws every tab itself from the workspace's own files through its read helper; no page is built since 0.98.0. It opens on your work, with tabs for Overview, Todo, Status and the [Guide](#the-guide). Its buttons can also act, such as the state chip on a card that parks or wakes a thread, or the box that ticks a Todo line, each through one declared operation and committed in the zone; a button that only copies a phrase hands it to your assistant. Its code keeps the old name, the status page, in `extras/status/`. See [the Garrick App](app/overview.md).

### View model

The one JSON document the core builds of your workspace, and the only thing the Garrick App draws from: your pieces of work with their state, what each may do, and the queues of files and questions that wait. It reads and never writes, it keeps each zone's records apart, and it lives in `System/tools/view.py`, so that what a card means can be tested without drawing a page. Decided in [#650](https://github.com/iamvenuti/garrick/issues/650). See [The view model](architecture.md#the-view-model).

### Live view

One small helper process that the Mac app starts to read your workspace, and the only thing the app draws from: every tab of its window, the menu bar icon and the panel. It only reads: it never writes a file, and an action never goes through it. The app keeps what it last read, so it opens on that and says it may be old; when it has nothing at all, the window says it cannot read the workspace, says why, and offers *Try again* and *Show the log*. Decided in [#650](https://github.com/iamvenuti/garrick/issues/650). See [The read helper](architecture.md#the-read-helper).

### Usage counts

The Mac app's count of which cards you open: a card's name, a day and a number, on this Mac only, with no path, name, zone or text, and no copy anywhere else. A setting turns it off, and `System/tools/usage.py` prints it. Decided in [#651](https://github.com/iamvenuti/garrick/issues/651). See [Counting which cards you open](app/settings.md#counting-which-cards-you-open).

### The Mac app

*Garrick.app*, which shows the Garrick App in a window of its own, in the Dock and the menu bar. It draws the window itself from what the read helper reads and builds no page; *Refresh* reads everything again, and its buttons act. `make-app.sh` builds it on your Mac, signed for that Mac only, and "Set up Garrick" offers to run it. See [A Mac app](reference/app-window.md).

### Your work

The list the Garrick App's Overview opens on: every live piece of work, most recent first, each with its next action, who it waits on, its open actions, and the way to open it that you chose in Settings. See [Your work](app/overview.md).

### Continue

The request that asks Claude where a piece of work stands and opens Claude's desktop app on that session; since 0.80.0 no button sends it, and *Claude* opens a new session instead. It commits Garrick's own record of the work, asks Claude where the work stands without a window, and opens Claude's desktop app on that session with the answer already on screen. It needs the Claude Code command-line tool, signed in with the same account; in a browser it copies the words to say. See [Continue](decisions/internals/app.md#continue).

### The Guide

The Garrick App's fourth tab: these pages, as the release your workspace runs shipped them, in `System/garrick-docs/`, which each update replaces. A link between two pages stays in the tab, and a link into Garrick's own files opens on GitHub at that release. Your assistant answers "what is a wall" from the same copy. See [the Garrick App](reference/app-window.md#the-guide).

### The worked example

Robin Hale's made-up work at Quillfield Furniture, in a zone of its own called `Example`, for trying Garrick before your own work is in it. `install.py --example` adds it, its pieces of work are marked *Example*, and *Remove the example*, or `System/tools/example.py archive`, puts it away without touching anything of yours.

### Desk

The skill that comes with the cmux extra: one cmux tab per thread, opened, wrapped and closed by voice or from the Garrick App, and brought back the next day. See [cmux](extras/cmux.md).

### The Garrick band

A Claude Code mod, optional: two lines above the prompt, with the current thread, its status and how full the context is, and one slot that follows the record, *Wrap* after a turn since the last wrap finished and *Resume* once a wrap has finished, then *Clear*, *Close* (wraps the thread if it needs it, then closes the session where it runs) and *Finder* and *Note*, which opens the thread note in your Mac's app for `.md` files; and file paths in replies you can Cmd-click. It shows what the notes already say and enforces nothing. See [the Garrick band](../extras/mods/README.md).

## Updates

### Update

Bringing your workspace up to a newer Garrick without losing what you changed. "Update Garrick", or `release.py update`, downloads the newest release and runs its `install.py --update`, which says what would change and changes it only with `--apply`. See [Updating](updating.md).

### A `.new` file

When you changed a file that Garrick has changed too, the update leaves yours as it is and puts Garrick's version beside it as `<name>.new`, committed, for you to merge. "Merge the update" does it with you, and the check warns while one waits. See [Merging a `.new` file](updating.md#merging-a-new-file).

## Deliverables

### Deliverable

Anything made for someone else: a deck, a workbook, a brief, a draft. It lives in a project's `Deliverables/`, or a thread's own in a project of separate jobs, whose hub says `layout: thread-first`.

### The `YYMMDD -` prefix

A deliverable's name starts with the date it was first made, such as `260930 - Pricing deck.pptx`. The date never moves, so a folder sorts by when the work started. Build intermediates, scripts and a folder's `README.md` keep plain names, and the check warns about a deliverable without the prefix.
