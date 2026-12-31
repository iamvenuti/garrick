# Fading: how old pages leave working memory

Both wikis only grow, and every question reads their index first. So old pages move out of it, by age, kind and use. **Nothing is deleted, and nothing moves without a written list and your yes.**

| Grade | Where | Who reads it |
|---|---|---|
| Working | `wiki/`, in `index.md` | every question and search |
| Dormant | `dormant/`, in `index-dormant.md` | a search that falls short, and says "from older notes" |
| Archived | `archive/`, in no index | only when you ask: "search the archive" |

## What do I say?

- **"What would fade"**, "fade the meetings", "fade the library": you get the list, each page with why. The first time on a wiki it stops there.
- **"Keep X"**: that page stays for good, or comes back.

```sh
python3 System/tools/fade.py propose --wiki Meetings                   # writes System/generated/fade/Meetings.md; moves nothing
python3 System/tools/fade.py apply --wiki Meetings --id <id>           # the id is at the end of the written proposal
python3 System/tools/fade.py keep --page "Meetings/wiki/sources/260310-acme-kickoff.md"
python3 System/tools/fade.py list --wiki Meetings --grade archived
```

## When does a page fade?

| Kind | Dormant after | Archived after |
|---|---|---|
| Meetings and mail | 6 months | 18 |
| Newsletters and articles | 3 | 12 |
| Reports, standards, other reading | 24 | never |

- **Age** counts from the day in the page, never from when it was last opened. A page with no day never fades by age.
- **A page in use stays**: one linked from a live thread, a live project's notes or an open to-do, or with `pinned: true`. A dormant page that is linked again is proposed to come back. Opening or quoting a page brings nothing back.
- **`superseded:`** in a page, with the page that replaces it or a reason, takes it out of use whatever links it.
- **Pages of people, companies and ideas never move.** Each lists what faded. A person's page lists a meeting by its date alone, and only when each party of it is the person's own.
- **The two halves of a split call** move together or not at all.

## What moves with it?

The raw record, and every link to the page, from both wikis and every zone. A link in code or in `raw/` stays as written. A note that another session is changing holds back each move it links. A commit that is refused puts everything back.

Where a folder that holds a wiki is an Obsidian vault, `dormant/` and `archive/` are added to the vault's excluded files. Reopen the vault after a fade.

## How do I change the pace?

`"memory"` in `System/garrick-settings.json`; `fade.py settings` prints what holds now.

| Key | As shipped | Means |
|---|---|---|
| `wikis` | both `true` | Fading on or off, for each wiki |
| `kinds` | the table above | Each kind's wiki, page `types`, `domains`, and months to `dormant` and `archived`; `null` is never |
| `pins` | all `true` | Which uses keep a page: `thread`, `project`, `todo`, `pinned` |
| `wake` | `true` | `false`: only "keep" brings a page back |
| `reach` | `dormant` | `working`: a search stays with working pages |
| `related` | `true` | Three related notes offered when you open a thread |
| `nightly` | on, from 10 pages | When the morning digest says that a list is worth reading |

What a number can't say, such as "keep anything that sets a price", goes in `System/retention.local.md`, which wins over Garrick's `System/retention.md`.
