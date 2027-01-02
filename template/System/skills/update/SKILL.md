---
name: update
description: >
  Bring the workspace up to a newer Garrick without losing what the user
  changed, extras included, and merge the files an update leaves beside
  theirs as `.new`, and move the user's own text out of Garrick's
  instruction files into the local file beside each. Use when the user says
  "update Garrick", "update the workspace", "what would an update change?",
  "is my Garrick up to date?", "is there a newer Garrick?", "tell me when a
  new Garrick is out", "what changed for me?", "merge the update", "finish the update", "refresh the
  hooks", "update the band", "what did the update merge?", or "split my rules", and when `System/tools/check.py` or the status page says a newer
  Garrick is out, an update waits to be merged, or an instruction file
  differs from what Garrick shipped.
---

# Update

A workspace is a copy of Garrick taken on the day it was installed. A newer
Garrick reaches it only through this skill. The newer Garrick does the work:
its `install.py --update` compares every file it would write with the one
here, replaces only what is still as some Garrick wrote it, and puts its
version of anything the user changed beside it as `<name>.new`. Where the
two sets of changes do not touch, it then merges the file itself, in a commit
of its own, and removes the `.new`. It does the
same for the extras the workspace has copied in (the status page, the
scheduled jobs, desk), then rebuilds the Mac app, removes the retired Obsidian
plugin where it is unchanged and points the `desk` link where they need it. This skill runs that
command, says what it found, and merges the `.new` files with the user.

Garrick's instruction files, `System/rules.md` and every `AGENTS.md`, are
different: they stay exactly as Garrick ships them, and the workspace's own
rules and routing live in the local file beside each, `System/rules.local.md`
and `AGENTS.local.md`, which no update touches. One the user changed gets no
`.new`; the update's split moves their text out and puts Garrick's back.

`System/tools/release.py` is the one tool this skill runs that reaches the network. It
asks GitHub for the newest release, and `update` downloads that release into
a temporary folder outside the workspace and runs its update from there. Run
it only when the user asks for an update or whether one exists. It sends one
request with a User-Agent naming Garrick and the release, and nothing from
the workspace.

"Update the band" is `python3 System/tools/release.py update --tag v<the release the workspace runs> --band --apply`, which downloads that
release and does the band's steps alone.

## Where things are

| What | Path |
|---|---|
| Which Garrick this is, and every file it wrote with its fingerprint | `System/garrick-version.json` |
| Say it in one sentence, with a newer release if GitHub last named one | `python3 System/tools/check.py --version` |
| Ask GitHub for the newest release, at most once a day | `python3 System/tools/release.py latest` |
| Download it and say what an update would change | `python3 System/tools/release.py update` |
| The release notice, on or off | `System/garrick-settings.json`, `"release-notice"` |
| Each zone's colour and icon, and how a thread opens | `System/garrick-settings.json`, `"zones"`, `"launchers"`, `"default"` |
| What GitHub last said, never committed | `System/generated/garrick-release.json` |
| A file waiting to be merged | `<the file>.new`, beside it |
| The user's own rules and routing, never touched by an update | `System/rules.local.md`, and `AGENTS.local.md` beside an `AGENTS.md` |
| The user's own answers, never touched by an update | `System/context.md`, `System/names.md` |

## "Is my Garrick up to date?"

Run `python3 System/tools/release.py latest` and say its line back. Spoken:
"Garrick 0.16.0 is out; you run 0.15.2. Update?" or "You're on the newest,
0.15.2." It asks GitHub at most once a day; `--now` asks again. If it could
not ask, say so in one sentence and stop. A workspace with no `release.py`
is older than the tool: say where to look, the repository's Releases page,
and offer the steps below with a Garrick the user downloads.

## "Tell me when a new Garrick is out"

The release notice is off until the user switches it on. Ask once, if they
have not said: "Tell me when a new Garrick is out? It asks GitHub once a day
and sends nothing about your workspace." On a yes, write
`{"release-notice": true}` into `System/garrick-settings.json`, keeping any
other key there, and commit it alone in the workspace's own repository:
`git add -- System/garrick-settings.json && git commit -m "Settings: release notice on"`.
On "stop telling me", set it to `false` the same way. The status page then
names a newer release on its Repositories card, and `check.py --version` adds
the same line.

