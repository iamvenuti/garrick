# Meetings: questions for the user

Read `../SKILL.md` first: it says where things are, how to answer, and what may cross zones. This file is the procedure.

## A question for the user

One file per question, `Wikis/Meetings/questions/<YYMMDD> - <slug>.md`:
today's date, then a few words of the question as lower-case letters and
digits with hyphens between them. It has the form of a *Needs you*
question, and the schema in `Wikis/Meetings/AGENTS.md`:

```markdown
---
type: question
asked: YYYY-MM-DD
status: open
zone: <zone name>
parties: [<tag>]
origin: "[[raw/<slug>]]"
pages: ["[[wiki/sources/<slug>]]", "[[wiki/sources/<earlier-slug>]]"]
---

**Acme: which volume floor holds, 400 pallets or 500?**

The call on 10 March says 400 and the mail on 14 March says 500. The Acme
pages give both figures.

- [400 pallets] The mail is wrong, and the floor is 400
- [500 pallets] The floor moved to 500 in the mail
```

- **The bold line is the question**, and opens with the party or the
  subject, so it reads alone. The lines under it say why it matters.
  Options, when the answer is one of a few, are `- [<label>] <what the
  pages would then say>`; with none, it is answered in words.
- **`origin`** is the raw record that raised it. **`pages`** are the pages
  the answer would change.
- **`zone` is that of the pages it comes from**, never guessed, and the
  walls read it as they read a page: a question with none is unfinished.
  `parties` is an index, optional. A question that would draw on two
  walled zones is two questions, one for each.
- **One question per file**, and none that a file in `questions/` already
  asks: read their bold lines first.
- **The page stays as it is.** It gets no *Open* line. The question waits
  in `questions/` for the user, and the page changes only once they answer.

`check.py` warns about a question file with no `type: question`, a status
other than `open`, `answered`, `later`, `closed` or `done`, a `later` with
no date, an answer with no `answer:` or one that points at no raw answer, no
bold line, or no zone.

### Answers, and working them in

The user answers in their own words and picks one outcome, through
`python3 System/status/page_action.py` (the verbs write the question and the
raw answer and nothing else, and commit nothing):

| Outcome | Command | Writes |
|---|---|---|
| Answer | `question-answer --wiki Meetings --file "questions/<file>" --words "<their sentence>"` | the raw answer `raw/answers/<YYMMDD> - <slug>.md`, word for word with the question and the date, and only then `status: answered` and `answer:` on the question |
| Later | `question-later --wiki Meetings --file "questions/<file>" --until <YYYY-MM-DD>` | `status: later` and the date |
| Close | `question-close --wiki Meetings --file "questions/<file>"` | `status: closed` |
| Decision | `question-decide --wiki Meetings --file "questions/<file>" --words "<their sentence>"` | in one transaction, the raw answer as for Answer, then the decision page `wiki/decisions/<YYMMDD> - <slug>.md` with `status: valid`, the question's `zone` and `parties` index copied exactly, and their words under *Decision*; the question says `answered`, with `answer:` and `decision:` |

Never write these by hand, and never edit a raw answer: it is the record the
page rests on. A question whose zone is not one of the workspace's is refused
with the rules' sentence, and the user says which zone it belongs to.

**Work in the answered questions**, when the user says "work in the
questions", "work in the answers" or "work it in", or "work in the answers in
<place>" (a zone, such as Work), which takes only the questions of that zone:

1. List the files in `questions/` with `status: answered`. For each, run
   `question-work --wiki Meetings --file "questions/<file>"`. It names the
   raw answer to cite and the pages the answer may change, and leaves out
   every page not in the question's own zone (one of another walled zone, one with no zone, or not readable plainly), and a page that is not there.
   When it says the wall sentence, say it once, word for word, and name no
   party, page or subject. A refusal with that sentence stops this question;
   go on to the next, and change nothing for it.
2. Change only the pages it lists, to what the answer says. Each change cites
   the raw answer, as `[[raw/answers/<file>]]`, so the user's word stays the
   evidence and the page never says "according to the user" in a rewrite.
   Where the answer is unclear, ask the user rather than guess.
3. Mark it: `question-done --wiki Meetings --file "questions/<file>"`.
4. Commit the changed pages, the raw answer and the question in the Wikis
   repository, by name, in one commit. Never `git add -A`.

**Run unattended.** When the request comes from the nightly run ("work in the answer in <place>", one question), look
with Read, Grep and Glob; run no shell command but `python3 System/status/page_action.py question-work` and `question-done`; never
wait for a file to change, and never run the lint, since the nightly run's own steps do that. A session the user watches is
unchanged.

**A decision is annotated by the assistant and settled only by the user.** The
user's own save through *Record as a decision* is the act that settles it:
`status: valid`, with their words under *Decision*. A decision page has four
sections, *Decision*, *Assumptions*, *Options turned down* and *Revisit when*.
You may fill *Assumptions* and *Options turned down* later, each line marked
*Proposed*, and add a `revisit:` line to the frontmatter with the reason a
revisit condition may be met. You never change `status:`, and never reword
*Decision*: only the user marks a decision `superseded` or `withdrawn`, and a
later page reads a settled decision as settled. When you work in an answered
question that has a `decision:`, cite the decision page too, and leave it as
it is. `check.py` warns when a commit changes a decision's `status:` with no
raw answer dated that day.

A question still `open`, `later` before its date, `closed` or `done` is left
alone. Nurture lists these questions, and this is the step that works them.
