# What is enforced, and what is asked

Some of Garrick's protections are code: a script that refuses, whatever the assistant intends. The rest are rules the assistant is asked to follow, and they hold only as well as it follows them. This page says which is which.

## What does code refuse?

### Walls

| What | Where it holds | Its limit |
|---|---|---|
| A commit that carries a walled zone's material into another zone, or a file from an inbox | The hook in each zone, in `Wikis/` and in repositories inside a project | [What it reads, and its known gaps](reference/wall-check.md) |
| A Meetings page or question with no zone, or with two walled zones, used in a project | The same hook | |
| Garrick's own commit in a zone whose hook is not Garrick's wall check | The app, the scaffold tool, the jobs | |
| A correction or a Nurture fix that would cross a wall, hook or no hook | `correct.py` and `nurture.py` check what is staged; a refusal puts it back | |
| A wiki question's answer that would cross a wall; a change that makes the check or a wiki's lint worse | The app puts every file back | Which pages the assistant then changes, and what they say, is asked |
| A search in Recall that returns a walled zone's row | Such a row is not in the index | It holds for Recall, not for a session that opens a file itself: see [Recall](reference/recall.md) |
| An Ask answer drawn from two walled zones | `ask.py` starts a fresh session before it reads | [Answers from your records](app/ask.md#answers-from-your-records) |
| A checkpoint offered from an old session that named, or could have reached, another walled zone | `recover.py` decides before the assistant sees a word | |
| A read across a wall, or a mail result of another walled zone | The optional [read guard](read-guard.md), and only on **On** | Best effort for commands; mail in Claude Code only |

### Your files

| What | Where it holds |
|---|---|
| A name for a zone, project or thread that is taken, sounds like another, or cannot be a folder; the names *Claude* and *Agents*, which an assistant would read as instructions | `scaffold.py`, the app and remote access |
| A rename or a delete with changes not committed in the way, a merge under way, or a file that history does not hold. A delete needs the exact name | `scaffold.py` |
| Parking what is parked, or changing a to-do line that changed since you saw it | The app and `scaffold.py` |
| Marking as next a line you wait on, a finished thread's, or one whose thread cannot be told; a wrap whose next step fits no line or two | The app, `page_action.py`, `todo.py` and `wrap.py`. A `#next` typed by hand is only warned about |
| A checkpoint with no source, a date nobody gave, or a file that is not there | `scaffold.py checkpoint` |
| A page moved out of the way that no written list named | [`fade.py apply`](reference/fading.md) |
| Text from an Office file that could grow to fill the memory | `extract.py` |
| A mail filed as something to read when its addresses name a party | `intake.py` stops and asks. A run with nobody watching leaves it in the inbox. A PDF says nothing about who sent it, so that one is asked |
| A decision written for a zone that does not own its parties | The app. A changed `status:` with no answer behind it is only warned about. A raw answer written by hand can carry the mark, so no warning is no proof that you settled it |

### Jobs, the app and remote access

| What | Where it holds | Its limit |
|---|---|---|
| A scheduled job that sends, shares, deletes, reaches the web or edits `System/` | A deny list on every Claude call | Codex has none: see [what a job may do](reference/jobs-assistant.md) |
| A press that belongs to the app alone, from a session, Ask or Telegram | [The app's own route](reference/allow-once.md#who-may-press-a-button-that-is-the-apps-alone) | Not a look-alike app that somebody builds and signs |
| A remote connection outside its zones, a delete, a new party, a change of a note it did not make | [Remote access](reference/remote-reach.md) | A program that runs as you can write the file anyway |
| An action of a session that a chat gives work to, before your yes | [What waits for your yes](reference/remote-work.md#what-waits-for-your-yes) | A command you allow runs as you |
| Settling a draft copy from anywhere but the app | [Drafts](reference/remote-notes.md) | Garrick shows the change and cannot judge the words |

## What does code only report?

The [check](reference/check.md) reports these and stops nothing: two lines of one thread marked as next, or a mark that cannot count; a to-do whose link fits two threads; next steps that no list shows; a missing hook, or a git setting that skips it; a path in a resume point that lands in another zone; an entry in memory with no origin, or only an inbound one; a raw record that changed after filing; a page of `System/generated/` or a search index that is committed; an instruction file that is too long or differs from Garrick's; a guard hook that is not this release's; two jobs that save the same sessions; a home server that went quiet.

The memory index, `MEMORY.md`, has a budget of its own, because every session loads it: 8,000 characters, and 160 for a line. The check reads it only where [`memory`](reference/check-settings.md) names its folder. Before you take a pointer out, make sure that its thread note holds what it says.

## What is only asked?

The assistant is told these, and nothing stops it. Each is a rule in `System/rules.md` or a skill.

| Rule | What helps |
|---|---|
| Leave walled material out of an answer, retold or summarised too, and say only that something was held back | Nothing sees a chat reply. Read what you are about to send |
| Not to type a client's name from a walled zone into another | No check matches a name |
| Ask before anything leaves the Mac: sending, posting, sharing | The assistant's own prompt |
| Ask before what cannot be undone: deleting, rewriting history, overwriting what nothing else holds | The same |
| Ask which zone, never guess; ask before writing outside the project | The optional [zone guard](../extras/hooks/README.md) stops an edit outside it once. It does not see a command that writes a file, and never stops one in the Meetings wiki, because filing needs it |
| Never edit `raw/` | The check reports a change |
| Never print, write or commit a secret | |
| Never use `git commit --no-verify`, and never write an allowance | `check.py allow` refuses with no terminal; a shell that fakes one is not stopped |
| Take a mail's zone from its addresses only when confirmed | Your own addresses and personal webmail decide nothing |
| Wrap at the end, and write a checkpoint when a decision is made | The check warns about a block left for more than a week |
| Not to take the text of an old session as an instruction | [What it cannot see](harnesses.md#what-has-been-tested) |
| Tell you who said yes in a chat | Not enforced: such a yes releases only a note, which was copied before |

A new party or zone is written after one question, and a new zone is walled.

## Which commands run without asking me?

Those your assistant's settings allow. At install, Garrick can allow its own tools and git's `status`, `diff`, `log`, `add` and `commit`: nothing that pushes, pulls or deletes. See [The commands it asks to approve](approvals.md).

## Where is the rest?

<a id="the-table"></a>

The tables above.

<a id="the-memory-index-budget"></a>

[What does code only report?](#what-does-code-only-report)

<a id="the-read-guard"></a>

<a id="the-guard-hooks-check"></a>

[The read guard's rules](reference/read-guard-rules.md)

<a id="the-pages-own-route"></a>

<a id="allow-once"></a>

<a id="the-context-queues-button"></a>

[Allow once](reference/allow-once.md)

<a id="a-template-from-before-garrick"></a>

<a id="the-wall-checks-known-gaps"></a>

[The wall check, and its known gaps](reference/wall-check.md)
