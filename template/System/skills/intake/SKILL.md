---
name: intake
description: >
  Sort everything waiting in the inboxes and file each item where it belongs:
  a conversation into Meetings, something to read into Knowledge, material
  for a project into that project's Sources. The single entry point for
  anything that came in, whether a recorder, a mail rule, a script or the
  assistant's own mail connector put it there. Use when the user says
  "process the inbox", "check the inbox", "what's in the inbox", "sort the
  inbox", "file my mail", "file this mail", "file what I dropped", or "file
  this" about a file in a zone's Inbox. Also use when a file lands in
  Wikis/Meetings/raw/inbox/ or in any Zones/<Zone>/Inbox/.
---

# Intake

Getting content into the workspace is fetching, and decides nothing. This
skill is where it gets decided, one item at a time, by the rules under
*The rules for where things go* below and the two in the *Ways in* section of
`System/rules.md`: everything lands in an inbox first, and the zone is checked
before anything goes into a project. Read both before the first item.

It does no filing of its own. A conversation goes through the `meetings`
skill's procedure, something to read through the `knowledge` skill's, and
project material through the commands below. Everything here works spoken
or typed, per *Listening mode* at the end.

## Where things are

All paths are relative to the workspace root.
**One command at a time, as written, from the workspace root**: no `cd`, `;`,
`&&`, pipe or here-document, which wait for a yes. Read files with your file
tool, whole, never `cat` or `grep`.

| What | Path |
|---|---|
| Recordings, as transcripts | `Wikis/Meetings/raw/inbox/` |
| Mail and any other file, one inbox per zone | `Zones/<Zone>/Inbox/` |
| Mail sent to one address for every zone, before its zone is settled | `Inbox/` |
| The rules for where things go | *The rules for where things go*, below, and `System/rules.md`, *Ways in* |
| Zones (with their flag), Parties (with their mail domains) | `System/context.md` |
| People, Aliases | `System/names.md`, or `System/context.md` until the update has moved them |
| A project's material | `Zones/<Zone>/<Project>/Sources/` |
| The helper | `System/skills/intake/intake.py` |

The helper does the mechanics: it lists, parses, suggests parties from mail
domains, and moves an item to the destination you give it, after checking
the zone. It never chooses a destination. Every filing command
takes one explicitly, and refuses without it. It never files through a
symbolic link that leads out of the folder it checked, the project or the
wiki, and never takes a linked file waiting in an inbox: either is refused
before anything moves, because the file would land somewhere other than the
folder that was checked. A link that stays inside that folder is fine.

## The rules for where things go

Recordings, mail and files you drop in. Getting them here is fetching, done by hand, by a script or by your assistant's own connector, and it decides nothing. Where each one goes is decided by these rules, one item at a time; this skill is the procedure.

