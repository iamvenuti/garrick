# The read guard

## What it is

Walls already stop your assistant from writing one zone's material into another. The read guard does the same for reading. In a session for one project, it stops the assistant from opening notes, meetings and mail of another walled zone, and takes such messages out of what a mail or calendar service hands back.

It is optional and off until you turn it on: in Garrick.app, open Settings, then Walls, and tick *Keep zones apart when reading*. That adds the guard to your assistant's settings on this computer. Take the tick away, and it is taken out again.

**First, once:** register the zone guard, because Settings finds the read guard beside it, in the Garrick download you keep. That download must be of the version your workspace runs. [The hooks page](../extras/hooks/README.md) has the steps, and the registration by hand for a computer without the app.

| In Settings, Walls | What happens |
|---|---|
| **Off**: "When this is on, your assistant can't open notes or mail from another walled zone." | Nothing runs. This is how Garrick ships |
| **On**: "Your assistant can't open notes or mail from another walled zone." | A read across a wall is stopped, with [the limits below](#what-it-does-not-cover) |
| **On**, with *Ask me first, so I can allow one* | Your assistant asks you before each read across a wall. A yes counts for one session |
| On trial: "Trying it out: nothing is stopped yet. When this is on, your assistant can't open notes or mail from another walled zone." | Only in a workspace that chose *Watch* before 0.116.0. Every read goes through. Press **Turn on** or **Turn off**; there is no way back to a trial from the page. The page says [what the trial found](#what-does-a-trial-show) |

A laptop copy says "This is set on the home server."

### What does a trial show?

Under the sentence, one line for each zone whose sessions met another zone's wall: "In the last 7 days it would have stopped 1 file and asked you about 1 more, across 2 sessions in Work." What it would ask about first is counted apart, and a part with nothing in it is left out. When it met none: "In the last 7 days it would have stopped nothing."

*Show* opens the list, newest first, 50 for each zone at most. A line gives the time, the tool, the zone of the session, and whether the read would be stopped or you would be asked first. It never names a file, a person or a party. A search over several places counts as one file.

If Garrick cannot read its own log of the trial, the page says so in red: "Garrick cannot read what the trial found."

<a id="connected-services"></a>

### Which services does it check?

Mail, calendars and chats that Garrick knows by name, such as Gmail, Outlook and Slack, are checked from the moment you turn the guard on. It leaves alone its own tools and those that hold nobody's messages, such as a browser. For any other service that your assistant has used, it asks, one at a time: "Does Birch Recorder hold your mail, calendar or messages?"

- **Yes** checks it by email address. If the service shows none, your assistant gets nothing from it in a project.
- **No** leaves it alone.
- **Until you answer, it is not checked.** The page says so, and so does the weekly check.

To change an answer, open *Which services are checked*, and press *Check it* or *Do not check it*.

## One read

![One read. A session opened in a project has that project's zone as its scope. The assistant asks to read a note. The read guard asks the wall rules which zone owns the note. If the note is in the same zone, or in an open zone, the read goes through. If it is in another walled zone, what happens depends on your choice. On trial, the read goes through and is noted in the log. On, the read is stopped and the assistant is told the wall sentence. On, with Ask me first, you get a yes or no question, and a yes lets that one read through for that session.](assets/one-read.png)

A session opened in a project has that project's zone as its scope. A session opened at the workspace's top folder, or in `System/`, keeps full read.

The same zone, or an open one: the read goes through. Another walled zone: the read is stopped, and the assistant is told the wall sentence, which names nothing: no party, no page, no count. With *Ask me first*, Claude Code asks you in its own prompt. Codex cannot ask: it refuses once, and lets the same read through when the assistant tries it again.

A search over a whole wiki, or over a folder that holds several zones, is stopped too, with a pointer to the Recall search, which keeps to what the project may read. Recall searches from the project's own folder: after a `cd` out of it, it finds nothing.

**Ordinary work goes ahead** in a project's session. Your assistant can go to any folder, list the workspace's top folder, `Zones` or `Wikis`, run a Recall search, and save the workspace's own history with git.

Some things that look ordinary stay stopped, because a file name can say who you met:

- A list of the files in Meetings or its inbox.
- Git commands that print file names in the wikis, such as `git status`, `git commit` and `git pull`. File a meeting or a report from a session opened at the workspace's top folder.
- Any git command in another walled zone.

## A mail search

![A mail search. The assistant, in a session for one project, searches a mail service. The service returns a list of messages, and the read guard checks the list before the assistant sees it. For each message it matches the addresses against the list of parties and gets the zone of each. It takes out the messages that belong behind another wall. The assistant sees the rest of the list, and the wall sentence once, with no count, if anything was taken out.](assets/a-mail-search.png)

A mail or calendar search can return messages from every part of your life in one list. Before your assistant sees the list, Garrick matches each message's addresses against your list of parties, as the `intake` skill matches a mail, and takes out what belongs behind another wall. The assistant sees the rest, and the wall sentence once if anything was taken out, with no count. Your own addresses and personal webmail decide nothing. A message that no party claims has no zone, so the guard treats it as behind a wall.

This works in Claude Code only. Codex cannot have a tool's result replaced, so only the instructions keep its mail results apart, and Settings says so.

If Garrick cannot read the list of parties, or the part of Garrick that matches addresses is missing, Settings says so in red, and every result of a checked service is held back until it is repaired. On trial, every result is let through.

## The first week

Settings says what the guard did: "Stopped in the last 7 days: 2 files and 1 mail or calendar result." *What was stopped* lists each one with its time and the zone of the session: "10 Dec 09:05, held back from Gmail, in a session in Work". It never names the file, its zone or a sender. A search over several zones is not counted.

| You see | Do |
|---|---|
| Nothing you missed | Nothing |
| You needed some, because you asked for work across zones | Tick *Ask me first, so I can allow one*, or open that session at the workspace's top folder |
| "Nothing was stopped in the last 7 days." | Either nothing crossed a wall, or the guard was not running. Open a new session after you turn it on. In Codex, trust the hook in `/hooks`, again after each change in Settings |

### When Settings shows a fault

| It says | Do |
|---|---|
| "You turned this on, but your assistant's settings no longer hold it. Nothing is stopped now." | *Turn it on again* |
| "This check comes from another version of Garrick, so Garrick cannot tell whether it works." | *Update the hooks* |
| "Garrick cannot read your settings file." | Ask your assistant to look at `System/garrick-settings.json`. Until then, notes and files from another walled zone are not stopped, and mail and calendar results are checked as if the guard were on |

## What it does not cover

The read guard narrows a gap. It does not close it, so do not rely on it for more than it does.

- **A program that opens a file by itself.** The guard reads the call before it runs, so it does not see inside a script that your assistant starts.
- **Shell commands it cannot follow.** It reads the plain path words in a command. A command with a variable, a substitution or an unbalanced quote is allowed and noted as unread, unless another word in it is stopped. So is a command inside another one, such as `bash -c "..."`, a file named without its folder through a link, and a search of the folder above the workspace.
- **An added working folder.** A session that has the workspace's top folder, another zone or a wiki as an added working folder can stay there after a `cd`. In that folder only the ordinary work above goes ahead, and a harmless command such as `date` is stopped too. The same holds for a session opened in `Zones/` or `Wikis/` that moves into a zone or Meetings. Open a session in a project to work there.
- **Whether something is there.** Going to a folder says whether it exists, also behind a wall. It shows nothing that is in it.
- **Codex.** It is checked on its shell commands only, not on mail and calendar results, and it cannot ask you. It also skips a hook until you trust it in `/hooks`, and again after any change to it.
- **Services that are not checked**: those you said *No* to, and those that wait for your answer.
- **What a name says.** A client's name typed into a note of another zone is not caught. The guard decides by where a file is, not by what it says.
- **A broken guard.** An error while it checks a read lets that read through, and the log says so. An error while it filters a mail result removes the result when the guard is on. When no workspace is found from the folder the session was opened in, the guard cannot tell what to protect, so everything goes through.
- **Scheduled jobs.** They are logged and never refused, since nobody is there to ask.
- **A slow guard.** See below.

[The read guard's rules](reference/read-guard-rules.md) has the technical detail, and [what is enforced](enforced.md) sets it beside the other protections.

## When the guard is slow

The guard has a time limit of its own, shorter than the five seconds your assistant gives it. When it runs out of time, it stops checking, and the log notes that call as timed out, with no decision.

| Choice | Time limit | What happens at the limit |
|---|---|---|
| On trial | 1 second | The read, the mail result or the start of the session goes on, as it would with no guard. The log misses that call. |
| **On** | 4 seconds | A read goes on, as it does when your assistant stops a slow hook. A mail or calendar result is taken out, and your assistant gets the wall sentence in its place. |

The time counts from the moment Python starts the guard, not from the moment your assistant calls it. Under **On** that leaves about one second for Python to start: if the computer is so busy that it takes longer, your assistant's own five seconds run out first, and a mail or calendar result then goes through unfiltered.

Settings says so when it happened: "In the last 7 days Garrick gave up on 3 checks because it was slow." A few on a busy morning are normal. Many on most days mean the computer is too busy for the guard to keep up, and those calls were not checked.
