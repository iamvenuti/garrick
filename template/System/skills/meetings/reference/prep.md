# Meetings: prepare a briefing

Read `../SKILL.md` first: it says where things are, how to answer, and what may cross zones. This file is the procedure.

## Prep: "prep me for X", "brief me for X", "prepare a brief for X"

A briefing built from the pages already in the wiki, meetings and mail
alike. Read-only by default: it reads, and answers in the conversation. It
writes a file only when the user asks to save the brief (step 7). A brief
made for a project ends by offering that, in one question; a brief with no
project behind it offers nothing.

1. **Resolve X**, against Parties in `System/context.md`, and People and Aliases in `System/names.md` (`System/context.md` until moved):
   a party directly, or a person through their party. A project, or "this
   project", stands for its hub's `party` where it has one, and is the project step 2 needs.
   Close to two entries: ask, naming the candidates. Never guess. Two
   parties of the same name: *Nothing there yet*, step 4, which is the same
   question. Nothing found at all, and the request names work to prepare
   for: *Nothing there yet*, below, which sets up just enough to answer it
   and comes back here.
2. **Whose behalf this is for.** A wall is checked against a project's
   party, so find one: the thread in focus this session, or ask "which
   project is this for?" if none is. If the user explicitly wants the
   wiki's own record with nothing filtered (no project in view at all),
   say plainly that no wall was applied, because there was no project to
   check it against.
