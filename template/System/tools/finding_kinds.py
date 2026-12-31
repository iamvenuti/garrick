#!/usr/bin/env python3
"""finding_kinds.py: what becomes of each finding the checks can give (#970).

The Context tab asks only for judgment: a wall, whose material something is, which of two facts is right, or a fix that would
lose something. Everything else is form. This is the one table that says which is which, for every finding of `check.py`,
`nurture.py`, `wiki_lint.py` and `drift.py`:

    QUESTION    asked in Context, in plain words: also what switches a protection off, or waits for the user to decide
    SCRIPT      a tool fixes it, with no assistant: the nightly run's mechanical fixes, older entries that move to history
    ASSISTANT   the assistant fixes it with nobody asked, one page at a time, with Undo
    CLOSED      nobody is asked and nothing is fixed: it stands in the closed line, with the reason

A finding of the classes SCRIPT and ASSISTANT that is still there after the fix was tried is in the closed line too: its class
says who tries, never that it is asked.

`TABLE` has a row for each check, and `SHAPES` the texts of a check that go another way than the rest of it. Each row carries
plain words: `what`, which completes a sentence about the page ("“Pricing” in Work ..."), and `why`, why it is asked or why
nothing was done. `tests/test_finding_kinds.py` reads the checks' own sources and fails when one can give a finding that has
no row, or no words.

A finding no row knows is CLOSED, with one exception that always stands: one about a wall, or about whose material something
is, is a QUESTION, also when it is malformed or of a kind nobody has written yet (`always_asked`). It reads nothing, writes
nothing and starts nothing.
"""
from __future__ import annotations

import re
import sys
from typing import Dict, List, NamedTuple, Tuple

sys.dont_write_bytecode = True

QUESTION, SCRIPT, ASSISTANT, CLOSED = "question", "script", "assistant", "closed"
CLASSES = (QUESTION, SCRIPT, ASSISTANT, CLOSED)


class Row(NamedTuple):
    cls: str
    what: str       # completes "“<page>” in <place> ...": no path, setting name or command
    why: str        # a question: why it is asked; the rest: why Garrick did nothing


NO_FIX = "Garrick has no fix of its own for this."
YOURS = "Only you know what it should say."
MACHINE = "It is about this computer's setup, not about your notes. Your assistant can put it right with you."
SHAPE = "The page was written another way than Garrick's pages, and Garrick does not rewrite it."
WHOSE = "This decides which side of a wall it is on, so Garrick does not guess."
UNGUARDED = "Until it is settled, private material can cross a wall and nothing warns you."
UNREAD = "Until it is settled, your assistant may work without the rules that keep your zones apart."
ANSWERED = "Only your own answer settles a decision, so Garrick does not choose."

# Nurture's own kinds (`register(Kind(...))` in nurture.py). `judgment` is what no other kind claims: its rows are the checks' below.
KINDS: Dict[str, Row] = {
    "wall": Row(QUESTION, "points into private material from another zone", WHOSE),
    "attribution": Row(QUESTION, "has a question only you can answer", WHOSE),
    "correction": Row(QUESTION, "holds a value you corrected, and the correction is not finished", "The old and the new value disagree, and only you know which is right."),
    "mechanical": Row(SCRIPT, "needs a small fix that could not be made", "Garrick makes a fix this small at night. This one was held back."),
    "parked-pointer": Row(CLOSED, "is the memory pointer of a parked thread, and it is still in the memory index", "Garrick moves a memory pointer only when you say so."),
    "behind": Row(CLOSED, "names a file whose copy here is older than the shared one", "The shared copy is the one that counts, so there is nothing to fix."),
    "fade": Row(CLOSED, "has pages that have not been used for a long time", "Pages move out of the way only when you say so."),
}

