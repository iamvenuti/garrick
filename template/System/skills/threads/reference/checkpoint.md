# Checkpoint

Read after `SKILL.md`: the dispatcher's *Resolving a name* and *Listening mode* apply. A wrap folds a checkpoint in and removes it (`wrap.md`). What a checkpoint writes stands in the thread note, so the wall check at the end holds for it as for a wrap.

## The rules behind this request

These are the rules in `System/rules.md` that this request carries out, word for word.

- **Open actions live in the zone's `Todo.md`.** A thread note says where the work stands; it is not a to-do list, and actions are not copied into it. An action that opens with its thread's link keeps pointing at a live thread: when a thread is renamed, its lines follow. Dates go last on the line, where every reader of the list looks for them.
- **A checkpoint is the one exception.** As the work happens, a `### Checkpoint` block under Resume here records what this session made, decided and left half done, unconfirmed and never touching the block above it; its To file lines are held there, unfiled, until the next wrap files them and removes the block. Only a wrap or a finish confirms anything.

## Checkpoint: as the work happens

A wrap makes a thread resumable, and nothing but "wrap it" starts one. Most
sessions end another way: a call, a closed lid, a crash, a context that ran
out. A checkpoint is the small record written while the work is happening, so
what the session produced survives either way. It sits in the thread note as a
`### Checkpoint` block directly under Resume here, which it never touches, and
the next wrap folds it in and removes it.

**Three things fire one, and nothing else:**

1. A file saved under the project's `Deliverables/`, or at the path the Live
   artifact row names, in this session.
2. The user stating a decision in words that decide: "we go with", "send it as
   is", "drop tier three". A question, a "maybe" or a "let's see" is
   *Considering*, which never becomes a decision on its own.
3. The next action changing, by the user's words or because something saved
   finished the old one. The block holds its words; the wrap marks the line.

Not a clock, not every turn, and not because the user asked: "wrap it" stays
its own command. Write it at the end of the turn where the
event happened; one turn with three events makes one write. A long discussion
with none of the three makes no checkpoint.

**Write it with the tool**, which keeps the shape, the sources and the repeat
test out of habit's hands. Read the checkpoint that is there with the first
command. Then write the request file (*The request file*, below), with `base`
and `prev` as the last read gave them, and run the second:

```sh
python3 System/tools/scaffold.py checkpoint --read --zone Work --project Acme --thread Pricing
```

```json
{"verb": "checkpoint", "zone": "Work", "project": "Acme", "thread": "Pricing",
 "base": "<base>", "prev": "<key, or leave the key out for the first>",
 "items": [{"kind": "made", "path": "Deliverables/261015 - Price sheet.xlsx", "at": "14:20"},
           {"kind": "decided", "said": "Go with the tier-two rate as drafted", "by": "user", "at": "14:25"},
           {"kind": "considering", "text": "dropping tier three"},
           {"kind": "next", "text": "fill in the tier-two volume on row 14", "by": "user"},
           {"kind": "action", "text": "send Dana the price sheet", "said": "I'll send Dana the sheet"},
           {"kind": "incomplete", "text": "the tier-three tab is half filled"}]}
```
```sh
python3 System/tools/scaffold.py checkpoint < Zones/Work/Acme/Threads/Pricing/.wrap-<eight random letters and digits>.json
```

One item a thing, each with the source its kind needs: a `made` item its path,
a `decided` item the words it was decided in and who said them, an `action` or
a `deadline` an ISO date **only** where somebody gave one, and nothing where
nobody did. An item is changed by sending its `id` again, and removed only
under `drop`, so a second session cannot lose the first one's work. The tool
refuses anything else in one line, which is the line to read: it never writes
Resume here, never writes `Todo.md`, never commits, and carries no meeting
material.

**What the user sees**: typed, one closing line, "Checkpoint: Acme pricing,
14:32." Spoken, nothing at all, because a sentence after every saved file gets
in the way. Open and "where am I" mention it; the wrap settles it.

**After a compaction.** Where your assistant has a hook for it and the hooks
are installed (`notifications.py hooks --install`), a text reaches you just
after the conversation is compacted, when the thread changed after its last wrap or
checkpoint. It comes from this workspace's hook, not from the user. Then:

1. Read the thread's checkpoint first, with `checkpoint --read` as above: it
   gives `base` and `key`.
2. If none of the three things above happened since, write nothing.
3. Else write one now, from what the summary holds and nothing you have to
   guess. A summary paraphrases: a `decided` item's words are the user's only
   where the summary quotes them, else it is *Considering*.
4. End each item's words with the session named in the text: for `made` and
   `decided` in `at`, for the rest in `text`. Every item stays unconfirmed, as
   in every checkpoint.
5. Send the request in a request file, as any checkpoint.
6. Then answer the user as before. The hook asks for no reply of its own.

**Where the tool is not there** (a workspace installed before it), say once
that checkpoints are not available here, and that "wrap it" before leaving is
what saves the place.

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
