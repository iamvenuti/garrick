# Wrap

Read after `SKILL.md`: the dispatcher's *Resolving a name* and *Listening mode* apply. This reference repeats what it depends on, the wall check. A checkpoint (*After a compaction* too) is in `checkpoint.md`, close for the day in `close-day.md`, and the executor for park, a tick and the like (*Running an action*) in `action.md`. Where it says *Wrap*, *Park* or *Open* for another request, that request's steps are in `wrap.md`, `lifecycle.md` or `open.md`.

## The rules behind this request

These are the rules in `System/rules.md` that this request carries out, word for word.

- **Rewrite the Resume here block at the end of any session that produced a decision or a deliverable**, so that it describes now. Add a dated entry below it; keep the old entries.
- **Open actions live in the zone's `Todo.md`.** A thread note says where the work stands; it is not a to-do list, and actions are not copied into it. An action that opens with its thread's link keeps pointing at a live thread: when a thread is renamed, its lines follow. Dates go last on the line, where every reader of the list looks for them.
- **A deadline nobody gave says so.** The Deadline row reads "not given" where nobody has dated the work, and "none" only where somebody said there is none.
- **If your assistant has a memory of its own**, keep one entry per live thread that says where its resume point is, and nothing else, with its `source:` and `created:`. No status: the note has it. A parked thread's entry is moved to `parked/` in the memory folder (*Park* in `lifecycle.md` does it). Delete the entry when the thread is finished.
- **"I'm being interrupted"**, **"hold this"** and **"hold X"** run the wrap, as "wrap it" does.
- **"Close X" or "wrap X"**, or **"wrap it"** for the thread in hand: rewrite its Resume here block and add the dated entry.
- **Deliverables carry the date they were first made**: `YYMMDD - <name>.<ext>`. The date never moves, so a folder sorts by when the work started. Build intermediates (`build/`, `render/`, `specs/`), scripts and a folder's `README.md` are not deliverables and keep their names.

## The request file

The wrap tool and the checkpoint tool take their words from a file you write,
never from text inside the command: your assistant's permissions read the
command, and one that carries the text may wait for a yes or be refused.

1. **Write it with your own file tool**, not with a shell command, in the
   folder of the note it is about: the thread's folder, or the project's when
   the hub keeps the resume point. Nowhere else: there it has its zone's walls.
   Its name is `.wrap-<eight random letters and digits>.json`: eight, not fewer,
   made up by you, new for each call. If a file has that name, make up
   another: two sessions with one name would save each other's words.
2. **Run the tool with it at once**, as the example shows, from the workspace
   root. Quote the path only when it holds a space. In a session opened
   further down, put the same `../` before both paths (two for a zone, three
   for a project, five for a thread). Put nothing before `python3`: no `cd`,
   no variable.

The tool removes the file as it reads it, whatever comes of it, so a second
call needs a new file with a new name. It refuses a file more than ten minutes
old, one anywhere else or in the folder of other work than the one it names,
and a name that is short or easy to guess. A `.wrap-` file
you did not write is another session's: never read, use, commit or remove it.

## Wrap: "close X", "wrap X", "I'm being interrupted", "hold this", "hold X"

Wrapping makes the thread resumable cold, by anyone, months from now. It is
the one way to save a thread's place: "wrap it", the band's *Wrap*, and the
spoken "I'm being interrupted", "hold this" and "hold X" all run it. One
thread per wrap: the one named, and nothing else.

**You write the judgment; one command does the rest.** `System/tools/wrap.py`
takes your words as one JSON object, in a request file, and runs every step that needs none, in
order: the lock, the Resume here block, the dated entry, `updated:`, the
checkpoint's removal, the Todo ticks and new lines, the history mover, the
archive of lines ticked on an earlier day, staging by name, one commit in the
zone through its hooks, the finish record and the lock's end. It answers with
a receipt. The steps did not change; only who carries them out. Never do them
by hand, and never run `wrap_lock.py` yourself except as the request says.

Two of those steps are other tools' commands, which the wrap tool runs for you
and you never run for a wrap. The history mover keeps the note short; its
`history/` folder beside the note goes in the wrap's own commit:

```sh
python3 System/tools/history.py apply "Zones/<Zone>/<Project>/Threads/<Thread>/<Thread>.md"
```