- **Everything lands in an inbox first.** A recording as its transcript in `Wikis/Meetings/raw/inbox/`; mail and any other file in the `Inbox/` of the zone it belongs to, or in the workspace's own `Inbox/` when one address serves every zone: there its zone is settled before anything else, from its parties, confirmed. An inbox is never a project, and nothing in one is committed.
- **A recording is always a conversation**, filed in Meetings.
- **Mail and files go where they belong:**
  - a conversation (a mail exchange with people, notes of a call) is filed in Meetings, with its zone;
  - something to read (a newsletter, an article, a report) is filed in Knowledge, with no zone. If it comes from a party's domain, ask before treating it as published;
  - material for a project (a client's document, a contract, a data file) goes into that project's `Sources/`. If it came by mail, the mail is filed in Meetings as a conversation too, and only the attachment goes to the project. A mail the Meetings wiki keeps out goes whole into a project's `Sources/` only when the user says it is material, not a conversation.
- **The zone comes from the addresses, confirmed.** A domain in the Domains column of Parties names its party, and the party's row names its zone; a plus tag (`you+acme@`) is a strong hint. Personal webmail never names anyone, and neither do your own addresses (listed under Me in `System/context.md`): they carry what you forward, and the people inside the forward are the ones who count. Ask when a domain is unknown, when the parties on a mail sit in two walled zones, and for a company that is always asked about.
  The script asks too: a mail whose addresses name a party of another walled zone, or settle nothing when no party is given, stops with `Needs your answer first`. Filed as something to read, a mail whose addresses name a party of any zone stops the same way, because every zone reads Knowledge. Pass `--confirmed` only after the user has answered.
- **Check the zone before anything goes into a project.** A walled zone's material goes only into that zone. If the project is in another walled zone, stop, and say only the sentence under *Zones and walls* in `System/rules.md`, word for word.
- **Unsure of the kind, the zone or the project: ask**, in one short line. Never guess which zone.
- **Code moves, parses and lists; it never chooses where a thing goes.**

## Which reference to read

Read this file, then only the reference that carries out the request.

| Request | Reference |
|---|---|
| "process the inbox", "check the inbox", "what's in the inbox", "sort the inbox", "file my mail", "file this mail", "file what I dropped", "file this" | `reference/process.md` |
| A run with nobody to answer (*Running unattended*): read `reference/process.md` too | `reference/unattended.md` |
| A note to yourself | `reference/note.md` |

A step that names a section of another reference, such as *A note to yourself*, means: read that reference for it.

## A mixed conversation

A transcript for two walled zones is a question, and a yes is not the end of
it: the transcript is cut in the inbox, before it is a record, by zone. Hand
it to the `meetings` skill's *A conversation that touches two walled zones*:
it proposes one file for each zone, with the cut points, and writes nothing
until the user says yes. There is no joint file: no zone can take one.
Speaker and timestamp alone never decide which zone a passage belongs to;
you propose, the user decides. Then each file is filed as its own
conversation.

## Replies

Spoken, three sentences at most, the answer first:

"Five waiting: Theo's call and four mails. Filed the call with Theo: the
board said yes to March, and you owe him the draft by Friday the 9th. The
newsletter went to the library, Owen's quotes are in Acme Review, and
Marta's mail copies both Acme and Birch, who sit in two walled zones: Work
or Home?"

Add a sentence only for what the user must know: a question, a wall that
held something back, a learned domain, a failed commit.

Written: the same, then each item's destination as a path, any domain
recorded, the actions added, and the commit hashes.

## Listening mode

Same rule as the `threads` skill: spoken form when the user says they are
listening or the request arrived by voice; written form when they typed, or
asked for the detail. Spoken: no paths, tables, addresses or hashes read
aloud; a domain said as its name; dates as a day and a date.

## A question about an item

`intake.py` closes the open question about an item of a zone's `Needs you`
folder when a command files, skips or moves it (`file-conversation`,
`file-reading`, `file-to-project`, `file-note`, `skip`, `process-notes`), and
writes `closed:` in the question's record. Commit that file with the zone. An item
removed by hand keeps its question.

## What this skill does not do

- **It never fetches.** It holds no credentials and never talks to a mail
  provider. Whatever put an item in the inbox (you, a rule, a script, a
  connector) is outside it.
- **It never guesses the kind, the zone or the project.** Unsure, it
  asks one short question. It never guesses which zone applies.
- **It never puts a mail itself into a project** unless the user said the
  mail is material and not a conversation. Otherwise the mail is a
  conversation, in Meetings, and only its attachment goes to `Sources/`.
- **It never gives a Knowledge page parties, a party or a zone.** Knowledge
  carries nobody's confidence; that is why it may be used anywhere.
- **It never edits a raw record**, and never commits anything from an Inbox.
- **It never sends, replies to or forwards anything.** It files what arrived.
- **It never touches an item it was not asked about.** Processing the inbox
  covers what `list` showed; one named item means that item only.

## The wall rules of the references

Each stands in its reference too, where it applies. It is also here, so that no wall rule depends on a reference being opened.

### From "Process the inbox", in `reference/process.md`

6. **For project material, the project.** The candidates are the projects in
   that zone. One: use it and say its name. Several: ask, "Acme Review or
   Supplier Audit?" A project that names the item's party in its hub's
   `party:` index is the likelier. Never offer one in another zone.

- **Material that came by mail**: first the mail itself, as a
  conversation, through *File a mail* up to its page. Then each
  attachment the project needs:
  ```sh
  python3 System/skills/intake/intake.py extract-attachment --mail <slug> --project "Zones/<Zone>/<Project>" --name "<attachment name>"
  ```
  It saves the attachment into the project's `Sources/`; the raw record
  keeps its own copy. It refuses a mail with no finished page, a project
  or a project in another zone.

- **Material dropped as a file**:
  ```sh
  python3 System/skills/intake/intake.py file-to-project --file "Zones/<Zone>/Inbox/<file>" --project "Zones/<Zone>/<Project>" [--parties <tag>]
  ```
  `--parties` is whose material it is, an index and optional. It moves the
  file into the project's `Sources/`, and refuses a mail, a project in
  another zone, and a name already there (pass `--name`
  for another).

- **A mail that is itself material**, only when the user said so (step
  4), the same command with `--as-material`:
  ```sh
  python3 System/skills/intake/intake.py file-to-project --file "Zones/<Zone>/Inbox/<file>" --project "Zones/<Zone>/<Project>" [--parties <tag>] --as-material
  ```
  It runs the same zone checks, and asks first when the mail's addresses name a party of another walled zone, and saves the mail whole
  into `Sources/`. A `.eml` gets one header added at the top,
  `X-Garrick-Parties`, naming the parties given, as an index; nothing else in it changes. Never pass
  the flag to get round the refusal for a mail that is a conversation.

**When a command refuses because of a wall, stop.** Leave the item where
it is, and say only the sentence the rule gives: "A wall holds some
material back from this project, so I have not used it. Nothing was
written." Not the project, not the party, not the person, not the
subject, not the file. Never retry with other parties to get round it.

9. **Commit, one repository at a time.** Meetings and Knowledge pages go in
   the `Wikis` repository, in separate commits, as each skill says. A file
   saved into a project goes in its zone's repository, by name:
   ```sh
   git -C "Zones/<Zone>" add -- "<Project>/Sources/<file>"
   git -C "Zones/<Zone>" commit -m "<Project>: <what it is> received from <person>"
   ```
   The zone's pre-commit hook runs the wall check on it. Nothing in an
   Inbox is ever committed. Never push.

### From Running unattended, in `reference/unattended.md`

- **Write only where intake files things:** the inboxes, `Wikis/Meetings/`, `Wikis/Knowledge/`, a project's or a thread's `Sources/`,
  a zone's `Todo.md`, and the `Needs you` question files below. Run no command but these: `intake.py` with `list`,
  `parse`, `file-conversation`, `file-reading`, `file-to-project`, `extract-attachment`, `skip` or `ask`, and `ingest.py`
  with `land`, `index`, `log` or `link`. Anything else is refused, `learn`, `person` and `move-to-zone` among it: what
  decides a wall is the user's to write. Send, share and delete nothing, and never delete anything that is not an inbox
  item you have just filed.

- **Never ask in the conversation.** An item you would ask about stays in its inbox, and you write the question as a file:
  ```sh
  python3 System/skills/intake/intake.py ask --file "Zones/<Zone>/Inbox/<file>" --question "Acme Review or Acme Renewal?" \
      --option "Acme Review=File it in Acme Review" --option "Acme Renewal=File it in Acme Renewal"
  ```
  The question is one short line and each answer a short label and what it does. It names nothing from a walled zone
  other than the item's own: for a transcript or a mail across two walled zones it asks only which zone files it. The
  helper refuses a question that names another walled zone's party or person.

- **Something to read that names a party** is refused by `file-reading` with "Needs your answer first", whatever zone the
  party is in, because every zone reads Knowledge. Leave it in its inbox and ask. The one answer an unattended
  run can carry out is a button, and the line says what to do otherwise:
  ```sh
  python3 System/skills/intake/intake.py ask --file "Zones/<Zone>/Inbox/<file>" \
      --question "Is this mail written to you? If it is published, say 'file this mail' in a session." \
      --option "Written to me=File it in Meetings"
  ```
  When the refusal names another walled zone, or says the addresses cannot be read, the run cannot file it in Meetings
  either. Then give no button:
  ```sh
  python3 System/skills/intake/intake.py ask --file "Zones/<Zone>/Inbox/<file>" \
      --question "This mail needs you to say where it goes: say 'file this mail' in a session."
  ```

- **An item that is in the Meetings inbox or the workspace's own `Inbox/`, and whose zone the rules do not settle, gets no
  question file**, because no zone may hold it. Leave it where it is and go on; the page then says it needs the user.

### From A note to yourself, in `reference/note.md`

- **A destination in two zones** is refused: a note is about one place.

- **A note waiting in a zone's inbox** is filed only in that zone.
