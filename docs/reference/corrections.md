# Correct a value everywhere

## It was wrong. What do I say?

"That's wrong, it's acmecorp.example." Your assistant lists every live copy, and one yes fixes them all, with one commit for each repository.

```sh
python3 System/tools/correct.py --old acme-corp.example --new acmecorp.example            # lists every live copy; changes nothing
python3 System/tools/correct.py --old acme-corp.example --new acmecorp.example --apply --why "the domain has no hyphen"
```

| Where it looks | What it does there |
|---|---|
| `System/context.md`, hubs, thread notes, `Todo.md`, both wikis' pages | Writes the new value, with no "was" beside it |
| Your assistant's memory, in the folder [`memory`](check-settings.md) names | The same; outside the workspace it is changed and not committed |
| A raw record | Never edited. The page that rests on it is marked `corrected:`, or `superseded:` when it could not be fixed |

The old value is matched as written, never inside a longer word. `--leave <path>` keeps a copy that is right where it is. The wall check runs before each commit; when it refuses, that repository is put back as it was. In a [nurture](nurture.md) of one part, a copy behind a wall is left alone, and you hear only that a wall held something back.

**To take it back:** each repository has one commit with the change. Ask your assistant to revert it.

## It was right, and it changed. What do I say?

"Since 1 March it's Dana", or "Acme moved to Birch Street". The pages from before that day stay as they are.

```sh
python3 System/tools/correct.py --changed --old "14 Mill Lane" --new "3 Birch Street" --date 2026-03-01                    # lists the notes that could be the home
python3 System/tools/correct.py --changed --old "14 Mill Lane" --new "3 Birch Street" --date 2026-03-01 --home "Zones/Work/Acme/Acme.md"   # preview
```

Add `--apply` to write. The *home* is the one note where the fact belongs. You name it; Garrick never picks it. It keeps one line under `## Changed facts`: `- 3 Birch Street since 2026-03-01; 14 Mill Lane until then`. Every other live file gets the new value alone.

**Read the preview before you say yes.** Some lines are listed for you and not changed: one from that day itself, one with a date in it or above it, a quotation, an open action with a due date. It does not look at working notes, `Sources/`, `Deliverables/` or the inboxes.
