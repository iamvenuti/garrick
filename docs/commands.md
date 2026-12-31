# Command reference

Your assistant runs these for you: say what you want in your own words. [What you can say](use/say.md) has the phrases. This page lists the commands and says which page holds each subject.

Garrick needs macOS, Python 3.9 or later, git, and Claude Code or Codex.

## Which commands are there?

Run one from the workspace's top folder: `python3 System/tools/<name> --help` gives its options.

<!-- the tools, written by tools/reference_lists.py from the code: run it with --write -->

| Command | What it does |
|---|---|
| `briefing.py` | What changed in a zone's threads over a period |
| `check.py` | Check a Garrick workspace against every rule a machine can check |
| `correct.py` | Stop a wrong value everywhere: "that's wrong, it's Y" |
| `discover.py` | Find the pieces of work in a folder you already keep, read-only |
| `drift.py` | What a project published, and whether the shared copy has drifted from it |
| `example.py` | Put the worked example away, and bring it back |
| `extra_manifest.py` | One manifest per extra: what an extra needs, what it costs, how to tell that it works, and what leaves the machine |
| `extract.py` | The text of a piece of work's Word, PowerPoint and Excel files, for an assistant to read |
| `fade.py` | Graded oblivion: old meetings and reading fade out of working memory, by age, kind and use, into pages that stay where a search can still find them |
| `history.py` | Keep a hub or thread note short by moving its old dated entries to history files |
| `machine.py` | The role of this machine: `solo`, `server` or `roaming` |
| `next_up.py` | One thing worth doing next, ranked by plain rules |
| `notifications.py` | The one way Garrick tells you something |
| `nurture.py` | Context Nurture: every finding the workspace's own checks hold, sorted by what a fix needs, and the mechanical ones applied on one yes |
| `probe.py` | What this Mac has that Garrick can use, for the setup skill |
| `recall.py` | Recall: a local keyword index over the notes, the wikis and past sessions |
| `recover.py` | Work that a session left behind when it ended with no wrap: find it at "open X", and offer a checkpoint |
| `release.py` | Whether a newer Garrick is out, and the update to it in one step |
| `scaffold.py` | Create a zone, a party, a project or a thread in this workspace |
| `server_sign.py` | The home server's sign of life, and what a laptop copy says when it stops |
| `usage.py` | What the Garrick App is used for, from records that already exist |
| `wiki_lint.py` | The part of a wiki's lint a script can do: pages cut off from the rest, and links to pages that do not exist |
| `wrap.py` | The wrap, as one command: the assistant writes the judgment, this does the transaction |
| `wrap_lock.py` | The lock a running wrap holds, so the band can show it and a second wrap cannot start |

<!-- /the tools -->

## Put back a file that a session changed

A session that [a chat gave work to](reference/remote-work.md) works on a zone that was copied before each prompt. The copy keeps what changed or went, for seven days. Nothing is written over: when a file has that name now, move it away first, or take the old one from the path the answer gives.

```sh
python3 System/remote/tools/turn_copy.py list ~/"Library/Application Support/Garrick/remote"                   # each copy and its files
python3 System/remote/tools/turn_copy.py back ~/"Library/Application Support/Garrick/remote" COPY "FILE"       # one file, as it was
```

## The two memories

`Wikis/Meetings/` holds what was said, `Wikis/Knowledge/` what was published. Both are empty after install, and each folder's own `AGENTS.md` says what a page needs.

| You have | Put it in | Then say |
|---|---|---|
| A transcript (`.txt`, `.md` or `.vtt`, not the audio) | `Wikis/Meetings/raw/inbox/` | "process the inbox" |
| Mail or a file | a zone's `Inbox/` | "process the inbox" |
| A link, a PDF or pasted text to keep | the chat | "read this" |

A conversation goes to Meetings, something to read to Knowledge, material to its project's `Sources/`. Your assistant asks when the zone, the party or the project is not clear. [Ways in](extras/ways-in.md) brings mail and recordings in for you.

"Compact the meetings" shortens old meeting pages: first a count, then about ten pages for your yes, then batches of about fifty with one commit each. It works from the page, never the raw record, and leaves out `pinned: true`.

## Where is the rest?

<a id="install"></a>

<a id="what-you-get"></a>

[Install Garrick, and what you get](reference/install.md)

<a id="your-first-project"></a>

<a id="when-you-ask-for-work-with-somebody-new"></a>

<a id="changing-one-job-or-separate-jobs-later"></a>

<a id="another-zone"></a>

[Zones, projects and threads: how to make and change them](reference/projects.md)

<a id="opening-and-wrapping"></a>

<a id="also-understood"></a>

<a id="recover-work-from-a-session-nobody-wrapped"></a>

[Opening a thread, and wrapping it](reference/wrap.md)

<a id="what-a-project-published"></a>

[What a project published, and whether the shared copy changed](reference/published.md)

<a id="the-check"></a>

[The check](reference/check.md): what it looks at, and what to do when a commit is refused

<a id="check-settings"></a>

[Settings for the check, a project and the length of a note](reference/check-settings.md)

<a id="nurturing-the-context"></a>

<a id="context-debt"></a>

<a id="reviewing-the-context"></a>

[Nurture](reference/nurture.md): clear what the checks found

<a id="fading"></a>

[Fading](reference/fading.md): how old pages leave working memory

<a id="correcting-a-value"></a>

<a id="a-value-that-changed"></a>

[Correct a value everywhere](reference/corrections.md)

<a id="recall"></a>

[Recall](reference/recall.md): search the notes and past sessions
