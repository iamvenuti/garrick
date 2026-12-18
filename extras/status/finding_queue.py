#!/usr/bin/env python3
"""finding_queue.py: the Context card's queue (#535, #542), one question at a time, as a plain question with answer buttons.

status.py builds the queue at page build, for every scope, from the one-pass forecast (the latest Nurture record's
standing findings), so the number on a scope's line on the card and the number in its queue are one list's. A kind
with plain wording says one short sentence and one line on why it matters, with no path, setting name or command in
either; those stay in *Details*, closed. Every other kind (`other`) says one generic sentence that names the file and its place,
with the check's own text under *Details* and two answers, *Ask my assistant to fix it* and *Not now* (#550). PLAIN_KINDS lists the
kinds that have wording of their own, and a test holds the list, so a new kind cannot get one silently.

Each answer names the action it takes, from the fixed table in ANSWERS:

    handoff   the finding goes to the assistant at the workspace root, by the route Process the Inbox takes
              (data-request); the page writes nothing. A wall finding's request names the file and the two zones,
              never the repeated words.
    run       a tool the workspace already has: history.py applies. Through the page's
              verb `finding` (page_action.py), so the commit and its wall check are the page's own.
    preview   what a run would do, said as counts, the full output under Details; nothing is written.
    open      the file, or both files of a wall finding, opened in the note app by the page's own note-open; nothing
              is written.
    later     Not now: the finding is hidden for LATER_DAYS days in System/generated/status-later.json, a page-owned
              file that holds a key for each finding and the day it comes back, never a path or any text. No check
              and no Nurture record reads it, so what the checks report is the same with and without it.

A long note is asked from the plan, not from the kind alone (#539): while the page builds, `history.py dry-run --json` runs once for
each such finding (never a write subcommand), and when it would move nothing, or cannot be run, the question offers no Move and no
Show me; its recommended answer is the handoff in ANSWERS_NO_MOVE, and its why-line says in plain words which case applies.
A move refused when it runs (#540) disables that answer, offers Skip for now, and, when the refusal says nothing can move, the
kind's fallback handoff (FALLBACKS) in its place. Skip for now keeps nothing: it is the dialog's, and a reload brings the question back.

The queue holds three more kinds, the wiki's own questions (#542), built from questions_panel.py's data for the zone or wiki they
belong to and never for another: a wiki question (a field for the answer, Record as a decision, Later with its day, Close), a proposed
verdict (Accept, Answer it myself, Not now) and a decision to review (Open the decision, Not now). Each answer goes through the verb
the Questions panel's button used: `question-answer`, `question-later`, `question-close`, `question-decide`, `note-open` and, for Not
now, `finding` with the kind and the path of the question's file. No verb is new, so the wall check runs as before. A decision's status
is the user's alone: nothing here writes one.

Wall findings have no Not now. No wall answer is recommended (#548): when the question opens in the app, the page asks
page_action.py's read verb `walls-look` which file the finding is about; Show me both texts reads the shared words of both files into
the dialog, and drops them when it closes. Only after that does *The words are mine, keep them* show, in the app, and send
`walls-allow` (#550). Neither verb is for the ask box or a session.
A missing wall check is not asked at all (#550): the update and the nightly run install it. A hook of the user's own in its place is asked as hooks-blocked, with no Not now: hiding it would leave the walls unchecked on commit, which fails open, as for a wall.

This module only decides and says; it writes nothing but the Not now file, which page_action.py asks it to.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import html
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

LATER_DAYS = 7
KEEPABLE = ("note-long", "resume-long", "todo-long", "meeting-long", "other")      # the kinds with Leave it as it is (#535)
KEEP, UNKEEP = "keep", "unkeep"
HOLDS = "decision-holds"      # *It still holds* on a decision to review (#542): the page's own press, through the verb `finding`
LATER_FILE = ("System", "generated", "status-later.json")
HISTORY_TOOL = ("System", "tools", "history.py")
PLAN_TIMEOUT = 15         # seconds one history.py plan may take while the page builds
KEPT_PLANS = 500          # the helper's plans kept across builds; past this they are dropped and made again
PLAN_BUDGET = 60          # seconds all the plans of one build may take together; the ones after count as "nothing moves"

# The kinds with plain wording, in the order a queue asks them (a wall first, always). The mechanical kind is not among them:
# the nightly run makes those fixes, and the card shows nothing for one (#550). One the run could not make is asked as fix-failed.
PLAIN_KINDS = ("wall", "note-long", "resume-long", "todo-long", "meeting-long", "memory-long", "hooks-blocked", "fix-failed", "attribution", "correction",
               "history-foreign", "history-heading", "history-rule", "wall-template", "parked-pointer")
HOOKS = "hooks-missing"     # the finding; Garrick installs the hook itself, and only a hook it must not touch is asked as hooks-blocked
MECHANICAL = "mechanical"
FREE = "Something else: tell Garrick what to do"
NO_FREE_FOR = ()          # every question keeps the free-text field, last

# The one table of finding kinds (#550). A kind is `automatic` (Garrick does it without asking; the user hears of it only when it
# fails) or `question` (a reasonable user could answer two ways and Garrick cannot tell which). The test for a kind: would a user
# ever say no? If not, it is not asked. A kind in neither class fails test_finding_queue, and so does a `question` kind whose
# only answer is *Something else*: there is no exception.
AUTOMATIC, QUESTION = "automatic", "question"
KIND_CLASS = {
    "wall": QUESTION, "note-long": AUTOMATIC, "resume-long": AUTOMATIC, "todo-long": QUESTION, "meeting-long": QUESTION,
    "memory-long": QUESTION,
    "hooks-missing": AUTOMATIC, "hooks-blocked": QUESTION, "mechanical": AUTOMATIC, "fix-failed": QUESTION,
    "attribution": QUESTION, "correction": QUESTION,
    "history-foreign": QUESTION, "history-heading": QUESTION, "history-rule": QUESTION, "wall-template": QUESTION, "parked-pointer": QUESTION,
    "wiki-question": QUESTION, "verdict": QUESTION, "decision-review": QUESTION, "answers-held": QUESTION,
    "other": QUESTION,
}
# Two length kinds (#763) are automatic: a long note's older entries move to history by a script, and a long Resume here block is
# shortened by the bounded edit, each with the user present, one commit with Undo; the question is asked only when a try did not do
# it, or when the setting `tidy` is `ask`. A meeting page and a to-do list stay questions: their text comes in from outside (a
# transcript, a mail), and an assistant at Act reading it must not start without a click. The memory index lies outside every zone
# and wiki, where the bounded edit may not write, so it is asked, in plain words.
MEMORY = "memory-long"
TIDY_KINDS = ("note-long", "resume-long")
TIDY_ANSWER = {"note-long": "move-older", "resume-long": "shorten"}
TIDY_BUILD = "GARRICK_TIDY_BUILD"      # set to 1 by a page build the user asked for: the one signal that somebody is present
TIDY_FILE = ("System", "generated", "status-tidy.json")
TIDY_LOCK = ("System", "generated", "status-tidy.lock")
TIDY_ROWS = 12              # the tidy-ups the card lists, the newest
TIDY_STALE = 1800           # seconds after which a lock of a run that never ended is taken over


def A(id_: str, label: str, does: str, action: str) -> dict:
    return {"id": id_, "label": label, "does": does, "action": action}


# Leave it as it is (#535): the one answer that stops a finding for good, until the file changes. Never for a wall or a hook of
# the user's own, and undone from the card's *Kept by you* or from the queue's Undo.
A_KEEP = A("keep", "Leave it as it is", "Garrick stops asking until the page changes. You can undo it.", "keep")

# kind -> (tag, why, answers); the first answer is the recommended one.
ANSWERS: Dict[str, List[dict]] = {
    # No answer is recommended: the user sees the match first (#548). Show me both texts reads the two files and shows the words
    # they share, in the dialog only; Take it out waits for that check to name the file; The words are mine waits until both
    # texts were shown, and is the page's own button, in the Mac app (#550).
    "wall": [A("show-both", "Show me both texts", "Shows the words the two files share. Nothing changes.", "look"),
             A("take-out", "Take it out", "Your assistant removes it and shows you the change.", "handoff"),
             A("keep", "The words are mine, keep them", "Keeps this file as it is. Garrick stops flagging these words until the file changes.", "allow")],
    "note-long": [A("move-older", "Move older entries to history", "Nothing is deleted.", "run"),
                  A("preview", "Show me what would move", "A preview. No change until you say so.", "preview"),
                  A_KEEP, A("later", "Not now", "Ask again in a week.", "later")],
    "resume-long": [A("shorten", "Shorten it", "Your assistant writes a shorter one for you to approve.", "handoff"),
                    A_KEEP, A("later", "Not now", "Ask again in a week.", "later")],
    "todo-long": [A("shorten", "Shorten the line", "Your assistant shortens it and moves what came of it to the thread's notes.", "handoff"),
                  A_KEEP, A("later", "Not now", "Ask again in a week.", "later")],
    "meeting-long": [A("shorten", "Shorten it", "Your assistant shortens the page. The recording's transcript stays as it is.", "handoff"),
                     A("open", "Let me open it", "Opens the page in your notes app. Nothing changes.", "open"),
                     A_KEEP, A("later", "Not now", "Ask again in a week.", "later")],
    # A hook of the user's own stands where the wall check goes: Garrick never replaces it. The assistant adds one line to it (#550).
    # A small fix the nightly run could not make: the assistant makes it with the user watching, or it waits (#550).
    "memory-long": [A("shorten", "Shorten it", "Your assistant shortens the index and shows you the change.", "handoff"),
                    A("later", "Not now", "Ask again in a week.", "later")],
    "fix-failed": [A("fix-now", "Fix it with my assistant", "Your assistant makes the fix and shows you the change.", "handoff"),
                   A("later", "Not now", "Ask again in a week.", "later")],
    "hooks-blocked": [A("add-check", "Add the wall check to my hook", "Your assistant adds one line to your hook and shows you the change.", "handoff")],
    # Nurture's two kinds that need a person and had no wording of their own (#535): which side something belongs on, and a
    # correction that could not be finished. Both go to the assistant, or open the file; neither is kept, and Not now is as for the rest.
    "attribution": [A("sort-it", "Sort it out with my assistant", "Your assistant asks you the question and shows you the change.", "handoff"),
                    A("open", "Let me open it", "Opens the page in your notes app. Nothing changes.", "open"),
                    A("later", "Not now", "Ask again in a week.", "later")],
    "correction": [A("finish", "Finish the correction with my assistant", "Your assistant makes the rest of the change and shows it to you.", "handoff"),
                   A("open", "Let me open it", "Opens the page in your notes app. Nothing changes.", "open"),
                   A("later", "Not now", "Ask again in a week.", "later")],
}
# A long note whose older entries cannot move for a reason only the user can settle (#661): each cause is one question that names
# it, and none offers *Move older entries*, which was just refused. A move held for a reason that clears by itself is no question.
# Visible assistants only: nothing here changes a file by itself.
ANSWERS.update({
    "history-foreign": [A("sort-it", "Sort it out with my assistant", "Your assistant asks whether to rename that page or use the next free name, and shows you the change.", "handoff"),
                        A("open", "Let me open it", "Opens the note in your notes app. Nothing changes.", "open"),
                        A("later", "Not now", "Ask again in a week.", "later")],
    "history-heading": [A("fix-heading", "Fix the heading with my assistant", "Your assistant corrects the heading and shows you the change.", "handoff"),
                        A("open", "Let me open it", "Opens the note in your notes app. Nothing changes.", "open"),
                        A("later", "Not now", "Ask again in a week.", "later")],
    "history-rule": [A("add-rule", "Add the line with my assistant", "Your assistant adds the dividing line and shows you the change.", "handoff"),
                     A("open", "Let me open it", "Opens the note in your notes app. Nothing changes.", "open"),
                     A("later", "Not now", "Ask again in a week.", "later")],
})
# A note that repeats wording from many projects of one other walled zone, held by many notes of its own zone: it may be the text of
# an old note template (#662). One question for the note, from counts alone; neither answer changes a file, and, as for a wall,
# nothing here can be put off, since the findings stay until the wording is common or gone. No answer is recommended.
ANSWERS["wall-template"] = [
    A("template", "It is an old template", "Your assistant puts a copy of that template in your own templates folder, or takes the template text out of the notes, and shows you the change first.", "handoff"),
    A("one-by-one", "Show me the findings one by one", "Your assistant lists the findings of this note, each by file and zone. Nothing changes.", "handoff")]
# A parked thread whose memory pointer is still in the memory index (Nurture's kind of that name, #664): wording only, keyed on the kind's
# name. The one fix goes to the assistant, who shows the change; the page's own fix route takes a note of a zone, and this file is not one.
ANSWERS["parked-pointer"] = [
    A("tidy", "Tidy it with my assistant", "Your assistant makes the one fix and shows you the change.", "handoff"),
    A("later", "Not now", "Ask again in a week.", "later")]
# What Nurture's line for the grouped finding says: counts and a zone's name (nurture.py's say_wall).
TEMPLATE_HINT = re.compile(r"repeats wording from (\d+) projects of the (.+?) zone; that zone is walled\. The same wording is in (\d+) notes of this zone, so it may be text from an old note template")
# history.py's own sentences for the three (its NOT_HISTORY, HEADING_DIFFERS and NO_RULE), read back from a run's record; a test
# holds these to history.py's, so a change there fails here.
HOLD_FOREIGN = re.compile(r"^(.+) exists and is not a history file of this note$")
HOLD_HEADING = re.compile(r"^(.+) exists and its heading differs from the one this tool writes$")
HOLD_RULE = "it has no `---` rule under `## State of play`"
HISTORY_KINDS = ("history-foreign", "history-heading", "history-rule")
# The kind with no wording of its own: a finding of a check Garrick has no plain sentence for yet. The assistant looks at it, or it waits.
OTHER = "other"
ANSWERS_OTHER: List[dict] = [A("fix-now", "Ask my assistant to fix it", "Your assistant looks at it and shows you the change.", "handoff"),
                             A_KEEP, A("later", "Not now", "Ask again in a week.", "later")]
OTHER_WHY = "Garrick has no plain wording for this check yet. Your assistant can look at it with you, and nothing changes until you say yes."
# What a long note is asked when its plan moves nothing: no Move and no Show me, the handoff first (#539).
ANSWERS_NO_MOVE: Dict[str, List[dict]] = {
    "note-long": [A("split", "Split the long sections into their own notes",
                    "Your assistant splits the long sections into their own notes in the thread's folder, links them, and shows you the change.", "handoff"),
                  A_KEEP, A("later", "Not now", "Ask again in a week.", "later")],
}
# The answer a run that is refused for "nothing can move" is replaced by, by kind and by the answer refused (#540).
FALLBACKS: Dict[str, Dict[str, str]] = {"note-long": {"move-older": "split"}}
# Why nothing moves, by case: (the plain words under the sentence, what Details adds).
NO_MOVE = {
    "sections": ("Most of its words sit in long sections above the dated entries, and only dated entries move to history.",
                 "history.py moves only the dated entries below the rule under `## State of play`; none of the words here are in them."),
    "log-bullets": ("Its dated entries are bullets in a log above the line that opens the history, a shape the move does not read.",
                    "Dated bullets sit above the `---` rule under `## State of play`; history.py reads only dated paragraphs below it."),
    "few": ("It has five dated entries or fewer, and the newest five always stay.", "history.py always keeps the newest %d entries." % 5),
    "no-state": ("It has no state-of-play section, so there is nothing to move entries from.", "The note has no `## State of play` section, so history.py skips it."),
    "unreadable": ("The move cannot read this page's layout, so it cannot tell which entries are old.", "history.py skipped the note: %s"),
    "old-enough": ("No dated entry is old enough to leave the page.", "history.py plans no entry to move."),
    "unknown": ("Garrick could not ask what would move, so it does not offer a move.", "history.py did not answer in time, or is not in this workspace."),
}
TAGS = {"wall": "Private material", "note-long": "Tidy up", "resume-long": "Tidy up", "todo-long": "Tidy up",
        "meeting-long": "Tidy up", "memory-long": "Tidy up", "hooks-blocked": "Safety check", "fix-failed": "Tidy up", "attribution": "Needs your answer",
        "correction": "Tidy up", "history-foreign": "Tidy up", "history-heading": "Tidy up", "history-rule": "Tidy up",
        "wall-template": "Private material", "parked-pointer": "Tidy up"}
HELD = re.compile(r"\(held: (.+)\)\s*$")
# The plain words for why the run held a fix back, by what Nurture said; the full reason stays in Details.
HELD_WORDS = (("mid-turn", "A session was working there when the fix came up."), ("mid-merge", "Its repository was in the middle of a merge."),
              ("not committed", "It has changes that are not committed yet."), ("could not be undone", "No single repository holds its files."),
              ("two repositories", "Its files are in two repositories."), ("refused", "The commit was refused by the wall check."),
              ("changed again", "The file changed again while the fix was being checked."))
WHY = {"attribution": "Garrick cannot tell which of two ways is right, and a wrong guess could put material in the wrong project or on the wrong side of a wall.",
       "correction": "A value you corrected still stands in a file Garrick could not change on its own, so the old and the new value disagree.",
       "fix-failed": "A fix this small is made on its own at night. This one was held back.",
       "note-long": "Long pages are slow to read and slow for the assistant. Older entries can move to a history page, where they stay linked.",
       "resume-long": "A resume point is what you read first when you come back, so a short one is quicker to take in.",
       "todo-long": "A line names one action. What came of it belongs in the thread's notes.",
       "meeting-long": "A meeting note is a short record: who was there, the key points, the actions.",
       "memory-long": "Every session reads the whole memory index first, so a short one leaves more room for the work.",
       "hooks-blocked": "Garrick installs this check on its own, but a hook of yours is in the way and Garrick never replaces one of yours. "
                        "Without the check, a commit can carry private material across a wall and nothing warns you."}
NEVER_LATER = ("wall", "hooks-blocked", "wall-template")     # no Not now: hiding either leaves the walls unchecked
ACTIONS = ("handoff", "run", "preview", "open", "later", "keep", "words", "day", "reveal", "look", "allow")
# The answers the verb `finding` takes (page_action.py), by kind: closed, so an unknown kind or answer is refused.
VERB_ANSWERS = {kind: tuple(a["id"] for a in answers if a["action"] in ("run", "preview", "later", "keep")) for kind, answers in ANSWERS.items()}
VERB_ANSWERS = {kind: ids + ((UNKEEP,) if KEEP in ids else ()) for kind, ids in VERB_ANSWERS.items()}
# The wiki's own kinds (#542) are put off, and nothing else, through the same verb: the question's file stays as it is.
ASKED_KINDS = ("wiki-question", "verdict", "decision-review", "answers-held")
# The handoff answers that are one bounded edit of the finding's own file (#592): the engine runs them in the background, in the
# file's zone or wiki, and commits through the wall check; a visible assistant opens only when it is not available. A split creates
# new notes, only in the finding's own folder (#626). A to-do line's engine run may also change the thread notes the long lines
# name, and a correction's the files correct.py lists for it, in the finding's own zone: the verb works both lists out and checks
# them before the run (page_action.py). *Undo* is the one more answer the verb takes. Left as visible handoffs on purpose: a wrong
# attribution and a hook of the user's own (judgment).
BOUNDED = {"wall": ("take-out",), "resume-long": ("shorten",), "meeting-long": ("shorten",), "fix-failed": ("fix-now",),
           "note-long": ("split",), "other": ("fix-now",), "todo-long": ("shorten",), "correction": ("finish",)}
UNDO = "undo-bounded"
VERB_ANSWERS.update({"verdict": ("later",), "decision-review": ("later", HOLDS), "answers-held": ("later",), OTHER: ("later", KEEP, UNKEEP)})
for _kind, _ids in BOUNDED.items():
    VERB_ANSWERS[_kind] = VERB_ANSWERS[_kind] + _ids + (UNDO,)

NOTE_RE = re.compile(r"has (\d+) words, over the \d+ of `note-max-words`")
RESUME_RE = re.compile(r"Resume here block has (\d+) words, over the \d+ of `resume-max-words`")
MEETING_RE = re.compile(r"body is (\d+) words, over the \d+ of `meeting-max-words`")
MEMORY_RE = re.compile(r"the memory index (?:it is ([\d,]+) characters|\d+ lines? over)")
TODO_RE = re.compile(r"(\d+) lines? (?:is|are) longer than \d+ characters")
# The zone a wall finding names, from check.py's own texts: `links [[...]], a note of the <Z> zone; that zone is walled ...`,
# `repeats wording from ..., a meeting of the <Z> zone; that zone is walled ...`, `... in project P of the <Z> zone; ...`,
# `is a symbolic link into the <Z> zone; ...`, `is a copy, whole, of a file of the <Z> zone; ...`.
WALL_OTHER_RE = re.compile(r"\b(?:of|into) the ((?:(?!\b(?:of|into) the )[^;\[\]`])+?) zone; (?:that zone|a page with no zone) is walled")
NOTE_PATH_RE = re.compile(r"(?:Zones|Wikis)/[^\s;,`'\"()\[\]]+?\.md")


HOOK_LINE = re.compile(r"no pre-commit wall check|has the pre-commit wall check but not|no wall check before its commits")
HOOK_NAMES = ("pre-commit", "pre-merge-commit", "post-merge", "post-rewrite")
HOOK_MARK = "Garrick wall check"


def hooks_blocked(ws, path: str) -> bool:
    """Whether Garrick cannot install the wall check in the repository at `path` on its own: a hook that is not Garrick's, or
    a link or a folder, stands in a place of the four, or the repository has no .git folder of its own. Read only. Without a
    workspace the answer is yes, so the finding is asked rather than left out."""
    if ws is None:
        return True
    hooks = Path(str(ws)) / path / ".git" / "hooks"
    if not (Path(str(ws)) / path / ".git").is_dir():
        return True
    for name in HOOK_NAMES:
        slot = hooks / name
        if not os.path.lexists(str(slot)):
            continue
        try:
            ours = slot.is_file() and not slot.is_symlink() and HOOK_MARK in slot.read_text(encoding="utf-8", errors="replace")
        except OSError:
            ours = False
        if not ours:
            return True
    return False


def held_reason(item: dict) -> str:
    """The reason Nurture gave for holding a mechanical fix back, from its line in the record; "" when it gave none."""
    m = HELD.search(str(item.get("line") or item.get("message") or ""))
    return m.group(1) if m else ""


def history_hold(item: dict) -> str:
    """The plain kind of a long note whose history move was held for a reason the user settles, from the reason in its line;
    "" for any other reason: the note is then asked as a long note, as before (#661)."""
    reason = held_reason(item)
    if HOLD_FOREIGN.match(reason):
        return "history-foreign"
    if HOLD_HEADING.match(reason):
        return "history-heading"
    return "history-rule" if reason == HOLD_RULE else ""


def history_wait(item: dict) -> bool:
    """A long note's history move held for a reason that clears by itself: the nightly run and the next wrap try it again, and
    the card asks nothing (#661)."""
    text = str(item.get("line") or item.get("message") or "")
    return (str(item.get("kind") or "") == MECHANICAL and str(item.get("check") or "") in ("projects", "threads")
            and "history files" in text and bool(held_reason(item)))


def plain_kind(item: dict) -> str:
    """The plain kind of a standing finding, from Nurture's kind and the check's name and text; "" for a kind with no
    plain wording, "mechanical" for one the nightly run fixes."""
    kind, check, line = str(item.get("kind") or ""), str(item.get("check") or ""), str(item.get("message") or item.get("line") or "")
    if kind == "wall":
        return "wall-template" if TEMPLATE_HINT.search(str(item.get("line") or "")) else "wall"
    if kind == MECHANICAL:
        return MECHANICAL
    if kind in ("attribution", "correction", "parked-pointer"):
        return kind
    if kind != "judgment":
        return ""
    if check in ("projects", "threads") and "`note-max-words`" in line and NOTE_RE.search(line):
        return history_hold(item) or "note-long"
    if check == "resume" and RESUME_RE.search(line):
        return "resume-long"
    if check == "todo" and TODO_RE.search(line):
        return "todo-long"
    if check == "meetings" and MEETING_RE.search(line):
        return "meeting-long"
    if check == "memory" and MEMORY_RE.search(line):
        return MEMORY
    if check in ("zones", "hooks") and HOOK_LINE.search(line):
        return HOOKS
    return ""


def about(n: int) -> str:
    """A figure for the ear: to the nearest hundred, to the nearest thousand from ten thousand."""
    step = 1000 if n >= 10000 else 100
    return "about {:,}".format(int(round(n / step) * step))


def later_key(kind: str, path: str, which: str = "") -> str:
    """A finding's key in the Not now file: a hash of its plain kind and its path, so the file holds no path and no
    text of any zone. `which` (kind other only, see which_other) tells two findings of one path apart; a key made
    without it is the one an older page wrote, and it still hides every finding of that path."""
    return hashlib.sha1(("%s\0%s%s" % (kind, path, "\0" + which if which else "")).encode("utf-8", "surrogatepass")).hexdigest()[:16]


def keepable_path(rel: str) -> bool:
    """Whether a page can be left as it is: a page of a zone or a wiki. The one test the offer and the verb share."""
    parts = str(rel).split("/")
    return len(parts) >= 3 and parts[0] in ("Zones", "Wikis")


def which_other(item: dict) -> str:
    """Six hex digits of the finding's own check and text: the Not now key of a kind other finding names this one finding."""
    text = "%s\0%s" % (item.get("check") or "", item.get("message") or item.get("line") or "")
    return hashlib.sha1(text.encode("utf-8", "surrogatepass")).hexdigest()[:6]


def later_path(ws) -> Path:
    return Path(ws).joinpath(*LATER_FILE)


def later_hidden(ws, today: Optional[dt.date] = None) -> set:
    """The keys put off and not yet back. A file that is missing, unreadable or of another shape hides nothing."""
    today = today or dt.date.today()
    try:
        data = json.loads(later_path(ws).read_text(encoding="utf-8"))
        rows = data["later"]
    except (OSError, ValueError, KeyError, TypeError):
        return set()
    out = set()
    if isinstance(rows, dict):
        for key, until in rows.items():
            try:
                if isinstance(key, str) and re.fullmatch(r"[0-9a-f]{16}", key) and dt.date.fromisoformat(str(until)) > today:
                    out.add(key)
            except ValueError:
                continue
    return out


def write_store(ws, rows: dict, kept: dict) -> None:
    """The page's own file, written whole and replaced at once: the Not now days and, when there are any, the keeps (#535)."""
    path = later_path(ws)
    doc = {"version": 1, "later": rows}
    if kept:
        doc["kept"] = kept
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=path.name + ".")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(doc, f, sort_keys=True)
        os.replace(tmp, str(path))
    except OSError:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def read_store(ws) -> Tuple[dict, dict]:
    """(the Not now rows, the keeps) as the file holds them; a file that is missing, unreadable or of another shape holds none."""
    try:
        data = json.loads(later_path(ws).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}, {}
    if not isinstance(data, dict):
        return {}, {}
    rows, kept = data.get("later"), data.get("kept")
    return (rows if isinstance(rows, dict) else {}), (kept if isinstance(kept, dict) else {})


