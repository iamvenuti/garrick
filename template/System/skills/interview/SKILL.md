---
name: interview
description: >
  Interview the user in three questions, about five minutes: what they do
  and for whom, whose information must stay out of their other work, and
  what they owe someone next. Keep a record as it goes, then propose the
  walled zones and who belongs in each, the projects, first threads and
  open actions, and set them up only on a yes. The opening move in a new
  workspace, and useful again when a new side of work starts. Use when the
  user says "interview me", "get to know me", "ask me about my work",
  "help me set up my workspace", or "where do I start".
---

# Interview

Three questions, one question at a time, then a proposal of a few lines.
Allow five minutes. With clear answers it takes at most five turns, the final
yes included. This skill asks, proposes, and keeps a record of the answers as it
goes. Nothing else is written until the user says yes.

The second question matters most: whose information must stay out of the
user's other work. Two clients in one zone share their material, and a walled
zone does nothing about that. So the proposal always says who belongs in which
zone.

Everything here works spoken or typed. Ask for the ear when the user is
listening, as *Listening mode* in the `threads` skill describes: one short
question per turn, nothing read out as a list.

## Where things are

All paths are relative to the workspace root.

| What | Path |
|---|---|
| The interview record | `System/interviews/YYMMDD - <Topic>.md` |
| Me, Zones, Parties | `System/context.md` |
| People, Aliases | `System/names.md`, or `System/context.md` until the update has moved them |
| The zones | the folders under `Zones/` |
| New zones, projects and threads | the `threads` skill's *New zone* and *New* procedures |
| Open actions | `Zones/<Zone>/Todo.md` |

## Before the first question

1. **Read what the workspace already knows**: `System/context.md` and the
   folders under `Zones/`. Ask for none of it again, and ask no question about
   whether it still holds: it goes in the proposal, where the user can correct
   it.
