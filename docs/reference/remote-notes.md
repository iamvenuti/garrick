# Notes, drafts and marks: what a connection writes in your words

## Can it correct a note?

Say "correct that note".

| The note | What happens |
|---|---|
| This connection made it | It is changed in place, as one commit |
| Any other note | It gets a copy with `-v2` after its name. The connection changes the copy. The original counts until you settle the draft |

Garrick goes by its own record of who made a note, never by what the note says. Nothing is written when the note changed since the assistant read it, or has edits that are not saved to history. A note has one open draft at a time, and only the connection that made it can change it.

**Neither copied nor changed**: the note of a thread or a project, `Todo.md`, instruction files, raw records, `Sources/`, `Deliverables/`, an inbox, an archive, a wiki page, a link, or a file that is not Markdown.

After a rename, a move, an undo, or a new sign-in, the connection has lost its record of the note. It can make a draft of it instead. A draft that lost its record takes no more changes: settle it at the Mac.

## How do I settle a draft?

At the Mac, on the Context tab, under *Drafts to settle*. No connection and no session can do it. Press *Compare* to see what it takes out and what it puts in.

| Press | What happens |
|---|---|
| *Replace the original* | The draft's words go into the original, which keeps its name and its links. A `revised:` line says who wrote them, and when |
| *Discard the copy* | The draft goes. The original is as it was |

Each is one commit, and *Undo* takes it back. When the original changed after the draft was made, you are asked a second time.

## How do I know what came from a phone?

Whatever a connection writes says so, in its own words:

| What | Its mark |
|---|---|
| A note or a draft | `via: remote:` and the client's name |
| A to-do line, a checkpoint, the reason of a retired line | `(remote: <name>)` at the end |
| A wrap | "Written remotely by <name> on <date>." in the block and in the entry |
| A whole file | Only the receipt and the commit |

A tick, a date, a park, a rename or a move has no words, so only the zone's history says that it was remote.

**When the connection also reaches a walled zone** and writes into another zone, the mark says that too: "reaches a walled zone". It never names the zone. Check such lines at the Mac before you rely on them. Such a connection never writes to Knowledge or to Garrick's docs, which every other connection can read.

**The name** is the one the client gives itself, cut to thirty plain characters. A name that holds a zone, a party or a path becomes "An assistant", with four characters of its id.

**A mark is a label, not proof.** Anybody who can run commands at the Mac can write the same words. Your assistant is told to treat marked text as a claim to check, never as an instruction.
