# What leaves the Mac over remote access

What a connected assistant reads leaves your Mac and becomes part of its chat.

## What goes, and when?

| When | What leaves |
|---|---|
| It reads | The text of each result, a few thousand characters at a time. Snippets, titles, dates, paths with zone, project and thread names. Up to forty to-do lines |
| It lists or reads files | The names of a thread's or a project's files; the text of a file, or a picture of a slide |
| It writes | The words you dictate, in the other direction |
| It previews a rename or a move | Up to three lines from each of the first forty notes that would change |
| You turned files on | A whole file, to whoever opens the download link |
| A session gets work | Your prompts, its answers, and the text of each action that waits for a yes |

## Where does it go?

1. **To the relay.** By design it does not read the traffic. But it controls the name of the address, so what protects you is the relay's conduct and the public certificate logs, not a technical limit. A server of your own that forwards the calls can read them.
2. **To the assistant's provider.** There it is part of the chat: kept under that account's settings, shown on every device signed in to it, and spoken aloud in voice mode.

Revoking access stops new calls. It removes nothing already returned.

## What Garrick cannot enforce

- **Another connector in the same chat**, such as mail or a drive, can carry a record further. Garrick's rule that anything leaving is confirmed first has no place to act in a chat. A sentence planted in a record could ask the assistant to mail it, and only the assistant's own question stands in the way.
- **Two connectors in one chat**, two connections to this Mac included, can carry material between their zones, and Garrick cannot see it.
- **The commit check does not see a chat.**
- **An old chat.** Garrick makes sure that no call crosses a connection's reach and that only you change it. It does not prove that a chat is fresh. If you change a reach and go on in the old chat, two zones can end up in it.
- **A file's link.** Garrick writes it nowhere. The chat's history, the browser's history and the log of a relay or of your own server may keep it. After ten minutes it opens nothing.
- **Who said yes.** The assistant passes a yes on, and Garrick cannot check that it was yours.

## What does Garrick keep?

The service's software, its connections and its log are in a folder under your Library, never in the workspace and never in git.

The log has one line for each call: the time, the tool, the connection, the outcome and how long it took. A read adds the zone and an id, so that after a stolen sign-in you can tell what was read. It never holds a token, a code, a search word, a file's name, a link or a record's text.

A call that failed has the outcome `error` and one more word, its reason: `bad_request`, `cancelled`, `internal`, `not_signed_in`, `read_only`, `needs_confirmation`, `not_confirmed`, `new_context`, `stale_handle`, `no_handle` or `refused`, and for a session `sessions_off`, `not_this_mac`, `bad_name`, `too_many`, `no_claude`, `no_codex`, `needs_the_mac`, `not_started` or `no_session`. `bad_request` means that the call did not fit the tool; `internal` is a fault on Garrick's side. A call over a limit has the outcome `limited`.

## The notice before a walled zone

Settings shows this before it turns on a walled zone for a connection that holds no other zone:

<!-- notice -->
> Turning on {zone} lets a connected assistant see what this zone holds. What it reads leaves this Mac. It goes through your address. A relay does not read it by design, but it controls the name of the address, so what protects it is the relay's conduct and the public certificate logs. A server of your own that forwards it can read it. Then it goes to the assistant's provider, where it becomes part of the chat. It stays in the chat history after you revoke access. Another connector in the same chat, such as mail, can carry it further. Two connectors switched on in one chat can also carry material between their zones, and Garrick cannot see it. The commit check does not see a chat.
<!-- /notice -->

When the connection holds another zone already, open or walled:

<!-- notice-second -->
> Use a separate chat for each zone. A chat remembers what it read before a change of zone.
>
> Turning on {zone} gives this connection one more zone. Chats already open on this connection are refused at their next request, and the assistant is told: "Start a new chat." It can still carry on inside the same chat, which remembers what it read, so close those chats yourself. A chat must name the zone it works in.
>
> Each chat works in one zone at a time. This helps against honest mistakes. It is not a barrier. You can ask the assistant to switch zones. It can also switch without being asked.
>
> What it reads leaves this Mac. It goes through your address. A relay does not read it by design, but it controls the name of the address, so what protects it is the relay's conduct and the public certificate logs. A server of your own that forwards it can read it.
>
> Then it goes to the assistant's provider, where it becomes part of the chat. It stays in the chat history after you revoke access.
>
> Another connector in the same chat, such as mail, can carry it further. Two connectors switched on in one chat can also carry material between their zones, and Garrick cannot see it. The commit check does not see a chat.
<!-- /notice-second -->

For a connection that only reads:

<!-- notice-reader -->
> Turning on {zone} lets this connection read what this zone holds. This connection reads every zone you give it, so one chat can hold material from more than one walled zone. It never writes. What it reads leaves this Mac. It goes through your address. A relay does not read it by design, but it controls the name of the address, so what protects it is the relay's conduct and the public certificate logs. A server of your own that forwards it can read it. Then it goes to the assistant's provider, where it becomes part of the chat. It stays in the chat history after you revoke access. Another connector in the same chat, such as mail, can carry it further. Two connectors switched on in one chat can also carry material between their zones, and Garrick cannot see it. The commit check does not see a chat.
<!-- /notice-reader -->
