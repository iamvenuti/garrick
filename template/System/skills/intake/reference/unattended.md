# Intake: running unattended

Read `../SKILL.md` first: it says where things are, how to answer, and what may cross zones. This file is the procedure.

## Running unattended

The status page's *Process the Inbox* button runs this skill in the background, with nobody to ask. The request says
"unattended". Then the steps above hold, with these changes. The helper checks what it can; the run is also checked
afterwards, and a change outside the paths below is left as it is, reported, and nothing in that repository is committed.

- **Write only where intake files things:** the inboxes, `Wikis/Meetings/`, `Wikis/Knowledge/`, a project's or a thread's `Sources/`,
  a zone's `Todo.md`, and the `Needs you` question files below. Run no command but these: `intake.py` with `list`,
  `parse`, `file-conversation`, `file-reading`, `file-to-project`, `extract-attachment`, `skip` or `ask`, and `ingest.py`
  with `land`, `index`, `log` or `link`. Anything else is refused, `learn`, `person` and `move-to-zone` among it: what
  decides a wall is the user's to write. Send, share and delete nothing, and never delete anything that is not an inbox
  item you have just filed.
- **Never pass `--confirmed`.** Only the user's own answer confirms a filing the helper refused with "Needs your answer
  first". The helper refuses the flag in an unattended run, and the item stays in its inbox with its question.
- **File without asking** what the rules settle: a mail whose domain a party lists in its zone, a transcript that names
  its parties, something to read from a sender no party owns, a file for the one project of its zone.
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
- **An item that already has an open question** is not asked again: `ask` says "already asked". Go on to the next.
- **A further question.** When filing an answered item stops with `Needs your answer first`, the script writes the new
  question on the item's card itself. Leave the item and go on.
- **Answered.** A request that says the user answered a question names the item and the answer: file that one item as the
  answer says, and nothing else.
- End with one line, "Done", and nothing about the content.