# One row for each check: what a finding of it is when no shape below says otherwise.
TABLE: Dict[str, Row] = {
    "walls": KINDS["wall"],
    "anonymous": Row(QUESTION, "names a party or a person, in a project that is meant to name nobody", "Only you can say whether the name may stay."),
    "band": Row(CLOSED, "does not load the band Garrick draws in Claude Code", MACHINE),
    "changed": Row(CLOSED, "has a changed fact that does not read: no date stands between its two values, or they are the same", YOURS),
    "claude-md": Row(QUESTION, "is an instruction file that stops Claude Code reading Garrick's own", UNREAD + " Garrick does not remove a file it did not write."),
    "cmux": Row(CLOSED, "has a cmux setting that Garrick expects to be different", MACHINE),
    "connectors": Row(QUESTION, "has a service that waits for your answer in Settings, so its results are not checked against the walls", UNGUARDED),
    "context": Row(QUESTION, "has a row about a zone or a party that cannot be read as it stands", WHOSE),
    "decisions": Row(CLOSED, "is a decision page that is not written the way the others are", SHAPE),
    "deliverables": Row(CLOSED, "has a name or a row that Garrick cannot read", "Garrick did not find a date for it, or could not rename it safely."),
    "extras": Row(CLOSED, "is an extra that is installed and not fully set up", MACHINE),
    "finder": Row(CLOSED, "has its Finder menu switched off", MACHINE),
    "generated": Row(QUESTION, "holds pages that a tool builds out of every zone, and they are kept in the history, or can be", UNGUARDED),
    "guard-hooks": Row(QUESTION, "names a read guard that does not run as it should", UNGUARDED),
    "home": Row(CLOSED, "holds a setting that nothing reads any more", "The next update takes it out."),
    "hooks": Row(QUESTION, "does not run the wall check before a commit", UNGUARDED),
    "inbox": Row(QUESTION, "came in and was saved before it was filed, so nothing says whose it is", WHOSE),
    "instructions": Row(CLOSED, "is an instruction file that says too much, or differs from what Garrick shipped", "The words in it are yours, and Garrick does not rewrite them."),
    "knowledge": Row(QUESTION, "is in the Knowledge wiki and may hold what somebody told you in confidence", WHOSE),
    "links": Row(QUESTION, "has a link that may lead into another zone", WHOSE),
    "machines": Row(QUESTION, "says that the workspace is on another computer or in another folder", "The wall check and the nightly jobs run from a full path, and only you can say which computer and folder are right."),
    "meetings": Row(QUESTION, "is a meeting page whose zone or record is not clear", WHOSE),
    "memory": Row(CLOSED, "was learned, and does not say where it came from", YOURS),
    "names": Row(CLOSED, "has a name that is hard to say or to tell apart by ear", "Garrick does not rename your work."),
    "people": Row(CLOSED, "is a person's page with a date Garrick cannot read", SHAPE),
    "placeholders": Row(CLOSED, "still holds a blank from the template it was made from", YOURS),
    "preferences": Row(CLOSED, "holds choices that are not in the history yet", NO_FIX),
    "projects": Row(CLOSED, "is a project page that lacks something Garrick reads", SHAPE),
    "questions": Row(CLOSED, "is a question page that is not written the way the others are", SHAPE),
    "raw": Row(QUESTION, "is a record that changed after it was filed", "Putting the record back would lose the change, so Garrick does not choose."),
    "recall": Row(QUESTION, "holds text of past sessions or a search index, and it was about to be kept in the history", "It can hold text from any zone, so Garrick does not choose."),
    "resume": Row(CLOSED, "has a resume point that does not match the thread's files", "Only a wrap by you or your assistant can say where the thread stands."),
    "review": Row(CLOSED, "has a row in the review record that Garrick cannot read", NO_FIX),
    "settings": Row(QUESTION, "holds check settings that cannot be read, so a check you switched on may be off", "Only you can say what was meant. Until then the checks run without it."),
    "skills": Row(CLOSED, "is a skill, or a link to one, that is out of step with the rest", MACHINE),
    "threads": Row(CLOSED, "is a thread note that lacks something Garrick reads", SHAPE),
    "sources": Row(QUESTION, "came by a mail that is not filed yet, so nothing says whose it is", WHOSE),
    "todo": Row(CLOSED, "is a to-do list with lines Garrick cannot read well", "Garrick does not rewrite your actions."),
    "updates": Row(QUESTION, "differs from what Garrick shipped: something is missing, was changed here, or waits to be merged", "It can be a file that guards your walls, and only you can say whether the change here was meant. To settle it, say \"update Garrick\"."),
    "zones": Row(CLOSED, "lacks a part every zone has", NO_FIX),
    # wiki_lint.py, drift.py, history parents and memory pointers, as nurture.py names them
    "orphan": Row(CLOSED, "links to no other page, and no page links to it", "Garrick cannot tell which page it belongs with."),
    "missing": Row(CLOSED, "links to a page that is not there", "Garrick cannot tell which page was meant, or whether it is still to be written."),
    "drifted": Row(CLOSED, "names a file that differs from its shared copy", "Garrick does not write to a shared folder."),
    "conflict": Row(QUESTION, "names a file that was changed both here and in the shared folder", "Only you can say which of the two is right."),
    "parent": Row(SCRIPT, "has its link to its note in an old form", "Garrick changes a form this small at night. This one was held back."),
    "correction": KINDS["correction"],
    "parked-pointer": KINDS["parked-pointer"],
    "behind": KINDS["behind"],
    "fade": KINDS["fade"],
}

