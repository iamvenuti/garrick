---
name: nurture
description: >
  Context Nurture: gather every finding the workspace's checks hold for a
  scope, sort them by what a fix needs, apply the mechanical ones on one yes,
  ask about attribution one line at a time, name each crossing without repeating
  it, and report the rest. Use when the user says "nurture the context",
  "nurture Work", "nurture Acme", "nurture the meetings", "nurture the
  library", or "what needs nurturing", and when, during one, the user corrects a
  value written down. Also "review the context with me" and "review the
  latest audit with me", which open the status page's Context tab. Also graded oblivion, old pages fading out of working
  memory: "fade the meetings", "fade the library", "what would fade", and
  "keep X" for a wiki page. The jobs extra can apply the mechanical kind
  nightly, and tidy up to ten pages with the assistant; nothing ever fades
  overnight.
---

# Context Nurture

The context is what makes the assistant useful here: who is who, which party
a meeting belongs to, where each thread stands, what links to what. Every
part of it has a check, and every check only reports, so repair is left to
the user one finding at a time, and the warnings nobody reads are the ones
that matter later. This skill works through them with the user, sorted by
what a fix needs rather than by which tool found it. It adds no checks of its
own: a new kind of problem gets a check in `check.py` first.

## Where things are

| What | Where |
|---|---|
| The tool behind this skill | `System/tools/nurture.py` |
| What it reads | `check.py --json`, `wiki_lint.py --json` for each wiki, `drift.py --json` |
| A correction | `System/tools/correct.py`, the `threads` skill's own, which `nurture.py correct` calls |
| Each day's report | `System/generated/nurture/<YYYY-MM-DD>.md`, never committed |
| The Context tab | the status page's tab for answering what Nurture leaves; its *Later* rows are in `System/generated/nurture/later.json` |
| The shared-file comparison last saved | `System/generated/drift.json`, from `drift.py --save` |
| What would fade, and why | `System/tools/fade.py`; its proposal in `System/generated/fade/<Wiki>.md` |
| The judgment the numbers can't hold | `System/retention.md`, and `System/retention.local.md`, which wins |
| How fast each kind fades | `"memory"` in `System/garrick-settings.json`: `python3 System/tools/fade.py settings` prints it |
| Zones (the walled flag), Parties | `System/context.md` |
| People, Aliases | `System/names.md`, or `System/context.md` until the update has moved them |

## The kinds

| Kind | Examples | What this skill does |
|---|---|---|
| Mechanical | a link broken by a rename with exactly one candidate; a deliverable without its date prefix; a thread missing from its hub's `## Threads`; a status synonym (`paused` for `parked`); a note path written as code that leads to exactly one live note, made a wikilink; a link that opens Obsidian, in a live note, written as a relative link to the one file it leads to, on a yes and never at night (a link that leads to no file, to more than one, to a file that is not a note or into another zone stays and is named; a link in a note that is a symbolic link, has another name for the same file, or sits in a folder that is a link is never written through; a wiki's `raw/`, an `archive/` folder, a project's `Sources/` and `Deliverables/` are never touched); a note in a thread's folder with no `parent:`, given its thread's; a hub or thread note over `note-max-words` (4,000) or with dated entries older than `history-months` (6), its older entries moved whole to `history/` files beside it, the newest five kept | Lists them, with each note's words before and after, and applies them all on one yes, one commit per repository. The nightly run may apply this kind |
| Parked pointer | the pointer of a parked or done thread that is still in the memory index | Moves the pointer file to `parked/` in the memory folder and takes its line out of the index, on one yes and never in the nightly run. Nothing is deleted. A line over 160 characters stays a judgment finding |
| Correction | a value written down wrong, an address, an account, a name, which the user corrects | Lists every live copy as one finding, and corrects them all on one yes, one commit per repository |
| Attribution and category | a meeting page with no zone; a mail domain no party has, asked as which zone it belongs to; a page in the wrong wiki or of the wrong `type`; a thread marked done with no outcome; an open action naming a thread that is not there | Proposes an answer and asks in one line. Never guesses which zone. It asks no more which party a person works for: there is no name check to feed |
| Wall | a file that points into a walled zone other than its own: a link, an embed, a path or a file copied whole | Says which file and which zone, and its fix: take the reference out, or move the file into that zone. Names are not a crossing |
| Judgment | a stale resume point, a Resume here block over `resume-max-words` (400), a published file drifted from its shared copy, an orphan page, two pages that disagree | Leaves the text alone and names the page to open. For a block over its limit it follows `resume-trim` (`python3 System/tools/history.py resume "<note>"` prints it with the target, 75% of the limit): with `ask`, the default, it offers a shorter one as a diff (*Where it stands* says now; *Keep in mind* loses what is settled or shipped; a durable fact moves to a working note, linked; the one Next action stays word for word; every boundary, confidence, trap and do-not-rebuild warning stays) and writes nothing without a yes; with `auto` it trims the block in this attended run by the same rules, reports the note, the words before and after and any new working note, says the same in the commit message, and holds a note with another session's uncommitted changes. Never overnight: a headless run only reports, whatever the setting says |
| Behind the share | a published file whose ledger row ends in `share`, and whose copy here differs from the shared one: colleagues edit it there, so the copy here is a snapshot | Names it last, as low urgency, and changes nothing |
| Fading | meeting pages or reading old enough to leave working memory, or a faded page linked again | Says how many, per wiki, and what to say: "fade the meetings". Nothing moves without a written proposal and a yes on it; see *Fading* below |

