# Meetings: compact

Read `../SKILL.md` first: it says where things are, how to answer, and what may cross zones. This file is the procedure.

## Compact the meetings: "compact the meetings"

Rewrites the pages already filed into the concise shape. It never reads a raw
record again and never changes `raw/`: it works from the page. The rewrite is
a judgment, so it is never run unasked and never overnight, and the user's
yes comes first, twice.

1. **Count first, and say it.** List what would change, with no page touched:
   ```sh
   python3 System/skills/meetings/compact.py plan
   ```
   It lists the working pages in `wiki/sources/` over the limit (words of
   body, the largest first), the total they hold, and skips a page with
   `pinned: true`, a faded page and a page in the `dormant/` or `archive/`
   folders. `--include-pinned` takes pinned pages in when the user asks for
   them. Say how many pages and how many words it would change, and what the
   limit is, before anything starts: "212 pages, about 190,000 words, would go
   down to the 350-word shape. Start with a pilot of ten?" Wait for the yes.
2. **The pilot: about ten pages**, chosen across zones and years rather than
   the ten largest, which `plan --pilot` proposes. Rewrite them, then show the
   user three of them as before and after, and the word counts of all ten.
   Commit nothing yet. The user approves the shape or changes it; a change
   goes into every page of the pilot again.
3. **Rewrite a page from the page.** Keep its frontmatter exactly as it is,
   its file name, and every link (`[[...]]`, Markdown links and the `raw:`
   record). Keep every number, every date, every commitment quote and every
   action, whatever its wording. Drop the narrative, the small talk, the
   glossary of misheard words and the timestamps. Do not add a fact the page
   does not hold. After each page, check it:
   ```sh
   python3 System/skills/meetings/compact.py verify "Wikis/Meetings/wiki/sources/<slug>.md"
   ```
   It compares the page with its last committed version and names a number, a
   date written with its month, a quote or a link the new page lacks, a table
   with fewer rows (rows are counted, not matched, so read the actions yourself),
   and a change to the frontmatter. A page it flags is put right, or put back (`git checkout --`).
4. **Then the rest, in batches**, of about fifty pages, one commit per batch in
   the Wikis repository: "Meetings: compact <n> pages, <first date> to <last
   date>". Git keeps every long version. Each batch passes the wall check as
   any commit does; a page the check refuses stays as it was and is named.
   Say after each batch how many pages and words went. A zone's walls hold
   as in every other step: a page is rewritten alone, and nothing from one
   page goes into another.
5. **Never touch** `raw/`, a page's `zone:` or `parties:`, a question file, an
   entity or person page, or a page with `pinned: true` unless the user asked.
