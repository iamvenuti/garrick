# Allow once: let one false alarm through

When the wall check refuses something that you know is yours to use, you can let that one through. You do it. An assistant never does.

## How do I do it?

| Where | How | For |
|---|---|---|
| A terminal you type in | `python3 System/tools/check.py allow <path>` lists the refusals; add an id to allow one | links, wording, paths, copies, a page with no zone |
| The Context tab, in the Mac app | open the question, press *Show me both texts*, then *The words are mine, keep them* | copied words only |

*The words are mine, keep them* shows only after you have seen both texts. They are read into the dialog, and kept nowhere.

## How long does it hold?

For that one refusal, in that one file, while the file stays as it is. Edit the file and the refusal comes back. Two refusals in one file need two yeses. In a file of the zone that is in no project, such as `Todo.md`, it holds while no more crosses than you let through. More links to the same file cross nothing new; a link to another file is a refusal of its own. The rest of the file may change, and a line you finish keeps its allowance when it moves to `archive/`. The full check goes on naming the place as *allowed*. What could not be read, or waits in an inbox, cannot be allowed.

## How do I take it back?

In the app, open the *Context* tab, then *Kept by you*, and press *Remove*. Or run `python3 System/tools/check.py allow --remove <path> <id>`.

## Where is it kept?

In `System/walls-allowed.json`, committed in the workspace's own repository, so the history says what was let through and when.

```json
{"version": 1, "allowed": [{"path": "Zones/Work/Acme/Acme.md", "id": "3f9a1c2b7d",
  "blob": "e69de29bb2d1d6434b8b29ae775ad8c2e48c5391", "rule": "wording", "date": "2026-11-10", "by": "terminal"}]}
```

| Field | Holds |
|---|---|
| `id` | A digest of the path, the rule and the matched text. The text itself is never stored |
| `blob` | Git's id of the file as you allowed it. For a zone's own file, how many runs of words, which files they come from, and the runs, as digests |
| `rule` | `link`, `name`, `wording`, `path`, `copy` or `unlabelled` |
| `by` | `terminal`, or `page` for the app's button |

An entry that is not committed allows nothing. Nor does a file that cannot be read.

## Who may press a button that is the app's alone?

Some buttons decide what only you may decide: *Show both* and *Allow once*, *Commit them*, *Chase*, the layout dialog, *Drop it*, a new project's party. Ask, Telegram and a session are refused them. A command can claim to come from the app, so Garrick does not believe it: it asks the system which program started the request, and says yes only to Garrick.app itself, for this workspace.

A scratch build, an app that macOS has translocated, and one outside `~/Applications` or `/Applications` cannot press the page-only buttons: each one says that it is the page's own. This is for honest mistakes: it does not stop somebody who builds a look-alike app and signs it with Garrick's name.