A fix the tool could make but holds back, because the file has changes not
committed, a date sits inside a name, or no repository could undo it, stays
in the report with its reason, as judgment. So does a path written as code
that leads to no note or to several, and a note with no `parent:` at the
project's own level, under a `Deliverables/` or `Sources/` folder, or in a
thread whose name another note shares.

## Nurture: "nurture X"

1. **The scope.** "The context" is the whole workspace. Otherwise resolve
   the name as the `threads` skill's *Resolving a name* does, against zones,
   projects, threads, the two wikis ("the meetings", "the library") and the
   Parties table. A party is every project whose `party:` index names its tag. Two
   candidates mean one question; never pick one.
2. **Gather**, changing nothing:
   ```sh
   python3 System/tools/nurture.py --scope "Zones/<Zone>/<Project>"
   ```
   One `--scope` per path, none for the workspace. For a wiki's scope, run
   that wiki's *Lint* as its skill says, reading pass included (`meetings`
   for the Meetings wiki, `knowledge` for Knowledge): what its reading
   finds is judgment, and its report stays where the *Lint* writes it. For
   the workspace, offer the reading pass rather than running it unasked.
3. **Mechanical.** Say how many, of what kinds, and ask once: "Apply all
   five?" On a yes:
   ```sh
   python3 System/tools/nurture.py fix --scope "<path>" --yes
   ```
   It applies them all, one commit per repository, naming only the files it
   changed, each only after the walls check passes on what it staged, hook
   or no hook (a refusal puts the change back). Relay the commits, and any
   fix it held with the reason. A no leaves them for the report. A note
   over `note-max-words` whose move is held for a reason that clears by
   itself (a session working there, changes not committed) is not asked
   about: the nightly run and the next wrap try it again, and a user who
   wants it now says yes to the move in this run. Three holds are the
   user's to settle, and each is one question that names its cause: a file
   in `history/` with the quarter's name that is not a history file of the
   note, a history page whose heading differs from the one the tool writes,
   and no `---` line under `## State of play`. Never offer the move for
   these three; say what to do with the file or the note, and change
   nothing without a yes. A note over its limit with nothing old enough to
   move is judgment: offer to split its long sections.
