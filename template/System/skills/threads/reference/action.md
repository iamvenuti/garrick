# Run an action

Read after `SKILL.md`: the dispatcher's *Resolving a name* and *Listening mode* apply. For finish, park, wake, new, rename, move and delete, read `lifecycle.md` first: its steps ask, and it repeats this text. A wrap is in `wrap.md`. Never add a line to `Todo.md` for work that is already done. Each action commits, so the wall check at the end says what to do when the commit is refused.

## Running an action: one executor, where the status page is installed

Park, wake, a new project or thread, a rename, a deletion and ticking a
`Todo.md` line each have one executor, `System/status/page_action.py`, which
the status page extra installs. A page button, the Ask box and a session run
the same code through it: the edit, the stale check, the commit with the wall
check, the record in the log, and one request for the
page to rebuild, so the page shows the change within seconds. From a session,
give it the verb and its options, from the workspace root:

```sh
python3 System/status/page_action.py park --zone Work --project Acme --thread Pricing
python3 System/status/page_action.py todo-done --zone Work --line "Send the revised terms"
```

It prints one sentence and exits 0, or prints why it refused and exits 1; a
refusal writes nothing. The verbs are `park`, `wake`, `new-project`,
`new-thread`, `rename`, `delete`, `undo`, `todo-add`, `todo-done`,
`todo-undo` and `todo-date`; `--help` lists their options. Its other verbs
take JSON on standard input, with `--via session` after `--workspace .`.

**Pending hand edits go first.** The executor commits the whole file it
edits: the thread note for park and wake, `Todo.md` for a Todo verb. An edit of
your own still waiting in that file would be swept into its commit under the
wrong message. Before the call, look: `git -C "Zones/<Zone>" status --porcelain
-- <that file>`. If it lists the file, commit your edit first, staging by name;
or make the executor call first and the hand edit after. A wrap's own ticks
never go through this executor: the wrap tool ticks them.

**Check for it first**: `test -f System/status/page_action.py`. Where it is
there, use it for these verbs and do not also run `scaffold.py` or commit by
hand for them: it has done both. Where it is not there (no status page), each
section's steps in `lifecycle.md` are the way, exactly as before: the scaffolding
script and a commit by hand; a `Todo.md` line has its way in the `todo` skill. A wrap is neither: the wrap tool
writes and commits it, as *Wrap* says.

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