STOPPED = "the check stopped"
STOPPED_ASKED = Row(QUESTION, "made a check stop before its end, so nothing says whether a wall is crossed there", UNGUARDED)
STOPPED_CLOSED = Row(CLOSED, "made a check stop before its end", "Garrick cannot say what the check would have found. The next run tries again.")

# (check, a text its finding holds, the row). The first that matches is taken; the text is the check's own, as it writes it.
SHAPES: List[Tuple[str, "re.Pattern", Row]] = [(check, re.compile(text), Row(*row)) for check, text, row in (
    ("context", r"it is loaded into every session", (CLOSED, "is longer than it should be, and every session reads it", "The words in it are yours, and Garrick does not cut them.")),
    ("context", r"no `## Aliases` table", (CLOSED, "has no table for names that arrive misheard", NO_FIX)),
    ("context", r"a Walls table is still there", (CLOSED, "still holds an old table that nothing reads", "Garrick does not remove what you wrote.")),
    ("decisions", r"carries (?:a zone or parties|both `party` and `parties`)", (QUESTION, "is a decision whose zone or party is not clear", WHOSE)),
    ("decisions", r"only (?:your own answer|you move it)|rests on no raw answer", (QUESTION, "is a decision that no answer of yours stands behind", ANSWERED)),
    ("deliverables", r"is not watched for drift", (QUESTION, "has a row Garrick cannot read, so the shared file it names is not watched for changes", "Only you can say which file and which place were meant.")),
    ("inbox", r"^audio or video is never read", (CLOSED, "is a recording, and Garrick reads only its transcript", "Put the transcript in the inbox, and it is filed.")),
    ("inbox", r"^already filed as", (CLOSED, "is filed already, and a copy was left in the inbox", "Garrick does not delete a file.")),
    ("instructions", r"^missing; an assistant|so an assistant may never read it", (QUESTION, "is an instruction file that is missing, or that no assistant is sent to", UNREAD)),
    ("instructions", r"differs from what Garrick shipped", (QUESTION, "is an instruction file of Garrick's that was changed here", "It holds the rules for your walls, and only you can say whether the change was meant. To settle it, say \"update Garrick\".")),
    ("instructions", r"from the split to settle", (QUESTION, "holds parts of your old instructions that wait for you", "Only you can say which of them still stand. To go through them, say \"finish the update\".")),
    ("knowledge", r"^a source page has |^`type: [^`]*` is not a kind of page|^`[\w-]+` is .+, should be a date written YYYY-MM-DD$|^schema\.json (?:does not read|is not an object)|^its (?:raw|kinds|source|index|log) ", (CLOSED, "is a Knowledge page that is not written the way the others are", SHAPE)),
    ("links", r"^wiki/.+ is in both wikis with no Registry note", (CLOSED, "is about something both wikis have a page on, and neither says which holds what", "Garrick cannot tell which page holds what.")),
    ("links", r"^links \[\[.+\]\], a name both wikis hold, so Obsidian picks one", (ASSISTANT, "links a name that is in both wikis, so it is not clear which page is meant", "Garrick cannot tell which of the two pages is meant.")),
    ("links", r"^no `parent:`, a link to", (ASSISTANT, "does not say which thread or project it belongs to", "Garrick cannot tell which one it is.")),
    ("links", r"^`parent: .+` leads to no live note", (CLOSED, "says it belongs to a note that is not there any more", "Garrick cannot tell which note took its place.")),
    ("links", r"^writes the absolute path of a cloud-synced folder", (CLOSED, "names a shared folder by its full path on this computer", NO_FIX)),
    ("links", r"^line \d+ writes an `obsidian://` link", (SCRIPT, "holds a link that opens Obsidian whatever app you chose", "Garrick cannot tell which file it leads to.")),
    ("links", r"^names `.+` as code; write it as a wikilink", (SCRIPT, "names another note as code, not as a link", "Garrick cannot tell which note is meant.")),
    ("machines", r"sync conflict cop", (QUESTION, "holds a file that two computers changed at once", "Only you can say which copy is right.")),
    ("machines", r"Look at the server first, then at the sync", (CLOSED, "has had no sign of the home server for longer than its limit", "The server may have stopped, or the sync may have. Look at the server first, then at the sync. For a planned stop, ask your assistant to keep this quiet until a day you name.")),
    ("machines", r"whether the home server runs", (CLOSED, "has a sign of the home server that says nothing, because it cannot be read or its time is still to come", "The next sign replaces it. If this stays, look at the clocks of the two computers, then at the sync.")),
    ("meetings", r"^its body is \d+ words, over the \d+ of `meeting-max-words`", (CLOSED, "is a meeting page that is longer than usual", "Shortening it is a judgment about what was said, so Garrick leaves it to you.")),
    ("meetings", r"^file name should be", (CLOSED, "is a meeting page with a name Garrick does not expect", "A new name could break links from other pages.")),
    ("meetings", r"^`[\w-]+` is .+, should be a date written YYYY-MM-DD$", (CLOSED, "is a meeting page with a date Garrick cannot read", YOURS)),
    ("memory", r"only source is inbound", (QUESTION, "holds something learned from what came in, and nobody confirmed it", WHOSE)),
    ("memory", r"has a Learned cell that does not read", (QUESTION, "holds a learned row that does not say who or what it was learned from", WHOSE)),
    ("memory", r"^a learned entry with no origin", (QUESTION, "holds something learned, and does not say who or what it was learned from", WHOSE)),
    ("memory", r"^the memory index ", (CLOSED, "is a memory index that is longer than it should be", "It lies outside your zones, where Garrick keeps no history, so a cut could not be undone.")),
    ("projects", r"`note-max-words`", (ASSISTANT, "is a project page that is getting long", "Garrick could not make it shorter without losing something.")),
    ("projects", r"the work's page would list that folder's file names", (QUESTION, "names a folder of another zone as its own", WHOSE)),
    ("questions", r"which a reader could take two ways", (QUESTION, "is a question whose zone or party is not clear", WHOSE)),
    ("questions", r"so it never comes back$", (QUESTION, "is a question that was put off with no date, so it is never asked again", "Only you can say when to ask it.")),
    ("questions", r"^no bold line to ask", (QUESTION, "is a question page with no question Garrick can read, so it is never asked", "Only you can say what the question was.")),
    ("questions", r"^`status` is ", (QUESTION, "is a question whose status Garrick does not know, so it is never asked", "Only you can say whether it is still open.")),
    ("questions", r"points at no raw answer", (QUESTION, "is a question that counts as answered, and the answer is not in the records", "Only you can say what the answer was.")),
    ("placeholders", r"the install did not finish", (QUESTION, "still holds a blank the installer should have filled", "Until the install is finished, a protection may be missing.")),
    ("raw", r"which git does not know", (QUESTION, "is a record whose accepted change cannot be found in the history", "Only you can say whether the change to the record was meant.")),
    ("resume", r"`resume-max-words`", (ASSISTANT, "has a resume point that is getting long", "Garrick could not make it shorter without losing something.")),
    ("resume", r"still the template's", (CLOSED, "has a resume point nobody filled in yet", "A wrap fills it in.")),
    ("resume", r"names `|links \[\[", (CLOSED, "has a resume point that names something that is not there", "Garrick cannot tell what took its place.")),
    ("threads", r"`note-max-words`", (ASSISTANT, "is a thread note that is getting long", "Garrick could not make it shorter without losing something.")),
    ("settings", r"which has no folder under Zones|^`word-budgets` takes|^`[\w-]+` gives .+ (?:no value$|which is not a commit)", (CLOSED, "names something in the check settings that is not there", "Every other check setting is read, and this one guards no wall.")),
    ("todo", r"longer than \d+ characters", (CLOSED, "is a to-do list with lines that are longer than an action should be", "Garrick does not rewrite your actions.")),
    ("zones", r"^has no AGENTS\.md$", (QUESTION, "has no instructions for an assistant", UNREAD)),
    ("zones", r"no pre-commit wall check|has the pre-commit wall check but not|commits here are refused|not its own git repository",
     (QUESTION, "does not check the walls before a commit", UNGUARDED)),
)]

