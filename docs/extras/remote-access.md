# Extra: remote access

<a id="extra-remote-access-preview"></a>

Remote access lets the assistant on your phone, or on another computer, work with your workspace. It can say where a piece of work stands, search, read, and save a note or a to-do. The workspace stays on your Mac, and nothing is served until you turn it on in Settings.

You can sign in from Claude, from ChatGPT, or from an app that returns the sign-in to this computer. A connection reaches no zone until you turn that zone on for it. [Phone access](phone-access.md) is another thing: your assistant's own remote feature, with the same reach as at your desk.

## What can I do from my phone?

| Say | What happens |
|---|---|
| "Where does Pricing stand?" | It reads you the resume point |
| "What do I owe Dana?" | It reads your open actions |
| "Add a to-do: call Dana on Friday" | One line in that zone's Todo list |
| "Write a note for Pricing: Dana can move to 450" | A dated note in the thread |
| "Correct that note" | [A change, or a draft for you to settle](../reference/remote-notes.md) |
| "Rename this thread to Terms" | A preview, then your yes: [what it can change](../reference/remote-actions.md) |
| "Read me the second slide of the deck" | [The files of a thread](../reference/remote-files.md) |
| "In Acme Review, tidy the notes on pricing" | [A session on the Mac does the work](../reference/remote-work.md), once you allow that |
| "What did you really change?" | Garrick's own record, not the chat's memory |

It cannot change a setting, add a party, delete anything or turn on a zone for itself. You do that at the Mac.

## How do I turn it on?

Settings, *Remote access*, *Turn on*; then a code that you type on the sign-in page. [Set it up and sign in](../reference/remote-setup.md) has the steps.

## What leaves the Mac?

What the assistant reads goes to its provider and stays in the chat, also after you revoke access. To keep a zone private, leave it off. Read [what leaves, and what Garrick cannot enforce](../reference/remote-privacy.md) before you turn on a walled zone.

<a id="pause-revoke-and-turn-off"></a>

## Revoke and turn off

| In Settings | What it does | How to go back |
|---|---|---|
| *Revoke*, on one connection | Asks first, with the connection's name and short id. Then it refuses its next call, on every device that uses that sign-in. Your other connections go on | Sign in again |
| *Turn off* | Stops the service and takes it out of the start-up items. Connections stay listed, and none can get in | *Turn on* |

Both block the very next call. Neither takes back what an assistant has already read.

*Turn off* also stops [work given from the chat](../reference/remote-work.md) within seconds, and what waited for your yes does not run. A command that already runs is cut off in the middle, so look at what it had done. A [session in the Claude app](../reference/remote-sessions.md) is not stopped by it: press *End its sessions* on the connection's card, which asks first.

## When the Mac cannot answer

If the Mac is off or asleep, you see the assistant's own error, not a sentence from Garrick. A laptop sleeps when its lid is shut. After a power cut, a Mac with FileVault serves nothing until someone logs in at it.

## What is not verified yet

- **Correcting a note from a phone.** The tests do it through the service's own tools. Nobody has done it on a real phone yet.
- **Giving a session work, with the real Claude Code.** The tests use a stand-in. On a real Mac, check at the first try that an action your own settings allow still waits for your yes, that the message on your phone shows the whole action, and that the next prompt goes on in the same conversation.

## Known limits

- **The caller's address.** Behind a relay all callers count as one, so the sign-in limits cannot tell them apart.
- **Changes at the assistant's side.** The tests use saved copies of the sign-in documents that ChatGPT and Claude publish. When one changes, a sign-in can fail until Garrick follows.
- **ChatGPT's site has to be reachable.** The service needs ChatGPT's published sign-in document and keeps the document for an hour. When this Mac cannot reach chatgpt.com, the connection stops after that hour, until the site can be reached. The same holds for a Claude connection that signs in with a published document.
- **Only read and write.** A sign-in that asks for any permission other than `read` and `write` is refused.
- **A slide's picture** may be drawn differently from PowerPoint.
- **Not in this release**: approvals from the phone, changing a reach from the phone, delete, adding a party, long jobs, a passkey.

## What it needs, costs and sends

<!-- facts: remote, written by tools/extras_page.py from extras/*/extra.json: change the manifest, then run it with --write -->

- **Needs** the Garrick app first.
- **Needs** an address: a relay or a server of your own brings the assistant's calls to this Mac.
- **Setup:** About twenty minutes, in Settings › Remote access.
- **Cost:** Nothing from Garrick. A relay or a server of your own may charge.
- **Secret:** The grants of connected assistants, kept in ~/Library/Application Support/Garrick/remote/, which only you can read.
- **Leaves this Mac:** to a connected assistant: what its notice says, in `extras/remote/notice.md` and `extras/remote/manifest.json`.
- **The check looks for:** the service would start: this computer may serve and the address is set; the service is loaded.

<!-- /facts: remote -->

## What you lose without it

Only the service. Everything else in Garrick works without it.

## Where is the rest?

<a id="what-it-does-now"></a>

<a id="a-to-do-or-a-note"></a>

<a id="what-did-you-really-change"></a>

<a id="when-the-assistant-asks-you-first"></a>

<a id="browsing-by-name"></a>

<a id="making-renaming-moving-and-undoing"></a>

<a id="wrapping-a-thread"></a>

[Reading and changing](../reference/remote-actions.md)

<a id="correcting-a-note"></a>

<a id="what-a-remote-write-carries"></a>

[Notes, drafts and marks](../reference/remote-notes.md)

<a id="the-files-of-a-thread-or-a-project"></a>

<a id="whole-files"></a>

[Files](../reference/remote-files.md)

<a id="reach"></a>

<a id="the-two-wikis-in-remote-access"></a>

<a id="names-of-connections"></a>

[What a connection may reach](../reference/remote-reach.md)

<a id="what-leaves-the-mac"></a>

<a id="what-garrick-cannot-enforce"></a>

<a id="the-notice-before-a-walled-zone"></a>

[What leaves the Mac](../reference/remote-privacy.md)

<a id="set-it-up"></a>

[Set it up and sign in](../reference/remote-setup.md)

<a id="start-a-claude-code-session"></a>

<a id="what-a-session-is-doing"></a>

[A session in the Claude app](../reference/remote-sessions.md)

<a id="give-a-session-work-from-the-chat"></a>

<a id="what-waits-for-your-yes"></a>

<a id="putting-a-file-back"></a>

<a id="what-this-does-not-hold"></a>

[Work given from the chat](../reference/remote-work.md)

<a id="a-codex-session"></a>

[Codex from the chat](../reference/remote-codex.md)

<a id="what-is-not-in-this-release"></a>

[Known limits](#known-limits)
