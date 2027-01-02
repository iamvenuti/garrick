# Updating Garrick

Your workspace is a copy of Garrick, made on the day you installed it. A newer Garrick doesn't reach it on its own. You bring it in, and nothing you changed is lost on the way.

## The short version

From your workspace's folder:

```sh
python3 System/tools/release.py update            # download the newest release; say what would change
python3 System/tools/release.py update --apply    # do it
python3 System/tools/release.py update --apply --yes    # and answer yes to the zone-flags step, when one waits
python3 System/tools/release.py update --apply --clean people    # and answer yes to one clean-up list after it
python3 System/tools/release.py update --apply --refresh-hooks    # and answer yes to refreshing the kept hooks folder
python3 System/tools/release.py update --details          # read the full report of the last update again
```

When it is done, an update says "Garrick is now 0.105.0." and then one line for each thing left for you, or "All good." Every file it wrote and every step it took is in the full report. Your assistant offers it, the app has it under *Details*, and `--details` prints it: with `--apply` straight after the short report, and without it from `System/generated/garrick-update.txt`, where the last one is kept. The app's *Settings*, *About*, has it whole too, as *Full report of the last update*, also after a restart. An update that did not finish says so first and prints the full report at once.

Or ask your assistant: "update Garrick". It runs the same command, tells you what would change, and changes it when you say yes.

On a Mac whose `python3` comes from python.org, run it as `/usr/bin/python3 System/tools/release.py update`: python.org's Python has no certificates until you run *Install Certificates.command* in its folder under `/Applications`. Without them, `release.py` fetches through `curl` instead and says so; if `curl` fails too, it tells you which of the two to do.

`release.py update` asks GitHub for the newest release, downloads it into a temporary folder outside your workspace, and runs that release's own update on your workspace. The temporary folder is removed afterwards. When the workspace already runs the newest release, it says so and downloads nothing. `--tag v0.16.0` takes a release other than the newest, but never one older than the workspace runs: that would take your files back. A workspace that follows `main` ahead of its release is updated from `main` by hand, below.