def later_put(ws, key: str, today: Optional[dt.date] = None) -> str:
    """Hide a finding for LATER_DAYS days; the day it comes back, ISO. Entries already back are dropped as it
    writes. The keeps stay as they are. A file of its own that nothing but the page reads."""
    today = today or dt.date.today()
    until = (today + dt.timedelta(days=LATER_DAYS)).isoformat()
    rows, kept = read_store(ws)
    rows = {k: v for k, v in rows.items() if isinstance(k, str) and isinstance(v, str) and v > today.isoformat()}
    rows[key] = until
    write_store(ws, rows, kept)
    return until


# ---- Leave it as it is (#535) -------------------------------------------------------------------------------------
# A keep is one record for a finding kind and a file: the finding's key (a hash of kind and path, as Not now's) and the
# twelve hex digits of the file as it was. It holds while the file is exactly that, so any edit, however small, asks the
# finding again: when in doubt the finding comes back. It is kept in the Not now file, which holds hashes only, never a
# path or any text, and which no check and no Nurture run reads. A wall finding and a hook of the user's own have none.

def kept_hashes(ws) -> Dict[str, str]:
    """{key: the file's hash when it was kept}, the well-formed rows only."""
    return {k: v for k, v in read_store(ws)[1].items()
            if isinstance(k, str) and re.fullmatch(r"[0-9a-f]{16}", k) and isinstance(v, str) and re.fullmatch(r"[0-9a-f]{12}", v)}


def kept_put(ws, key: str, fh: str) -> None:
    rows, kept = read_store(ws)
    kept[key] = fh
    write_store(ws, rows, kept)


def kept_drop(ws, key: str) -> bool:
    """Take a keep away; whether there was one."""
    rows, kept = read_store(ws)
    if key not in kept:
        return False
    del kept[key]
    write_store(ws, rows, kept)
    return True


# ---- planning a long note (#539) ---------------------------------------------------------------------------------

STATE_RE = re.compile(r"^##[ \t]+State of play[ \t]*$", re.I)
RULE_RE = re.compile(r"^---[ \t]*$")
DATE_HEAD = r"\*\*(?:\d{1,2} [A-Za-z]+ \d{4}|\d{4}-\d{2}-\d{2})"
BULLET_RE = re.compile(r"^\s*[-*+]\s+" + DATE_HEAD)
ENTRY_RE = re.compile(r"^" + DATE_HEAD)
KEEP_NEWEST = 5           # history.py's own: the newest entries always stay


def no_move_case(text: str, skipped: str) -> str:
    """Why a plan moves nothing, as a key of NO_MOVE, from the note's own text: the four cases of #539."""
    if skipped:
        return "no-state" if "State of play" in skipped else "unreadable"
    lines = text.split("\n")
    state = next((i for i, l in enumerate(lines) if STATE_RE.match(l)), None)
    rule = next((i for i in range(state + 1, len(lines)) if RULE_RE.match(lines[i])), None) if state is not None else None
    if rule is None:
        return "no-state"
    if any(BULLET_RE.match(l) for l in lines[:rule]):
        return "log-bullets"
    entries, blank = 0, True
    for l in lines[rule + 1:]:
        if blank and l.strip() and ENTRY_RE.match(l):
            entries += 1
        blank = not l.strip()
    return "sections" if not entries else "few" if entries <= KEEP_NEWEST else "old-enough"


class Planner:
    """The plans of one build: `history.py dry-run --json` for a note, never a write subcommand, from the workspace's own
    System/tools. A missing tool, a non-zero exit, a reply that is not JSON of the shape, or a run past its time all
    count as "nothing moves". PLAN_BUDGET bounds the whole build: once it is spent, every plan after is "nothing moves"
    without running anything."""

    kept: Optional[dict] = None     # the read helper's plans across builds, by (path, size, mtime); None for a page build, which keeps none

    def __init__(self, ws, budget: float = PLAN_BUDGET, timeout: float = PLAN_TIMEOUT):
        self.ws, self.end, self.timeout = Path(ws), time.monotonic() + budget, timeout
        self.cache: Dict[str, dict] = {}

    def stamp(self, rel: str):
        """What a kept plan was made from: the note (path, size, mtime), and what history.py's plan also reads: today's date, the settings file
        and the tool itself."""
        def of(*parts):
            try:
                st = self.ws.joinpath(*parts).stat()
                return (st.st_size, st.st_mtime_ns)
            except (OSError, ValueError):
                return None
        note = of(rel)
        if note is None:
            return None
        return (rel, note, dt.date.today().isoformat(), of("System", "garrick-settings.json"), of(*HISTORY_TOOL))

    def run(self, rel: str) -> Optional[dict]:
        tool = self.ws.joinpath(*HISTORY_TOOL)
        left = self.end - time.monotonic()
        if left <= 0 or not tool.is_file() or not rel or rel.startswith(("/", "~")) or ".." in rel.split("/"):
            return None
        try:
            r = subprocess.run([sys.executable, str(tool), "--root", str(self.ws), "dry-run", rel, "--json"], capture_output=True, text=True,
                               timeout=min(self.timeout, left), stdin=subprocess.DEVNULL, cwd=str(self.ws), env=dict(os.environ, GARRICK_HEADLESS="1"))
            data = json.loads(r.stdout)[0]
        except (OSError, ValueError, IndexError, TypeError, KeyError, subprocess.SubprocessError):
            return None
        return data if r.returncode == 0 and isinstance(data, dict) else None

    def plan(self, rel: str) -> dict:
        """{moves, before, after, still_over, case}: case is "" when entries would move, else a key of NO_MOVE."""
        if rel in self.cache:
            return self.cache[rel]
        stamp = self.stamp(rel) if Planner.kept is not None else None
        if stamp is not None and stamp in Planner.kept:
            self.cache[rel] = Planner.kept[stamp]
            return self.cache[rel]
        data = self.run(rel)
        out = {"moves": 0, "before": 0, "after": 0, "still_over": False, "case": "unknown", "skipped": ""}
        if data is not None:
            skipped = str(data.get("skipped") or "")
            try:
                out.update(moves=int(data.get("entries_moved") or 0), before=int(data.get("words_before") or 0),
                           after=int(data.get("words_after") or 0), still_over=bool(data.get("still_over")), skipped=skipped)
            except (TypeError, ValueError):
                data = None
            if data is not None and (skipped or out["moves"] <= 0):
                out["moves"] = 0
                try:
                    text = self.ws.joinpath(rel).read_text(encoding="utf-8")
                except (OSError, UnicodeDecodeError):
                    text = ""
                out["case"] = no_move_case(text, skipped)
            elif data is not None:
                out["case"] = ""
        self.cache[rel] = out
        if stamp is not None and out["case"] != "unknown":      # a plan that could not be made (a slow tool, a spent budget) is asked again
            if len(Planner.kept) >= KEPT_PLANS:
                Planner.kept.clear()
            Planner.kept[stamp] = out
        return out


# ---- saying a finding -------------------------------------------------------------------------------------------

def place(path: str) -> str:
    """A zone, a wiki or System as a sentence says it."""
    parts = path.split("/")
    if parts[0] == "Zones" and len(parts) > 1:
        return parts[1]
    if parts[0] == "Wikis" and len(parts) > 1:
        return "the %s wiki" % parts[1]
    return "System"


def stem(path: str) -> str:
    return re.sub(r"\.md$", "", path.rsplit("/", 1)[-1])


MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
DATE_PREFIX = re.compile(r"^(\d{2})(\d{2})(\d{2})\s*-\s*(.+)$")


def front(ws, path: str) -> dict:
    """title: and date: from a page's frontmatter, "" for what it lacks. Reads the head of one file of the workspace, and
    nothing when there is no workspace, no such file, or the path leads out of it."""
    if ws is None or not path:
        return {}
    try:
        full = (Path(str(ws)) / path).resolve()
        if Path(str(ws)).resolve() not in full.parents or not full.is_file():
            return {}
        head = full.read_bytes()[:4096].decode("utf-8", "replace")
    except OSError:
        return {}
    lines = head.split("\n")
    if not lines or lines[0].strip() != "---":
        return {}
    out = {}
    for line in lines[1:]:
        if line.strip() == "---":
            break
        m = re.match(r"^(title|date):\s*(.*?)\s*$", line)
        if m:
            out[m.group(1)] = m.group(2).strip("'\"")
    return out


def short_date(day: str, today: Optional[dt.date] = None) -> str:
    """`3 Mar`, with the year when it is not this year's, from an ISO day; "" when it is none."""
    try:
        d = dt.date.fromisoformat(str(day)[:10])
    except ValueError:
        return ""
    today = today or dt.date.today()
    return "%d %s%s" % (d.day, MONTHS[d.month - 1], "" if d.year == today.year else " %d" % d.year)


def meeting_subject(ws, path: str) -> Tuple[str, str]:
    """(the meeting's title, its day as `3 Mar`) for a meeting page: the page's `title:` and `date:`, else its file's name,
    less a leading YYMMDD, and that day."""
    meta = front(ws, path)
    name, day = stem(path), ""
    m = DATE_PREFIX.match(name)
    if m:
        name, day = m.group(4), "20%s-%s-%s" % m.group(1, 2, 3)
    return (meta.get("title") or name), short_date(meta.get("date") or day)


def memory_name(path: str) -> str:
    """What names a memory index in a sentence: the folder it lives in, or the one above a folder called `memory`; a folder an
    assistant named after a path (`-Users-jo-Acme`) by its last word."""
    folder = Path(path).parent
    name = folder.parent.name if folder.name == "memory" and folder.parent.name else folder.name
    return (name.rsplit("-", 1)[-1] if name.startswith("-") else name) or "memory"


def subject(plain: str, item: dict, ws=None) -> str:
    """What a finding is about, as a name a sentence can quote: never a path."""
    path = str(item["path"])
    if plain == "meeting-long":
        return meeting_subject(ws, path)[0]
    if plain in ("note-long", "resume-long") + HISTORY_KINDS:
        return note_name(path)[0]
    if plain == "todo-long":
        return "%s to-do list" % place(path)
    if plain == MEMORY:
        return "the memory index of %s" % memory_name(path)
    if plain == "hooks-blocked":
        return place(path)
    name, where = file_place(path)
    return name or where


