# What a connection may reach

Each connected assistant has a reach: the zones it may read, and the zones it may write. You set it in Settings, *Remote access*, on the connection's card, under *What it may reach*. A new connection reaches no zone.

## What can I give it?

| Choice | What it means |
|---|---|
| *Read* and *Write*, for each zone | Separate boxes. A write can be on without a read. An open zone goes on when you tick it; a walled one shows [its notice](remote-privacy.md#the-notice-before-a-walled-zone) first |
| Knowledge and Garrick's docs | Always readable, by every connection |
| A connection that only reads | Chosen on the sign-in page. It reads every zone you give it, all at once, and has no way to save. One chat can then hold material of several walled zones, so its notice is another one |

The card says "Reaches Acme and Work." with the zones that are on, for reading or for writing. With none it says "It reaches no zone yet."

When Settings shows "Garrick cannot read what this gives away, so it cannot be turned on. Update Garrick." in place of a notice, there is no *Turn on*. The same holds for the switches below.

## What else can I let it do?

Four switches stand on the card, all off. A tick shows the whole warning with *Turn on* and *Cancel*, and nothing is on before *Turn on*. Turning one off is one press.

| The switch | What it says |
|---|---|
| [*Open a Claude Code session that you continue in the Claude app*](remote-sessions.md) | "It can start one without asking you. A session can change files and run programs on this Mac, also outside its zone." |
| [*Save whole files, and give links to files*](remote-files.md) | "Whoever has a link can use it while it works, with no sign-in. Garrick does not check inside Office files or pictures." |
| [*Give a Claude Code session work and read its answer here*](remote-work.md) | "Without asking, it reads its zone, the wiki pages the walls allow and the names in your context file for every zone, and it searches the web. Prompts and answers pass through the assistant's provider." |
| [*Give a Codex session work and read its answer here*](remote-codex.md) | "Without asking, it reads its zone, the Knowledge wiki, the names in your context file for every zone, and this Mac's name, accounts, apps and network setup. Prompts and answers pass through both providers, the assistant's and Codex's." |

A connection that only reads can have the second alone, as *Give links to files*.

## When does a zone go off by itself?

- **A new zone** is off, and so is one that you removed and made again under the same name.
- **A zone that becomes walled** is off, because you never read its notice for this connection. Settings says *Off since it became walled*.
- **A zone whose folder Garrick cannot recognise** is off until you turn it on again. That happens on a disk that keeps no creation time, or on an external disk whose number changed. A zone turned on with Garrick 0.82.0 or earlier has no marker, so it stays off until then too.

A walled zone that you open later stays on.

## One zone for each chat

A connection can hold several zones, and each chat works in one of them. A new chat asks which: "Which zone should this chat work in: Home or Work?" Until you answer, it can look only in Knowledge and Garrick's docs. To change, ask the assistant to change.

This helps against honest mistakes. It is not a barrier: a chat remembers what it read before the change, and the assistant can change without being asked. **Use a separate chat for each zone.**

A chat holds its place with a handle that `places` gives and that lasts twelve hours. When the assistant sends none, Garrick answers "Call places first, in this chat, then send the handle it gives.", and it goes on in the same chat. After you change the connection's reach at the Mac, it must start a new chat.

## What does it say about a zone it may not reach?

Nothing that tells you the zone is there. A zone outside the reach, and a name that is no zone, get the same words: "This connection holds no zone of that name." A project, a thread or an id of such a zone is answered as one that is not there. No count or title changes.

A chat that names another zone of its own connection is told that it works in one zone at a time, and that nothing was changed.

## What does it see of the two wikis?

- **Knowledge**: all of it, except a page that names a zone or a party.
- **Meetings**: only the pages of the zone the chat works in. A page with no zone, or with several, is not listed or counted. When a meeting is missing, look at its `zone:` line at the Mac.

## A connection from before 0.110.0

It had every open zone. The update turned those on once, by name. After that nothing comes back by itself. If you go back to an older Garrick, that one gives every connection all your open zones again.

## Names of connections

A connection is one sign-in, and not one device: every device that uses the sign-in shares it, and Garrick cannot tell which they are. Give each a name of your own on the sign-in page or in Settings, up to 60 characters. The card also shows where the sign-in returned, when it connected, when it was last used, and a short id that opens nothing.

Your name for a connection is shown in Settings only. It is kept in two files on this Mac that only your account can read: the extra's own store, and the Mac app's copy of what Settings last showed. A note, a log line or a mark carries the client's own name, never yours.