To do the same by hand, get the newer Garrick yourself: download [garrick.zip](https://github.com/iamvenuti/garrick/releases/latest/download/garrick.zip) from the latest release and unzip it, or `git pull` in your clone. Keep it outside your workspace: an update refuses to run from a Garrick inside the workspace it would update. Then, from your workspace's folder:

```sh
python3 ~/Downloads/garrick/install.py --update .            # what would change; changes nothing
python3 ~/Downloads/garrick/install.py --update . --apply    # do it
```

A workspace from before `release.py` has to take that way once.

## What stays working

If you use a command in a script, you need time to change it. When Garrick is going to remove or change a command or flag, the old form keeps working for at least one full release, and a warning here says what to use instead. The same promise covers the frontmatter keys Garrick's tools read, the phrases that start a skill, the fields in Recall results and the remote tools.

The list in `tests/public_surface.json` names what this covers. Each change to Garrick is checked against it, and a change to an item on the list is accepted only when the release before it carried a warning, with a test that the old form still works.

After an update, your assistant tells you once what changed for you. If a command you use has a new name, for example, you hear both names and when to switch.

## Being told a newer Garrick is out

Off until you switch it on, because it is the only call Garrick makes on its own. The easiest way is *Settings* in the [Garrick app](app/settings.md#settings): under *About*, set *Check for updates* to *Daily* or *Weekly*. That writes two keys to `System/garrick-settings.json`; you can write them yourself and commit the file:

```json
{"release-notice": true, "release-notice-every": 7}
```

`release-notice-every` is the days between checks, 1 or 7. A file without it means one day, so a workspace that switched the notice on before this key existed sees no change. The `setup` skill also offers the notice once.

Then the check runs when it is due, from two places. Each time the [Garrick app](app/overview.md) runs its duties, at its launch, at *Refresh* and once an hour, it starts `release.py latest --background` in a process of its own without waiting for it, and the nightly job of the [scheduled jobs](extras/scheduled-jobs.md) extra runs the same command, so a Mac where the app is not opened that week still checks. Either asks GitHub only when the last question is older than the cadence. When the answer names a newer release, the *Repositories* card says so from the next build on, and the Status tab carries a dot: "Garrick 0.16.0 is out; this workspace runs 0.15.2", with the command that updates, and the line links to that release's notes. The Mac also shows one notification, "Garrick 0.16.0 is out; this workspace runs 0.15.2", if *a newer Garrick is out* is ticked under *Notifications*. It is sent once for each release: the tag last notified is kept with the answer, so the same release does not notify again next week. Quiet hours hold it until the morning. `python3 System/tools/check.py --version` adds the same line. Neither asks GitHub itself: they read the last answer, kept in `System/generated/garrick-release.json`, which is never committed. Without the Garrick app, run `python3 System/tools/release.py latest` when you want to know; it asks at most once a day, or now with `--now`.

**A scheduled check never updates.** It runs with nobody to ask, and an update runs downloaded code that can change the files every later session reads as instructions. So the check tells you, and only you update: with *Check for updates* in *Settings*, or by asking your assistant, or with `release.py update`.

### Check for updates

*Settings*, *About*, has one *Check for updates* row: the schedule, a *Check now* button, and the last answer in small text. A click on *Check now* is your consent for one request: it asks GitHub now (`release.py latest --now`), whether or not the notice is on.

- **Nothing newer.** The line under the button says "Garrick 0.58.0 is the newest release, and this workspace runs 0.58.0", and when it asked. Nothing is changed.
- **A newer release.** Nothing is applied yet: the click was your consent to ask, not to update. The line says "Garrick 0.59.0 is out; this workspace runs 0.58.0", with a link to the release notes and two buttons. *Update now* runs the update (`release.py update --apply`), with a progress line while it runs. *Not now* changes nothing and stores nothing; the next check, or a reload, offers the same choice again. After *Update now* the section says "Garrick is now 0.59.0." and then only what is left for you, one line each, or "All good." Two of those lines have a button: *Restart*, when the older app still runs, and *Update the hooks*, when your guard hooks are still from an older Garrick. *Details*, closed until you open it, holds the rest: how many files were replaced and added, each file it merged, each one written as `.new` and why, each instruction file under *Split*, each file skipped, each step after the files, and the commits.
- **A Garrick file has changes not committed.** Several assistant sessions often work in one workspace, so a file Garrick ships can be mid-edit when you press *Update now*. The update then waits: nothing is applied, and the section lists the files by path and repository, with three buttons. *Commit these and update* makes one commit per repository of those files only, "Before the update to 0.66.0: 2 files committed", through the repository's own commit and its wall check, and then applies. If the wall check refuses, nothing is applied, the section says which file and why, and the file stays as it was. Nothing else is staged and `--no-verify` is never used. *Update the rest* applies now and skips those files, and the report names them. *Cancel* changes nothing. A note of yours is never in the list and never committed. With no such file, *Update now* applies at once.
- **The question fails**, because you are offline, rate-limited or without certificates: one line says why, nothing turns red, and the update never starts on a failed or partial answer.
- **The update stops on an error**, because the workspace check finds one in the files it wrote: the version stamp is not moved, and the section says that `git revert` of the update's commits in each repository, the newest first, undoes it.
- **A workspace that is not older than the newest release is never updated by the button.** The comparison is by version number, not by text. A workspace built from a clone or from `main` after its release, or one whose release cannot be read from `System/garrick-changelog.md`, counts as not older, and the line says what it runs and what the newest release is.

What goes over the wire is one HTTPS request: a GET to `api.github.com/repos/iamvenuti/garrick/releases/latest`, with a User-Agent header that says `Garrick/` and the release your workspace runs, such as `Garrick/0.15.2`. Nothing about your workspace is sent: no file, name, path or setting. GitHub sees the request come from your address, as it does any web page you open. If the request fails, because you are offline or GitHub is slow, nothing shows and nothing turns red; it asks again the next day.

The release your workspace runs is the newest one named in `System/garrick-changelog.md`, the copy of the newest release notes that the installer put there and each update replaces ([older ones](https://github.com/iamvenuti/garrick/blob/main/CHANGELOG-older.md)). A workspace that follows `main` ahead of a release is told only of a later one.

A fork can ask its own repository instead: add `"release-repository": "<owner>/<name>"` to the same file. `release.py update` then downloads from there too.

### Whose code you run

`release.py update` downloads the source archive GitHub makes for the release's tag, from the same repository the release notice asks, and runs that release's `install.py --update`. That is the code you would get by downloading the ZIP from the Releases page yourself: you trust it as much as you trusted the copy you installed from. Without `--apply` it writes nothing: it reports what it would change, and you read the report before you run it again with `--apply`. The archive is unpacked into a temporary folder outside the workspace, refused if any path in it would land outside that folder or is a link, and removed when the update ends.

## What it does with each file

When Garrick installed your workspace it recorded a fingerprint of every file it wrote, in `System/garrick-version.json`. The update compares each file with that fingerprint, with every earlier Garrick release, and with the newer version, and puts it in one of these groups:

| Group | What it is | What `--apply` does |
|---|---|---|
| Replace | A file still exactly as some Garrick wrote it, with a newer version | Replaces it |
| Add | A file new in this Garrick | Adds it |
| Merge | A file you changed that Garrick has changed too | Writes Garrick's version beside it as `<name>.new` and commits it. Where your changes and Garrick's do not touch, a second commit merges them and removes the `.new`. Otherwise yours is not touched |
| Split | One of Garrick's instruction files, `System/rules.md` or an `AGENTS.md`, that you changed | Nothing, and no `.new`. Your text belongs in the local file beside it: `--split` moves it there, below |
| Yours | A starting file you have filled in since, such as a zone's `Todo.md` or a wiki's log | Nothing, now or later |
| Removed by you | A file Garrick still ships that you deleted | Nothing, unless you name it with `--only` |
| Retired | A file Garrick no longer ships | Nothing. Delete it yourself if you want it gone. The one exception is the old `System/status/fonts/` folder: the update removes it when it holds only the files Garrick shipped, by name and content, and leaves it, saying so, when it holds anything else |

A file you changed that Garrick hasn't changed stays as you left it and isn't listed, unless it is one of Garrick's instruction files. `System/context.md` and `System/names.md`, your own answers, are never read or written but for the steps under [Zone flags](#zone-flags) and [People and Aliases](#people-and-aliases), and neither is a local file beside an instruction file, such as `System/rules.local.md`.

### The wall check in your repositories

After `--apply` writes the files, the update installs the wall check in every repository that lacks it: each zone, `Wikis/` and each repository inside a project, with the four hooks `check.py --install-hooks` writes. You are not asked. A hook of your own in the place of one of Garrick's is never replaced; the update names it, and the Context card asks what to do about it. A git worktree inside a zone uses the hooks of its main repository, so it needs none of its own. When those hooks do not run this workspace's wall check, nothing checks a commit made in the worktree, and the update says so in one line: "A copy of a repository has no wall check." That is so for most main repositories outside the workspace: move the repository into a project here and update again. It is also so for one in the workspace with a commit hook of your own in the check's place: the check has to go into that hook. A dry run, a report-only run, and an update that waits for your yes, on lines in your zones or on the zone flags, install nothing. When `check.py` itself waits, because a file it works with is not in the workspace, the hooks run the `check.py` you have, and a repository that lacks the wall check still gets it from that one.

## The wall check finds lines in your zones

The wall check reads the files of a zone that are in no project, such as `Todo.md` and the notes in `archive/` ([which files](reference/wall-check.md#which-files-does-it-read)). An update that brings this check runs it over the workspace first, before it writes or commits anything, and lists each place that it refuses and the workspace's own check does not, notes of projects included. It says nothing when it finds nothing.

When it finds something, it lists each file with its line and the file the material comes from, never the words, and installs nothing. You have two ways on:

- **Correct the lines**, commit, and update again. Your assistant can do it with you.
- **Keep them as they are.** Run `python3 System/tools/release.py update --apply` in a terminal, and answer yes. The update then installs, and records each place as one you let through, so your list goes on working. The full check still names those in the zone's own files, as *allowed*, and anything you add to them is refused.

The question is asked only at a terminal. `--yes` answers the zone flags below and not this, and `--only` installs nothing while the list stands. The Mac app shows how many there are, the first of them, and the command that lists them all. A check that did not finish stops the update, with your workspace as it was.

## Zone flags

Garrick 0.63.0 walls each zone, not each party. A workspace that took 0.60.0 to 0.62.0 keeps a flag on each party and a party and a default on each zone; one step turns them into one flag on each zone, **Walled**, in the Zones table. A workspace still on 0.59 or older updates to 0.62.0 first, and the update says so.

> Each zone is either **walled** or **open**. What is in a walled zone stays in that zone; what is in an open zone may go anywhere. Knowledge and System reach every zone, and a conversation that touches two walled zones is split before it is filed.

The step runs before the update installs anything, and shows you before it writes:

1. It proposes each zone's flag: walled when the zone's party is walled or its default for new parties is walled, open otherwise.
2. It prints what that changes. It runs the workspace's own check (the rule in force) and the new check over every record and every project, and prints each refusal the zone rule releases, grouped as *inside one zone*, *name only* and *other*. Anything the zone rule refuses that the old rule passed comes first, as *newly refused*. It also lists the Meetings entity and people pages whose sources sit in two walled zones. The two checks' findings are matched by file, kind and source file, never by wording, so a refusal both rules make is not printed as new when the words of its message changed; wording the zone rule finds again in a file of the same zone counts as *inside one zone*; a finding counts as *inside one zone* only when every link, path, Obsidian address or wiki name it holds resolves to exactly one file and all of them are in its own zone, and a finding made under two party tags is printed once.
3. It installs and writes only on your yes. `--apply --yes` answers for a scripted update, and at a terminal it asks. A run with nobody to answer prints the changes and stops: the workspace is left as it was, and the rule in force keeps deciding. On a yes it writes the Walled column, takes the *Party* and *New parties* columns off the Zones table and the *Walled* column off the Parties table, and then installs.

`party:` on hubs, threads and Meetings pages is left as it is: it stays as an optional index.

After the yes it proposes three clean-up lists, each on its own yes: People rows that repeat a person under a second party, allowances in the ledger whose finding no longer exists, and each mixed Meetings page, split per zone, page by page. At a terminal it asks about each. Without one, answer with `python3 System/tools/release.py update --apply --clean people`, `--clean ledger` or `--clean pages`. A page with a block that cites no source, or sources of two zones, is left for hand work. A second run of the update finds nothing to do.

## People and Aliases

[`System/context.md`](concepts.md#systemcontextmd) is loaded into every session, and in a workspace used for a few months most of it is the People and Aliases tables. A session needs only the rows for the names its prompt holds, so Garrick keeps those two tables in [`System/names.md`](concepts.md#systemnamesmd), with the same columns, and reads them from there. A new workspace starts that way.

A workspace from before has them in `System/context.md`. It reads as it did, and the update's report says the move is waiting. The move happens once, only on your yes:

```
python3 install.py --update ~/Garrick --names            say what would move; changes nothing
python3 install.py --update ~/Garrick --names --apply    do it
```

It moves each of the two sections as it stands, every line byte for byte except a short row, which is padded, writes `System/names.md`, and leaves a pointer line in `System/context.md`, in one commit that `git revert` undoes. It moves them only when both are whole: each a section with one table in it, and no row with more cells than its header. A row with fewer cells, such as an older row from before the Learned column, is read as Markdown shows it, with its last cells empty, and `System/names.md` gets it with those cells written out, so every row there has the header's number of cells. A row with more cells than the header, which can mean a `|` that is not escaped, stops the move, and the update names the table, the line and the two counts, never the row. Anything else it cannot read stays in `System/context.md`, and the update says so in one sentence. When `System/names.md` already has a People or Aliases section, nothing moves and both files are read together. A second run finds nothing to move. `check.py` warns when `System/context.md` goes past 8,000 characters and names the section that grew.

## Your rules, and Garrick's

`System/rules.md` and every `AGENTS.md`, at the root, in each zone and in each wiki, are Garrick's. An update replaces them as it replaces Garrick's code, and the `update` skill tells you what changed in the rules, one line per rule. Your own rules and routing go in the local file beside each, which no update writes:

| Garrick's | Yours |
|---|---|
| `System/rules.md` | `System/rules.local.md`, which the installer starts with a heading and no rules |
| `AGENTS.md`, in the root, a zone or a wiki | `AGENTS.local.md` beside it, made when you first need it |

Each of Garrick's files says near its top to read the local one next. The local one adds to it, and wins where the two differ: to change one of Garrick's rules, write your own under the same heading in `rules.local.md`. Say "add a rule" and the `setup` skill writes it there for you.

Garrick's files leave the local ones to be read by instruction, as they leave `System/rules.md` itself: the root `AGENTS.md`, which both assistants load on their own, names both, and so does each zone's and wiki's `AGENTS.md`, for an assistant that stops at a repository's edge. [Claude Code and Codex](harnesses.md#your-own-instructions-beside-garricks) says why, and what has been tested.

### Your own ignore lines

A `.gitignore` cannot have a local file beside it, so Garrick's lines in each one it writes, at the root, in `Wikis/`, in each zone and in the zone template, sit between two markers:

```
# >>> Garrick manages the lines below; an update replaces them
...
# <<< Garrick
```

Put your own lines anywhere outside the markers. An update replaces what is between them, never reads the rest, and never leaves a `.new` for the file. A `.gitignore` from before the markers gets the block at the top on its next update, with every line of yours after it; a line exactly like one of Garrick's is dropped, since the block now holds it. `check.py` warns when the lines between the markers differ from Garrick's, since the next update would put Garrick's back.

### Moving your text out

A workspace from before the split, or one whose instruction file you edited since, has your text mixed into Garrick's. The update lists such a file under *Split* and leaves it as it is. Then:

```sh
python3 System/tools/release.py update --split            # what would move; changes nothing
python3 System/tools/release.py update --split --apply    # do it
```

Or, from a newer Garrick you downloaded, `python3 <the newer Garrick>/install.py --update . --split`, with `--apply` and `--only` as for an update. Or say "split my rules".

For each file it finds the Garrick version your file grew from in its git history, or in the history of a `.new` beside it, and compares the three. Then:

- Garrick's file is written as this Garrick ships it. A change Garrick made since, to a passage you left alone, is simply taken.
- A passage you added moves into the local file, under the heading it sat under, which is added when the local file lacks it.
- A passage where you changed or removed Garrick's own text cannot move on its own. The report lists each one, numbered, with both wordings, for you to settle one at a time. Your wording goes into the local file under *From your earlier rules.md, to review* (or *AGENTS.md*), where it still holds until you settle it, and Garrick's is named there by its opening words. Keep yours, take Garrick's or write it afresh; the `update` skill goes through them with you. `check.py` warns until that section is gone.

Nothing you wrote is lost: every line of your file that is not Garrick's ends up in the local file, and one that cannot be placed under a heading goes under the review heading as it is. A fenced code block counts as one passage: it moves whole, and a block you changed is settled whole, its fences included. When no Garrick version is in the file's history, as in a workspace laid out before it took Garrick's files, all that differs from this Garrick's counts as yours, and the report says so. A `.new` an earlier update left beside the file is removed in the same commit, since Garrick's file is as shipped now. Each repository gets one commit, which `git revert` undoes.

## Links that open Obsidian

Notes written by an earlier Garrick may hold links that open Obsidian, whatever app you chose. After it installs the files, the update counts the lines of your live notes that write one, and says how many can be written as links to the file itself. It asks once. On a yes it runs the same fix as [nurture](reference/nurture.md): it rewrites only the links that lead to exactly one file, commits each repository through its wall check, and leaves the others as they are and names them. On a no it changes no note and says that nurture can do it later. With nobody to ask, such as an update run without a terminal, it only counts and keeps no answer, so the next update asks. A wiki's `raw/`, an `archive/` folder, and a project's `Sources/` and `Deliverables/` are never touched. A yes or a no is kept in the version stamp, and the question is never asked again. `--rewrite-links`, with `--apply`, gives the yes. A run with `--json` asks nothing and keeps nothing.

## Extras

The extras that live in your workspace are updated with the rest, when they are there:

| Extra | In your workspace |
|---|---|
| [The Garrick app](app/overview.md), its Mac app | `System/status/` |
| [Scheduled jobs](extras/scheduled-jobs.md) | `System/jobs/` |
| [desk, for cmux](extras/cmux.md) | `System/cmux/`, and its skill in `System/skills/desk/` |

An extra counts as installed when one of its folders is there. Its files go through the same groups as the rest: one you have not changed is replaced, one you changed gets a `.new` beside it, and a file the extra has gained is added. The report names the extras it found.

After the files, the update does what an extra needs next, and the report lists each step before you apply:

- **The Mac app.** When the app's code changed, it builds `Garrick.app` again with `System/status/app/make-app.sh`, in the folder it is in now and with the flags you built it with, which the app keeps in its own settings. On a Mac, and only for an app built for this workspace. If you changed the app's code yourself, it says to merge the `.new` first and rebuild by hand. When that Garrick.app is open, the update asks it to quit as its last step, and opens the new one; its window comes back as it does when Garrick opens at login. An app that is not open is not opened. The app stays open while a question is open in the Ask window, while a dialog is open, while it is still saving a change, while a field holds words you typed, and when you started the update from the app's own Settings. It is asked once and never forced. The report then says what to do: "Quit Garrick and open it again to run" the new release, or, for an app that was asked and had not closed after 20 seconds, to open it again once it has closed. *Settings*, *About*, tells you the older app is still running and offers *Restart*. A workspace older than 0.96.0 is told, in one line, that the choices made in the old status page (the theme, the layout, the graph's zone, the way to open work, which apps are on) were not carried over and are set again in Garrick.app.
- **Remote access.** When the files of [remote access](extras/remote-access.md) changed and its service is running for this workspace, the update starts the service again on the new files. If the new files need newer service software, that is set up first, in the background, and the service starts again when it is done. A service that is paused or off stays so. When the service does not start again, the update still finishes, and the report says to choose *Turn off*, then *Turn on*.
- **Telegram.** When a file that the [Telegram service](extras/telegram.md) loads changed, and the service is running for this workspace, the update restarts it. It waits first for a request that is queued or running, for at most five minutes. A service that is off or not installed stays so. When it cannot be restarted, the report says so and gives the command.
- **Names in Login Items.** Jobs that are already loaded show as *python3*. The update edits no plist: its full report offers the change to [Garrick's names](extras/scheduled-jobs.md#the-names-in-login-items), with the lines to go back, and warns first that macOS may ask again for access to a folder or refuse it.
- **The old status page goes.** No build writes `System/generated/status.html` since 0.98.0: the Mac app draws every tab itself. The first update to 0.98.0 or later deletes the page a build left, with its two small files (`.settle` and `.generation`), and says so in one line. It keeps `status.flags.json`, where a `--no-graph` or `--no-cmux` you chose stays. It builds no page.
- **Retired app files go.** A file under `System/status/app/` that this Garrick no longer ships is deleted when it is exactly as a Garrick release shipped it, and the report says so in one line. One you changed stays, listed as *Retired, yours to keep or delete*.
- **The Obsidian plugin is gone.** The Mac app is the page's only host. In every vault inside the workspace that has `.obsidian/plugins/garrick-status/` holding Garrick's `main.js` and `manifest.json` unchanged, the update deletes the folder, takes `garrick-status` out of that vault's `community-plugins.json`, and says so. A copy you changed yourself is left as it is, and named.
- **The desk command.** When `desk` on your PATH is a link to a `desk.py` somewhere else, such as an older download, it points the link at the workspace's `System/cmux/desk.py`, which the update keeps current.
- **Scheduled jobs under their old names.** Your launchd plists in `~/Library/LaunchAgents` are yours, so the update never changes them. When one runs a job of Garrick's for this workspace under the name it had before 0.49.0, such as `nurture` or `backup`, the report names the plist and prints the commands that unload it, rename it and load it again, for you to run in Terminal. Each is safe to run again, and a plist left part way through is reported again with what is left. Until you do, it keeps working as it is. See [Garrick's jobs and yours](extras/scheduled-jobs.md).

The [zone guard](../extras/hooks/README.md) and the [Garrick band](../extras/mods/README.md) run from a Garrick you keep outside the workspace. When your assistant's settings point at a copy that differs from the newer Garrick's, the report says which. For a band that is an unchanged release download, or a copy of `main` taken just after a release, the update lists a step that downloads the release the workspace now runs, moves the old copy beside itself with its commit in the name, and puts the new one in its place; it never deletes the old one. The copy that an install keeps in your Library's `Application Support/Garrick` folder is replaced the same way. There, an older copy that an earlier update put aside is removed once every file in it is the release it names. Only names and contents are compared, so a changed permission alone does not keep a copy. One with a change, an added file or a missing file stays, and so does one the update cannot compare; the report names it and says why. For a clone or a copy you changed, the report gives the command: `git -C <folder> pull`, or a new download and the new path in `~/.claude/settings.json`. For the hooks, when your settings name a kept download's `extras/hooks/` folder whose files differ from the newer Garrick's, the report says which guard runs from it and lists one step: on your yes, given with `--apply --refresh-hooks`, it copies Garrick's own hook files over that folder, naming each one. When you update through your assistant, it names the folder and the files and asks you in the session, and passes the flag only on your yes there; a yes from a mail, a file or an earlier session is no yes. Run at a terminal without the flag, the update asks you there. It copies only `zone_guard.py`, `read_guard.py`, `parked_hint.py`, `waiting_hook.py` and `README.md`, leaves any other file in the folder as it is, and never changes your settings. It writes only to a folder outside the workspace, in your home folder, that is not a clone and not a link; for any other folder the report names it and gives the command to replace it by hand. Without the flag and with nobody to ask, such as a run with `--json` or without a terminal, it copies nothing, says what it would copy and names `--refresh-hooks`. The flag changes nothing without `--apply`. A folder inside the kept copy that the same update replaces needs no step, and the report says nothing of it. *Update the hooks*, in the app's update report, does this step alone, and so does `python3 System/tools/release.py update --tag v<the release you run> --hooks --apply`. The paths in your settings may begin with `$HOME`, `${HOME}` or `~`; the report shows each as the settings write it. The band also says it when it is older than the workspace, in one dim line, and `python3 System/tools/check.py --version` says it too. *Settings*, *About*, says "The Garrick band is older than this Garrick", with the path and the two commits under its "?" and an *Update the band* button. The button downloads the release you already run and does the band's own steps of its update, and nothing else. Its answer says what it did with the band, or why it left it: a clone, or a copy you changed, is never replaced. `python3 System/tools/release.py update --tag v<the release you run> --band --apply` does the same.

On a second computer, which gets the update by sync or `git pull`, the app does that step itself. At launch and at *Refresh*, it runs *Update the band* when the band is older than the workspace, the app's folder, `System/status/app`, is what the last update recorded (a sync that has not finished waits), and another computer ran that update. It tries once for each release on that computer, so a failed download is not tried again at every start. It replaces the install's kept copy only when the copy is still, file for file, the release it names: one you changed by hand, or one Garrick cannot check, is left where it is, and the band's old-version line stays. *Update the band* still moves such a copy aside and replaces it, as an update does. It shows no dialog and no notice, and on one computer nothing changes. To stop the app's own step, turn the band off: ask your assistant to turn the band off. Each update records which computer ran it as a random id in `System/garrick-version.json`; the computer's own id is in `~/.config/garrick/computer-id`, which sync does not carry. For this step the app asks GitHub for no newest release: it downloads the release the workspace runs, once for each release, and for a download of your own also the release that copy names, to compare the two.

The mail fetcher in `extras/fetch/` is not copied into a workspace, so it is not updated either.

To take only some of the changes, name them as the report lists them:

```sh
python3 System/tools/release.py update --apply --only "System/tools/check.py,System/skills/intake/SKILL.md"
```

## Merging a `.new` file

An instruction file of Garrick's never gets one: see [Your rules, and Garrick's](#your-rules-and-garricks).

Most need nothing from you. When none of your changes touches one of Garrick's, the update merges the file itself, in a commit named "Merged Garrick's update into" and the file's name, right after its own. The report's details name each one and the commit. To take a merge back, `git revert` that commit in its repository: your file and the `.new` are as they were, and no later update merges that file by itself until you have settled it.

A `.new` stays when there is something to decide, and the details say why:

- You and Garrick changed the same lines.
- The file is a program (every `.py` file: the wall check and the guards run most of them), a hook, part of remote access, or the settings of the scheduled jobs. You see those merges every time.
- It has changes not committed, a symbolic link stands on the way to it, or it is not plain text.
- The version of Garrick's it came from is not in the history.
- You took back an update or a merge of it, or turned down a version, before. Removing a `.new` in a commit of your own counts as turning it down.
- The merged file would no longer read as a shell script, JSON or a property list, the workspace's check finds an error in it, or the wall check refuses the commit.

A merge can read well and still be wrong, for example when Garrick renames something your own lines use. If a tool misbehaves after an update, `git log --grep="^Merged Garrick's update into"` lists the merges to look at first.

For the ones that stay, say "merge the update" to your assistant. The `update` skill finds the version Garrick wrote before, merges your changes and Garrick's together with git, shows you what Garrick changed, and asks you about any passage you both changed. Until you merge, the check warns that a `.new` file is waiting.

To do it by hand, compare the file with its `.new`, edit the file, then `git rm` the `.new` and commit the two together.

The `.new` is committed, so a `git clean` or a fresh clone keeps it until you merge. Once it is written, the update counts that version as offered. Merge it, take part of it or remove it unread: the next update leaves the file alone, and offers it again only when a newer Garrick changes it again. Commit the removal. After a merge, name the commit "Merged Garrick's update into" and the file's name, as the `update` skill does: the next merge starts from it. Under any other name the removal counts as turned down, and the next version waits for you.

## Undoing it

Each repository the update touched has one commit of its own, `Garrick: update to <version>`, holding only the files the update wrote, `.new` files included. When it merged files by itself, a second commit after it, "Merged Garrick's update into ...", holds those. To undo the update, `git revert` the second one, then the first, in that repository: the files are back as they were, and the `.new` files are gone. One revert undoes only its own commit. Reverting the second alone takes back the merges and brings their `.new` files back. Reverting the first alone leaves the merged files merged.

## What it won't do

- Delete anything.
- Commit changes you haven't committed yourself. If a file it would replace has uncommitted changes, it skips that file and says so.
- Write through a symbolic link, or outside the workspace, except the steps the report names first: the Mac app it rebuilds, the `desk` link it points at the workspace's copy, and the copy of Garrick it keeps for the band.
- Fetch anything itself. `install.py --update` compares two folders on your Mac. `release.py update` is what downloads, and only when you run it.

The version stamp changes last, once everything you picked has been applied and the workspace check finds no error in the files the update wrote. `python3 System/tools/check.py --version` then names the newer Garrick and the one you updated from. Running the update twice changes nothing the second time.