def file_hash(ws, path: str) -> str:
    """Twelve hex digits of the finding's file, so a page can tell that the file changed: "" for no file or no workspace."""
    if ws is None or not path:
        return ""
    try:
        full = (Path(str(ws)) / path).resolve()
        if Path(str(ws)).resolve() not in full.parents or not full.is_file():
            return ""
        return hashlib.sha1(full.read_bytes()).hexdigest()[:12]
    except OSError:
        return ""


def plain_details(plain: str, item: dict, ws=None) -> str:
    """The Details of a long page, in plain words: its name and place, then the figure and the limit. No setting name and no
    Markdown. The check's own text goes under it only where the kind has no plain reading."""
    path, text = str(item["path"]), str(item.get("message") or item.get("line") or "")
    where = place(path)
    if plain == "meeting-long":
        title, day = meeting_subject(ws, path)
        m, aim = re.search(r"body is (\d+) words, over the (\d+) of", text), re.search(r"about (\d+) words", text)
        return "“%s”%s, in %s. %s words; the limit is %s%s." % (
            title, ", " + day if day else "", where, m.group(1), m.group(2), ", and a meeting page aims at about %s" % aim.group(1) if aim else "")
    if plain in ("note-long", "resume-long"):
        m = (NOTE_RE if plain == "note-long" else RESUME_RE).search(text)
        limit = re.search(r"over the (\d+) of", text)
        name = note_name(path)[0]
        what = "“%s”" % name if plain == "note-long" else "The resume point of “%s”" % name
        return "%s, in %s. %s words%s." % (what, where, m.group(1), "; the limit is %s" % limit.group(1) if limit else "")
    if plain == "todo-long":
        m = re.search(r"(\d+) lines? (?:is|are) longer than (\d+) characters", text)
        return "%s in the %s to-do list %s over %s characters." % (
            "One line" if m.group(1) == "1" else "%s lines" % m.group(1), where, "is" if m.group(1) == "1" else "are", m.group(2))
    return text


def note_name(path: str) -> Tuple[str, bool]:
    """(the project's or the thread's name, whether it is a thread) for a hub or a thread note's path."""
    parts = path.split("/")
    return stem(path), "Threads" in parts


def wall_other(item: dict) -> str:
    """The other zone of a wall finding, from the quick check's text or Nurture's line; "" when neither names it."""
    for text in (item.get("message"), item.get("line")):
        m = WALL_OTHER_RE.search(str(text or ""))
        if m:
            return m.group(1)
    return ""


def said(plain: str, item: dict, ws=None) -> Tuple[str, str]:
    """(the sentence, the line on why) for a plain kind, with the figures from the finding. No path, setting name or
    command in either."""
    path, text = str(item["path"]), str(item.get("message") or item.get("line") or "")
    if plain == "wall":
        other = wall_other(item) or "another zone"
        here = place(path)
        return ("“%s” in %s points into private material from %s." % (stem(path), here, other),
                "%s stays out of %s. Take it out before anyone else sees the file." % (other[:1].upper() + other[1:], here))
    if plain == "note-long":
        name, thread = note_name(path)
        n = int(NOTE_RE.search(text).group(1))
        return ("The %s %s is getting long: %s words." % (name, "thread note" if thread else "project page", about(n)), WHY[plain])
    if plain == "resume-long":
        name, _ = note_name(path)
        n = int(RESUME_RE.search(text).group(1))
        return ("The resume point of %s is getting long: %s words." % (name, about(n)), WHY[plain])
    if plain == "todo-long":
        n = int(TODO_RE.search(text).group(1))
        return ("%s in the %s to-do list %s longer than an action should be." % (
            "One line" if n == 1 else "%d lines" % n, place(path), "is" if n == 1 else "are"), WHY[plain])
    if plain == "meeting-long":
        n = int(MEETING_RE.search(text).group(1))
        title, day = meeting_subject(ws, path)
        return ("The meeting note “%s”%s is longer than usual: %s words." % (title, ", " + day + "," if day else "", about(n)), WHY[plain])
    if plain == MEMORY:
        m = MEMORY_RE.search(text)
        name = memory_name(path)
        if m and m.group(1):
            return ("The memory index of “%s” is longer than it should be: %s characters." % (name, about(int(m.group(1).replace(",", "")))), WHY[plain])
        return ("The memory index of “%s” has lines that are longer than they should be." % name, WHY[plain])
    if plain == "attribution":
        return ("“%s” in %s has a question only you can answer." % (stem(path), place(path)), WHY[plain])
    if plain == "correction":
        return ("A correction in “%s” in %s is not finished." % (stem(path), place(path)), WHY[plain])
    if plain == "fix-failed":
        reason = held_reason(item)
        words = next((w for k, w in HELD_WORDS if k in reason), "Garrick could not make the change safely.")
        return ("A small fix to “%s” in %s could not be made." % (stem(path), place(path)), "%s %s" % (words, WHY[plain]))
    if plain == "parked-pointer":
        return ("A parked thread's memory pointer is still in the memory index: “%s”." % stem(path),
                "A parked thread's pointer belongs in the parked folder, so the index stays short for every session.")
    if plain == "wall-template":
        m = TEMPLATE_HINT.search(str(item.get("line") or ""))
        return ("“%s” in %s repeats wording from %s projects of %s." % (stem(path), place(path), m.group(1), m.group(2)),
                "The same wording is in %s notes of this zone, so it may be text from an old note template." % m.group(3))
    if plain in HISTORY_KINDS:
        name, thread = note_name(path)
        what = "thread note" if thread else "project page"
        file = (HOLD_FOREIGN.match(held_reason(item)) or HOLD_HEADING.match(held_reason(item)) or [None, ""])[1]
        if plain == "history-foreign":
            return ("The page “%s” is not a history file of the %s %s." % (file, name, what),
                    "Its older entries cannot move while that page holds the name they need. Rename it, or let Garrick use the next free name.")
        if plain == "history-heading":
            return ("The history page “%s” of the %s %s opens with a different heading than Garrick writes." % (file, name, what),
                    "Garrick adds only to a history page written the way it writes them. Correct the heading, or move its entries to a page of their own.")
        return ("The %s %s has no dividing line under its state of play." % (name, what),
                "Older entries move from below a line of three dashes under State of play. Without it Garrick cannot tell where they start.")
    if plain == "hooks-blocked":
        where = place(path)
        return ("%s does not check the walls before a commit." % ("The %s zone" % where if path.startswith("Zones/") else where[:1].upper() + where[1:]),
                WHY[plain])
    raise KeyError(plain)


def file_place(path: str) -> Tuple[str, str]:
    """(the file's name, where it is in words) for a finding's path; the name is "" when the path is no file (no extension on its
    last part). Never a path or a command."""
    last = path.rsplit("/", 1)[-1]
    name = re.sub(r"\.[A-Za-z0-9]{1,5}$", "", last) if re.search(r"\.[A-Za-z0-9]{1,5}$", last) else ""
    return name if name and not re.search(r"[`<>|$]", name) else "", place(path)


def other_sentence(path: str) -> str:
    name, where = file_place(path)
    if name:
        return "A check found something in “%s” in %s." % (name, where)
    return "A check found something in %s." % where


def other_phrase(item: dict) -> str:
    """The request *Ask my assistant to fix it* hands over: the file's name, its place and the kind's plain sentence, and
    never the check's own text, which may name a file of another place. The assistant reads the check itself."""
    return ("%s Look at it, fix it if the fix is plain, and show me the change before anything is committed."
            % other_sentence(str(item["path"])))


def handoff_phrase(plain: str, answer: str, item: dict) -> str:
    """The request an answer that needs judgment hands to the assistant. It carries the finding's kind, its path and
    its zones, and never the check's wording: a wall finding's request names the file and the two zones and nothing
    the check repeated."""
    path = str(item["path"])
    if plain == "wall":
        other = wall_other(item) or "another zone"
        return ("Take the private material from %s out of %s. The file is in %s, which is walled from it. "
                "Show me the change before anything is committed." % (other, path, place(path)))
    if plain == "note-long":
        return ("Split the long sections of %s into their own notes in the %s's folder, link them from it, and show me the change "
                "before anything is committed." % (path, "thread" if "/Threads/" in path else "project"))
    if plain == "resume-long":
        return "Shorten the Resume here block of %s so it fits its word limit. Show me the shorter one and change nothing until I say yes." % path
    if plain == "todo-long":
        return ("Shorten the long lines of %s to one action each, and move what came of each into its thread's dated entry. "
                "Show me the change before anything is committed." % path)
    if plain == "fix-failed":
        return "Make the small fix that Nurture holds back for %s, and show me the change before anything is committed." % path
    if plain == "attribution":
        return ("Ask me the question Nurture holds about %s, and with my answer make the change. Show me the change before anything "
                "is committed." % path)
    if plain == "correction":
        return "Finish the correction that Nurture holds back for %s, and show me the change before anything is committed." % path
    if plain == "hooks-blocked":
        return ("The repository %s has a commit hook of mine, so Garrick's wall check could not be installed. Add the line "
                "python3 <workspace>/System/tools/check.py --staged --walls-only to my hook, keep the rest of it as it is, "
                "and show me the change before anything is committed." % path)
    if plain == "parked-pointer":
        return ("Make the fix Nurture holds for the parked thread's memory pointer %s, and show me the change before anything is "
                "committed." % path)
    if plain == "wall-template":
        other = wall_other(item) or "another zone"
        if answer == "one-by-one":
            return ("List the wall findings of %s one by one, each by the file it names and its zone, and never the repeated words. "
                    "Change nothing." % path)
        return ("The wording of %s that the wall check holds against projects of %s may be the text of an old note template of mine. "
                "Take the template text from the notes of this zone that hold it, and never open a note of %s. Check the text with me "
                "before you write it into System/templates.local/, or help me take it out of the notes. "
                "Show me the change before anything is committed." % (path, other, other))
    if plain == "history-foreign":
        file = (HOLD_FOREIGN.match(held_reason(item)) or [None, "a page"])[1]
        return ("The page %s in the history folder next to %s is not a history file of that note, so its older entries cannot move. "
                "Ask me whether to rename the page or let Garrick use the next free name, and show me the change before anything "
                "is committed." % (file, path))
    if plain == "history-heading":
        file = (HOLD_HEADING.match(held_reason(item)) or [None, "a page"])[1]
        return ("The history page %s next to %s has a heading that differs from the one Garrick writes. Correct the heading so it "
                "matches the others, and show me the change before anything is committed." % (file, path))
    if plain == "history-rule":
        return ("Add a line of three dashes under ## State of play in %s, above its older dated entries, so Garrick can move them to "
                "history. Show me the change before anything is committed." % path)
    if plain == MEMORY:
        return ("Shorten the memory index %s to under its limit: keep one line for each pointer, and move the pointers of parked or "
                "finished threads out. Show me the change before anything is committed." % path)
    if plain == "meeting-long":
        return ("Shorten the meeting page %s to who was there, the key points and the actions. Leave the transcript as it is. "
                "Show me the change before anything is committed." % path)
    raise KeyError(plain)


def bounded_request(kind: str, answer: str, rel: str) -> str:
    """The request a bounded answer hands the engine (page_action.py's `finding`): the file and the job, and never the check's
    wording. The engine adds the bound itself: only this file, no commit, nothing sent, shared or deleted."""
    if (kind, answer) == ("wall", "take-out"):
        return ("Take out of %s the links and the repeated wording that point into private material of another zone, so the wall "
                "check accepts the file. Keep the rest of the page as it is." % rel)
    if (kind, answer) == ("resume-long", "shorten"):
        return ("Shorten the Resume here block of %s so it fits its word limit. Keep what the next reader needs to take the work "
                "up again." % rel)
    if (kind, answer) == ("meeting-long", "shorten"):
        return ("Shorten the meeting page %s to who was there, the key points and the actions. Leave the transcript as it is." % rel)
    if (kind, answer) == ("fix-failed", "fix-now"):
        return "Make the small fix that Nurture holds back for %s." % rel
    if (kind, answer) == ("note-long", "split"):
        return ("Split the long sections of %s into their own notes in the %s's folder, link them from it, and keep the rest of the "
                "page as it is." % (rel, "thread" if "/Threads/" in rel else "project"))
    if (kind, answer) == (OTHER, "fix-now"):
        return ("Run the quick check on %s, and fix what it reports for that page. Change nothing else on it." % rel)
    raise KeyError((kind, answer))


def bounded_todo_request(rel: str, threads) -> str:
    """The engine's request for a to-do list's long lines (#626): `threads` are the thread notes the long lines' own links name,
    worked out and checked before the run. With none, the lines are shortened and nothing moves to a note."""
    if threads:
        return ("Shorten the long lines of %s to one action each, and keep their dates and tags. Move what came of each line into "
                "the dated entry of the thread note it names, which is one of the other files given. Change no other line." % rel)
    return "Shorten the long lines of %s to one action each, and keep their dates and tags. Change no other line." % rel


def bounded_correction_request(old: str, new: str) -> str:
    """The engine's request to finish a correction (#626): the value, and the files it is given, nothing more."""
    return ('Change "%s" to "%s" in every file you are given, wherever it stands as that value and never inside a longer word. '
            'Do not write that the value was ever different. Change nothing else.' % (old, new))


CORRECT_LINE = re.compile(r'^Correct "([^"\n]{1,200})" to "([^"\n]{1,200})": ')


def correction_values(item: dict):
    """(old, new) a standing correction finding holds in its line (Nurture's `say_correction`), or None for one that holds
    no values, such as a held file or a refused commit: those stay with a visible assistant."""
    m = CORRECT_LINE.match(str(item.get("line") or ""))
    return (m.group(1), m.group(2)) if m and m.group(1) != m.group(2) else None


# The first line of the commit a bounded edit makes, by kind and answer: one fixed sentence, never a path or a page's name.
BOUNDED_MESSAGE = {("note-long", "split"): "Split a long note into its own notes", (OTHER, "fix-now"): "Fix a page",
                   ("todo-long", "shorten"): "Shorten the long lines of a to-do list", ("correction", "finish"): "Finish a correction"}


def bounded_new_in(kind: str, answer: str, rel: str) -> str:
    """The one folder a bounded edit may create new notes in, from the workspace: a split's is the folder of the note it splits."""
    if (kind, answer) == ("note-long", "split"):
        return rel.rsplit("/", 1)[0]
    return ""


def bounded_said(kind: str, ws, rel: str) -> str:
    """One plain sentence for a bounded edit that was made and committed."""
    if kind == "meeting-long":
        title, _ = meeting_subject(ws, rel)
        try:
            body = (Path(str(ws)) / rel).read_text(encoding="utf-8", errors="replace")
            body = body.split("\n---\n", 1)[1] if body.startswith("---") and "\n---\n" in body else body
            return "Shortened “%s” to %s words." % (title, about(len(body.split())))
        except (OSError, IndexError):
            return "Shortened “%s”." % title
    if kind == "resume-long":
        return "Shortened the resume point of %s." % note_name(rel)[0]
    if kind == "wall":
        return "Took the private material out of “%s”." % stem(rel)
    if kind == "note-long":
        return "Split the long sections of “%s” into their own notes." % note_name(rel)[0]
    if kind == "todo-long":
        return "Shortened the long lines of the %s to-do list." % place(rel)
    if kind == "correction":
        return "Finished the correction in %s." % place(rel)
    if kind == OTHER:
        return "Made the change to “%s”." % stem(rel)
    return "Made the small fix to “%s”." % stem(rel)


def free_prefix(plain: str, item: dict) -> str:
    """What goes before the user's own words when the free-text answer is sent: the kind, the path and the zones."""
    path = str(item["path"])
    label = {"wall": "a private-material finding", "note-long": "a note that is too long", "resume-long": "a resume point that is too long",
             "todo-long": "a to-do line that is too long", "meeting-long": "a meeting page that is too long",
             "memory-long": "a memory index that is too long", "hooks-blocked": "a commit hook of yours that is in the way", "fix-failed": "a small fix that was held back",
             "attribution": "a question about where a page belongs", "correction": "a correction that is not finished",
             "history-foreign": "a long note whose history page has the wrong name", "history-heading": "a long note whose history page has another heading",
             "history-rule": "a long note with no dividing line", "wall-template": "a private-material finding that may be an old template",
             "parked-pointer": "a parked thread's memory pointer"}.get(plain, "a check finding")
    if plain in ("wall", "wall-template"):
        return "About %s in %s (%s, from %s): " % (path, place(path), label, wall_other(item) or "another zone")
    return "About %s (%s): " % (path, label)


def other_files(item: dict) -> List[str]:
    """The files a wall finding names in the other zone, from the check's text, for Show me both texts."""
    other = wall_other(item)
    text = str(item.get("message") or "")
    found = []
    for p in NOTE_PATH_RE.findall(text):
        if p != item["path"] and (not other or p.startswith("Zones/%s/" % other)) and p not in found:
            found.append(p)
    return found[:1]