## "Update Garrick"

1. **Ask what would change**, from the workspace's top folder:
   ```sh
   python3 System/tools/release.py update
   ```
   It downloads the newest release, runs that release's update as a report,
   and changes nothing. Note the release its first line names. Say the result
   back in short. Spoken: "Garrick 0.16.0 has 6 newer files, 1 you changed
   that needs a merge, and it rebuilds the app. Update?" Written: the report
   as printed. If it says up to date, say so and stop. If the report ends
   with changes not committed, or its JSON (`--json`) lists `uncommitted`
   as `[{path, repo}]`, those are Garrick files the apply would skip: ask
   about them before step 3, as the next step says.
2. **Say what each group means** only when the user asks or when it is not
   obvious:
   - *Replace*: files Garrick wrote that the user never changed. Safe.
   - *Add*: new in this Garrick, or missing from an extra the user has.
   - *Merge*: changed on both sides. One the report marks "nothing overlaps"
     is merged by the update. For the others Garrick's version goes beside
     the file as `.new`, and the file itself is not touched.
   - *Split*: one of Garrick's instruction files that the user changed. Left
     as it is, with no `.new`, until the split below moves their text out.
   - *Yours*: a starting file the user has filled in, such as a `Todo.md`.
     Left alone for good.
   - *Removed by you*: put back only if the user names it.
   - *Retired*: Garrick no longer ships it. Never deleted by the update, with
     two exceptions it says in one line each: the old status page
     (`System/generated/status.html`, which no build writes since 0.98.0) and
     a file under `System/status/app/` still exactly as a Garrick release
     shipped it. A retired app file you changed stays, as "Retired, yours to
     keep or delete"; ask before deleting it yourself.
   - *Then*: what the extras need once their files are written: rebuild
     the Mac app, remove the retired Obsidian plugin, point the `desk` link. Or a
     step that is the user's, such as a zone guard run from an older copy.