# What check.py says of a reference or a page that crosses, whatever the check. Read before every shape above, since a page's own words can
# stand in a finding: a link named after a harmless finding is still a link across.
CROSSING = re.compile(r"zones never reference each other|that zone is walled|walled from each other|is walled and this|in another zone|names more than one zone|"
                      r"(?:anyone|nobody)'s confidence|crosses every wall|placed nowhere|^unfinished: no zone|^`zone` |^frontmatter `zone` |^no `zone:`|with its zone and parties")

# What a finding about a wall, or about whose material something is, says in the words of any check, one not written yet too. Read only for
# a finding no row knows: too wide on purpose, since the worst it does is ask.
WALL_WORDS = re.compile(r"\bwall|\bzone|\bpart(?:y|ies)\b|confiden|\bprivate\b|\bwhose\b|repeats wording|a Meetings page|eight or more words", re.I)
CROSSES = Row(QUESTION, "names something that belongs in another zone, or does not say whose it is", WHOSE)
UNKNOWN_ASKED = Row(QUESTION, "may hold material that belongs somewhere else", "Garrick does not know this check, and it is about a wall or about whose material this is.")
# (a path like this, what kind of page it is): the words of a finding no row knows.
PAGES = ((r"^Wikis/Meetings/(?:.*/)?people/", "a person's page"), (r"^Wikis/Meetings/(?:.*/)?decisions/", "a decision page"), (r"^Wikis/[^/]+/questions/", "a question page"),
         (r"^Wikis/Meetings/", "a page of the Meetings wiki"), (r"^Wikis/Knowledge/", "a page of the Knowledge wiki"), (r"^Zones/[^/]+/Todo\.md$", "a to-do list"),
         (r"^Zones/.*/Threads/", "a thread's note"), (r"^Zones/[^/]+/([^/]+)/\1\.md$", "a project page"), (r"^Zones/.*/(?:Deliverables|Sources)/", "a project's file"),
         (r"^Zones/", "a note of a zone"), (r"^System/", "one of the workspace's own files"))


