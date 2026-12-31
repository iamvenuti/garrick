# The read guard

## What it is

Walls already stop your assistant from writing one zone's material into another. The read guard does the same for reading. In a session for one project, it stops the assistant from opening notes, meetings and mail that sit behind another wall. It also checks what a mail or calendar service hands back, and takes out the messages that belong behind another wall.

It is optional, and it starts by only watching. You turn it on in Garrick.app: open Settings, then Walls, then *Read guard*, and choose **Watch** or **On**. Choosing either adds the read guard to your assistant's settings on this computer, and **Off** takes it out again. Register the zone guard first, because Settings finds the read guard beside it, and only in a Garrick download of this same version: if the hook files there are from another version, Settings changes nothing and says to replace that download, then choose again. [The hooks page](../extras/hooks/README.md) says how, and also has the whole registration by hand for a computer without the app. With the zone guard registered, nothing else here needs a terminal.

| Choice | What happens |
|---|---|
| **Off** | Nothing runs. This is how Garrick ships. |
| **Watch** | Every read goes through. The guard keeps a list of what it would have stopped. |
| **On** | A read across a wall is stopped, or you are asked, as *Across a wall* says. |

*Across a wall* shows under **On** only. It is **Refuse** ("Every read across a wall is stopped.") or **Ask me** ("You decide each time, for one session.").

### Connected services

Under **Watch** and **On**, a closed fold named *Connected services* lists each service your assistant is connected to, by its plain name: Gmail, Calendar, Weather. It holds each service Garrick already checks or leaves alone, and each one the read guard has seen your assistant use. When some are not decided yet, the fold's name says how many, as in "Connected services (1 not decided)", so you see there is something to do without opening it. Under **Off** the fold is not on the page.

Each service has two choices:

| Choice | Pick it when |
|---|---|
| **Check it** | It returns mail, events or messages. Garrick takes out what sits behind another wall before your assistant sees it. |
| **Leave it** | It returns nothing about people. Garrick does not check it and does not warn about it. |

A service with neither choice says *Not decided*. Its results are not checked. *Add a service* takes a service you have not used yet: type its name, such as Outlook, and press *Add*, and it shows as **Check it**. A name is letters and numbers, with spaces, dashes or underscores, at least three of them. A name that would take in every service, or also a service you have used under another name, is refused, and so is a name already on the list as **Leave it**: choose for it on its own line. At least one service stays on **Check it**.

The page writes what each choice means into the settings for you, held to the service's whole name, so Leave it on "mail" or "Chat" never takes in Gmail or Google Chat, even before your assistant has used them: Check it adds the service to the list of tools the guard checks, Leave it to the list it leaves alone, and the settings file keeps the format it had. A list an older Garrick wrote, or one written by hand, still shows: each entry is a line named from it.

The weekly check names each service your sessions used that is not decided, where you decide it: "Settings › Walls › Connected services: Weather is not decided". It warns about these services and no others.

## One read

