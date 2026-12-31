# Recall: search the notes and past sessions

Say "what did we decide about the retry flag" or "find where we talked about renewals". Your assistant gets the ten best files, each with a date, a snippet and a path, and opens a file before it states a fact from it.

## What can a search read?

The wall stands at the index, not at the answer. Each scope has an index with only what it may read, so nothing behind a wall is counted, ranked or quoted.

| The session was opened in | It searches |
|---|---|
| A project of a zone | that zone, open zones, their Meetings pages, Knowledge, and past sessions of those zones |
| The workspace's top folder or `System/` | everything |
| A zone's top folder, a place no zone owns, or a folder outside | nothing |

- A command takes a scope, never a folder: `--scope` names the session's own, and only a session at the top may name another.
- **The limit.** This is a wall for what Recall returns, not for the session: a session that can run commands can open a file itself, or set the folder marker (`CLAUDE_PROJECT_DIR`) and so widen its own scope. The [read guard](../read-guard.md) narrows that.
- A Meetings page with no `zone:` is found from the top folder only.

## Which commands are there?

```sh
python3 System/tools/recall.py search "invoice export retry" [--after 2026-06-01] [--zone Work] [--wiki Meetings] [--sessions] [--archived] [--raw] [--pack 4000]
python3 System/tools/recall.py read ID
python3 System/tools/recall.py related PATH_OR_ID        # what a note links, and what links it
python3 System/tools/recall.py stats
python3 System/tools/recall.py build                     # bring every index up to date; --rebuild makes them again
python3 System/tools/recall.py extract [--limit SECONDS] # copy new Claude Code and Codex sessions
python3 System/tools/recall.py eval questions.json       # at what rank each question's answer came
```

## How does it choose?

- **By words**, in any language, with accents ignored. A name from `System/context.md` or `System/names.md` is searched in every spelling they give; a word that nothing holds is widened to near spellings.
- **Pages first.** A raw record, such as a transcript, is searched when no page answers, and says so. `--raw` ranks both. A wiki sets its own way with `"recall": {"raw": "fallback"}` in its `schema.json`, or `always`, or `never`.
- **Newer counts a little more**; a page marked `superseded:` counts half.
- **Older pages** join when the working ones fall short; archived ones only with `--archived`. See [Fading](fading.md).

The answer ends with the date of the newest source, so old notes do not read as current. An index is a cache on this Mac, never committed and never kept in a cloud-synced folder: delete it and `build` makes it again. Nothing has to be installed.

## What is kept of a past session?

Claude Code deletes its own records after 30 days unless told otherwise. `extract`, which the [nightly job](jobs-nightly.md) runs, keeps a copy in `.sessions/` in the zone the session was opened in, outside git.

| Kept | Left out |
|---|---|
| what you said, what the assistant said, each command with how it ended | what tools gave back, the rules and notes that were loaded, anything shaped like a key or a password |

A session at the top goes to `System/.sessions/`, which only the top folder's searches read. One whose folder cannot be placed is not kept, nor a Codex session with a script that names another walled zone.

## Three related notes when I open a thread?

Your assistant may offer them, each with its zone. By voice you hear the number first. The offer reads the last index and saves nothing. To turn it off, set `"related": false` under `"memory"` in `System/garrick-settings.json`.
