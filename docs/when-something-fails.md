# When something fails, in detail

Every failure the app can show has one plain sentence and one next step. The tool's own text, the command it ran and any failure count sit under *Details*, closed until you open it, and nothing is dropped. A failure this list does not name says *This did not finish.*, with *Details*. The page and the notification line say a change is saved only after the operation record, `operations.jsonl`, holds its commit.

| Failure | Where it comes from | The sentence | The next step |
|---|---|---|---|
| The zone's wall check refused a save | A button, Ask or a session; the record says `refused` | The rules' own sentence, word for word | None: the sentence stands alone |
| Another check refused a save (a line that changed, a note that moved, a collision) | The same; the record says `refused` | This was not saved: the check refused it. | *Show why*, which opens *Details* |
| A wrap, or another action, was still running in the zone | A tick, a date, *Mark as next* or another change waits 45 seconds for its turn first. The record says `refused`, and the row is as it was | A wrap is running in Work, and nothing was changed. With another action: Another action in Work is still running, so nothing was changed. Where the zone is not known: Another action is still running in that zone, so nothing was changed. When files had already gone back to your folder, or Garrick's copy of them was refreshed, it says that in place of "nothing was changed". | *Try again* |
| Another program was using the zone's history | A save met the zone's git lock. It waits and tries again for about four seconds first. The record says `refused` | Not saved: another program was using this zone's history. Try again in a moment. | *Try again*. When the lock file is more than five minutes old, *Details* says it may be stale and names the file, `.git/index.lock` of the zone; a remote assistant is given the first sentence only |
| A save stopped on an error | The record says `crashed` | This was not saved: the action stopped before it finished. | *Try again*, which sends the same request once more |
| A save ended without saying how | The record says `unknown`: the worker died and left nothing | We cannot tell whether this went through. | *Refresh*, which reads everything again |
| A save the page heard nothing of | No reply for sixteen minutes, or the record has no entry for it | This page did not hear back, so we cannot tell whether this went through. | *Refresh* |
| A change that was made but not recorded | The reply says it worked, but the record holds no outcome for an action it keeps | Garrick could not confirm this from its record. | *Refresh* |
| A reply that failed with no outcome | The app could not run `page_action.py` (on the page), or the action has no record (on the notification line) | This was not saved: the action stopped before it finished. On the notification line: This did not finish. | *Try again* |
| *Continue*, *Ask something* or a first look could not open Claude | `handoff.py` and the app's bridge | Claude did not open. | *Try again* |
| The Claude desktop app took too long to say it had opened | `handoff.py`: the app may well have opened | Claude may have opened, so Garrick did not try again. | *Refresh*: no second window is ever opened for it |
| This Mac does not allow the Claude desktop app to open work | A managed setting, or the app's own refusal | The Claude desktop app does not open work on this Mac. | *Show why* |
| Claude Code is not installed | `handoff.py`: the command-line tool is missing | Claude Code is not installed on this Mac. | *Show why*, which says how to install it |
| A first look did not come back | The first look of a piece of work, before anything was written | Claude's first look did not come back, so nothing was written. | *Try again* |
| *Claude*, *Codex* or *Open in cmux* from the menu or a card did not open | The Mac app's own launcher, before any request is sent | The app's name, then "did not open", then the thread's name | Say the phrase that resumes it, which the sentence names |
| Ask could not start its server | `ask.py`, shown in the Ask window | Ask did not start. | *Try again* under the answer, which sends the same request once more |
| Ask lost its server before the answer | `ask.py`, shown in the Ask window | Ask stopped before it answered. | *Details*, which says what the server said; no second try is offered, since the request may have gone through |
| Ask did not answer in time | `ask.py`, shown in the Ask window | Ask has not answered yet, and it may still finish. | *Details*, which says to look at the Todo list or the thread before asking again |
| Ask could not take the request | `ask.py`, shown in the Ask window | Ask could not answer this. | *Try again* |
| Ask stopped on an unexpected error | `ask.py`, shown in the Ask window | Ask stopped before it answered. | *Details*; no second try is offered, since part of the request may have run |
| What the window shows is old | The Mac app, when the read helper stopped or has not read again since the launch | The head says when it was updated, then "may be old". | *Refresh*, in the head or the View menu |
| *Check for updates* could not ask GitHub | Settings, About | Garrick could not ask GitHub for the newest release. Nothing was changed. | *Try again*, which asks once more |
| The update *Update now* started did not finish | Settings, About | The update did not finish. | *Show why*, which opens *Details*; no second try is offered, since part of the update may have run |
| *Update the band* did not update it | Settings, About | The Garrick band was not updated. | The "?" of the row holds the tool's own text, which says what stopped it |
| *Update the band* could not download the release | Settings, About | The Garrick band was not updated: Garrick could not download the release. | Check the internet connection, then press *Update the band* again |
| *Update the hooks* did not update them | Settings, About, the update's report | The guard hooks were not updated. | *Show why*, which opens *Details* |
| Settings could not count what a change to Older pages would do | Settings, Older pages | Garrick could not count what these changes would do. They are not saved yet. | *Try again*, which counts once more and saves nothing |
| A note's Preview could not show the note | Explore's Preview | This note could not be shown. | *Try again*, which reads it once more; none for a note that is no longer there |
| *Open in default app* did not open the note | Explore's Preview | The note did not open in its app. | *Try again* |
| An answer in the Context queue was refused | The Context queue, after a button or an answer you typed | This answer was not taken. | *Show why*, which opens *Details*; the answer stays open, and *Skip for now* shows |
| A wall question could not look at its file | The Context queue's wall question | Garrick could not look at this file. | *Try again*, which looks once more and writes nothing |
| *The words are mine* was refused | The Context queue's wall question | The words were not marked as yours. | *Show why* |
| *Commit these* was refused | Waiting on you now, a zone with files not committed | These files were not committed. | *Show why*; the button is ready again |
| *Undo* after a commit did not undo it | Waiting on you now | The commit was not undone. | *Show why* |
| *Undo* in the Context queue, after a change it made or after *Leave it*, did not undo it | The Context queue, the line under the answers | The change was not undone. | *Show why*; a line that says *Undone* is never shown for an undo that failed or that the record cannot confirm |
| A follow-up could not be prepared | Waiting on you now, Follow-ups | The follow-up was not prepared, and nothing was sent. | *Show why*; the button is ready again |
| The layout dialog could not show what would move | *Split into separate jobs* or *Join into one job*, the first step | Garrick could not show what would move. | *Try again*, which looks once more and writes nothing |
| The layout change was refused | The same dialog, after *Move them* | Nothing was moved. | *Show why*; no second try is offered, since the change writes. A reply the record cannot confirm, a crash and a silence keep their own sentences instead, with *Refresh*, and never say that nothing moved |
| cmux accepts only the programs it started itself | *Resume* or *Open in cmux* from the app, with no password set up | cmux does not let Garrick open tabs yet. | *Show me how*, which opens [the setup steps](extras/cmux.md#the-socket-password). The sentence stays under the head until you close it, or until a tab opens |
| cmux has another password | The same, with a password file | cmux did not accept the password Garrick has for it. | *Show me how*; it stays the same way |
| The file with cmux's password is open to others | The same: Garrick does not use such a file | Other people on this Mac can read the file with cmux's password, so Garrick did not use it. | *Show me how*; it stays the same way |
| A remote access change was refused or did not finish | Settings, Remote access | Remote access was not changed. | *Show why*; no second try is offered, since the request writes |
| An action the list does not name | Any failed reply the table has no row for | This did not finish. | *Try again*, with the tool's text under *Details* |
| Recall's index is old | Never: every search brings its index up to date before it reads, and a refresh that fails gives no results at all, never older ones, so no answer can rest on an old index | None | None: an *Index now* button would write, and none is added |

Two Settings actions name their failure, since each leaves a place outside the workspace as it was when it fails: *Change…* on *This computer*, which sets the role of this computer, and the *Keep zones apart when reading* row in Walls. Each failure says one of these sentences, with the one next step beside it, and the tool's own words under *Details*:

| The sentence | The next step |
|---|---|
| The role was not changed: a laptop copy needs the name of the home server. | *Show why* |
| The role was not changed: a computer's name is letters, numbers, dots, dashes and underscores. | *Show why* |
| The role was not changed: this Garrick has no tool to set it. Update Garrick, then try again. | *Show why* |
| Turn remote access off first. A laptop copy cannot serve it. | *Show why* |
| The role was not changed: this computer's settings folder could not be written. | *Try again* |
| Keep zones apart when reading was not changed: one of its choices is not one it takes. | *Show why* |
| Keep zones apart when reading was not changed: no assistant is set up on this computer. | *Show why* |
| Keep zones apart when reading was not changed: Garrick could not find its hook file on this computer. | *Show why* |
| Keep zones apart when reading was not changed: the hook files in the Garrick download you keep are from another version. Replace that download with this version, then choose again. | *Show why* |
| Keep zones apart when reading was not changed: your assistant's settings could not be read, so they were left as they are. | *Show why* |
| Keep zones apart when reading was not changed: your assistant's settings could not be written. | *Try again* |
| Keep zones apart when reading was not changed: it did not show as registered afterwards. | *Try again* |
| Your choice was not saved: the workspace's settings could not be written. | *Try again* |
| That service was not changed. | *Show why* |

A refused change never shows as saved, and the dialog or the row keeps what it showed before.

The sentences are one table in `page_action.py` (`FAILURES`). The page reads it when it is built, and a failed reply from `page_action.py` carries the matching `plain` entry, which the Mac app's notification line shows in place of the tool's text.