def question(item: dict, scope: str, plan: Optional[dict] = None, ws=None) -> dict:
    """One finding as a question. `item` holds kind (Nurture's), path, line and check from the record, and message,
    the quick check's own text, where the card has it. `plan` is the note's plan for a long note (Planner.plan), None
    when none was asked for: the kind's own answers, as before."""
    plain = plain_kind(item)
    if plain == HOOKS:
        plain = "hooks-blocked"      # only a finding Garrick could not fix itself is ever made a question
    elif plain == MECHANICAL and held_reason(item):
        plain = "fix-failed"
    path = str(item["path"])
    details = str(item.get("message") or item.get("line") or "")
    if plain == "wall" and not item.get("listed"):
        return unlisted_wall(item, scope)
    if plain == "wall-template":
        item = dict(item, message=str(item.get("line") or ""))      # the quick check's text names a project of the other zone: only Nurture's line, counts alone, is read
        details = item["message"]
    which = which_other(item) if plain not in PLAIN_KINDS else ""
    q = {"id": plain or "other", "scope": scope, "path": path, "key": later_key(plain or "other", path, which), "details": details,
         "recommended": "", "other": wall_other(item) if plain in ("wall", "wall-template") else "",
         "subject": subject(plain, item, ws) if plain else (file_place(path)[0] or place(path)), "fh": file_hash(ws, path)}
    if plain not in PLAIN_KINDS:
        answers = []
        for a in ANSWERS_OTHER:
            a = dict(a)
            if a["action"] == "keep" and not keepable_path(path):
                continue            # the verb would refuse it: only a page of a zone or a wiki can be left as it is
            if a["action"] == "handoff":
                a["phrase"] = other_phrase(item)
                if a["id"] in BOUNDED[OTHER] and keepable_path(path) and path.endswith(".md"):      # one page of a zone or a wiki (#626)
                    a["req"] = {"verb": "finding", "kind": OTHER, "path": path, "answer": a["id"]}
            else:
                # the executor's request has three fields and no more: the finding's own mark rides in the answer, `later-<which>`
                # or `keep-<which>`
                a["req"] = {"verb": "finding", "kind": OTHER, "path": path, "answer": ("keep-" if a["action"] == "keep" else "later-") + which}
            answers.append(a)
        q.update(tag=str(item.get("title") or "Check finding"), sentence=other_sentence(path), why=OTHER_WHY, answers=answers,
                 free=free_prefix("", item), recommended=answers[0]["id"])
        return q
    sentence, why = said(plain, item, ws)
    if plain in ("meeting-long", "note-long", "resume-long", "todo-long"):
        q["details"] = details = plain_details(plain, item, ws)
    table = ANSWERS[plain]
    if plain == "note-long" and plan is not None:
        if plan["moves"] > 0:
            n = plan["moves"]
            why = "%d older entr%s would move, taking the page from %s words to %s words.%s %s" % (
                n, "y" if n == 1 else "ies", about(plan["before"]), about(plan["after"]),
                " The move alone will not bring it under its limit." if plan["still_over"] else "", why)
        else:
            table = ANSWERS_NO_MOVE[plain]
            plain_why, technical = NO_MOVE[plan["case"]]
            why = plain_why
            q["details"] = "%s\n%s" % (details, technical % plan["skipped"] if "%s" in technical else technical)
    answers = []
    for a in (wall_answers(scope) if plain == "wall" else table):
        a = dict(a)
        if a["action"] == "keep" and not keepable_path(path):
            continue                # the verb would refuse it (#623): a page outside a zone or a wiki cannot be left as it is
        if a["action"] == "handoff":
            a["phrase"] = handoff_phrase(plain, a["id"], item)
            # a bounded edit in the finding's own zone (#592): the page asks the engine first. A page outside a zone or a wiki
            # (a project kept under System/) is in no repository the engine commits in: a visible handoff with its phrase (#623)
            if a["id"] in BOUNDED.get(plain, ()) and keepable_path(path):
                a["req"] = {"verb": "finding", "kind": plain, "path": path, "answer": a["id"]}
                if plain == "correction":       # the values ride with the request, checked against the record when it runs
                    vals = correction_values(item)
                    if vals:
                        a["req"].update(old=vals[0], new=vals[1])
                    else:
                        del a["req"]            # a held or refused correction holds no values: a visible assistant
        elif a["action"] == "open":
            a["reqs"] = [{"verb": "note-open", "path": path}]
        elif a["action"] in ("look", "allow"):
            pass
        else:
            a["req"] = {"verb": "finding", "kind": plain, "path": path, "answer": a["id"]}
        answers.append(a)
    for a in answers:
        fb = FALLBACKS.get(plain, {}).get(a["id"])
        if fb:
            f = dict(next(x for x in ANSWERS_NO_MOVE[plain] if x["id"] == fb))
            f["phrase"] = handoff_phrase(plain, fb, item)
            if fb in BOUNDED.get(plain, ()) and keepable_path(path):
                f["req"] = {"verb": "finding", "kind": plain, "path": path, "answer": fb}
            a["fallback"] = f
    q.update(tag=TAGS[plain], sentence=sentence, why=why, answers=answers, free=free_prefix(plain, item), recommended="" if plain in ("wall", "wall-template") else answers[0]["id"])
    if plain == "wall":
        q["wallfile"] = path
    return q


def unlisted_wall(item: dict, scope: str) -> dict:
    """A wall finding that the last Nurture run holds and this page's quick check does not list. The page build runs no check,
    so the question says where the finding is, and the page's own look (`walls-look`, in the app) names the file when the
    question opens. The file is not in the page's markup: the page showed only a count of these (#525). The app asks nothing of it until that look has answered (#900):
    it is named, or it left (`walls_gone`), or it stays with Check again and Skip."""
    place_ = place(str(item["path"]))
    ask = str(item.get("ask") or "nurture the context")
    answers = wall_answers(scope)
    for a in answers:
        if a["id"] == "take-out":
            a["phrase"] = ask
            a["does"] = "Your assistant goes through the wall findings of this place with you."
    return {"id": "wall", "scope": scope, "path": "", "key": later_key("wall", str(item["path"])), "other": "",
            "tag": TAGS["wall"], "sentence": "A file in %s points into private material from another zone." % place_,
            "why": "Another zone stays out of %s. The last Nurture run found it; this page's quick check does not list it." % place_,
            "details": "From the last Nurture run. The app checks the file when this question opens.",
            "answers": answers, "free": "About a private-material finding in %s: " % place_, "recommended": ""}


_READS = None


