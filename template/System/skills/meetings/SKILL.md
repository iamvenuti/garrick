---
name: meetings
description: >
  Turn a conversation into a page in the Meetings wiki, and brief for an
  upcoming meeting. A conversation is a call's transcript, notes of a call
  pasted into the chat, or a mail exchange with people; the intake skill
  hands each one here from the inboxes. Use when the user says "ingest this
  transcript", "file this transcript", "file these notes", "file these as
  notes of a conversation", "import the meeting with X", "log this call",
  "prep me for X", "brief me for X", "prepare a brief for X", "who am I
  meeting with", "lint the meetings", or "compact the meetings". Also use right after a call ends, once its transcript is in
  Wikis/Meetings/raw/inbox/. A request to process the inbox goes to the
  intake skill, which calls this one.
---

# Meetings

Every conversation, from every zone, in one place: `Wikis/Meetings/`. Calls
and meetings arrive as transcripts; mail arrives as saved messages. This
skill turns either into a page there, and turns those pages into a briefing.
What reaches it from the inboxes has already been sorted by the `intake`
skill, which decides whether an item is a conversation at all.
The schema is `Wikis/Meetings/AGENTS.md`; it wins over this skill where the
two disagree.

Everything here works spoken or typed, per *Listening mode* at the end.

## Where things are

All paths are relative to the workspace root.
**One command at a time, as written, from the workspace root**: no `cd`, `;`,
`&&`, pipe or here-document, except where a reference gives one, which waits
for a yes. Read files with your file tool, whole, never `cat` or `grep`.
Write and change pages with it too, one page at a time: no script, and nothing
in `/tmp`.

| What | Path |
|---|---|
| Transcript inbox | `Wikis/Meetings/raw/inbox/` |
| Mail inbox, one per zone | `Zones/<Zone>/Inbox/` |
| Raw record, once landed | `Wikis/Meetings/raw/<YYMMDD-slug>.<ext>` |
| Meeting or mail page | `Wikis/Meetings/wiki/sources/<YYMMDD-slug>.md` |
| Person page | `Wikis/Meetings/wiki/people/<slug>.md` |
| Entity page, one per party and zone at most | `Wikis/Meetings/wiki/entities/<slug>.md` |
| A question only the user can answer | `Wikis/Meetings/questions/<YYMMDD> - <slug>.md` |
| Index | `Wikis/Meetings/wiki/index.md` |
| Pages that faded: dormant, listed in `wiki/index-dormant.md`; archived, in no index | `Wikis/Meetings/dormant/wiki/`, `Wikis/Meetings/archive/wiki/` |
| Log | `Wikis/Meetings/wiki/log.md` |
| Zones (with their flag), Parties (with their mail domains) | `System/context.md` |
| People, Aliases | `System/names.md`, or `System/context.md` until the update has moved them |
| A zone's open actions | `Zones/<Zone>/Todo.md` |
| Helper scripts | `System/skills/meetings/ingest.py`, `System/skills/intake/intake.py` |

The two scripts do the mechanical, easy-to-get-wrong parts. `ingest.py` names
and moves a transcript, rebuilds the index, logs the ingest and stubs a
person page. `intake.py`, the `intake` skill's helper, reads a saved mail,
suggests its parties from the addresses on it, files it as a conversation,
and records a domain the user has placed. Neither decides what a
conversation was about, who it was for, or which zone it belongs to:
that judgement stays here, in this procedure. Both find their own workspace,
so they can be run from anywhere; pass `--root` only to point them at a
different one.

## How conversations reach this skill