4. **Walls.** A wall finding is a reference into a walled zone. For each,
   say the file and the zone it points into ("the Pricing notes, a link into
   Personal") and nothing of what matched: not quoted, not paraphrased, not
   summarised. Offer its fix: take the link, embed, path or copy out, or
   move the file into that zone. On a yes, edit that file alone, and commit
   it in its repository through the hook. Never move material into another
   zone, and never decide alone. A finding for repeated wording says so
   in its fix: take the repeated wording out, or move the file into that
   zone; there is no link to take out. When one note repeats wording from
   four or more projects of one other walled zone, and the same wording
   is in four or more files of its own zone, the finding is one for the
   note and says it may be text from an old note template, with the two
   counts and no words. Offer what it says to do: put a copy of that
   template in `System/templates.local/`, or take the template text out of
   the notes, each on a yes. The wall check does not change, and the
   findings stay until the wording is common or gone.
5. **Attribution**, one at a time. Each finding carries its question, and a
   proposal when the context file settles one. An answer that says a value
   written down is wrong is a correction: see *A correction* below. Add your
   own from the page's
   addresses, the People table and the page's text, as the `intake` skill
   reads them; when the evidence points to two walled zones, propose
   nothing and ask. Ask in one line: "260310 Kick-off: Work, Acme?" On an
   answer, make the edit, commit it in its repository, and record it:
   ```sh
   python3 System/tools/nurture.py answered --path "<file>" --asked "<question>" --answer "<answer>"
   ```
   Attribution never asks which party a person works for, nor whose an
   entity page is: a party is an index and no check reads it as a wall. The
   one party question left is a mail domain no party has, asked as which
   zone the mail belongs to, and answered with `intake.py learn`.
6. **Judgment.** Name each with the page to open, and change nothing,
   unless the user answers one with the right value: that is a correction.
   **Behind the share** comes after it, apart: the shared copy is the one
   that counts, so say how many and which files, and fix nothing. Never
   call one drift.
7. **The report.** The tool wrote `System/generated/nurture/<date>.md`:
   what was fixed, what was asked and answered, and what is left. Say where
   it is.

Spoken: "In Work: four fixes ready, two questions and one wall. Apply the
four?" Then, after them: "Done, in two commits. The wall is in the Pricing
notes, between Acme and Birch: take it out?"

Written: the spoken answer on top, then the tool's list by kind, and the
commit hashes.

## A correction: "that's wrong, it's Y"

No check finds a wrong value; the user says the right one. It comes in two
ways: as the answer to an attribution or judgment finding ("that's wrong,
the domain is acmecorp.example"), or said outright during a pass ("Acme's
domain is acmecorp.example, not acme-corp.example"). It is one finding, and
it goes through the same tool the `threads` skill uses for *Correct*, so a
value is found and replaced one way only.

1. **Settle the two values**, as the `threads` skill's *Correct* does: the wrong one as it is
   written, the right one as the user gave it. When it is not clear which
   written value they mean, ask.
2. **List every live copy**, which changes nothing:
   ```sh
   python3 System/tools/nurture.py correct --old "<X>" --new "<Y>" --scope "<path>" --path "<the finding's file>"
   ```
   The scope is the pass's, none for the workspace. It lists what
   `correct.py` finds, by file and line, as one finding. With a scope, a
   copy in a walled zone other than the scope's, or in a Meetings page with no zone, is left out and left alone, and the tool prints the sentence
   *Zones and walls* in `System/rules.md` gives. Say that sentence, word for
   word, and nothing else about it: no file, no zone, no count, not that a
   copy exists. A copy in a file another session has changes in is held. A
   raw record is listed and never edited.
3. **Ask once**: "Five places have the old domain. Fix them all?" A hit
   that is right where it is, such as a heard form in Aliases, is named and
   kept out with `--leave <path>`.
4. **On the yes**, the same line with `--yes`, and `--why "<why>"` when the
   user gave a reason. `correct.py` writes each copy, marks the pages
   resting on a raw record corrected or superseded, and commits once per repository,
   only the files it changed. The day's report records the copies fixed,
   each commit, and the yes. Relay the commits, and anything held or
   refused, as *Correct* does.

A correction never runs overnight: it needs a person to say the right value,
and `correct --yes` is refused with nobody watching.

## Review: "review the context with me", "review the latest audit with me"

The guided review is the status page's **Context** tab. It lists what the
nightly run leaves, in the order walls, attribution, then judgment: an
attribution row is answered where it stands, *Later* puts a row off to a day,
and a judgment row has *Claude* (and *Codex* where installed),
which hands that one finding to a session with its path, the check and its
line. The day's report records each answer, so the next build knows.

On either phrase, open the tab, filtered to the scope the user named, and
stop. Where the page is not at hand, run *Gather* and read the list out, one
kind at a time, as *Nurture* does; no session limit, and no file of
decisions is kept. A wall is named by its file and its zone, never
quoted, and is fixed or left, never put off. When an answer would need walled
material in a file of another zone, change nothing and say
the sentence *Zones and walls* in `System/rules.md` gives, word for word: "A wall
holds some material back from this project, so I have not used it. Nothing was
written." Say that fading still needs its
own written proposal and a yes.

If `System/nurture-review.md` is there, an older release left it. Run
`python3 System/tools/nurture.py import-review`: it reads the record once,
turns each row deferred to a coming day into a *Later* row, and removes the
file in a commit of its own. The nightly run does the same.

## Fading: "fade the meetings", "fade the library", "what would fade"

Graded oblivion. Both wikis only grow, and every routing, briefing and
search starts by reading their index, so last week's call ends up read
through a year of calls nobody will ask about again. Pages fade instead, by
age, kind and use, and stay findable. Nothing is deleted.

**The words.** **"Fade the meetings"**, **"fade the library"** or **"what would fade"**: write the list of wiki pages that would leave working memory, go to the archive or come back, and why, and move nothing. The first fade on a wiki stops there; after it, one yes applies exactly that list. **"Keep X"** keeps a wiki page in working memory for good, and proposes bringing it back if it has faded. A page that fades takes its raw record with it, into the wiki's `dormant/raw/` or `archive/raw/`, renamed and never changed.

| Grade | Where | Who reads it |
|---|---|---|
| Working | `wiki/...`, listed in `wiki/index.md` | every routing, briefing and search |
| Dormant | `dormant/wiki/...`, listed in `wiki/index-dormant.md` with its date and why | a search that reaches back, and says so |
| Archived | `archive/wiki/...`, in no index | only "search the archive", or a question about a past year |

Age counts from the page's own `date:` or `published:`, never from the file.
A page linked from a live thread, a live project's notes or an open action
in a `Todo.md`, or carrying `pinned: true`, never fades. A page carrying
`superseded:` fades whatever links it, and never wakes. Person, entity and
concept pages never move: each keeps a short `## Earlier` section listing
what faded.

1. **The wiki.** "Fade the meetings" is Meetings, "fade the library" is
   Knowledge, "what would fade" is both. Nothing else fades.
2. **Read the judgment first**: `System/retention.md`, then
   `System/retention.local.md`, which wins.
3. **Propose**, which moves nothing:
   ```sh
   python3 System/tools/fade.py propose --wiki Meetings
   ```
   It writes `System/generated/fade/Meetings.md`: what would go dormant, be
   archived or wake, grouped by grade and kind, each with why, and its
   derived copies: the pages that go with it, the notes and ticked actions
   whose links are pointed at its new path, what stays as written, and the
   person and entity pages that list it under Earlier. A page superseded
   and still linked from a live note is named apart, since a link somewhere
   still points at the old version.
4. **Weigh it against the judgment.** Read the titles, and any page the
   retention files speak to. A page they say to keep, propose again with
   `--leave "<page>"`, once for each, and say why. Never leave out a page the
   numbers move without a reason from those files or from the user.
5. **The first fade on a wiki only proposes.** When the tool says it is the
   first, stop there: say how many would move, that nothing has moved, and
   where the list is. The user reads it, and changes `retention.local.md` or
   the settings where it is wrong. The tool keeps the command that applies
   it only in the written proposal. A later "yes", or "apply the fade", runs
   that command as the proposal gives it.
6. **Any later fade** asks once: "Forty meeting pages would go dormant and
   nine to the archive. Fade them?" On a yes:
   ```sh
   python3 System/tools/fade.py apply --wiki Meetings --id <id>
   ```
   It moves only what that written proposal listed and still qualifies, one
   commit per repository, the wiki's first, and points every link at the new
   path. A page whose note another session is changing is held, with why.
   Relay the commits and anything held.
7. **Write the Earlier lines.** For each person or entity page the apply
   added lines to, write two lines at the top of its `## Earlier` section,
   above the list: what the relationship was over those pages, in a
   sentence or two, from those pages alone. On a person page, only what any
   reader may see: who they met and when, never a figure or a position,
   since a person page is read on every side. Commit it in the
   Wikis repository.

Spoken: "Forty meeting pages would go dormant and nine to the archive.
Nothing has moved; the list is in the proposal." After a yes: "Done, in two
commits. Two pages were held: another session is changing a note that
links them."

### Keep: "keep X"

For a page the user wants in working memory for good:

```sh
python3 System/tools/fade.py keep --page "<page>"
```

It writes `pinned: true` and commits it. A page that has faded is then
proposed to wake, on its own: ask once, "It's in the archive. Bring it
back?", and apply on a yes. "Keep" is the word, never "wake", "back",
"open" or "restore": those are thread and desk commands.

### Waking

A dormant page linked again, from a live thread, a live project's notes, an
open action, or a working page that links it afresh, is proposed to wake
with the next fade, and moves back on the same yes. An archived page wakes
only on "keep". A page carrying `superseded:` never wakes, whatever links it.

## Overnight

The jobs extra's nightly job, `gr-nightly`, applies the mechanical
kind with nobody watching, and nothing else: attribution, wall and judgment
findings, and corrections, never change headless. It commits only the files
it changed, by name, never `-a` or `git add .`, and leaves alone any file
another session has changes in, since another session may have uncommitted
work in the same repository. Its line in the morning digest says what was fixed first, then
what waits. A long note whose older entries could not move for seven nights in a row is named once in a line of its own, by its name alone. Pages that would fade add a line of their own, once a wiki's
count reaches the setting's minimum: "41 meeting pages would go dormant and
9 to the archive. Say "fade the meetings"." Nothing fades overnight. When
the user asks what changed overnight, read the day's report.

After it, the step `tidy` takes what is only untidy and needs a choice, one
page at a time, and nothing else:

| Tidied at night | How |
|---|---|
| A note with no `parent:` | the assistant picks the thread or hub from a list of the project's own |
| A link whose name both wikis hold | the assistant picks which wiki the page means |
| A long project page or thread note | the assistant picks whole sections to move to a page beside it, which links back |

The assistant sees the page and the list, has no tools, and answers with
numbers; the script writes. Every paragraph is still there afterwards, or the
page is put back. Text that somebody saved meanwhile stays as saved. Each fix is one commit through the wall check, listed under
*Tidied for you* with *Undo*; a page undone is not tried again until it
changes. The step stops at ten pages, ten calls or three dollars a night. A page another
session has open, or with changes not committed, waits for the next night.
It runs only while *Tidy small things by itself* is on (`"tidy": "auto"` in
`System/garrick-settings.json`, the default).

What crosses a wall, whose a page is, which of two facts is right: always
asked, never tidied. What the step could not tidy stands in the closed line
under the questions in the Context tab, with the reason, and waits for
nobody: do not read it out as open work. A long meeting page, a to-do list,
the memory index and a raw record are never touched by it.

## Listening mode

As the `threads` skill's: the answer first, three sentences at most, no
paths, round numbers. A wall is said as its zone and the file's short
name.

## What this skill does not do

- **It adds no checks.** It sorts what `check.py`, `wiki_lint.py` and
  `drift.py` find. A new kind of problem gets a check first.
- **It never replaces the wikis' *Lint*.** "Lint the meetings" and "lint the
  library" work as they always have, and change no page: what only the
  user can settle becomes a question file.
- **It never repeats walled material**, in the conversation, the report or
  a commit message.
- **It never guesses** a zone, a party or a wiki, and never applies an
  attribution the user did not give.
- **It never commits two repositories together**, never stages what it did
  not change, and never pushes.
- **It keeps no score.** It counts findings by kind, and weighs none.
- **A report is a lead**, never permission to edit.
- **It never fades a page on its own**, and never without a written
  proposal the user could read. It never deletes a page, never edits a raw
  record, and never moves a page anywhere but its own wiki's `dormant/` or
  `archive/`.