def _reads():
    """status_reads.py, loaded from beside this file: the one reader of the Nurture record the queue is built from."""
    global _READS
    if _READS is None:
        here = Path(__file__).resolve().parent
        sys.path.insert(0, str(here))
        spec = importlib.util.spec_from_file_location("garrick_queue_status_reads", str(here / "status_reads.py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _READS = mod
    return _READS


def wall_paths_read(tool, ws: Path, paths: List[str]) -> Dict[str, str]:
    """{path: the hash of the file} for each of `paths` the whole check reads: a text file of a project (the walk check_walls makes, less what it
    leaves out), or a page of a wiki. A file that is gone, is a link, cannot be read or is left out of the check has no entry: a check that does
    not read a file says nothing about it."""
    view = tool.discover(ws)
    skip = tool.unchecked(view)
    covered = {str(p) for project, _ in view.projects for p in tool.walk_files(project, skip)} | {str(p) for p in tool.form_candidates(view)}
    out = {}
    for rel in paths:
        full = ws / rel
        if (str(full) in covered and full.is_file() and not full.is_symlink() and full.suffix.lower() in tool.TEXT_SUFFIXES
                and tool.read_text(full) is not None and file_hash(ws, rel)):
            out[rel] = file_hash(ws, rel)
    return out


def walls_gone(ws, place: str, tool, today: Optional[dt.date] = None) -> List[str]:
    """The keys of the wall findings the last Nurture record holds for `place` that a whole check no longer finds (#900): the one evidence the app
    takes a finding the quick check does not list out of the queue on. `tool` is the workspace's check.py. Read only.

    It fails closed: [] for anything short of a check that ran to its end. The check is Nurture's own, every check with the comparison of
    wording, since Nurture's wall kind takes findings of more than one check; a check that stopped settles nothing. A file must be one that check
    reads, and be the same before and after it. A finding on the file, of the walls check or in the words of a wall, keeps its key."""
    try:
        ws = Path(str(ws)).resolve()
        S = _reads()
        getattr(S, "_NURTURE", {}).pop(ws, None)
        history, _ = S.debt_history(ws, today or dt.date.today())
        if not history:
            return []
        paths = sorted({str(i["path"]) for i in S.forecast_items(ws, history[-1][0]) if plain_kind(i) == "wall" and str(i["scope"]) == place and i["path"]})
        before = wall_paths_read(tool, ws, paths)
        if not before:
            return []
        words = tuple(S.nurture_lib(ws)[0].WALL_WORDS)
        found = tool.run_checks(ws)
        if not words or any("the check stopped" in f.message for f in found):
            return []
        standing = {re.sub(r":\d+$", "", f.path) for f in found if f.check == "walls" or any(w in f.message for w in words)}
        after = wall_paths_read(tool, ws, sorted(before))
        return [later_key("wall", p) for p in sorted(before) if p not in standing and after.get(p) == before[p]]
    except Exception:
        return []


def wall_answers(scope: str) -> List[dict]:
    """The three answers of a wall question, in order, each with what the page needs to ask it (#548, #550)."""
    out = []
    for a in ANSWERS["wall"]:
        a = dict(a)
        if a["action"] == "look":
            a["req"] = {"verb": "walls-look", "place": scope}       # the page adds the file and the finding it was told of
        elif a["action"] == "allow":
            a["req"] = {"verb": "walls-allow"}                      # and the finding and the file's blob that it was shown
        out.append(a)
    return out


def forecast_questions(items: List[dict], hidden: set, ws=None, planner=None, kept=None, kept_out=None) -> Dict[str, List[dict]]:
    """The queue of each scope, from the forecast's findings: the list the scope's line on the card counts, less
    what Not now has put off (a wall finding and missing commit hooks are never put off, whatever a file says). The mechanical ones are not
    asked: the nightly run makes them, and one it held back is asked as fix-failed (#550). With `ws`, a long note is asked from its plan (#539); without it, from its kind. A `planner` shared by several calls spends one budget for all of them."""
    out: Dict[str, List[dict]] = {}
    if planner is None and ws is not None:
        planner = Planner(ws)
    kept = kept or {}
    auto = ws is not None and tidy_mode(ws) == "auto"       # with no workspace, or `tidy` on `ask`, today's questions stand
    here = auto and tidy_present()      # a build nobody asked for tidies nothing, so it hides no page that is still to be tidied
    tried = tidy_tried(ws) if here else {}
    done = tidy_read(ws)["done"] if auto else []
    walled = {str(i["path"]) for i in items if plain_kind(i) in ("wall", "wall-template")}       # a page with a wall finding has no question of its own
    for item in items:
        plain = plain_kind(item)
        if plain in ("attribution", "correction") and str(item["path"]) in walled:
            continue
        if plain == MECHANICAL and (not held_reason(item) or history_wait(item)):
            continue                # the nightly run makes it, and the card shows nothing (#550); a held history move is tried again (#661)
        if plain == MECHANICAL:
            plain = "fix-failed"
        if plain == HOOKS:
            if not hooks_blocked(ws, str(item["path"])):
                continue            # automatic: the update and the nightly run install it; it is never asked
            plain = "hooks-blocked"
        if plain not in NEVER_LATER and (plain in PLAIN_KINDS or not plain) and later_key(plain or OTHER, str(item["path"])) in hidden:
            continue
        if plain not in PLAIN_KINDS and later_key(plain or OTHER, str(item["path"]), which_other(item)) in hidden:
            continue                # this finding was put off; an older key, made with no `which`, hid them all and still does
        if kept and plain in PLAIN_KINDS + ("",) :
            ident = plain or OTHER
            if ident in KEEPABLE:
                key = later_key(ident, str(item["path"]), which_other(item) if ident == OTHER else "")
                now = file_hash(ws, str(item["path"]))
                if now and kept.get(key) == now:
                    if kept_out is not None and not any(r.get("key") == key for r in kept_out):
                        kept_out.append(keep_record(ident, item, key, ws))
                    continue            # left as it is by the user, and the file is as it was
        plan = planner.plan(str(item["path"])) if planner is not None and plain == "note-long" else None
        if auto and plain in TIDY_KINDS and keepable_path(str(item["path"])):
            now = file_hash(ws, str(item["path"]))
            if here and now and now not in tried.get(later_key(plain, str(item["path"])), ()):
                if plain != "note-long" or planner is None or plan["moves"] > 0:
                    continue            # Garrick tidies it itself, with the user present (#763); a try that did not do it is asked below
            if now and any(r.get("path") == str(item["path"]) and r.get("after") == now and r.get("count") == finding_count(plain, item) for r in done):
                continue                # the page is as the tidy-up left it and this is the finding it was made from: the check has not run since
        out.setdefault(str(item["scope"]), []).append(question(item, str(item["scope"]), plan, ws))
    settle(out)
    return out


def keep_record(plain: str, item: dict, key: str, ws=None) -> dict:
    """One finding the user left as it is, for the card's *Kept by you*: the plain sentence (never a path), the place, and
    what Undo sends. The path stays in the row, as an allowance's does, so the request can name the file."""
    path = str(item["path"])
    sentence = other_sentence(path) if plain == OTHER else said(plain, item, ws)[0]
    return {"kind": plain, "path": path, "key": key, "which": which_other(item) if plain == OTHER else "", "sentence": sentence}


def settle(out: Dict[str, List[dict]]) -> None:
    """The order of each scope's queue and the page's own key for each question: a wall finding first, always, then the
    oldest first by the day the question was asked or the decision made (#542); what has no day (a finding of the last
    Nurture run) follows, by kind and path. Two questions with one kind and path stay two."""
    rank = {k: i for i, k in enumerate(PLAIN_KINDS)}
    for qs in out.values():
        qs.sort(key=lambda q: (q["id"] not in ("wall", "wall-template"), 0 if q.get("age") else 1, q.get("age") or "", rank.get(q["id"], len(rank)), q["path"]))
        taken: Dict[str, int] = {}
        for q in qs:
            base = q["key"] + ("-" + hashlib.sha1(q["other"].encode("utf-8", "surrogatepass")).hexdigest()[:6] if q.get("other") else "")
            taken[base] = taken.get(base, 0) + 1
            q["gk"] = base if taken[base] == 1 else "%s.%d" % (base, taken[base])


# ---- Tidy-ups that are not asked (#763) ---------------------------------------------------------------------------
# The setting `tidy` in System/garrick-settings.json: `auto` (the default) or `ask`. Any other value counts as `ask`. With `auto`, a
# long note's older entries move to history, and a Resume here block is shortened by the bounded edit (#626): one file, one commit
# through the wall check, with Undo. A meeting page, a to-do list and the memory index are never tidied this way: they stay questions.
# Only a page build the user asked for starts it (tidy_build_signal): never a headless job, the nightly run, a background process or
# the app's own rebuild. A file left as it is (#535) is never touched; a tidy-up that meets another session's write writes nothing
# (tidy_clear); a try that fails, or leaves the file still over its limit, is asked as it was before. The page owns
# System/generated/status-tidy.json: each tidy-up it made, and the hashes of the file before and after, so a file is tried once.

def tidy_present() -> bool:
    """Whether somebody is there to see a tidy-up and undo it: the build was one the user asked for (TIDY_BUILD is 1), and no
    nightly job (GARRICK_HEADLESS) or background process (GARRICK_BACKGROUND) is running it. Anything else is nobody present."""
    env = os.environ
    return env.get(TIDY_BUILD) == "1" and not env.get("GARRICK_HEADLESS") and not env.get("GARRICK_BACKGROUND")


def tidy_build_signal(asked: bool, same_flags: bool = False, reuse_check=None, settle=None) -> bool:
    """Set, or clear, the one signal that a build is one the user asked for, and say whether it is. A page build called it first,
    with what its command line said, until 0.98.0; no entry calls it since no page is built. The signal is cleared at once, so a value left in the environment by anything else never
    counts; it is set only for a build that was asked for (`--asked`, which the app passes for its Refresh and nothing else)
    and that is none of: the nightly run or a tool's rebuild (`--same-flags`), a rebuild that keeps the check's last result
    (`--reuse-check`, the app's own rebuild after an action), a burst of requests (`--settle`), a headless job
    (GARRICK_HEADLESS) or a background process (GARRICK_BACKGROUND)."""
    os.environ.pop(TIDY_BUILD, None)
    env = os.environ
    on = bool(asked) and not same_flags and reuse_check is None and not settle and not env.get("GARRICK_HEADLESS") \
        and not env.get("GARRICK_BACKGROUND")
    if on:
        env[TIDY_BUILD] = "1"
    return on


def tidy_clear(ws, job: dict) -> str:
    """"" when a tidy-up may write its page: the page is as the finding read it, and its zone or wiki holds no change that is not
    committed. Otherwise one plain reason, and nothing is written. Another session's write (a change to the page since the
    finding, an uncommitted change anywhere in its repository, a repository git cannot read) is never taken into a tidy-up's
    commit and never put back: the tidy-up stands aside and the page becomes a question."""
    rel = str(job["path"])
    if file_hash(ws, rel) != job["before"]:
        return "the page changed since it was read"
    parts = rel.split("/")
    folder = Path(str(ws)).joinpath(*parts[:2])
    try:
        r = subprocess.run(["git", "-C", str(folder), "status", "--porcelain", "--untracked-files=all"], capture_output=True, text=True,
                           timeout=60, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return "git did not answer"
    if r.returncode != 0:
        return "git did not answer"
    if r.stdout.strip():
        return "another session has changes here that are not saved yet"
    return ""


def finding_count(plain: str, item: dict) -> int:
    """The figure a length finding names (words over the limit), 0 when it names none: what tells the finding a tidy-up was made
    from from a fresh one made after it."""
    rx = {"note-long": NOTE_RE, "resume-long": RESUME_RE}.get(plain)
    m = rx.search(str(item.get("message") or item.get("line") or "")) if rx else None
    return int(m.group(1)) if m else 0


def tidy_mode(ws) -> str:
    """"auto" unless the setting says otherwise; "ask" for `ask` and for any value this does not know."""
    try:
        data = json.loads(Path(str(ws)).joinpath("System", "garrick-settings.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        return "auto"
    except (OSError, ValueError):
        return "ask"
    if not isinstance(data, dict) or "tidy" not in data:
        return "auto"
    return "auto" if data["tidy"] == "auto" else "ask"


def tidy_read(ws) -> dict:
    try:
        data = json.loads(Path(str(ws)).joinpath(*TIDY_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"done": [], "tried": {}}
    done, tried = (data.get("done"), data.get("tried")) if isinstance(data, dict) else (None, None)
    return {"done": [r for r in done if isinstance(r, dict)] if isinstance(done, list) else [],
            "tried": {k: [h for h in v if isinstance(h, str)] for k, v in tried.items() if isinstance(k, str) and isinstance(v, list)}
            if isinstance(tried, dict) else {}}


def tidy_tried(ws) -> Dict[str, List[str]]:
    return tidy_read(ws)["tried"]


def tidy_write(ws, data: dict) -> None:
    path = Path(str(ws)).joinpath(*TIDY_FILE)
    path.parent.mkdir(parents=True, exist_ok=True)
    doc = {"version": 1, "done": data["done"][-TIDY_ROWS:], "tried": data["tried"]}
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=path.name + ".")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(doc, f, sort_keys=True)
        os.replace(tmp, str(path))
    except OSError:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def tidy_jobs(ws, items: List[dict], today: Optional[dt.date] = None, planner=None) -> List[dict]:
    """The findings Garrick tidies itself, in order, each once: only with the setting on `auto`, only with somebody present
    (tidy_present), never a page the user left as it is or put off, never a file tried at this very state, and a long note only
    when its plan moves something. Two kinds only, a note and a Resume here block, and each edits the one file of its finding."""
    if not tidy_present() or tidy_mode(ws) != "auto":
        return []
    hidden, kept, tried = later_hidden(ws, today), kept_hashes(ws), tidy_tried(ws)
    planner = planner or Planner(ws)
    out, seen = [], set()
    for it in items:
        plain, path = plain_kind(it), str(it.get("path") or "")
        if plain not in TIDY_ANSWER or not keepable_path(path) or not path.endswith(".md") or (plain, path) in seen:
            continue
        key, now = later_key(plain, path), file_hash(ws, path)
        if not now or key in hidden or kept.get(key) == now or now in tried.get(key, ()):
            continue
        if plain == "note-long" and planner.plan(path)["moves"] <= 0:
            continue
        seen.add((plain, path))
        out.append({"kind": plain, "path": path, "key": key, "before": now, "count": finding_count(plain, it)})
    return out


def tidy_commit(ws, rel: str) -> Tuple[str, str]:
    """(the head commit, the zone's folder from the workspace) of the repository a page is in; ("", "") when git does not say."""
    parts = rel.split("/")
    folder = Path(str(ws)).joinpath(*parts[:2])
    try:
        r = subprocess.run(["git", "-C", str(folder), "rev-parse", "HEAD"], capture_output=True, text=True, timeout=20, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return "", ""
    sha = r.stdout.strip()
    return (sha, "/".join(parts[:2])) if r.returncode == 0 and re.fullmatch(r"[0-9a-f]{40}", sha) else ("", "")


def tidy_own_commit(ws, rel: str, head: str) -> str:
    """The one commit made since `head` that touches the page and carries the bounded trailer: the tidy-up's own, even when another
    session committed in the same repository meanwhile. "" when there is none or more than one, so no row names a commit that is
    not the tidy-up's."""
    parts = rel.split("/")
    folder = Path(str(ws)).joinpath(*parts[:2])
    if not re.fullmatch(r"[0-9a-f]{40}", head or ""):
        return ""
    try:
        r = subprocess.run(["git", "-C", str(folder), "log", "--format=%H", "--grep=^Garrick-Bounded: [0-9a-f]\\{8\\}$", "%s..HEAD" % head,
                            "--", "/".join(parts[2:])], capture_output=True, text=True, timeout=20, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return ""
    found = [x for x in r.stdout.split() if re.fullmatch(r"[0-9a-f]{40}", x)]
    return found[0] if r.returncode == 0 and len(found) == 1 else ""


def tidy_run(ws, items: List[dict], today: Optional[dt.date] = None, answer=None, planner=None, token: str = "") -> List[dict]:
    """Tidy each of tidy_jobs through the page's own verb `finding` (page_action.answer_finding): the history move, or the bounded
    edit, each committed through the wall check. Returns the rows made. A try that is refused, unavailable or raises is not a row;
    the file's state is kept so that it is tried once and then asked. `answer(ws, req, today)` stands in for the verb in a test.
    `token` is the run's own lock, touched between jobs so that a long queue is not taken for a dead run."""
    today = today or dt.date.today()
    jobs = tidy_jobs(ws, items, today, planner)
    if not jobs:
        return []
    if answer is None:
        answer = _verb()
    made = []
    for job in jobs:
        if token:
            tidy_touch(ws, token)
        data = tidy_read(ws)
        tried = data["tried"].setdefault(job["key"], [])
        if job["before"] not in tried:
            tried.append(job["before"])
        blocked = tidy_clear(ws, job)
        if blocked:                               # another session's write: nothing is written, and the page is asked, at both states
            now = file_hash(ws, job["path"])
            if now and now not in tried:
                tried.append(now)
            tidy_write(ws, data)
            continue
        tidy_write(ws, data)                      # written first: a run that dies in the middle is not tried again at this state
        head = tidy_commit(ws, job["path"])[0]
        req = {"verb": "finding", "kind": job["kind"], "path": job["path"], "answer": TIDY_ANSWER[job["kind"]]}
        try:
            got = answer(ws, req, today)
        except Exception:
            continue
        if isinstance(got, dict) and (got.get("unavailable") or not got.get("ok", True) and not got.get("commit")):
            continue
        if isinstance(got, dict) and got.get("commit"):
            commit, repo = got.get("commit"), got.get("repo")
        else:
            commit, repo = tidy_own_commit(ws, job["path"], head), "/".join(job["path"].split("/")[:2])
        after = file_hash(ws, job["path"])
        if not commit or not repo or not after or after == job["before"]:
            continue
        data = tidy_read(ws)
        data["tried"].setdefault(job["key"], []).append(after)
        row = {"kind": job["kind"], "path": job["path"], "commit": commit, "repo": repo, "after": after, "count": job["count"],
               "at": dt.datetime.now().isoformat(timespec="seconds")}
        data["done"].append(row)
        tidy_write(ws, data)
        made.append(row)
    return made


_VERB = None


def _verb():
    """page_action.answer_finding, loaded from beside this file."""
    global _VERB
    if _VERB is None:
        here = Path(__file__).resolve().parent
        sys.path.insert(0, str(here))
        spec = importlib.util.spec_from_file_location("garrick_tidy_page_action", str(here / "page_action.py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _VERB = mod.answer_finding
    return _VERB


def tidy_sentence(row: dict, ws=None) -> str:
    """One plain line for a tidy-up that was made: never the path."""
    kind, path = row["kind"], str(row["path"])
    if kind == "note-long":
        return "Moved the older entries of %s to history." % note_name(path)[0]
    return bounded_said(kind, ws, path)


def tidied_card(ws, said=None) -> str:
    """The Context card's *Tidied for you* lines, one for each tidy-up the page made that still stands (the file is as the tidy-up
    left it), each with Undo; "" with none. A file edited since, or put back by Undo, is no longer listed."""
    if tidy_mode(ws) != "auto":
        return ""
    rows = [r for r in tidy_read(ws)["done"] if r.get("kind") in TIDY_ANSWER and file_hash(ws, str(r.get("path"))) == r.get("after")]
    if not rows:
        return ""
    lis = "".join(
        '<li class="cxa-row" data-tidy="1" data-kind="%s" data-path="%s" data-commit="%s" data-repo="%s"><div>%s</div>'
        '<div class="muted">Garrick did this on its own. Undo puts the page back as it was.</div>'
        '<button type="button" class="act" data-tidy-undo="1">Undo</button></li>'
        % (E(r["kind"]), E(r["path"]), E(r.get("commit")), E(r.get("repo")), E(tidy_sentence(r, ws))) for r in reversed(rows))
    return ('<details class="kept" id="tidied-for-you" data-n="%d"><summary><span class="kn">Tidied for you · %d</span></summary><ul>%s</ul></details>'
            '<style>#tidied-for-you{border-top:1px solid var(--line);padding:6px 0;margin:10px 0 0}#tidied-for-you summary{cursor:pointer;font-size:var(--fs-sub)}'
            '#tidied-for-you ul{list-style:none;margin:8px 0 0;padding:0}#tidied-for-you .cxa-row{display:grid;grid-template-columns:1fr auto;gap:2px 13px;'
            'padding:8px 0;border-top:1px solid var(--line);font-size:var(--fs-sub)}#tidied-for-you .cxa-row .act{grid-column:2;grid-row:1/3;align-self:center}</style>'
            '<script>%s</script>' % (len(rows), len(rows), lis, TIDY_JS))


TIDY_JS = r"""(function(){var box=document.getElementById('tidied-for-you');if(!box||box.dataset.wired)return;box.dataset.wired='1';
var host=window.webkit&&window.webkit.messageHandlers&&window.webkit.messageHandlers.garrick;
box.addEventListener('click',function(e){var b=e.target.closest&&e.target.closest('[data-tidy-undo]');if(!b)return;var r=b.closest('.cxa-row');if(!r)return;
var q={verb:'finding',kind:r.getAttribute('data-kind'),path:r.getAttribute('data-path'),answer:'undo-bounded',commit:r.getAttribute('data-commit'),repo:r.getAttribute('data-repo')};
if(!(window.GarrickAct&&GarrickAct(q,'Undoing…'))&&host)host.postMessage({act:q});if(window.GarrickSay)GarrickSay('Undoing…')});
var prev=window.GarrickActed;window.GarrickActed=function(q,res){
if(q&&q.verb==='finding'&&q.answer==='undo-bounded'&&res&&res.ok){[].forEach.call(box.querySelectorAll('.cxa-row'),function(r){if(r.getAttribute('data-path')===q.path&&r.getAttribute('data-commit')===q.commit)r.remove()});
var n=box.querySelectorAll('.cxa-row').length;box.dataset.n=n;var kn=box.querySelector('.kn');if(kn)kn.textContent='Tidied for you · '+n;if(!n)box.remove()}
if(prev)return prev(q,res)}})();"""


def tidy_lock(ws) -> str:
    """Take the one lock a tidy run holds, and return its token; "" when another run holds it. A lock not touched for TIDY_STALE
    seconds is taken over (its run is dead: a live run touches it between jobs)."""
    path = Path(str(ws)).joinpath(*TIDY_LOCK)
    path.parent.mkdir(parents=True, exist_ok=True)
    token = "%d.%s" % (os.getpid(), os.urandom(6).hex())
    for _ in range(2):
        try:
            fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            try:
                os.write(fd, token.encode("ascii"))
            finally:
                os.close(fd)
            return token
        except FileExistsError:
            try:
                if time.time() - path.stat().st_mtime < TIDY_STALE:
                    return ""
                path.unlink()
            except OSError:
                return ""
        except OSError:
            return ""
    return ""


def _lock_is(ws, token: str) -> bool:
    try:
        return bool(token) and Path(str(ws)).joinpath(*TIDY_LOCK).read_text(encoding="ascii") == token
    except (OSError, ValueError):
        return False


def tidy_touch(ws, token: str) -> None:
    """Show that the run is alive: touch the lock, when it is still this run's."""
    if _lock_is(ws, token):
        try:
            os.utime(str(Path(str(ws)).joinpath(*TIDY_LOCK)))
        except OSError:
            pass


def tidy_unlock(ws, token: str) -> None:
    """Remove the lock, and only when it is this run's: a run whose lock was taken over leaves the other's alone."""
    if _lock_is(ws, token):
        try:
            Path(str(ws)).joinpath(*TIDY_LOCK).unlink()
        except OSError:
            pass


def spawn(cmd, **kw):
    """The one place a tidy run is started from, so a test can stand in for it."""
    return subprocess.Popen(cmd, **kw)


def tidy_start(ws, items: List[dict], present: Optional[bool] = None, page: bool = True) -> bool:
    """After a page build the user asked for: start the tidy-ups in a process of their own, so the build never waits for an
    assistant. Nothing starts with nobody present (tidy_present), with `tidy` on `ask`, or with nothing to do. True when one
    started. `present` True is the `tidy` duty's own word that a person asked (tidy_asked): the run it starts carries the signal, and
    with `page` False it builds no page after (the app's helper reads the files the tidy-up changed)."""
    try:
        here = tidy_present() if present is None else bool(present) and not os.environ.get("GARRICK_HEADLESS") and not os.environ.get("GARRICK_BACKGROUND")
        if not here or not tidy_jobs(ws, items):
            return False
        keep = [{k: it.get(k) for k in ("kind", "check", "path", "line", "message", "scope")} for it in items]
        kw = {"env": dict(os.environ, **{TIDY_BUILD: "1"})} if present else {}
        proc = spawn([sys.executable, "-B", str(Path(__file__).resolve()), "tidy", "--workspace", str(ws)] + ([] if page else ["--no-page"]),
                     stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True, **kw)
        proc.stdin.write(json.dumps(keep).encode("utf-8"))
        proc.stdin.close()
        return True
    except (OSError, ValueError):
        return False


def tidy_asked(ws, S, now: dt.datetime) -> bool:
    """The `tidy` duty (duties.py, 0.97.0, decision 5): a person chose Refresh in the app, so somebody is present. The findings are read as
    `status.build()` reads them for its Context card (`S` is the status module, loaded and never run; the check's kept result, never the check),
    and the tidy-ups they allow start in a process of their own, which builds no page. Nothing starts in a headless job or a background
    process. True when one started."""
    if os.environ.get("GARRICK_HEADLESS") or os.environ.get("GARRICK_BACKGROUND"):
        return False
    ws = Path(ws)
    today = now.date()
    getattr(S, "_SAID", {}).clear()
    getattr(S, "_NURTURE", {}).pop(ws, None)
    C = S.check(ws, S.check_file(ws / "System" / "generated" / "status.html"), 1, now)
    history, said = S.debt_history(ws, today)
    items: List[dict] = []
    S.finding_queues(ws, history, C, today, said, [], items)
    return tidy_start(ws, items, present=True, page=False)


def main(argv=None) -> int:
    """`finding_queue.py tidy --workspace <folder> [--no-page]`, with the findings as a JSON list on stdin: what tidy_start runs. No page
    is built after a tidy-up (0.98.0): the app reads what was done. `--no-page`, which the `tidy` duty's run passes, is taken and
    changes nothing."""
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) == 4 and args[3] == "--no-page":
        args = args[:3]
    if len(args) != 3 or args[0] != "tidy" or args[1] != "--workspace":
        print("usage: finding_queue.py tidy --workspace <folder> [--no-page]", file=sys.stderr)
        return 2
    ws = Path(args[2]).expanduser().resolve()
    try:
        items = json.load(sys.stdin)
    except ValueError:
        return 2
    token = tidy_lock(ws) if isinstance(items, list) and tidy_present() else ""
    if not token:
        return 0
    try:
        tidy_run(ws, [i for i in items if isinstance(i, dict)], token=token)
    finally:
        tidy_unlock(ws, token)
    return 0


# ---- the wiki's own questions (#542) ------------------------------------------------------------------------------

def wiki_path(wiki: str, rel: str) -> str:
    return "Wikis/%s/%s" % (wiki, rel)


def asked_base(kind: str, tag: str, path: str, sentence: str, why: str, age: str, answers: List[dict]) -> dict:
    return {"id": kind, "scope": "", "path": path, "key": later_key(kind, path), "details": "", "recommended": "", "other": "", "tag": tag,
            "sentence": sentence, "why": why, "answers": answers, "free": "", "age": age, "field": None, "details_label": "Details"}


def not_now(kind: str, path: str) -> dict:
    return dict(A("later", "Not now", "Ask again in a week.", "later"), req={"verb": "finding", "kind": kind, "path": path, "answer": "later"})


def wiki_question(q: dict) -> dict:
    """A question of a wiki as a queue question: the field for the answer first, then Record as a decision (a Meetings
    question only, as the panel offered it), Later with its day, Close. *From* shows the raw record and the pages the
    answer changes, by name. `q` is questions_panel.read_question's dict."""
    wiki, rel = q["wiki"], q["file"]
    base = {"wiki": wiki, "file": rel}
    one = "the %s question" % wiki
    out = asked_base("wiki-question", "%s question" % wiki, wiki_path(wiki, rel), q["title"], q.get("why") or "", q.get("asked") or "", [])
    answers = []
    if "decide" in (q.get("writes") or {}):
        answers.append(dict(A("decide", "Record as a decision", "Your words become a decision page that stands as valid.", "words"),
                            req=dict(base, verb="question-decide")))
    answers.append(dict(A("later", "Later", "Ask again on a day you pick.", "day"), req=dict(base, verb="question-later")))
    answers.append(dict(A("close", "Close", "Nothing to work in.", "run"), req=dict(base, verb="question-close")))
    out.update(answers=answers, wiki=wiki, file=rel, field={"req": dict(base, verb="question-answer"), "placeholder": "Type the answer",
                                                              "prefix": "Answer %s “%s” with: " % (one, q["title"]), "first": True, "hidden": False})
    origin = (q.get("origin") or {}).get("name")
    pages = [p["name"] for p in q.get("pages") or []]
    out["details"] = " · ".join(x for x in ("raw: %s" % origin if origin else "", "pages: %s" % ", ".join(pages) if pages else "") if x) or "No raw record or page named."
    out["details_label"] = "From"
    return out


def verdict_question(q: dict) -> dict:
    """A proposed verdict: Accept (recommended) closes the question as the panel's Accept did, Answer it myself shows the
    field, Not now puts it off in the page's own file. The verdict and its reason are the why-line."""
    wiki, rel = q["wiki"], q["file"]
    path = wiki_path(wiki, rel)
    reason = q.get("reason") or ""
    why = "Proposed as %s%s." % (q["verdict"], ": %s" % reason.rstrip(".") if reason else "")
    out = asked_base("verdict", "Proposed verdict", path, q["title"], why, q.get("asked") or "", [
        dict(A("accept", "Accept", "Closes the question with this answer.", "run"), req={"verb": "question-close", "wiki": wiki, "file": rel}),
        A("answer-myself", "Answer it myself", "Opens the field.", "reveal"), not_now("verdict", path)])
    out.update(wiki=wiki, file=rel, recommended="accept", field={"req": {"verb": "question-answer", "wiki": wiki, "file": rel},
                                                                 "placeholder": "Type the answer", "first": False, "hidden": True,
                                                                 "prefix": "Answer the %s question “%s” with: " % (wiki, q["title"])})
    return out


def decision_question(d: dict) -> dict:
    """A decision to review: open it, say it still holds, or put it off. Only the user changes a decision's status, so nothing here does:
    *It still holds* takes the review flag off the page and notes the day, and touches nothing else."""
    path = wiki_path("Meetings", d["file"])
    out = asked_base("decision-review", "Decision to review", path, "“%s” may no longer hold." % d["title"],
                     "Flagged: %s. Only you change a decision." % d["revisit"].rstrip("."), d.get("decided") or "", [
        dict(A("open", "Open the decision", "Change its status there.", "open"), reqs=[{"verb": "note-open", "path": path}]),
        dict(A("holds", "It still holds", "Takes the review flag off. Its status and its words stay as they are.", "run"),
             req={"verb": "finding", "kind": "decision-review", "path": path, "answer": HOLDS}),
        not_now("decision-review", path)])
    return out


def asked_questions(data: Optional[dict], hidden: set) -> Dict[str, List[dict]]:
    """The wiki's own questions by scope, from questions_panel.build()'s data: each zone's questions, verdicts and decisions in
    `Zones/<zone>`, and the Knowledge wiki's questions, which carry no zone, in `Wikis/Knowledge`. An item is in the queue of the zone
    it belongs to and no other (the panel's buckets are placed by the walls' own view, and one that is not the item's own zone is passed
    over here too); one put off with Not now is left out until it is back. {} without data."""
    out: Dict[str, List[dict]] = {}
    if not data:
        return out

    def add(scope: str, item: dict) -> None:
        if not (item["id"] in ("verdict", "decision-review") and item["key"] in hidden):
            item["scope"] = scope
            out.setdefault(scope, []).append(item)
    for zone, bucket in sorted((data.get("buckets") or {}).items()):
        for q in bucket.get("questions") or []:
            if q.get("zone") == zone and q.get("shown", True):
                add("Zones/" + zone, verdict_question(q) if q.get("verdict") else wiki_question(q))
        for d in bucket.get("decisions") or []:
            if d.get("zone") == zone:
                add("Zones/" + zone, decision_question(d))
    for q in data.get("knowledge") or []:
        add("Wikis/Knowledge", verdict_question(q) if q.get("verdict") else wiki_question(q))
    return out


def with_asked(queues: Dict[str, List[dict]], asked: Dict[str, List[dict]]) -> Dict[str, List[dict]]:
    """The findings' queues and the wiki's own questions, one queue for each scope, in the order settle() gives."""
    out = {scope: list(qs) for scope, qs in queues.items()}
    for scope, qs in asked.items():
        out.setdefault(scope, []).extend(qs)
    settle(out)
    return out


# ---- answers the night could not work in (#550) ------------------------------------------------------------------

HELD_FILE = ("System", "generated", "status-answers.json")
# Why a place's answers were left, by the code work_in.py keeps: the plain words. The file holds a code and a day, never a path or a title.
ANSWERS_HELD = {"cap": "The assistant's limit for scheduled calls was reached.", "assistant": "The assistant could not be reached tonight.",
                "incomplete": "The assistant did not finish.", "held": "Some of the answers were unclear, so the assistant left them.",
                "commit": "The wall check refused the change, so nothing was kept.",
                "long": "One answer took longer than a night's run allows, so the night leaves it and works in the others."}


def held_answers(ws, places: Dict[str, str], waiting: Dict[str, int], hidden: set) -> Dict[str, List[dict]]:
    """A question for each place whose answers the nightly run could not work in and that still holds some: the reason in plain
    words, *Work them in with my assistant* and *Not now*. From System/generated/status-answers.json, which work_in.py keeps. A
    place with no answer waiting has no question, so a stale entry is never shown, and an entry only ever names its own place."""
    try:
        data = json.loads(Path(str(ws)).joinpath(*HELD_FILE).read_text(encoding="utf-8"))
        held = data.get("held") if isinstance(data, dict) else None
    except (OSError, ValueError):
        return {}
    out: Dict[str, List[dict]] = {}
    for scope, entry in sorted((held or {}).items() if isinstance(held, dict) else []):
        if not isinstance(entry, dict) or entry.get("why") not in ANSWERS_HELD or not waiting.get(scope) or scope not in places:
            continue
        key = later_key("answers-held", scope)
        if key in hidden:
            continue
        phrase = "work in the answers in %s" % places[scope]
        sentence = "Your answers in %s could not be worked in." % (scope.split("/", 1)[1] if scope.startswith("Zones/") else places[scope])
        q = asked_base("answers-held", "Answers", scope, sentence, "%s Nothing is lost: the answers are kept as you gave them." % ANSWERS_HELD[entry["why"]], "",
                       [dict(A("work-in", "Work them in with my assistant", "Your assistant works them in and shows you the change.", "handoff"), phrase=phrase),
                        not_now("answers-held", scope)])
        q.update(scope=scope, recommended="work-in", free=free_prefix("", {"path": scope}), details="Left on %s." % str(entry.get("day") or "an earlier night"))
        out[scope] = [q]
    return out


# ---- the page ------------------------------------------------------------------------------------------------------

def E(s) -> str:
    return html.escape(str(s), quote=True)


def answer_data(q: dict, a: dict) -> dict:
    """What an answer's button carries and sends (the page's `data-fa`): its action and id, and, by action, the phrase handed to the
    assistant, the request, or the requests. The one place that says it: the page's markup and the document of the questions both read it."""
    data = {"a": a["action"], "id": a["id"]}
    if a["action"] == "handoff":
        data["phrase"] = a["phrase"]
        if a.get("req"):
            data["req"] = a["req"]                      # a bounded edit: the app asks the engine, or hands the phrase over when Ask is off
    elif a["action"] == "open":
        data["reqs"] = a["reqs"]
    elif a["action"] != "reveal":
        data["req"] = a["req"]
    return data


def answer_gate(q: dict, a: dict) -> str:
    """What an answer waits for before it may be pressed: "look" (a wall's Take it out waits for the page's look to name the file) or
    "seen" (The words are mine waits until both texts were shown, and is hidden till then) or "" (#548, #550)."""
    if q["id"] == "wall" and a["id"] == "take-out":
        return "look"
    return "seen" if a["action"] == "allow" else ""


def field_data(field: dict) -> dict:
    """What a question's field of its own carries (the page's `data-ans`)."""
    return {"req": field["req"], "prefix": field["prefix"]}


def question_html(q: dict) -> str:
    rec = q["recommended"]
    field = q.get("field")
    opts, n = "", 0

    def field_row() -> str:
        nonlocal n
        n += 1
        data = field_data(field)
        return ('<label class="opt other" data-ansrow%s><span class="n">%d</span><input type="text" maxlength="2000" autocomplete="off" '
                'data-ans="%s" placeholder="%s" aria-label="%s"></label>'
                % (" hidden" if field["hidden"] else "", n, E(json.dumps(data, sort_keys=True)), E(field["placeholder"]), E(field["placeholder"])))
    if field and field["first"]:
        opts += field_row()
    for a in q["answers"]:
        n += 1
        data = answer_data(q, a)
        hosted = a["action"] != "handoff"
        # a wall's Take it out waits for the page's look to name the file, and The words are mine for the texts (#548, #550)
        gate = {"look": " data-needlook", "seen": " data-needseen hidden", "": ""}[answer_gate(q, a)]
        text = "%s<small>%s%s</small>" % (E(a["label"]), '<b class="recd">Recommended.</b> ' if a["id"] == rec else "", E(a["does"]))
        if a["action"] == "day":      # Later with its day: the day is picked in the answer itself, the button puts it off
            opts += ('<div class="opt later tacts" data-id="%s"><span class="n">%d</span><span>%s<span class="lrow"><input type="date" data-day '
                     'aria-label="Come back on"><button class="act" type="button" data-id="%s" data-fa="%s">Put off</button></span></span></div>'
                     % (E(a["id"]), n, text, E(a["id"]), E(json.dumps(data, sort_keys=True))))
            continue
        opts += ('<button class="opt%s%s" type="button" data-id="%s" data-fa="%s"%s><span class="n">%d</span><span>%s</span></button>'
                 % (" rec" if rec and a["id"] == rec else "", " tacts" if hosted and a["action"] != "reveal" else "", E(a["id"]),
                    E(json.dumps(data, sort_keys=True)), gate, n, text))
        fb = a.get("fallback")
        if fb:        # shown in its place when this answer is refused for "nothing can move" (#540); a handoff, so it needs no host
            opts += ('<button class="opt" type="button" data-id="%s" data-for="%s" data-fa="%s" hidden><span class="n">%d</span><span>%s'
                     '<small><b class="recd">Recommended.</b> %s</small></span></button>'
                     % (E(fb["id"]), E(a["id"]), E(json.dumps(dict({"a": "handoff", "id": fb["id"], "phrase": fb["phrase"]},
                                                                    **({"req": fb["req"]} if fb.get("req") else {})), sort_keys=True)),
                        n, E(fb["label"]), E(fb["does"])))
    if field and not field["first"]:
        opts += field_row()
    if q.get("free"):
        n += 1
        opts += ('<label class="opt other"><span class="n">%d</span><input type="text" maxlength="500" autocomplete="off" '
                 'data-free="%s" placeholder="%s" aria-label="%s"></label>' % (n, E(q["free"]), E(FREE), E(FREE)))
    where = ' data-wiki="%s" data-file="%s"' % (E(q["wiki"]), E(q["file"])) if q.get("wiki") else ""
    if q.get("wallfile"):
        where += ' data-wallfile="%s"' % E(q["wallfile"])
    if q.get("subject"):
        where += ' data-subject="%s"' % E(q["subject"])
    if q.get("fh"):
        where += ' data-fh="%s"' % E(q["fh"])
    return ('<div class="q" data-q data-key="%s" data-kind="%s" data-path="%s" data-gk="%s"%s hidden><span class="tag%s">%s</span><p class="qs">%s</p>%s'
            '<div class="opts">%s</div><div class="qtexts" hidden></div><p class="hint qsay" role="status"></p>'
            '<button class="act qskip" type="button" data-qskip hidden>Skip for now</button>'
            '<details class="qdet"><summary>%s</summary><code>%s</code><pre class="qout" hidden></pre></details></div>'
            % (q["key"], E(q["id"]), E(q["path"]), E(q.get("gk") or q["key"]), where, " private" if q["id"] in ("wall", "wall-template") else "", E(q["tag"]), E(q["sentence"]),
               '<div class="why">%s</div>' % E(q["why"]) if q["why"] else "", opts, E(q.get("details_label") or "Details"), E(q["details"])))


# ---- the document (0.92.0, C1, #811) -------------------------------------------------------------------------------
# The queue as one document, drawn from the same question dicts the page's markup is. `view_context.py` in the core names its fields
# (`view_context.FIELDS`) and hands it to the Mac app's read helper; this module only builds it. Nothing here is a second reading of a
# finding: a question's answers, their order, the recommended one and what each sends are the dicts' own.

CONTEXT_LEFT = ()      # what the page's Context card still draws beside the queue: nothing since 0.97.0 (P7c), the document carries the rest


PAGE_ONLY_VERBS = ("walls-look", "walls-allow")             # page_action.py's PAGE_ONLY, for the two a queue's answers send
PAGE_ONLY_FINDING = ("keep", "unkeep", "decision-holds")      # page_action.py's PAGE_ONLY_ANSWERS: the answers of `finding` only the user's own press sends


def page_only(send: dict) -> bool:
    """Whether the request an answer sends is one only the user's own press sends, never Ask or a session: page_action.py refuses it to
    both (PAGE_ONLY, PAGE_ONLY_ANSWERS). A test holds this to page_action.py's own refusal."""
    req = send.get("req")
    if not isinstance(req, dict):
        return False
    if req.get("verb") in PAGE_ONLY_VERBS:
        return True
    return req.get("verb") == "finding" and re.sub(r"-[0-9a-f]{6}$", "", str(req.get("answer"))) in PAGE_ONLY_FINDING


def answer_document(q: dict, a: dict) -> dict:
    """One answer: what the button says, the one it is recommended by, and what it sends (`send` is the page's `data-fa`, as it is).
    `page_only`: the user's own press alone sends it, or it waits on a gate."""
    gate = answer_gate(q, a)
    send = answer_data(q, a)
    out = {"id": a["id"], "label": a["label"], "does": a["does"], "action": a["action"], "recommended": bool(q["recommended"]) and a["id"] == q["recommended"],
           "send": send, "gate": gate, "page_only": page_only(send) or bool(gate), "fallback": None}
    fb = a.get("fallback")
    if fb:
        out["fallback"] = {"id": fb["id"], "label": fb["label"], "does": fb["does"], "for": a["id"],
                           "send": dict({"a": "handoff", "id": fb["id"], "phrase": fb["phrase"]}, **({"req": fb["req"]} if fb.get("req") else {}))}
    return out


def question_document(q: dict) -> dict:
    """One question: its kind, scope and subject, its words, its answers in the order the page draws them, the one recommended, the field
    of its own (where it has one) and whether it keeps the free-text line."""
    field = q.get("field")
    return {"key": q["key"], "gk": q.get("gk") or q["key"], "kind": q["id"], "scope": q.get("scope") or "", "tag": q["tag"], "private": q["id"] in ("wall", "wall-template"),
            "subject": q.get("subject") or "", "sentence": q["sentence"], "why": q["why"], "details": q["details"],
            "details_label": q.get("details_label") or "Details", "path": q["path"], "wiki": q.get("wiki") or "", "file": q.get("file") or "",
            "wallfile": q.get("wallfile") or "", "fh": q.get("fh") or "", "recommended": q["recommended"],
            "answers": [answer_document(q, a) for a in q["answers"]],
            "field": ({"send": field_data(field), "placeholder": field["placeholder"], "first": bool(field["first"]), "hidden": bool(field["hidden"])}
                      if field else None),
            "free": {"prefix": q["free"], "placeholder": FREE} if q.get("free") else None}


def scope_order(scope: str) -> Tuple[int, str]:
    """Zones first, by name, then the wikis, then System: status.py's own order of the card's lines."""
    return (0 if scope.startswith("Zones/") else 1 if scope.startswith("Wikis/") else 2, scope.casefold())


def document(queues: Dict[str, List[dict]], names: Dict[str, str], places: Optional[Dict[str, str]], today: str) -> dict:
    """The queue's document, in the page's own order: each scope that holds a question, then its questions. `names` and `places` are
    what `dialog()` is given."""
    scopes = []
    for scope in sorted(queues, key=scope_order):      # the card's order (zones first, by name, then the wikis); the dialog keeps its own
        qs = queues[scope]
        if not qs:
            continue
        phrase = (places or {}).get(scope, "")
        scopes.append({"scope": scope, "name": names.get(scope, scope), "work": "work in the answers in %s" % phrase if phrase else "",
                       "questions": [question_document(q) for q in qs]})
    return dict({"api": 1, "today": today, "readable": True, "scopes": scopes, "left": list(CONTEXT_LEFT)}, **LOWER_EMPTY)


# The Context card's lower part (0.97.0, P7c): what the page drew under the queue, as data, so the app draws it with no page. Each is read from the
# same functions the page's card is built from, in the same order; nothing is a second reading.
LOWER_EMPTY = {"lines": [], "kept": [], "kepthelp": {"text": "", "details": ""}, "tidied": [], "overrides": [], "wallgo": ""}
_BLOCK = re.compile(r'<(p|div)\b([^>]*)>(.*?)</\1>', re.S)


def _plain(fragment: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", "", fragment)).split())


def card_lines(fragment: str) -> List[str]:
    """The card's own lines, as plain sentences, in the page's order, from the HTML its functions return (need_lines, debt_line, the check's
    words): a place's line and the count over them are left out, since the app's queue draws each place itself, and a hidden line is no line."""
    out = []
    for m in _BLOCK.finditer(fragment):
        attrs = m.group(2)
        if re.search(r'class="[^"]*\b(need|nhead|nsum|dnew)\b', attrs) and "nonee" not in attrs or " hidden" in attrs:
            continue
        text = _plain(m.group(3))
        if text and text not in out:
            out.append(text)
    return out


def kept_document(rows: list, keeps: list, title: Callable[[str], str], qp) -> List[dict]:
    """Kept by you (#582, #535), as the page's kept_card groups it: one place each, with its rows; each row's words and the request its button sends
    (Remove: `walls-unallow`; Undo: the `finding` answer `unkeep`). It never quotes what was kept, as the card never does."""
    groups: Dict[str, list] = {}
    for r in list(rows) + list(keeps):
        groups.setdefault(qp.kept_place(r["path"]), []).append(r)
    out = []
    for place in sorted(groups, key=lambda sc: (sc == "", sc)):
        items = []
        for r in groups[place]:
            where = qp.kept_where(r["path"])
            if "kind" in r:
                which = r.get("which") or ""
                items.append({"where": where, "name": "", "text": r["sentence"], "note": "You left it as it is \u00b7 Garrick asks again if the page changes.",
                              "button": "Undo", "send": {"verb": "finding", "kind": r["kind"], "path": r["path"], "answer": "unkeep" + ("-" + which if which else "")}})
            else:
                said, them = qp.KEPT_KIND.get(r["rule"], ("A finding you kept", "it"))
                day = qp.kept_day(r["date"])
                note = "%s \u00b7 you kept %s%s" % (said, them, " on " + day if day else "")
                if qp.KEPT_STATE[r["state"]]:
                    note += " \u00b7 " + qp.KEPT_STATE[r["state"]]
                items.append({"where": where, "name": Path(r["path"]).name, "text": "", "note": note, "button": "Remove",
                              "send": {"verb": "walls-unallow", "path": r["path"], "id": r["id"]}})
        out.append({"scope": place, "name": title(place) if place else "", "rows": items})
    return out


def tidied_document(ws) -> List[dict]:
    """Tidied for you (#763), as tidied_card lists it: each tidy-up that still stands, newest first, its plain line and the Undo request."""
    if tidy_mode(ws) != "auto":
        return []
    rows = [r for r in tidy_read(ws)["done"] if r.get("kind") in TIDY_ANSWER and file_hash(ws, str(r.get("path"))) == r.get("after")]
    return [{"text": tidy_sentence(r, ws), "note": "Garrick did this on its own. Undo puts the page back as it was.", "button": "Undo",
             "send": {"verb": "finding", "kind": r["kind"], "path": r["path"], "answer": "undo-bounded", "commit": r.get("commit"), "repo": r.get("repo")}}
            for r in reversed(rows)]


def lower_document(ws, S, now: dt.datetime, C, history, said, queues, qdata, keeps, failed: bool) -> dict:
    """The lower part of the Context card for the document: its lines, Kept by you, Tidied for you, and the wall overrides' times with the place
    whose queue their line opens (the app says the ones it has not shown). Any part that fails is empty, never made up."""
    out = {k: (list(v) if isinstance(v, list) else dict(v) if isinstance(v, dict) else v) for k, v in LOWER_EMPTY.items()}
    try:
        listed = bool(C) and not C.get("failed") and not C.get("pending")
        found = " \u00b7 ".join(S.counted(n, w) for n, w in (((C or {}).get("errors", 0), "error"), ((C or {}).get("warnings", 0), "warning")) if n)
        if C is None:
            body = '<p class="muted">No <code>System/tools/check.py</code> in this workspace.</p>'
        elif C.get("pending"):
            body = '<p class="muted">No check result yet. A build by hand, on schedule or by the app runs the check and keeps it.</p>'
        elif C.get("failed"):
            body = '<div class="clean">The check did not run. Run <code>python3 System/tools/check.py</code> to see why.</div>'
        else:
            body = ""
        age = S.kept_said(C, now)
        aged = '<p class="hint ckept">%s; a build by hand or on schedule runs it again.</p>' % S.E(age) if age else ""
        fragment = (S.need_lines(ws, history, said, queues, qdata, failed=failed, clean=listed and not found) + S.debt_line(history)
                    + (aged if listed else aged + body))
        out["lines"] = card_lines(fragment)
    except Exception:
        out["lines"] = []
    try:
        qp = S.questions_mod()
        out["kept"] = kept_document(S.allowed_data(ws, S.Links(ws)), keeps, lambda sc: S.scope_title(sc, said), qp)
        if out["kept"]:
            out["kepthelp"] = qp.kept_help()          # the help text and Details line the page's card draws under Kept by you, from its own source
    except Exception:
        out["kept"], out["kepthelp"] = [], dict(LOWER_EMPTY["kepthelp"])
    try:
        out["tidied"] = tidied_document(ws)
    except Exception:
        out["tidied"] = []
    try:
        out["overrides"] = [str(t) for t in S.override_times(ws)]
        out["wallgo"] = S.wall_place(queues) if out["overrides"] else ""      # the place whose queue the overrides' line opens, as the page's line did
    except Exception:
        out["overrides"], out["wallgo"] = [], ""
    return out


def unreadable(today: str, lower: Optional[dict] = None) -> dict:
    """The document of a queue that cannot be read: no scope and no question, and `readable` false, so that an app never takes "no
    queue" for "nothing needs you". The card's lower part is still carried where it was read (P7c)."""
    return dict({"api": 1, "today": today, "readable": False, "scopes": [], "left": list(CONTEXT_LEFT)}, **(lower or LOWER_EMPTY))


def queues_of(ws, S, now: dt.datetime, C="kept", plans: Optional[dict] = None, lower: Optional[dict] = None) -> Tuple[Optional[Dict[str, List[dict]]], Dict[str, str], Dict[str, str]]:
    """The queue as `status.build()` draws it, from the same functions: (queues, names, places), or (None, {}, {}) where this page would
    have no queue. `S` is the status module. `C` is the check's result; "kept" reads the kept one (never runs the check, as the helper
    never does), and a build that has no kept result says none yet, as a build asked to reuse it does. `plans` is the helper's plans
    across builds: a long note that did not change (path, size, modification time) is not planned again with `history.py dry-run`.

    One difference from the page: a build the user asked for hides the questions Garrick is about to tidy itself (tidy `auto`);
    this reads no such signal, so while a tidy-up runs the document may still list one, until the file has changed."""
    ws = Path(ws)
    planner = S.queue_mod().Planner      # the module status.py builds the queue with: it loads its own copy of this file
    planner.kept = plans
    try:
        return _queues_of(ws, S, now, C, lower)
    finally:
        planner.kept = None


def _queues_of(ws, S, now: dt.datetime, C, lower: Optional[dict] = None):
    today = now.date()
    getattr(S, "_SAID", {}).clear()                 # what status.build() clears first: what nurture.py says and reads, it reads afresh
    getattr(S, "_NURTURE", {}).pop(ws, None)
    link = S.Links(ws)
    if C == "kept":
        C = S.check(ws, S.check_file(ws / "System" / "generated" / "status.html"), 1, now)
    qdata = S.questions_data(ws, C, today, link)
    history, said_scope = S.debt_history(ws, today)
    keeps: list = []
    queues = S.finding_queues(ws, history, C, today, said_scope, keeps, [])
    failed = queues is None
    asked = asked_questions(qdata, later_hidden(ws, today)) if qdata else {}
    places = {sc: S.work_place(sc, said_scope) for sc in ["Wikis/Knowledge"] + ["Zones/" + z for z in (qdata or {}).get("buckets", {})]} if qdata else {}
    if qdata:
        for sc, held in held_answers(ws, places, {sc: S.answered_in(qdata, sc) for sc in places}, later_hidden(ws, today)).items():
            asked.setdefault(sc, []).extend(held)
    if not history and not any(asked.values()):
        if lower is not None:
            lower.update(lower_document(ws, S, now, C, history, said_scope, queues, qdata, keeps, failed and queues is not None))
        return None, {}, {}              # no Nurture record and no question of a wiki: the page says nothing, as it would be guessing; so does the document
    if qdata and (queues is not None or any(asked.values())):
        queues = with_asked(queues if queues is not None else {}, asked)
    if lower is not None:
        lower.update(lower_document(ws, S, now, C, history, said_scope, queues, qdata, keeps, failed and queues is not None))
    if queues is None:
        return None, {}, {}
    return queues, {sc: S.scope_title(sc, said_scope) for sc in queues}, places


def build_document(ws, S, now: dt.datetime, C="kept", plans: Optional[dict] = None) -> dict:
    """The queue's document for a workspace, as the read helper sends it. A queue this page could not build is `unreadable`, never empty."""
    lower: dict = {}
    queues, names, places = queues_of(ws, S, now, C, plans, lower)
    if queues is None:
        return unreadable(now.date().isoformat(), lower or None)
    return dict(document({sc: qs for sc, qs in queues.items() if qs}, names, places, now.date().isoformat()), **(lower or LOWER_EMPTY))


def dialog(root: str, queues: Dict[str, List[dict]], names: Dict[str, str], today: str = "", places: Optional[Dict[str, str]] = None) -> str:
    """The queue's dialog: every scope's questions, hidden until the card's line opens that scope. `places` says each scope as the
    request "work in the answers in <place>" names it: closing a queue that took answers sends that request for its own scope (#550)."""
    if not queues:
        return ""
    body = ""
    for scope, qs in queues.items():
        phrase = (places or {}).get(scope, "")
        body += ('<section class="qscope" data-scope="%s" data-name="%s"%s hidden><div class="prog"><span>%s</span><div class="bar"><i></i></div>'
                 '<span class="qn"></span></div><div class="qlast hint" role="status" hidden></div>%s</section>' % (E(scope), E(names.get(scope, scope)),
                                                                  ' data-work="%s"' % E("work in the answers in %s" % phrase) if phrase else "",
                                                                  E(names.get(scope, scope)), "".join(question_html(q) for q in qs)))
    body += ('<section class="qdone" hidden><div class="done"><b></b><span class="qsum"></span><div class="qnext">'
             '<button class="act primary" type="button" data-qnext hidden></button> '
             '<button class="act" type="button" data-qclose>Back to the overview</button></div></div></section>')
    return ('<dialog id="queue" class="findings queue" aria-labelledby="queue-h" data-folder="%s" data-today="%s"><div class="fhead"><h3 id="queue-h">Context</h3>'
            '<button class="act" type="button" data-qclose>Close</button></div><div id="qbody">%s</div></dialog>' % (E(root), E(today), body))


QUEUE_CSS = r"""
/* The queue: one finding at a time, in the page's own tokens */
dialog.queue{width:min(620px,calc(100vw - 32px))}
.queue .prog{display:flex;justify-content:space-between;align-items:center;color:var(--muted);font-size:var(--fs-meta);margin:0 0 12px}
.queue .bar{height:4px;background:var(--line);border-radius:4px;flex:1;margin:0 12px}.queue .bar i{display:block;height:100%;width:0;background:var(--accent);border-radius:4px}
.queue .q{padding:4px 0}.queue .tag{display:inline-block;font-size:var(--fs-meta);font-weight:600;letter-spacing:.03em;text-transform:uppercase;color:var(--muted);margin-bottom:4px}
.queue .tag.private{color:var(--critical)}.queue .qs{margin:0 0 4px;font-weight:600}.queue .why{color:var(--muted);font-size:var(--fs-sub);margin:0 0 12px}
.queue .opts{display:flex;flex-direction:column;gap:7px}
.queue .opt{display:flex;gap:10px;align-items:flex-start;text-align:left;padding:10px 12px;border-radius:10px;width:100%;font:inherit;font-size:var(--fs-sub);color:var(--ink);background:var(--surface);border:1px solid var(--line);cursor:pointer}
.queue .opt .n{flex:none;width:22px;height:22px;border-radius:6px;background:var(--raise);color:var(--muted);font-size:var(--fs-meta);display:grid;place-items:center;font-weight:600}
.queue .opt small{display:block;color:var(--muted);font-size:var(--fs-meta)}.queue .opt.rec{border-color:var(--accent);background:var(--wash)}
.queue .opt.rec .n{background:var(--accent);color:#fff}.queue .recd{font-weight:600;color:var(--ink2)}
.queue .opt.other{cursor:text}.queue .opt.other input{flex:1;border:0;background:transparent;color:var(--ink);font:inherit;outline:none}
.queue .opt:focus-visible,.queue .opt.other:focus-within{outline:2px solid var(--accent);outline-offset:1px}
.queue .qsay{margin:8px 0 0}.queue .qsay.bad{color:var(--critical)}.queue .qdet{margin-top:10px;font-size:var(--fs-meta);color:var(--muted)}
.queue .qdet code,.queue .qdet pre{display:block;white-space:pre-wrap;margin:6px 0 0;font-size:var(--fs-meta);background:var(--raise);padding:8px;border-radius:6px}
.queue .done{text-align:center;padding:24px 8px}.queue .done b{display:block;font-size:var(--fs-h3);margin-bottom:4px}.queue .qnext{margin-top:14px}
.queue .opt:disabled{opacity:.55;cursor:not-allowed}.queue .opt:not(.rec) .recd{display:none}.queue .qskip{margin-top:8px}
.queue .opt.later{cursor:default}.queue .lrow{display:flex;gap:8px;align-items:center;margin-top:6px}
.queue .lrow input{font:inherit;font-size:var(--fs-meta);color:var(--ink);background:var(--surface);border:1px solid var(--line);border-radius:8px;padding:3px 8px}
.queue .q[data-kind="wall"]:not(.looked) .opt[data-needlook]{display:none}
.queue .qtexts{margin:10px 0 0}.queue .qtext{background:var(--raise);border:1px solid var(--line);border-radius:8px;padding:8px 10px;margin:0 0 8px;font-size:var(--fs-meta);overflow-wrap:anywhere}
.queue .qtext small{display:block;color:var(--muted);margin-bottom:3px}.queue .qtext mark{background:var(--wash);color:var(--ink);font-weight:600;border-radius:3px}
.qkept{margin:0 0 10px;padding:8px 10px;border:1px solid var(--line);border-radius:10px;font-size:var(--fs-meta)}.qkept[hidden]{display:none}.qkept .qk{display:flex;align-items:center;flex-wrap:wrap;gap:8px;padding:3px 0}.qkept .qk span{flex:1 1 220px}
.queue .qlast{display:flex;align-items:center;flex-wrap:wrap;gap:8px;margin:0 0 10px}.queue .qlast span{flex:1 1 220px}.queue .qlast[hidden]{display:none}
.queue .opt[hidden],.queue .qskip[hidden],.queue .q[hidden],.queue .qscope[hidden],.queue .qdone[hidden]{display:none}
"""

QUEUE_JS = r"""
(function(){var dlg=document.getElementById('queue');
var host=window.webkit&&window.webkit.messageHandlers&&window.webkit.messageHandlers.garrick;
var KEY='garrick-queue',st={get:function(k){try{return sessionStorage.getItem(k)}catch(e){return null}},set:function(k,x){try{sessionStorage.setItem(k,x)}catch(e){}},del:function(k){try{sessionStorage.removeItem(k)}catch(e){}}};
function say(t){var s=document.getElementById('toast');if(s){s.textContent=t;s.classList.add('on');setTimeout(function(){s.classList.remove('on')},3500)}}
if(!dlg)return;
/* the tally's lines, in the order the summary says them: one row to add for a new way of answering */
var LINES=[['done','done'],['handed','handed to your assistant'],['opened','opened'],['later','put off to next week'],['kept','left as it is'],['skipped','skipped']],UNSAVED=['skipped'];
function fresh(){var t={};LINES.forEach(function(l){t[l[0]]=0});return t}
var tally=fresh(),notes={},gone={},skip={},refused={},pend=null,cur=null,taken={};
/* Bounded edits run in the background (#626): the question leaves the queue at once (busy), its request waits its turn, one at a
   time for each zone or wiki, and the result comes back to its row when the engine is done. A reload drops the waiting ones: their
   findings are asked again. */
var busy={},chain={};
function pump(sc){var c=chain[sc];if(!c||c.on||!c.list.length||!host)return;c.on=c.list.shift();host.postMessage({act:c.on.req})}
function running(){return Object.keys(busy).length}
function all(){return[].slice.call(dlg.querySelectorAll('.qscope'))}
function qs(s){return[].slice.call(s.querySelectorAll('[data-q]'))}
function pending(s){return qs(s).filter(function(q){return!gone[q.dataset.gk]&&!skip[q.dataset.gk]&&!busy[q.dataset.gk]&&!isHanded(q)})}
/* What was handed to the assistant, and the line that says so (#592). Kept in the session, apart from KEY, which a close clears: a
   question handed over is not asked again until its file changes (the page's own hash of it) or a day passes, and the line stays
   until the next answer, across a close and a reload. A bounded edit's result and its Undo are kept the same way. */
var HAND='garrick-queue-handed',HDAY=864e5;
function hand(){var o={};try{o=JSON.parse(st.get(HAND)||'{}')}catch(e){}if(!o||typeof o!=='object')o={};o.items=o.items&&typeof o.items==='object'?o.items:{};
Object.keys(o.items).forEach(function(k){if(typeof o.items[k]!=='number'||Date.now()-o.items[k]>=HDAY)delete o.items[k]});
if(o.last&&(typeof o.last!=='object'||Date.now()-(o.last.t||0)>=HDAY))delete o.last;return o}
function putHand(o){if(Object.keys(o.items).length||o.last)st.set(HAND,JSON.stringify(o));else st.del(HAND)}
function handKey(q){return q.dataset.fh?q.dataset.gk+'|'+q.dataset.fh:''}
function isHanded(q){var k=handKey(q);return!!k&&!!hand().items[k]}
function remember(q){var k=handKey(q);if(!k)return;var o=hand();o.items[k]=Date.now();putHand(o)}
function showLast(){all().forEach(function(s){var b=s.querySelector('.qlast');if(b){b.textContent='';b.hidden=true}});
var l=hand().last;if(!l||!cur||l.scope!==cur.dataset.scope)return;var b=cur.querySelector('.qlast');if(!b)return;
var t=document.createElement('span');if(l.fail&&typeof l.fail==='object'&&!Array.isArray(l.fail)&&window.GarrickFail)GarrickFail(t,/^(undo|unknown|lost|unrecorded)$/.test(l.fail.code)?l.fail.code:'undo',String(l.fail.raw||'').slice(0,600));else t.textContent=String(l.text||'');b.appendChild(t);
if(l.undo){var u=document.createElement('button');u.type='button';u.className='act';u.setAttribute('data-qundo','1');u.textContent='Undo';b.appendChild(u)}
if(l.show){var w=document.createElement('button');w.type='button';w.className='act';w.setAttribute('data-qshow','1');w.textContent='Show me';b.appendChild(w)}
b.hidden=false}
function setLast(text,extra){var o=hand();o.last=Object.assign({scope:cur&&cur.dataset.scope,text:text,t:Date.now()},extra||{});putHand(o);showLast()}
/* What an Undo came to (#511): a reply that is ok, with nothing of the record against it, says one of three fixed sentences or plain "Undone."
   (never the reply's own text); any other reply is a failure, drawn as the row "undo" with the reply's text only under Details. A line kept by
   an older page has no `fail` and shows its text as it was. */
var UNDONE=['Undone: the page is as it was.','Undone. Garrick asks again when the page is built.','It was not left as it is.'];
function undone(res){var raw=String((res&&res.say)||'').slice(0,600);
if(res&&res.ok&&!res.plain)return{text:UNDONE.indexOf(raw)>=0?raw:'Undone.',fail:null};
var c=res&&res.plain&&/^(unknown|lost|unrecorded)$/.test(res.plain.code)?res.plain.code:'undo';
return{text:c==='undo'?'The change was not undone.':'We cannot tell whether this was undone.',fail:{code:c,raw:raw}}}
function clearLast(){var o=hand();if(o.last){delete o.last;putHand(o)}showLast()}
/* the engine runs a bounded edit in the background in the app, when Ask is not switched off; a browser has no bridge */
function boundedOK(){var a=window.GarrickApp||{};return!!host&&a.ask!==false}
/* what a reload keeps: the answers given, never a refusal, a disabled answer or a skip (Skip for now is the dialog's, not the disk's) */
function kept(){var t={},n={};for(var k in tally)if(UNSAVED.indexOf(k)<0)t[k]=tally[k];for(var g in notes)if(!notes[g].bad)n[g]=notes[g];return{tally:t,notes:n}}
function save(){if(cur){var k=kept();st.set(KEY,JSON.stringify({scope:cur.dataset.scope,gone:gone,tally:k.tally,notes:k.notes,pend:pend,taken:taken,t:Date.now()}))}}
function sum(){var p=[];LINES.forEach(function(l){if(tally[l[0]])p.push(tally[l[0]]+' '+l[1])});if(running())p.push(running()+' working in the background');return p.join(', ')||'Nothing answered.'}
function next(){var o=all().filter(function(s){return s!==cur&&pending(s).length});return o[0]||null}
function out(q,text,bad,detail){var s=q.querySelector('.qsay');s.textContent=text||'';s.classList.toggle('bad',!!bad);if(window.GarrickFailClear)GarrickFailClear(s);
var p=q.querySelector('.qout');if(detail){p.textContent=detail;p.hidden=false}else p.hidden=true}
/* a failed reply (#511): the row's sentence and its one next step (the page's GarrickFail), the reply's own text under Details */
function failed(q,code,raw,again){if(!window.GarrickFail){out(q,raw||'That did not work.',true);return}var s=q.querySelector('.qsay');
s.classList.add('bad');GarrickFail(s,code,raw,again);q.querySelector('.qout').hidden=true}
var RECS='.opt.rec:not([hidden]):not(:disabled)';
function foc(q){var c=[q.querySelector(RECS),q.querySelector('.opts>[data-ansrow]:first-child input'),q.querySelector('button.opt'),q.querySelector('.opt.other input')];
for(var i=0;i<c.length;i++)if(c[i]&&c[i].getClientRects().length){c[i].focus();return}}
/* A browser has no host, so a hosted answer is hidden there: a question left with no answer to see (the reveal of a field is not one) can only be skipped, so Skip for now shows at once */
function bare(q){var seen=[].slice.call(q.querySelectorAll('.opts button.opt,.opts input[data-free]')).some(function(x){
var d={};try{d=JSON.parse(x.dataset.fa||'{}')}catch(e){}return d.a!=='reveal'&&x.getClientRects().length});
if(!seen)q.querySelector('[data-qskip]').hidden=false}
/* A wall question, in the app (#548, #550): when it opens the page asks which file it is about (walls-look); Show me both texts reads the
   words the two files share into the dialog; only then does The words are mine show. The texts live in the dialog's own elements and
   nowhere else: not the session store, not the tally. They go when the question changes and when the dialog closes. */
var seen={},placed={};
function clearTexts(){seen={};[].forEach.call(dlg.querySelectorAll('.qtexts'),function(t){t.textContent='';t.hidden=true});
[].forEach.call(dlg.querySelectorAll('[data-needseen]'),function(b){b.hidden=true})}
function lookup(q){if(!host||q.dataset.kind!=='wall'||q.dataset.checked)return;q.dataset.checked='1';out(q,'Checking the file…');
var req={verb:'walls-look',place:cur.dataset.scope};if(q.dataset.wallfile)req.path=q.dataset.wallfile;
else{if(placed[cur.dataset.scope]){looked(req,placed[cur.dataset.scope]);return}if(cur.dataset.checking)return;cur.dataset.checking='1'}host.postMessage({act:req})}
function wallq(path){return cur?qs(cur).filter(function(x){return x.dataset.kind==='wall'&&x.dataset.wallfile===path})[0]:null}
function textBlock(t){var d=document.createElement('div');d.className='qtext';var h=document.createElement('small');h.textContent=t.where;d.appendChild(h);
d.appendChild(document.createTextNode(t.before));var m=document.createElement('mark');m.textContent=t.run;d.appendChild(m);d.appendChild(document.createTextNode(t.after));return d}
function nothing(el,res){var sb=el.querySelector('[data-id="show-both"]');if(sb)sb.hidden=true;if(res&&res.ok){out(el,res.say||'The check finds nothing to take out in this file now.');return}
failed(el,'walls-look',(res&&res.say)||'The check could not run, so nothing can be taken out from here.',function(){delete el.dataset.checked;if(cur)delete placed[cur.dataset.scope];lookup(el)})}
function named(el,f,res){el.dataset.wallfile=f.path;el.dataset.lookid=f.id;
if(f.sentence)el.querySelector('.qs').textContent=f.sentence;if(f.why){var wy=el.querySelector('.why');if(wy)wy.textContent=f.why}
var dc=el.querySelector('.qdet code');if(dc&&f.details)dc.textContent=f.details;el.classList.add('looked');out(el,'')}
function looked(req,res){
if(!req.path){delete cur.dataset.checking;placed[cur.dataset.scope]=res;var by={};((res&&res.ok&&res.findings)||[]).forEach(function(f){if(!by[f.key]||f.rule==='wording'&&by[f.key].rule!=='wording')by[f.key]=f});
qs(cur).filter(function(x){return x.dataset.kind==='wall'&&x.dataset.checked&&!x.dataset.wallfile&&!x.dataset.lookid}).forEach(function(el){var wk=el.getAttribute('data-key');if(by[wk])named(el,by[wk],res);else nothing(el,res)});return}
var el=wallq(req.path);if(!el)return;
if(!res||!res.ok){failed(el,'walls-look',(res&&res.say)||'That could not be shown.',function(){out(el,'Checking the file\u2026');host.postMessage({act:req})});return}
if(!req.id){var f=res.findings||[];if(!f.length){nothing(el,res);return}
named(el,f.filter(function(x){return x.rule==='wording'})[0]||f[0],res);return}
if(!res.a||!res.b){out(el,res.say||'Nothing to show for this one.',true);return}
var box=el.querySelector('.qtexts');box.textContent='';box.appendChild(textBlock(res.a));box.appendChild(textBlock(res.b));box.hidden=false;
seen[el.dataset.gk]={id:req.id,blob:res.blob};[].forEach.call(el.querySelectorAll('[data-needseen]'),function(b){b.hidden=false});out(el,'')}
function allowed(req,res){var el=wallq(req.path);pend=null;if(!el)return;if(res&&res.ok){finish(el,'done');return}failed(el,'walls-allow',(res&&res.say)||'That did not work.')}
function show(done0){if(!cur)return;clearTexts();showLast();var every=qs(cur),left=done0?[]:pending(cur),n=every.length;every.forEach(function(q){q.hidden=true});
var done=dlg.querySelector('.qdone');
if(!left.length){cur.hidden=true;done.hidden=false;done.querySelector('b').textContent=cur.dataset.name+' is done.';
done.querySelector('.qsum').textContent=sum();var nx=next(),b=done.querySelector('[data-qnext]');b.hidden=!nx;
if(nx){b.textContent='Go on to '+nx.dataset.name;b.dataset.qnext=nx.dataset.scope}
if(every.some(function(q){return skip[q.dataset.gk]}))save();else st.set(KEY,JSON.stringify({scope:cur.dataset.scope,done:true,tally:tally,taken:taken,t:Date.now()}));return}
done.hidden=true;cur.hidden=false;var k=n-left.length+1,q=left[0];q.hidden=false;
cur.querySelector('.qn').textContent=k+' of '+n;cur.querySelector('.bar i').style.width=(k/n*100)+'%';
var m=notes[q.dataset.gk],f=refused[q.dataset.gk];if(m)out(q,m.say,m.bad,m.detail);if(f)refuse(q,f);lookup(q);bare(q);save();foc(q)}
/* A refused answer stays open by design. It is disabled, with the refusal under the answers, and Skip for now shows. When the refusal says
   nothing can move, the handoff that stands in for the move takes its place, with its number. */
function refuse(q,f){failed(q,'finding',f.say);var b=q.querySelector('button.opt[data-id="'+f.id+'"]')||q.querySelector('.opt[data-id="'+f.id+'"] button[data-fa]');if(b){b.disabled=true;b.classList.remove('rec')}
if(f.cant){var fb=q.querySelector('button.opt[data-for]');if(fb){var r=q.querySelector('button.opt[data-id="'+fb.dataset.for+'"]');
if(r){r.hidden=true;r.classList.remove('rec')}fb.hidden=false;fb.classList.add('rec')}}
if(f.phrase&&!q.querySelector('[data-qtry]')){var t=document.createElement('button');t.type='button';t.className='act';t.setAttribute('data-qtry','1');
t.dataset.phrase=f.phrase;t.textContent='Try with my assistant';var sy=q.querySelector('.qsay');sy.parentNode.insertBefore(t,sy.nextSibling)}
q.querySelector('[data-qskip]').hidden=false}
function open(scope){var s=all().filter(function(x){return x.dataset.scope===scope})[0];if(!s)return;all().forEach(function(x){x.hidden=true});
cur=s;tally=fresh();gone={};notes={};skip={};refused={};pend=null;if(!dlg.open)dlg.showModal();show()}
/* The app rebuilds the page after an answer that changed something and reloads it: the queue comes back where it was, and an
   answer sent just before the reload is counted from what the new page shows */
function restore(){if((document.documentElement&&document.documentElement.classList.contains('appcontext'))){st.del(KEY);return}var r=null;try{r=JSON.parse(st.get(KEY)||'null')}catch(e){}if(!r||Date.now()-r.t>9e5){st.del(KEY);return}
taken=r.taken||{};var s=r.scope&&all().filter(function(x){return x.dataset.scope===r.scope})[0];
if(!s){workIn(true);return}
cur=s;gone=r.gone||{};tally=Object.assign(fresh(),r.tally||{});notes=r.notes||{};skip={};refused={};pend=null;
if(r.done){dlg.showModal();show(true);return}
if(r.pend&&r.pend.key){var here=qs(s).some(function(q){return q.dataset.gk===r.pend.key});
if(!here){gone[r.pend.key]=1;tally[r.pend.id==='later'?'later':'done']++}
else notes[r.pend.key]={say:'It is still open. The change was not made, or was refused.',bad:true}}
dlg.showModal();show()}
function finish(q,kind){gone[q.dataset.gk]=1;tally[kind]++;pend=null;if(kind==='handed'){remember(q);setLast('Handed to your assistant: \u201c'+(q.dataset.subject||'this')+'\u201d.')}else clearLast();show()}
function handoff(phrase){var b=document.createElement('button');b.type='button';b.setAttribute('data-request',phrase);
b.setAttribute('data-folder',dlg.dataset.folder||'');b.hidden=true;dlg.appendChild(b);b.click();b.remove()}
document.addEventListener('click',function(e){var t=e.target&&e.target.closest?e.target:null;if(!t)return;
var o=t.closest('[data-qopen]');if(o){e.preventDefault();open(o.dataset.qopen);return}
if(t.closest('[data-qclose]')){st.del(KEY);if(dlg.open)dlg.close();return}
var nx=t.closest('[data-qnext]');if(nx&&nx.dataset.qnext){tally=fresh();cur=all().filter(function(x){return x.dataset.scope===nx.dataset.qnext})[0];gone={};notes={};skip={};refused={};pend=null;show();return}
var sk=t.closest('#queue [data-qskip]');if(sk){var sq=sk.closest('[data-q]');skip[sq.dataset.gk]=1;tally.skipped++;pend=null;clearLast();show();return}
var un=t.closest('#queue [data-qundo]');if(un){var lu=hand().last;if(!lu||!lu.undo||!host)return;un.disabled=true;host.postMessage({act:lu.undo});return}
var ty=t.closest('#queue [data-qtry]');if(ty){var tq=ty.closest('[data-q]');handoff(ty.dataset.phrase);ty.remove();finish(tq,'handed');return}
var sh=t.closest('#queue [data-qshow]');if(sh){var ls=hand().last;if(ls&&ls.show&&host)host.postMessage({act:{verb:'note-open',path:ls.show}});return}
var b=t.closest('#queue button[data-fa]');if(!b)return;var q=b.closest('[data-q]'),d;try{d=JSON.parse(b.dataset.fa)}catch(err){return}
/* a second press while the first answer is still out sends nothing: one answer, one request (#535) */
if(pend&&pend.key===q.dataset.gk&&d.a!=='reveal'&&!(d.a==='handoff'&&!(d.req&&boundedOK())))return;
if(d.a==='handoff'){if(d.req&&boundedOK()){var sc=cur.dataset.scope;delete refused[q.dataset.gk];busy[q.dataset.gk]=1;
(chain[sc]=chain[sc]||{on:null,list:[]}).list.push({req:d.req,key:q.dataset.gk,id:d.id,phrase:d.phrase,scope:sc});pump(sc);pend=null;clearLast();show();return}
handoff(d.phrase);finish(q,'handed');return}
if(d.a==='reveal'){var rw=q.querySelector('[data-ansrow]');if(rw){rw.hidden=false;var ri=rw.querySelector('input');if(ri)ri.focus()}return}
if(!host)return;
if(d.a==='look'){if(!q.dataset.lookid){out(q,'Garrick has not found the file yet.',true);return}out(q,'Reading both files…');host.postMessage({act:Object.assign({},d.req,{path:q.dataset.wallfile,id:q.dataset.lookid})});return}
if(d.a==='allow'){var sn=seen[q.dataset.gk];if(!sn||!sn.blob)return;pend={key:q.dataset.gk,id:'keep'};host.postMessage({act:Object.assign({},d.req,{path:q.dataset.wallfile,id:sn.id,blob:sn.blob})});return}
if(d.a==='open'){d.reqs.forEach(function(r){host.postMessage({act:r})});finish(q,'opened');return}
/* an answer that takes the user's words or a day reads them from the question's own field, and the request is the verb the Questions panel used */
var extra={};
if(d.a==='words'){var wi=q.querySelector('input[data-ans]'),w=wi?wi.value.trim():'';if(!w){if(wi)wi.focus();out(q,'Say it in your own words first.',true);return}extra={words:w}}
if(d.a==='day'){var di=q.querySelector('input[data-day]'),v=di?di.value:'';if(!v){if(di)di.focus();out(q,'Pick the day to come back on.',true);return}
if(v<=(dlg.dataset.today||'')){di.focus();out(q,'Pick a day after today.',true);return}extra={until:v}}
pend={key:q.dataset.gk,id:d.id};save();host.postMessage({act:Object.assign({},d.req,extra)})});
/* the field of a wiki question, or of a verdict the user answers himself: Return sends the words as question-answer */
function answerWords(q,input,w){var d;try{d=JSON.parse(input.dataset.ans)}catch(err){return}
pend={key:q.dataset.gk,id:'answer'};save();host.postMessage({act:Object.assign({},d.req,{words:w})})}
/* keys: 1 to 9 answer, the last number is the free-text field, Return takes the recommended one, Esc closes (the dialog's own) */
dlg.addEventListener('keydown',function(e){if(e.metaKey||e.ctrlKey||e.altKey)return;var q=cur&&pending(cur)[0];if(!q||q.hidden)return;
var typing=e.target&&e.target.tagName==='INPUT';
if(typing){if(e.key==='Enter'){if(e.isComposing||e.keyCode===229)return;
if(e.target.type==='date'){var db=e.target.closest('.opt').querySelector('button[data-fa]');if(db){e.preventDefault();db.click()}return}
var w=e.target.value.trim();if(w){e.preventDefault();if(e.target.dataset.ans)answerWords(q,e.target,w);else{handoff(e.target.dataset.free+w);finish(q,'handed')}}}return}
if(e.key==='Enter'){if(e.target.closest&&e.target.closest('summary,a,input,textarea,select,button'))return;var r=q.querySelector(RECS);if(r){e.preventDefault();r.click()}return}
if(/^[1-9]$/.test(e.key)){var opts=[].filter.call(q.querySelectorAll('.opt'),function(x){return!x.hidden&&x.getClientRects().length}),o=opts[+e.key-1];if(!o)return;e.preventDefault();
if(o.classList.contains('other')||o.classList.contains('later')){o.querySelector('input').focus()}else o.click()}});
/* Closing the queue works in the answers it took (#550): one request that names the place, to the default assistant, for each place that took
   an answer since the last close. The count is cleared as the request goes, so a second close sends none, and a queue that took none sends none.
   A reload that leaves no section for a place whose answers were taken sends the request when the page loads (restore), once: the count is cleared
   as it goes, as at a close. The kept count still goes after 15 minutes. */
function workIn(later){var sent=taken;taken={};st.del(KEY);
var go=function(){Object.keys(sent).forEach(function(sc){var t=sent[sc];if(!t||!t.n||!t.work)return;if(later&&away())keep(t.work);else handoff(t.work)});showKept()};if(later)setTimeout(go,0);else go()}
/* With no assistant to hand a request to, a page that loads cannot copy it either (a copy needs a click), so the request is kept, shown again
   after every load, until it is handed over or dismissed (C5) */
var KEPT='garrick-queue-kept';
function away(){return!!(window.GarrickAssistant&&!GarrickAssistant())}
/* A kept request is a phrase and the time it was kept, never a folder: it goes to the place the page is on when it is handed over, and a
   request kept for more than a day, or kept by an older page with a folder, is dropped */
var DAY=864e5;
function keptReqs(){var o={},r={};try{o=JSON.parse(st.get(KEPT)||'{}')}catch(e){}if(!o||typeof o!=='object')return r;
Object.keys(o).forEach(function(p){if(typeof o[p]==='number'&&Date.now()-o[p]<DAY)r[p]=o[p]});return r}
function keep(p){var o=keptReqs();o[p]=Date.now();st.set(KEPT,JSON.stringify(o))}
function drop(p){var o=keptReqs();delete o[p];if(Object.keys(o).length)st.set(KEPT,JSON.stringify(o));else st.del(KEPT);showKept()}
function showKept(){var o=keptReqs(),k=Object.keys(o),box=document.getElementById('qkept');
if(!box){if(!k.length)return;var c=document.getElementById('checks'),body=c&&c.querySelector('.body');if(!body)return;box=document.createElement('div');box.id='qkept';box.className='qkept';body.insertBefore(box,body.firstChild)}
box.textContent='';box.hidden=!k.length;
k.forEach(function(p){var row=document.createElement('div');row.className='qk';var t=document.createElement('span');t.textContent='Waiting to go to your assistant: \u201c'+p+'\u201d.';
var h=document.createElement('button');h.type='button';h.className='act';h.setAttribute('data-request',p);h.setAttribute('data-folder',dlg.dataset.folder||'');h.setAttribute('data-qkgo',p);h.textContent='Hand it over';
var d=document.createElement('button');d.type='button';d.className='act';d.setAttribute('data-qkdrop',p);d.textContent='Dismiss';
row.appendChild(t);row.appendChild(h);row.appendChild(d);box.appendChild(row)})}
document.addEventListener('click',function(e){var t=e.target&&e.target.closest?e.target:null;if(!t)return;
var x=t.closest('[data-qkdrop]');if(x)drop(x.dataset.qkdrop)});
/* the page's own request handler calls this once a request was opened in the assistant or copied: only then is a kept one done */
window.GarrickHanded=function(p){if(keptReqs()[p])drop(p)};
dlg.addEventListener('close',function(){workIn(false)});
dlg.addEventListener('close',function(){clearTexts();placed={}});
var prev=window.GarrickActed;window.GarrickActed=function(q,res){
if((document.documentElement&&document.documentElement.classList.contains('appcontext'))){if(prev)return prev(q,res);return}
if(q&&q.verb==='walls-look'){looked(q,res);return}
if(q&&q.verb==='walls-allow'){allowed(q,res);return}
if(q&&q.verb==='finding'&&(q.answer==='undo-bounded'||/^unkeep/.test(q.answer||''))){var o=hand();if(o.last){var u=undone(res);o.last.text=u.text;if(u.fail)o.last.fail=u.fail;else delete o.last.fail;o.last.undo=null;o.last.t=Date.now();putHand(o)}showLast();return}
var job=null,jsc=null;if(q&&q.verb==='finding')Object.keys(chain).forEach(function(k){var c=chain[k];if(!job&&c.on&&c.on.req.kind===q.kind&&c.on.req.path===q.path&&c.on.req.answer===q.answer){job=c.on;jsc=k}});
if(job){chain[jsc].on=null;delete busy[job.key];var same=cur&&cur.dataset.scope===jsc,jel=all().filter(function(x){return x.dataset.scope===jsc})[0],
je=jel&&qs(jel).filter(function(x){return x.dataset.gk===job.key})[0];
if(same&&je){if(res&&res.ok){gone[job.key]=1;tally.done++;setLast(res.say,{undo:res.undo||null,show:q.path})}
else if(res&&res.unavailable){handoff(job.phrase);finish(je,'handed')}
else refused[job.key]={say:(res&&res.say)||'That did not work.',id:job.id,phrase:job.phrase}}
pump(jsc);if(same)show();if(prev)return prev(q,res);return}
var ask=q&&/^question-/.test(q.verb||'');
if(q&&(q.verb==='finding'||ask)&&cur){var p=pend,el=qs(cur).filter(function(x){return p&&p.key?x.dataset.gk===p.key:ask?x.dataset.wiki===q.wiki&&x.dataset.file===q.file:x.dataset.kind===q.kind&&x.dataset.path===q.path})[0];pend=null;
if(el){if(res&&res.ok){if(q.verb==='question-answer'||q.verb==='question-decide')(taken[cur.dataset.scope]=taken[cur.dataset.scope]||{n:0,work:cur.dataset.work||''}).n++;if(q.answer==='preview'){notes[el.dataset.gk]={say:res.say,detail:res.detail||'',bad:false};out(el,res.say,false,res.detail);save();foc(el)}
else if(q.answer==='later'||q.verb==='question-later')finish(el,'later');
else if(/^keep/.test(q.answer||'')){finish(el,'kept');if(res.undo)setLast(res.say,{undo:res.undo})}
else if(p&&p.bounded&&res.unavailable){handoff(p.phrase);finish(el,'handed')}
else{finish(el,'done');if(p&&p.bounded&&res.commit)setLast(res.say,{undo:res.undo||null,show:q.path})}}
else{var say=(res&&res.say)||'That did not work.';delete notes[el.dataset.gk];
refused[el.dataset.gk]={say:say,id:(p&&p.id)||q.answer,cant:/^nothing (can move|is old enough)/i.test(say)};refuse(el,refused[el.dataset.gk]);save();foc(el)}}}
if(prev)return prev(q,res)};
restore();showKept()})();
"""


if __name__ == "__main__":
    sys.exit(main())