def page_kind(path: str) -> str:
    """What kind of page a path is, in plain words, for a finding no row knows."""
    return next((said for text, said in PAGES if re.search(text, path)), "a file")


def _text(item: dict, name: str) -> str:
    return str(item.get(name) or "") if isinstance(item, dict) else ""


def said_of(item: dict) -> str:
    """The check's own words: the message, or the record's line with the path in front of it taken off."""
    text, path = _text(item, "message") or _text(item, "line"), _text(item, "path")
    return re.sub(r" \(held: .*\)\s*$", "", text[len(path) + 2:] if path and text.startswith(path + ": ") else text)


def _speaks_of_a_wall(item: dict) -> bool:
    """Whether the words of a finding no row knows speak of a wall. Its own path is left out: every page of a zone is under `Zones/`."""
    path = _text(item, "path")
    texts = [t[len(path):] if path and t.startswith(path) else t for t in (_text(item, "message"), _text(item, "line"))]
    return bool(WALL_WORDS.search(" ".join([_text(item, "check")] + texts)))


def known(item: dict) -> bool:
    """Whether a row of the table is for this finding."""
    kind = _text(item, "kind")
    return kind in KINDS or kind == "judgment" and (_text(item, "check") in TABLE or said_of(item).startswith(STOPPED))


def always_asked(item: dict) -> bool:
    """A finding about a wall, or about whose material something is. Read from the kind, then from the row, then from the words where no
    row knows it, so one that is malformed, or of a kind nobody wrote yet, is asked and never put away."""
    kind, check = _text(item, "kind"), _text(item, "check")
    if "wall" in kind.lower() or "attribution" in kind.lower() or "wall" in check.lower():
        return True
    if known(item):
        return row(item).why in (WHOSE, UNGUARDED)
    return _speaks_of_a_wall(item)


def row(item: dict) -> Row:
    """The row of a finding: `item` holds Nurture's kind, the check's name and its text (`message`, or `line` as the record keeps it)."""
    kind, check = _text(item, "kind"), _text(item, "check")
    if kind in KINDS:
        return KINDS[kind]
    if kind == "judgment" and said_of(item).startswith(STOPPED):       # named after its function: `obsidian_links`, `claude_md`
        name = check.replace("_", "-")
        asking = {c for c, r in TABLE.items() if r.cls == QUESTION} | {c for c, _, r in SHAPES if r.cls == QUESTION}      # what it could have asked
        asks = any(name == c or name.startswith(c.rstrip("s") + "-") or name.endswith("-" + c) for c in asking)
        return STOPPED_ASKED if asks else STOPPED_CLOSED
    if kind == "judgment" and check in TABLE:
        text = said_of(item)
        if CROSSING.search(text):
            return TABLE[check] if TABLE[check].cls == QUESTION else CROSSES
        return next((r for c, shape, r in SHAPES if c == check and shape.search(text)), TABLE[check])
    if "wall" in kind.lower() or "attribution" in kind.lower() or "wall" in check.lower() \
            or _speaks_of_a_wall(item):
        return UNKNOWN_ASKED
    path = _text(item, "path")
    return Row(CLOSED, "is %s, and a check found something in it" % page_kind(path) if "." in path.rsplit("/", 1)[-1] else "holds something a check found", "Garrick has no fix for it yet, and no plain words for what was found.")


def asked(item: dict) -> bool:
    """Whether the finding is a question for the user, when Garrick tidies by itself (`tidy` on `auto`)."""
    return row(item).cls == QUESTION