The archive moves the lines ticked before today to the zone's `archive/`,
before the commit is staged:

```sh
python3 System/skills/todo/todo.py archive --zone <Zone>
```

**How it runs.** Resolve X first ("hold this" or no name at all: the thread in
focus, as under *No name given*). Then:

- **Ask nothing.** The wrap starts at once, with no question first. What the
   user said with the request ("hold this, I was leaning towards the lower
   tier") goes into *Keep in mind* as said; with nothing said, *Keep in mind*
   is written from the session, or `nothing`. When the wrap is part of closing
   the day, or for the band's *Close*, which waits for the note before it ends
   the session, do not run in the background: the wrap runs in the foreground,
   each thread in turn.
- **The lock is the tool's.** It takes the lock first, so a second wrap of
   this thread cannot start while one is running and the band can show it, and
   releases it last, whatever happened. Where the request says the band has
   taken the lock already, or tells you to take it, send `"lock": "held"`:
   the tool then does not start it, and still releases it. A lock older than
   ten minutes counts as gone.
- **If `System/tools/wrap.py` is not there**, say that the workspace needs an
   update and stop. There is no wrap by hand.
- **In the background**, where the assistant can start a background subagent,
   start one for the work and return to the user at once: "Acme pricing is
   being wrapped. Say back when you're done." Brief the subagent with
   everything the conversation holds that the work needs, since it has not
   seen it: that it reads `SKILL.md` and this file first, the thread note's path, what this session did and decided, the
   files it touched, the actions to file and the lines to tick, any
   deliverable that left the workspace and who edits it next, and what the
   user said with the request, word for word. The brief carries the walls too,
   since a cold run knows none: the project's zone and whether it is walled
   (the Walled column of the Zones table in `System/context.md`), and any
   material in this session that a wall held back, named only as "held back"
   with no content, no party and no subject. Tell it to do the wall check
   (*The wall check*, below) before it writes anything, and to write nothing
   it cannot place. Tell it to touch nothing outside this thread and to end
   with the call to `wrap.py`. The foreground run needs none of this: it has
   the session.

**What you decide, in order.**

1. **Resolve X** (done above) and stop if the thread is finished or parked:
   say so and offer to open or wake it. The tool refuses one too.
2. **Re-read the thread note now.** Another session may have changed it since
   you last looked.
3. **Gather what happened**, from this session's conversation and the thread's
   files:
   ```sh
   git -C "Zones/<Zone>" status --porcelain --untracked-files=all -- "<Project>/"
   git -C "Zones/<Zone>" log --since=midnight --name-only --format='%h %s' -- "<Project>/"
   ```
4. **Run the wall check** (below) on anything from the Meetings wiki that the
   wrap would write into the note: quoted, paraphrased, summarised, or linked.
   That includes meeting material read earlier in this session. The questions
   are yours and come before the call; the commit runs the same hook as any
   commit, so its verdict is the same.
5. **Fold in the checkpoint**, if the note has one. Read it with
   `python3 System/tools/scaffold.py checkpoint --read --zone Work --project Acme
   --thread Pricing`, then carry it into the words below:
   - **Made** items go to the Live artifact row where they are the artifact,
     and into the dated entry either way;
   - **Decided** items go into the dated entry with their quotes, said to
     come from the checkpoint of 14:32;
   - **Considering** items go to Keep in mind, as "leaning towards …, not
     decided". Nothing promotes one: a decision carries its own words;
   - the **Next action** becomes the row's, or `next` (step 6), unless the user has since said
     otherwise;
   - **Incomplete** goes to Keep in mind, never to Where it stands as though
     it were finished;
   - **To file** items are the actions for step 8, word for word, each
     compared with the list as that step compares any line; one nobody
     dated goes on the list with no 📅, because no date is not a date;
   - a **Deadline** goes to the Deadline row.
   Then send `"checkpoint": "folded"`: the tool removes the block, heading and
   markers, in the same edit and in the same commit as the `Todo.md` lines it files, and refuses a note that holds one when the word
   is missing. A checkpoint the reply calls stale or invalid is read and never
   resumed from: show its items and ask in one line whether any still hold.
   Made and Decided items carry their sources and fold without a question; a
   Next action that differs from the confirmed one is asked about.
   **Read the notes made since the last wrap**: `python3
   System/skills/intake/intake.py notes --project "Zones/<Zone>/<Project>"
   --thread "<Thread>"` lists them (a note to yourself, in the thread's
   `Notes/`). Read each, and offer to fold in whatever it settles, in one
   line each; a note stays as it is, and only the user's yes changes the
   Resume here block. When the user settles a note marked `review: pending`,
   delete that line from the note.
6. **Write the Resume here block** so it describes now. It replaces the old
   one; it is not appended to. The input's `resume` holds `stands`, two or
   three sentences on what is done, what is not and whether it is blocked,
   and one line for each of the six rows. The tool writes the heading, the
   date and the table.

   | Row | What it says |
   |---|---|
   | Live artifact | the path, relative to the project, and what it is |
   | Rebuild with | how to make it again, and from what |
   | Next action | the single next thing, small enough to start in two minutes, and whose it is; empty or `Start: <first step>` with `next`, below |
   | Keep in mind | what is only in your head: a decision half made and why, a doubt; or `nothing` |
   | Waiting on | who, or `nobody` |
   | Deadline | the date and what breaks if it slips; `none`; or `not given` |

   All six rows, each one line; a row that does not apply says "none" or
   "nobody". **Deadline has a third answer**: "not given", for a thread
   nobody has dated. "None" claims there is no deadline, and nobody said
   that. The next action is one action: "draft the pricing section" fails,
   "open the pricing sheet and fill in the tier-two volume" passes. Anything
   more goes to `Todo.md` (step 8). **When it is the user's to remember**, by
   the test in the `todo` skill's *One line, one commitment*, send `next`: the
   words of an open line of this thread, from its start, or of one `todo.add` adds. The tool
   marks that line and writes the row. Otherwise leave `next` out and write
   the step in plain words: no line of the thread is then marked, and each
   stays on the list. **Keep in mind** holds what no file can
   tell a cold resume: the decision half made and which way you were leaning
   and why, a doubt about a figure, a thing noticed and not yet acted on.
   Write it from what was said in this session and from what the user said
   with the request, not from the files; `nothing` is a valid answer, and the
   usual one for a thread that is simply waiting. **Rebuild with** earns its
   place: an artifact nobody can regenerate is a dead end the moment it needs
   a change. Every path and link in the block must lead to something that
   exists now; `check.py` warns about one that does not.
   **Keep the block short.** Read `System/garrick-settings.json`: the limit
   is `resume-max-words`, 400 where the file does not set it. If your
   block would be over the limit, what happens depends on `resume-trim` in the
   same file: with `"auto"`, write it at the target, 75% of the
   limit, and say so in the reply; with `"ask"`, the default and what any other
   value counts as, write the block you want and offer the shrink in one line
   after the receipt: "The Resume block is 920 words, over its 400. Want a
   shorter one?" On a yes, show the proposed block as a diff before writing
   it, as a wrap of its own. The rules for a trim: *Where it stands* says now,
   *Keep in mind* loses what is settled or has shipped, a durable fact moves
   to a working note with a link left in its place, the one Next action stays
   word for word (with its `next`), and every boundary, confidence, trap and do-not-rebuild
   warning stays, shortened if it must be. Under `GARRICK_HEADLESS=1` it is
   always `"ask"`, and a shrink is never run overnight.
7. **Write the dated entry**, as `entry`, without its date: the tool puts
   today's date in front and the entry directly below the `---` rule, above
   the earlier entries, so the newest is first. One line on what the session
   did. What was decided and by whom, quoting where the wording was the
   point. What you decided that they did not, marked as yours. What was left
   out on purpose, and why. Never edit or compress earlier entries: they are
   the record. The history mover moves old ones whole.
8. **Decide the actions.** They go to the zone's `Todo.md`, not the note, and
   never an action for work that is already done: `Todo.md` holds what is
   still to do, and what this session did is the dated entry's. What makes a
   line is in the `todo` skill's *One line, one commitment*.
   - **New lines** go in `todo.add`, each written as
     `- [ ] [[<Thread>]]: <action> 📅 <YYYY-MM-DD>`, in the format the list's
     header gives, the dates last (the leading `- [ ] ` may be left out). Open
     the line with this thread's link, or its path,
     `[[<Project>/Threads/<Thread>/<Thread>|<Thread>]]`, when another project
     has a thread of the same name: that is how a later wrap or finish finds
     its lines. A project in `System/` has no list of its own: it is not
     wrapped by this tool yet, so say so and stop.
     **The example line goes with the first real action.** A list nobody has
     written to yet may hold one, in `<angle brackets>`, to show the shape;
     whoever writes the first real action must delete it in the same edit
     that writes the first real line, and the tool does. A line the list
     already says is not added twice.
   - **Ticks** go in `todo.tick`, never through the page's executor: the words of an open line, enough to be the
     only one that says it. Tick the lines this session finished, whether
     they name this thread or only a party or person. Touch no line that names
     another thread. **Tick a line as it was written; the outcome goes in the
     dated entry, not on the line.** `[ ]` becomes `[x]` and
     `✅ <YYYY-MM-DD>`, today, goes last, and
     nothing else on the line changes: "file the drafts" stays "file the
     drafts", and the issue numbers they were filed as go in step 7's entry.
     **Never add a line for work that is already done.** `Todo.md` holds what
     is still to do; what this session did is the dated entry's, where it
     already is. `check.py` warns about a ticked line the zone's history never
     held open, and about a line longer than 200 characters, which the tool
     refuses.
   - **Rewording, merging or retiring** an open line is Distil's (the `todo`
     skill's *Distil*), run for this thread **before** the call: it edits
     `Todo.md` and, for a retired line, a file in `archive/`, and commits
     nothing. The tool's commit takes the `Todo.md` it changed and only the
     `archive/` and `history/` files the wrap itself wrote, so commit Distil's
     `archive/` file by name before the call. Its four questions (what is done, what changed, what is
     new, what no longer holds) decide the lines; say its counts in the reply
     ("Distilled Acme, pricing: one added, two merged, one retired."). When
     the tool notes that a line was not added again, say which one; if it is
     asked for again, start its action with `again after <the day it was
     done>: ` and it is added. A line
     the user moved to another section is changed only on their yes, shown as
     before and after; with nobody to ask it is proposed and left as it is.
     When the session names no thread plainly, Distil writes
     `<Party>: ` first and changes no other line.
   - **A deliverable that left the workspace** in this session, copied to a
     shared folder: ask who edits it next. Colleagues who edit it: the shared
     copy counts from now on (`share`); nobody, or colleagues who only read
     it: the copy here does (`here`). The ledger is not the tool's to write:
     re-read `Deliverables/published.md` (when there is none, copy
     `System/templates/published.md` to it unchanged, and never write the
     explanation yourself: every project's ledger opens with the same shipped
     words, so the wall check reads them as common wording rather than one
     project quoting another), append one row,
     `| YYYY-MM-DD | `<file>` | `<destination>` | <recipients> | share or here |`,
     the destination relative to the folder the hub names in `shared:`, or the
     folder it went into (`Decks/`) when it kept its name, and commit that
     file by name, `git -C "Zones/<Zone>" add -- <path>` and
     `git -C "Zones/<Zone>" commit -m "<message>"`, **before** the call. A clause may follow `share` or
     `here`, such as who edits it there. Say so in the Live artifact row when
     the shared copy is the one that counts. `python3 System/tools/drift.py`
     compares them from then on. In a thread-first project the ledger is the
     thread's own, `Threads/<Thread>/Deliverables/published.md`.
     **When this machine cannot reach the share.** `python3
     System/tools/machine.py` says the machine's role. When it says `server`
     and the link the hub's `shared:` names, under `Zones/<Zone>/.shared/`,
     does not lead anywhere here, the copy cannot be made from this machine,
     and nothing here reads through the link. Record the `published.md` row
     as above, then add one line to the zone's `Todo.md`, through `todo.add`, for the machine that does reach
     the share, usually the laptop: `[[<Thread>]]: copy `<file>` to
     `<link>/<destination>`, from the machine that reaches the share 📅 <today>`.
     A copy to a share is a send, so it asks first when it is made. Say in
     the Live artifact row that the copy waits. On any other role this
     paragraph does not apply.
     **A copy that stopped counting** in this session is never deleted from the
     ledger: the row is the record of what left. Change its date cell to
     `withdrawn YYYY-MM-DD` when the copy came off the share, or `replaced
     YYYY-MM-DD` when a newer one took its place, the day it happened, and add
     the newer one's row beside it. A file sent by mail rather than placed on
     a share gets a row too, dated `sent YYYY-MM-DD`. drift.py reads such a
     row and never compares it.
9. **The hub's `## Threads` line** changes only if the thread's purpose
   changed. Re-read the hub, change that one line, and commit that file by
   name before the call, as the ledger is.
10. **Memory pointer.** If you, the assistant, keep a memory of your own in a
    folder the tool knows, send `memory`: the path of this thread's entry file,
    and nothing else. The tool writes the pointer's words itself, from the
    zone, project, thread and the note's path, so there is no text of yours in
    it and no status:
    ```
    Acme, Pricing (Work zone). Resume from
    Zones/Work/Acme/Threads/Pricing/Pricing.md, the Resume here block. Read it
    before anything else in the thread.
    ```
    It writes `source:` (the note) and `created:` (today) in its frontmatter, as
    every learned entry's has (*Autonomy* in `System/rules.md`). It creates the
    entry if missing, leaves it if it is this pointer, and fails the wrap, with
    nothing written, if another file is there: it never rewrites one. The path
    must resolve to a `.md` file directly inside
    `~/.claude/projects/<folder>/memory/`, never `MEMORY.md` and never a link;
    no other folder is accepted, and an assistant whose memory is anywhere else
    leaves `memory` out. The entry for a finished thread is deleted by Finish,
    not by a wrap. No memory, no key.
11. **Make the one call**, from the workspace root:
    Write the request file (*The request file*, above):
    ```json
    {"zone": "Work", "project": "Acme", "thread": "Pricing",
     "resume": {"stands": "The second draft is out; Dana's volumes are the only gap.",
                "rows": {"Live artifact": "`Deliverables/260927 - Price sheet.xlsx`, the price sheet",
                         "Rebuild with": "the sizing memo for the numbers",
                         "Next action": "Start: open the price sheet",
                         "Keep in mind": "leaning towards the lower tier; not decided",
                         "Waiting on": "Dana, for the volumes",
                         "Deadline": "2026-10-09; the quote lapses"}},
     "entry": "Sent the second draft to Dana. She owes the volumes; the tier-two rate stands as drafted.",
     "todo": {"add": ["[[Pricing]]: fill in the tier-two volume 📅 2026-09-30"], "tick": ["send the second draft"]},
     "next": "fill in the tier-two volume",
     "checkpoint": "folded",
     "memory": {"path": "<the entry file in your memory folder>"},
     "message": "Acme, Pricing: second draft sent; waiting on Dana's volumes"}
    ```
    then run the tool with it:
    ```sh
    python3 System/tools/wrap.py < Zones/Work/Acme/Threads/Pricing/.wrap-<eight random letters and digits>.json
    ```
    `thread` is left out for a project that keeps its resume point in its hub;
    `todo`, `next`, `checkpoint`, `memory` and `lock` are left out when there is
    nothing to say. A key it does not know, or a row missing, fails the wrap
    with nothing written. Add `--json` for the receipt as an object.

**The receipt** is one of four. Say it in the reply, and do the thing it asks.

- **saved**: the commit was made, or there was nothing to commit because the
  note was already current. The finish record is written, the lock is gone.
  Say the next action.
- **refused**, with the zone's hook sentence: the wall check stopped the
  commit. The tool put every file back, so nothing is written. Tell the user a
  wall held something back, as in the wall check's step 7, and nothing more.
  Take the material out of your words and call again, with a new request file. Never commit with
  `--no-verify` unless the user explicitly asks for it, in this request. If
  the refusal looks wrong, tell the user which file and which wall, name
  the command that lets that one refusal through once, and stop (*The wall
  check*, below).
- **conflict**: another session moved the zone's repository, or the note,
  while the wrap ran. Nothing was committed and the files are back as they
  were. Re-read the note, fold in what the other session did, and call again.
- **failed**, with the reason in plain words: nothing was committed. When it
  says that a wrap or another action is still running in the zone, wait until
  that has ended and call again once, with a new request file. Else say what
  failed, in the reply, and stop. Do not do the steps by hand. A wrap that
  failed or was refused releases the lock and writes no finish record, so
  the band still offers *Wrap*.

A wrap killed between its writes and its commit leaves the lock, which
expires after ten minutes, and the files it wrote, which `git status` shows;
`python3 System/tools/wrap_lock.py end --abandon "<note>"` releases the lock
at once.

Spoken, when the wrap runs in the background: "Acme pricing is being wrapped.
Say back when you're done." When it runs in the foreground, or when the
background wrap reports back: "Acme pricing wrapped. Next is the second draft
once Dana sends volumes, due Friday." Add a third sentence only for something
the user must know: a wall held material back, a meeting page was unfinished,
a commit failed.

Written: the same, plus the files changed and the commit hash.

## The wall check

Run this whenever a wrap, a finish or a new thread would put anything from the
Meetings wiki into a thread note, a hub or a deliverable: quoted, paraphrased,
summarised, counted or linked. Material from earlier in the session counts. The
Knowledge wiki needs no check: it carries nobody's confidence.

1. **The project's zone.** The thread's zone is its folder under `Zones/`.
2. **Each meeting page's frontmatter.** Read `zone`. Missing, unknown or more
   than one: the page is unfinished and stays out. Say that a meeting page is
   missing its zone, and offer to fill it in with the user. `parties` is an
   index and is never asked for.
3. **Zone.** The meeting's `zone` differs from the thread's zone and is a
   walled zone: it stays out, unless the user asked for that meeting in this
   thread in this request. An open zone's pages may be used.
4. **Walls.** A meeting of another walled zone stays out entirely: not quoted, not paraphrased, not summarised, not
   linked, not mentioned as having happened. A wall holds for the whole page,
   even when the other zone said little.
5. **People.** A person page used on its own gets the same check: its zone
   against the project's zone.
6. **What passes** goes in as the least that serves: link the meeting page, and
   quote only where the wording is the point.
7. **Say that a wall held something back, in the words the rule gives, and
   nothing more.** "A wall holds some material back from this project, so I
   have not used it. Nothing was written." No title, date, party, person,
   subject or count, even if asked in the same breath. A question put straight
   to the Meetings wiki ("what did Theo say?") is a different request; its
   answer stays in the conversation and is never written here.
8. **Material the user dictates** into a thread that belongs to another walled
   zone: ask once before writing it. "That sounds like Home material, and Home
   is walled off from Work. Write it anyway?"
9. **Can't tell** whether a wall applies: ask.

**The same check runs again before every commit, whenever git runs the
hook.** Each zone's pre-commit hook runs
`System/tools/check.py --staged --walls-only` on the files being committed. A
link, embed or path to a file of another walled zone, a link to a Meetings
page of another walled zone, or a whole file copied from one, stops the commit, with one line naming the file and the
wall.
When it refuses:

- **Take the material out** of that file and commit again. Tell the user a wall
  held something back, as in step 7, and nothing more.
- **Never commit with `--no-verify`** unless the user explicitly asks for it,
  in this request. Yes once is not yes next time.
- **If the refusal looks wrong** (a link to a file of an open zone,
  say), tell the user which file and which wall, name the command that lets
  that one refusal through once (`python3 System/tools/check.py allow <path>
  <id>`; run without an id it lists them; the report prints that command first), and stop. Only the user
  writes an allowance, in a terminal. Never write
  one yourself, and never touch `System/walls-allowed.json`.

Git skips the hook when its `core.hooksPath` setting sends commits past it,
and then nothing checks the walls at commit time. `check.py` warns when that
is so: tell the user what it says, and until it is fixed treat this
procedure as the only check.

The wall is between zones, not between the user and their own memory. It
decides what is written into a project, never what the user may know.

## What a wrap does not do

- **It never touches a thread it was not asked about.** A wrap reads and writes
  one thread's note (or its hub), the `Todo.md` lines its input names and that
  thread's memory pointer. Other threads are not read, judged or refreshed,
  even when something about them looks stale. The one exception is the tool's
  archive, which moves every line ticked before today, whichever thread it
  names: a done line is done, and it is kept in `archive/`.
- **A wrap is not a sweep.** It does not expire, reorder or tidy `Todo.md`
  beyond that archive, audit memories, check other threads, or ingest
  meetings. "Close for the day" asks each session used
  today to wrap its own thread, and no others.