3. **Gather.** Every page in `wiki/sources/` whose `parties` index includes X's tag
   (or the person's party), newest first; then, as *Older notes* says, the
   dormant ones, said as older notes. When the user names one
   conversation ("the call I just filed"), that page alone. Then what is
   still open, from the `Todo.md` of the project's zone: the unticked lines
   for X's party or person, or for a thread of a project whose `party` is
   X's. A page's actions table is what was agreed at the time, not what is
   still open.
4. **Run the wall check**, exactly as the `threads` skill does before
   writing meeting material into a project. The wall is the zone:
   - A page missing `zone`: unfinished, leave it out, and say that one page
     needs finishing before it can be used.
   - A page whose `zone` is another walled zone than the project's, with
     nothing in this request asking to cross zones: leave it out entirely.
     Not quoted, not paraphrased, not summarised, not mentioned as having
     happened. A page of an open zone, or of the project's own, passes.
   - A `Todo.md` line of another walled zone, or a thread of a project in
     one: leave it out the same way. A zone's `Todo.md` is that zone's.
   - Nothing else backs this step up while the brief stays in the
     conversation: the zones' pre-commit wall check reads only what is about
     to be committed. A saved brief (step 7) is committed, so the hook reads
     it too, but only after this check has decided what it says.
5. **Compose the briefing** from what passed: who they are (their person
   page), when you last met or wrote, what was decided, what is still open
   (the `Todo.md` lines), and any commitment worth quoting. Say only what
   the surviving pages and lines support. Say the date of the newest page
   used, and say it plainly when it is older than the question implies
   ("the newest note is from 3 November"), so an old position never reads
   as the current one.
6. **If a wall held anything back, say so in the words the rule gives, and
   nothing more**: "A wall holds some material back from this project, so I
   have not used it. Nothing was written." No title, date, party, person,
   subject or count, even if asked in the same breath.
7. **Save it only when asked**: on a yes to the offer that ends a brief
   made for a project (below), or when the user asks unprompted ("save the
   brief in this project's Deliverables"). Never on your own initiative,
   and never the unfiltered record of step 2, which has no project to hold
   it. A no writes nothing.
   - It goes into the project from step 2:
     `Zones/<Zone>/<Project>/Deliverables/YYMMDD - <name>.md`, dated the
     day it was first made, as *Files* in `System/rules.md` says, with a
     name a person can say ("Brief for the Cobalt call"). The date never
     moves, even when the brief is saved again.
   - Write the brief that passed step 4 and nothing it held back: the pages
     it drew on, as links (`[[Meetings/wiki/sources/<slug>|<title>]]`),
     then the briefing. Anything added since (a page filed in the
     meantime, a line the user dictates) goes through step 4 before it
     goes in.
   - With a thread in focus (step 2), add the file to the Live artifact
     row of that thread note's Resume here block, as a path relative to
     the project, the way the `threads` skill's *Wrap* writes the row:
     `` `Deliverables/YYMMDD - <name>.md`, the brief for <X> ``. It goes
     beside whatever the row already names, never in its place; a row
     that says only none, or still holds the template's placeholder,
     names nothing, and the file takes its place. Nothing else in the note
     changes. With no thread in focus, no thread note is edited.
   - Commit it in the zone's own repository, so the pre-commit hook runs
     the wall check on it. The thread note whose row was edited goes in
     the same commit; with none edited, leave out the second `add`:
     ```sh
     git -C "Zones/<Zone>" add -- "<Project>/Deliverables/YYMMDD - <name>.md"
     git -C "Zones/<Zone>" add -- "<Project>/Threads/<Thread>/<Thread>.md"
     git -C "Zones/<Zone>" commit -m "<Project>: brief for <X>"
     ```
     When the hook refuses, take the material out and commit again, and
     tell the user only that a wall held something back. Never
     `--no-verify` unless the user asks for it in this request. If the
     refusal looks wrong, name the file and the command that lets that
     refusal through once (`python3 System/tools/check.py allow <path>
     <id>`) and stop: only the user writes an allowance, in a terminal.
   - Saving is not sending. Pushing, sending or sharing the brief needs
     the user's yes, every time.

A brief made for a project ends with one question, the offer to save it:
"Save it in Supplier Review's deliverables?" A yes runs step 7. A brief
the request already asked to save has nothing left to offer, and the
unfiltered record of step 2 has no project to hold it, so it offers
nothing.

Spoken, three sentences at most: who they are, where things stand, and the
next thing due or owed. Then the save offer, which takes the place of
"Want the open actions read out?", because the saved file holds them. With
no project behind the brief, offer the detail rather than giving it: "Want
the open actions read out?" When the brief was saved, say where in place of
the offer: "It's in Supplier Review's deliverables, and the Next Call
thread points at it." With no thread in focus, the first half alone.

Written: the same opening, then the pages drawn on (as links), the open
actions from `Todo.md`, any quoted commitments, and the save offer as the
last line; when saved, the file's path, the thread note whose Live artifact
row now names it (or that no thread was in focus, so no note was edited),
and the commit hash.

## Nothing there yet: from an ordinary request to a saved brief

*Prep* resolves a name against what the workspace already holds. This
section is for the request that resolves to nothing: "help me prepare my
next supplier call", in a workspace that has never heard of the supplier.
It sets up just enough to answer that, and hands back to *Prep*.

*Prep* promises to read and not write until it is asked, and that promise
stands. This section is not *Prep*, and makes its own: it writes the
Parties row, the project, its first thread and the brief in that thread
note, and asks one question before it starts. Everything it writes is
carried by the request that named the work, bar the Parties row, which is
the workspace's own file rather than the project's, and that row is what
the one question covers, with a zone of the party's own where step 3 offers
one. There is no second confirmation afterwards.

Nobody is asked for a tag, a thread name, a mail domain, a person's row, a
second wall or an integration. The tag comes from the script, the names
come from the user's own words, and the rest is written later, when
something needs it.

1. **Read `System/context.md` and the zones first.** Then resolve what the
   request names: an organisation against Parties, a person against People,
   a name that arrived mangled against Aliases, and an existing project by
   its hub's `party:`. One command answers the party half and writes
   nothing:

   ```sh
   python3 System/tools/scaffold.py party --check --name "<Party>"
   ```

   It says one of three things: that the party is new and what tag it would
   take; that it is already a party, with its tag, its zone and every
   project whose hub note names that tag. It lists; it never picks.

   This step is also how the route picks itself up after an interruption.
   It keeps nothing of its own: what it has already done is the Parties
   row, the project folder and the thread note, and re-reading finds all
   three. Nothing already answered is asked again, the party script writes
   no second row for a party already there, and the project script refuses
   a name that exists.

2. **Already a party: ask nothing.** Its project is reused, and so is the
   thread the request is about. Where the work is new to that project, the
   request named it, so the thread is made without a question, through the
   `threads` skill's *New*. Then go to *Prep* step 1, which now resolves.

3. **New party: one question, and only this one.**

   > Acme Corp isn't in your workspace yet. Shall I add it as a party in
   > Work, which means its confidences are yours to keep, and start a
   > Supplier call thread for it?

   With more than one zone and nothing in the request to settle which, the
   same question names the alternative, so a yes answers both at once:
   "Shall I add it as a party in Work, or in Personal if it is yours alone,
   which means its confidences are yours to keep, and start a Supplier call
   thread for it?" One yes covers the Parties row, the tag, the project and
   the first thread. A no ends it: answer from what the request itself says,
   and write nothing.

   **Where that zone is open, or already holds somebody the new party must be
   kept apart from**, the question says so, and the new party gets a walled
   zone of its own unless the user clearly says to share. Look in Parties for
   who is in the zone. Kept apart are two clients or partners of the user's
   own, and a job, a board seat or a business from any other. A supplier or a
   customer met only through the job that the zone is for is not: ask the
   question above, and where the zone holds another party, open it with who is
   there: "Acme Corp isn't in your workspace yet, and Work already holds
   Birch." When you cannot tell, keep them apart. Still one question,
   and its yes covers the zone too:

   > Acme Corp isn't in your workspace yet, and Work already holds Birch.
   > Shall I give Acme Corp a walled zone of its own, so that nothing from one
   > turns up in work for the other, and start a Supplier call thread for it
   > there? Say "together" to put it in Work, where what one tells you can be
   > used for the other.

   For an open zone: "... and Work is open, so anything in it can be used in
   all of your work." A plain yes, and any answer that is not clearly
   "together", is the zone of its own. A no still ends it. The zone's name has
   to say how it is said: for 3M, name "Three M" in the question.

4. **Two parties of one name: ask, and never pick one.** Saying the name
   says nothing about which capacity is meant, so this is the user's to
   answer, every time, however plain the rest of the request is.

   > Two of your parties are called Acme Corp: the supplier in Work, and
   > the research client in Consulting. Which one is this call with?

   And where material is in hand that names both, and they sit in two
   walled zones:

   > These notes mention both, and they are in two walled zones. Which zone
   > is this brief for? What belongs to the other stays out.

   Then *Prep* step 4 holds the other side's material out, and step 6 says
   that something was held back and nothing more.

5. **The same organisation in a second capacity: ask which zone.** Where
   the user says the new party is an organisation already in Parties, under
   another hat, the two sit in two zones, and the zone wall holds them
   apart:

   > Is this the same Acme Corp in another capacity? It goes in its own zone,
   > and the zone keeps the two apart.

   A yes writes the row in the other zone with `--also`. A no is a new
   party under its own name. Never guess which, either way.

6. **On the yes, the two scripts, in this order.** Where the yes was for a zone
   of its own, that comes before them, through the `threads` skill's *New zone*:
   `python3 System/tools/scaffold.py zone --name "<Zone>" --holds "<Party>" --walled`,
   committed as that procedure says, and `<Zone>` below is the new one. The order is forced:
   `project` is refused with a tag `System/context.md` does not already
   carry, and that file is in the workspace's own repository while the
   project is in its zone's, so the row is committed on its own first. Stage by name,
   never `git add -A`.

   ```sh
   python3 System/tools/scaffold.py party --name "<Party>" --zone <Zone> --what "<what it is>"
   git -C . add -- System/context.md
   git -C . commit -m "<Party> added as a party (<tag>)"
   python3 System/tools/scaffold.py project --zone <Zone> --name "<Project>" [--party <tag>] --thread "<Thread>"
   git -C "Zones/<Zone>" add -- "<Project>"
   git -C "Zones/<Zone>" commit -m "New project <Project> (<tag>), first thread <Thread>"
   ```

   The project and the thread are named from the user's own words: a
   supplier call becomes the project Supplier Review and the thread Next
   Call. Nothing is invented that the user would not recognise, and no name
   carries a date or a code. Where the script asks for a spoken form, put
   that one line to the user, as the `threads` skill's *New* step 5 does.

7. **The material, where there is any.** A transcript or notes go in first,
   through *Ingest a transcript* or *Notes pasted in*, so the brief has a
   page to cite. Nothing to file: say so in one line, and brief from the
   request alone.

8. **Back to *Prep*, step 1.** The name now resolves, the project from step
   6 is the project its wall check runs against, and the brief is composed
   there, by its steps 3 to 6.

9. **The brief goes into the new thread note**, which is the thread's resume
   point: the user's own words under `## The ask`, the brief under
   `## State of play`, and the `### Resume here` table filled in as the
   `threads` skill's *Wrap* fills it, with the filed page linked as the
   citation and the one thing due as the Next action. That action is a line
   in the zone's `Todo.md` as well when the user owes it (the `todo` skill's
   *One line, one commitment*), in the one shape every skill writes:
   `- [ ] [[<Thread>]]: <action> · [<short title>](../../Wikis/Meetings/wiki/sources/<slug>.md) 📅 <YYYY-MM-DD>`,
   its source as step 8 says; then `python3 System/skills/todo/todo.py next --zone <Zone>
   --thread "<Thread>" --line "<action>"` marks it and writes the Next action
   row. A step that is not the user's goes in the row alone. A file in
   `Deliverables/` is offered rather than written: step 10 ends on *Prep*'s
   save offer, and a yes saves it as *Prep* step 7 does, with this thread
   in focus.

10. **Then say what was set up, in two sentences**, and nothing longer,
    then *Prep*'s one question, the save offer. Spoken: "Acme Corp is a
    party in Work now, with a Supplier Review project and a Next Call
    thread. The brief is in the thread note, and the next thing due is the
    carrier quote on Friday. Save it in Supplier Review's deliverables?"
    Written: the same, then the paths and the two commit hashes, and the
    save offer as the last line.

What this route never does: resolve two parties of one name by itself,
guess a zone, create a zone but for the party of its own that step 3 asks
about, put a new party beside another outside party without saying so, write a
mail domain, a person's row or an
alias nobody asked about, brief across more than one party, send anything,
or ask the user for a tag.

## Older notes: how far a question reaches

Old pages fade out of working memory, by age, kind and use, as the `nurture`
skill's *Fading* says: dormant pages to `dormant/wiki/...`, listed in
`wiki/index-dormant.md`, and archived ones to `archive/wiki/...`, in no
index. Each keeps its frontmatter, so its zone and parties decide where it
may be used exactly as before: every wall check in *Prep* and in the
`threads` skill applies to it unchanged.

- **Working pages first.** Answer from `wiki/index.md` and the pages under
  `wiki/` whenever they hold the answer.
- **Then dormant ones, and say so.** When working pages hold nothing, or
  not enough, and the setting reaches that far (`"reach"` in
  `python3 System/tools/fade.py settings`, `dormant` unless changed), read
  `wiki/index-dormant.md` and the pages it lists, and say it: "From older
  notes: ...". Set to `working`, reach back only when asked.
- **The archive only when asked**: "search the archive", or a question
  about a past year, "what did we say about pricing in 2025". An answer
  from it says so, with the page's date: "From the archive, March 2025:
  ...". Find it with `python3 System/tools/fade.py list --wiki Meetings
  --grade archived`, which gives each page's date and, where a page was
  superseded, why.
- **A page carrying `superseded:`** is never quoted as current. Say what
  replaced it, and quote the replacement instead, when the wall allows it.
- **Linking an older page from a live note brings it back**: the next fade
  proposes waking it. Link it when the work needs it, never only to read it.
