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
`&&`, pipe or here-document, which wait for a yes. Read files with your file
tool, whole, never `cat` or `grep`.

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

Read this file, then only the reference that carries out the request.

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

## The wall rules of the references

Each stands in its reference too, where it applies. It is also here, so that no wall rule depends on a reference being opened.

### From Ingest a transcript, in `reference/file.md`

3. **The zone, never guessed.** The zone is what the wall reads: a page with
   no `zone:` is unfinished, and nothing on it may be used in a project until
   it has one. When the transcript does not make it obvious, ask in one line,
   with a spoken form ready:

   - Written: "Which zone is this?"

   - Spoken: "Which zone?" With two or three zones, say their names instead,
     as in "Clients or Home?"
   A call that touches two walled zones is split by zone before it is filed
   (*A conversation that touches two walled zones*, below). `parties:` is an
   index of who was on the call, written from the People and Parties tables
   when they settle it, and never asked for; a page without it is finished.
   A party not yet in the Parties table: offer to add it, in the zone the
   page is in, as the `threads` skill does for a new project's party: "X
   isn't a party yet. Add it to \<zone\>?" Re-read `System/context.md`
   right before adding the row (another session may have added it first),
   then add the Parties row with a Learned cell, `<today>, user`, as
   `scaffold.py party` writes one.

Spoken: "Filed the call with Acme, 27 September. You owe Dana the price
sheet by Friday; that's on the Work list." Add a third sentence only for
something the user must know: a wall held something back, a new party or
person was added, a commit failed.

### From File a mail, in `reference/file.md`

A mail exchange is a conversation like any other, so it becomes a page
beside the meeting pages, with the same `zone` and `parties`, and every wall
reads it the same way. The mail itself never goes into a project's
`Sources/`; an attachment the project needs is saved there by the `intake`
skill once this page exists. One mail at a time.

- `ask` empty: use the suggested parties as the `parties:` index. Add a
  party only when the text plainly shows it (a Cobalt mail about Acme's
  renewal is `acme, cobalt`), and only if it sits in this zone.

- `ask` with a reason: ask in one line, naming what you found, and wait.
  Never guess which zone. It asks when a domain is unknown, when the
  parties sit in two walled zones, and for a company that is always asked
  about. Spoken forms:

  - No match: "Which zone is the mail from Pat at fernway.example?"

  - Webmail: "The mail from Pat is from a Gmail address. Which zone is it?"

  - Two walled zones: "Marta's mail copies both Acme and Birch, and they
    are in two walled zones. Work or Home? It is filed in one."

  - Wrong zone: "That's an Acme mail in the Personal inbox. File it in
    Work instead?" If yes, move the file to that zone's `Inbox/` and parse
    it again.

5. **File it.**
   ```sh
   python3 System/skills/intake/intake.py file-conversation --file "Zones/<Zone>/Inbox/<file>" [--parties <tag>,<tag>] [--title "<short title>"] [--date YYYY-MM-DD]
   ```
   It moves the original into `Wikis/Meetings/raw/<slug>.<ext>`, untouched,
   and writes a draft page at `Wikis/Meetings/wiki/sources/<slug>.md` with
   `type: email`, the zone, the parties index when given, the addresses and the attachments.
   It prints `<slug>\t<raw path>\t<page path>`. The title defaults to the
   subject without its `Re:` and `Fwd:`; pass a better one when the subject
   says little. It refuses a party of another walled zone than the Inbox's.

Spoken: "Filed Dana's mail about the pallet forecast under Acme. It's on the
Work list: test the commitment by Thursday." Add a sentence only for a
question, a learned domain, a wall, or a failed commit.

### From Prep: "prep me for X", "brief me for X", "prepare a brief for X", in `reference/prep.md`

2. **Whose behalf this is for.** A wall is checked against a project's
   party, so find one: the thread in focus this session, or ask "which
   project is this for?" if none is. If the user explicitly wants the
   wiki's own record with nothing filtered (no project in view at all),
   say plainly that no wall was applied, because there was no project to
   check it against.

4. **Run the wall check**, exactly as the `threads` skill does before
   writing meeting material into a project. The wall is the zone:

   - A page missing `zone`: unfinished, leave it out, and say that one page
     needs finishing before it can be used.

   - A page whose `zone` is another walled zone than the project's, with
     nothing in this request asking to cross zones: leave it out entirely.
     Not quoted, not paraphrased, not summarised, not mentioned as having
     happened. A page of an open zone, or of the project's own, passes.

   - A `Todo.md` line of another walled zone, or a thread of a project in
     one: leave it out the same way. A zone's `Todo.md` is that zone's.

   - Nothing else backs this step up while the brief stays in the
     conversation: the zones' pre-commit wall check reads only what is about
     to be committed. A saved brief (step 7) is committed, so the hook reads
     it too, but only after this check has decided what it says.

6. **If a wall held anything back, say so in the words the rule gives, and
   nothing more**: "A wall holds some material back from this project, so I
   have not used it. Nothing was written." No title, date, party, person,
   subject or count, even if asked in the same breath.

- Commit it in the zone's own repository, so the pre-commit hook runs
  the wall check on it. The thread note whose row was edited goes in
  the same commit; with none edited, leave out the second `add`:
  ```sh
  git -C "Zones/<Zone>" add -- "<Project>/Deliverables/YYMMDD - <name>.md"
  git -C "Zones/<Zone>" add -- "<Project>/Threads/<Thread>/<Thread>.md"
  git -C "Zones/<Zone>" commit -m "<Project>: brief for <X>"
  ```
  When the hook refuses, take the material out and commit again, and
  tell the user only that a wall held something back. Never
  `--no-verify` unless the user asks for it in this request. If the
  refusal looks wrong, name the file and the command that lets that
  refusal through once (`python3 System/tools/check.py allow <path>
  <id>`) and stop: only the user writes an allowance, in a terminal.

