# Meetings: lint

Read `../SKILL.md` first: it says where things are, how to answer, and what may cross zones. This file is the procedure.

## Lint: "lint the meetings", "lint the wikis"

As the `knowledge` skill's *Lint*, for this wiki, and it changes no page:

1. `python3 System/tools/wiki_lint.py --wiki Meetings`: orphans and links
   to pages that are not there.
2. Read the index and a sample of the last three months' pages, one party
   at a time, for: **contradictions** (two pages about one party stating
   incompatible facts, such as a figure or a date agreed); **missing
   pages** (a person named on three or more pages with no person page);
   **unfinished pages** (no zone, which `check.py` lists too);
   and **stale positions** (a page's decision a later page about the same
   party reversed, with nothing on the earlier one saying so).
3. Write the report as `wiki/lint/<YYYY-MM-DD>.md`, a finding per line
   with both pages linked and a suggested fix. It stays in this wiki:
   never copied into a project, never into Knowledge, since it lines up
   what several parties said.
4. **A finding only the user can settle**, such as a contradiction the
   records do not decide, is also a question file, as *A question for the
   user* says, for one party at a time. The report line links it.
5. **Open sections.** The script's list ends with every line under an
   *Open* or *Open issues* heading, each a question it could become. The
   list comes in groups, one per zone. Show one group at a time
   and ask once per group, never once for two groups together, and never
   for groups two walled zones stand between. On a yes, run
   `python3 System/status/page_action.py question-open-sections --wiki
   Meetings --confirm true --pages "<page>,<page>"` naming that group's pages; it refuses pages from
   two groups. It writes one question file per line, the page
   as `origin:` and `pages:`, the page's own `zone:` and `parties:` index copied
   exactly, and changes no page. Without a yes, write nothing: a run
   without `--confirm` only lists. A page with no `zone:`
   gets no question, and the list says why: it is an unfinished page, so
   finish it first. A line a question already asks is not proposed again,
   whatever that question's status. Nothing is removed from the page; the
   line stays until its question is answered and worked in.
6. Commit the report and the question files together, and nothing else.
7. "Lint the wikis" runs both, this one and the `knowledge` skill's.