"Process the inbox" is the `intake` skill's. It lists every inbox, decides
what each item is, and hands each conversation here: a transcript to
*Ingest a transcript*, a mail exchange to *File a mail*. Asked directly for
one transcript ("file this transcript"), start at *Ingest a transcript*.
Notes or a transcript pasted into the conversation ("file these as notes of
a conversation", then the text) start at *Notes pasted in*, which saves
them to the inbox first.

## Which reference to read

Read this file, then only the reference that carries out the request: **whole,
every time, before you act**. The wall rules of that request stand there, and
nowhere else.

| Request | Reference |
|---|---|
| "ingest this transcript", "file this transcript", "file these notes", "file these as notes of a conversation", "import the meeting with X", "log this call", a mail exchange to file (*Ingest a transcript*, *File a mail*) | `reference/file.md` |
| "prep me for X", "brief me for X", "prepare a brief for X", "who am I meeting with", a question older notes may answer (*Older notes*), nothing on the wiki yet for X (*Nothing there yet*) | `reference/prep.md` |
| A question to write for the user (*A question for the user*), "work in the questions", "work in the answers", "work it in" (*Answers, and working them in*), a decision a later page changed | `reference/questions.md` |
| "compact the meetings" | `reference/compact.md` |
| "lint the meetings", "lint the wikis" | `reference/lint.md` |

A step that names a section of another reference, such as *A question for the user*, means: read that reference for it.

## A concise page

A meeting page or a mail page has one shape, so that it is read in a minute
and a search returns the page, not a retelling of the call:

1. **One line** on who was there and how long it ran (a mail: who wrote to
   whom, and when).
2. **`## Key points`**, short bullets: what was decided, what changed, what is
   open. A call over several projects stays one page with a bullet for each
   project.
3. **`## Actions`**, the table: what, who, by when.

Leave out the narrative (who said what, in order), small talk, a glossary of
what the recorder misheard, and timestamps. Quote only a commitment, a number
or a refusal, in the words said. Aim for about 350 words of body. The raw
record holds the rest word for word, and stays the record: nothing here
changes `raw/`.

**The length check is the user's switch.** `check.py` warns about a page whose
body is over `meeting-max-words` (450 unless the settings say otherwise), but
only for pages filed on or after the day the user turned the format on. When
the user says to turn it on ("make the meeting pages concise", "turn on the
length check"), write that day into `System/garrick-settings.json` as
`"meetings-concise": "<YYYY-MM-DD>"` (keep every other key) and commit it in
the workspace's own repository. A page's filed day is its `created:`. Without
the key the check says nothing, so pages filed before the format do not flood
the report.

## Listening mode

Same rule as the `threads` skill: spoken form when the user says they are
listening or the request arrived by voice; written form when they typed, or
asked for the detail.

- Spoken: the answer first, in three sentences at most. No tables, paths,
  links, addresses or commit hashes read aloud; a domain said as its name
  ("fernway dot example" only when asked); numbers rounded, dates as a day
  and a date.
- Written: the spoken answer on top, then the detail: paths, tables, links,
  commit hashes.

## A conversation that touches two walled zones

A record belongs to one zone. When a transcript in `Wikis/Meetings/raw/inbox/`
carries material for two walled zones, cut it with the helper, before it is a
record, instead of by hand. Speaker and timestamp alone never decide which
zone a passage belongs to: you propose the cuts, with the line numbers and
what each holds, and the user decides.

- **Split, by zone.** Propose one file for each zone: no file for what belongs
  to both, since no zone can take a joint file. Run `python3
  System/skills/meetings/ingest.py split --inbox <file> --part "<Zone>:<lines>"
  --part "<Zone>:<lines>"` with no `--yes`: it prints the files and the
  lines in each and writes nothing. Every line goes into a cut, or is dropped
  by name with `--drop`. Only on the user's yes in this session, run it
  again with `--yes`: the inbox file becomes the cut files, each with its own
  `zone:`, and the original is gone, because an inbox is no record. A cut
  carries only the original's date and type, never its title, attendees or
  summary, which can name the other zone's material: give each cut its own
  with `--title` (once per `--part`, in order), or it gets "Meeting <date>,
  <zone>". A cut is named by the original's date and its zone
  (`260310-work`), never by the rest of the original's name. File each one as
  its own conversation, with a page of its own.
- **A filed record is never edited and never cut.** A page that draws from
  two walled zones is migrated by Nurture into one page for each zone, on a
  yes per page.

A run with nobody to answer, such as a scheduled job, never writes.

## What this skill does not do

- **It does not transcribe audio or talk to a recorder.** The inbox folder
  is the whole interface, and notes pasted into the conversation go through
  it too: any app that can export `.txt`, `.md` or `.vtt` works. A recorder
  connector is an optional convenience that places a file in the inbox for
  you; without one, place it yourself, or paste the text.
- **It never talks to a mail provider, and holds no credentials.** A zone's
  `Inbox/` is the whole interface for mail. Getting mail there, by hand, by
  a rule, by a script or by the assistant's own connector, is outside this
  skill, and deciding that a mail is a conversation is the `intake` skill's.
- **It never sends, replies to or forwards a mail.** It files what arrived.
- **It never guesses the zone.** Unclear, it asks; it never invents
  an answer to keep moving. A domain names a party, and so a zone, only when
  Parties says so, and webmail never does.
- **It never edits `raw/`.** Pasted notes are written into `raw/inbox/`
  once, as pasted. A landed file is moved once, by `ingest.py land` or
  `intake.py file-conversation`, and never opened for writing again. A
  correction goes in the summary, never the source.
- **It never decides a wall for the user.** It only reads a zone's flag
  and says that something was held back, never what.
- **`prep` writes nothing unless asked.** Asked to save the brief, it
  writes that one file, in the project's `Deliverables/`, and commits it in
  that zone. Never a meeting page, a person page, another project or
  anything outside the zone. *Nothing there yet* is the one procedure here
  that writes before it is asked to save anything, and it asks its one
  question first; it is reached from *Prep* step 1 and never runs on its own.
- **It does not sweep or tidy `Todo.md`.** It appends this conversation's
  owed actions and nothing else: no re-triaging, no ticking off unrelated
  lines.
- **It never pushes, sends or shares.** Everything stays on the machine.
- **It never touches a page it was not asked about.** Filing one file does
  not re-check, re-summarise or re-file any other page.
