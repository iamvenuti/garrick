# The commands it asks to approve

When your assistant asks to run a command, find how it starts in the table below. If it is not there, read the whole line before you say yes, and say no when you don't know what it does.

Unless you allowed them when you installed, a first session asks you to approve around fifteen commands. Each shows a line you may not be able to judge, but most are Garrick's own tools, or git saving history on your Mac:

| A command that starts with | Does this |
|---|---|
| `python3 System/tools/scaffold.py` | Makes a zone, project or thread folder from its template, and adds a party to `System/context.md` |
| `python3 System/skills/intake/intake.py` | Reads what waits in an inbox and files it where it belongs |
| `python3 System/skills/meetings/ingest.py` | Files a conversation in the Meetings wiki |
| `python3 System/skills/todo/todo.py` | Expires, archives and tidies the lines of a zone's `Todo.md` |
| `python3 System/tools/wrap.py` | Saves where a thread stands: its Resume here block, its entry, its Todo lines and one commit in its zone |
| `python3 System/tools/recover.py offer` | Says whether a session on this thread ended with no wrap (only `offer` is allowed: reading it back still asks) |
| `python3 System/tools/check.py` | Runs the workspace check. It changes nothing |
| `python3 System/tools/probe.py` | Looks at what your Mac has that Garrick can use. It changes nothing |
| `python3 System/tools/wiki_lint.py` | Lists a wiki's pages that nothing links to, and links to pages that are not there. It changes nothing |
| `python3 System/tools/drift.py` | Compares what a project published with the copy in a shared folder. It changes nothing |
| `python3 System/tools/next_up.py` | Ranks one thing worth doing next. It changes nothing |
| `python3 System/tools/briefing.py` | Gathers what changed in a zone's threads over a period. It changes nothing |
| `python3 System/tools/discover.py` | Looks through a folder you picked for the pieces of work in it, from names and dates alone. It opens no file there and changes nothing there |
| `python3 System/tools/extract.py` | Takes the text out of a piece of work's Word, PowerPoint and Excel files, into `System/generated/extracts/`, for Claude to read. It changes nothing in the folder |
| `python3 System/tools/nurture.py` | Sorts what the check and the wiki lint find by what a fix needs. It changes nothing unless you say yes to its mechanical fixes, which it commits |
| `python3 System/tools/fade.py` | Lists which wiki pages would leave working memory and why, into a proposal you read. It moves nothing unless you say yes to that proposal, and then commits the moves |
| `python3 System/tools/recall.py` | Searches an index of your notes, the wikis and past sessions (only `search`, `read`, `stats` and `related` are allowed, from the root and from a zone, project or thread folder), and gives back the best ten files with a path. It searches an index that holds nothing behind a wall, and writes only its own index and `.sessions/` folders, which are never committed |
| `git -C Zones/…` or `git -C Wikis`, then `status`, `diff`, `log`, `add` or `commit` | Looks at, or saves, what changed in a zone's or a wiki's history, on your Mac |

None of these sends anything off your Mac. Read the whole line before you approve it, not only its start. With git, the folder after `-C` says only where the command works; the word after the folder says what it does. A git command with `push`, `pull`, `fetch`, `clone` or `remote` reaches the internet, and one with `reset`, `checkout`, `restore`, `clean`, `rm` or `--force` can throw work away. A first session needs none of them: decline them unless you asked for one. Read anything else before you approve it too, above all a command that reaches the internet or works outside your Garrick folder.

## What the installer's question allows

The installer's permission question offers to allow most of these once rather than every time, and its default is yes:

- **Claude.** On a yes, the installer writes the rules into `.claude/settings.json` in your workspace: one for each of Garrick's own tools above, and, for the workspace, for `Wikis` and for each zone, `git -C` that folder with `status`, `diff`, `log`, `add` or `commit` after it. Each names the start of a command and holds for this folder alone. The file is saved with the workspace, so you can read what was allowed.
- **What it does not allow.** No `push`, `pull`, `fetch`, `clone` or `remote`, no `reset`, `checkout`, `restore`, `clean`, `rm` or `--force`, nothing outside your Garrick folder, and no rule that names only the folder, `git -C Zones/Work`: a rule that stops at the folder lets every git command run there without asking, `push` included. Nor `python3 System/tools/release.py` or `python3 System/tools/notifications.py`, the two tools that reach the internet. Those still ask, every time.
- **To take it back**, delete the rules from `.claude/settings.json`, or answer no when you install. An update replaces Garrick's own rules and leaves any you added, and puts back none you deleted. It adds new rules only where every rule Garrick wrote before is still there; otherwise it adds none and tells you how to.
- **Codex.** The approval setting you choose in Codex decides, and it is one setting for your whole account rather than one per workspace, so the installer writes nothing for Codex. With one that lets Codex work inside the workspace on its own, it runs the tools without asking. If it still asks before each git commit, read the line, then approve it when it is one of the five above: those only look at or save history on your Mac.