2. **Settle the topic.** If the user named one ("interview me about the Birch
   work"), that is the topic, and the three questions are about it alone: "What
   is the Birch work, and who is it for?" Otherwise it is "Getting started".
3. **Start the record**: `System/interviews/YYMMDD - <Topic>.md`, today's date,
   with this header, and save it before asking anything:
   ```markdown
   # Interview: <Topic>

   Started <date>. Questions and answers in the user's words, in order. The
   proposal and what was set up follow at the end.
   ```
   The record lives in `System/` because it describes the user, as
   `System/context.md` does, not one zone.

## The questions

Ask them in this order, one per turn, in these words, and wait for the answer.
Pass over a question that an earlier answer has already answered.

1. "What do you do, and for whom?"
2. "Whose information must stay out of your other work? Think of clients, an
   employer, a business of your own."
3. "What do you owe someone next, and by when?"

**Who has to be kept apart.** Two things, and neither is the other:

- **A role** is a job, a board seat, an unpaid post, a business of the user's
  own: anything with confidences of its own, paid or not. A second role gets a
  walled zone of its own, and no question is asked about it. "I work for Acme
  and sit on Birch's unpaid board" is two roles and two zones.
- **An outside party** is a client or a partner that the user works for or with
  inside one role, such as an adviser's clients. Two of them share a zone only
  on a clear yes to the question below.

The suppliers, customers and colleagues that somebody meets only through a job
are neither. They belong in the job's zone, together, with no question, unless
the user says that one must be kept apart. When you cannot tell which it is,
take it as an outside party.

**One more, by name, only where two outside parties would share a zone.** Ask
it as soon as two or more have been named, in the first answer, in a later one
or in the follow-up, unless the user already said that they stay apart: "You
named Acme and Birch. If Acme tells you something, may I use it when I help you
with Birch, and the other way round?" For three or more: "You named Acme, Birch
and Cedar. Shall I keep each one's material to that one, or may I mix them?",
where only "mix" joins them. A *no*, or an answer that leaves it open, gives
each of them a walled zone of its own, also when the answer to question 2 was
"nothing". So does a yes about the user's own experience ("I use what I
learn"): that is no yes to sharing what one of them said. Only a clear *yes*
puts them in one zone.

**One follow-up at most in the whole interview**, and only where an answer is
too vague to propose anything, with something specific to answer:

- "Clients, mostly." gets "Name the two you spent most time on last month."
- "I owe Sam a quote", from someone with a job and a studio, gets "Is Sam's
  quote for the job or for the studio?"

The question by name above does not count as the follow-up. What is still
vague after it goes under *Still unknown*, and nothing is made for it. Do not
ask about weekly work, where files live, what slips, or whether there is
anything else: that comes up when the work needs it. What the user says of
their own accord is written down and used.

## Keep the record as you go

After every answer, re-read the record and append:

```markdown
## <n>. <the question, as you asked it>

<the answer, in the user's words, with dictation noise cleaned up and nothing else changed>
```

A follow-up goes under the same heading. Save after every answer, so stopping
at any point loses nothing.

**Who and what kind, never what a party said in confidence.** The record
sits in `System/`, where any project can read it, whichever parties it names.
If an answer carries a party's numbers, plans or words, write who and what
kind only ("Birch shared its launch figures with me"), and tell the user you
did. No check reads the record, so this rule is all that guards it. And the
wall check does not count the record as wording every side shares: it still
refuses a project note that repeats a walled meeting, whatever the record
says. Never write a password, an account number or any other secret.

## The proposal

After question 3, or on "stop", "that's enough" or "propose it", write the
proposal at the end of the record under `## Proposal`, then show it. A few
lines, in this order, and no part that has nothing in it:

1. **Zones, and who belongs in each**, one line a zone: its name, new or
   already here, walled or open, and the parties in it. "Acme: new, walled.
   Holds Acme and nobody else." Two parties in one zone, or an open zone, say
   what follows: "Work: holds Acme and Birch, so what one tells you can turn up
   in work for the other." "Garden: open, so I can use anything in it for any
   of your work."
   - Every new zone is walled, unless the user named it in this interview and
     said that it is open. A remark such as "none of it is secret", and
     "Nothing" to question 2, open no zone. After such a remark add one line:
     "All of them are walled. Name one if I may use its material anywhere."
   - A second role always gets a walled zone of its own, paid or not, whatever
     the answer to question 2: a business beside a job, a board seat beside a
     post, bookkeeping beside either.
   - Two outside parties share a zone only on the clear *yes* above. One first
     named after that question gets a zone of its own, and the line says so.
   - Two projects of one employer that must stay apart go in separate walled
     zones, and the employer is a party of each. Say so on both lines.
   - **A zone's name has to say how it is said**, since no note carries a
     spoken form for it: letters, no digit but a year, no full stop. For 3M
     propose "Three M", and for H.J. Heinz "Heinz". The party keeps its own
     name. No two zones may sound alike.
   - **A zone already here stays as it is**: its flag, its name and what is in
     it. Opening one releases what it holds, so it is no part of this yes. It
     needs a yes of its own.
   - **Parties the user wants apart that already share a zone**: move nothing,
     and say it in that zone's own line: "Work: already here. Holds Acme and
     Birch, which you said must stay apart. They share it until you move one."
     **Nothing new for either goes into that zone.** Offer new work a walled
     zone of its own, as a line the user can take or leave: "New work for Acme
     would go in a new walled zone, Acme. Shall I make it?" is asked by itself,
     after the yes to the rest. Without that yes the action stays in the
     record. The same holds for an open zone that has one of them in it.
2. **Projects**, each with its zone and its party. Add a first thread only
   where an answer gives it a next action, and say that action. A project may
   have no thread. No two siblings may sound alike.
3. **Actions** for each zone's `Todo.md`, from question 3, with the date.
4. **How a hard name is said**, for a name that does not say it, such as Q4
   Planning or ISO 27001: "Q4 Planning is heard as fourth quarter planning."
   Propose the form. Do not ask for it.
5. **A rule of the user's own**, only if one was said, such as "never send
   anything before I've read it twice".
6. **What I'll write about you**, in one line, only what is new: the sentence
   for *Me*, each person with their party, and each name that is heard another
   way. "I'll note that you advise on purchasing, and that Dana Whitlock is at
   Acme."
7. **Still unknown**: every gap, each in a few words. This is the part the user
   most needs to read.

End with one question: "Shall I set it up?" The yes covers what the lines say,
the walls, the spoken names and the people included, and nothing that no line
says.

Before you show it, read the zone lines once more: no new work goes in a zone
that holds two roles, or two outside parties without the user's clear yes, and
no new zone may be open that the user did not name as open.

Spoken: "I'll keep Acme, Birch and Cedar in three separate places, so nothing
from one turns up in work for another. The Acme comparison is due Friday. I'll
note that Dana is at Acme. I don't know yet what you do for Cedar. Shall I set
it up?"

Written: the proposal as it stands in the record, and the record's path.

## On a yes

The user may accept all of it, part of it, or change it first. Apply only what
was accepted, in this order. **Ask nothing again**: the procedures of the
`threads` skill named here have questions of their own, about what a zone
holds, one job or separate jobs, and how a name is said. Give them the answers
from the proposal. Where it does not say, a project is one job. A procedure
that refuses a name is the one reason to come back to the user.

Every commit stages its files by name, never `git add -A`: the record waits
unfinished in the root's repository until step 7, and another session may have
changes of its own in any repository.

1. **Zones**, if the proposal adds any, one at a time through the `threads`
   skill's *New zone* procedure, before anything names them:
   `python3 System/tools/scaffold.py zone --name "<Zone>" --holds "<what it holds>" --walled`.
   Use `--open` only for a new zone that the user said is open. Never run it
   for a zone that is already here.
2. **Me, Parties, People, Aliases.** Re-read `System/context.md` and
   `System/names.md` (if there is one) right before editing them. Write what
   the user does, in a sentence, in *Me* where it does not say so yet. Add
   each party with its zone, through `python3 System/tools/scaffold.py party`,
   and People and Aliases in the second file (in `System/context.md` until
   the update has moved them), only those the proposal named. One employer in
   two zones, and a party that gets a zone of its own beside the one it shares,
   is two rows: the second with `--also`, and each project takes the tag of its
   own zone's row. Commit them alone in the workspace root's
   repository:
   ```sh
   git add -- System/context.md System/names.md
   git commit -m "Interview: four parties"
   ```
3. **Projects and threads**, one at a time, as the `threads` skill's *New*
   procedure says, with `--party` and the tag the party command printed, and
   `--spoken` or `--thread-spoken` from the proposal. When it refuses a name, relay the reason and offer a fix.
   Then **fill in what it made**, as *The notes it leaves* below says, and
   commit those notes by name in the zone: "Interview: Supplier Review".
4. **Open actions.** Re-read each zone's `Todo.md` and append under `## Inbox`
   as `- [ ] [[<Thread>]]: <action> 📅 <YYYY-MM-DD>`, in the format the
   list's header gives: the thread just set up for it, or `<Party>: ` with
   the party or person when no thread fits, and a date only when one was
   given.
   **The example line goes with the first real action.** A list nobody has
   written to yet may hold one, in `<angle brackets>`, to show the shape; delete
   it in the same edit that writes the first real line. It is a task like any
   other, so anything that counts open actions counts it. In a workspace just
   set up, this step is usually the edit that takes it out.
   Commit each zone's list in its own repository:
   ```sh
   git -C "Zones/<Zone>" add -- Todo.md
   git -C "Zones/<Zone>" commit -m "Interview: open actions"
   ```
5. **Rules**, if the proposal has any: re-read `System/rules.local.md`, add
   each under its heading, and commit it alone in the workspace root's
   repository, as the `setup` skill's *Add a rule* says. Never into
   `System/rules.md`, which is Garrick's.
6. **Run the check**: `python3 System/tools/check.py`. Explain any problem in
   plain words. No note made here may be reported as "still the template's".
7. **Close the record**: add `## Set up` with what was created and the commit
   hashes, then commit it on its own in the workspace root's repository:
   ```sh
   git add -- "System/interviews/YYMMDD - <Topic>.md"
   git commit -m "Interview: <Topic>, set up"
   ```

Never push. That leaves the machine and needs its own yes.

Spoken: "Set up: three zones, three projects and one action. Say 'what's open'
to see them, or 'open' and a project's name to start."

### The notes it leaves

Fill each new note from the answers, and leave no `<...>` prompt in it. A line
with nothing to say is taken out. In the Resume here block, of the thread or of
a project that has no thread, every row stays, and **a row the user said
nothing about stays empty**. Any words in it count as an answer: "fill in
my resume points" passes over the row, so nobody is ever asked. And "not given"
or "unknown" under *Waiting on* reads as the name of somebody the work waits
on. "Nobody" and "none" are answers, and only the user gives them.

```markdown
### Resume here

**Where it stands, <today, as 8 January 2027>.** <what the user said of it; nothing when they said nothing>

| | |
|---|---|
| Live artifact | |
| Rebuild with | |
| Next action | <the action, and whose it is; `To-do: <its words>` for one that is a line of the list, which `todo.py next` writes> |
| Keep in mind | |
| Waiting on | |
| Deadline | <the date, when one was given> |

---

**<today, as 8 January 2027>.** Set up by the interview.
```

Write the last line exactly so: it tells Garrick that nobody has wrapped this
work yet. "Fill in my resume points", the `setup` skill's, finds the empty rows
when the user asks for it. Do not offer it here.

## What this skill does not do

- **It sets up nothing before a yes**, and only what the yes covered. Its own
  record is the one thing it writes before.
- **It asks one question at a time**, never a form, and never the same thing
  twice.
- **It never records what a party said in confidence**, only who and what kind.
- **It never guesses a flag.** A new zone is walled unless the user named it as
  open, and a zone already here keeps the flag it has.
- **It never puts two roles in one zone**, nor two outside parties on a guess.
- **It makes a zone only through the `threads` skill's *New zone***, and
  only on a yes. It does not move, copy or connect the user's existing files
  and accounts.
- **It never pushes, sends or shares.**