7. **Save it only when asked**: on a yes to the offer that ends a brief
   made for a project (below), or when the user asks unprompted ("save the
   brief in this project's Deliverables"). Never on your own initiative,
   and never the unfiltered record of step 2, which has no project to hold
   it. A no writes nothing.

A brief made for a project ends with one question, the offer to save it:
"Save it in Supplier Review's deliverables?" A yes runs step 7. A brief
the request already asked to save has nothing left to offer, and the
unfiltered record of step 2 has no project to hold it, so it offers
nothing.

### From Nothing there yet: from an ordinary request to a saved brief, in `reference/prep.md`

Nobody is asked for a tag, a thread name, a mail domain, a person's row, a
second wall or an integration. The tag comes from the script, the names
come from the user's own words, and the rest is written later, when
something needs it.

And where material is in hand that names both, and they sit in two
walled zones:

> These notes mention both, and they are in two walled zones. Which zone
> is this brief for? What belongs to the other stays out.

5. **The same organisation in a second capacity: ask which zone.** Where
   the user says the new party is an organisation already in Parties, under
   another hat, the two sit in two zones, and the zone wall holds them
   apart:

   > Is this the same Acme Corp in another capacity? It goes in its own zone,
   > and the zone keeps the two apart.

   A yes writes the row in the other zone with `--also`. A no is a new
   party under its own name. Never guess which, either way.

8. **Back to *Prep*, step 1.** The name now resolves, the project from step
   6 is the project its wall check runs against, and the brief is composed
   there, by its steps 3 to 6.

What this route never does: resolve two parties of one name by itself,
guess a zone, create a zone, write a mail domain, a person's row or an
alias nobody asked about, brief across more than one party, send anything,
or ask the user for a tag.

### From Older notes: how far a question reaches, in `reference/prep.md`

Old pages fade out of working memory, by age, kind and use, as the `nurture`
skill's *Fading* says: dormant pages to `dormant/wiki/...`, listed in
`wiki/index-dormant.md`, and archived ones to `archive/wiki/...`, in no
index. Each keeps its frontmatter, so its zone and parties decide where it
may be used exactly as before: every wall check in *Prep* and in the
`threads` skill applies to it unchanged.

- **A page carrying `superseded:`** is never quoted as current. Say what
  replaced it, and quote the replacement instead, when the wall allows it.

### From A question for the user, in `reference/questions.md`

- **`zone` is that of the pages it comes from**, never guessed, and the
  walls read it as they read a page: a question with none is unfinished.
  `parties` is an index, optional. A question that would draw on two
  walled zones is two questions, one for each.

1. List the files in `questions/` with `status: answered`. For each, run
   `question-work --wiki Meetings --file "questions/<file>"`. It names the
   raw answer to cite and the pages the answer may change, and leaves out
   every page not in the question's own zone (one of another walled zone, one with no zone, or not readable plainly), and a page that is not there.
   When it says the wall sentence, say it once, word for word, and name no
   party, page or subject. A refusal with that sentence stops this question;
   go on to the next, and change nothing for it.

### From Compact the meetings: "compact the meetings", in `reference/compact.md`

4. **Then the rest, in batches**, of about fifty pages, one commit per batch in
   the Wikis repository: "Meetings: compact <n> pages, <first date> to <last
   date>". Git keeps every long version. Each batch passes the wall check as
   any commit does; a page the check refuses stays as it was and is named.
   Say after each batch how many pages and words went. A zone's walls hold
   as in every other step: a page is rewritten alone, and nothing from one
   page goes into another.

5. **Never touch** `raw/`, a page's `zone:` or `parties:`, a question file, an
   entity or person page, or a page with `pinned: true` unless the user asked.

### From Lint: "lint the meetings", "lint the wikis", in `reference/lint.md`

5. **Open sections.** The script's list ends with every line under an
   *Open* or *Open issues* heading, each a question it could become. The
   list comes in groups, one per zone. Show one group at a time
   and ask once per group, never once for two groups together, and never
   for groups two walled zones stand between. On a yes, run
   `python3 System/status/page_action.py question-open-sections --wiki
   Meetings --confirm true --pages "<page>,<page>"` naming that group's pages; it refuses pages from
   two groups. It writes one question file per line, the page
   as `origin:` and `pages:`, the page's own `zone:` and `parties:` index copied
   exactly, and changes no page. Without a yes, write nothing: a run
   without `--confirm` only lists. A page with no `zone:`
   gets no question, and the list says why: it is an unfinished page, so
   finish it first. A line a question already asks is not proposed again,
   whatever that question's status. Nothing is removed from the page; the
   line stays until its question is answered and worked in.

2. Read the index and a sample of the last three months' pages, one party
   at a time, for: **contradictions** (two pages about one party stating
   incompatible facts, such as a figure or a date agreed); **missing
   pages** (a person named on three or more pages with no person page);
   **unfinished pages** (no zone, which `check.py` lists too);
   and **stale positions** (a page's decision a later page about the same
   party reversed, with nothing on the earlier one saying so).

3. Write the report as `wiki/lint/<YYYY-MM-DD>.md`, a finding per line
   with both pages linked and a suggested fix. It stays in this wiki:
   never copied into a project, never into Knowledge, since it lines up
   what several parties said.

4. **A finding only the user can settle**, such as a contradiction the
   records do not decide, is also a question file, as *A question for the
   user* says, for one party at a time. The report line links it.
