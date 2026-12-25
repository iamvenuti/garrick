# Correct something

When something Garrick wrote down is wrong, such as an address, a name, an account or a path, tell your assistant: "that's wrong, it's acmecorp.example", or "correct X to Y". Fixing only the copy in front of you would leave the others to be read as fact later.

## What happens

1. The assistant first lists every live copy of the wrong value, with its file and line, and changes nothing. It looks in your context and names files, your project and thread notes, your actions, the pages of your meetings and saved reading, and the assistant's memory where your workspace names that folder.
2. It asks once: fix them all? A copy that is right where it is, such as a misheard name recorded as an alias, can be left as it is.
3. On your yes it writes the new value in each place and saves the change in your history. The old value stays in that history, and your notes show only the new one.

A raw record, such as a transcript or a mail as it arrived, is never edited. Each page that rests on one that holds the old value is marked as corrected or superseded, with the right value.

The search matches the value exactly as it is written, capital letters included, and never inside a longer word. If it was also written another way, correct that spelling too. It does not change files in a project's `Sources/` or `Deliverables/`, or anything you have already sent.

If the assistant cannot tell which written value you mean, it asks.

## When it does not work

- **A change is refused.** The check runs on each repository before the change is saved. Where it refuses, that repository's files are put back as they were. Changes already saved in the others stay. The assistant says why: the change would cross a wall, a page is not in the form Garrick expects, the check did not finish, or another session had a file waiting there that failed it. If the check did not finish, ask again later.
- **A file was changed but not saved in history.** A memory file kept outside your workspace has no history there. The assistant tells you which.
- **It finds nothing.** Say the value again as it is written in the note where you saw it.

The command reference has [every detail of a correction](../commands.md#correcting-a-value).
