# Overview, in detail

The Garrick app answers two questions before you open anything: does something need you, and where does your work stand? It shows your work and opens it in the assistant you use. It needs no server, no account and no network.

![The Overview in the Mac app, light, on the demo workspace. First, Waiting on you now, headed "Two things need you.": 3 late actions in Work, each on a line with the date it was due, and Open the list; then 5 items waiting in the inboxes, with Process the Inbox, Open the Work inbox and Open the Meetings inbox. Below it, Your work: six pieces of work, most recently touched first, each with its next step, when it was touched, its state, Waiting or Late, who it waits on, if anyone, its todo chip, Resume, Open and a wrench that opens its menu.](../assets/status-overview.png)

## What do the tabs hold?

| Tab | Holds |
|---|---|
| Overview | What waits for you, your work, the threads, and [the graph](explore.md) |
| Todo | [Your actions](todo.md), zone by zone |
| Status | [The jobs, the repositories and the wikis](status.md) |
| Context | [The questions Garrick has for you](context.md) |
| Guide | These pages, in [a window of their own](../reference/app-window.md#the-guide) |

A tab with nothing to show is left out. A tab carries at most one number: late actions in the zone you look at, things on Status that need attention, open questions of the zone you chose. Red means that something failed or is late.

## Waiting on you now

The heading counts what needs you: *Two things need you.* With nothing to do, the card is one line, *Nothing needs you right now.* It shows the zone that you picked in Explore, and what belongs to no zone. What is *Broken* comes before what is *To do*.

| Row | What you press |
|---|---|
| An assistant that waits for an answer or an approval | *Go to it*, for a session in cmux. For another app the row names the app and the folder. The question's own text is never read |
| A failed job, with the reason | *See the log*. Garrick's own update has *Try again* |
| Late actions, the oldest first, eight at most | Tick one or give it a new date, there |
| Follow-ups: somebody owes you something, and the day to ask has come | See below |
| Files not committed for more than a day | *Commit them*: your assistant commits those files and no others, through the zone's wall check. *Undo* and *Show me* follow. Offered for a zone, up to 50 files, none older than 30 days |
| Items in the inboxes | *Process the Inbox* files them [in the background](../reference/app-window.md#process-the-inbox-in-the-background) |
| A question from a job or from Garrick | One button for each answer, and *Not now*, which asks again tomorrow |

### Follow-ups

Garrick looks for the reply in that zone's own Meetings pages and `Inbox/`, and asks your assistant once whether it is the reply.

| The row says | You press |
|---|---|
| *Dana sent it* | *Tick it*, *Still waiting* or *Show me* |
| *No reply from Dana since 11 Nov* | *Chase*, *Give it a week* or *Tick it* |

*Chase* writes the message. Nothing is sent without your yes: at the Ask setting *Act* the send waits in the confirmation, at *Read* you copy the draft. A follow-up never ticks, moves or rewords a line on its own. A line that names nobody in the People table, or a first name that two people share, shows as one nobody has looked at.

## Your work

One row for each live piece of work, the latest first: its next step, when it was touched, its state and who it waits on. Ten show; *Show all* brings the rest.

- **The state** is *Late*, *Act now*, *Waiting* or *Look soon*, with the reason under it. Work that is fine has none.
- ***Resume*** opens your assistant on it. ***Open*** shows its note or folder. **The wrench** has the other ways, and what you can change. See [Opening work](../reference/app-launchers.md).
- **The chip *todo 3*** lists its open actions, to tick or date. It is red when one is late.

The words come from the note's *Resume here* block and `Todo.md`, and stay on this Mac.

### The five first steps

In the Mac app, a new workspace opens its Overview on a card, *Start here*, with these five steps. [Your first day](../first-session.md) goes through them with an invented supplier. Say these to your assistant. Each step ticks itself when your workspace holds its result, so you never tick one, and the [worked example](../other-ways.md#the-example) counts for none of them.

1. **Say what you need to prepare.** Say “help me prepare my next supplier call with Northwind Paper, for Acme”. It is done when a project exists.
2. **Give Garrick one conversation.** Say “file these as notes of my call” with your own notes; Copy takes this sentence with sample notes after it. It is done when Meetings holds a page.
3. **Get a brief from Garrick.** Say “prepare a brief for the supplier call and save it”. It is done when a brief rests on a filed page.
4. **Save where you stand.** Say “wrap it”. It is done when a piece of work has a resume point of its own.
5. **Come back to it.** Press *Resume* on the row of the work you saved. It is done when you have pressed *Resume* once.

The card goes when all five are done, or when you close it. *Show it again*, in Settings under *About*, brings a closed card back. It asks you nothing, sends nothing and starts no assistant. A workspace that already has a piece of work with a resume point never shows it.

The line *Set up Garrick* stands above the five until you have said it. *Open in Claude* or *Open in Codex* opens a session with the words typed in; you press Enter.

## What it needs, costs and sends

<!-- facts: status, written by tools/extras_page.py from extras/*/extra.json: change the manifest, then run it with --write -->

- **Needs** python3: runs the helper the app reads and the actions it takes.
- **Needs** Apple's command line tools: make-app.sh builds the app with Swift.
- **Setup:** About two minutes: an install in Terminal builds the app; where it made none, setup or your assistant builds it.
- **Cost:** Nothing. A question in the Ask box runs your assistant, which counts against its plan.
- **Leaves this Mac:** to the company behind your assistant: a question asked in the Ask box, and what the assistant reads to answer it.
- **The check looks for:** the app is built in ~/Applications.

<!-- /facts: status -->

## What you lose without it

Nothing. Each number comes from a file you can open or a question you can ask, such as "what's open". The app puts them in one place.

## Where is the rest?

<a id="what-it-shows"></a>

<a id="the-overview"></a>

The tables above, and [Cards](../reference/app-cards.md).

<a id="the-todo-tab"></a>

<a id="the-guide"></a>

<a id="what-it-shows-and-what-it-leaves-out"></a>

<a id="a-mac-app"></a>

<a id="process-the-inbox-in-the-background"></a>

<a id="one-owner-for-what-the-surfaces-share"></a>

[The app and its window](../reference/app-window.md)

<a id="thread-cards"></a>

<a id="dialogs-that-change-a-project-or-a-thread"></a>

[Cards](../reference/app-cards.md)

<a id="what-each-launcher-does-and-what-it-tells-you"></a>

<a id="a-new-session-in-claude-or-codex"></a>

[Opening work](../reference/app-launchers.md)

<a id="when-something-fails"></a>

[When something fails](../when-something-fails.md)

<a id="what-the-actions-keep"></a>

<a id="what-the-buttons-do"></a>

[Buttons, receipts and Undo](../reference/app-buttons.md)
