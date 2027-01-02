# Work given from the chat

You say "in Acme Review, tidy the notes on pricing". The assistant opens a Claude Code session on your Mac, sends it your words, and reads you the answer. The chat is the only place where you see what it does. [Codex](remote-codex.md) can do it too, when you name it.

## How do I turn it on?

In Settings, *Remote access*, tick *Give a Claude Code session work and read its answer here* on the connection's card, read the warning, and press *Turn on*. It is off until then, and not for a connection that only reads. The folder must be one that Claude Code trusts, and [the read guard](../read-guard.md) must be on the Mac: with none, no session starts.

## How does it go?

- **A prompt goes in two steps.** The first reads your words back and sends nothing. The second sends them once, within ten minutes.
- **It gets your rules**, `System/context.md` too. That file names the parties of every zone, so **the session, and the company behind it, hold those names**, whichever zone it works in.
- **It has your skills and your connectors**, and can read, write, run commands and search the web. It cannot start another agent or a job. It cannot use Garrick's own tools to say yes to itself.
- **The read guard refuses for it**, whatever you have set for yourself.
- **Limits**: one prompt at a time, two hours for each, a day with nothing asked, three sessions on this Mac.

## What waits for your yes?

Garrick decides each action by what the action is, not by what the session says about it. What your Claude Code settings allow does not count here.

| The action | What happens |
|---|---|
| Reading its own zone, a wiki page that the read guard lets it, your skills, `System/rules.md`, `context.md` and Garrick's tools and docs; a plain `ls`, `find` or `grep` there, [as below](#which-searches-run) | It runs |
| A web search of at most 400 plain characters | It runs with no question. **Its words leave this Mac**, so a session that a text misled could put words of its zone, or a name from the context file, into one |
| Writing or editing a note in its zone (`.md`, `.txt`, `.csv`, `.tsv`) | It waits. **A yes in the chat is enough**, because Garrick has a copy |
| Any other command; another kind of file; reading `System/names.md`, the workspace's `Inbox/` or an open zone; each use of a connector; a long web search | It waits for a yes **in Telegram or at the Mac**. A yes in the chat does not count |
| Writing an instruction file, a rule, a setting of Claude Code, or something that starts by itself | The same, and the question says first that this is what it changes |
| A file of another walled zone; `System/.sessions/`, `System/generated/`; keys and passwords; Garrick's own folders and hooks; the file that says which Telegram chat is yours; a tool that is not on Garrick's list | Refused, whoever says yes |

A no in the chat is always enough. An action waits 15 minutes and then does not run. A yes counts once, for that exact action.

### Which searches run?

One plain command that names its folder, quoted as you like: `grep -rnE "\bharbour\b" . --include=*.md` runs. A pipe, a redirect, a variable, a second command, and a `find` that runs, writes or deletes wait for your yes. [Codex](remote-codex.md) has rules of its own.

**Garrick makes the list of files for a `grep -r` itself.** It leaves out `.git`, links, a file with a second name, names that hold keys or passwords (such as `token.json`, or a folder `secrets`), and each file that the read guard refuses. The answer does not say what was left out. A folder with more than 20,000 files and folders is not searched: the session is told to name a smaller one. A `grep` that names files runs only when the read guard lets each of them be read.

**Garrick cannot check who said yes in a chat.** So a yes there releases only what Garrick can put back.

## Where do I say yes?

| Where | How | It needs |
|---|---|---|
| Telegram | You get the whole action. Reply *yes* to that message. A *yes* by itself releases nothing: the bot answers which message to reply to. **The message leaves this Mac**, and Telegram's servers see it | [Telegram](../extras/telegram.md) paired, and *Tell my phone* on |
| The Mac | The [Ask box](../app/ask.md) shows the exact text, *Yes, this once* and *No* | Ask switched on, and an assistant on the Mac |

With neither, the start of a session says so. Some actions wait for the Mac only: a text over 3,000 characters, or one with a tab, two empty lines in a row, or a word in another alphabet.

At the Mac, a sentence says what Garrick can tell, such as that a command can delete files. **No warning is not a good sign**: read the action itself.

## Can I put a file back?

Yes. Before each prompt Garrick copies the zone, on the same disk and not in Time Machine. It keeps what changed for seven days, and the answer names those files. [Two commands](../commands.md#put-back-a-file-that-a-session-changed) list the copies and put a file back. What an action did elsewhere, such as a mail that was sent, cannot be put back. Garrick makes no commit after a prompt.

## What does this not hold?

- **A program that you let run runs as you.** It can read what you can read, the key that marks the service's records with it, and could then write a yes of its own.
- **Garrick shows the command, not what a script does.** A command that names a refused folder is stopped. A script that opens it by itself is not seen.
- **A command can leave a program behind** that goes on after you stop the turn or end the session.
- **Behind a link** out of the zone, what a command does is not in the copy. The answer says so.