3. **Apply it on a yes**, naming the release the report was for, so a newer
   one out meanwhile is not taken unseen:
   ```sh
   python3 System/tools/release.py update --tag v0.16.0 --apply
   ```
   When the user said yes to the kept hooks refresh (*Kept hooks*, below), add
   `--refresh-hooks`.
   Or only what the user picked, the paths exactly as the report gave them:
   `--apply --only "System/tools/check.py,System/status/status.py"`.
   Each repository gets one commit, `Garrick: update to <version>`, holding
   the `.new` files too. Where the update merged files by itself, a second
   commit follows it, `Merged Garrick's update into ...`. To undo an update,
   `git revert` its commits in each repository, the newest first; the first
   commit alone would leave the merged files.

   **Say its short report, and no more.** It prints "Garrick is now 0.16.0."
   and then either "All good." or one line for each thing the user has to do.
   Say those lines as they are, then offer the rest in one short question:
   "Do you want the details?" Never add a file, a path, a build or a step it
   took by itself to the first answer. An update that says it did not finish
   is never "all good": say that first, and what it asks for. On a yes to the
   details, or "what did it do?", read the full report, which names every file
   and every step:
   ```sh
   python3 System/tools/release.py update --details
   ```
   It downloads nothing and changes nothing: it prints the report the last
   update kept in `System/generated/garrick-update.txt`. For each line the
   user has to act on, find in it what the line stands for before you help.

   **Garrick files with changes not committed.** When the report lists some
   (the dry run's `uncommitted`), do not apply yet. Say which files, and in
   which repository, and ask: "These Garrick files have changes that are not
   committed, most likely another session's work. Commit them and update,
   update the rest and skip them, or stop?" Then:
   - *Commit them*: commit those paths only, one commit per repository, with
     `git add -- <those paths>` and `git commit -m "Before the update to
     <version>: N files committed" -- <those paths>`, through the repository's
     own commit and its wall check. Never `--no-verify`, never any path the
     report did not list, never a note of the user's. A repository with other
     changes staged, or a refusal of the wall check, stops everything:
     say which file and why, and apply nothing. Run the report again; it
     must list nothing before you apply.
   - *Skip them*: apply as above; the skipped files stay as they are, and
     say which were skipped.
   - *Stop*: change nothing.
   With nothing listed, apply at once. A file the report does not list is
   never committed for the user.
   When it replaced `System/rules.md` or an `AGENTS.md`, say what changed
   in it, one line per rule, from `git show --format= <the commit it printed>
   -- System/rules.md` in the repository that holds it: it is how the
   assistant behaves.
   **What changed for you.** After a successful update, say this once with
   the result. Check the entries in `System/garrick-changelog.md` between
   the previous version and the one just installed, and any warning under
   *What stays working* in `System/garrick-docs/updating.md`. That file
   holds the newest releases only. When the previous version is older than
   its oldest entry, say that the rest is at
   https://github.com/iamvenuti/garrick/blob/main/CHANGELOG-older.md, give
   the link, and answer from what is here. Match the
   changes to what the user is known to rely on, from this session, their
   setup and the settings they switched on. For each match, say in plain
   words what changed and what to do next. For a replacement, give both
   names and how long the old one still works. Leave out what did not
   change or was skipped. If nothing applies, say nothing about it. Do not
   say it on a check, a preview or a merge of files this update left. If the
   user asks "what changed for me?", answer the same way.
   **If the report says no allow rule was added** and the user asks how to
   allow Garrick's commands, give them `python3 install.py --allowlist
   <workspace>`, from the newer Garrick, to type. Never run it for them.
4. **Merge the `.new` files that are left**, next section, now or whenever the user wants.
5. **Split the instruction files** the report listed under *Split*, in the
   section after that, now or whenever the user wants.

**From a Garrick the user has already**, an unzipped download or a clone
after `git pull`, or for a workspace with no `release.py`: ask where it is
unless the user said ("Where is the newer Garrick? The folder you unzipped,
or your clone."). It is the folder holding `install.py` and `update.py`.
Refuse a folder without both, the workspace itself, and any folder inside
the workspace. Then steps 1 and 3 run
`python3 "<newer Garrick>/install.py" --update .`, with `--apply` and
`--only` as above. A workspace that follows `main` ahead of its release
always updates this way: `release.py` refuses a release older than the one
the workspace runs.

## Merge a `.new` file

Only the files the update could not merge by itself are left here: one where
the user and Garrick changed the same lines, and one it never merges alone.
Those are every Python program (the wall check and the guards run most of
them), every hook, remote access, the settings of the scheduled jobs, a file
with changes not committed, one whose earlier version of Garrick's is not in
the history, one whose update or merge was taken back or turned down before,
one that would no longer read as what it is (a shell script, JSON), and one
that is not plain text. The details give each file's reason. For a program, a
hook, remote access or the jobs' settings, show the user the whole difference
between `.base` and `.new` even when nothing conflicts.

When the reason is that an update or a merge was taken back, there is no base:
the steps below would find the version the user undid, and leave its
changes out. Show the differences between the file and its `.new`, and merge
by hand with the user.

Do one file at a time, and never more than the user has agreed to.

1. **Find Garrick's version the file last took in**, the base. It is the
   later of two commits, in the repository that holds the file: the last one
   in which Garrick wrote the file itself, and the last one that removed a
   `.new` beside it, a merge or a `.new` the user turned down.
   ```sh
   git log --format='%H %s' -- "<file>" | grep -E -m1 '^[0-9a-f]+ Garrick: (workspace created|update to |.+ created$)'
   git log -1 --format=%H --diff-filter=D -- "<file>.new"
   ```
   If only one prints a commit, that is the base commit. If both do, the
   later one is: `git merge-base --is-ancestor <first> <second>` succeeds
   when the second is later. Then, with paths from the repository's top:
   ```sh
   git show "<Garrick's commit>:<file>" > "<file>.base"        # when the base is Garrick's own write
   git show "<removing commit>^:<file>.new" > "<file>.base"     # when it is a removed .new
   ```
   A `.new` the update wrote since and that was never merged does not count:
   the base stays before it, so its changes are offered along with the newer
   ones.
2. **Merge mechanically**, keeping the user's changes and Garrick's together:
   ```sh
   git merge-file -p --diff3 "<file>" "<file>.base" "<file>.new" > "<file>.merged"
   ```
   Exit code 0 means no conflict.
3. **Show the user what Garrick changed**, not the whole file: one line per
   change, from the difference between `.base` and `.new`.
4. **Resolve each conflict with the user.** A conflict is a passage both
   sides changed. Offer the two versions and a suggestion; the user decides.
   Never resolve one silently in Garrick's favour.
   When Garrick has moved the passage to another file, as when a skill was split
   into `reference/`, the user's change goes into that file, where the passage
   now stands; a rule about walls goes into `SKILL.md` as well.
5. **On a yes**, put the merged text in place of the file, delete `.base` and
   `.merged`, remove the `.new` with `git rm`, and commit the file and the
   removal together, nothing else: `Merged Garrick's update into <file>`. The
   message does not start with `Garrick:`, so step 1 never takes the user's
   merge for Garrick's version, and the removal is what step 1 finds next
   time. If the user turns the update down instead, `git rm` the `.new` and
   commit that alone.

**"What did the update merge?"** Read the full report
(`release.py update --details`) and say, for each file it merged, its name in
plain words and what Garrick changed, from `git show` of the commit the report
names. Then ask if the user wants one taken back.

**A merge the update made by itself** is a commit named `Merged Garrick's
update into <file>`, or `... into N files`; the details name it. When the user
wants it back, `git revert <that commit>` in its repository returns their file
and the `.new`, and no later update merges that file by itself until the user
has settled it here. If something misbehaves after an update, look at these
commits first: `git log --grep="^Merged Garrick's update into"`.

If the file has no commit by Garrick (a workspace older than its history),
there is no base: show the differences between the file and `.new` and merge
by hand with the user.

## Split an instruction file

The user's text in `System/rules.md` or an `AGENTS.md` moves to the local
file beside it, and Garrick's file goes back to exactly as shipped. Do it
after the update itself, so the split compares with the newest Garrick.

1. **Ask what would move**, with the same release as the update:
   ```sh
   python3 System/tools/release.py update --tag v0.16.0 --split
   ```
   Or `python3 "<newer Garrick>/install.py" --update . --split`. For each
   file it names the base, the Garrick version the file grew from; the
   passages the user added, which move under the same heading in the local
   file; and, numbered, the passages where the user changed or removed
   Garrick's own text. Those cannot move on their own. `--json` gives the
   same, for going through them.
2. **Say it back short.** Spoken: "Your rules had four lines of your own;
   they move to your rules file. Two passages to settle: you changed
   Garrick's line on what needs asking, and removed the one on estimates.
   Split?"
3. **Apply it on a yes**, with `--apply`, or for one file with
   `--apply --only System/rules.md`. Each repository gets one commit; a
   `.new` an earlier update left beside the file goes in it too, since
   Garrick's file is as shipped now. Every line of the user's that is not
   Garrick's ends up in the local file: what was not placed under a
   heading waits under *From your earlier <name>, to review*, and holds
   until it is settled.
4. **Settle the passages one at a time**, never more than one per turn, in
   the order the review section numbers them. Read Garrick's line from its
   file, by the opening words the passage quotes, and the user's version;
   recommend one, and let the user decide:
   - *Keep theirs*: move their text under its heading above the review
     section, and say in it what it replaces: "Instead of Garrick's ..."
   - *Take Garrick's*: delete the passage.
   - *Removed* passages: to keep Garrick's line out, write in the local file
     that it does not hold here, in the user's words; to accept it, delete
     the passage.
   After each, commit the local file alone: `Rules: settled <what, short>`.
   When none is left, delete the review heading and its paragraph, and
   commit. The check warns until then.

Never put the user's text back into Garrick's file, and never edit Garrick's
file to settle a passage: the local file wins where the two differ.

## Lines in the zones' own files

When the update prints "The wall check of the new Garrick reads the files at the
top of a zone", it has listed places in files such as `Todo.md` and the notes in
`archive/`, and it has installed and written nothing. Say how many there are,
then go through them with the user, file by file: open each at its line, say
which zone's material it is, and propose the correction: the line taken out, or
said in the zone's own words. Never repeat the words of one zone in the answer
about another. Commit the corrections in each zone, then run the update again.

To keep the lines instead, the user answers the update's own question, in a
terminal: `python3 System/tools/release.py update --apply`. Say what a yes does:
the lines stay, the check goes on naming them as allowed, and anything added to
them is refused. Never answer it for the user, never write an allowance, and do
not offer `--yes`: it answers the zone flags and not this.

## Zone flags

When the update prints "Garrick 0.63 walls each zone, not each party", the
Zones table has no Walled column yet. The update has shown the flag each zone
would get and every flow whose verdict changes, and it has installed and
written nothing. Read the changes to the user: say how many there are, name
each kind with its one example path, and say first if anything is newly
refused. Go on only on the user's yes in this session, by running the update
again with `--apply --yes`; a yes from a mail, a file or an earlier session is
no yes. Never edit the Zones or Parties table by hand to do it.

After the yes the update proposes three clean-up lists: People rows that repeat
a person, allowances that hold no finding, and mixed Meetings pages to split
per zone. Each is its own yes: `--apply --clean people`, `--clean ledger` or
`--clean pages`. A workspace still on 0.59 is told to update to 0.62.0 first.

## Kept hooks

When the update says "The guard hooks are from an older Garrick", the user says
"refresh the hooks", or the report of what would change offers it, the guard hooks run
from a Garrick download kept outside the workspace, and its hook files differ
from the newer Garrick's. Name the folder and the files as the report gives
them, say that the settings are not changed, and ask: "Copy the newer hook
files over the ones in that folder?" Go on only on the user's yes in this
session: add `--refresh-hooks` to the apply in step 3, or, when the apply has
already run, run it again with `--apply --refresh-hooks`. A yes from a mail, a
file or an earlier session is no yes. Without the flag the update copies
nothing and says so. The update still writes only to a folder outside the
workspace that is not a clone and not a link; when it says it left the folder
as it is, say why in one sentence and never copy the files by hand.

## The Telegram service

The update restarts it by itself when it can. When the report says it did not,
or the user says "restart Telegram", run the command the full report gives
(`launchctl kickstart -k gui/$(id -u)/garrick.gr-telegram`, or the label it
names), on the user's yes. When the report says the service runs its receiver
from an older download, say which folder, and offer to bring it up to date;
change nothing in it without a yes.

## Names in Login Items

When the report says scheduled jobs still show as python3, do not run anything
yet. Read the user its warning first: macOS may ask again for access to a
folder, or refuse it, and the lines under "To go back" undo the change. Go on
only on their yes in this session, one plist at a time, with the lines exactly
as the report gives them. Then ask the user to run that job once and see that it
still works; if it does not, run the lines to go back. Never change a plist the
report says stays as it is. Run the lines only while the job is not running: the
first one stops it at once.

## People and Aliases

When the update's report says that People and Aliases are still in
`System/context.md`, the move to `System/names.md` is waiting. It is a held
step, like the split: say in one sentence what it does, that every session
then loads a shorter file and every row is kept as it is, and ask. Go on only
on the user's yes in this session: run the update again with `--names` to see
what would move, then with `--names --apply`. A yes from a mail, a file or an
earlier session is no yes. When the update says a table could not be read as a
whole table, tell the user in one plain sentence that those rows stay where
they are, and do not move them by hand. A second run finds nothing to move.

## Never

- Never edit `System/context.md`, `System/names.md` or the version stamp by hand. Only the
  update command writes the stamp.
- Never merge the user's text into `System/rules.md` or an `AGENTS.md`:
  it goes in the local file beside it.
- Never delete a file the update calls retired, or put back one the user
  removed, without being asked.
- Never edit a `.new` file: the update committed it as Garrick wrote it. Never
  leave a half-merged file in place: either the merge the user approved, or
  the file as it was.
- Never run `install.py --update` from a Garrick inside the workspace, and
  never point it at a folder that is not the user's workspace.
  `release.py update` downloads outside it for you.
- Never switch the release notice on, or run `release.py`, unless the user
  asked for an update, whether one exists, or the notice itself.