![One read. A session opened in a project has that project's zone as its scope. The assistant asks to read a note. The read guard asks the wall rules which zone owns the note. If the note is in the same zone, or in an open zone, the read goes through. If it is in another walled zone, what happens depends on the choice. Under Watch, the read goes through and is noted in the log. Under On with Refuse, the read is stopped and the assistant is told the wall sentence. Under On with Ask me, you get a yes or no question, and a yes lets that one read through for that session.](assets/one-read.png)

A session opened in a project has that project's zone as its scope. A session opened at the workspace root, or in `System/`, keeps full read.

When the assistant asks to read a note, Garrick finds the zone that owns it. The same zone, or an open zone: the read goes through. Another walled zone: it depends on your choice.

- Under **Watch**, the read goes through and is written to the log.
- Under **On** with **Refuse**, the read is stopped. The assistant is told the wall sentence, which names nothing: no party, no page, no count.
- Under **On** with **Ask me**, you get a yes-or-no prompt. A yes lets that one read through, for that session. Claude Code asks in its own permission prompt. Codex cannot ask: it refuses once, and lets the same read through when the assistant tries it again.

A search over a whole wiki, or over a folder that holds several zones, is stopped when the guard is On, with a pointer to the Recall search, which keeps to what the project may read.

## A mail search

![A mail search. The assistant, in a session for one project, searches a mail service. The service returns a list of messages, and the read guard checks the list before the assistant sees it. For each message it matches the addresses against the list of parties and gets the zone of each. It takes out the messages that belong behind another wall. The assistant sees the rest of the list, and the wall sentence once, with no count, if anything was taken out.](assets/a-mail-search.png)

A mail or calendar search can return messages from every part of your life in one list. Before your assistant sees the list, Garrick matches each message's addresses against your list of parties, as the `intake` skill matches a mail, and takes out what belongs behind another wall. The assistant sees the rest, and the wall sentence once if anything was taken out, with no count. Your own addresses and personal webmail decide nothing. A message that no party claims has no zone, so the guard treats it as behind a wall.

This works in Claude Code. Codex cannot have a tool's result replaced, so *Connected services* does not apply to it: Settings shows one line that says so in its place, and only the instructions keep its mail results apart. Choose **Check it** for a new mail or calendar service when you connect it, or add it under *Add a service*.

If Garrick cannot read the list of parties, or the part of Garrick that matches addresses is missing, the filter cannot tell which message belongs where. Settings says so on the *Read guard* row. While the guard is **On**, every result from a listed tool is taken out and the wall sentence stands alone. Under **Watch**, nothing is taken out and the log notes that it could not decide.

## The first week

Start with **Watch** and use Garrick as you always do. Under the choice, Settings says what the log holds for the last seven days: "In the last 7 days it would have stopped 3 files across 2 sessions in Work": files and sessions, not reads (a file read three times in one session counts once). If sessions of more than one zone are in the log, it says it once for each zone, never as one sum. *Show* opens the list.

The list shows, for each file, when it was read, the project of the session, the file's path from the workspace and the zone it belongs to, and how many times; reads of one file in one session are one line, and count once. The page can be read from any session, so it names a file only when the file is in an open zone, in System, or in the Knowledge wiki; for a file of a walled zone it says "a file behind another zone's wall", naming neither the file nor the project. A mail or calendar result shows the service's name and the zone of what was held back, never the message. A file outside the workspace shows only that it is outside, and a line from an older Garrick says "not recorded". It never shows what a file or a message says. So read it against your own week. A read at a time you were asking the assistant to work across zones is a read you needed.

- **The list holds nothing you needed.** Choose **On**. Those reads are stopped from then on.
- **The list holds reads you needed, because you asked for work across zones.** Choose **On** with **Ask me**. It asks you each time, so you can allow one read for one session.
- **The list is empty.** Either nothing crossed a wall, or the guard was not running: check that the choice shows Watch, and that you opened a new session after choosing it. In Codex, a hook does not run until you trust it: run `/hooks` and trust the read guard, and do it again after each change you make in Settings.

## What it does not cover

The read guard narrows a gap. It does not close it, so do not rely on it for more than it does.

- **Shell commands it cannot follow.** It reads the plain path words in a command. A command with a variable, a substitution or an unbalanced quote is allowed and noted as unread. A command that changes folder first is read as best it can be.
- **Codex.** It is checked on its shell commands only, not on mail and calendar results, and it cannot ask you: it refuses once. It also skips a hook until you trust it in `/hooks`, and again after any change to it.
- **Services that are not checked.** Only the services on **Check it** are filtered. A service that is *Not decided* is not.
- **What a name says.** A client's name typed into a note of another zone is not caught. The guard decides by where a file is, not by what it says.
- **A broken guard.** An error while it checks a read lets that read through, and the log says so. An error while it filters a mail result removes the result when the guard is On, even when Garrick's own tools cannot be loaded: it then reads the setting from the settings file itself. A settings file that is there and does not read counts as On for the mail and calendar check, and Settings shows On with a line that says the file does not read. Two limits remain. When the computer is so busy that Python takes more than about one second to start the guard, the guard can give up after the assistant's own time limit has run out: the assistant stops it, and the result goes through. And when no workspace is found from the folder the session was opened in, the guard cannot tell what to protect, so the result goes through.
- **Scheduled jobs.** They are logged and never refused, since nobody is there to ask.
- **A slow guard.** Under **On**, a read the guard has not decided within four seconds goes through, and the log says it timed out. [When the guard is slow](#when-the-guard-is-slow) says more.

[What is enforced](reference/read-guard-rules.md) has the technical detail.

## When the guard is slow

The guard has a time limit of its own, shorter than the five seconds your assistant gives it. When it runs out of time, it stops checking, and the log notes that call as timed out, with no decision.

| Choice | Time limit | What happens at the limit |
|---|---|---|
| **Watch** | 1 second | The read, the mail result or the start of the session goes on, as it would with no guard. The list misses that call. |
| **On** | 4 seconds | A read goes on, as it does when your assistant stops a slow hook. A mail or calendar result is taken out, and your assistant gets the wall sentence in its place. |

The time counts from the moment Python starts the guard, not from the moment your assistant calls it. Under **On** that leaves about one second for Python to start: if the computer is so busy that it takes longer, your assistant's own five seconds run out first, and a mail or calendar result then goes through unfiltered.

Under **Watch** and **On**, Settings shows how many calls the guard gave up on in the last seven days, and only when there were some. A few on a busy morning are normal. Many on most days mean the computer is too busy for the guard to keep up, and those calls were not checked.
