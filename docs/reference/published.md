# What a project published, and whether the shared copy changed

When a file leaves for a shared folder, the wrap adds a row to `Deliverables/published.md` in its project. In a project of separate jobs, each thread has its own.

```markdown
| Date | File | Destination | Recipients | Authoritative |
|---|---|---|---|---|
| 2026-10-01 | `260930 - Pricing deck.pptx` | `Decks/Pricing deck.pptx` | Dana, Owen | share |
```

## How do I fill in a row?

| Cell | Write |
|---|---|
| Date | the day it went. Later, never delete the row: write `withdrawn 2026-10-14` or `replaced 2026-10-14`. A file that went by mail is `sent 2026-10-14` |
| File | its path under `Deliverables/`, or from the project's folder |
| Destination | its path on the share, from the folder the hub names in `shared: <link>/<path>`. `<link>:<path>` reaches another linked folder |
| Authoritative | `share` when colleagues edit it there, `here` when they only read it. Words after it are free |

The link is made once, in the zone's `.shared/` folder, which stays out of git: `ln -s "<the provider's folder>" Zones/Work/.shared/team`. Never write the provider's own path into a note: it changes when an account is renamed.

## Has a copy changed?

```sh
python3 System/tools/drift.py
```

| It says | It means |
|---|---|
| drifted | The row says `here` and the copies differ: someone edited a copy nobody was meant to edit |
| behind | The row says `share` and yours is older. Nothing to fix |
| unchecked | The shared copy is online only. Garrick never downloads it |
| a second copy | A sync conflict left one beside it, such as `Terms (1).docx` |

An Office file is compared by its content, not its bytes. macOS keeps scheduled jobs out of cloud folders, so run this from a session or the app. With `--save`, the app lists what drifted.
