#!/usr/bin/env python3
"""page_action.py: what the status page's action buttons do.

    echo '{"verb": "todo-done", "zone": "Work", "file": "Todo.md", "key": "…"}' | \\
        python3 page_action.py --workspace ~/Garrick

Garrick.app runs it when a button
on the page asks; nothing else can, because a browser has no way to reach it.
Ask (ask.py) runs what it proposes through perform(), the same
check and the same record. A session runs it too (#344), with the verb and its
options in place of JSON, and reads the sentence it prints:

    python3 System/status/page_action.py park --zone Work --project Acme --thread Pricing

So one action has one executor, whoever asks: the stale check, the zone lock,
the commit with the wall check and the record. It asks for no page build
(0.98.0): no build writes a page, and the app reads the change itself.
Each verb changes one thing, and the ones that change a note commit it in the
zone's repository, as the skills would:

    todo-done   tick a Todo line, with Obsidian Tasks' ✅ date; "keys" in place
                of "key" ticks several lines of one note at once, the batch the
                page sends for the ticks made within a few seconds of each
                other: one lock, one edit, one commit ("Work: done, 3
                actions"), and refused as a whole when one line has moved
    todo-undo   reopen a line ticked from the page, or several by "keys"
    todo-next   mark an open line of Todo.md as its thread's next step (the tag `#next`, #1082): the thread's other lines lose the
                mark and the Next action row in its note says the line, in one commit; todo-not-next takes the mark off,
                and leaves the note as it is
    todo-date   set or clear its date: 📅, or ⏳ on a #waiting line; "-" clears
    todo-add    a new line in the zone's Todo.md, from the Todo list's + button:
                {"zone", "text", "target": "-", "Project" or "Project/Thread",
                "date": an ISO date or "-"}; the Inbox, or with a date where a
                dated line goes; a line already there is refused
    todo-edit   reword an open line, keeping its thread, tags, sources and dates:
                {"zone", "file", "key", "text"}; one commit, "Work: reworded, ..."
    todo-retire move an open line, still open, to the zone's expired archive with
                the source that replaced it: {"zone", "file", "key", "reason"};
                one commit covers Todo.md and the archive; nothing is deleted
    park        a thread note's status to parked, with a dated entry:
                {"zone", "file"}, or by name {"zone", "project", "thread"?};
                with no thread, the project's hub, and all of it is parked.
                The edit is System/tools/scaffold.py's, as a new project's
                is; the commit is this file's, so a wall refusal puts the
                note back. A thread already parked is refused
    wake        and back to active
    run         start a scheduled job now, through launchd, so it keeps its
                own wrapper, lock and log; it changes no note itself. A job
                whose lock (job.py's) is held is already running, and refused
    new-project a project, as "new project" by voice: {"zone", "name", "party",
                "thread", "heading"}; one job unless "heading" says separate
                jobs, and no thread unless one is named; committed in the zone
    new-thread  a thread in a project: {"zone", "project", "name"}; the project
                decides where its papers are (one job: the project's; separate
                jobs: its own), so a request that names "papers" is refused
    layout      the project's switch, one job or separate jobs: {"zone",
                "project", "heading": true} splits it into separate jobs,
                {"zone", "project", "join": true, "resume_from"?} joins it
                into one job; "check" and "plan" say what would move and write
                nothing; a thread or "papers" is refused
    check-name  whether a new name would do, making nothing, for the form as
                it is typed: {"kind": "project", "thread" or "rename", and the
                fields of that verb}
    rename      a project or thread and every link to it in the zone:
                {"zone", "project", "thread"?, "to", "plan_digest"?}
    move        a thread to another project of its zone, every link to it
                following, in one commit: {"zone", "project", "thread", "to", "plan_digest"?}
    delete      without "confirm", what would go; with "confirm" naming it,
                gone in one commit: {"zone", "project", "thread"?, "confirm"?}
    undo        a rename or deletion, while it is the zone's last commit:
                {"zone", "commit"}
                These six run System/tools/scaffold.py and nothing else, so
                the page, the voice command and the script make the same
                folders, notes and commits.
    settings    which ways to open a thread the page offers, and which one
                clicking a thread's name runs: {"launchers": ["note", "cmux"],
                "default": "cmux"}, with "preview" for whether Explore's cards
                offer Preview, which is never the default, and "open-with",
                "note" or "finder", for what *Open* shows; each zone's colour
                and icon: {"zones": {"Work": {"color": "Teal", "icon":
                "briefcase"}}}; or both. Settings › Graph colours: {"graph":
                {"project": "Teal"}}, a colour for each kind of note Explore
                draws, the whole section; a kind left out keeps its default.
                Kept in System/garrick-settings.json, committed with the
                workspace, so the app and the cmux desk agree. A zone
                whose colour changed has its open cmux workspace recoloured,
                when the cmux extra and cmux are there. Settings ›
                Notifications: {"notifications": {"tell": {...}, "after": 2,
                "quiet": {...}}}, which notices this Mac shows, checked and
                kept by System/tools/notifications.py.
                Settings › Home:
                Settings › Memory: {"memory": {...}}, how pages fade out
                of the wikis (#108), checked here against the shape
                System/tools/fade.py keeps; saving moves no page.
                Settings › Menu bar › Answer in the Ask box: {"ask": false}, on
                unless saved off; the Ask box reads it at each use.
                {"desk-agent": "codex"}, which assistant a cmux tab starts,
                written by the cmux extra's desk.py into System/desk.json
    release-check  Settings › About Garrick's Check for updates (#410):
                release.py latest --now, the click being the consent for that
                one request, not for the update: the page offers a newer release
                with two buttons and posts release-update only on Update now (#557).
                Says what it found and whether this workspace
                may be updated. It changes no workspace file but the kept answer
    band-update  Settings' Update the band: the update's own band steps, from
                the release the workspace runs. It takes no field. Only the
                app's bridge sends it (PAGE_ONLY).
    hooks-refresh  the button beside "The guard hooks are from an older Garrick" in the update's report (#955): the update's own copy of
                its hook files over the folder the assistant's settings name, from the release the workspace runs. It takes no
                field, and it writes nothing where the update would not. Only the app's bridge sends it (PAGE_ONLY).
    release-update  the update to the release the check found, after it:
                release.py update --tag <that release> --apply (it never says yes
                to the zone-walls step: while that waits nothing is installed and
                the reply, state "waits", carries what the yes would change), and only when
                the running version is older than it by semantic comparison;
                a build that is not older, or that cannot be read, is refused
                with the reason. The report comes back as counts and lists.
                When the plan lists Garrick-shipped files with changes not
                committed (its `uncommitted`), nothing is applied and the reply,
                state "held", names them by path and repository. {"held": "commit"}
                then commits those paths only, one commit per repository, through
                the repository's own hook, and applies; {"held": "rest"} applies
                and skips them. The paths come from a plan made on that request,
                never from the request
    commit-files  the *Commit them* button of the Overview's row for a repository with changes not committed (#595):
                {"zone", "files"}, the files the row lists, as paths from the workspace root; or {"undo", "repo"}, which
                reverts the commit that button made. Only the app's bridge (`via: page`). It runs the engine's bounded
                commit (engine.run_bounded: at Act, no send, share or delete, those files only, through the zone's own
                hook) after checking the request again: one zone, every file one the repository shows as changed now,
                none a link, none changed more than 30 days ago, no more than COMMIT_MOST of them. With an engine that has no
                bounded commit, or one that is not available (Ask off, a failed capability check), nothing is written
                and the reply says so
    chase       the *Chase* button of a Follow-ups row on the Overview: {"zone", "file", "key"}, a Waiting on line whose chase day has
                come. Only the app's bridge (`via: page`). It hands the line to the engine at the Ask channel's own autonomy
                to draft the message (Read tools only), and then code decides. At Act, or Full, it queues the send through
                `hold` and sends nothing: the tool is the one `chase.tool` names in System/garrick-settings.json and the
                recipient is an address read from this zone's Inbox, so the confirmation shows both, built by code and not
                by the assistant. At Read, with no such tool or address, or when a send is already waiting for the line,
                it returns the draft to copy and holds nothing. With the engine unavailable (not Claude, a failed
                capability check, Ask off) nothing is drafted and the reply says so, with the request to give an assistant.
                It never sends
    walls-unallow  takes an allowance away (allow once): {"path", "id"}, the file
                from the workspace root and the refusal's id. The ledger
                System/walls-allowed.json loses the entry and the refusal comes
                back at the next commit
    walls-look  read only, for the Context queue's wall question (#548): {"place", "path"?, "id"?},
                the place the queue is on (`Zones/<Zone>` or `Wikis/<Wiki>`). With a path, the
                wall check's findings for that file now; without, for the whole place. With a
                path and an id, the words that file shares with the file the finding names, and a few
                words around them in each, run through the check now, so they come from the files
                and never from the request. They go to the dialog in the reply and nowhere else: not
                a file, not the audit log, not the journal. Only the app's bridge (`via: page`)
    walls-allow  writes one allowance (allow once, #550): {"path", "id", "blob"}, the same ledger
                entry `check.py allow` writes, with `by: page`, committed alone in the workspace's
                own repository. The page sends it only after `walls-look` showed both texts, and
                `blob` is the file as that look read it: if the file has changed, nothing is
                written. Only the app's bridge (`via: page`): the ask box and a session are
                refused, and the command line has no verb for it
    count-card  one card of the page opened (#651): {"card"}, an id from view.py's CARDS, added to today's count in
                System/garrick-usage.json when the setting `usage-counts` is on. Nothing else is kept; any other value is
                refused and nothing is written. Only the app's bridge (`via: page`). It commits nothing and keeps no
                operations record
    first-steps  what the Start here card records (#959): {"done": "resumed" | "closed" | "back"}, *Resume* pressed once,
                the card closed, or brought back from Settings, kept in System/generated/first-steps.json. Any other value
                is refused and nothing is written. Only the app's bridge (`via: page`). It commits nothing and keeps no operations record
    memory-preview  what Settings › Memory's unsaved values would do now:
                {"memory": {...}}; System/tools/fade.py's counts() for
                them, per wiki, as "counts", and, from a fade.py with
                preview(), the first pages that would move and those
                active work keeps, as "preview". It only reads
    answer      a Needs you question answered by one of its options (#175):
                {"zone", "file", "label"}; the work's Next action becomes
                what the option leads to, with a dated entry, the question
                says answered, and both are committed in one commit
    question-answer  a wiki question answered in the user's own words (#224):
                {"wiki", "file", "words"}. The words are filed first, word for
                word, as Wikis/<Wiki>/raw/answers/<YYMMDD> - <slug>.md, with
                the question and the date; only then does the question say
                answered and point at that record. Nothing else is written,
                no page is changed (the meetings and knowledge skills do that,
                see question-work), and nothing is committed
    question-later   a wiki question put off to a day: {"wiki", "file", "until"}
    question-close   a wiki question with nothing to work in: {"wiki", "file"}
    question-open-sections  the lines under a page's *Open* or *Open issues*
                heading as questions (#224, point 8): {"wiki", "confirm"?,
                "pages"?}. Without confirm: read only, the lines that would
                become a question file and the pages that cannot, with why.
                With "confirm": true: one question file per line, the page as
                origin and pages, its zone and parties copied exactly (a
                Knowledge question has neither). No page is changed
    question-decide  Record as a decision (#224, point 5): {"wiki", "file", "words"}.
                One transaction writes the words as the raw answer, word for
                word, then the decision page Wikis/Meetings/wiki/decisions/
                <YYMMDD> - <slug>.md with status: valid, the same zone and
                parties as the question, and the words under Decision; the
                question then says answered and points at both. Meetings
                only: a question with no zone is refused. The
                status of a decision is never changed by any other verb
    question-work    read only: the pages an answered question may change, and
                the record to cite. A page walled from the question's parties
                is left out and the wall sentence said; a question whose
                pages sit on both sides of a wall is refused with it
    question-done    an answered question marked done once its pages are worked in
    later       "Not now": {"zone", "file", "until"?}; the question put off
                to tomorrow, or to the day `until` names, and committed
    continue    a piece of work opened in Claude's desktop app, already
                oriented: {"zone", "file"}, its note. Continue and, since #180, every Open in Claude on a thread
                (the Threads card, the graph's panel, the app's menu and
                panel). Its own record is committed, a headless `claude -p`
                asks "Where am I on <it>?" (say_name()), and that session
                opens with `claude --desktop --resume`, under a
                pseudo-terminal (handoff.py, beside this file)
    ask-desktop Ask something: {"prompt"}, asked the same way in the
                workspace's own folder; where the desktop app cannot open
                it, the answer comes back in the reply, as "answer"
    example     the example put away or brought back: {"do": "archive"}
                or "restore", through System/tools/example.py (#174)
    fix         a check finding Nurture has a mechanical fix for, fixed from
                the Threads card's `check` chip (#179): {"zone", "file"}, the
                note the finding names. System/tools/nurture.py's own `fix
                --yes`, scoped to that note and run as its nightly run is
                (GARRICK_HEADLESS=1), so it applies only the mechanical kind,
                commits in the zone and puts the note back when the wall
                check refuses; under the zone's lock
    finding     an answer to a finding on the Checks card's queue (#535):
                {"kind", "path", "answer"}, closed by finding_queue.py's table,
                which says for each kind of finding which answers this verb
                takes. move-older applies System/tools/history.py to the note and
                commits it in its zone, as the page commits anything: the
                wall check runs, and a refusal puts the note back. preview says
                what it would move, as counts, and writes nothing. later is Not now: the finding is hidden
                for a week in System/generated/status-later.json, which holds a
                key for each finding and the day it returns, never a path, and
                which no check reads. A wall finding has no answer here: it is
                handed to the assistant, or opened with note-open
    files       where a piece of work's files live (#189), from its page:
                {"zone", "file", "do"}, do one of copy, refresh, media-in,
                media-out, move, undo, keep-copy, delete-copy. A copy and
                moved files are kept in the project's Files/ folder, with a
                history of their own (work_files.py, beside this file); the
                hub's `storage:`, the project's .gitignore and its Claude
                settings are committed by name, and put back if refused. A
                copy or a move that Stop ends, or that fails, leaves nothing
                behind, and nothing leaves the user's folder until every file
                is copied and checked
    files-stop  Stop, while a copy or a move is still copying and checking
    files-progress  how far one has got; it only reads
    work-file   a moved file opened, the work's Files/ folder in Finder, or
                an earlier version opened to read or saved as a separate file:
                {"zone", "file", "do", "path"?, "version"?, "to"?}
    note-read   a note drawn for Explore's Preview (#206): {"path"}, from the
                workspace's folder, a .md file inside Zones/ or Wikis/ once
                every link is followed; "title" and "html", guide.py's
                rendering, in the reply, or why not, with "missing" for a
                note that is not there. It only reads
    note-open   that note opened in the app the Mac uses for a .md file:
                {"path"}; the same checks, and nothing written
    session-url a new session in the Claude or Codex desktop app (#652):
                {"key": "claude" or "codex", "folder"}. The folder only
                names the project or thread, and is checked as an open by
                folder is. The reply carries the link the app opens ("url"),
                built here from the folder the workspace holds and "open
                <name>", the name the threads skill says; nothing in the
                request is ever part of it. It only reads. Or {"key", "do": "setup"},
                the Start here card's *Set up Garrick* (#1065), with no folder and no
                words: the link then opens the workspace's own top folder with "Set up
                Garrick", both named here
                Only the app's bridge sends it (PAGE_ONLY): a session is refused,
                so it cannot ask whether another zone's project exists

What a Todo verb says it did is the line's text without its Markdown links,
cut to SAID_TEXT characters: the link back to a meeting belongs in Todo.md,
not in a toast. A batch that saved says "Saved 3". Any action whose commit the
zone's wall check refused, from a click or the ask box, ends on the rule's own
sentence, operations.py's WALL_REFUSAL, word for word, and says nothing of
what the check found (#107, #172): a tick, a date, a new line, park and wake,
an answer, a new project or thread, a rename or a deletion.
Every helper that commits takes that sentence as `wall`, with no default, so a
verb added later cannot forget it. A refusal for any other reason still says
why.

A line is named by its zone, its file and the hash of its exact text, so a page
built before the line last changed finds nothing and is refused, rather than
ticking another line. A date changes a line's text, and so its key, and the
page learns the new key only when it rebuilds; until then a second click on the
same row still carries the old key, so the handler keeps, for an hour, which
old key became which new one (todo-rekeys.json in the jobs folder) and follows
it. Every path must be a live note inside a zone. When the zone's wall check
refuses the commit, or is still running after COMMIT_TIMEOUT, the file is put
back as it was, unless it was edited meanwhile, in Obsidian say: then it is
left as it is, and the reply says so. A check stopped that way had found
nothing wrong yet, so the reply also says that a commit by hand, which waits
for it, goes through. A new project or thread stays made, unstaged.

Every click is its own process, so two quick clicks, or a click and an ask,
can run at once. Each takes a lock on the zone first (page-action-<zone>.lock
in the jobs folder) and holds it from reading the note to committing it; a
second request waits for the first. A wrap takes the same lock for its whole
run (#1089); a request that gives up after 45 seconds says that a wrap is
running, when one is. The rekey map has a lock of its own.

The cmux verbs need the cmux extra and cmux itself.

Every verb is declared in one table, System/tools/operations.py's DECLARED,
found as ops_lib() finds it: the fields a request may carry, which of them
say what it is, what it touches, whether it commits, whether retrying it is
safe, and what must still be true for it to run. Two things come of that
here. A field the verb does not declare is refused by name, rather than
ignored as it was before, so a request cannot carry something that widens
what the action touches; and park, wake and the three Todo verbs with a key
check their fingerprint first: the note's `status:` for park and wake, so a
second park of an already parked thread says so instead of writing another
dated entry, and the hash of the line's exact text for the Todo verbs, which
todo_lines keeps. Both refusals take their words from that module, so the
sentence read is the same whichever way the request arrived. Without it,
nothing is validated and park and wake say what they said before.

Park, wake and the four Todo verbs also leave a durable record, so a page
that was reloaded, or an app that was quit, can find the action again and
learn how it ended. System/tools/operations.py, found as ops_lib() finds it,
keeps it as one JSON line per state in operations.jsonl in the jobs folder:
queued, running (with the phase "checking" while the wall check runs), then
completed, or failed with an outcome of refused, crashed or unknown. The reply
to such a request then also carries "op", "state" and "outcome", and a
failure's "say" is the module's sentence for that outcome, so a refusal
never reads as saved. {"verb": "operations"} reads the open set back. A
request identical to one under way, or just saved, is answered from the
record instead of being done twice; one that repeats an action the record
holds, past that short window, is told what was done and when and asked
whether it is meant a second time ("again" in the reply names that action),
and only the same request sent with "confirm" naming it is done again.
perform() is that whole path, which the ask box takes too, so a request
typed into it is recognised as one clicked on the page is. Without the
module, or with a jobs folder that cannot be written, every reply is what it
was before: the record is best effort, as the audit log is, and stops
nothing. How long each of those waits is operations.py's clock.

Every request, done or refused, is one line in page-actions.log in the jobs
folder (agent.py's jobs_dir(): GARRICK_JOBS_DIR, or ~/Library/Logs/garrick-jobs
on a Mac): the time, the verb, the fields it names and what came of it. Only
the fields a verb reads are written, the text of a new line cut short, so
nothing else a request carries reaches the log. The host hands the request
and the reply to the page (window.GarrickActed), which moves a parked or woken
row at once; the app does the same for each action the ask box ran. The line
ends with who asked, `page`, `ask` or `session`, and so does the record. The
reply is one line of JSON: {"ok": true|false, "say": "…"}. Since 0.98.0 it never says "built", which every app already
reads as "read again yourself". Standard library only.
"""

from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import hashlib
import html
import importlib.util
import inspect
import json
import os
import re
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import time
import unicodedata
import urllib.parse
from pathlib import Path
from typing import Optional

try:
    import fcntl
except ImportError:             # not on Windows, where the status app does not run
    fcntl = None

sys.dont_write_bytecode = True
VERBS = ("todo-done", "todo-undo", "todo-date", "todo-add", "park", "wake", "run", "settings",
         "new-project", "new-project-party", "new-thread", "check-name", "rename", "move", "delete", "undo",
         "layout",
         "answer", "later", "question-answer", "question-later",
         "question-close", "question-decide", "question-open-sections", "question-work", "question-done", "continue", "ask-desktop", "example", "fix",
         "suggestion", "start", "stop-using", "bring-back", "files", "files-stop", "files-progress",
         "work-file", "memory-preview", "note-read", "note-open", "release-check", "release-update", "band-update", "hooks-refresh",
         "walls-unallow", "walls-look", "walls-allow", "finding", "note-add",
         "commit-files",
         "todo-edit",
         "todo-retire",
         "todo-next", "todo-not-next",
         "chase",
         "outbox-drop",
         "inbox-run", "intake-answer",
         "machine-role", "read-guard",
         "connected-service", "channel-answers",
         "count-card",
         "first-steps",
         "jobs-note-hide",
         "remote",
         "wrap", "session-url", "look-now",
         "note-copy", "note-edit", "copy-look", "copy-replace", "copy-discard", "copy-undo")
SKIP = {"archive", "_template", ".git", ".obsidian", ".trash"}
# The ways to open a thread Settings lists: the note's own link, Explore's Preview (#219),
# which is switched on and off with them but opens nothing, then status.py's LAUNCHERS.
LAUNCHERS = ("note", "preview", "finder", "cmux", "codex", "claude")     # one row for each app since 0.80.0 (#682)
DESK_AGENTS = ("claude", "codex")      # which assistant a cmux tab starts: cmuxlib's AGENTS
# What Settings › Zones offers: cmux's named colours and status.py's ZONE_ICONS.
ZONE_COLOURS = ("Red", "Crimson", "Orange", "Amber", "Olive", "Green", "Teal", "Aqua", "Blue", "Navy", "Indigo",
                "Purple", "Magenta", "Rose", "Brown", "Charcoal")
# What Settings › Graph colours offers (#291): the same, less the three a ring on the graph uses; status.py's
# GRAPH_OFF. A kind is one of status.py's KINDS, or one found from a wiki's pages, which is named by its type
# as status.py's found_kind() names it: lower case, of letters, digits, spaces, hyphens and underscores, neither
# starting with an underscore nor longer than its FOUND_KIND_MAX. This request cannot see the pages, so it holds
# a found kind to that shape; a kind no page has is never drawn.
GRAPH_OFF = ("Red", "Crimson", "Amber")
GRAPH_KINDS = ("project", "thread", "note", "meeting", "mail", "person", "source", "concept", "entity", "decision")
GRAPH_FOUND = re.compile(r"[^\W_][\w -]{0,59}")
# Settings › About Garrick: how often, in days, the check for a newer Garrick runs (garrick_lib's RELEASE_CADENCES).
RELEASE_CADENCES = (1, 7)
ZONE_ICONS = ("briefcase", "house", "flask", "rocket", "book", "globe", "heart", "star", "leaf", "wrench", "chart", "shield")
# What the audit log may name of a request, and how much of a new line's text.
LOGGED = ("zone", "file", "project", "thread", "folder", "key", "keys", "date", "target", "job", "launchers", "default", "open-with", "zones", "graph",
          "name", "party", "new_party", "kind", "to", "confirm", "commit", "test", "find-chat", "home", "label", "until",
          "do", "id", "answer", "suggested", "path", "version", "agent", "wiki", "role", "server", "mode", "cross")       # never "token"
LOGGED_TEXT = 60
LOGGED_SAY = 160
# What a Todo verb says it did: the line's text, no longer than this, and
# without its Markdown links (#107). The most lines one batch may name.
SAID_TEXT = 60
FILED_TEXT = 200                  # a filed action is listed whole enough for `line` to find it again (#832)
KEYS_MAX = 50
MDLINK = re.compile(r"!?\[([^\]]*)\]\([^)\s]*\)")
WIKILINK = re.compile(r"\[\[([^\]|]*)(?:\|([^\]]*))?\]\]")
# One line of what the zone's wall check prints when it refuses a commit:
# check.py's report_staged(), as the pre-commit hook runs it. WALL_IN finds
# it inside a longer line, as scaffold.py folds git's output into its refusal.
# Each ends with the fix for its kind of finding, and every fix says "commit again".
WALL_LINE = re.compile(r"^Commit refused: .+\. [^.\n]*\bcommit again\b")
WALL_IN = re.compile(r"(?:^|\s)Commit refused: .+?\. [^.\n]*\bcommit again\b")
REKEY_HOURS = 1
# Seconds: how long one git command may take, then a commit's whole share
# (add, commit and its hooks), then how long a request waits for another on
# the same zone. A commit runs the zone's wall check, which on a large
# workspace reads every meeting and project file the first time (see
# check.py's NoteCache): a minute or more while another job has the disk.
# The Mac app waits as long as the script takes. The
# first two are operations.py's clock, read below once ops_lib() is defined.
LOCK_WAIT = 45
# A lock with no record of its own, left by an older job.py, holds for the
# default limit job.py gives it: twice the watchdog's 1500 s, the sign-in
# retry's 300 s and its 600 s of slack.
LOCK_HOLD = 2 * 1500 + 300 + 600
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September",
          "October", "November", "December")


# The one verb that only reads: the journal's open set (operations.py). It is
# not in VERBS: without the module it is an unknown action, as it always was.
JOURNAL_VERB = "operations"
HERE = Path(__file__).resolve().parent
_OPS_LIBS: dict = {}
# The action in hand, for the two places that know a phase: when the zone's lock
# is had, and when the wall check starts. None for anything without a record.
CURRENT = None
CALLER = None                   # the `via` of the request in hand, which lock_why() reads
# The commit record of the action in hand (operations.py, #716): the repository it is for and the trailers its commit
# there carries. None for anything that makes no commit or keeps no record.
RECORD = None


class Refused(Exception):
    pass


class KeepRecord(Refused):
    """A refusal that leaves what was filed where it is: the user's own words
    are evidence, so a transaction does not take them away when the question
    that cites them could not be updated."""


def ops_lib(ws: Optional[Path] = None):
    """The first System/tools/operations.py that loads and speaks the API this
    file expects, or None: the workspace's own copy first, then the one beside
    this folder (an extra sits in System/, a step from System/tools/), then a
    Garrick clone's template/, which is what the tests run against."""
    key = None if ws is None else Path(ws)
    if key not in _OPS_LIBS:
        found = None
        places = ([Path(ws) / "System" / "tools" / "operations.py"] if ws is not None else []) + [
            HERE.parent / "tools" / "operations.py", HERE.parent.parent / "template" / "System" / "tools" / "operations.py"]
        for src in places:
            if not src.is_file():
                continue
            try:
                spec = importlib.util.spec_from_file_location("garrick_operations", str(src))
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
            except Exception:
                continue
            if getattr(mod, "API", None) == 1 and callable(getattr(mod, "start", None)):
                found = mod
                break
        _OPS_LIBS[key] = found
    return _OPS_LIBS[key]


# The parts of this file: sections that stand in files of their own, beside it. Each is loaded here, as this file is, and not when it is
# first asked for: a process that lives long (the read helper, the remote service) then keeps the parts that came with its copy of
# this file, also after an update has put newer ones on the disk. A part takes no name from here while it loads, only when it runs.
PARTS = ()


class _Core:
    """What a part sees as `core`: this file, whatever name it was loaded under. A name is read from this file, and written to it, when
    the part uses it, so that one replaced here is replaced for the part too."""
    def __getattr__(self, name):
        try:
            return globals()[name]
        except KeyError:
            raise AttributeError("page_action.py has no %s" % name) from None

    def __setattr__(self, name, value):
        globals()[name] = value


def _load_part(name: str):
    """One part as a module of this copy's own, never in sys.modules, where a second copy of this file would find it; None for one that is
    missing or does not load, which then refuses its own actions (_part()) and stops no other."""
    try:
        spec = importlib.util.spec_from_file_location("garrick_" + name[:-3], str(Path(__file__).with_name(name)))
        module = importlib.util.module_from_spec(spec)
        module.core = _Core()
        spec.loader.exec_module(module)
    except Exception:
        return None
    return module


_PARTS = {name: _load_part(name) for name in PARTS}


def _part(name: str):
    """A part, for the thin calls that stand here in its functions' names."""
    if _PARTS.get(name) is None:
        raise Refused("System/status/%s is missing or does not load, so nothing was done; ask your assistant to update Garrick again" % name)
    return _PARTS[name]


# operations.py's clock (#137): how long a commit and a git command may take,
# every client's wait derived from them, and how long the record recognises a
# request sent again, in one place. Without operations.py, or with one older
# than its clock, the numbers 0.31.0 used, frozen here: change the clock, not
# these.
BEFORE_CLOCK = {"GIT_TIMEOUT": 60, "COMMIT_TIMEOUT": 300, "TURN_TIMEOUT": 60, "ASK_WAIT": 480}


def clock(name: str):
    """One of operations.py's clock, by name, as ask.py takes its waits too."""
    value = getattr(ops_lib(), name, None)
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else BEFORE_CLOCK[name]


GIT_TIMEOUT = clock("GIT_TIMEOUT")
COMMIT_TIMEOUT = clock("COMMIT_TIMEOUT")
# A git command that meets the zone's index.lock waits and tries again (#722): at most LOCK_TRIES more tries, LOCK_PAUSE
# seconds apart, so about four seconds in all. Only that lock: a command that failed for any other reason is not tried again.
LOCK_TRIES = 8
LOCK_PAUSE = 0.5
LOCK_REFUSAL = "Not saved: another program was using this zone's history. Try again in a moment."    # operations.py's, if it has one
LOCK_STALE = 300            # seconds: a lock file older than this may be left over from a program that stopped


def refuse_undeclared(ws: Path, req: dict) -> None:
    """Closed validation, from the one table (operations.py): a field the verb
    does not declare is refused by name rather than ignored, so a request
    cannot carry something that widens what the action touches. Without that
    module nothing is checked here, which is what every release before it did."""
    ops = ops_lib(ws)
    why = ops.validate(req["verb"], req) if ops is not None and callable(getattr(ops, "validate", None)) else None
    if why:
        raise Refused(why)


def stale_why(ws: Path, verb: str, req: dict, found) -> Optional[str]:
    """What operations.py's precheck makes of the fingerprint read from the
    world now: why the request no longer means what it did, or None to carry
    on. Without the module, the words this file used before it for a line
    that has moved, and nothing for park and wake, whose own handler says
    when there is nothing left to do."""
    ops = ops_lib(ws)
    if ops is not None and callable(getattr(ops, "stale", None)):
        try:
            return ops.stale(verb, req, found)
        except Exception:               # the table is best effort, as the record is
            pass
    if verb.startswith("todo-") and verb != "todo-add" and not found:
        return "that line has changed since the page was built; it rebuilds now, try again"
    return None


def note_event(event: str, *args) -> None:
    """Tell the action in hand where it has got to. A record that cannot be
    written never stops the action."""
    run = CURRENT
    if run is None:
        return
    try:
        getattr(run, event)(*args)
    except Exception:
        pass


def jobs_dir() -> Path:
    """The jobs folder, as agent.py's jobs_dir() finds it: logs, locks and
    heartbeats, outside the workspace, so nothing here is committed."""
    set_to = os.environ.get("GARRICK_JOBS_DIR")
    if set_to:
        return Path(set_to).expanduser()
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Logs" / "garrick-jobs"
    return Path.home() / ".local" / "state" / "garrick-jobs"


def flag_on(ws: Path, name: str) -> bool:
    """A preview feature switched on in System/garrick-flags.json, read as
    status.py's preview_flags() reads it: only a JSON true counts."""
    try:
        data = json.loads((ws / "System" / "garrick-flags.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return isinstance(data, dict) and data.get(name) is True


@contextlib.contextmanager
def held(name: str, wait: float = None, strict: bool = True, busy: str = "another action is still running"):
    """An exclusive lock on `name` in the jobs folder for the length of the
    block, waiting up to `wait` seconds for another process to let it go.
    Strict, a lock that cannot be had is refused, saying `busy`, which for a
    zone is asked for only then; otherwise the block runs without it."""
    wait = LOCK_WAIT if wait is None else wait
    if fcntl is None:
        yield
        return
    try:
        folder = jobs_dir()
        folder.mkdir(parents=True, exist_ok=True)
        fd = os.open(str(folder / name), os.O_RDWR | os.O_CREAT, 0o600)
    except OSError as e:
        if strict:
            raise Refused("cannot take the lock in %s: %s" % (jobs_dir(), e.strerror or e))
        yield
        return
    try:
        deadline = time.time() + wait
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if time.time() >= deadline:
                    if strict:
                        say = "%s; try again in a moment" % (busy() if callable(busy) else busy)
                        raise fails("busy", say) if callable(busy) else Refused(say)
                    break
                time.sleep(0.05)
        yield
    finally:
        os.close(fd)                # and with it the lock


def zone_busy(zone: Path) -> str:
    """Who has the zone: a wrap, where the workspace's wrap_lock.py says that one is running (#1089), else another action."""
    try:
        said = import_file("garrick_wrap_lock", zone.parent.parent / "System" / "tools" / "wrap_lock.py").busy_words(zone)
    except Exception:                   # no such tool, or one from before it could say
        said = ""
    return said if isinstance(said, str) and said else "another action in %s is still running" % zone.name


@contextlib.contextmanager
def zone_lock(zone: Path, given_up=None, done: str = ""):
    """One request at a time per zone, from reading a note to committing it. A wrap takes the same lock, for all of its run (#1089).
    `given_up` puts back what the request wrote before this, when it does not get the lock: the refusal says that nothing was changed.
    Where that cannot be put back, `done` is what the request did already, and the refusal says so instead."""
    def busy():
        if given_up is not None:
            given_up()
        who = zone_busy(zone)
        return "%s, but %s" % (who.replace(", and nothing was changed", ""), done) if done else who
    with held("page-action-%s.lock" % zone.name, busy=busy):
        note_event("running")           # queued until the lock is had
        yield


def audit(req, ok: bool, say: str, via: str = "page") -> None:
    """One line in page-actions.log for every request: what it asked and what
    came of it, and who sent it, `page`, `ask` or `session` (#344), last. A log
    that cannot be written never stops the action."""
    req = req if isinstance(req, dict) else {}
    if ok and req.get("verb") == "remote" and req.get("action") == "approvals":
        return                              # the Ask window asks what waits, again and again (#1018): it changes nothing
    if ok and req.get("verb") == "band-update" and req.get("auto") is True and not say:
        return                              # the app looked at launch or Refresh and ran nothing (#1056)
    parts = [str(req.get("verb", "?"))[:20]]
    for k in LOGGED:
        if k in req and not (k == "name" and req.get("verb") == "remote"):     # the owner's name for a connection is never logged (#897)
            parts.append("%s=%s" % (k, json.dumps(req[k], ensure_ascii=False)[:120]))
    for k in ("text", "prompt"):
        text = req.get(k)
        if isinstance(text, str) and req.get("verb") not in ("note-add",) + REMOTE_ONLY:     # a note is the owner's own words: never logged
            parts.append("%s=%s" % (k, json.dumps(text[:LOGGED_TEXT] + ("…" if len(text) > LOGGED_TEXT else ""), ensure_ascii=False)))
    said = say.replace("\n", " ")
    said = said[:LOGGED_SAY] + ("…" if len(said) > LOGGED_SAY else "")
    line = "%s  %s  ->  %s: %s%s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), " ".join(parts), "ok" if ok else "refused",
                                      said, "  (%s)" % via if via else "")
    try:
        folder = jobs_dir()
        folder.mkdir(parents=True, exist_ok=True)
        with (folder / "page-actions.log").open("a", encoding="utf-8") as f:
            f.write(line)
    except OSError:
        pass


def rekeys(zone: str, rel: str, update=None) -> dict:
    """Old key -> new key for the lines of one note re-dated in the last hour.
    `update` is (old, new): a line re-dated again moves every key that led to
    it on to the newest, and one dated back to where it started drops out."""
    path = jobs_dir() / "todo-rekeys.json"
    scope = "%s/%s|" % (zone, rel)
    if update:
        with held("todo-rekeys.lock", wait=10, strict=False):    # one zone's update never loses another's
            data = recent_rekeys(path)
            old, new = scope + update[0], update[1]
            now = time.time()
            data = {k: ([new, now] if k.startswith(scope) and v[0] == update[0] else v) for k, v in data.items()}
            data[old] = [new, now]
            data = {k: v for k, v in data.items() if k != scope + v[0]}
            try:
                path.parent.mkdir(parents=True, exist_ok=True)
                fd, tmp = tempfile.mkstemp(prefix=".todo-rekeys-", dir=str(path.parent))
                with os.fdopen(fd, "w", encoding="utf-8") as f:
                    json.dump(data, f)
                os.replace(tmp, str(path))
            except OSError:
                pass
    else:
        data = recent_rekeys(path)
    return {k[len(scope):]: v[0] for k, v in data.items() if k.startswith(scope)}


def recent_rekeys(path: Path) -> dict:
    """The rekey map as saved, less what is older than the hour."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            data = {}
    except (OSError, ValueError):
        data = {}
    cut = time.time() - REKEY_HOURS * 3600
    return {k: v for k, v in data.items() if isinstance(v, list) and len(v) == 2 and isinstance(v[1], (int, float)) and v[1] >= cut}


def todo_lines():
    spec = importlib.util.spec_from_file_location("garrick_todo_lines", str(Path(__file__).with_name("todo_lines.py")))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def zone_dir(ws: Path, zone) -> Path:
    if not isinstance(zone, str) or not re.fullmatch(r"[^/\\.][^/\\]*", zone) or zone.startswith("_"):
        raise Refused("not a zone")
    z = (ws / "Zones" / zone).resolve()
    if z.parent != (ws / "Zones").resolve() or not z.is_dir():
        raise Refused("no zone called %s" % zone)
    return z


def live_note(base: Path, rel) -> Path:
    """A Markdown note inside `base`, not in an archive, a template or git."""
    if not isinstance(rel, str) or not rel.endswith(".md"):
        raise Refused("not a note")
    p = (base / rel).resolve()
    if not p.is_file() or base.resolve() not in p.parents or SKIP & set(p.relative_to(base.resolve()).parts):
        raise Refused("that note is not a live note in the zone any more")
    return p


# Git's repository-local variables, for when garrick_lib cannot be loaded.
_REPO_VARS = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES",
              "GIT_COMMON_DIR", "GIT_PREFIX", "GIT_NAMESPACE", "GIT_IMPLICIT_WORK_TREE", "GIT_GRAFT_FILE",
              "GIT_NO_REPLACE_OBJECTS", "GIT_REPLACE_REF_BASE", "GIT_SHALLOW_FILE", "GIT_CONFIG", "GIT_CONFIG_COUNT", "GIT_CONFIG_PARAMETERS")


def own_repo_env(zone: Path) -> dict:
    """The environment git runs in: this process's own without the variables
    that point git at another repository or hand it other settings (hooks
    included), so the zone's own repository and hooks are what act. From
    garrick_lib where the workspace has the helper, else by a fixed list."""
    lib = None
    try:
        found = prefs()
        lib = found.lib(zone.parent.parent) if callable(getattr(found, "lib", None)) else None
    except Exception:
        lib = None
    if lib is not None and callable(getattr(lib, "own_repo_env", None)):
        try:
            return lib.own_repo_env()
        except Exception:
            pass
    env = {k: v for k, v in os.environ.items() if k not in _REPO_VARS and not re.match(r"GIT_CONFIG_(KEY|VALUE)_\d+$", k)}
    return env


WALL_HOOK_MARK = "Garrick wall check"       # garrick_lib's, which this file may not be able to load


def commit_refusal(zone: Path) -> Optional[str]:
    """Why a commit in the zone would not run Garrick's wall check, or None.
    Fail-closed: git, in the cleaned environment, must find the repository at
    <zone>/.git, and the hooks folder it will use (core.hooksPath from any
    layer of config included) must hold an executable pre-commit with the
    wall check's mark."""
    env = own_repo_env(zone)

    def ask(*a):
        try:
            return subprocess.run(["git", "-C", str(zone)] + list(a), env=env, stdin=subprocess.DEVNULL,
                                  capture_output=True, text=True, timeout=30)
        except (OSError, subprocess.SubprocessError):
            return None
    r = ask("rev-parse", "--absolute-git-dir")
    try:        # the same directory, not the same spelling: a case-insensitive disk opens `work` as `Work`
        same = r is not None and r.returncode == 0 and (zone / ".git").is_dir() \
            and os.path.samefile(r.stdout.strip(), str(zone / ".git"))
    except OSError:
        same = False
    if not same:
        return "%s has no git repository of its own here" % zone.name
    if zone.parent.name != "Zones":
        return None             # the workspace's own repository (a heard name in context.md) has no wall hook by design
    r = ask("rev-parse", "--git-path", "hooks")
    if r is None or r.returncode != 0 or not r.stdout.strip():
        return "git did not say which hooks %s would run" % zone.name
    hooks = Path(r.stdout.strip())
    hooks = hooks if hooks.is_absolute() else zone / hooks
    try:
        if WALL_HOOK_MARK in (hooks / "pre-commit").read_text(encoding="utf-8", errors="replace") \
                and os.access(hooks / "pre-commit", os.X_OK):
            return None
    except OSError:
        pass
    return "commits in %s would not run the wall check: git would take its hooks from %s" % (zone.name, hooks)


def with_trailers(zone: Path, args) -> tuple:
    """A commit in the repository the action in hand keeps its record for carries the operation's id and payload
    as a second message paragraph, so that git's history is the evidence of whether it was made (#716)."""
    rec = RECORD
    args = tuple(args)
    if rec is None or not args or args[0] != "commit" or "-m" not in args:
        return args
    try:
        if Path(str(zone)).resolve() != rec["repo"]:
            return args
    except OSError:
        return args
    at = args.index("-m") + 2
    return args[:at] + ("-m", rec["trailers"]) + args[at:]


def lock_said(said) -> bool:
    """Whether git said it could not take the zone's index.lock."""
    text = str(said or "")
    return "index.lock" in text and ("Unable to create" in text or "Another git process" in text)


def git(zone: Path, *args, timeout: float = None, tries: int = None):
    """One git command in the zone, tried again a few times if another program holds its index.lock (#722).
    Nothing is written before git takes the lock, so a second try cannot write twice."""
    tries_max = LOCK_TRIES if tries is None else tries
    for tries in range(tries_max + 1):
        code, said = git_once(zone, *args, timeout=timeout)
        if code is None or code == 0 or tries == tries_max or not lock_said(said):
            return code, said
        time.sleep(LOCK_PAUSE)
    return code, said


def lock_why(zone: Path) -> str:
    """The words for a lock that outlasted the wait: the headline, and, when the lock file is old, that it may be
    stale and which file it is, named from the zone (`.git/index.lock`), never by the machine's own path. A caller
    that is not at this Mac (CALLER "remote") gets the headline alone: it cannot remove the file and is not told to."""
    why = LOCK_REFUSAL
    if CALLER == "remote":
        return why
    code, out = git_once(zone, "rev-parse", "--git-path", "index.lock", timeout=10)
    path = Path(out.strip()) if code == 0 and out.strip() else Path(".git") / "index.lock"
    path = path if path.is_absolute() else Path(zone) / path
    try:
        age = time.time() - path.stat().st_mtime
    except OSError:
        return why
    if age >= LOCK_STALE:
        try:
            name = path.resolve().relative_to(Path(zone).resolve()).as_posix()
        except (OSError, ValueError):
            name = ".git/index.lock"
        why += " The lock file %s is %s old and may be stale: if no other program is using this zone, remove it." % (
            name, how_long(age))
    return why


def reason(zone: Path, code, said: str) -> str:
    """Why a git add or commit did not go through, in a sentence: the lock's own words when git could not take the
    lock, else git's last line, else `said` as it stands (the code is None when the time ran out)."""
    if code is not None and lock_said(said):
        return lock_why(zone)
    if code is None:
        return said
    if NOT_KNOWN in str(said):
        return OTHER_SPELLING
    if THROUGH_LINK in str(said):
        return LINKED_FOLDER
    return (str(said).strip().splitlines() or ["git refused"])[-1]


LITERAL = ":(literal)"
NOT_KNOWN = "did not match any file(s) known to git"
OTHER_SPELLING = ("the zone's history has that folder under a name with other capitals. "
                  "Commit the folder's new name at the Mac, then try again")
THROUGH_LINK = "is beyond a symbolic link"
LINKED_FOLDER = "that project or thread is a link to another folder, and the zone's history takes nothing through a link. Name the folder itself"


def unstage_after_lock(zone: Path, *rels) -> None:
    """Take `rels` out of the index again after a commit that did not happen. It waits for a lock three times as
    long as a commit does, so a file is not left staged because the lock that stopped the commit was still held.
    On a disk that ignores capitals, git stages a file under the name it knows the folder by, which can differ from the
    folder's own in its capitals: there the capitals do not count here either, or the file would stay staged (#1029)."""
    if git(zone, "config", "--type=bool", "core.ignorecase", timeout=10) == (0, "true\n"):
        rels = [":(literal,icase)" + r[len(LITERAL):] if r.startswith(LITERAL) else r if r.startswith(":") else ":(literal,icase)" + r for r in rels]
    git(zone, "reset", "-q", "--", *rels, timeout=10, tries=LOCK_TRIES * 3)


def git_once(zone: Path, *args, timeout: float = None):
    """One git command in the zone: (exit code, what it said). It runs in a
    process group of its own, so a hook that hangs, or a signing key waiting
    for its passphrase, is stopped with it when the time is up: politely
    first, so git takes away its own index.lock. Past the time, the code is None."""
    timeout = GIT_TIMEOUT if timeout is None else timeout
    args = with_trailers(zone, args)
    try:
        p = subprocess.Popen(["git", "-C", str(zone)] + list(args), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, text=True, start_new_session=True, env=own_repo_env(zone))
    except OSError as e:
        return 127, "git did not run: %s" % (e.strerror or e)
    try:
        out, err = p.communicate(timeout=max(1.0, timeout))
    except subprocess.TimeoutExpired:
        for sig, grace in ((signal.SIGTERM, 5), (signal.SIGKILL, None)):
            try:
                os.killpg(p.pid, sig)
            except OSError:
                pass
            try:
                p.communicate(timeout=grace)
                break
            except subprocess.TimeoutExpired:
                continue
        return None, "git took longer than %d s and was stopped" % round(timeout)
    return p.returncode, (err or out or "")


def how_long(seconds: float) -> str:
    return "%d minutes" % round(seconds / 60) if seconds >= 120 else "%d s" % round(seconds)


def committing(zone: Path, rel, message: str) -> tuple:
    """Add and commit `rel`, one path from the zone or a list of them, and
    nothing else, within COMMIT_TIMEOUT: (exit code, why not). The code is
    None when the commit was stopped while its hooks ran: the wall check had
    found nothing wrong yet. A path that is gone is committed as gone."""
    rels = [rel] if isinstance(rel, str) else list(rel)
    deadline = time.time() + COMMIT_TIMEOUT
    problem = commit_refusal(zone)
    if problem:
        return 1, "%s, so nothing was committed" % problem
    code, said = git(zone, "add", "-A", "--", *rels)
    if code == 0:
        note_event("phase", "checking")         # the wall check runs inside git commit
        code, said = git(zone, "commit", "-q", "-m", message, "--", *rels, timeout=deadline - time.time())
        if code is None:
            return None, "the wall check was still running after %s and was stopped" % how_long(COMMIT_TIMEOUT)
    if code != 0:
        return code or 1, reason(zone, code, said)
    return 0, ""


def commit(zone: Path, note: Path, before: bytes, message: str, *, wall: Optional[str]) -> None:
    """Commit the one file, or put it back as it was and say why. Put back
    only if it still holds what this request wrote: an edit made meanwhile,
    in Obsidian say, is left alone. `wall` is the sentence a refusal by the
    zone's wall check ends on, in place of what the check printed: always
    wall_refusal(ws), which is None only without operations.py."""
    rel = str(note.relative_to(zone))
    mine = note.read_bytes()
    code, why = committing(zone, rel, message)
    if code != 0:
        try:
            ours = note.read_bytes() == mine
        except OSError:
            ours = False
        if ours:
            note.write_bytes(before)
        unstage_after_lock(zone, rel)
        if code is None and ours:
            raise Refused("not committed: %s, so the note was put back as it was. Make the change again and commit "
                          "it by hand: that commit waits for the check and goes through" % why)
        if code is None:
            raise Refused("not committed: %s. The note was edited meanwhile, so it was left as it is, uncommitted; "
                          "commit it by hand: that commit waits for the check and goes through" % why)
        if wall and WALL_LINE.match(why):                # first: the check's own line can name what the wall keeps back
            raise Refused(wall)
        if not ours:
            raise Refused("not committed: %s. The note was edited meanwhile, so it was left as it is" % why)
        raise Refused("not committed, so nothing changed: %s" % why)


def said_text(text: str, limit: int = SAID_TEXT) -> str:
    """A line's text as a reply says it: Markdown links down to their words,
    a trailing `· ` left by a link that was the source, and no longer than
    SAID_TEXT characters."""
    text = WIKILINK.sub(lambda m: m.group(2) or m.group(1).split("#", 1)[0].rsplit("/", 1)[-1], text or "")
    text = re.sub(r"\s*·\s*" + MDLINK.pattern + r"\s*$", "", text)       # the source link at the end: dropped whole
    text = MDLINK.sub(lambda m: m.group(1), text)
    text = re.sub(r"\s+", " ", text).strip().rstrip("·").strip()
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "…"


def task_keys(req: dict) -> list:
    """The lines a Todo request names: its one `key`, or a tick's or an
    untick's `keys`, each once, in the order given."""
    if "keys" in req:
        keys = req.get("keys")
        if req["verb"] not in ("todo-done", "todo-undo") or "key" in req or not isinstance(keys, list) \
                or not 1 <= len(keys) <= KEYS_MAX:
            raise Refused("not a list of task keys")
    else:
        keys = [req.get("key")]
    if not all(isinstance(k, str) and re.fullmatch(r"[0-9a-f]{16}", k) for k in keys):
        raise Refused("not a task key")
    return list(dict.fromkeys(keys))


def todo(ws: Path, req: dict) -> str:
    """A Todo verb with a key, or a batch of ticks or unticks with `keys`: one
    lock, one edit, one commit. A batch is refused as a whole, since it is one
    commit: a line that has moved refuses it before anything is written."""
    tl = todo_lines()
    zone = zone_dir(ws, req.get("zone"))
    note = live_note(zone, req.get("file"))
    keys = task_keys(req)
    rel = note.relative_to(zone).as_posix()
    when = None
    if req["verb"] == "todo-date":
        raw = req.get("date")
        try:
            when = None if raw == "-" else dt.date.fromisoformat(raw or "")
        except (TypeError, ValueError):
            raise Refused("not a date: %r" % raw)
    with zone_lock(zone):
        before = note.read_bytes()
        found = [live_key(tl, zone, rel, key, req["verb"]) for key in keys]
        already = []
        if req["verb"] in ("todo-done", "todo-undo"):
            other = "todo-undo" if req["verb"] == "todo-done" else "todo-done"
            for i, key in enumerate(keys):      # a line already in the state the verb asks for is done, not stale
                if not found[i] and live_key(tl, zone, rel, key, other):
                    already.append(key)
                    found[i] = "-"
        why = stale_why(ws, req["verb"], req, all(found))
        if why:
            raise Refused(why)
        found = [f for f in found if f != "-"]
        if not found:                           # nothing to write, nothing to commit
            return "%s: %d line%s" % ("Already done" if req["verb"] == "todo-done" else "Already open",
                                      len(already), "" if len(already) == 1 else "s")
        said, messages = [], []
        try:
            for key in found:
                one, message = todo_edit(tl, zone, rel, key, req["verb"], when)
                said.append(one)
                messages.append(message)
        except tl.NotFound:             # a line went between the precheck and the edit
            note.write_bytes(before)
            raise Refused(stale_why(ws, req["verb"], req, None) or "that line has changed since the page was built")
        kept = settle_reopened(ws, zone, note, found) if req["verb"] == "todo-undo" and rel == "Todo.md" else None
        if len(messages) == 1:
            message = messages[0]
        else:
            message = "%s: %s, %d action%s" % (zone.name, "done" if req["verb"] == "todo-done" else "reopened", len(messages), "" if len(messages) == 1 else "s")
        try:
            commit(zone, note, before, message[:200], wall=wall_refusal(ws))
        except Refused:
            put_ledger(zone, kept)
            raise
    if already:
        return "Saved %d, %d already %s" % (len(said), len(already), "done" if req["verb"] == "todo-done" else "open")
    return said[0] if len(said) == 1 else "Saved %d" % len(said)


# ---- the next step of a thread (#1082): the tag `#next` on one line of the zone's Todo.md, and the Next action row that says it

_STEPS = {}
NEXT_WHY = {
    "waiting": "a line you are waiting on is never the next step",
    "bare": "that line opens with no thread's link, so it cannot be a next step",
    "two": "Garrick cannot tell which thread that line is for: its name fits two notes. Write the link in full in Todo.md",
    "none": "that line's link leads to no thread or project here",
    "place": "only a line of the zone's Todo.md can be marked as next",
    "done": "%s is finished, so it has no next step",
    "block": "%s has no Resume here block to write the next step in",
}


def steps_lib(zone: Path):
    """next_step.py, the one place that says what the mark and the Next action row are: found as work_reader() finds work.py."""
    for tools in (zone.parent.parent / "System" / "tools", HERE.parent / "tools", HERE.parent.parent / "template" / "System" / "tools"):
        src = tools / "next_step.py"
        if src.is_file():
            if src not in _STEPS:
                spec = importlib.util.spec_from_file_location("garrick_steps_page", str(src))
                _STEPS[src] = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(_STEPS[src])
            return _STEPS[src]
    raise Refused("System/tools/next_step.py is missing; update Garrick")


def ledger_bytes(zone: Path, steps) -> tuple:
    """The zone's ledger of first-seen days and keys, as it is: (its path, its bytes or None). It is no part of a commit, so a request
    that is refused puts it back itself, with put_ledger()."""
    path = zone / steps.LEDGER
    return path, path.read_bytes() if path.is_file() else None


def put_ledger(zone: Path, held) -> None:
    if held is None:
        return
    path, data = held
    try:
        if data is None:
            path.unlink(missing_ok=True)
        elif not path.is_file() or path.read_bytes() != data:
            path.write_bytes(data)
    except OSError:
        pass


def is_finished(note: Path) -> bool:
    return str(front(note).get("status") or "").strip().strip("\"'").lower() == "done"


def put_all(steps, files: list) -> None:
    """next_step.put_all(), said as a refusal: the files are written together, or none is."""
    try:
        steps.put_all(files)
    except steps.Edited:
        raise Refused("a note was edited meanwhile, so nothing changed; try again")
    except OSError as e:
        raise Refused("a file could not be written, so nothing changed: %s" % (e.strerror or e))


def said_next(ws: Path, zone: Path, note: Path, said: str, text: str) -> tuple:
    """The next step of a piece of work became `said`, which the row of `text` says already (#1082): (the note, what the list and the ledger
    become as rows for put_all()). A line that says exactly that is marked, and any other loses the mark: next_step.settle_said()."""
    todo_md = zone / "Todo.md"
    if not todo_md.is_file():
        return text, []
    steps, before = steps_lib(zone), todo_md.read_bytes()
    lines = before.decode("utf-8").split("\n")
    text, changed = steps.settle_said(lines, work_reader(zone).Owners(ws, zone), note, said, text)
    return text, ([(todo_md, before, "\n".join(lines).encode("utf-8"))] + steps.ledger_file(zone, changed)) if changed else []


def settle_reopened(ws: Path, zone: Path, note: Path, keys: list):
    """A ticked line that is open again, and was its thread's next step: it stays that only where no other line took the mark meanwhile
    and the thread is not finished. Returns the ledger as it was, where this changed it, for a commit that is refused."""
    steps, was = steps_lib(zone), note.read_bytes()
    lines = was.decode("utf-8").split("\n")
    if not any(steps.tagged(l) for l in lines):
        return None
    owners, changed = work_reader(zone).Owners(ws, zone), []
    for i, line in enumerate(lines):
        if steps.is_open(line) and steps.tagged(line) and steps.key(line) in keys:
            mine = owners.of_line(line)
            if mine is None or is_finished(mine) or len(steps.marked_lines(lines, owners, mine)) > 1:
                lines[i] = steps.tag_off(line)
                changed.append((line, lines[i]))
    if not changed:
        return None
    held = ledger_bytes(zone, steps)
    put_all(steps, [(note, was, "\n".join(lines).encode("utf-8"))] + steps.ledger_file(zone, changed))
    return held


def todo_next(ws: Path, req: dict) -> str:
    """todo-next and todo-not-next: one open line of the zone's Todo.md, by key, under the zone's lock and in one commit. Marking takes
    the mark off the thread's other lines and writes the line in the Next action row of its note; taking it off changes the list alone."""
    tl = todo_lines()
    zone = zone_dir(ws, req.get("zone"))
    todo_md = live_note(zone, req.get("file"))
    if todo_md != zone / "Todo.md":
        raise Refused(NEXT_WHY["place"])
    keys, on = task_keys(req), req["verb"] == "todo-next"
    steps, reader = steps_lib(zone), work_reader(zone)
    with zone_lock(zone):
        before = todo_md.read_bytes()
        found = live_key(tl, zone, "Todo.md", keys[0], req["verb"])
        why = stale_why(ws, req["verb"], req, found)
        if why or not found:
            raise Refused(why or "that line has changed since the page was built; it rebuilds now, try again")
        lines = before.decode("utf-8").split("\n")
        i = next(n for n, l in enumerate(lines) if steps.is_open(l) and steps.key(l) == found)
        owners = reader.Owners(ws, zone)
        how, note = owners.look_line(lines[i])
        if note is not None and zone not in note.parents:             # a project kept in System/ is in another repository
            how, note = reader.NONE, None
        said, name = steps.words(lines[i]), owners.name(note) if note else ""
        keep_reply(new_key=found)
        if not on:
            if not steps.tagged(lines[i]):
                return "Already not next: " + said_text(said)
            changed = [(lines[i], steps.tag_off(lines[i]))]
            lines[i] = changed[0][1]
            files = [(todo_md, before)]
        else:
            if steps.waiting(lines, i):
                raise Refused(NEXT_WHY["waiting"])
            if note is None:
                raise Refused(NEXT_WHY["bare" if not how else "two" if how == reader.TWO else "none"])
            if is_finished(note):
                raise Refused(NEXT_WHY["done"] % name)
            n_before = note.read_bytes()
            text = n_before.decode("utf-8")
            row = steps.row_of(text)
            if row is None:
                raise Refused(NEXT_WHY["block"] % name)
            now = steps.with_row(text, steps.row_for(said, steps.start_after(row, said) or "" if steps.is_todo_row(row) else ""))
            changed = steps.choose(lines, owners, note, i)
            files = ([(todo_md, before)] if changed else []) + ([(note, n_before)] if now != text else [])
            if not files:
                return "Already next: " + said_text(said)
        held = ledger_bytes(zone, steps)
        new = {todo_md: "\n".join(lines).encode("utf-8"), **({note: now.encode("utf-8")} if on else {})}
        put_all(steps, [(path, had, new[path]) for path, had in files] + steps.ledger_file(zone, changed))
        try:
            commit_all(zone, files, ("%s: %s, %s" % (name or zone.name, "next" if on else "not next any more", said))[:200], wall=wall_refusal(ws))
        except Refused:
            put_ledger(zone, held)
            raise
        keep_reply(new_key=steps.key(lines[i]))
    return "Next for %s: %s" % (name, said_text(said)) if on else "Not next any more: " + said_text(said)


TODO_REASON_MAX = 400
_TODO_SKILL = {}


def todo_skill(ws: Path):
    """The todo skill's script: the one place a line is written to the expired archive."""
    path = ws / "System" / "skills" / "todo" / "todo.py"
    if path not in _TODO_SKILL:
        if not path.is_file():
            raise Refused("the todo skill is not installed here, so a line cannot be moved to the archive")
        spec = importlib.util.spec_from_file_location("garrick_page_todo", str(path))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _TODO_SKILL[path] = mod
    return _TODO_SKILL[path]


def todo_change(ws: Path, req: dict, today: dt.date) -> str:
    """todo-edit and todo-retire: one open line of one zone, by key, under the zone's lock, in one commit with the
    wall check, as todo-done is. Edit gives the line new words and keeps what else it carries. Retire moves the line,
    still open, to archive/Todo-expired-<year>.md with `superseded by <source>` at the end, and never deletes it."""
    tl = todo_lines()
    zone = zone_dir(ws, req.get("zone"))
    note = live_note(zone, req.get("file"))
    keys = task_keys(req)
    rel = note.relative_to(zone).as_posix()
    retire = req["verb"] == "todo-retire"
    text = req.get("reason" if retire else "text")
    if not isinstance(text, str) or not text.strip() or len(text) > (TODO_REASON_MAX if retire else 1000) or "\n" in text:
        raise Refused("not a source for the line to be retired under" if retire else "not a line to write")
    if retire and rel != "Todo.md":
        raise Refused("only a line of the zone's Todo.md is retired")
    with zone_lock(zone):
        before = note.read_bytes()
        found = live_key(tl, zone, rel, keys[0], req["verb"])
        why = stale_why(ws, req["verb"], req, found)
        if why:
            raise Refused(why)
        if not found:
            raise Refused("that line has changed since the page was built; it rebuilds now, try again")
        if (os.environ.get("GARRICK_HEADLESS") == "1" or os.environ.get("GARRICK_BACKGROUND") == "1") \
                and not in_inbox(tl, note, found):
            raise Refused("a run with nobody there changes only a line in the Inbox, so nothing was written")
        if not retire:
            try:
                old, new, new_key = tl.reword(str(zone), rel, found, text)
            except ValueError as e:
                raise Refused(str(e))
            except tl.NotFound:
                note.write_bytes(before)
                raise Refused("that line has changed since the page was built")
            commit(zone, note, before, ("%s: reworded, %s" % (zone.name, new))[:200], wall=wall_refusal(ws))
            keep_reply(new_key=new_key)
            return "Reworded: " + said_text(new)
        skill = todo_skill(ws)
        reason = " ".join(text.split())
        if not reason.lower().startswith("superseded by"):
            reason = "superseded by " + reason
        name = "Todo-expired-%d.md" % today.year
        archive = zone / "archive" / name
        archived = archive.read_bytes() if archive.is_file() else None
        try:
            moved, said = tl.take(str(zone), rel, found)
        except tl.NotFound:
            note.write_bytes(before)
            raise Refused("that line has changed since the page was built")
        try:
            moved[0] = steps_lib(zone).tag_off(moved[0].rstrip()) + " · " + reason        # a line put away is nobody's next step
            skill.keep_out(zone, name, "%s: actions nobody triaged, %d" % (zone.name, today.year),
                           ["<!-- %s retired -->" % today.isoformat()] + moved)
        except Exception:                           # whatever failed: the list as it was, and no archive entry
            note.write_bytes(before)
            if archived is None:
                archive.unlink(missing_ok=True)
            else:
                archive.write_bytes(archived)
            raise Refused("the archive could not be written, so nothing changed")
        commit_all(zone, [(note, before), (archive, archived)],
                   ("%s: retired, %s" % (zone.name, said))[:200], wall=wall_refusal(ws))
    return "Retired: " + said_text(said)


def in_inbox(tl, note: Path, k: str) -> bool:
    """Whether the open line with key `k` sits under `## Inbox` of the note."""
    try:
        lines = tl._load(str(note))
        start, end = tl._section_bounds(lines, "Inbox")
        return start is not None and start < tl._find(lines, k) < end
    except (tl.NotFound, OSError):
        return False


def wall_refusal(ws: Path) -> Optional[str]:
    """The rule's sentence for a wall that held something back, as
    operations.py quotes it; None without that module, or with one older
    than #107, and the refusal is then worded as it was before."""
    said = getattr(ops_lib(ws), "WALL_REFUSAL", None)
    return said if isinstance(said, str) and said else None


def live_key(tl, zone: Path, rel: str, key: str, verb: str) -> Optional[str]:
    """operations.py's `line` precheck, answered by the file itself: the key
    of the line this request still points at, or None when no live line has
    it. Where a date has changed a line since the page was built, the rekey
    map says which key that one became and the request follows it. The hash
    is todo_lines', here as everywhere: nothing computes a second one."""
    reopen = verb == "todo-undo"
    if tl.live_key(str(zone), rel, key, reopen) is not None:
        return key
    ways = [rekeys(zone.name, rel)] + ([tl.moved(str(zone))] if rel == "Todo.md" else [])      # a second click before the page rebuilt; a mark
    been, left = {key}, [key]
    while left:
        for newer in [w.get(left[0]) for w in ways]:
            if newer and newer not in been:
                if tl.live_key(str(zone), rel, newer, reopen) is not None:
                    return newer
                been.add(newer)
                left.append(newer)
        left.pop(0)
    return None


def todo_edit(tl, zone: Path, rel: str, key: str, verb: str, when):
    """One edit to the line with this key: what to say, and the commit message.
    What it says is the line's text as said_text() cuts it; the commit keeps it whole."""
    if verb == "todo-done":
        text = tl.done(str(zone), rel, key)
        return "Done: " + said_text(text), "%s: done, %s" % (zone.name, text)
    if verb == "todo-undo":
        text = tl.undo(str(zone), rel, key)
        return "Reopened: " + said_text(text), "%s: reopened, %s" % (zone.name, text)
    try:                                                    # the thread the line is for, so the receipt names it (#832)
        lines = tl._load(str(zone / rel))
        thread = tl.parse(lines[tl._find(lines, key)].rstrip())["thread"] or ""
    except Exception:
        thread = ""
    text, moved, new = tl.set_date(str(zone), rel, key, when)
    rekeys(zone.name, rel, (key, new))
    keep_reply(new_key=new)
    what = "%s %d %s" % (when.strftime("%a"), when.day, when.strftime("%b")) if when else "no date"
    return "%s%s: %s%s" % (said_text(text), ", for " + thread if thread else "", what, ", moved to " + moved if moved else ""), "%s: %s, %s" % (zone.name, what, text)


def todo_add(ws: Path, req: dict) -> str:
    """A new line in the zone's Todo.md. The target is checked against the
    folders: a project with its hub, or a thread with its note. The link names
    the thread, or the note's path when another note in the zone has its name."""
    tl = todo_lines()
    zone = zone_dir(ws, req.get("zone"))
    note = zone / "Todo.md"
    if not note.is_file():
        raise Refused("%s has no Todo.md" % zone.name)
    text, target, raw = req.get("text"), req.get("target") or "-", req.get("date") or "-"
    if not isinstance(text, str) or len(text) > 1000 or not isinstance(target, str) or not isinstance(raw, str):
        raise Refused("not a line to add")
    label = None
    if target != "-":
        parts = target.split("/")
        if len(parts) not in (1, 2) or any(not p or p.startswith((".", "_")) or p in ("..", "Threads") for p in parts):
            raise Refused("not a project or thread: %r" % target)
        found = zone / parts[0] / (parts[0] + ".md") if len(parts) == 1 else zone / parts[0] / "Threads" / parts[1] / (parts[1] + ".md")
        if not found.is_file():
            raise Refused("no %s called %r in %s" % ("project" if len(parts) == 1 else "thread", target, zone.name))
        name = parts[-1]
        same = sum(1 for n in tl.notes(str(zone)) if Path(n).stem.lower() == name.lower())
        alone = same <= 1 and work_reader(zone).Owners(ws, zone).find(name) == found          # a project in System/ may have the name too
        label = name if alone else "%s|%s" % (found.relative_to(zone).with_suffix("").as_posix(), name)
    try:
        when = None if raw == "-" else dt.date.fromisoformat(raw)
    except ValueError:
        raise Refused("not a date: %r" % raw)
    with zone_lock(zone):
        before = note.read_bytes()
        try:
            line, section, _ = tl.add(str(zone), text, label, when)
        except ValueError as e:
            raise Refused(str(e))
        except tl.NotFound:
            raise Refused("%s's Todo.md has no Inbox section" % zone.name)
        said = tl.parse(line)["text"]
        commit(zone, note, before, ("%s: added to %s, %s" % (zone.name, section, said))[:200], wall=wall_refusal(ws))
    due = ", due %s" % when.strftime("%A %-d %B") if when else ""
    for_thread = ", for %s" % parts[-1] if target != "-" else ""
    return "Added to %s%s%s: %s" % (section, due, for_thread, said_text(said))


_INTAKE = {}


def intake_lib(ws: Path):
    """The intake skill's script, the one place a note is written (#569): the workspace's own copy."""
    path = ws / "System" / "skills" / "intake" / "intake.py"
    if path not in _INTAKE:
        if not path.is_file():
            raise Refused("the intake skill is not installed here, so a note cannot be filed")
        spec = importlib.util.spec_from_file_location("garrick_page_intake", str(path))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _INTAKE[path] = mod
    return _INTAKE[path]


def remote_origin():
    """(the `via` of a note, the line it carries in its body) for a note a remote connection saves (#734): from what the service's
    worker puts in the environment, cleaned again here, and only for a request that came as remote. A note made at the Mac has `ask`."""
    if VIA != "remote":
        return "ask", ""
    name = " ".join(re.sub(r"[^\w .'’-]", "", " ".join(os.environ.get("GARRICK_REMOTE_CONNECTION", "").split())).split())[:30] or "An assistant"
    mark = " ".join(re.sub(r"[^\w .,'’:()-]", "", " ".join(os.environ.get("GARRICK_REMOTE_MARK", "").split())).split())[:300]
    return "remote: " + name, mark


def note_add(ws: Path, req: dict) -> str:
    """A note to yourself, filed under the thread or project it is about (#569): a dated file in its Notes/ folder,
    the actions it holds in that zone's Todo.md, and one commit in the zone's repository. The place is the request's
    `zone`, `project` and `thread` (the ask box has checked them against the live list), or its `destination`, the
    words the owner would say, settled as the spoken commands settle them. A destination that does not settle to
    one folder is refused with the question to ask, and nothing is written. The thread's note is never touched."""
    it = intake_lib(ws)
    text, title = req.get("text"), req.get("title") or ""
    if not isinstance(text, str) or not text.strip() or len(text) > it.BODY_LIMIT or not isinstance(title, str) or len(title) > 200:
        raise Refused("not a note to file")
    try:
        if req.get("destination"):
            if not isinstance(req["destination"], str) or len(req["destination"]) > 300 or req.get("zone") or req.get("project"):
                raise Refused("name the place once: a destination, or a zone and a project")
            place = it.resolve_destination(ws, req["destination"], text)
        else:
            if not isinstance(req.get("zone"), str) or not isinstance(req.get("project"), str) \
                    or not (req.get("thread") is None or isinstance(req.get("thread"), str)):
                raise Refused("a note needs a destination, or a zone and a project")
            place = it.place_for(ws, req["zone"], req["project"], req.get("thread"))
    except it.Refusal as e:
        raise Refused(str(e))
    zone = zone_dir(ws, place["zone"])
    with zone_lock(zone):
        try:
            via, mark = remote_origin()
            done = it.add_note(ws, place, text, title, via=via, mark=mark)
        except (it.Refusal, FileExistsError, OSError) as e:
            raise Refused(str(e) if isinstance(e, it.Refusal) else "the note could not be written")
        except Exception as e:
            if type(e).__name__ != "OffCourse":          # garrick_lib's, whose text is a full path
                raise
            raise Refused("the note could not be written: a folder or a file for %s is a link that leads elsewhere" % place["said"]
                          if Path(getattr(e, "link", "")).name != "Notes" else
                          "the note could not be written: the Notes folder of %s is a link that leads elsewhere" % place["said"])
        made = [(done["note"], None)]
        if done["todo_file"] is not None:
            made.append((done["todo_file"], done["before"]))
        try:
            commit_all(zone, made, ("%s: note in %s" % (zone.name, place["said"]))[:200], wall=wall_refusal(ws))
        except Refused:
            if done.get("new_folder"):
                it.drop_empty(done["note"].parent)
            raise
    return "Noted in %s.%s" % (place["said"], filed_actions(it, zone, place, done["todo"]))


def filed_actions(it, zone: Path, place: dict, added: list) -> str:
    """The actions this note filed, in their Todo words, so the next request can name the line (#832). Only the ones this note added."""
    if not added:
        return ""
    label = it._label_for(zone, place["project"], place["thread"])
    words = [said_text(a, FILED_TEXT) for a in added[:5]]       # the line's own words, with no thread in front: `line` matches them
    more = len(added) - len(words)
    return " Filed in the Inbox, for %s: %s%s." % (said_text("[[%s]]" % label), "; ".join(words), " and %d more" % more if more > 0 else "")


# ---- a note's draft copy (#994) ----------------------------------------------------------------------------------------
# A remote connection makes one and changes it (note-copy, note-edit); the owner settles it on the Context tab (copy-look, copy-replace,
# copy-discard, copy-undo). What may be copied, edited or written over is note_copies.note()'s one answer, asked again here under the zone's lock.

_COPIES = None
COPY_MOVED = "The note or the draft is not the text you were shown. Nothing was changed. Look at the differences again."
COPY_CHANGED = "The original changed after this draft was made. Look at both before you replace it."
COPY_OPEN = "That note has an open draft already: %s."
NOT_SAVED_YET = "That note has changes that are not saved to its history yet. They may be open at the desk. Nothing was changed."
EDIT_STALE = "The note is not the text this connection last read. Nothing was changed. Read it again, then send the change."
EDIT_NOT_OWN = "That is not the note this connection made, so it cannot edit it. Nothing was changed."
UNDO_COPY = "That can no longer be undone here: the notes changed since. The history of the zone still holds both."


def note_copies():
    """note_copies.py beside this file, loaded once."""
    global _COPIES
    if _COPIES is None:
        spec = importlib.util.spec_from_file_location("garrick_note_copies", str(HERE / "note_copies.py"))
        mod = importlib.util.module_from_spec(spec)
        sys.modules["garrick_note_copies"] = mod
        spec.loader.exec_module(mod)
        _COPIES = mod
    return _COPIES


def zone_bytes(zone: Path, *args) -> Optional[bytes]:
    """What one git command of the zone prints, as it prints it, or None when it fails."""
    return note_copies().git(zone, *args, env=own_repo_env(zone))


def copies_note(nc, zone: Path, rel, most=None):
    """note_copies.note(), tracked and with nothing unsaved. Raises Refused."""
    try:
        n = nc.note(zone, rel, most)
    except nc.No as e:
        raise Refused(str(e))
    if not nc.saved(zone, rel, own_repo_env(zone)):
        raise Refused(NOT_SAVED_YET)
    return n


def write_texts(ws: Path, zone: Path, changes: list, message: str, *, wall: Optional[str]) -> str:
    """Write, make and delete notes as one commit through the zone's hook: (path from the zone, the bytes before or None, the bytes after or
    None) each. When the commit is refused each file goes back that still holds what this wrote. Returns the commit."""
    with tools_path(ws):
        from garrick_lib import OffCourse, write_new, write_over
    done = []

    def back():
        """Each file on its own: one edited meanwhile stays as it is, and a draft this deleted comes back all the same."""
        all_ours = True
        for rel, before, after in reversed(done):
            path = zone / rel
            try:
                now = path.read_bytes()
            except OSError:
                now = None
            if now != after:
                all_ours = False
            elif before is None:
                (zone / rel).unlink()
            elif after is None:
                write_new(ws, zone, zone / rel, before)
            else:
                write_over(ws, zone, zone / rel, before)
        return all_ours
    try:
        for rel, before, after in changes:
            if before is not None and (zone / rel).read_bytes() != before:          # an editor at the desk saved it since it was read
                raise OSError("the note changed")
            if after is None:
                (zone / rel).unlink()
            elif before is None:
                write_new(ws, zone, zone / rel, after)
            else:
                write_over(ws, zone, zone / rel, after)
            done.append((rel, before, after))
    except (OffCourse, OSError):
        back()
        raise Refused("the note could not be written, so nothing was changed")
    rels = [c[0] for c in changes]
    code, why = committing(zone, rels, message[:200])
    if code == 0:
        return (zone_bytes(zone, "rev-parse", "HEAD") or b"").decode("ascii", "replace").strip()
    ours = back()
    unstage_after_lock(zone, *rels)
    if wall and WALL_LINE.match(why):                # first: the check's own line can name what the wall keeps back
        raise Refused(wall)
    if not ours:
        raise Refused("not committed: %s. A note was edited meanwhile, so it was left as it is" % why)
    raise Refused("not committed, so nothing changed: %s" % why)


def text_field(req: dict, key: str, most: int, required: bool = True) -> Optional[str]:
    value = req.get(key)
    if value is None and not required:
        return None
    if not isinstance(value, str) or not value or len(value) > most:
        raise Refused("not a request")
    return value


def note_copy(ws: Path, req: dict) -> dict:
    """A draft copy of a note, beside it, for the connection that asked: `<name>-v2.md`, or the next free number. One open copy a note."""
    nc, zone = note_copies(), zone_dir(ws, req.get("zone"))
    rel = text_field(req, "file", 1000)
    with zone_lock(zone):
        of = copies_note(nc, zone, rel, nc.MOST)
        if nc.revises(of.front):
            raise Refused("That note is a draft copy already. note-edit changes it, for the connection that made it.")
        there = nc.copy_of(of.path)
        if there:
            raise Refused(COPY_OPEN % there[:-3])
        via, mark = remote_origin()
        name = nc.free_name(of.path)
        new = rel.rsplit("/", 1)[0] + "/" + name
        stamp = dt.datetime.now().astimezone().isoformat(timespec="seconds")
        try:
            text = nc.draft(of, via, stamp, mark).encode("utf-8")
        except nc.No as e:
            raise Refused(str(e))
        commit_id = write_texts(ws, zone, [(new, None, text)], "%s: draft copy, %s" % (zone.name, name[:-3]), wall=wall_refusal(ws))
    return {"say": "Made a draft copy: %s. The original is as it was. The owner settles the draft at the Mac." % name[:-3], "commit": commit_id, "logged": "a draft copy"}


def note_edit(ws: Path, req: dict) -> dict:
    """Change the words of a note the connection made. `made` is the commit the remote extra's record holds for this note and connection, and
    `seen` the text it last read: both are held against the zone as it is now, under its lock."""
    nc, zone = note_copies(), zone_dir(ws, req.get("zone"))
    rel, text = text_field(req, "file", 1000), text_field(req, "text", nc.MOST)
    passage, seen, made = text_field(req, "passage", nc.MOST, False), text_field(req, "seen", 64), text_field(req, "made", 64)
    with zone_lock(zone):
        n = copies_note(nc, zone, rel)
        if not re.fullmatch(r"[0-9a-f]{40,64}", made) or nc.added_by(zone, rel, own_repo_env(zone)) != made or not nc.keys(n.front).get("via", "").startswith("remote:"):
            raise Refused(EDIT_NOT_OWN)
        if n.sha != seen:
            raise Refused(EDIT_STALE)
        try:
            new = nc.edited(n, text, passage, remote_origin()[1])
        except nc.No as e:
            raise Refused("%s Nothing was changed." % e)
        commit_id = write_texts(ws, zone, [(rel, n.data, new.encode("utf-8"))], "%s: note changed, %s" % (zone.name, n.path.stem), wall=wall_refusal(ws))
    return {"say": "Changed %s." % n.path.stem, "commit": commit_id, "logged": "a note was changed"}


def copy_links(zone: Path, name: str) -> int:
    """How many notes of the zone link to the draft by its name: those links open nothing once it is gone."""
    stem = name[:-3]
    said = zone_bytes(zone, "grep", "-l", "-z", "-F", "-e", "[[" + stem + "]]", "-e", "[[" + stem + "|", "-e", "[[" + stem + "#", "-e", "/" + stem + "]]",
                      "-e", "/" + stem + "|")
    return len([x for x in (said or b"").split(b"\0") if x])


def copy_look(ws: Path, req: dict) -> dict:
    """The two texts of an open copy, as the settle screen shows them, and what identifies each. It reads only."""
    nc, zone = note_copies(), zone_dir(ws, req.get("zone"))
    rel = text_field(req, "file", 1000)
    try:
        got = nc.look(zone, rel)
    except nc.No as e:
        raise Refused(str(e))
    copy, of = got["copy"], got["original"]
    if max(len(copy.body), len(of.body) if of else 0) > nc.MOST_SHOWN:
        raise Refused("these notes are too long to compare here; open both and settle them by hand")
    said = nc.differences(of.body if of else copy.body, copy.body)
    return {"say": "", "logged": "looked at a draft copy", "look": {
        "zone": zone.name, "file": rel, "name": copy.path.stem, "original": got["to"], "original_name": Path(got["to"]).stem,
        "seen": copy.sha, "original_seen": of.sha if of else "", "state": "gone" if of is None else "changed" if got["changed"] else "same",
        "why": got["why"], "by": nc.maker(copy), "links": copy_links(zone, copy.path.name),
        "rows": said["rows"], "more": said["more"], "out": said["out"], "in": said["in"], "spacing": said["spacing"]}}


def copy_settle(ws: Path, req: dict, today: dt.date) -> dict:
    """*Replace the original* or *Discard the copy*: one commit through the zone's hook. The request carries what the screen showed, so a text
    that changed between the look and the press is refused. An original that changed after the draft was made takes a second press, which says
    so (`confirm`)."""
    nc, zone = note_copies(), zone_dir(ws, req.get("zone"))
    rel, seen = text_field(req, "file", 1000), text_field(req, "seen", 64)
    replace = req["verb"] == "copy-replace"
    with zone_lock(zone):
        copy = copies_note(nc, zone, rel)
        try:
            got = nc.look(zone, rel)
        except nc.No as e:
            raise Refused(str(e))
        if copy.sha != seen or got["copy"].sha != seen:
            raise Refused(COPY_MOVED)
        name, of = copy.path.stem, got["original"]
        if replace:
            if of is None:
                raise Refused("The original is not where it was, so there is nothing to replace. %s" % got["why"])
            if of.sha != text_field(req, "original_seen", 64):
                raise Refused(COPY_MOVED)
            if got["changed"] and req.get("confirm") != "changed":
                raise Refused(COPY_CHANGED)
            copies_note(nc, zone, got["to"])
            text = nc.settled(of, copy, today.isoformat()).encode("utf-8")
            changes = [(got["to"], of.data, text), (rel, copy.data, None)]
            message, said = "%s: replaced %s with its draft copy" % (zone.name, of.path.stem), "Replaced %s with the draft." % of.path.stem
        else:
            changes = [(rel, copy.data, None)]
            message, said = "%s: discarded the draft copy %s" % (zone.name, name), "Discarded the draft of %s.%s" % (Path(got["to"]).stem, " The original is as it was." if of else "")
        commit_id = write_texts(ws, zone, changes, message, wall=wall_refusal(ws))
    return {"say": said, "commit": commit_id, "undo": {"verb": "copy-undo", "zone": zone.name, "commit": commit_id}}


def copy_undo(ws: Path, req: dict) -> dict:
    """Take one of those two back, as one commit: only a commit of that shape, and only while the notes are as it left them."""
    nc, zone = note_copies(), zone_dir(ws, req.get("zone"))
    commit_id = text_field(req, "commit", 64)
    if not re.fullmatch(r"[0-9a-f]{40,64}", commit_id):
        raise Refused("not a change to undo")
    with zone_lock(zone):
        said = zone_bytes(zone, "diff-tree", "--no-commit-id", "--no-renames", "--name-status", "-r", "-z", commit_id)
        cells = [x.decode("utf-8", "replace") for x in (said or b"").split(b"\0") if x]
        files = dict(zip((nc.spelled(zone, f) for f in cells[1::2]), cells[0::2]))
        gone, kept = [f for f, how in files.items() if how == "D"], [f for f, how in files.items() if how == "M"]
        if len(gone) != 1 or len(kept) > 1 or len(files) != len(gone) + len(kept) or zone_bytes(zone, "merge-base", "--is-ancestor", commit_id, "HEAD") is None:
            raise Refused("not a change to undo")
        copy = zone_bytes(zone, "cat-file", "blob", "%s^:%s" % (commit_id, gone[0]))
        try:
            nc.placed(gone[0])
            of = nc.revises(nc.split((copy or b"").decode("utf-8", "replace"))[0])
        except nc.No:
            of = ""
        folder = gone[0].rsplit("/", 1)[0]
        if not of or not nc.COPY_NAME.match(gone[0].rsplit("/", 1)[-1]) or kept not in ([], [folder + "/" + of]):
            raise Refused("not a change to undo")
        if os.path.lexists(str(zone / gone[0])) or nc.fold(gone[0].rsplit("/", 1)[-1]) in {nc.fold(x) for x in (os.listdir(str(zone / folder)) if (zone / folder).is_dir() else [])} \
                or not (zone / folder).is_dir() or any(o == of for _, o in nc.copies_in(zone / folder)):
            raise Refused(UNDO_COPY)
        changes = [(gone[0], None, copy)]
        for rel in kept:
            then, before = zone_bytes(zone, "cat-file", "blob", "%s:%s" % (commit_id, rel)), zone_bytes(zone, "cat-file", "blob", "%s^:%s" % (commit_id, rel))
            now = copies_note(nc, zone, rel)
            if then is None or before is None or now.data != then:
                raise Refused(UNDO_COPY)
            changes.append((rel, now.data, before))
        made = write_texts(ws, zone, changes, "%s: brought back the draft copy %s" % (zone.name, Path(gone[0]).stem), wall=wall_refusal(ws))
    return {"say": "Put back. The draft is open again.", "commit": made}


def park(ws: Path, req: dict, today: dt.date) -> str:
    """The threads skill's Park and Wake: the status, `updated:`, a dated entry, a commit.
    A note by its path, {"zone", "file"}: a thread note, or the hub of a
    project that is one thread. Or by name, {"zone", "project", "thread"?}:
    a thread, or a whole project, whose hub then says parked and every
    thread in it counts as parked with it. Waking the project leaves a thread
    parked on its own as it was.

    The edit is System/tools/scaffold.py's, run as a new project's is, so the
    page, the voice command and the script set a status the same way; the
    commit stays here, because this is the path that puts the note back when
    the zone's wall check refuses it."""
    zone = zone_dir(ws, req.get("zone"))
    if req.get("file") is None and req.get("project") is not None:
        folder, _ = cmux_folder(ws, req)
        note = live_note(zone, (folder / (folder.name + ".md")).relative_to(zone).as_posix())
        parts = note.relative_to(zone).parts
        is_thread = len(parts) == 4
    else:
        note = live_note(zone, req.get("file"))
        parts = note.relative_to(zone).parts
        is_thread = len(parts) == 4 and parts[1] == "Threads" and parts[2] + ".md" == parts[3]
        is_hub = len(parts) == 2 and parts[0] + ".md" == parts[1] and not project_threads(zone, parts[0])
        if not (is_thread or is_hub):
            raise Refused("only a thread note, or a single-thread project's hub, can be parked by its path; "
                          "name the project to park all of it")
    status = "parked" if req["verb"] == "park" else "active"
    name = "%s, %s" % (parts[0], parts[2]) if is_thread else parts[0]
    with zone_lock(zone):
        why = stale_why(ws, req["verb"], req, note_status(note))     # the note's status, read under the lock
        if why:
            raise Refused(why)
        before = note.read_bytes()
        said = scaffold(ws, "--today", today.isoformat(), req["verb"], "--zone", zone.name, "--project", parts[0],
                        *(["--thread", parts[2]] if is_thread else []))
        commit(zone, note, before, "%s: %s" % (name, status if status == "parked" else "woken"), wall=wall_refusal(ws))
        pointer = memory_pointer(ws, note, req["verb"] == "wake")
        return "%s. %s" % (said, pointer) if pointer else said


def memory_pointer(ws: Path, note: Path, wake: bool) -> str:
    """The memory pointer of a note that was just parked or woken, set aside or put back by garrick_lib's
    park_memory_pointer (#664), after the commit: the memory folder is outside the workspace and nothing in a zone
    changes because of it. One sentence, or "" where there is no memory folder, no pointer, or a workspace whose
    garrick_lib does not have the function. It never fails a park or a wake."""
    fn = getattr(prefs().lib(ws), "park_memory_pointer", None)
    if not callable(fn):
        return ""
    try:
        return fn(ws, note.resolve().relative_to(ws.resolve()).as_posix(), wake) or ""
    except Exception:
        return ""


def note_status(note: Path) -> str:
    """A note's `status:`, lower-cased, as front() reads it; "" where it has
    none. This is the fingerprint operations.py declares for park and wake."""
    return front(note).get("status", "")


def dated_entry(body: str, today: dt.date, said: str) -> str:
    """The body with a dated entry added, newest first: below the Resume here
    block's rule, or, with no block, under ## State of play. Neither: as it
    was. Park's copy of this moved into System/tools/scaffold.py, whose own
    one it joined; this stays for `answer`, which no tool writes.
    tests/test_scaffold_manage.py holds the two to the same text wherever a
    note has a block to write under, and names where they differ."""
    entry = "**%d %s %d.** %s" % (today.day, MONTHS[today.month - 1], today.year, said)
    resume = body.find("### Resume here")
    rule = body.find("\n---\n", resume) if resume >= 0 else -1
    play = re.search(r"(?m)^## State of play[ \t]*\n", body) if resume < 0 else None
    at = rule + 5 if rule >= 0 else play.end() if play else -1
    if at >= 0:
        rest = body[at:]
        lead = re.match(r"\n*(?:<Dated entries[^\n]*>\n)?\n*", rest)
        at += lead.end()
        body = body[:at] + entry + "\n\n" + body[at:]
    return body


ANSWER_MAX = 400
ROW_RE = r"(?m)^\|\s*%s\s*\|.*$"


def resume_note(ws: Path, req: dict) -> tuple:
    """The note that holds a thread's resume point: (zone, note, its parts
    from the zone, the name to say). A thread note, by its path {"zone",
    "file"} or by name {"zone", "project", "thread"}; or the hub of a project
    that is one thread, with no thread named."""
    zone = zone_dir(ws, req.get("zone"))
    if req.get("file") is None and req.get("project") is not None:
        folder, _ = cmux_folder(ws, req)
        note = live_note(zone, (folder / (folder.name + ".md")).relative_to(zone).as_posix())
    else:
        note = live_note(zone, req.get("file"))
    parts = note.relative_to(zone).parts
    is_thread = len(parts) == 4 and parts[1] == "Threads" and parts[2] + ".md" == parts[3]
    is_hub = len(parts) == 2 and parts[0] + ".md" == parts[1]
    if not (is_thread or is_hub):
        raise Refused("only a thread note, or a single-thread project's hub, holds a resume point")
    if is_hub and project_threads(zone, parts[0]):
        raise Refused("%s has threads; name the one" % parts[0])
    return zone, note, parts, ("%s, %s" % (parts[0], parts[2]) if is_thread else parts[0])


def answer(req: dict, key: str, required: bool = True, most: int = ANSWER_MAX) -> Optional[str]:
    """One answer, on one line: white space run together, at most `most` characters."""
    value = req.get(key)
    if value is None and not required:
        return None
    if not isinstance(value, str):
        raise Refused("no %s given" % key if value is None else "not an answer: %s" % key)
    value = " ".join(value.split())
    if not value and not required:
        return None
    if not value:
        raise Refused("no %s given" % key)
    if len(value) > most:
        raise Refused("%s is longer than %d characters; one line will do" % (key, most))
    return value


def cell(text: str) -> str:
    return text.replace("|", "\\|")


def resume_block(body: str):
    """Where the Resume here block's lines are in the body: (start, end), the
    lines between its heading and the next rule or heading. None without one."""
    head = re.search(r"(?m)^###[ \t]+Resume here[ \t]*\n", body)
    if not head:
        return None
    end = re.compile(r"(?m)^(?:---[ \t]*$|#{1,6}[ \t])").search(body, head.end())
    return head.end(), end.start() if end else len(body)


def set_row(lines: list, rows: list, name: str, value: str, after: Optional[str]) -> None:
    """A row of the block's table set to `value`; a missing one goes in after
    the row named `after`, or at the table's end."""
    row = "| %s | %s |" % (name, cell(value))
    for i in rows:
        if re.match(ROW_RE % re.escape(name), lines[i]):
            lines[i] = row
            return
    prior = next((i for i in rows if after and re.match(ROW_RE % re.escape(after), lines[i])), rows[-1])
    lines.insert(prior + 1, row)


def front(note: Path) -> dict:
    """A note's `status:` and `updated:`, lower-cased status, as listing reads them."""
    try:
        text = note.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return {}
    m = re.match(r"\A---\n(.*?)\n---", text, re.S)
    out = {}
    for key in ("status", "updated"):
        found = re.search(r"(?m)^%s:[ \t]*(\S*)" % key, m.group(1)) if m else None
        if found:
            out[key] = found.group(1).lower() if key == "status" else found.group(1)
    return out


def job_label(name, folder: Path = None):
    """The launchd label of the job the jobs extra runs as `job.py <name>`, or None."""
    import plistlib
    folder = folder or Path.home() / "Library" / "LaunchAgents"
    for plist in sorted(folder.glob("*.plist")) if folder.is_dir() else []:
        try:
            p = plistlib.loads(plist.read_bytes())
            args = [str(a) for a in p.get("ProgramArguments", [])]
        except Exception:
            continue
        at = next((i for i, a in enumerate(args) if a.endswith("job.py")), None)
        if at is not None and at + 1 < len(args) and args[at + 1] == name and isinstance(p.get("Label"), str):
            return p["Label"]
    return None


def kickstart(label: str) -> bool:
    import os
    done = subprocess.run(["launchctl", "kickstart", "gui/%d/%s" % (os.getuid(), label)], capture_output=True, text=True)
    return done.returncode == 0


JOB_PY = Path(__file__).resolve().parent.parent / "jobs" / "job.py"
_JOB = None


def job_py():
    """job.py from the scheduled jobs extra, beside this folder (System/jobs/
    in a workspace, extras/jobs/ in Garrick's source), loaded once; None when
    it is not there or does not load."""
    global _JOB
    if _JOB is None:
        _JOB = False
        if JOB_PY.is_file():
            try:
                spec = importlib.util.spec_from_file_location("garrick_job", str(JOB_PY))
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
                _JOB = mod
            except Exception:
                pass
    return _JOB or None


def lock_held(name: str, now: float = None) -> bool:
    """Whether job.py's lock for this job stands: `<name>.lock`, a folder in
    the jobs folder. job.py's own lock_state() decides, where it is beside
    this folder: a job.py still alive holds its lock whatever the clock says,
    as after a Mac's sleep. Without it, or given `now`, the lock's `until`
    file decides: a lock past it belongs to a run that died, and job.py's
    next run takes it over."""
    lock = jobs_dir() / ("%s.lock" % name)
    if not lock.is_dir():
        return False
    job = job_py() if now is None else None
    if job is not None and callable(getattr(job, "lock_state", None)):
        try:
            return job.lock_state(lock) is not None
        except Exception:
            pass                    # its rule failed; the clock's still holds
    now = time.time() if now is None else now
    try:
        until = float((lock / "until").read_text(encoding="utf-8").split()[0])
    except (OSError, ValueError, IndexError):
        try:
            until = lock.stat().st_mtime + LOCK_HOLD
        except OSError:
            return False
    return now <= until


def run_job(req: dict, folder: Path = None) -> str:
    name = req.get("job")
    if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", name):
        raise Refused("not a job name")
    label = job_label(name, folder)
    if label is None:
        raise Refused("no scheduled job called %s" % name)
    if lock_held(name):
        raise Refused("%s is already running" % name)
    if not kickstart(label):
        raise Refused("launchd would not start %s; is it loaded?" % name)
    return "%s is running now" % name


_PREFS = None


def prefs():
    """prefs.py, beside this file: the one way to the choices the page keeps."""
    global _PREFS
    if _PREFS is None:
        spec = importlib.util.spec_from_file_location("garrick_prefs", str(Path(__file__).with_name("prefs.py")))
        _PREFS = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(_PREFS)
    return _PREFS


_NOTIFY = {}


def notifications_lib(ws: Path):
    """System/tools/notifications.py: the workspace's own, else the one a
    step from this extra, else a Garrick clone's template, as prefs.py finds
    garrick_lib. None when there is none."""
    key = Path(ws)
    if key not in _NOTIFY:
        found = None
        for src in (key / "System" / "tools" / "notifications.py", Path(__file__).resolve().parent.parent / "tools" / "notifications.py",
                    Path(__file__).resolve().parent.parent.parent / "template" / "System" / "tools" / "notifications.py"):
            if not src.is_file():
                continue
            try:
                spec = importlib.util.spec_from_file_location("garrick_notifications", str(src))
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
            except Exception:
                continue
            if callable(getattr(mod, "clean", None)):
                found = mod
                break
        _NOTIFY[key] = found
    return _NOTIFY[key]


# Settings › Memory (#108). System/tools/fade.py, the workspace's own, owns
# graded oblivion: its settings() keeps what is saved merged over its
# defaults, and counts() says what a set of them would do now. What the page
# sends is checked here against the shape fade.py keeps, so a malformed form
# is refused by name before anything is written or counted; the months and
# their order are judged here too, and fade.py may judge more.
_FADE = {}
MEMORY_WIKIS = ("Meetings", "Knowledge")
MEMORY_PINS = ("thread", "project", "todo", "pinned")
MEMORY_REACH = ("working", "dormant")
MEMORY_MONTHS = (1, 240)
MEMORY_MIN = (1, 1000)
MEMORY_WORDS = 60          # the longest type or domain a kind may list, and a kind's name


@contextlib.contextmanager
def tools_path(ws: Path):
    """The workspace's System/tools/ first on the path while fade.py is
    loaded or asked; the path and the modules it imported put back after."""
    path, before = list(sys.path), set(sys.modules)
    sys.path.insert(0, str(ws / "System" / "tools"))
    try:
        yield
    finally:
        sys.path[:] = path
        for k in set(sys.modules) - before:
            sys.modules.pop(k, None)


def fade_lib(ws: Path):
    """The workspace's own System/tools/fade.py, or None: never one beside
    this extra, since what it counts is that workspace's pages."""
    key = Path(ws)
    if key not in _FADE:
        found, src = None, key / "System" / "tools" / "fade.py"
        if src.is_file():
            name = "garrick_page_fade"
            try:
                with tools_path(key):
                    spec = importlib.util.spec_from_file_location(name, str(src))
                    mod = importlib.util.module_from_spec(spec)
                    sys.modules[name] = mod
                    spec.loader.exec_module(mod)
                if callable(getattr(mod, "settings", None)) and callable(getattr(mod, "counts", None)):
                    found = mod
            except Exception:
                found = None
        _FADE[key] = found
    return _FADE[key]


def settings_file_reads(ws: Path) -> bool:
    """False when System/garrick-settings.json is there and cannot be read as an object."""
    try:
        return isinstance(json.loads((Path(ws) / "System" / "garrick-settings.json").read_text(encoding="utf-8")), dict)
    except FileNotFoundError:
        return True
    except (OSError, ValueError):
        return False


def clean_memory(value) -> dict:
    """Settings › Memory as the page sends it, checked: the keys fade.py
    keeps and nothing else, each of its shape. Refused with the reason."""
    if not isinstance(value, dict):
        raise Refused("Memory's settings are not an object")
    known = ("wikis", "kinds", "pins", "wake", "reach", "related", "nightly")
    unknown = sorted(set(value) - set(known))
    if unknown:
        raise Refused("Memory has no setting called %s" % ", ".join(repr(k) for k in unknown))
    flag = lambda v: isinstance(v, bool)
    count = lambda v, low, high: isinstance(v, int) and not isinstance(v, bool) and low <= v <= high
    out = {}
    if "wikis" in value:
        w = value["wikis"]
        if not isinstance(w, dict) or set(w) - set(MEMORY_WIKIS) or not all(flag(v) for v in w.values()):
            raise Refused("which wikis fade is Meetings and Knowledge, each on or off")
        out["wikis"] = dict(w)
    if "kinds" in value:
        kinds = value["kinds"]
        if not isinstance(kinds, dict):
            raise Refused("Memory's kinds are not an object")
        out["kinds"] = {}
        for name, k in kinds.items():
            if not isinstance(name, str) or not name.strip() or len(name) > MEMORY_WORDS:
                raise Refused("a kind needs a name of at most %d characters" % MEMORY_WORDS)
            if not isinstance(k, dict) or set(k) - {"wiki", "types", "domains", "dormant", "archived"}:
                raise Refused("the kind %s takes wiki, types, domains, dormant and archived" % name)
            if k.get("wiki") not in MEMORY_WIKIS:
                raise Refused("the kind %s belongs to Meetings or Knowledge" % name)
            if not count(k.get("dormant"), *MEMORY_MONTHS):
                raise Refused("the kind %s goes dormant after %d to %d months" % ((name,) + MEMORY_MONTHS))
            if "archived" not in k or not (k["archived"] is None or count(k["archived"], *MEMORY_MONTHS)):
                raise Refused("the kind %s is archived after %d to %d months, or never" % ((name,) + MEMORY_MONTHS))
            if k["archived"] is not None and k["archived"] < k["dormant"]:
                raise Refused("the kind %s cannot be archived before it goes dormant" % name)
            lists = {}
            for key in ("types", "domains"):
                got = k.get(key, [])
                if not isinstance(got, list) or not all(isinstance(x, str) and len(x.strip()) <= MEMORY_WORDS for x in got):
                    raise Refused("the kind %s lists its %s as words" % (name, key))
                lists[key] = list(dict.fromkeys(x.strip() for x in got if x.strip()))
            out["kinds"][name] = {"wiki": k["wiki"], "types": lists["types"], "domains": lists["domains"],
                                  "dormant": k["dormant"], "archived": k["archived"]}
    if "pins" in value:
        pins = value["pins"]
        if not isinstance(pins, dict) or set(pins) - set(MEMORY_PINS) or not all(flag(v) for v in pins.values()):
            raise Refused("what pins a page is %s, each on or off" % ", ".join(MEMORY_PINS))
        out["pins"] = dict(pins)
    if "wake" in value:
        if not flag(value["wake"]):
            raise Refused("whether use wakes a page is on or off")
        out["wake"] = value["wake"]
    if "related" in value:
        if not flag(value["related"]):
            raise Refused("related notes are on or off")
        out["related"] = value["related"]
    if "reach" in value:
        if value["reach"] not in MEMORY_REACH:
            raise Refused("search reaches working pages, or working and dormant ones")
        out["reach"] = value["reach"]
    if "nightly" in value:
        night = value["nightly"]
        if not isinstance(night, dict) or set(night) - {"on", "min"} or ("on" in night and not flag(night["on"])) \
                or ("min" in night and not count(night["min"], *MEMORY_MIN)):
            raise Refused("the nightly line is on or off, from %d to %d pages" % MEMORY_MIN)
        out["nightly"] = dict(night)
    return out


COUNT_KEYS = ("on", "working", "dormant", "archived", "to_dormant", "to_archive", "to_wake")


def memory_preview(ws: Path, req: dict) -> dict:
    """What Settings › Memory's unsaved values would do now: fade.py's counts
    for them, merged over what is saved, a key at a time, and, where its
    fade.py has preview(), the pages behind them (#205): per wiki, the first
    that would move, with where to and why, and the first active work keeps.
    One plan either way. Reads only."""
    lib = fade_lib(ws)
    if lib is None:
        raise Refused("cannot find System/tools/fade.py; update Garrick")
    chosen = clean_memory(req.get("memory") if "memory" in req else {})
    with tools_path(ws):
        memory = dict(lib.settings(ws), **chosen)
        if not callable(getattr(lib, "preview", None)):
            return {"say": "Counted", "counts": lib.counts(ws, memory=memory)}
        preview = lib.preview(ws, memory=memory)
    counts = {w: {k: v for k, v in c.items() if k in COUNT_KEYS} for w, c in preview.items()}
    return {"say": "Counted", "counts": counts, "preview": preview}


# ---- Settings › About Garrick: Check for updates (#410) -----------------------------
# The only network this file reaches is release.py's own: `latest --now` for the
# question and `update --apply` for the update, both started by a click. The
# update is applied only when the running release is older than the newest by
# semantic comparison (release.py's state()), and a failed or partial answer
# never starts it. Nothing scheduled calls `update`.
RELEASE_ASK_TIMEOUT = 60
RELEASE_UPDATE_TIMEOUT = 900          # a download, then the update's own check and a commit in each repository


def release_run(ws: Path, *args, timeout: float):
    tool = ws / "System" / "tools" / "release.py"
    if not tool.is_file():
        raise Refused("System/tools/release.py is missing; update Garrick")
    try:
        return subprocess.run([sys.executable, str(tool), "--root", str(ws), *args], capture_output=True, text=True,
                              timeout=timeout, stdin=subprocess.DEVNULL, cwd=str(ws))
    except subprocess.TimeoutExpired:
        raise Refused("release.py was still running after %s and was stopped" % how_long(timeout))


def release_state(ws: Path, *args) -> dict:
    r = release_run(ws, "latest", *args, "--json", timeout=RELEASE_ASK_TIMEOUT)
    try:
        found = json.loads(r.stdout)
    except ValueError:
        raise Refused("release.py did not answer; update Garrick" if r.stderr else "release.py did not answer")
    if not isinstance(found, dict):
        raise Refused("release.py did not answer")
    return found


def release_words(state: dict) -> dict:
    """The reply for a question: the line under the button, and the facts."""
    out = {"state": "failed", "running": state.get("running", ""), "latest": state.get("latest", ""),
           "asked": state.get("asked", "")}
    if state.get("failed"):
        out["line"] = "Could not ask GitHub (%s). Nothing was changed." % str(state["failed"]).rstrip(".")
    elif state.get("newer"):
        out.update(state="newer", line="Garrick %s is out; this workspace runs %s." % (state["latest"], state["running"]),
                   url=release_notes_url(state))
    elif state.get("why"):
        out.update(state="current" if state.get("running") else "unknown", line="%s." % state["why"])
    else:
        out["line"] = "Could not tell which release is newest. Nothing was changed."
    return out


def release_check(ws: Path) -> dict:
    """Check for updates: ask GitHub now, on this click, and say what it found."""
    state = release_state(ws, "--now")
    out = release_words(state)
    return {"say": out["line"], "release": out}


def release_notes_url(state: dict) -> str:
    url = str(state.get("url") or "")
    return url if url.startswith("https://github.com/") else ""


HELD_CHOICES = ("commit", "rest")


def plan_of(ws: Path, tag: str):
    """The update's dry run, as release.py gives it: (the plan, or None, the process)."""
    plan = release_run(ws, "update", "--tag", tag, "--json", timeout=RELEASE_UPDATE_TIMEOUT)
    try:
        planned = json.loads(plan.stdout) if plan.returncode == 0 else None
    except ValueError:
        planned = None
    return (planned if isinstance(planned, dict) else None), plan


def held_files(ws: Path, planned: dict) -> list:
    """The files the plan says an update would skip for changes not committed, as [(repository, path in it, path from the top)], each
    checked to be a relative path inside the workspace and under its repository. A plan from a release that does
    not list them gives none, and the update applies as it did. Anything that does not read as a path is refused:
    nothing is committed or applied on a plan this cannot trust."""
    listed = planned.get("uncommitted")
    if listed is None:
        return []
    if not isinstance(listed, list):
        raise Refused("the plan's list of files with changes not committed was not readable, so nothing was applied")
    found = []
    for x in listed:
        path, repo = (x.get("path"), x.get("repo")) if isinstance(x, dict) else (None, None)
        if not (isinstance(path, str) and isinstance(repo, str) and path and repo):
            raise Refused("the plan's list of files with changes not committed was not readable, so nothing was applied")
        for part in (path, repo):
            pure = Path(part)
            if pure.is_absolute() or ".." in pure.parts or "\n" in part or "\0" in part:
                raise Refused("%s is not a path inside the workspace, so nothing was applied" % part)
        inside = path if repo == "." else (path[len(repo) + 1:] if path.startswith(repo + "/") else "")
        if not inside or (ws / path).is_symlink():
            raise Refused("%s is not a file of %s, so nothing was applied" % (path, repo))
        found.append((repo, inside, path))
    return found


def commit_held(ws: Path, held: list, version: str, *, wall: Optional[str]) -> list:
    """Commit exactly `held`, one commit per repository, through each repository's own commit and its hooks, never
    with --no-verify. A repository whose index holds something else, or that would not run the wall check, refuses
    before any commit is made; a hook that refuses stops the rest, unstages what this staged, and leaves the file
    as it was. Returns the commits made, as "<repository>: <N> files"."""
    by = {}
    for repo, rel, _ in held:
        by.setdefault(repo, []).append(rel)
    for repo, rels in by.items():
        folder = ws if repo == "." else ws / repo
        problem = commit_refusal(folder)
        if problem:
            raise Refused("%s, so nothing was committed" % problem)
        code, out = git(folder, "diff", "--cached", "--name-only", "-z")
        if code != 0:
            raise Refused("git did not answer in %s, so nothing was committed" % repo)
        other = [n for n in out.split("\0") if n and n not in rels]
        if other:
            raise Refused("%s has other changes staged (%s), so nothing was committed" % (repo, other[0]))
    made = []
    for repo, rels in by.items():
        folder = ws if repo == "." else ws / repo
        specs = [":(literal)" + r for r in rels]
        n = len(rels)
        message = "Before the update to %s: %d file%s committed" % (version, n, "" if n == 1 else "s")
        code, why = git(folder, "add", "--", *specs)
        if code == 0:
            note_event("phase", "checking")
            code, why = git(folder, "commit", "-q", "-m", message, "--", *specs, timeout=COMMIT_TIMEOUT)
            if code is None:
                why = "the wall check was still running after %s and was stopped" % how_long(COMMIT_TIMEOUT)
        if code != 0:
            unstage_after_lock(folder, *specs)
            if code is not None and lock_said(why):
                why = lock_why(folder).rstrip(".")
            lines = [x for x in (why or "").strip().splitlines() if x.strip()]
            if wall and why and code is not None and WALL_LINE.match(lines[-1] if lines else ""):
                raise Refused(wall)                # the rules' sentence, as it stands
            raise Refused("%s was not committed: %s. It is still not committed, and nothing was applied%s" % (
                rels[0], lines[-1] if lines else "git refused",
                "" if not made else "; already committed: " + ", ".join(made)))
        made.append("%s: %d file%s" % (repo, n, "" if n == 1 else "s"))
    return made


BAND_CURRENT = "The Garrick band is up to date. New Claude Code sessions show it."


def band_auto_wait(ws: Path) -> str:
    """Why the app, at launch or Refresh, does not run Update the band by itself (#1056); "" when it may. It may only where the band
    is older than the workspace, the workspace's files are what the last update recorded (a sync that has not finished waits), and
    another computer ran that update. Anything it cannot tell is a wait. Reads only."""
    try:
        stamp = json.loads(ws.joinpath("System", "garrick-version.json").read_text(encoding="utf-8"))
        ran = stamp.get("updated_by") if isinstance(stamp, dict) else None
    except (OSError, ValueError):
        return "the version stamp does not read"
    machine = machine_tool(ws)
    if machine is None or not isinstance(ran, str) or not ran:
        return "no record says which computer ran the last update"
    mine = machine.computer_id()
    if mine is None:
        return "this computer's own id does not read"
    if mine == ran:
        return "this computer ran the last update"
    try:
        settings = json.loads(ws.joinpath("System", "garrick-settings.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        settings = {}
    except (OSError, ValueError):
        return "System/garrick-settings.json does not read"
    if not isinstance(settings, dict) or settings.get("band", True) is not True:
        return "the band is switched off"
    try:
        if not prefs().lib(ws).stale_bands(ws):
            return "the band is not older than the workspace"
        hashing = import_file("garrick_app_hash", ws / "System" / "tools" / "app_hash.py")
        disk = hashing.source_hash(ws.joinpath(*hashing.APP_FOLDER))
        if not disk or disk != hashing.recorded_hash(ws):
            return "the workspace's files are not all what the last update recorded"
    except Exception:
        return "the workspace does not say whether it is up to date"
    return ""


def import_file(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def machine_tool(ws: Path):
    """System/tools/machine.py of this workspace, or None; one without computer_id() knows no computer."""
    try:
        module = import_file("garrick_machine_id", ws / "System" / "tools" / "machine.py")
    except Exception:
        return None
    return module if callable(getattr(module, "computer_id", None)) else None


def band_claim(ws: Path, release: str) -> bool:
    """Once for each release of this workspace (#1056): a file of this computer's own, outside the workspace so that no sync carries
    it, made before the step runs. Two launches at once make it once. One that cannot be made means the step does not run."""
    folder = machine_tool(ws).folder() / "band-tried"
    name = "%s-%s" % (hashlib.sha256(str(ws.resolve()).encode("utf-8", "surrogateescape")).hexdigest()[:16], release)
    try:
        folder.mkdir(parents=True, exist_ok=True)
        os.close(os.open(str(folder / name), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
    except OSError:
        return False
    return True


def band_update(ws: Path, auto: bool = False, own: str = "") -> dict:
    """Settings › About's Update the band (#898): the band's own steps of the update, run from a download of the release this workspace
    runs. It commits nothing in the workspace. `say` is one plain sentence, and what it says of the band is read from the band itself
    once the steps are done (band_state()), never from their words; `detail` keeps the folders and the reason a step left a copy alone,
    for the "?" of the row. `auto` is the app asking by itself (#1056): band_auto_wait() decides, it runs once a release, a band
    changed by hand stays (--if-unchanged, which update.py holds to just before it would replace), and `say` is empty unless the band is new.
    `own` is the release that step has read from the workspace's notes: with it, nothing is asked of GitHub but the download itself."""
    if auto:
        why = band_auto_wait(ws)
        if not why:
            release = str(prefs().lib(ws).workspace_release(ws) or "")
            if not re.fullmatch(r"\d+\.\d+\.\d+", release):
                why = "this workspace does not record which Garrick it runs"
            elif not band_claim(ws, release):
                why = "it was tried for Garrick %s on this computer already" % release
        if why:
            return {"say": "", "detail": why}
        got = band_update(ws, own=release)
        return dict(got, say=got["say"] if got["say"] == BAND_CURRENT else "", auto=True)
    try:
        running = own or str(release_state(ws).get("running") or "")
    except Refused as e:
        raise fails("band-update", str(e))
    if not re.fullmatch(r"\d+\.\d+\.\d+", running):
        raise fails("band-update", "this workspace does not record which Garrick it runs, so the band was not updated")
    said, last = None, "release.py gave no report"
    try:
        r = release_run(ws, "update", "--tag", "v" + running, "--band", "--apply", *(["--if-unchanged"] if own else []),
                        "--json", timeout=RELEASE_UPDATE_TIMEOUT)
        said = json.loads(r.stdout).get("then") if r.returncode == 0 else None
        why = (r.stderr or r.stdout).strip().splitlines()
        last = why[-1].rstrip(".") if why else last
    except Refused as e:
        last = str(e)
    except (ValueError, AttributeError):
        pass
    state = band_state(ws)
    if not isinstance(said, list):
        if state == "current":                       # it stopped after the step that brings the band up to date
            return {"say": BAND_CURRENT, "detail": last}
        raise fails("band-download" if last.startswith("The download failed") else "band-update", "the band was not updated: %s" % last)
    say = {"current": BAND_CURRENT,
           "older": "Garrick left the band as it is. Press ? for the reason, or ask your assistant to update it."}.get(
        state, "Garrick could not tell whether the band is up to date. Press ? for what was done, or ask your assistant.")
    return {"say": say, "detail": " ".join(band_detail(str(x)) for x in said)}


def hooks_refresh(ws: Path) -> dict:
    """The update report's *Update the hooks* (#955): the update's own copy of its hook files over the ones the assistant's settings name,
    run from a download of the release this workspace runs. The request names nothing, and every folder is held to the update's own rules
    (update.py, hook_refresh()). It says yes only when no guard is left that differs; `detail` keeps the tool's own words."""
    try:
        running = str(release_state(ws).get("running") or "")
    except Refused as e:
        raise fails("hooks-refresh", str(e))
    if not re.fullmatch(r"\d+\.\d+\.\d+", running):
        raise fails("hooks-refresh", "this workspace does not record which Garrick it runs, so the guard hooks were not updated")
    try:
        r = release_run(ws, "update", "--tag", "v" + running, "--hooks", "--apply", "--json", timeout=RELEASE_UPDATE_TIMEOUT)
    except Refused as e:
        raise fails("hooks-refresh", str(e))
    try:
        got = json.loads(r.stdout) if r.returncode == 0 else None
    except ValueError:
        got = None
    if not isinstance(got, dict) or not isinstance(got.get("then"), list) or not isinstance(got.get("needs"), list):
        why = (r.stderr or r.stdout).strip().splitlines()
        raise fails("hooks-refresh", "the guard hooks were not updated: %s" % (why[-1].rstrip(".") if why else "release.py gave no report"))
    detail = " ".join(str(x) for x in got["then"])
    if got["needs"]:
        raise fails("hooks-refresh", detail)
    return {"say": "The guard hooks are up to date.", "detail": detail}


def band_detail(step: str) -> str:
    """The command-line updater also gives instructions for doing the job by hand. About already has a button."""
    changed = re.fullmatch(r"The Garrick band at (.+) was left as it is: its files differ from Garrick ([0-9.]+), "
                           r"which it says it is\. Get a newer Garrick: for a download, .+", step)
    if changed:
        return "Some files in %s differ from Garrick %s. Garrick kept them to protect your changes." % changed.groups()
    return step


def band_state(ws: Path) -> str:
    """"older" when About would still warn about a band; "current" when it would not, the assistant's settings name a band, and each one
    named says which commit it is from; "" when that cannot be told: no band is named, or one is gone or names no commit."""
    try:
        lib = prefs().lib(ws)
        if lib.stale_bands(ws):
            return "older"
        value = json.loads((Path.home() / ".claude" / "settings.json").read_text(encoding="utf-8"))["env"]["CLAUDE_CODE_PLUGIN_DIRS"]
        bands = [Path(os.path.expanduser(d)) for d in re.split(r"[:,]", value) if d.rstrip("/").endswith("garrick-band")]
        for band in bands:
            top = band.parent.parent.parent
            if not band.is_dir() or not re.search(r"(?m)^commit:\s*[0-9a-fA-F]{4,40}\s*$", (top / "VERSION").read_text(encoding="utf-8")):
                return ""
        return "current" if bands else ""
    except Exception:
        return ""


# The buttons the app draws beside a line of the update's report, by the name the update gives them (update.py's Said).
REPORT_ACTS = ("hooks-refresh", "restart")


# What an update offers and does not need: it works as it is. Never on the page as something to do (#1072); the copied report has it.
OPTIONAL_NEEDS = ("A new hook asks for a checkpoint after ", " under an old name, and still ", " as python3 in Login Items.")


def optional_need(need: dict) -> bool:
    return not need.get("act") and any(mark in need["say"] for mark in OPTIONAL_NEEDS)


def update_said(state: dict, kind: str, line: str, needs: list, full: str, **more) -> dict:
    """The reply of release-update (#955). `line` and `needs` are what the user reads first: plain words, no path, and what there is to do,
    each {"say", "act"}. `was` is the full sentence, for Details, and `say` keeps it for the log."""
    return {"say": full, "release": dict(more, state=kind, line=line, was=full, running=state["running"], latest=state["latest"],
                                         needs=[n if isinstance(n, dict) else {"say": n, "act": ""} for n in needs])}


def short_of(result: dict, latest: str) -> tuple:
    """(the first line, what the user has to do) as the update's own short report gives them. An update that gave none, or one that does
    not read, is never said to need nothing."""
    short = result.get("short") if isinstance(result.get("short"), dict) else {}
    needs = short.get("needs")
    if not isinstance(short.get("line"), str) or not isinstance(needs, list) or \
            not all(isinstance(n, dict) and isinstance(n.get("say"), str) and n["say"] for n in needs):
        return "Garrick is now %s." % latest, [{"say": "Choose Copy the report and read it, to see whether something is left for you.", "act": ""}]
    known = lambda n: n.get("act") in REPORT_ACTS      # a button this app has not got: what to say to the assistant takes its place
    return short["line"], [{"say": n["say"], "act": n["act"]} if known(n) else
                           {"say": ("%s %s" % (n["say"], n.get("word") or "")).strip(), "act": ""} for n in needs]


def release_update(ws: Path, held: Optional[str] = None) -> dict:
    """The update itself, after a check found a newer release: read what it
    would change, then make the changes, and report in the update's own
    terms. Refuses, with the reason, unless the running release is older.
    A plan that lists files with changes not committed is shown first and
    nothing is applied; `held` is the answer: "commit" or "rest"."""
    if held not in (None,) + HELD_CHOICES:
        raise Refused("held is commit or rest")
    state = release_state(ws)
    if not state.get("update"):
        out = release_words(state)
        if state.get("tag") and not state.get("newer") and not state.get("failed") and not state.get("why"):
            out["line"] = "Garrick %s is the newest release, and this workspace runs %s. Nothing was changed." % (
                state.get("latest"), state.get("running") or "an unrecorded release")
        else:
            out["line"] += " Nothing was updated."
        return {"say": out["line"], "release": dict(out, state="refused" if out["state"] == "newer" else out["state"])}
    tag = str(state["tag"])
    planned, plan = plan_of(ws, tag)
    if planned is None:
        why = (plan.stderr or plan.stdout).strip().splitlines()
        line = "The update did not start: %s" % (why[-1].rstrip(".") + "." if why else "release.py gave no report.")
        return update_said(state, "failed", "The update did not start. Nothing was changed.",
                           ["Check the internet connection, then try again. If it still does not start, ask your assistant."], line)
    split = [str(x) for x in (planned.get("actions") or {}).get("split") or []]
    try:
        waiting = held_files(ws, planned)
        if waiting and held is None:      # asked, not applied: three answers on the page
            line = "%s not committed. Nothing was updated yet." % (
                "1 Garrick file has changes" if len(waiting) == 1 else "%d Garrick files have changes" % len(waiting))
            return update_said(state, "held", line, [], line, split=split,
                               uncommitted=[{"path": path, "repo": repo} for repo, _, path in waiting])
        if waiting and held == "commit":
            commit_held(ws, waiting, str(state["latest"]), wall=wall_refusal(ws))
            again, _ = plan_of(ws, tag)            # a second plan: the list must now be empty
            if again is None or held_files(ws, again):
                raise Refused("some files still have changes not committed after the commit, so nothing was applied")
    except Refused as exc:
        wall = wall_refusal(ws)
        if wall and str(exc) == wall:              # the rules' sentence, as it stands and alone
            return update_said(state, "stopped", wall, [], wall, split=split)
        return update_said(state, "stopped", "Nothing was updated.", ["Something stopped it before it began. Ask your assistant to look at it."],
                           "Nothing was updated: %s." % str(exc).rstrip("."), split=split)
    r = release_run(ws, "update", "--tag", tag, "--apply", "--json", timeout=RELEASE_UPDATE_TIMEOUT)
    try:
        result = json.loads(r.stdout)
    except ValueError:
        result = None
    if not isinstance(result, dict):
        why = (r.stderr or r.stdout).strip().splitlines()
        line = "The update stopped: %s" % (why[-1].rstrip(".") + "." if why else "release.py gave no report.")
        return update_said(state, "stopped", "The update did not finish.", ["Say \u201cfinish the update\u201d to your assistant."], line, split=split)
    if result.get("installed") is False:         # the walls step waits for a yes: nothing installed, nothing written
        walls = result.get("walls") if isinstance(result.get("walls"), dict) else {}
        line = ("The update waits for your yes on the zone walls. Nothing was installed and nothing was written. "
                "Read what it would change, then answer in a terminal: python3 System/tools/release.py update --apply --yes")
        return update_said(state, "waits", "The update waits for your yes on the zone walls. Nothing was installed.",
                           ["Say \u201cupdate Garrick\u201d to your assistant, and answer its question."], line,
                           url=release_notes_url(state), text=str(result.get("message") or "")[:6000],
                           flags={str(z): bool(w) for z, w in (walls.get("flags") or {}).items()},
                           released=walls.get("released") if isinstance(walls.get("released"), dict) else {},
                           newly_refused=walls.get("newly_refused"), split=split)
    done = result.get("done") if isinstance(result.get("done"), dict) else {}
    names = lambda kind: [str(x) for x in done.get(kind) or []]
    skipped = [[str(a), str(b)] for a, b in (x for x in result.get("skipped") or [] if isinstance(x, (list, tuple)) and len(x) == 2)]
    problems = [str(x) for x in result.get("problems") or []]
    told = lambda key: sorted([str(k), str(v)] for k, v in result[key].items()) if isinstance(result.get(key), dict) else []      # (#956)
    more = {"url": release_notes_url(state), "replaced": len(names("replace")) + len(names("restore")), "added": len(names("add")),
            "new": names("merge"), "waits": told("waits"), "merged": told("merged"), "undo": [str(x) for x in result.get("merge_commits") or []], "split": split, "skipped": skipped, 
            "then": [x for x in map(str, result.get("then") or []) if not (told("merged") and x.startswith("Merged your changes with Garrick's in "))],     # for an older app
            "problems": problems, "commits": [str(x) for x in result.get("commits") or []]}
    line, needs = short_of(result, str(state["latest"]))
    more["optional"], needs = [n["say"] for n in needs if optional_need(n)], [n for n in needs if not optional_need(n)]
    if problems or result.get("unstamped"):
        full = ("The update stopped: the check found errors in the files it wrote, so the version stamp is not moved. "
                "git revert of its commits in each repository, the newest first, undoes it." if problems else
                "The update stopped: %s. Run it again to record the version." % str(result.get("unstamped")).rstrip("."))
        return update_said(state, "stopped", "The update did not finish.", needs, full, **more)
    return update_said(state, "updated", line, needs, "Updated to %s from %s." % (state["latest"], state["running"]), **more)


ROW_KEYS = ("launchers", "default", "open-with", "zones", "graph", "notifications", "memory", "release-notice", "release-notice-every", "ask",
            "channels", "usage-counts", "graph-place", "tidy", "desk-agent")
ON_OFF = {"release-notice": "the check for a newer Garrick", "ask": "Ask", "usage-counts": "counting which cards are opened"}


def laid(stored, change) -> dict:
    """`change` laid on `stored`, key by key, in a copy; a key given as null is taken away, so that Garrick's default holds it again."""
    out = dict(stored) if isinstance(stored, dict) else {}
    for key, value in change.items():
        if value is None:
            out.pop(key, None)
        elif isinstance(value, dict):
            out[key] = laid(out.get(key), value)
        else:
            out[key] = value
    return out


def change_notifications(ws: Path, stored, change: dict) -> dict:
    notify = notifications_lib(ws)
    if notify is None or not hasattr(notify, "TELL"):
        raise Refused("cannot find System/tools/notifications.py, or it is older than this page; update Garrick")
    if set(change) - {"tell", "after", "quiet", "morning"} or any(k in change and not isinstance(change[k], dict) for k in ("tell", "quiet")):
        raise Refused("not a notification setting")
    stored = stored if isinstance(stored, dict) else {}
    now = notify.normal(stored)
    if not isinstance(stored.get("tell"), dict) and ("events" in stored or "channels" in stored):
        stored = dict(now)                          # an older Garrick's form is read whole once, so that no choice in it is lost
    try:
        notify.clean({k: ({x: y for x, y in v.items() if y is not None} if isinstance(v, dict) else v) for k, v in change.items() if v is not None})
    except ValueError as e:
        raise Refused(str(e))
    out = laid(stored, change)
    if "morning" in change and change["morning"] is None:
        out["morning"] = getattr(notify, "MORNING_NEW", "all")       # a file with no such key reads "each", what it did before the choice was there
    tell = change.get("tell") if isinstance(change.get("tell"), dict) else {}
    if tell:
        kept = out.setdefault("tell", {})
        if "needs-you" in tell:
            kept.pop("waiting", None)               # an older release's second row, read as one with it: it would hold a no back
        for new, old in getattr(notify, "INHERITS", {}).items():
            if old in tell and new not in kept and new not in tell and now["tell"].get(new) is not None:
                kept[new] = now["tell"][new]        # it followed the row that changes now; it keeps what it was
        if not kept:
            out.pop("tell")
    return out


def change_memory(ws: Path, stored, change: dict) -> dict:
    lib = fade_lib(ws)
    if lib is None:
        raise Refused("cannot find System/tools/fade.py; update Garrick")
    if any(k in change and not isinstance(change[k], dict) for k in ("wikis", "pins", "kinds", "nightly")):
        raise Refused("Memory changes one row at a time")
    stored = stored if isinstance(stored, dict) else {}
    out = laid(stored, change)
    full = lib.merged(out)
    asked = {k: v for k, v in change.items() if k != "kinds" and v is not None}
    clean_memory({k: ({x: y for x, y in v.items() if y is not None} if isinstance(v, dict) else v) for k, v in asked.items()})
    kinds = change.get("kinds", {})
    for name, kind in kinds.items():
        if not isinstance(kind, dict) or set(kind) - {"dormant", "archived", "never"} or "never" in kind and kind["never"] is not True:
            raise Refused("a kind of page changes its months, one kind at a time")
        if name not in full["kinds"]:
            raise Refused("there is no kind of page called %r" % (name,))
        if kind.get("never"):                       # null means the default here, so *Never archive* has a word of its own
            out["kinds"][name].pop("never")
            out["kinds"][name]["archived"] = None
            full = lib.merged(out)
        for key in ("dormant", "archived"):         # the value as given, before the reader falls back on another
            if kind.get(key) is not None and full["kinds"][name][key] != kind[key]:
                raise Refused("a page's months are whole numbers")
        clean_memory({"kinds": {name: {k: full["kinds"][name][k] for k in ("wiki", "types", "domains", "dormant", "archived")}}})
    return out


def change_launchers(stored: dict, change: dict) -> dict:
    """The new launchers, default and open-with, each only where the change touches it."""
    ways, default = prefs().launchers_merged(stored.get("launchers"), stored.get("default"))
    new = {}
    given = change.get("launchers")
    if given is not None:
        if not isinstance(given, dict) or not all(v is None or isinstance(v, bool) for v in given.values()):
            raise Refused("each way to open a thread is on or off")
        unknown = sorted(set(given) - set(LAUNCHERS))
        if unknown:
            raise Refused("no way to open a thread called %s" % ", ".join(repr(k) for k in unknown))
        was = {k: k in ways for k in LAUNCHERS} if isinstance(ways, list) else {k: v for k, v in (ways or {}).items() if k in LAUNCHERS}
        ways = new["launchers"] = laid(was, given)
        if default != stored.get("default"):
            new["default"] = default                # the two rows of 0.79.0, read as one: the default goes with them
    on = lambda k: (k in ways) if isinstance(ways, list) else (ways or {}).get(k, True) is not False
    if change.get("default") is not None:
        default = change["default"]
        if default not in LAUNCHERS:
            raise Refused("no way to open a thread called %r" % (default,))
        if default == "preview":
            raise Refused("Preview reads a note and opens nothing, so it cannot be what clicking a thread does")
        if default != "note" and not on(default):
            raise Refused("the default must be one of the ways switched on")
        was = prefs().launchers_merged(None, stored.get("default"))[1]
        if was in ("note", "finder") and default not in ("note", "finder") and stored.get("open-with") is None:
            new["open-with"] = was                  # before 0.99.0 one key held both choices: this one keeps its place when the other takes the key
        new["default"] = default
    shows = change.get("open-with")
    if "open-with" in change and shows is None and prefs().launchers_merged(None, stored.get("default"))[1] == "finder":
        new["open-with"] = "note"                   # the one key of before 0.99.0 says Finder: taken out, this row would read it again
    if shows is not None:
        if shows not in ("note", "finder"):
            raise Refused("Open shows the note or the folder in Finder, not %r" % (shows,))
        if shows != "note" and not on(shows):
            raise Refused("Open with must be one of the ways switched on")
        new["open-with"] = shows
    return new


def save_change(ws: Path, req: dict) -> str:
    """One row of Settings (#1072): {"change": {"memory": {"pins": {"todo": false}}}}. What the change names is saved and nothing
    beside it, so a choice nobody made is not frozen at the default of the day. A value given as null is taken out of the file: Garrick's
    default holds it again. The checks that need two values, such as archived not before dormant, read the other one from the file.
    A file that cannot be read is refused and left as it is."""
    change = req["change"]
    if set(req) - {"verb", "change", "id", "via"} & (set(ROW_KEYS) | {"home"}):
        raise Refused("one row is saved at a time")
    if not isinstance(change, dict) or not change:
        raise Refused("nothing to save")
    unknown = sorted(set(change) - set(ROW_KEYS))
    if unknown:
        raise Refused("there is no setting called %s" % ", ".join(repr(str(k)) for k in unknown))
    keep = prefs()
    keep.migrate(ws)
    found = keep.lib(ws)
    if found is None:
        raise Refused("cannot find System/tools/garrick_lib.py, which keeps the settings; update Garrick")
    stored = found.read_settings(ws)
    for key in ("zones", "graph", "notifications", "memory", "channels"):
        if key in change and not isinstance(change[key], dict):
            raise Refused("%s changes one row at a time" % key)
    new, drop = {}, [k for k, v in change.items() if v is None and k != "desk-agent"]
    for key, what in ON_OFF.items():
        if change.get(key) is not None:
            if not isinstance(change[key], bool):
                raise Refused("%s is on or off" % what)
            new[key] = change[key]
    days = change.get("release-notice-every")
    if days is not None:
        if isinstance(days, bool) or days not in RELEASE_CADENCES:
            raise Refused("the check for a newer Garrick runs every %s days" % " or ".join(str(d) for d in RELEASE_CADENCES))
        new["release-notice-every"] = days
    for key, allowed in (("graph-place", keep.GRAPH_PLACES), ("tidy", keep.TIDY_CHOICES)):
        if change.get(key) is not None:
            if change[key] not in allowed:
                raise Refused("%s is %s, not %r" % (key, " or ".join(allowed), change[key]))
            new[key] = change[key]
    if {"launchers", "default", "open-with"} & set(change):
        new.update(change_launchers(stored, change))
    if "zones" in change:
        given = {z: {} if v is None else v for z, v in change["zones"].items()}
        zone_styles(ws, given)                      # each colour and icon by name; a zone that is not here changes nothing
        kept = laid(stored.get("zones"), {z: ({k: (x or None) for k, x in v.items()} if isinstance(v, dict) else None) for z, v in change["zones"].items()})
        new["zones"] = {z: v for z, v in kept.items() if v or z not in given}
    if "graph" in change:
        graph_styles(change["graph"])
        new["graph"] = laid(stored.get("graph"), {k: v or None for k, v in change["graph"].items()})
    if "channels" in change:
        kept = stored.get("channels") if isinstance(stored.get("channels"), dict) else {}
        try:
            channels_lib().clean({c: {k: v for k, v in g.items() if v is not None} if isinstance(g, dict) else g for c, g in change["channels"].items()}, kept)
        except ValueError as e:
            raise Refused(str(e))
        new["channels"] = laid(kept, change["channels"])
    if "notifications" in change:
        new["notifications"] = change_notifications(ws, stored.get("notifications"), change["notifications"])
    if "memory" in change:
        new["memory"] = change_memory(ws, stored.get("memory"), change["memory"])
    if "desk-agent" in change:                      # first: a desk that refuses leaves every other choice unsaved
        agent = change["desk-agent"] or DESK_AGENTS[0]
        if agent not in DESK_AGENTS:
            raise Refused("a cmux tab starts %s, not %r" % (" or ".join(DESK_AGENTS), agent))
        run_desk(ws, "agent", agent, timeout=20)
    drop = [k for k in drop if k not in new]
    if new or drop:
        try:
            keep.save_rows(ws, new, drop)
        except (ValueError, keep.NoAccessor) as e:
            raise Refused(str(e))
    if "zones" in new:
        colour = lambda zones, z: zones.get(z, {}).get("color") if isinstance(zones, dict) and isinstance(zones.get(z), dict) else None
        changed = sorted(z for z in change["zones"] if colour(stored.get("zones"), z) != colour(new["zones"], z))
        if changed:
            recolour(ws, changed)
    return "Settings saved"


def save_settings(ws: Path, req: dict) -> str:
    """Settings, kept in one file so every viewer of the page agrees, and the
    cmux desk with them: {"launchers": {"note": true, "cmux": false, …},
    "default": "note", "zones": {"Work": {"color": "Teal", "icon": "briefcase"}}}.
    {"change": {"notifications": {"tell": {"finished": false}}}} is one row alone: see save_change(). What follows is the form an
    older app sends, a whole section at a time.
    "open-with", "note" or "finder", goes beside the launchers: Settings' *Open with* (0.99.0), where "default" is *Resume in*.
    They go in the workspace's own settings file, through garrick_lib's
    accessor (prefs.py), so they are committed with the workspace and nothing
    here knows where the file is. A request carries the launchers, the zones
    or both, and what it leaves out stays as saved. Every known way is
    written, on or off; status.py reads the same choices when it builds the
    page. A way it does not list is on, as on the page. Settings › Home:
    {"graph": {"project": "Teal"}}, Settings › Graph colours (#291).
    {"ask": false}, Settings › Menu bar › Answer in the Ask box (on unless saved off).
    {"channels": {"telegram": {"autonomy": "act"}}}, Settings › Channels (#571): tier, effort and autonomy of Ask and
    of Telegram; Full is refused for Telegram.
    {"graph-place": "overview"} or "window", where the Mac app draws Explore's graph: a card on the Overview, or the Explore window only
    (Settings › Look › The graph); any other value is refused, and prefs.py keeps it beside the other choices.
    {"tidy": "auto"} or "ask": whether Garrick tidies what is only untidy by itself, by day and in the nightly run (Settings › Older pages).
    {"desk-agent": "claude"} or "codex", which assistant a cmux tab starts,
    is the cmux extra's own setting: the desk writes it in System/desk.json
    (#279), and it is refused without the extra and cmux."""
    if not settings_file_reads(ws):     # in every form, an older app's whole section too: a save would write over what may be mended by hand
        raise Refused("your settings file cannot be read, so nothing was changed")
    if "change" in req:                 # one row of Settings, and nothing beside it (#1072)
        return save_change(ws, req)
    if "home" in req:                   # Settings has no Home choice any more (#503): the app opens on the full page, and a stored value is ignored
        raise Refused("there is no home to choose: Garrick opens on the full page")
    if not {"launchers", "zones", "graph", "notifications", "memory", "desk-agent",
            "release-notice", "release-notice-every", "ask", "channels", "usage-counts", "graph-place", "tidy"} & set(req):
        raise Refused("nothing to save")
    if "tidy" in req and req["tidy"] not in prefs().TIDY_CHOICES:
        raise Refused("Garrick tidies by itself (auto) or asks (ask), not %r" % (req["tidy"],))
    if "graph-place" in req and req["graph-place"] not in prefs().GRAPH_PLACES:
        raise Refused("the graph is on the Overview (overview) or in its own window (window), not %r" % (req["graph-place"],))
    if "desk-agent" in req and req["desk-agent"] not in DESK_AGENTS:
        raise Refused("a cmux tab starts %s, not %r" % (" or ".join(DESK_AGENTS), req["desk-agent"]))
    if "open-with" in req and "launchers" not in req:
        raise Refused("Open with is saved with the list of ways to open a thread")
    new = {}
    if "ask" in req:
        if not isinstance(req["ask"], bool):
            raise Refused("Ask is on or off")
        new["ask"] = req["ask"]
    place = req.get("graph-place")      # Settings › Look › The graph (0.91.0): kept beside the other choices, by prefs.py
    if "usage-counts" in req:           # Settings › About Garrick: whether the App counts which cards are opened (#651)
        if not isinstance(req["usage-counts"], bool):
            raise Refused("counting which cards are opened is on or off")
        new["usage-counts"] = req["usage-counts"]
    if "channels" in req:               # Settings › Channels (#571): each channel's tier, effort and autonomy
        try:
            kept = prefs().read(ws).get("channels")
            merged = dict(kept) if isinstance(kept, dict) else {}
            merged.update(channels_lib().clean(req["channels"], merged))
        except ValueError as e:
            raise Refused(str(e))
        new["channels"] = merged
    if "release-notice" in req:
        if not isinstance(req["release-notice"], bool):
            raise Refused("the check for a newer Garrick is on or off")
        new["release-notice"] = req["release-notice"]
    if "release-notice-every" in req:
        days = req["release-notice-every"]
        if not (isinstance(days, int) and not isinstance(days, bool) and days in RELEASE_CADENCES):
            raise Refused("the check for a newer Garrick runs every %s days" % " or ".join(str(d) for d in RELEASE_CADENCES))
        new["release-notice-every"] = days
    if "launchers" in req:
        on, default = req.get("launchers"), req.get("default", "note")
        if not isinstance(on, list) or not all(isinstance(k, str) for k in on) or len(set(on)) != len(on):
            raise Refused("not a list of ways to open a thread")
        unknown = [k for k in on if k not in LAUNCHERS]
        if unknown:
            raise Refused("no way to open a thread called %s" % ", ".join(repr(k) for k in unknown))
        if default not in LAUNCHERS:
            raise Refused("no way to open a thread called %r" % (default,))
        if default == "preview":
            raise Refused("Preview reads a note and opens nothing, so it cannot be what clicking a thread does")
        if default != "note" and default not in on:
            raise Refused("the default must be one of the ways switched on")
        new.update({"launchers": {k: k in on for k in LAUNCHERS}, "default": default})     # beside what the request carries too (#838)
        if "open-with" in req:
            shows = req["open-with"]
            if shows not in ("note", "finder"):
                raise Refused("Open shows the note or the folder in Finder, not %r" % (shows,))
            if shows != "note" and shows not in on:
                raise Refused("Open with must be one of the ways switched on")
            new["open-with"] = shows
    if "zones" in req:
        new["zones"] = zone_styles(ws, req["zones"])
    if "graph" in req:
        new["graph"] = graph_styles(req["graph"])
    if "notifications" in req:
        notify = notifications_lib(ws)
        if notify is None or not hasattr(notify, "TELL"):
            raise Refused("cannot find System/tools/notifications.py, or it is older than this page; update Garrick")
        try:
            new["notifications"] = notify.clean(req["notifications"])
            if callable(getattr(notify, "with_phone", None)):
                new["notifications"] = notify.with_phone(ws, new["notifications"])      # the phone choice has its own verb (#966)
        except ValueError as e:
            raise Refused(str(e))
    if "memory" in req:
        if fade_lib(ws) is None:
            raise Refused("cannot find System/tools/fade.py; update Garrick")
        new["memory"] = clean_memory(req["memory"])
    keep = prefs()
    keep.migrate(ws)             # a choice an older Garrick left in System/generated/ comes first
    saved = keep.read(ws)
    # A running older app can still save the other memory choices.
    if "memory" in new and "related" not in new["memory"]:
        memory = saved.get("memory")
        if isinstance(memory, dict) and "related" in memory:
            new["memory"]["related"] = memory["related"] is True
    if "memory" in new and not settings_file_reads(ws):
        new["memory"].pop("related", None)      # an unreadable file reads off; that is no choice to keep
    if "tidy" in req:                   # Settings › Older pages › Tidy small things by itself (#970)
        try:
            keep.save_tidy(ws, req["tidy"])
        except (ValueError, keep.NoAccessor) as e:
            raise Refused(str(e))
    was = saved.get("zones")
    before = was if isinstance(was, dict) else {}
    if "desk-agent" in req:             # first: a desk that refuses leaves every other choice unsaved
        run_desk(ws, "agent", req["desk-agent"], timeout=20)
    if new:
        try:
            keep.save(ws, new)
        except ValueError as e:         # a garrick_lib older than the choice: "not a kept choice: home"
            raise Refused("%s; update Garrick to keep it" % e)
    if place is not None:
        try:
            prefs().save_graph_place(ws, place)
        except (ValueError, prefs().NoAccessor) as e:
            raise Refused(str(e))
    if "zones" in new:
        colour = lambda zones, z: zones.get(z, {}).get("color") if isinstance(zones.get(z), dict) else None
        changed = sorted(z for z in set(before) | set(new["zones"]) if colour(before, z) != colour(new["zones"], z))
        if changed:
            recolour(ws, changed)
    return "Settings saved"


# ---- Settings: this computer's role and the read guard (#621) ---------------------------------------------------------
# Two actions only the app's bridge sends. Each says what it did in one sentence, and when it could not, one sentence
# that names its row of FAILURES, with the tool's own words under Details (#511).
ROLE_WORDS = {"solo": "One computer", "server": "Home server", "roaming": "Laptop copy"}
MACHINE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,39}")
TOOL_PATTERN = re.compile(r"[A-Za-z0-9_.*?-]{1,100}")        # a tool name or a pattern for one: never a path or a space
GUARD_MODES = ("off", "warn", "enforce")
GUARD_CROSS = ("deny", "ask")
GUARD_KEYS = {"warn": "warn", "enforce": "enforce", "off": "warn"}      # Off is no registration, and the mode stays warn
MAX_PATTERNS = 200


def fails(code: str, text: str):
    """A refusal that names its row of FAILURES: the plain sentence and its one next step come from the table, and `text`,
    the tool's own words, goes under Details."""
    e = Refused(text)
    e.reply = {"failure": code}
    return e


def hand_off_failure(e, row: str = "handoff"):
    """A hand-off that did not happen (handoff.py), as the row of FAILURES it is: the desktop app may well have opened
    after a timeout, so that row offers Refresh, never a second try; a Mac that does not allow local sessions has its
    own sentence. Any other hand-off failure is `row`. The tool's words go under Details."""
    H = handoff()
    if isinstance(e, H.TimedOut):
        return fails("handoff-late", str(e))
    if isinstance(e, H.LocalOff):
        return fails("handoff-off", str(e))
    return fails(row, str(e))


def machine_lib(ws: Path):
    """System/tools/machine.py, found as outbox.py finds it: the workspace's, else the one beside this folder, else a clone's."""
    box = outbox_lib()
    return box._machine(ws) if box is not None else None


REMOTE_ACTIONS = ("enable", "pause", "resume", "off", "pair", "zone", "revoke", "rename", "sessions", "sessions-end", "switch")
REMOTE_READS = ("waiting",)       # asks for the panel as it is now, and changes nothing: opening Settings › Remote access reads the waiting sign-ins again (#827)
REMOTE_NOT_INSTALLED = "Remote access is not installed."


def remote_module(ws: Path):
    """System/remote/settings_actions.py of the remote access extra, loaded from this workspace by its path; None when it is
    not there. A link is followed only where it stays inside the workspace's own System/remote folder."""
    folder = ws / "System" / "remote"
    path = folder / "settings_actions.py"
    try:
        real = path.resolve()
        if not path.is_file() or not str(real).startswith(str(folder.resolve()) + os.sep):
            return None
        spec = importlib.util.spec_from_file_location("garrick_remote_settings_actions_%x" % abs(hash(str(real))), str(real))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod if callable(getattr(mod, "run", None)) else None
    except Exception:
        return None


def remote_view(ws: Path, mod=None):
    """What Settings › Remote access shows now, read again after an action (#822): the extra's own view, or None where the extra has none, does
    not read, or is not installed. The panel draws it in place, so it never keeps a step or a refusal from before the action."""
    try:
        mod = mod or remote_module(ws)
        read = getattr(mod, "view", None) if mod is not None else None
        got = read(ws) if callable(read) else None
        return got if isinstance(got, dict) and got.get("installed") is not False else None
    except Exception:
        return None


# An approval of a session that Garrick drives (#1018), in the Ask window: what waits now, and the owner's yes or no to one of them. The app reads the
# first every few seconds while that window is open, so it is no line of the log; both are the page's alone, as every action of the verb is.
REMOTE_APPROVALS = ("approvals", "approval")


def session_approvals(ws: Path, req: dict) -> dict:
    """`approvals` says what waits and, for the one the window names as on show, how it ended when it waits no more; `approval` answers one: {session, approval, digest, on}. `digest` names the exact action that the window showed, so
    a yes can release no other. hold.py keeps the rules; nothing runs here."""
    if str(HERE) not in sys.path:
        sys.path.insert(0, str(HERE))
    import hold
    ids = [req.get(k) for k in ("session", "approval", "digest")]
    whole = all(isinstance(v, str) and re.fullmatch(r"[0-9a-f]{8,64}", v) for v in ids)
    if req.get("action") == "approvals":
        out = {"say": "", "approvals": hold.approvals(ws)}
        if whole and ids[1] not in [r["approval"] for r in out["approvals"]]:
            out["ended"] = {"approval": ids[1], "say": hold.approval_outcome(ws, *ids)}
        return out
    if not whole or not isinstance(req.get("on"), bool):
        raise Refused("That is no answer to a question that waits.")
    say = hold.answer_approval(ws, *ids, req["on"], "mac")
    return {"say": say, "approvals": hold.approvals(ws)}


def remote_access(ws: Path, req: dict) -> dict:
    """Settings › Remote access: one of enable, pause, resume, off, pair, zone, revoke, rename, sessions, sessions-end, switch, done by the extra's own
    settings_actions.run(ws, req) -> dict. Only the app's bridge sends it (PAGE_ONLY), so no remote caller, session or
    ask box turns remote access on, widens a grant's reach or reads a pairing code. Without the extra it refuses.
    The reply carries `remote_view`, the panel read again after the action, a refusal's too."""
    action = req.get("action")
    if action in REMOTE_APPROVALS:
        return session_approvals(ws, req)
    if not isinstance(action, str) or action not in REMOTE_ACTIONS + REMOTE_READS:
        raise Refused("Remote access does not know that action.")
    mod = remote_module(ws)
    if mod is None:
        raise Refused(REMOTE_NOT_INSTALLED)
    if action in REMOTE_READS:
        fresh = remote_view(ws, mod)
        if fresh is None:
            raise Refused("Remote access gave no answer.")
        opened = getattr(mod, "opened", None)          # an extra of before 0.109.0 has none
        if callable(opened):
            opened(ws)
        return {"say": "The waiting sign-ins are up to date.", "remote_view": fresh}
    try:
        got = mod.run(ws, dict(req))
    except Refused:
        raise
    except Exception as e:
        raise refused_with_view(ws, mod, "Remote access could not do that: %s." % type(e).__name__)
    if not isinstance(got, dict) or not isinstance(got.get("say"), str):
        raise refused_with_view(ws, mod, "Remote access gave no answer.")
    if got.get("ok") is False:
        raise refused_with_view(ws, mod, got["say"])
    out = {k: v for k, v in got.items() if k != "ok"}
    fresh = remote_view(ws, mod)
    if fresh is not None:
        out["remote_view"] = fresh
    return out


def refused_with_view(ws: Path, mod, say: str) -> Refused:
    err = Refused(say)
    fresh = remote_view(ws, mod)
    if fresh is not None:
        err.reply = {"remote_view": fresh}
    return err


ROAMING_WHILE_SERVING = "Turn remote access off first. A laptop copy cannot serve it."


def set_machine_role(ws: Path, req: dict) -> dict:
    """Settings › This machine: write the role of this computer, as `machine.py set` does, no more. `role` is one of
    solo, server, roaming; `name` is this computer's name and `server` the home server's, both optional except that a
    laptop copy needs the server's. What an earlier file named is kept: its peers, its workspace path, and its name when the
    dialog sends none. Nothing leaves this computer, and no file
    in the workspace changes."""
    mod = machine_lib(ws)
    role, name, server = req.get("role"), req.get("name") or "", req.get("server") or ""
    if not isinstance(role, str) or role not in ROLE_WORDS:
        raise fails("role-name", "the role is %s" % ", ".join("%s (%s)" % (k, v) for k, v in ROLE_WORDS.items()))
    for value in (name, server):
        if not isinstance(value, str) or (value.strip() and not MACHINE_NAME.fullmatch(value.strip())):
            raise fails("role-name", "%r is not a name this machine can use" % (value,))
    name, server = name.strip(), server.strip()
    if role == "roaming" and not server:
        raise fails("role-server", "a laptop copy needs the home server's name, and none was given")
    if role != "roaming":
        server = ""                     # only a laptop copy has a server to name
    if mod is None or not callable(getattr(mod, "write", None)):
        raise fails("role-tool", "System/tools/machine.py is not there, or is older than this page")
    if role == "roaming":
        remote = remote_module(ws)
        view = remote_view(ws, remote) if remote is not None else None
        if isinstance(view, dict) and view.get("status") in ("on", "paused"):
            err = refused_with_view(ws, remote, ROAMING_WHILE_SERVING)      # a laptop copy cannot serve: nothing is written, the service is not touched (#826)
            err.reply = dict(getattr(err, "reply", None) or {}, failure="role-remote")        # its own row: the line a person sees is the sentence (#830)
            raise err
    try:
        kept = mod.read()
        where = mod.write(role, name or kept.get("name") or "", server, kept.get("workspace") or "", kept.get("peers") or [])
    except OSError as e:
        raise fails("role-write", "%s: %s" % (type(e).__name__, e))
    except ValueError as e:
        raise fails("role-name", str(e))
    say = {"solo": "This computer is now one computer.", "server": "This computer is now the home server.",
           "roaming": "This computer is now a laptop copy of %s." % server}[role]
    out = {"say": say, "logged": "%s (%s)" % (say, where)}
    fresh = remote_view(ws)             # the role decides whether remote access may be turned on: the open panel is read again (#822)
    if fresh is not None:
        out["remote_view"] = fresh
    return out


def guard_hooks():
    """read_guard.py from where Garrick keeps it: `extras/hooks/` in a clone, or beside a Garrick hook the assistants'
    settings already point at (`settings_guard.hook_folders()`). It is the one `read_guard.py --check` reports on and the
    one that writes the registration. (None, None) when no copy is found: the workspace carries none of its own."""
    spec = importlib.util.spec_from_file_location("garrick_settings_guard", str(HERE / "settings_guard.py"))
    try:
        found = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(found)
        folders = found.hook_folders()
    except Exception:
        return None, None
    for folder in folders:
        try:
            return found.load_hook(folder, "garrick_read_guard_register")
        except Exception:
            continue
    return None, None


def guard_version_differs() -> bool:
    """True when a folder the assistants' settings name holds both hook files, and they are another version's. Fails closed:
    anything unreadable is False, so the plainer guard-file sentence stands."""
    spec = importlib.util.spec_from_file_location("garrick_settings_guard", str(HERE / "settings_guard.py"))
    try:
        found = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(found)
        return bool(found.other_version())
    except Exception:
        return False


def guard_named() -> list:
    """Each Garrick hook path the assistants' settings name, with the reason Settings gave it, as [{"path", "reason"}]: the
    path as the settings write it, the home folder as `~`, the reason one of four fixed phrases (#672). Fails closed: anything
    unreadable is an empty list."""
    spec = importlib.util.spec_from_file_location("garrick_settings_guard", str(HERE / "settings_guard.py"))
    try:
        found = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(found)
        return [{"path": path, "reason": reason} for path, reason in found.named_hooks()]
    except Exception:
        return []


def guard_refusal(code: str, text: str):
    """`fails(code, text)` with what Settings found added to Show why, one path with its reason each, and the same list in the
    reply as `hooks`, for a page that draws it. Without a hook path in the settings, Show why says so."""
    named = guard_named()
    said = "; ".join("%s (%s)" % (h["path"], h["reason"]) for h in named) or "no Garrick hook file"
    e = fails(code, "%s. The assistants' settings name: %s" % (text, said))
    e.reply["hooks"] = named
    return e


def clean_patterns(value, what: str, needs_one: bool = False) -> list:
    """A list of tool name patterns as the page sends it: each a tool name or a pattern for one, none empty, none with a
    path separator or a space, none that is only wildcards, no repeat, not many. `needs_one` refuses an empty list: the mail
    and calendar tools with none would switch the filter off with the guard still On. Refused whole when one is not."""
    if not isinstance(value, list) or len(value) > MAX_PATTERNS or (needs_one and not value):
        raise fails("guard-value", "%s is a list of at most %d tool names%s" % (what, MAX_PATTERNS, ", and not empty" if needs_one else ""))
    out = []
    for item in value:
        item = item.strip() if isinstance(item, str) else item
        if not isinstance(item, str) or not TOOL_PATTERN.fullmatch(item) or ".." in item or not item.strip("*?"):
            raise fails("guard-value", "%r is not a tool name or a pattern for one" % (item,))
        if item.lower() not in [x.lower() for x in out]:
            out.append(item)
    return out


def set_read_guard(ws: Path, req: dict) -> dict:
    """Settings › Walls › Read guard. `mode`: `off` takes the hook out of each assistant's settings and leaves the mode on
    `warn`; `warn` (Watch) and `enforce` (On) put it in, the way extras/hooks/README.md says, and set the mode. `cross`
    is `deny` (Refuse) or `ask` (Ask me). `tools` and `skip` are the two lists of tool name patterns. The settings go in
    System/garrick-settings.json through the page's own save (prefs). A registration is confirmed by `read_guard.py --check`
    before it is called done; anything less is a refusal, and nothing shows as saved."""
    new = {}
    mode = req.get("mode")
    if mode is not None and mode not in GUARD_MODES:
        raise fails("guard-value", "the read guard is off, watch or on, not %r" % (mode,))
    if "cross" in req:
        if req["cross"] not in GUARD_CROSS:
            raise fails("guard-value", "across a wall is refuse or ask me, not %r" % (req["cross"],))
        new["read-guard-cross-zone"] = req["cross"]
    if "tools" in req:
        new["connector-tools"] = clean_patterns(req["tools"], "the mail and calendar tools", needs_one=True)
    if "skip" in req:
        new["connector-tools-skip"] = clean_patterns(req["skip"], "the tools with nothing to check")
    if mode is None and not new:
        raise Refused("nothing to save")
    if not settings_file_reads(ws):
        raise Refused("your settings file cannot be read, so nothing was changed")
    keep = prefs()
    registered = None
    if mode is not None:
        guard, src = guard_hooks()
        if guard is None:
            if guard_version_differs():
                raise guard_refusal("guard-version", "the hook files the assistants' settings name are not this release's: the Garrick download you keep is another version")
            raise guard_refusal("guard-file", "no copy of read_guard.py was found: the Garrick you keep is not where any assistant's settings point")
        home = str(Path.home())
        try:
            guard.register(str(src), home, install=mode != "off")
        except guard.RegisterError as e:
            raise fails({"none": "guard-assistant", "script": "guard-file", "read": "guard-read", "write": "guard-write"}.get(
                e.kind, "guard-write"), str(e))
        lines, _ = guard.check_lines(home)
        registered = all("is registered" in l for l in lines) if mode != "off" else not any("is registered" in l for l in lines)
        if not lines or not registered:
            raise fails("guard-check", "read_guard.py --check says: %s" % " ".join(lines or ["no assistant found."]))
        new["read-guard"] = GUARD_KEYS[mode]
        if mode == "enforce" and "connector-tools" not in new:
            known = known_mail_patterns(ws)
            if known:
                new["connector-tools"] = known
    try:
        keep.migrate(ws)
        keep.save(ws, new)
    except (OSError, ValueError, keep.NoAccessor) as e:
        raise fails("guard-save", "%s: %s" % (type(e).__name__, e))
    bits = []
    if mode is not None:
        try:
            guard_settings().note_on(Path(keep.lib(ws).read_guard_dir()), mode == "enforce")
        except Exception:
            pass                    # only the count under What was stopped reads it
        bits.append({"off": "Zones are not kept apart when reading.", "warn": "On trial: nothing is stopped yet.",
                     "enforce": "Zones are kept apart when reading."}[mode])
    if "read-guard-cross-zone" in new:
        bits.append("Garrick asks you before a read across a wall." if new["read-guard-cross-zone"] == "ask" else "Every read across a wall is stopped.")
    if "tools" in req:
        bits.append("The mail and calendar tools list is saved.")
    if "connector-tools-skip" in new:
        bits.append("The list of tools with nothing to check is saved.")
    return {"say": " ".join(bits), "logged": " ".join(bits)}


def known_mail_patterns(ws: Path):
    """The list of mail, calendar and chat tools with the services Garrick knows added (#1070), for the moment the check is turned On, or
    None when there is nothing to add. A service the user set to be left alone stays so, and no pattern is taken away."""
    keep = prefs()
    lib = keep.lib(ws)
    try:
        sg = guard_settings()
        known = sg.known_services(ws)
        tools, skip = list(lib.connector_patterns(ws)), list(lib.connector_skips(ws))
        have = {p.lower() for p in tools + skip}
        left = {known.plain(lib.service_name(p)) for p in skip}
        add = [p for name in known.checked() if known.plain(name) not in left
               and not lib.tool_matches(tools + skip, "mcp__%s__x" % "_".join(name.split())) for p in sg.service_patterns(name) if p.lower() not in have]
    except Exception:
        return None
    return tools + add if add else None


def guard_settings():
    """settings_guard.py, beside this file: the lines of Connected services and what a choice does to the two lists."""
    spec = importlib.util.spec_from_file_location("garrick_settings_guard", str(HERE / "settings_guard.py"))
    found = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(found)
    return found


def set_connected_service(ws: Path, req: dict) -> dict:
    """Settings › Walls › Connected services (#683): `service`, a plain name, takes `choice`, `check` (Check it) or `leave`
    (Leave it). The page sends no pattern: this writes them, `mcp__<Service>__*` and `mcp__claude_ai_<Service>__*` for a service that has none, and moves a line's
    own patterns, a hand-written one too, to the list chosen. `add` is *Add a service*: it refuses a name a pattern cannot be
    built from, or would match every tool, and one whose pattern is already on the other list. The two lists are checked as
    the read-guard verb checks them, and saved in the settings file through the page's own save (prefs). Nothing else changes."""
    add = req.get("add", False)
    if not isinstance(add, bool):
        raise fails("guard-value", "add is true or false, not %r" % (add,))
    if not isinstance(req.get("service"), str) or len(req["service"]) > 100:
        raise fails("guard-value", "a connected service is given by its name")
    if not settings_file_reads(ws):
        raise Refused("your settings file cannot be read, so nothing was changed")
    keep = prefs()
    lib = keep.lib(ws)

    def too_old(why: str):
        """A Garrick older than its page: no write failed, so it is never `guard-save` (review C2)."""
        return fails("guard-old", why) if "guard-old" in FAILURE_CODES else Refused("%s; update Garrick" % why)
    if lib is None or not callable(getattr(lib, "service_name", None)):
        raise too_old("this workspace's garrick_lib names no connected service")
    try:
        sg = guard_settings()
    except Exception as e:
        raise too_old("settings_guard.py did not load: %s" % type(e).__name__)
    try:
        tools, skip = list(lib.connector_patterns(ws)), list(lib.connector_skips(ws))
        new_tools, new_skip = sg.service_choice(tools, skip, sg.seen_tools(lib), req["service"], req.get("choice"), add,
                                                lib.service_name, lib.tool_matches)
    except sg.ServiceRefused as e:                      # its own row; the refusal's sentence is what Show why shows (review C2)
        raise fails("guard-service", str(e))
    new = {"connector-tools": clean_patterns(new_tools, "the mail and calendar tools", needs_one=True),
           "connector-tools-skip": clean_patterns(new_skip, "the tools with nothing to check")}
    if new["connector-tools"] == tools and new["connector-tools-skip"] == skip:
        return {"say": "Nothing changed.", "logged": "Connected services: nothing changed."}
    try:
        keep.migrate(ws)
        keep.save(ws, new)
    except (OSError, ValueError, keep.NoAccessor) as e:
        raise fails("guard-save", "%s: %s" % (type(e).__name__, e))
    name = " ".join(req["service"].split()) or sg.EVERY_SERVICE
    name = "Every service" if name == sg.EVERY_SERVICE else name
    said = "%s is now checked against the walls." % name if req["choice"] == "check" else "%s is not checked." % name
    return {"say": said, "logged": "Connected services: %s" % said}


ANSWER_WORDS = {"faster": "Faster", "balanced": "Balanced", "fuller": "Fuller"}


def set_channel_answers(ws: Path, req: dict) -> str:
    """Settings › Ask and Telegram › Answers (#683): `channel`, `ask` or `telegram`, takes `answers`, `faster`, `balanced` or
    `fuller`, saved as the tier and effort channels.ANSWERS gives it, through the same check and save as Settings' channels.
    The channel's autonomy stays as kept. Custom is no choice to send: it is only what another stored pair shows as.
    `away`, on or off and for `telegram` alone (#966), is Settings › Notifications › Tell my phone: see set_phone_notice()."""
    if not settings_file_reads(ws):
        raise Refused("your settings file cannot be read, so nothing was changed")
    if "away" in req:
        return set_phone_notice(ws, req)
    lib = channels_lib()
    channel, answers = req.get("channel"), req.get("answers")
    if channel not in lib.CHANNELS:
        raise Refused("there is no channel called %r" % (channel,))
    if answers not in lib.ANSWERS:
        raise Refused("answers are %s, not %r" % (", ".join(ANSWER_WORDS[k] for k in lib.ANSWERS), answers))
    tier, effort = lib.ANSWERS[answers]
    try:
        kept = prefs().read(ws).get("channels")
        merged = dict(kept) if isinstance(kept, dict) else {}
        # the autonomy the channel runs at now goes with it, so a stored value that reads as Read is kept at Read, never raised
        autonomy = lib.settings(ws)[channel]["autonomy"]
        clean = lib.clean({channel: {"tier": tier, "effort": effort, "autonomy": autonomy}}, merged)[channel]
        mine = merged.get(channel) if isinstance(merged.get(channel), dict) else {}
        if "autonomy" not in mine:                  # never chosen: it stays Garrick's default, and is not written (#1072)
            clean.pop("autonomy")
        merged[channel] = clean
    except ValueError as e:
        raise Refused(str(e))
    keep = prefs()
    keep.migrate(ws)
    try:
        keep.save(ws, {"channels": merged})
    except ValueError as e:
        raise Refused("%s; update Garrick to keep it" % e)
    return "Answers for %s: %s" % ("Ask" if channel == "ask" else "Telegram", ANSWER_WORDS[answers])


def set_phone_notice(ws: Path, req: dict) -> str:
    """Whether a session that waits sends one Telegram message when nobody is at the Mac (#966). It leaves this computer, so
    it is the app's alone (PAGE_ONLY): `settings`, which a session may send, refuses it. On only with a chat paired."""
    if req.get("channel") != "telegram" or not isinstance(req["away"], bool) or "answers" in req:
        raise Refused("telling your phone is on or off, for Telegram")
    notify = notifications_lib(ws)
    if notify is None or not callable(getattr(notify, "set_phone", None)):
        raise Refused("cannot find System/tools/notifications.py, or it is older than this page; update Garrick")
    if req["away"]:
        try:
            spec = importlib.util.spec_from_file_location("garrick_phone_delivery", str(Path(__file__).resolve().parent / "telegram_delivery.py"))
            delivery = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(delivery)
            paired = delivery.pairing(ws)
        except Exception:
            paired = None
        if paired is None:
            raise Refused("No Telegram chat is paired with this workspace. Pair one first.")
    keep = prefs()
    keep.migrate(ws)
    try:
        notify.set_phone(ws, req["away"])
    except (OSError, ValueError) as e:
        raise Refused("%s; update Garrick to keep it" % e)
    return "Garrick messages your phone when you are away." if req["away"] else "Garrick does not message your phone."


_CHANNELS = None


def channels_lib():
    """channels.py, beside this file: the choices a channel may be given, and the check of them."""
    global _CHANNELS
    if _CHANNELS is None:
        spec = importlib.util.spec_from_file_location("garrick_channels", str(HERE / "channels.py"))
        _CHANNELS = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(_CHANNELS)
    return _CHANNELS


def zone_styles(ws: Path, given) -> dict:
    """Settings › Zones as the page sends it, every zone it lists with what
    was chosen: {"Work": {"color": "Teal", "icon": "briefcase"}, "Personal": {}}.
    A zone no longer in the workspace, from a page built before it was
    renamed, is left out; so is a zone with neither, which looks as it did."""
    if not isinstance(given, dict):
        raise Refused("not a colour and an icon for each zone")
    out = {}
    for zone, style in given.items():
        if not isinstance(style, dict) or set(style) - {"color", "icon"}:
            raise Refused("not a colour and an icon for %s" % zone)
        colour, icon = style.get("color") or "", style.get("icon") or ""
        if colour not in ZONE_COLOURS + ("",):
            raise Refused("no colour called %r" % (colour,))
        if icon not in ZONE_ICONS + ("",):
            raise Refused("no icon called %r" % (icon,))
        try:
            zone_dir(ws, zone)
        except Refused:
            continue
        chosen = {k: v for k, v in (("color", colour), ("icon", icon)) if v}
        if chosen:
            out[zone] = chosen
    return out


def graph_styles(given) -> dict:
    """Settings › Graph colours as the page sends it, every kind it lists
    with its colour: {"project": "Teal", "thread": ""}. A kind on its default,
    "" or left out, is not kept. An unknown kind or colour is refused, and so
    is a colour a ring on the graph uses."""
    if not isinstance(given, dict):
        raise Refused("not a colour for each kind of note")
    out = {}
    for kind, colour in given.items():
        if not isinstance(kind, str) or not (kind in GRAPH_KINDS or GRAPH_FOUND.fullmatch(kind) and kind == kind.lower()):
            raise Refused("no kind of note called %r" % (kind,))
        if colour in ("", None):
            continue
        if colour not in ZONE_COLOURS:
            raise Refused("no colour called %r" % (colour,))
        if colour in GRAPH_OFF:
            raise Refused("%s marks a late next action on the graph, so no kind of note takes it" % colour)
        out[kind] = colour
    return out


def recolour(ws: Path, zones) -> None:
    """Best effort: the cmux workspace of each zone whose colour changed takes
    the new one, or loses it. Without the cmux extra, without cmux or with it
    not running, nothing happens, and a tab takes its colour when the desk
    next opens one."""
    try:
        run_desk(ws, "colour", "--", *zones, timeout=20)
    except (Refused, OSError):
        pass


# ---- cmux tabs: open and close -------------------------------
# Only with the cmux extra (extras/cmux, beside this folder) and cmux installed.
# Each runs that extra's desk.py, which reads cmux's socket password itself.
#   {"verb": "open", "zone", "project", "thread"?}  a tab in that folder, started on "open …"
#   {"verb": "open", "folder", "prompt"}  the same by the folder's full path, for the app's
#                          own rows and Ask; or the workspace root, started on the prompt,
#                          for Process the Inbox and the words typed in the panel's field
#   {"verb": "open", "folder", "files"}  a project or thread by its folder, with the files clicked
#                          in Finder (#1055), by their paths inside it: the tab's words name them
#   {"verb": "close", "zone", "project", "thread"?} its tabs; refused while one is mid-turn
CMUX_VERBS = ("open", "close")
CMUX_EXTRA = Path(__file__).resolve().parent.parent / "cmux"
PROMPT_MAX = 2000


def cmux_desk() -> Path:
    desk = CMUX_EXTRA / "desk.py"
    if not (desk.is_file() and (CMUX_EXTRA / "cmuxlib.py").is_file()):
        raise Refused("tabs need the cmux extra, extras/cmux, beside the status page")
    spec = importlib.util.spec_from_file_location("garrick_cmuxlib", str(CMUX_EXTRA / "cmuxlib.py"))
    cx = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cx)
    if not cx.installed():
        raise Refused("cmux is not installed here")
    return desk


def run_desk(ws: Path, *args, timeout: int = 60, env: Optional[dict] = None) -> str:
    try:
        done = subprocess.run([sys.executable, str(cmux_desk()), "--workspace", str(ws)] + list(args),
                              capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL,
                              env=dict(os.environ, **env) if env else None)
    except subprocess.TimeoutExpired:
        raise Refused("cmux did not answer in time")
    out = (done.stdout if done.returncode == 0 else done.stderr or done.stdout).strip().splitlines()
    if done.returncode:
        said = out[-1].replace("desk: ", "", 1) if out else "desk failed"
        code = cmux_refusal(out)
        if code:
            raise fails(code, said)
        e = Refused(said)
        e.prompt = prompt_refusal(out)
        raise e
    return "\n".join(out)


def cmux_refusal(lines):
    """The row of FAILURES a desk's failure is when cmux did not let it in (#901), or None. The desk says so on a line of its own, before its sentence
    (extras/cmux/desk.py, main). The sentence is never read for it, since it may quote a name. An older extra says no such line: the fallback row, as before."""
    said = re.fullmatch(r"desk-refusal: (closed|password|password-file)", lines[-2]) if len(lines) > 1 else None
    return "cmux-" + said.group(1) if said else None


def prompt_refusal(lines):
    """What a failed desk says became of a prompt for a tab already open, on the same line of its own (desk.py's DeskError), or None."""
    said = re.fullmatch(r"desk-refusal: (busy|question|draft|unreadable|long|unsent|unsure)", lines[-2]) if len(lines) > 1 else None
    return said.group(1) if said else None


def cmux_folder(ws: Path, req: dict) -> tuple:
    """The project's or thread's folder, and the name to say for it."""
    zone = zone_dir(ws, req.get("zone"))
    names = [req.get("project")] + ([req["thread"]] if req.get("thread") not in (None, "", "-") else [])
    if any(not isinstance(n, str) or not n or n.startswith((".", "_")) or "/" in n or n in ("..", "Threads")
           for n in names):
        raise Refused("not a project or thread")
    folder = zone / names[0] if len(names) == 1 else zone / names[0] / "Threads" / names[1]
    if not (folder / (folder.name + ".md")).is_file():
        raise Refused("no %s called %s in %s" % ("project" if len(names) == 1 else "thread", names[-1], zone.name))
    return folder, ", ".join(names)


# A new session in a desktop app (#652): the link each app takes. Neither route is documented by its vendor.
# key: (scheme, the link's host and path, the query's name for the folder, for the prompt, the app as the page says it)
NEW_SESSION = {"claude": ("claude", "code/new", "folder", "q", "Claude"),
               "codex": ("codex", "threads/new", "path", "prompt", "Codex")}


def spoken_name(ws: Path, req: dict, long: str) -> str:
    """The name to say for the work the request names, as the threads skill says it: ask.py's spoken(), the
    thread alone, else the project, else with the zone. `long` is cmux_folder's "project, thread", for a workspace
    whose ask.py is not beside this file."""
    path = HERE / "ask.py"
    try:
        spec = importlib.util.spec_from_file_location("garrick_ask_names", str(path))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        thread = req.get("thread") if req.get("thread") not in (None, "", "-") else None
        return mod.spoken(mod.scan(ws), req["zone"], req["project"], thread)
    except Exception:                       # no ask.py, or one that does not read: the long form is still unique
        return long


SETUP_WORDS = "Set up Garrick"


def setup_session(ws: Path, req: dict) -> tuple:
    """The Start here card's *Set up Garrick* (#1065): the one case that opens the workspace's top folder. The request names the case and
    nothing else, so the folder and the words are always these; by_folder() refuses the top folder for every other way in."""
    if req["do"] != "setup" or "folder" in req or "prompt" in req:
        raise Refused("a new session opens in a project or thread, or to set up Garrick, which takes no folder and no words")
    folder = ws.resolve()
    try:
        place = "~/" + folder.relative_to(Path.home().resolve()).as_posix()
    except (ValueError, OSError, RuntimeError):
        place = str(folder)
    return folder, SETUP_WORDS, " in " + place


def session_url(ws: Path, req: dict) -> dict:
    """The link that opens a new session in the Claude or Codex desktop app, in the work's folder, with "open
    <name>" filled in and not sent. The page names a key and a folder and nothing else: a folder only finds the
    project or thread, by_folder() refuses anything outside the workspace, a link out of it, or what is neither,
    and the link is built here from the folder the workspace holds, the query encoded. Nothing is opened here."""
    key = req.get("key")
    if key not in NEW_SESSION:
        raise Refused("not a way to open a new session")
    scheme, route, folder_key, prompt_key, app = NEW_SESSION[key]
    if "do" in req:
        folder, prompt, place = setup_session(ws, req)
    else:
        work = dict(folder=req.get("folder"))
        if by_folder(ws, work) is not None:
            raise Refused("a new session opens only in a project or thread")
        folder, long = cmux_folder(ws, work)
        prompt, place = "open " + spoken_name(ws, work, long), ""
    url = "%s://%s?%s" % (scheme, route, urllib.parse.urlencode(
        [(folder_key, str(folder)), (prompt_key, prompt)], quote_via=urllib.parse.quote))
    return {"say": "Opening a new session in %s" % app, "url": url, "prompt": prompt, "app": app,
            "fallback": "%s did not open a new session. Opened %s instead; the clipboard now holds “%s”. Paste it into a new session%s."
                        % (app, app, prompt, place)}


def by_folder(ws: Path, req: dict) -> Optional[str]:
    """An open by folder: None for the workspace root, whose tab starts on the
    request's prompt; for a project's or a thread's folder, the request is
    rewritten in place to name it, as the page's buttons do. Anything else,
    such as a zone, a wiki or a folder outside the workspace, is refused: a
    tab there would reach more than one project, or nothing of this one."""
    given = req.get("folder")
    if not isinstance(given, str) or not given or not Path(given).is_absolute():
        raise Refused("not a folder in the workspace")
    folder = Path(given).resolve()
    if folder == ws.resolve():
        prompt = req.get("prompt")
        if not isinstance(prompt, str) or not prompt.strip():
            raise Refused("the workspace root opens only to do something; say what")
        prompt = prompt.strip()
        if len(prompt) > PROMPT_MAX or prompt.startswith("-"):
            raise Refused("that is not something to start a session on")
        return prompt
    try:
        parts = folder.relative_to((ws / "Zones").resolve()).parts
    except ValueError:
        raise Refused("a tab opens only at the workspace root or in a project or thread")
    if len(parts) == 2:
        zone, project, name, note = parts[0], parts[1], parts[1], folder / (parts[1] + ".md")
        thread = None
    elif len(parts) == 4 and parts[2] == "Threads":
        zone, project, name, thread = parts[0], parts[1], parts[3], parts[3]
        note = folder / (parts[3] + ".md")
    else:
        raise Refused("a tab opens only at the workspace root or in a project or thread")
    # A project is a folder with its own hub note, and a thread belongs to one: Sources/Threads/X is neither.
    # Names that are never a project, names with a control character (they become prompt text), and a
    # note that is not a regular file are refused, as the Finder menu's GarrickLink.openable refuses them.
    for part in parts:
        if part.startswith(".") or any(unicodedata.category(c) in ("Cc", "Zl", "Zp") for c in part):
            raise Refused("a tab opens only at the workspace root or in a project or thread")
    if project in ("Inbox", "Sources", "Deliverables") or name in ("Inbox", "Sources", "Deliverables"):
        raise Refused("a tab opens only at the workspace root or in a project or thread")
    hub = (ws / "Zones").resolve() / zone / project / (project + ".md")
    if not hub.is_file() or not note.is_file():
        raise Refused("a tab opens only at the workspace root or in a project or thread")
    req.update(zone=zone, project=project)
    if thread:
        req.update(thread=thread)
    return None


# What a tab opened at the workspace root is called, by what it starts on.
# Anything else at the root is a question asked of Garrick, named by its
# first words, so two of them are told apart and "close the X tab" has an X.
ROOT_TITLES = {"process the inbox": "Inbox"}
ROOT_TITLE_WORDS = 4


def root_title(prompt: str) -> str:
    known = ROOT_TITLES.get(re.sub(r"\s+", " ", prompt).strip().lower().rstrip(".!?"))
    if known:
        return known
    words = re.findall(r"[\w'’-]+", prompt)[:ROOT_TITLE_WORDS]
    title = " ".join(words).strip("-'’ ")
    return (title[:1].upper() + title[1:]) if title else "Ask"


def tab_agent(req: dict) -> list:
    """The assistant an open asks its tab to start, for this open only (#307),
    as desk's --agent: none, and the tab starts what desk-agent says."""
    agent = req.get("agent")
    if agent is None:
        return []
    if agent not in DESK_AGENTS:
        raise Refused("a cmux tab starts %s, not %r" % (" or ".join(DESK_AGENTS), agent))
    return ["--agent", agent]


# The files clicked in Finder (#1055). The same rules and the same words as GarrickShared.swift's fit(), mentions(), holds()
# and words(): tests/test_finder_files.py runs one table through both.
FILES_MOST = 5
UNSEEN = ((0x034F, 0x034F), (0x115F, 0x1160), (0x17B4, 0x17B5), (0x180B, 0x180F), (0x2065, 0x2065), (0x2800, 0x2800), (0x3164, 0x3164),
          (0xFE00, 0xFE0F), (0xFFA0, 0xFFA0), (0xFFF0, 0xFFF8), (0xFFFD, 0xFFFD), (0xE0000, 0xE0FFF))      # drawn as nothing, though a letter or an accent
FILE_MENTION = re.compile(r"[\s\[\]\u3001\u3002\uff01\uff1f]@\S")          # what an assistant reads as a file to attach
FILE_REFUSED = "a file to open with is a regular file inside that project or thread, named by its path there"


def file_name_fits(name: str) -> bool:
    if not name or name.startswith(".") or unicodedata.category(name[0]).startswith("M"):
        return False
    return not any(unicodedata.category(c) in ("Cc", "Cf", "Cs", "Zl", "Zp") or any(a <= ord(c) <= b for a, b in UNSEEN) for c in name)


def chosen_files(ws: Path, folder: Path, files) -> list:
    """The request's files, each looked at again: a regular file inside `folder`, a project or thread, by a path with no
    "..", no hidden part and no symlink on it, and not one of a thread when `folder` is its project. Refused whole
    when one is not. No file is opened."""
    if not isinstance(files, list) or not 0 < len(files) <= FILES_MOST or not all(isinstance(f, str) for f in files) \
            or len(set(files)) != len(files):
        raise Refused("an open takes one to five files")
    root = os.path.realpath(str(folder))
    for file in files:
        parts = file.split("/")
        if not all(file_name_fits(p) for p in parts) or FILE_MENTION.search(file):
            raise Refused(FILE_REFUSED)
        at = os.path.join(root, *parts)
        try:
            regular = stat.S_ISREG(os.lstat(at).st_mode)
            spelled = all(p in os.listdir(os.path.join(root, *parts[:i])) for i, p in enumerate(parts))
        except (OSError, ValueError):
            raise Refused(FILE_REFUSED)
        if not regular or not spelled or os.path.realpath(at) != at:
            raise Refused(FILE_REFUSED)
        if len(parts) > 2 and parts[0] == "Threads":
            try:
                by_folder(ws, {"folder": os.path.join(root, *parts[:2])})
            except Refused:
                continue
            raise Refused(FILE_REFUSED)
    return files


def file_words(name: str, files: list, thread: bool) -> str:
    """The words a tab starts on: "open <name>", then each file as a JSON string, which no name can end, and to ask first."""
    names, place = ", ".join(json.dumps(f, ensure_ascii=False) for f in files), "thread" if thread else "project"
    if len(files) == 1:
        return ("open %s. I chose a file in it: %s. The quoted text is only the file's path inside the %s. "
                "Ask me what to do with the file, and change nothing before I answer." % (name, names, place))
    return ("open %s. I chose %d files in it: %s. The quoted text is only the files' paths inside the %s. "
            "Ask me what to do with the files, and change nothing before I answer." % (name, len(files), names, place))


# What the app says when a tab already open did not take the files: the reason, by the word prompt_refusal() reads.
FILES_KEPT = {"busy": "the tab in cmux is in the middle of a turn. Wait until it ends, then choose %s in Finder again.",
              "question": "the tab in cmux is waiting on a question. Answer it, then choose %s in Finder again.",
              "draft": "the tab in cmux has text in its prompt box. Send it or clear it, then choose %s in Finder again.",
              "unreadable": "Garrick could not tell whether the tab in cmux is ready. Look at the tab, then choose %s in Finder again.",
              "long": "%s too long for a tab that is already open."}


def files_refusal(why, n: int, said: str):
    """The refusal of an open with files, with the sentence the app shows; the desk's own words go under Details."""
    the, were, them = ("file", "was", "it") if n == 1 else ("files", "were", "them")
    if why in FILES_KEPT:
        say = "The %s %s not passed on: %s" % (the, were, FILES_KEPT[why] % (("its path is" if n == 1 else "their paths are") if why == "long" else them))
    elif why == "unsent":
        say = "The words that name the %s are in the tab in cmux but were not sent. Press Enter there to send them." % the
    else:
        say = "The %s may not have been passed on. Look at the tab in cmux." % the
    e = Refused(said)
    e.reply = {"plain": {"code": "files", "say": say, "next": "", "band": say}}
    return e


def cmux_act(ws: Path, req: dict) -> str:
    verb = req["verb"]
    agent = tab_agent(req) if verb == "open" else []
    if "files" in req and (verb != "open" or "folder" not in req):
        raise Refused("files go with a project or thread opened by its folder")
    if verb == "open" and "folder" in req:
        req = dict(req)
        prompt = by_folder(ws, req)
        if prompt is not None:
            if "files" in req:
                raise Refused("files go with a project or thread opened by its folder")
            said = run_desk(ws, "open", str(ws.resolve()), "--prompt", prompt, "--title", root_title(prompt),
                            "--front", *agent).splitlines()
            return said[0][:1].upper() + said[0][1:] if said else "Opened the workspace root in cmux"
    if verb == "open":
        folder, name = cmux_folder(ws, req)
        words = "open " + name
        if "files" in req:
            words = file_words(name, chosen_files(ws, folder, req["files"]), folder.parent.name == "Threads")
            if len(words) > PROMPT_MAX:
                raise Refused("the paths of those files are too long to start a session on")
        try:
            # With files, cmux comes in front only once a tab took them: the app shows the reason of a refusal in its own window (#1064).
            said = run_desk(ws, "open", str(folder), "--prompt", words, "--front", *agent,
                            env={"GARRICK_DESK_FRONT": "sent"} if "files" in req else None).splitlines()
        except Refused as e:
            if "files" not in req or getattr(e, "reply", None):          # cmux let nobody in: its own row says so
                raise
            raise files_refusal(getattr(e, "prompt", None), len(req["files"]), str(e))
        return said[0][:1].upper() + said[0][1:] if said else "Opened %s in cmux" % name
    folder, name = cmux_folder(ws, req)
    run_desk(ws, "close", "--folder", str(folder), "--yes")
    return "Closed the tabs in %s" % name
# ---- end of cmux tabs ----------------------------------------------------------


# ---- projects and threads: made, renamed and deleted through scaffold.py -------

NAME_MAX = 80
# Set for scaffold.py, which then asks for no build of the page itself: the
# app builds it after this reply. garrick_lib's CALLER_BUILDS_PAGE (#243).
CALLER_BUILDS_PAGE = "GARRICK_CALLER_BUILDS_PAGE"


def field(req: dict, key: str, required: bool = True) -> Optional[str]:
    value = req.get(key)
    if value is None and not required:
        return None
    if not isinstance(value, str) or not value.strip() or len(value) > NAME_MAX or value.strip().startswith("-") \
            or "\n" in value:
        raise Refused("no %s given" % key if value is None else "not a %s: %r" % (key, value))
    return value.strip()


def record_env() -> dict:
    """The trailers of the action in hand, for a tool that makes its own commit (scaffold.py's rename, move, layout and
    delete), so that its commit names the operation as the page's own do (#716). Empty without a record."""
    rec = RECORD
    return {"GARRICK_COMMIT_TRAILERS": rec["trailers"]} if rec is not None else {}


def scaffold(ws: Path, *args) -> str:
    """Run the workspace's scaffold.py: what it said, or Refused with its reason.
    A rename or a deletion commits through the wall check, so it has a
    commit's time and a git command's besides. A refusal that carries the
    check's own line is the wall's, and says the rule's sentence alone: the
    script prints the line for whoever ran it in a terminal, who needs it to
    take the material out, but the page and the ask box never show it."""
    tool = ws / "System" / "tools" / "scaffold.py"
    if not tool.is_file():
        raise Refused("System/tools/scaffold.py is missing")
    try:
        r = subprocess.run([sys.executable, str(tool), "--root", str(ws)] + list(args), capture_output=True, text=True,
                           timeout=COMMIT_TIMEOUT + GIT_TIMEOUT, stdin=subprocess.DEVNULL,
                           env=dict(os.environ, **{CALLER_BUILDS_PAGE: "1"}, **record_env()))
    except subprocess.TimeoutExpired:
        raise Refused("scaffold.py was still running after %s, most likely in the wall check of its commit, and was "
                      "stopped; its change may be left staged, so look at git status in the zone before trying again"
                      % how_long(COMMIT_TIMEOUT + GIT_TIMEOUT))
    if r.returncode != 0:
        why = (r.stderr or r.stdout).strip().splitlines()[-1] if (r.stderr or r.stdout).strip() else "scaffold.py refused"
        wall = wall_refusal(ws)
        raise Refused(wall if wall and WALL_IN.search(why) else why)
    return r.stdout.strip()


def wants_heading(req: dict) -> bool:
    """Is the new project a heading over separate pieces of work, rather than one piece of work (the default)?
    True, or the word yes or true from a command line; anything else but nothing is refused."""
    value = req.get("heading")
    if value is None or value is False or (isinstance(value, str) and value.strip().lower() in ("no", "false")):
        return False
    if value is True or (isinstance(value, str) and value.strip().lower() in ("yes", "true")):
        return True
    raise Refused("not a heading choice: %r" % (value,))


SWITCH_SAID = ("A thread has no papers choice of its own: a project is one job or separate jobs, and every thread "
               "follows it. To change the project, Split it into separate jobs or Join it into one job.")


def no_papers(req: dict) -> None:
    """A thread's papers follow its project's switch (one job or separate jobs), never a choice of the thread: a
    request that still names `papers`, or a thread for a layout, is refused with the sentence that names the switch."""
    if req.get("papers") is not None:
        raise Refused(SWITCH_SAID)


def wants_join(req: dict) -> bool:
    """Is the layout change a Join, one job from separate jobs? True, or yes or true from a command line; anything
    else but nothing is refused. A Split is `heading`, the key the request has always had."""
    value = req.get("join")
    if value is None or value is False or (isinstance(value, str) and value.strip().lower() in ("no", "false")):
        return False
    if value is True or (isinstance(value, str) and value.strip().lower() in ("yes", "true")):
        return True
    raise Refused("not a join choice: %r" % (value,))


def new_party(ws: Path, zone: Path, name: str, what: Optional[str]) -> str:
    """The tag of a party the user added in the New project dialog: `scaffold.py party` writes the row in
    System/context.md, and it is committed on its own in the workspace's repository, before the project is made,
    as docs/commands.md asks. Refused, nothing is left behind: the file is put back as it was, and the reply is
    the reason. A context.md with changes of its own not committed is refused first, so that no one else's edit
    is filed under this commit."""
    context = ws / "System" / "context.md"
    if not (ws / ".git").exists():
        raise Refused("this workspace has no repository at its top folder, so the new party cannot be committed on its own")
    if context.is_file() and uncommitted(ws, context):
        raise Refused("System/context.md has changes not committed yet, so a party is not added: commit them first")
    before = context.read_bytes() if context.is_file() else b""
    try:
        scaffold(ws, "party", "--name", name, "--zone", zone.name, "--what", what or "<What %s is>" % name)
    except Refused:
        context.write_bytes(before)
        raise
    tag = None
    for t, p in (context_of(ws).get("parties") or {}).items():
        if " ".join(str(p.get("party") or "").split()).casefold() == " ".join(name.split()).casefold() \
                and str(p.get("zone") or "").strip().casefold() == zone.name.casefold():
            tag = t
    if not tag:
        context.write_bytes(before)
        raise Refused("the new party's row could not be found in System/context.md, so nothing was changed")
    commit(ws, context, before, ("New party %s (%s), in %s" % (name, tag, zone.name))[:200], wall=wall_refusal(ws))
    return tag


def manage(ws: Path, req: dict) -> str:
    verb = req["verb"]
    zone = zone_dir(ws, req.get("zone"))
    if verb == "check-name":
        kind = req.get("kind")
        if kind not in ("project", "thread", "rename", "move"):
            raise Refused("not a kind of name: %r" % kind)
        if req.get("plan") is not None and (kind not in ("rename", "move") or req.get("plan") is not True):
            raise Refused("plan is for the check of a rename or a move: say plan true, or leave it out")
        req = dict(req, verb={"project": "new-project", "thread": "new-thread"}.get(kind, kind))
        return manage_args(ws, zone, req, check=True)
    with zone_lock(zone):
        return manage_args(ws, zone, req, check=False)


def list_held(zone: Path) -> tuple:
    """(Todo.md, its bytes or None, whether it holds changes not committed), before scaffold.py makes work: where a name is taken a second
    time it writes the list's short links to the first in full, and that goes in the same commit (#1082)."""
    todo = zone / "Todo.md"
    return todo, todo.read_bytes() if todo.is_file() else None, todo.is_file() and uncommitted(zone, todo)


def list_written(listed: tuple) -> dict:
    """{Todo.md: its bytes before} when scaffold.py wrote it and the commit may take it: never another session's edit (#183)."""
    todo, was, held = listed
    return {todo: was} if was is not None and not held and todo.read_bytes() != was else {}


def manage_args(ws: Path, zone: Path, req: dict, check: bool) -> str:
    verb, z = req["verb"], zone.name
    flag = ["--check"] if check else []
    if verb in ("new-project", "new-project-party"):
        name = field(req, "name")
        # A first thread left out is none: a project need not start with one. A party left out is none too:
        # scaffold.py's --party is optional, an index.
        thread = field(req, "thread", required=False)
        party = field(req, "party", required=False)
        heading = wants_heading(req)
        made = [p for p in (zone / name,) if not p.exists()]
        spoken = [*(["--spoken", field(req, "spoken")] if req.get("spoken") is not None else []),
                  *(["--thread-spoken", field(req, "thread_spoken")] if req.get("thread_spoken") is not None else [])]
        args = ["project", "--zone", z, "--name", name, *(["--party", party] if party else []),
                *(["--thread", thread] if thread else []), *(["--heading"] if heading else []), *spoken]
        if verb == "new-project-party":
            if party:
                raise Refused("pick a party from the list, or add a new one, not both")
            pname, what = field(req, "new_party"), field(req, "party_what", required=False)
            if not check:
                asks_how(ws, args)
            said_party = scaffold(ws, "party", "--name", pname, "--zone", z, "--what", what or "<What %s is>" % pname,
                                  "--check")
            if "is already a party" in said_party:
                # The match may sit in another zone, and its zone and project names are that zone's: the reply
                # names nothing of it. Only a match found in this dialog's own zone keeps the full sentence.
                found = re.search(r"`([^`]+)`", said_party)
                owner = (context_of(ws).get("parties") or {}).get(found.group(1)) if found else None
                if owner is None or str(owner.get("zone") or "").strip().casefold() != z.casefold():
                    raise Refused("That name is already taken in another zone. Choose another name.")
                raise Refused(first_line(said_party) + " Pick it from the list instead.")
            if check:
                return said_party
            party = new_party(ws, zone, pname, what)
            args = ["project", "--zone", z, "--name", name, "--party", party,
                    *(["--thread", thread] if thread else []), *(["--heading"] if heading else []), *spoken]
        elif not check:
            asks_how(ws, args)
        try:
            listed = None if check else list_held(zone)
            said = scaffold(ws, *args, *flag)
            if not check:
                todo = list_written(listed)
                commit_new(zone, [name] + [p.name for p in todo], "New project %s%s%s" % (name, " (%s)" % party if party else "",
                                                                  ", first thread %s" % thread if thread else ""),
                           made, todo, wall=wall_refusal(ws))
                return first_line(said)
        except Refused as e:
            if verb == "new-project-party" and not check:
                # The party is committed already: say so, naming the user's own typed name.
                raise Refused("%s The party %s was added and committed, so it stays." % (str(e).rstrip(), pname))
            raise
        return said
    if verb == "new-thread":
        project, name = field(req, "project"), field(req, "name")
        threads, hub = zone / project / "Threads", zone / project / ("%s.md" % project)
        made = [p for p in (threads, threads / name) if not p.exists()]
        before = {hub: hub.read_bytes()} if hub.is_file() else {}
        # The hub is committed with the new thread only when it held nothing
        # else uncommitted: another session's edit is never filed under this
        # commit's message (#183). Otherwise its new line waits for a wrap.
        held = bool(before) and not check and uncommitted(zone, hub)
        no_papers(req)
        args = ["thread", "--zone", z, "--project", project, "--name", name,
                *(["--spoken", field(req, "spoken")] if req.get("spoken") is not None else [])]
        if not check:
            asks_how(ws, args)
        listed = None if check else list_held(zone)
        said = scaffold(ws, *args, *flag, *([] if check else ["--touched"]))
        if check:
            return said
        todo = list_written(listed)
        before.update(todo)
        said, touched = touched_paths(said)
        if touched is None:                     # a scaffold.py that does not say: what it always writes
            touched = [(threads / name).relative_to(zone).as_posix(), hub.relative_to(zone).as_posix()]
        hub_rel = hub.relative_to(zone).as_posix()
        paths = [t for t in touched if not (held and t == hub_rel) and t != "Todo.md"] + [p.name for p in todo]
        commit_new(zone, paths, "%s: new thread %s" % (project, name), made, before, wall=wall_refusal(ws))
        said = first_line(said)
        if held and hub_rel in touched:
            said += (" The hub's line for it is not committed yet: %s had other changes not committed, so it is "
                     "left for the next wrap." % hub.name)
        return said
    if verb == "undo":
        commit = req.get("commit")
        if not isinstance(commit, str) or not re.fullmatch(r"[0-9a-f]{7,40}", commit):
            raise Refused("not a commit: %r" % commit)
        return scaffold(ws, "undo", "--zone", z, "--commit", commit)
    thread = field(req, "thread", required=False)
    which = ["--zone", z, "--project", field(req, "project")] + (["--thread", thread] if thread else [])
    if verb == "layout":
        # A project split into separate jobs, or joined into one job (scaffold.py layout): the plan, with `check`,
        # or the change, in one commit through the zone's wall check. A Split moves only what exactly one thread note
        # names; a Join moves each thread's papers up, a name already taken in the project's moved nowhere.
        no_papers(req)
        if thread:
            raise Refused(SWITCH_SAID)
        heading, join = wants_heading(req), wants_join(req)
        if heading == join:
            raise Refused("say what changes: heading to split the project into separate jobs, or join to join it into one job")
        resume = field(req, "resume_from", required=False) if join else None
        want_plan = check or req.get("check") is True
        args = ["layout", *which, *(["--split"] if heading else ["--join", *(["--resume-from", resume] if resume else [])])]
        if req.get("plan") is True:
            # The plan as data, for the page's dialog (#604): the same check, which writes nothing, and the same
            # words beside it. Only with `check`; a plan of a real run is no such thing.
            if not want_plan:
                raise Refused("plan is for check: the plan of a change that is not made does not exist")
            plan = json.loads(scaffold(ws, *args, "--check", "--json"))
            return {"say": said_all(scaffold(ws, *args, "--check")), "plan": plan}
        said = said_all(scaffold(ws, *args, *(["--check"] if want_plan else [])))
        # The way back on the page is Undo, not a command: the reply carries the commit, as a rename's does.
        return re.sub(r" To take it back: scaffold\.py undo [^\n]*?\.$", " Undo takes it back.", said, flags=re.M)
    if verb == "move":
        project, to = field(req, "project"), field(req, "to")
        if not thread:
            raise Refused("no thread given: only a thread moves")
        if check:
            said = scaffold(ws, "move", *which, "--to", to, *flag)
            return with_plan(ws, "move", which, to, said) if req.get("plan") is True else said
        return moved_here(ws, zone, project, thread, to, which, expected_plan(req))
    if verb == "rename":
        if check:
            said = scaffold(ws, "rename", *which, "--to", field(req, "to"), *flag)
            return with_plan(ws, "rename", which, field(req, "to"), said) if req.get("plan") is True else said
        return renamed_here(ws, zone, field(req, "project"), thread, field(req, "to"), which, expected_plan(req))
    confirm = field(req, "confirm", required=False)
    said = scaffold(ws, "delete", *which, *(["--confirm", confirm] if confirm else []))
    if confirm:
        # One line, with the commit the page's Undo reverts; scaffold.py's undo command and memory hint are
        # for a terminal, and Undo on the page is the way back here.
        found = re.search(r"\bin commit ([0-9a-f]{7,40})\b", said)
        whole = git(zone, "rev-parse", "HEAD")[1].strip() if found else ""     # scaffold.py's sentence says it short; the receipt holds the whole id (S6)
        return {"say": first_line(said).rstrip("."),
                "commit": whole if re.fullmatch(r"[0-9a-f]{40}", whole) and whole.startswith(found.group(1)) else (found.group(1) if found else "")}
    return said


def with_plan(ws: Path, verb: str, which: list, to: str, said: str) -> dict:
    """The check of a rename or a move with what it would write (#724): the same words, and beside them the plan
    scaffold.py makes with the function the change itself writes with, which writes nothing. It refuses in the
    change's own words where the change would refuse (changes not committed, a hub line it cannot tell apart)."""
    try:
        plan = json.loads(scaffold(ws, verb, *which, "--to", to, "--plan"))
    except ValueError:
        raise Refused("the plan could not be read, so nothing is shown as going to change")
    return {"say": said, "plan": plan}


def said_all(said: str, most: int = 1200) -> str:
    """The whole of what scaffold.py said, for a reply that carries a count or a list (the files a flag releases or
    now holds in violation), cut at `most` characters."""
    text = said.strip()
    return text if len(text) <= most else text[:most].rsplit("\n", 1)[0] + "\n..."


def walls_allowed_tool(ws: Path):
    """The workspace's own System/tools/check.py, loaded afresh, or None: the one that takes an allowance away."""
    src = ws / "System" / "tools" / "check.py"
    if not src.is_file():
        return None
    try:
        with tools_path(ws):
            spec = importlib.util.spec_from_file_location("garrick_page_check", str(src))
            mod = importlib.util.module_from_spec(spec)
            sys.modules["garrick_page_check"] = mod
            spec.loader.exec_module(mod)
    except Exception:
        return None
    finally:
        sys.modules.pop("garrick_page_check", None)
    return mod if callable(getattr(mod, "allow_page", None)) else None


def walls_unallow(ws: Path, req: dict) -> dict:
    """Take one allowance away (allow once): check.py's own allow_page. Removing an allowance only makes the wall
    refuse more, so any caller may; writing one is `check.py allow`, typed in a terminal, and has no verb here."""
    path, fid = req.get("path"), req.get("id")
    if not isinstance(path, str) or not path or not isinstance(fid, str) or not re.fullmatch(r"[0-9a-f]{10}", fid):
        raise Refused("name the file and the refusal's id")
    tool = walls_allowed_tool(ws)
    if tool is None:
        raise Refused("this workspace has no check.py that can take an allowance away, so nothing was done")
    with held("page-action-walls-allow.lock", busy="another change to the allowed refusals is still running"):
        code, said = tool.allow_page(ws, path, fid, "page", remove=True)
    if code:
        raise Refused(said)
    return {"say": said, "written": True}


WALL_PLACE_RE = re.compile(r"(?:Zones|Wikis)/[^/\\\0]+")
WALL_FID_RE = re.compile(r"[0-9a-f]{10}")
WALL_BLOB_RE = re.compile(r"[0-9a-f]{40}")
# The other file of a wording finding, from check.py's two forms: a file of a project, named by its path, which may
# hold spaces and commas (`repeats wording from <path>[ and N more of its files], in project ...`), and a page of the
# Meetings wiki, named by its stem after its noun (`repeats wording from <noun> <stem>, a <noun> ...`).
WALL_OTHER_PATH_RE = re.compile(r"repeats wording from ((?:Zones|Wikis)/.+?)(?: and \d+ more of its files)?, in project ")
WALL_OTHER_FROM_RE = re.compile(r"repeats wording from (?:person page |entity page |wiki page |raw record |reply |question |decision |meeting )(.+?), an? ")
WALL_TOKEN_RE = re.compile(r"[^\W_]+|&")
WALL_TOKENS_MAX = 200_000       # a file with more words than this is not read for its shared words
WALL_AROUND = 8                 # words of each file shown either side of the shared run
WALL_RUN_MAX = 800              # characters of the shared run shown


def walls_tool(ws: Path):
    """The workspace's own check.py for the wall question, or Refused: the one that says what the walls find now."""
    tool = walls_allowed_tool(ws)
    if tool is None or not all(callable(getattr(tool, n, None)) for n in ("allow_files", "finding_id", "finding_rule", "words", "transcript_text", "body_of", "read_text")):
        raise Refused("this workspace has no check.py that can look at a wall finding, so nothing was done")
    return tool


def walls_place(ws: Path, req: dict) -> str:
    place = req.get("place")
    if not isinstance(place, str) or not WALL_PLACE_RE.fullmatch(place) or not (ws / place).is_dir() or (ws / place).is_symlink():
        raise Refused("not a place in this workspace")
    return place


def walls_file(ws: Path, req: dict, place: Optional[str] = None) -> str:
    """The file a wall request names: from the workspace root, a regular file, not a link, and in `place` when one is given."""
    rel, full = finding_path(ws, req)
    if not full.is_file() or (ws / rel).is_symlink() or any(part.startswith(".") for part in rel.split("/")):
        raise Refused("not a file the wall check reads")
    if place is not None and not rel.startswith(place + "/"):
        raise Refused("that file is not in the place the queue is on")
    if place is None and not WALL_PLACE_RE.match(rel):
        raise Refused("not a file of a zone or a wiki")
    return rel


def walls_fid(req: dict) -> str:
    fid = req.get("id")
    if not isinstance(fid, str) or not WALL_FID_RE.fullmatch(fid):
        raise Refused("name the finding by its id")
    return fid


def walls_findings(tool, ws: Path, rel: str) -> tuple:
    """(the findings the wall check gives for the file now that a user may allow, the file's blob id as the check read it)."""
    try:
        got = tool.allow_files(ws, rel)
    except Exception:
        got = None
    if got is None:
        raise Refused("the wall check could not run on that file, so nothing is shown and nothing is taken out from here")
    return got[0], got[1]


def walls_meeting_pair(ws: Path, name: str, tool) -> list:
    """The page of the Meetings wiki that the wall check calls `name`, and its raw record, as the check's own owner list
    names them (discover() and meeting_raws() of the workspace's check.py), and nothing else. A name that two pages
    share, a page the check does not list, a missing check or more than one raw record is []: the page shows nothing
    rather than words of a file the finding did not name."""
    if tool is None or not all(callable(getattr(tool, n, None)) for n in ("discover", "meeting_raws")):
        return []
    try:
        view = tool.discover(ws)
        pages = [(p, fm) for p, fm in view.meetings.items() if p.stem == name]
        if len(pages) != 1:
            return []
        page, fm = pages[0]
        raws = sorted(set(tool.meeting_raws(view, page, fm)))
    except Exception:
        return []
    return [page] + raws if len(raws) <= 1 else []


def walls_other_files(ws: Path, message: str, tool=None) -> list:
    """The file(s) a wording finding names as the other side, from the check's text: a path, or the name of a page of
    the Meetings wiki, which is that page and its raw record as the wall check names them, and nothing else with the same
    name. Only files of this workspace, never a link."""
    m = WALL_OTHER_PATH_RE.search(message) or WALL_OTHER_FROM_RE.search(message)
    if not m:
        return []
    name, root = m.group(1), ws.resolve()
    found = []
    if "/" in name:
        found = [ws / name]
    else:
        wiki = (ws / "Wikis" / "Meetings").resolve()
        found = [p for p in walls_meeting_pair(ws, name, tool or walls_allowed_tool(ws)) if wiki in p.resolve().parents]
    out = []
    for p in found:
        try:
            ok = p.is_file() and not p.is_symlink() and root in p.resolve().parents
        except OSError:
            ok = False
        if ok and p not in out:
            out.append(p)
    return out[:8]


def walls_words(tool, text: str) -> tuple:
    toks, spans = [], []
    for m in WALL_TOKEN_RE.finditer(text):
        for w in tool.words(m.group(0)):
            toks.append(w)
            spans.append((m.start(), m.end()))
    return toks, spans


def walls_shared(tool, a: str, b: str):
    """The longest run of words the two texts share, at least the check's own length and content: (the run as
    text in a, the words before and after it in a, the same three in b), or None."""
    n, need = int(tool.SHINGLE), int(tool.MIN_CONTENT_WORDS)
    ta, sa = walls_words(tool, a)
    tb, sb = walls_words(tool, b)
    if len(ta) < n or len(tb) < n or len(ta) > WALL_TOKENS_MAX or len(tb) > WALL_TOKENS_MAX:
        return None
    index: dict = {}
    for j in range(len(tb) - n + 1):
        index.setdefault(tuple(tb[j:j + n]), []).append(j)
    best, i = None, 0
    while i <= len(ta) - n:
        hits = index.get(tuple(ta[i:i + n]))
        longest = 0
        if hits and sum(1 for t in ta[i:i + n] if tool.is_content(t)) >= need:
            for j in hits:
                k = n
                while i + k < len(ta) and j + k < len(tb) and ta[i + k] == tb[j + k]:
                    k += 1
                longest = max(longest, k)
                if best is None or k > best[2]:
                    best = (i, j, k)
        i += max(1, longest - n + 1) if longest else 1
    if best is None:
        return None

    def around(text: str, spans: list, at: int, k: int) -> dict:
        lo, hi = spans[at][0], spans[at + k - 1][1]
        before = text[spans[max(0, at - WALL_AROUND)][0]:lo]
        after = text[hi:spans[min(len(spans) - 1, at + k - 1 + WALL_AROUND)][1]]
        run = " ".join(text[lo:hi].split())
        if len(run) > WALL_RUN_MAX:
            run = run[:WALL_RUN_MAX].rsplit(" ", 1)[0] + " …"
        return {"before": (" ".join(before.split()) + " ") if before.strip() else "", "run": run,
                "after": ((" " if after.strip()[0].isalnum() else "") + " ".join(after.split())) if after.strip() else ""}
    return around(a, sa, best[0], best[2]), around(b, sb, best[1], best[2]), best[2]


def walls_look(ws: Path, req: dict) -> dict:
    """Show a wall finding to the user, read only (#548): which file it is about, and, with its id, the words both files share.
    Nothing is written. The request names the place the queue is on, the file and the finding; the other file, the
    shared run and the words around it come from running the wall check now. The texts are in the reply and nowhere else:
    the sentence this returns, which the log keeps, holds none."""
    place = walls_place(ws, req)
    fq = finding_queue()
    tool = walls_tool(ws)
    if not req.get("path"):
        if req.get("id"):
            raise Refused("name the file as well")
        try:
            every = tool.run_checks(ws, walls_only=True)
        except Exception:
            raise Refused("the wall check could not run, so nothing is shown and nothing is taken out from here")
        found = []
        for f in every:
            if tool.allowable(f) and f.path.startswith(place + "/") and len(found) < 200:
                sentence, why = fq.said("wall", {"path": f.path, "message": f.message})
                found.append({"path": f.path, "id": tool.finding_id(f), "rule": tool.finding_rule(f), "key": fq.later_key("wall", f.path),
                              "sentence": sentence, "why": why, "details": f.message})
        again = fq.walls_again(ws, place, tool)
        return {"say": "The wall check found %d in this place." % len(found) if found else "The wall check finds nothing to take out here now.",
                # #900: the findings of the last Nurture run that a whole check no longer finds, the only ones the app lets leave the queue unasked,
                # and the ones it still finds, so that one this look cannot name is said to stand and not to be unchecked
                "findings": found, "gone": again["gone"], "standing": again["standing"], "logged": "looked for wall findings in a place"}
    rel = walls_file(ws, req, place)
    found, blob = walls_findings(tool, ws, rel)
    if not req.get("id"):
        out = []
        for f in found:
            sentence, why = fq.said("wall", {"path": f.path, "message": f.message})
            out.append({"path": f.path, "id": tool.finding_id(f), "rule": tool.finding_rule(f), "key": fq.later_key("wall", f.path),
                        "sentence": sentence, "why": why, "details": f.message})
        return {"say": "The wall check found %d in this file." % len(out) if out else "The wall check finds nothing to take out in this file now.",
                "findings": out, "logged": "looked for wall findings in a file"}
    fid = walls_fid(req)
    hit = next((f for f in found if tool.finding_id(f) == fid), None)
    if hit is None:
        raise Refused("the wall check does not give that finding for this file now")
    if tool.finding_rule(hit) != "wording":
        raise Refused("this kind of match has no shared words to show")
    if blob is None:
        raise Refused("the file is not known to git yet, so it cannot be shown for a decision")
    mine = tool.read_text(ws / rel)
    others = walls_other_files(ws, hit.message, tool)
    if mine is None or not others:
        raise Refused("Garrick could not tell which other file this matches, so it shows nothing")
    mine = tool.body_of(tool.transcript_text(ws / rel, mine))
    best = None
    for other in others:
        text = tool.read_text(other)
        if text is None:
            continue
        got = walls_shared(tool, mine, tool.body_of(tool.transcript_text(other, text)))
        if got and (best is None or got[2] > best[0][2]):
            best = (got, other)
    if best is None:
        raise Refused("no run of shared words was found in the two files, so there is nothing to show")
    (here, there, _), other = best
    name = lambda p: re.sub(r"\.[A-Za-z0-9]+$", "", p.name)
    return {"say": "Showed the words the two files share.", "logged": "read both texts of a wall finding", "id": fid, "blob": blob,
            "a": dict(here, where="In “%s”" % name(ws / rel)), "b": dict(there, where="In “%s”" % name(other))}


def ledger_back_to_head(ws: Path) -> None:
    """Put System/walls-allowed.json back as the root repository's HEAD has it, in the index and on disk: what a
    ledger commit that failed leaves behind is neither staged for a later commit nor kept on disk."""
    rel = "System/walls-allowed.json"
    run = lambda *a: subprocess.run(["git", "-C", str(ws)] + list(a), capture_output=True, timeout=30)
    try:
        run("reset", "-q", "--", rel)
        if run("cat-file", "-e", "HEAD:" + rel).returncode == 0:
            run("checkout", "-q", "HEAD", "--", rel)
        else:
            (ws / rel).unlink(missing_ok=True)
    except (OSError, subprocess.SubprocessError):
        pass


def walls_allow(ws: Path, req: dict) -> dict:
    """The page's own `check.py allow` (#550): one finding in one file, against the file's blob, by `page`, committed alone.
    The page sends it after walls-look showed both texts; `blob` is the file as that look read it, and the allowance is
    refused when the file is not that now, so the user allows what they saw. Only a wording finding, the only kind whose
    texts walls-look shows. The ledger entry is check.py's allow_page; allow_may_write keeps refusing `page` for every other caller."""
    rel = walls_file(ws, req)
    fid, blob = walls_fid(req), req.get("blob")
    if not isinstance(blob, str) or not WALL_BLOB_RE.fullmatch(blob):
        raise Refused("name the file as it was shown")
    tool = walls_tool(ws)
    with held("page-action-walls-allow.lock", busy="another change to the allowed refusals is still running"):
        found, now = walls_findings(tool, ws, rel)
        hit = next((f for f in found if tool.finding_id(f) == fid), None)
        if hit is None:
            raise Refused("the wall check does not give that finding for this file now")
        if tool.finding_rule(hit) != "wording":
            raise Refused("only a match of wording is allowed from the page")
        if now != blob:
            raise Refused("the file has changed since you looked at it; look again before keeping it")
        code, said = tool.allow_page(ws, rel, fid, "page")
        if not code and "was not committed" in said:
            ledger_back_to_head(ws)      # a refusal leaves the ledger, on disk and in the index, as HEAD has it
            raise Refused(said)
    if code:
        raise Refused(said)
    return {"say": said, "written": True, "logged": "allowed one wording match once, from the page"}


def asks_how(ws: Path, args: list) -> None:
    """Before anything is written (#344): scaffold.py's own --check, and where it asks how a name is said, Refused
    with that question and nothing made. The answer is the request's `spoken` (a project's first thread's
    `thread_spoken`), so a name such as Q4 Planning is never made without the form it is heard as."""
    asked = scaffold(ws, *args, "--check").strip().splitlines()[1:]
    if asked:
        raise Refused(" ".join(l.strip() for l in asked) + " Make it in a session, with its spoken form (--spoken).")


def first_line(said: str) -> str:
    """What the page says of scaffold.py's report: its first line, which says what was done. The rest is for a
    terminal: what to commit by hand, a spoken form to ask for, a memory pointer, a flag to rebuild with."""
    return (said.strip().splitlines() or [""])[0].strip()


def expected_plan(req: dict) -> list:
    """`--expect-plan <digest>` for a rename or a move whose request carries `plan_digest`, the digest of the plan that was
    shown: scaffold.py makes the plan again under this zone's lock, just before it writes, and refuses when it differs.
    Nothing for a request with none."""
    value = req.get("plan_digest")
    if value is None:
        return []
    if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value):
        raise Refused("not a plan digest: say the digest the plan gave, or leave it out")
    return ["--expect-plan", value]


def renamed_here(ws: Path, zone: Path, project: str, thread: Optional[str], to: str, which: list, expect: list = ()) -> dict:
    """A rename from the page, finished here rather than left to the user
    (#184): scaffold.py renames and commits in the zone; then the old name,
    which it adds to System/context.md as a heard name, is committed there
    by name in the workspace's own repository, unless that file held other
    changes not committed, which are never filed under this commit (#183);
    the move is kept for the effort history (effort.py's moved.json), so the
    page's Time and Cost follow the new name. One line, and the zone's commit for Undo."""
    old = thread or project
    root_repo = (ws / ".git").exists()
    # The heard name goes to System/names.md once the workspace has it, else to System/context.md (#653).
    files = [ws / "System" / n for n in ("context.md", "names.md")]
    held = {f: root_repo and f.is_file() and uncommitted(ws, f) for f in files}
    before = {f: f.read_bytes() if f.is_file() else None for f in files}
    # A heard name decides how a spoken name is read in every zone: a remote assistant never adds one (#724).
    said = scaffold(ws, "rename", *which, "--to", to, *(["--no-alias"] if VIA == "remote" else []), *expect)
    code, head = git(zone, "rev-parse", "HEAD")      # a receipt holds the whole commit id, whoever asked (S6)
    made = head.strip() if code == 0 else ""
    rel_old = "Zones/%s/%s" % (zone.name, project + ("/Threads/" + thread if thread else ""))
    rel_new = "Zones/%s/%s" % (zone.name, project + "/Threads/" + to if thread else to)
    note = ""
    try:
        keep_move(ws, rel_old, rel_new)
    except OSError:
        note += " The page's time and cost for it start afresh under the new name."
    for context in files:
        added = context.is_file() and context.read_bytes() != before[context]
        if added and root_repo and not held[context]:
            try:
                commit(ws, context, before[context] or b"", ("Heard name %s for %s, renamed in %s" % (old, to, zone.name))[:200],
                       wall=wall_refusal(ws))
            except Refused as e:
                note += " Its old name is not kept as a heard one: %s." % str(e).rstrip(".")
        elif added and held[context]:
            note += (" Its old name is added as a heard one in System/%s, which had other changes not committed, "
                     "so it is left for you to commit." % context.name)
    if "Links written [[" in said:
        note += " Links that name only %s were left alone: another note in %s has that name too." % (old, zone.name)
    return {"say": "Renamed %s to %s.%s" % (old, to, note), "commit": made}


def moved_here(ws: Path, zone: Path, project: str, thread: str, to: str, which: list, expect: list = ()) -> dict:
    """A move from the page, a button or a session, finished here as a rename
    is: scaffold.py moves the thread and commits in the zone, and the effort
    history follows it there. One line, and
    the zone's commit for Undo. The assistant's memory pointer and a desk tab
    are not Garrick's to write, so the reply says that they still name the old
    path."""
    said = scaffold(ws, "move", *which, "--to", to, *expect)
    code, head = git(zone, "rev-parse", "HEAD")      # a receipt holds the whole commit id, whoever asked (S6)
    made = head.strip() if code == 0 else ""
    name = thread
    if (zone / to).is_dir():                                  # to, as the folder is spelled
        to = next((c.name for c in zone.iterdir() if c.name.lower() == to.lower()), to)
    # The effort history follows the thread inside scaffold.py, which also puts it
    # back when the move is undone; the memory pointer and a desk tab are not Garrick's to write.
    note = " A memory pointer or an open desk tab for it still names %s." % project
    left = next((l for l in said.splitlines() if l.startswith("Markdown links left as they are")), "")
    note += (" " + left) if left else ""
    return {"say": "Moved %s from %s to %s.%s" % (name, project, to, note), "commit": made}


def keep_move(ws: Path, old: str, new: str) -> None:
    """A folder renamed from the page, kept for the effort history in
    System/generated/moved.json, never committed: {"<old>": "<new>"}, each
    path from the workspace's root. effort.py reads it beside any `--moved`
    the page is built with; a move of a folder already moved follows on."""
    path = ws.joinpath(*EFFORT_MOVED)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    data = data if isinstance(data, dict) else {}
    data = {o: (new if n == old else n) for o, n in data.items() if isinstance(o, str) and isinstance(n, str)}
    if old != new:
        data[old] = new
    data.pop(new, None)                     # renamed back: its own name again
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".moved-", dir=str(path.parent))
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(json.dumps(data, indent=1, sort_keys=True, ensure_ascii=False) + "\n")
    os.replace(tmp, str(path))


# effort.py's MOVED, beside this file: where the moves made from the page are kept for it.
EFFORT_MOVED = ("System", "generated", "moved.json")


def touched_paths(said: str) -> tuple:
    """scaffold.py's reply without its last line `Touched: [...]`, and the
    paths from the zone that line lists; None when there is no such line."""
    lines = said.splitlines()
    if lines and lines[-1].startswith("Touched: "):
        try:
            found = json.loads(lines[-1][len("Touched: "):])
        except ValueError:
            found = None
        if isinstance(found, list) and all(isinstance(p, str) for p in found):
            return "\n".join(lines[:-1]).strip(), found
    return said, None


def uncommitted(zone: Path, path: Path) -> bool:
    """Whether `path` holds changes git has not committed, staged or not."""
    code, said = git(zone, "status", "--porcelain", "--", path.relative_to(zone).as_posix())
    return code == 0 and bool(said.strip())


def commit_new(zone: Path, paths: list, message: str, made: list, before: dict, moved: tuple = (), *,
               wall: Optional[str]) -> None:
    """Commit what scaffold.py made, by name: `paths`, from the zone, the new
    folder and the files it changed, and nothing else in the zone (#183).
    Refused, the files stay for the user; refused by the wall check, the reply
    is `wall` alone, as commit()'s is, and its "Nothing was written" holds
    (#172): `made`, the folders that were not there before the request, go,
    and each file in `before` gets back the bytes it held then, an edit from
    another session included. Nothing else is touched. If a file scaffold.py
    changed was edited meanwhile, all of it stays, as commit_all() leaves its
    notes. `moved` is what the request moved, (where it is now, where it
    was): refused for any reason, each goes back, and `before` with it, so a
    move is committed whole or not at all."""
    mine = {n: n.read_bytes() for n in before if n.is_file()}
    code, why = committing(zone, paths, message)
    if code != 0:
        unstage_after_lock(zone, *paths)         # waits for a lock three times as long as a commit does: no file is left staged
        # A lock that outlasted the wait: nothing was committed, so what was made goes as it does for the wall (N5).
        locked = code is not None and why.startswith(LOCK_REFUSAL)
        if moved:
            for now, was in moved:
                if now.exists() and not was.exists():
                    os.rename(str(now), str(was))
            for n, was in before.items():
                n.write_bytes(was)
            if wall and code is not None and WALL_LINE.match(why):
                raise Refused(wall)
            raise Refused("not committed, so nothing changed: %s" % why)
        if (wall and code is not None and WALL_LINE.match(why)) or locked:
            try:
                ours = all(n.read_bytes() == wrote for n, wrote in mine.items())
            except OSError:
                ours = False
            if not ours:
                raise Refused("made, but not committed. A note was edited meanwhile, so what was made was left as "
                              "it is; take it out, or commit it by hand")
            for n, was in before.items():
                n.write_bytes(was)
            for p in made:                      # the outermost first: a new Threads folder takes its thread with it
                shutil.rmtree(p, ignore_errors=True)
            raise Refused(why if locked else wall)
        if code is None:
            raise Refused("made, but not committed: %s. The files are there, unstaged; commit them by hand: that "
                          "commit waits for the check and goes through" % why.rstrip("."))
        raise Refused("made, but not committed: %s. The files are there; commit them when it is fixed" % why.rstrip("."))


# ---- Needs you, Continue, Ask something, the example (#175) ----
# Needs you is a record, not a view: one file per question Garrick asked, in
# the folder of the work it blocks, `Needs you/<YYMMDD> - <slug>.md`,
# committed with the zone. `status: open`, `answered` or `later`; each option
# is a line `- [<label>] <the next action it leads to>`. Answering sets the
# work's Next action to that option's action, ends its Where it stands with
# "Answered on <date>: <label>.", adds a dated entry ("Answered: <label>."), writes the file's new status, and commits the two in one commit.
# "Not now" puts it off to a later day, `later: <date>`, and the home shows it
# again that day.
NEEDS = "Needs you"
OPTION = re.compile(r"^\s*-\s+\[(?![ xX]\])([^\]]+)\]\s+(\S.*?)\s*$")
LABEL_MAX = 120
_HANDOFF = None


def handoff():
    """handoff.py, beside this file: Continue's and Ask something's way into Claude's desktop app."""
    global _HANDOFF
    if _HANDOFF is None:
        spec = importlib.util.spec_from_file_location("garrick_handoff", str(HERE / "handoff.py"))
        _HANDOFF = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(_HANDOFF)
    return _HANDOFF


def options(text: str) -> list:
    """A question's options, in its order: [(label, the action it leads to)]."""
    body = re.sub(r"\A---\n.*?\n---\n", "", text, count=1, flags=re.S)
    return [(m.group(1).strip(), m.group(2).strip()) for m in (OPTION.match(l) for l in body.splitlines()) if m]


def set_front(text: str, values: dict, drop=()) -> str:
    """The note with these frontmatter keys set, in place where each is, at
    the end where it is not, and the keys in `drop` taken out."""
    m = re.match(r"\A---\n(.*?)\n---\n", text, re.S)
    if not m:
        raise Refused("the note has no frontmatter")
    fm = m.group(1)
    for key in drop:
        fm = re.sub(r"(?m)^%s:.*(?:\n|\Z)" % re.escape(key), "", fm)
    for key, value in values.items():
        line = "%s: %s" % (key, value)
        if re.search(r"(?m)^%s:" % re.escape(key), fm):
            fm = re.sub(r"(?m)^%s:.*$" % re.escape(key), lambda _: line, fm, count=1)
        else:
            fm = fm.rstrip("\n") + "\n" + line
    return "---\n%s\n---\n%s" % (fm.strip("\n"), text[m.end():])


def quoted(value: str) -> str:
    """A frontmatter value that reads back as written, whatever its words."""
    return json.dumps(value, ensure_ascii=False)


def question(ws: Path, req: dict) -> tuple:
    """(zone, the question's file, the note of the work it blocks, its parts
    from the zone, the work's name). The file must sit in a `Needs you` folder
    beside a thread note, or beside the hub of a project that is one thread."""
    zone = zone_dir(ws, req.get("zone"))
    q = live_note(zone, req.get("file"))
    if q.parent.name != NEEDS:
        raise Refused("that is not a question Garrick asked")
    work = q.parent.parent
    note = work / (work.name + ".md")
    if not note.is_file():
        raise Refused("the work this question is for is not there any more")
    parts = note.relative_to(zone).parts
    if not ((len(parts) == 4 and parts[1] == "Threads") or len(parts) == 2):
        raise Refused("that question is not in a piece of work's folder")
    return zone, q, note, parts, work_name(zone, parts)


_WORK = {}


def work_reader(zone: Path):
    """work.py, the one reader of the piece of work: the workspace's own copy in System/tools, else the one beside
    this extra (an installed System/status sits next to System/tools), else the clone's template."""
    for tools in (zone.parent.parent / "System" / "tools", HERE.parent / "tools", HERE.parent.parent / "template" / "System" / "tools"):
        src = tools / "work.py"
        if src.is_file():
            if src not in _WORK:
                spec = importlib.util.spec_from_file_location("garrick_work_page", str(src))
                _WORK[src] = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(_WORK[src])
            return _WORK[src]
    raise Refused("System/tools/work.py is missing; update Garrick")


def project_threads(zone: Path, project: str) -> list:
    """The records of a project's threads, from the reader."""
    reader = work_reader(zone)
    folder = zone / project
    return [r for r in reader.project_pieces(zone.parent.parent, zone, folder) if r.thread] if folder.is_dir() else []


def work_name(zone: Path, parts: tuple) -> str:
    """A piece of work as the home names it: the project's name for a project
    that is one thread, "Project, Thread" where it has more than one, or where
    the hub keeps its own resume point beside the thread."""
    if len(parts) == 2:
        return parts[0]
    reader = work_reader(zone)
    found = reader.project_pieces(zone.parent.parent, zone, zone / parts[0]) if (zone / parts[0]).is_dir() else []
    if len([r for r in found if r.thread]) <= 1 and not any(r.beside for r in found):
        return parts[0]
    return "%s, %s" % (parts[0], parts[2])


def say_name(ws: Path, zone: Path, parts: tuple) -> str:
    """The name Continue asks about, "Where am I on <it>?": the name the home
    shows (work_name()), but for a thread of a project with several, the
    shortest that is unique, as the threads skill says it (#180): the thread
    alone when no other thread in any zone, live or parked, has its name;
    else project and thread; else the zone first as well. A project that is
    one thread keeps the project's name, which is what the home calls it."""
    name = work_name(zone, parts)
    if len(parts) != 4 or name == parts[0]:
        return name
    thread, project = parts[2].casefold(), parts[0].casefold()
    seen = []
    for project_records in work_reader(zone).by_project(work_reader(zone).pieces(ws)).values():
        threads = [r for r in project_records if r.thread]
        # A project with no thread notes is its own thread, by its name.
        for r in threads or [r for r in project_records if r.own or r.kind == "heading"]:
            if r.status not in ("done", "closed", "archived", "complete", "completed"):
                seen.append((r.zone, r.project.casefold(), (r.thread or r.project).casefold()))
    same = [s for s in seen if s[2] == thread]
    if len(same) <= 1:
        return parts[2]
    return name if sum(s[1] == project for s in same) <= 1 else "%s, %s" % (zone.name, name)


def open_question(q: Path) -> str:
    text = q.read_text(encoding="utf-8")
    state = front(q).get("status", "open")
    if state == "answered":
        raise Refused("that question is already answered")
    if state not in ("open", "later"):
        raise Refused("that question is %s, not open" % state)
    return text


def answer_question(ws: Path, req: dict, today: dt.date) -> str:
    """Answer a Needs you question by one of its options: the work's Next
    action becomes what the option leads to, a dated entry says so, the
    question says it was answered, and the two are committed in one commit."""
    zone, q, note, parts, name = question(ws, req)
    label = answer(req, "label", most=LABEL_MAX)
    words = answer(req, "text", required=False)
    with zone_lock(zone):
        text = open_question(q)
        own = hub_value(q, "own")
        chosen = next(((l, a) for l, a in options(text) if l.casefold() == label.casefold()), None)
        if own and label.casefold() == own.casefold():
            # The answer in the user's own words (#182): what they write is the next step.
            if not words:
                raise Refused("say what the next step is, in your own words")
            chosen = (own, words)
        elif words:
            raise Refused("only %s takes words of your own" % (own or "an answer in Claude"))
        if chosen is None:
            raise Refused("that question has no answer called %r" % label)
        q_before, n_before = q.read_bytes(), note.read_bytes()
        steps = steps_lib(zone)
        held = ledger_bytes(zone, steps)
        written = answered_note(n_before.decode("utf-8"), chosen[1], chosen[0], today, name)
        written, listed = said_next(ws, zone, note, chosen[1], written)              # the answer is the next step now
        q_now = set_front(q_before.decode("utf-8"), {"status": "answered", "answer": quoted(chosen[0]), "answered": today.isoformat()}, drop=("later",))
        put_all(steps, listed + [(note, n_before, written.encode("utf-8")), (q, q_before, q_now.encode("utf-8"))])
        try:
            commit_all(zone, [(note, n_before), (q, q_before)] + [(p, had) for p, had, _ in listed if p != held[0]],
                       ("%s: answered %s" % (name, chosen[0]))[:200], wall=wall_refusal(ws))
        except Refused:
            put_ledger(zone, held)
            raise
    key = "%s/%s" % (zone.name, note.relative_to(zone).as_posix())
    kept = your_work().first_looks(ws).get(key)
    if isinstance(kept, dict) and kept.get("question") == q.relative_to(zone).as_posix():
        # A first look's next step confirmed or put in the user's words: the request Continue asks follows it.
        if own and chosen[0] == own:
            your_work().keep_first_look(ws, key, request="Help me with the next step on %s: %s" % (name, chosen[1]))
        return "Noted. Next for %s: %s. Continue in Claude starts on it" % (name, said_text(chosen[1]))
    return "Noted: %s. Next for %s: %s" % (chosen[0], name, said_text(chosen[1]))


_INBOX = None


def inbox_module():
    """inbox_run.py, beside this file: Process the Inbox in the background (#634)."""
    global _INBOX
    if _INBOX is None:
        sys.path.insert(0, str(HERE))
        spec = importlib.util.spec_from_file_location("garrick_inbox_run", str(HERE / "inbox_run.py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _INBOX = mod
    return _INBOX


def inbox_run_start(ws: Path) -> object:
    """*Process the Inbox* (#634): one background run at the workspace root, started and not waited for. Page only. With the
    background assistant unavailable the reply says so (`unavailable`) and the app opens a visible session as before; a run
    already going says so and starts nothing."""
    got = inbox_module().start(ws)
    if got.get("busy"):
        raise Refused(got["say"])
    return got


def intake_answer(ws: Path, req: dict, today: dt.date) -> object:
    """The answer to a question an unattended `intake` run asked (#634): a file in `Zones/<Zone>/Needs you/` that names the item
    waiting in that zone's Inbox. An option files that one item in the background, with the same limits as the run itself;
    *Not now* puts the question off to tomorrow. Page only. The question is read from its file, never from the request."""
    zone = zone_dir(ws, req.get("zone"))
    name = req.get("file")
    if not isinstance(name, str) or not re.fullmatch(r"%s/[^/\\\0]+\.md" % re.escape(NEEDS), name) or name.split("/")[1].startswith((".", "_")):
        raise Refused("that is not a question Garrick asked")
    q = zone / NEEDS / name.split("/", 1)[1]
    if q.is_symlink() or not q.is_file() or (zone / NEEDS).is_symlink():
        raise Refused("that question is not there any more; the page rebuilds now")
    label = answer(req, "label", most=LABEL_MAX)
    text = open_question(q)
    if not inbox_module().item_of(text):
        raise Refused("that question is not one an inbox run asked")
    if label.casefold() == "not now":
        day = today + dt.timedelta(days=1)
        with zone_lock(zone):
            before = q.read_bytes()
            q.write_text(set_front(open_question(q), {"status": "later", "later": day.isoformat()}), encoding="utf-8")
            commit(zone, q, before, "Inbox question put off to %s" % day.isoformat(), wall=wall_refusal(ws))
        return "Put off until tomorrow. It will be back then"
    chosen = next((l for l, _ in options(text) if l.casefold() == label.casefold()), None)
    if chosen is None:
        raise Refused("that question has no answer called %r" % label)
    got = inbox_module().start(ws, {"zone": zone.name, "file": name.split("/", 1)[1], "label": chosen})
    if got.get("busy"):
        raise Refused(got["say"])
    return got


def answered_note(text: str, step: str, label: str, today: dt.date, name: str) -> str:
    """The work's note with its Next action set to `step`, `updated:` moved
    and a dated entry, newest first, as a wrap writes one."""
    m = re.match(r"\A---\n(.*?)\n---\n", text, re.S)
    if not m:
        raise Refused("%s has no frontmatter" % name)
    status = re.search(r"(?m)^status:\s*(\S+)", m.group(1))
    if status and status.group(1).lower() == "done":
        raise Refused("%s is finished" % name)
    text = set_front(text, {"updated": today.isoformat()})
    m = re.match(r"\A---\n(.*?)\n---\n", text, re.S)
    body = text[m.end():]
    span = resume_block(body)
    if not span:
        raise Refused("%s has no Resume here block to write the answer in" % name)
    lines = body[span[0]:span[1]].split("\n")
    rows = [i for i, x in enumerate(lines) if x.lstrip().startswith("|")]
    if not rows:
        lines += ["| | |", "|---|---|"]
        rows = [len(lines) - 2, len(lines) - 1]
    set_row(lines, rows, "Next action", step, after=None)
    said_answered(lines, today, label)
    body = body[:span[0]] + "\n".join(lines) + body[span[1]:]
    body = dated_entry(body, today, "Answered: %s." % label.rstrip("."))
    return text[:m.end()] + body


ANSWERED_SENTENCE = re.compile(r" ?Answered on \d{1,2} [A-Z][a-z]+ \d{4}: (?:(?!\. ).)+\.$")


def said_answered(lines: list, today: dt.date, label: str) -> None:
    """The block's Where it stands, which said the work waits in Needs you,
    now saying it was answered: one sentence at the end of its paragraph, in
    place of the one an earlier answer added there. Nothing else the user
    wrote is touched. With no such paragraph, the sentence is one."""
    said = "Answered on %d %s %d: %s." % (today.day, MONTHS[today.month - 1], today.year, label.rstrip("."))
    first = next((i for i, x in enumerate(lines) if x.strip()), None)
    if first is None or lines[first].lstrip().startswith("|"):
        at = 0 if first is None else first
        lines[at:at] = ["", said, ""] if at == 0 else [said, ""]
        return
    last = first
    while last + 1 < len(lines) and lines[last + 1].strip() and not lines[last + 1].lstrip().startswith("|"):
        last += 1
    kept = ANSWERED_SENTENCE.sub("", lines[last].rstrip())
    lines[last] = (kept + " " + said) if kept.strip() else said


def put_off(ws: Path, req: dict, today: dt.date) -> str:
    """"Not now": the question set aside to a later day, tomorrow unless
    `until` names one, and back on the home that day."""
    zone, q, _, _, name = question(ws, req)
    until = req.get("until")
    if until in (None, ""):
        day = today + dt.timedelta(days=1)
    else:
        try:
            day = dt.date.fromisoformat(until) if isinstance(until, str) else None
        except ValueError:
            day = None
        if day is None or day <= today:
            raise Refused("not a later day: %r" % (until,))
    with zone_lock(zone):
        text = open_question(q)
        before = q.read_bytes()
        q.write_text(set_front(text, {"status": "later", "later": day.isoformat()}), encoding="utf-8")
        commit(zone, q, before, ("%s: question put off to %s" % (name, day.isoformat()))[:200], wall=wall_refusal(ws))
    when = "tomorrow" if day == today + dt.timedelta(days=1) else "%s %d %s" % (day.strftime("%A"), day.day, MONTHS[day.month - 1])
    return "Put off until %s. It will be back then" % when


# ---------------------------------------------------------------------------
# Wiki questions (#224): answered, put off, closed, worked in
# ---------------------------------------------------------------------------
#
# A wiki question is a file, Wikis/<Wiki>/questions/<YYMMDD> - <slug>.md. The
# user's answer is a raw record first, Wikis/<Wiki>/raw/answers/<YYMMDD> -
# <slug>.md, never edited after; only then does the question change. These
# verbs write those two files and nothing else, and commit nothing: a wiki's
# commit is the skill's. They read the walls as check.py does and fail closed:
# a question or a page they cannot read plainly is not used.
WIKI_NAMES = ("Meetings", "Knowledge")
WIKI_QUESTION_DIR = "questions"
WIKI_ANSWER_DIR = ("raw", "answers")
WORDS_MAX = 4000
BOLD_LINE = re.compile(r"(?m)^\s*\*\*(.+)\*\*\s*$")
WIKI_DECISION_DIR = ("wiki", "decisions")
DECISION_SECTIONS = ("Decision", "Assumptions", "Options turned down", "Revisit when")
NO_DECISION = ("a Knowledge question has no zone and no parties for a decision to carry, so nothing was written. "
               "Answer it, put it off or close it instead")
NOT_SET = "Not set yet. The assistant may propose some, each marked *Proposed*; you settle what stays."


def wall_sentence(ws: Path) -> str:
    """The rule's sentence, from operations.py's one copy. Without it the wall
    cannot be said, so nothing is done (fail closed)."""
    said = wall_refusal(ws)
    if not said:
        raise Refused("this workspace's operations.py cannot say the wall sentence, so nothing was written")
    return said


def tags_of(value) -> list:
    """A frontmatter value as a list of party tags, as written."""
    items = value if isinstance(value, list) else [value]
    return [str(v).strip() for v in items if v is not None and str(v).strip()]


def bare_tag(lib, tag: str) -> str:
    return lib.strip_tag(tag) if callable(getattr(lib, "strip_tag", None)) else tag


class WikiQuestion:
    """One wiki question as the walls read it: where it is, its text and frontmatter."""

    def __init__(self, ws: Path, req: dict):
        self.ws = ws
        wiki = req.get("wiki")
        if wiki not in WIKI_NAMES:
            raise Refused("no wiki called %s; the wikis with questions are %s" % (wiki, " and ".join(WIKI_NAMES)))
        self.name = wiki
        self.dir = (ws / "Wikis" / wiki).resolve()
        if self.dir.parent != (ws / "Wikis").resolve() or not self.dir.is_dir():
            raise Refused("no wiki called %s" % wiki)
        rel = req.get("file")
        if not isinstance(rel, str) or not rel.endswith(".md") or rel.startswith(("/", "~")):
            raise Refused("not a question")
        asked = (self.dir / WIKI_QUESTION_DIR).resolve()
        path = (self.dir / rel).resolve()
        if asked not in path.parents or not path.is_file() or SKIP & set(path.relative_to(asked).parts):
            raise Refused("that question is not in %s any more" % (WIKI_QUESTION_DIR + "/"))
        self.path = path
        self.lib = prefs().lib(ws)
        if self.lib is None or not all(callable(getattr(self.lib, n, None)) for n in
                                       ("parse_frontmatter_text", "frontmatter_form_problem", "load_context", "zone_of")):
            raise Refused("this workspace's garrick_lib.py cannot read the walls, so nothing was written")
        self.reload()

    def reload(self) -> None:
        try:
            self.text = self.path.read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            raise Refused("that question cannot be read")
        if self.lib.frontmatter_form_problem(self.text):
            raise Refused("that question's frontmatter cannot be read plainly, so nothing was written")
        self.fm = self.lib.parse_frontmatter_text(self.text)
        if self.fm.get("type") != "question":
            raise Refused("that file is not a question")
        self.status = str(self.fm.get("status") or "").strip().lower()
        found = BOLD_LINE.search(self.text)
        self.bold = found.group(0).strip() if found else ""

    @property
    def context(self) -> dict:
        return self.lib.load_context(self.ws)

    def parties(self) -> list:
        return [bare_tag(self.lib, t) for t in tags_of(self.fm.get("parties"))]

    def stem(self) -> str:
        return self.path.stem


def question_zone(q: WikiQuestion, wall: str) -> str:
    """The question's own zone, checked: a Meetings question names a zone of the Zones table. A Knowledge question
    names none. Anything else is refused. `parties:` is an index and is not read as a wall."""
    zone = q.fm.get("zone")
    if q.name == "Knowledge":
        if zone not in (None, ""):
            raise Refused("a Knowledge question carries no zone, so nothing was written")
        return ""
    if not isinstance(zone, str) or zone.strip() not in zone_names(q.ws):
        raise Refused("that question is unfinished, with no zone it can be read by, so nothing was written")
    return zone.strip()


def page_target(q: WikiQuestion, link: str) -> Optional[Path]:
    """The file a `pages:` link names, inside the question's own wiki, or None."""
    m = re.fullmatch(r"\[\[([^\]|#]+)(?:[#|][^\]]*)?\]\]", link.strip())
    if not m:
        return None
    target = m.group(1).strip()
    if target.startswith(("/", "~")) or ".." in Path(target).parts:
        return None
    for name in (target, target + ".md"):
        p = (q.dir / name).resolve()
        # Only a page of the wiki's own wiki/ folder: never a raw record, a
        # question or the question's own answer.
        if p.is_file() and (q.dir / "wiki").resolve() in p.parents and p.suffix.lower() == ".md":
            return p
    return None


def page_zone_of(q: WikiQuestion, page: Path) -> Optional[str]:
    """The zone a Meetings page is filed in, or None when it has none the Zones table knows or is not plain."""
    try:
        if q.lib.frontmatter_form_problem(page.read_text(encoding="utf-8")):
            return None
    except (OSError, UnicodeError):
        return None
    return page_zone(q.lib, q.ws, page)


def refuse_pages_of_another_zone(q: WikiQuestion, wall: str) -> None:
    """A Meetings question may not name a page of another walled zone: the question would carry that zone's
    material into its own. Refused with the rule's sentence, naming nothing, before anything is written. A page
    with no zone, or one that is not there, is not refused here: the work-in step holds it back all the same."""
    if q.name == "Knowledge":
        return
    mine = question_zone(q, wall)
    for link in tags_of(q.fm.get("pages")):
        p = page_target(q, link)
        if p is None:
            continue
        there = page_zone_of(q, p)
        if there and there != mine and (not callable(getattr(q.lib, "walled", None)) or q.lib.walled(q.context, there)):
            raise Refused(wall)


def question_pages(q: WikiQuestion, wall: str) -> tuple:
    """(the pages the answer may change, how many were held back, how many are
    not there). A page of another zone, or one with no zone, is held back. A
    Knowledge question has no zone: every page it names is one it may change."""
    mine = question_zone(q, wall)
    links = tags_of(q.fm.get("pages"))
    pages, missing = [], 0
    for link in links:
        p = page_target(q, link)
        if p is None:
            missing += 1
        elif p not in pages:
            pages.append(p)
    if q.name == "Knowledge":
        return pages, 0, missing
    allowed, held = [], 0
    for p in pages:
        if page_zone_of(q, p) == mine:
            allowed.append(p)
        else:
            held += 1
    # A page that is not there looks like a page held back, so that a `pages:` list cannot be used to ask
    # whether a page of another zone exists.
    return allowed, held + missing, 0


def answer_slug(stem: str) -> str:
    """The question's name without its date: the raw answer is dated by the
    day it was given and named by what it answers."""
    slug = re.sub(r"^\d{6} - ", "", stem)
    slug = re.sub(r"[^\w\- ]", "", slug).strip()
    return slug or "answer"


def fence_for(words: str) -> str:
    longest = max([len(r) for r in re.findall(r"`+", words)] or [0])
    return "`" * max(3, longest + 1)


def raw_answer_text(q: WikiQuestion, words: str, today: dt.date, tags: list, outcome: str = "") -> str:
    where = ["type: answer", "answered: %s" % today.isoformat()]
    if outcome:
        where.append("outcome: %s" % outcome)       # `decision`: the record check.py asks for before a decision's status moves
    if q.name == "Meetings":
        where += ["zone: %s" % str(q.fm.get("zone")).strip()] + (["parties: [%s]" % ", ".join(tags)] if tags else [])
    where.append("question: %s" % quoted("[[%s]]" % q.path.relative_to(q.dir).with_suffix("").as_posix()))
    fence = fence_for(words)
    return ("---\n%s\n---\n\nQuestion: %s\n\nAnswered on %s, in the user's own words:\n\n%s\n%s\n%s\n"
            % ("\n".join(where), q.bold.strip("*").strip(), today.isoformat(), fence, words, fence))


def write_new(path: Path, text: str) -> None:
    """A file that did not exist, made whole or not at all: exclusive, so a
    raw record already there is never touched."""
    fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
    except BaseException:
        try:
            path.unlink()               # half a record is no record
        except OSError:
            pass
        raise


def file_raw_answer(q: WikiQuestion, today: dt.date, words: str, tags: list, outcome: str = "") -> Path:
    folder = q.dir.joinpath(*WIKI_ANSWER_DIR)
    tx_dirs(folder)
    folder.mkdir(parents=True, exist_ok=True)
    if folder.resolve() != folder or q.dir not in folder.parents:
        raise Refused("raw/answers is not a plain folder of this wiki, so nothing was written")
    body = raw_answer_text(q, words, today, tags, outcome)
    base = "%s - %s" % (today.strftime("%y%m%d"), answer_slug(q.stem()))
    for n in range(1, 10):
        path = folder / ("%s.md" % base if n == 1 else "%s-%d.md" % (base, n))
        try:
            write_new(path, body)
            tx_made(path)
            return path
        except FileExistsError:
            continue
    raise Refused("nine answers to this question are already filed today, so nothing was written")


def decision_text(q: WikiQuestion, words: str, today: dt.date, tags: list, record: str) -> str:
    """The decision page: its question's zone, and its parties as the index they are, copied exactly,
    status valid (the user's own save is the act that settles it), and the
    user's words under Decision, fenced so nothing in them can open a section."""
    title = q.bold.strip("*").strip()
    where = ["type: decision", "title: %s" % quoted(title), "status: valid", "decided: %s" % today.isoformat(),
             "zone: %s" % str(q.fm.get("zone")).strip()] + (["parties: [%s]" % ", ".join(tags)] if tags else []) + [
             "source: %s" % quoted("[[%s]]" % record),
             "question: %s" % quoted(q.path.relative_to(q.dir).with_suffix("").as_posix()),
             "created: %s" % today.isoformat(), "updated: %s" % today.isoformat()]
    fence = fence_for(words)
    return ("---\n%s\n---\n\n# %s\n\n## Decision\n\n%s\n%s\n%s\n\n## Assumptions\n\n%s\n\n"
            "## Options turned down\n\n%s\n\n## Revisit when\n\n%s\n"
            % ("\n".join(where), title, fence, words, fence, NOT_SET, NOT_SET, NOT_SET))


def file_decision(q: WikiQuestion, today: dt.date, words: str, tags: list, record: str) -> Path:
    folder = q.dir.joinpath(*WIKI_DECISION_DIR)
    tx_dirs(folder)
    folder.mkdir(parents=True, exist_ok=True)
    if folder.resolve() != folder or q.dir not in folder.parents:
        raise Refused("wiki/decisions is not a plain folder of this wiki, so nothing was written")
    body = decision_text(q, words, today, tags, record)
    base = "%s - %s" % (today.strftime("%y%m%d"), answer_slug(q.stem()))
    for n in range(1, 10):
        path = folder / ("%s.md" % base if n == 1 else "%s-%d.md" % (base, n))
        try:
            write_new(path, body)
            tx_made(path)
            return path
        except FileExistsError:
            continue
    raise Refused("nine decisions on this question are already filed today, so nothing was written")


def wiki_words(req: dict) -> str:
    words = req.get("words")
    if not isinstance(words, str) or not words.strip():
        raise Refused("say the answer, in your own words")
    words = words.strip()
    if len(words) > WORDS_MAX or "\0" in words:
        raise Refused("the answer is too long to file: at most %d characters, no control characters" % WORDS_MAX)
    return words


def write_question(path: Path, text: str) -> None:
    tx_watch(path)
    path.write_text(text, encoding="utf-8")


def open_section_slug(title: str, line: str) -> str:
    words = re.findall(r"[a-z0-9]+", ("%s %s" % (title, line)).lower())
    slug = "-".join(words)[:60].strip("-")
    return slug or "open-line"


def open_section_text(row: dict, today: dt.date, meetings: bool) -> str:
    where = ["type: question", "asked: %s" % today.isoformat(), "status: open"]
    if meetings:
        where.append("zone: %s" % row["zone"])
        if row["parties"]:
            where.append("parties: [%s]" % ", ".join(row["parties"]))
    link = quoted("[[%s]]" % row["page"])
    where += ["origin: %s" % link, "pages: [%s]" % link]
    return ("---\n%s\n---\n\n**%s**\n\nThe page lists this under Open, and nothing on the page has changed. "
            "Answer it, put it off or close it; the page changes only once the answer is worked in.\n"
            % ("\n".join(where), row["bold"]))


def open_section_rows(ws: Path, wiki: str, wall: str, only: Optional[list]) -> list:
    """The open-section rows of a wiki, as wiki_lint.py reads them, each
    proposal checked the way a question's own fields are: one zone the workspace
    has. `parties:` is an index and is copied, never read as a wall. A row that
    fails is skipped, and nothing about the other zone is named."""
    tool = Path(ws) / "System" / "tools" / "wiki_lint.py"
    lib = prefs().lib(ws)
    if not tool.is_file() or lib is None or not all(callable(getattr(lib, n, None)) for n in
                                                     ("parse_frontmatter_text", "frontmatter_form_problem", "load_context", "zone_of")):
        raise Refused("this workspace's wiki_lint.py or garrick_lib.py cannot read the pages, so nothing was written")
    import importlib.util
    spec = importlib.util.spec_from_file_location("wiki_lint_for_open_sections", str(tool))
    mod = importlib.util.module_from_spec(spec)
    saved = list(sys.path)
    try:
        sys.path.insert(0, str(tool.parent))
        spec.loader.exec_module(mod)
    except Exception:
        raise Refused("this workspace's wiki_lint.py cannot be read, so nothing was written")
    finally:
        sys.path[:] = saved
    if not callable(getattr(mod, "open_sections", None)):
        raise Refused("this workspace's wiki_lint.py does not list open sections, so nothing was written")
    rows = mod.open_sections(Path(ws) / "Wikis" / wiki)
    if only is not None:
        rows = [r for r in rows if r["page"] in only]
    zones = zone_names(ws)
    for r in rows:
        if wiki != "Meetings":
            continue
        # A page in two zones, in none, or in one the Zones table does not know gets no question, and the
        # reader is told only the rule's sentence: nothing says which zone, or that another page exists.
        if r["state"] == "skipped" and r["reason"].startswith(("it names more than one zone", "it has no zone")):
            r["reason"] = wall
        elif r["state"] == "propose" and r["zone"] not in zones:
            r.update(state="skipped", reason=wall)
        elif r["state"] == "propose":
            r["parties"] = [t.strip() for t in r["parties"]]
    return rows


def open_sections_act(ws: Path, req: dict, today: dt.date) -> str:
    wiki = req.get("wiki")
    if wiki not in WIKI_NAMES:
        raise Refused("no wiki called %s; the wikis with questions are %s" % (wiki, " and ".join(WIKI_NAMES)))
    if not (Path(ws) / "Wikis" / wiki / "wiki").is_dir():
        raise Refused("no wiki called %s" % wiki)
    only = req.get("pages")
    if isinstance(only, str):                   # typed in a terminal: --pages "a,b"
        only = [x.strip() for x in only.split(",") if x.strip()]
    if only is not None and not (isinstance(only, list) and all(isinstance(x, str) for x in only)):
        raise Refused("pages is a list of page names")
    confirm = req.get("confirm")
    if confirm == "true":                       # typed in a terminal: --confirm true
        confirm = True
    if confirm not in (None, False, True):
        raise Refused("confirm is true or left out")
    wall = wall_sentence(ws)
    meetings = wiki == "Meetings"

    def group_of(r):
        return r["zone"]

    def say(rows):
        todo = [r for r in rows if r["state"] == "propose"]
        groups = sorted({group_of(r) for r in todo})
        lines = ["%d open line%s would become a question, in %d group%s. Ask once per group, never for two together."
                 % (len(todo), "" if len(todo) == 1 else "s", len(groups), "" if len(groups) == 1 else "s")]
        for g in groups:
            lines.append("Group%s:" % (" (%s)" % g if meetings else ""))
            lines += ["  %s: %s" % (r["page"], r["line"]) for r in todo if group_of(r) == g]
        done = sum(r["state"] == "converted" for r in rows)
        if done:
            lines.append("%d already asked." % done)
        for r in rows:
            if r["state"] == "skipped" and r["reason"] != wall:
                lines.append("No question for %s: %s." % (r["page"], r["reason"]))
        if any(r["state"] == "skipped" and r["reason"] == wall for r in rows):
            lines.append(wall)
        return lines
    if confirm is not True:
        return "\n".join(say(open_section_rows(ws, wiki, wall, only)))
    with held("question-%s.lock" % wiki, busy="another question in %s is still being written" % wiki):
        rows = [r for r in open_section_rows(ws, wiki, wall, only) if r["state"] == "propose"]
        if not rows:
            return "Nothing to write. No open line is waiting for a question"
        if len({group_of(r) for r in rows}) > 1:
            raise Refused("those lines belong to more than one zone, so nothing was written. "
                          "Confirm one group at a time, naming its pages")
        folder = Path(ws) / "Wikis" / wiki / WIKI_QUESTION_DIR
        used = set()

        def write_all(w):
            tx_dirs(folder)
            folder.mkdir(parents=True, exist_ok=True)
            if folder.resolve() != folder or folder.parent.parent != Path(ws).resolve() / "Wikis":
                raise Refused("questions is not a plain folder of this wiki, so nothing was written")
            made = 0
            for r in rows:
                if r["bold"] in used:
                    continue
                used.add(r["bold"])
                base = "%s - %s" % (today.strftime("%y%m%d"), open_section_slug(r["title"], r["line"]))
                for n in range(1, 100):
                    path = folder / ("%s.md" % base if n == 1 else "%s-%d.md" % (base, n))
                    try:
                        write_new(path, open_section_text(r, today, meetings))
                    except FileExistsError:
                        continue
                    tx_made(path)
                    made += 1
                    break
                else:
                    raise Refused("too many questions with one name today, so nothing was written")
            return "%d question%s written in %s/questions. No page was changed" % (made, "" if made == 1 else "s", wiki)
        return transaction(ws, write_all)


def wiki_question_act(ws: Path, req: dict, today: dt.date) -> str:
    verb = req["verb"]
    if verb == "question-open-sections":
        return open_sections_act(ws, req, today)
    wall = wall_sentence(ws)
    q = WikiQuestion(ws, req)
    if verb in ("question-work", "question-done"):
        return wiki_work(ws, q, req, today, wall)
    with held("question-%s.lock" % q.name, busy="another question in %s is still being written" % q.name):
        q.reload()
        if q.status not in ("open", "later"):
            raise Refused("that question is %s, not open" % (q.status or "unreadable"))
        zone = question_zone(q, wall)
        tags = q.parties()              # the index the answer carries: a name, never a wall
        question_pages(q, wall)
        refuse_pages_of_another_zone(q, wall)
        if verb == "question-decide":
            if q.name != "Meetings" or not zone:
                raise Refused(NO_DECISION)
            if not View(ws, q.lib, zone).ok(zone):
                raise Refused(wall)
            words = wiki_words(req)
            set_front(q.text, {"status": "answered"})

            def decide(w):
                # Both files or neither: a failure anywhere puts every file back, the raw answer too.
                record = file_raw_answer(q, today, words, tags, "decision")
                stem = record.relative_to(q.dir).with_suffix("").as_posix()
                page = file_decision(q, today, words, tags, stem)
                decided = page.relative_to(q.dir).with_suffix("").as_posix()
                write_question(q.path, set_front(q.text, {"status": "answered", "answer": quoted("[[%s]]" % stem),
                                                          "answered": today.isoformat(), "decision": quoted("[[%s]]" % decided)},
                                                 drop=("later",)))
                return ("Recorded as a decision. Your words are filed as %s and the decision as %s. "
                        "The pages change when you say work them in" % (stem, decided))
            return transaction(ws, decide)
        if verb == "question-close":
            def close(w):
                write_question(q.path, set_front(q.text, {"status": "closed", "closed": today.isoformat()}, drop=("later",)))
                return "Closed. Nothing was worked in"
            return transaction(ws, close)
        if verb == "question-later":
            until = req.get("until")
            try:
                day = dt.date.fromisoformat(until) if isinstance(until, str) else None
            except ValueError:
                day = None
            if day is None or day <= today:
                raise Refused("not a later day: %r" % (until,))

            def put_off_until(w):
                write_question(q.path, set_front(q.text, {"status": "later", "later": day.isoformat()}))
                return "Put off until %s %d %s. It is hidden until then" % (day.strftime("%A"), day.day, MONTHS[day.month - 1])
            return transaction(ws, put_off_until)
        words = wiki_words(req)
        # A question that cannot be rewritten stops here, with nothing written.
        set_front(q.text, {"status": "answered"})

        def file_answer(w):
            path = file_raw_answer(q, today, words, tags)
            stem = path.relative_to(q.dir).with_suffix("").as_posix()
            try:
                write_question(q.path, set_front(q.text, {"status": "answered", "answer": quoted("[[%s]]" % stem),
                                                          "answered": today.isoformat()}, drop=("later",)))
            except Exception as e:
                raise KeepRecord("the answer is filed as %s, but the question could not be updated (%s: %s); "
                                 "the record stays" % (stem, type(e).__name__, e))
            return "Noted. Your words are filed as %s. The pages change when you say work them in" % stem
        return transaction(ws, file_answer)


def own_record(q: WikiQuestion, wall: str) -> str:
    """The raw answer an answered question points at, as a link target, only
    when it is this question's own: a record of type answer, in raw/answers/,
    with the question's zone and parties and a `question:` link that lands on
    this very file. Anything else is refused before a name is printed: a
    Meetings question with the wall sentence, a Knowledge one plainly."""
    refuse = Refused(wall if q.name == "Meetings" else "that question's answer is not a record of this question")
    answered = tags_of(q.fm.get("answer"))
    m = re.fullmatch(r"\[\[(raw/answers/[^\]|#]+)\]\]", answered[0]) if len(answered) == 1 else None
    if not m:
        raise Refused("that question points at no raw answer, so there is nothing to cite")
    folder = q.dir.joinpath(*WIKI_ANSWER_DIR).resolve()
    candidate = (q.dir / (m.group(1) + ".md")).resolve()
    if not candidate.is_file() or folder not in candidate.parents:
        raise Refused("that question points at no raw answer, so there is nothing to cite")
    try:
        text = candidate.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        raise refuse
    if q.lib.frontmatter_form_problem(text):
        raise refuse
    fm = q.lib.parse_frontmatter_text(text)
    if fm.get("type") != "answer":
        raise refuse
    if q.name == "Meetings":
        zone = fm.get("zone")
        if not isinstance(zone, str) or zone.strip() != str(q.fm.get("zone")).strip():
            raise refuse
    elif fm.get("zone") not in (None, ""):
        raise refuse
    link = tags_of(fm.get("question"))
    target = re.fullmatch(r"\[\[([^\]|#]+)\]\]", link[0]) if len(link) == 1 else None
    if not target:
        raise refuse
    for name in (target.group(1).strip(), target.group(1).strip() + ".md"):
        if (q.dir / name).resolve() == q.path:
            return m.group(1)
    raise refuse


def wiki_work(ws: Path, q: WikiQuestion, req: dict, today: dt.date, wall: str) -> str:
    """Read only (question-work): what an answered question may change, and the
    record to cite. question-done: it is marked done."""
    if q.status != "answered":
        raise Refused("that question is %s, not answered" % (q.status or "unreadable"))
    record = own_record(q, wall)
    pages, held_back, missing = question_pages(q, wall)
    if req["verb"] == "question-done":
        with held("question-%s.lock" % q.name, busy="another question in %s is still being written" % q.name):
            q.reload()
            if q.status != "answered":
                raise Refused("that question is %s, not answered" % (q.status or "unreadable"))
            return transaction(ws, lambda w: write_question(q.path, set_front(q.text, {"status": "done", "done": today.isoformat()}))
                               or "Done. The question is worked in")
    lines = ["Cite [[%s]]." % record]
    lines += ["Change %s" % p.relative_to(q.dir).as_posix() for p in pages] or ["No page may be changed."]
    if missing:
        lines.append("%d page%s not there." % (missing, " is" if missing == 1 else "s are"))
    if held_back:
        lines.append(wall)
    return "\n".join(lines)


def commit_all(zone: Path, notes: list, message: str, *, wall: Optional[str]) -> None:
    """commit() for several files in one commit, (file, the bytes it held
    before) each, None for a file the request made. When the commit is
    refused, all are put back, a new one removed, if every one still holds
    what this request wrote, and none if any was edited meanwhile, so they
    never disagree."""
    rels = [str(n.relative_to(zone)) for n, _ in notes]
    mine = [n.read_bytes() for n, _ in notes]
    deadline = time.time() + COMMIT_TIMEOUT
    problem = commit_refusal(zone)
    code, why = (1, "%s, so nothing was committed" % problem) if problem else git(zone, "add", "--", *rels)
    if code == 0:
        note_event("phase", "checking")
        code, why = git(zone, "commit", "-q", "-m", message, "--", *rels, timeout=deadline - time.time())
        if code is None:
            why = "the wall check was still running after %s and was stopped" % how_long(COMMIT_TIMEOUT)
    if code == 0:
        return
    why = reason(zone, code, why)
    try:
        ours = all(n.read_bytes() == wrote for (n, _), wrote in zip(notes, mine))
    except OSError:
        ours = False
    if ours:                                    # all put back, or none: never one answered and the other open
        for n, before in notes:
            if before is None:                  # a file this request made: it goes
                n.unlink()
            else:
                n.write_bytes(before)
    unstage_after_lock(zone, *rels)
    if wall and WALL_LINE.match(why):                # first: the check's own line can name what the wall keeps back
        raise Refused(wall)
    if not ours:
        raise Refused("not committed: %s. A note was edited meanwhile, so it was left as it is" % why)
    raise Refused("not committed, so nothing changed: %s" % why)


# ---- One transaction for every write that changes pages (#224, point 6) ------------------
# A write that changes wiki pages runs inside transaction(): the files are
# written, check.py and each wiki's lint are counted before and after, and if
# any count is worse every file goes back as it was, byte for byte, a file the
# write made removed. Otherwise, where the action commits, the files are
# committed once per repository. The wiki-question actions write and commit
# nothing themselves (the work-in step commits), so they pass no `commit`; the
# Nurture review page's save commits. The measuring is `check_counts`, a name
# the tests replace.
TX = None
CHECK_TIMEOUT = 270     # two runs and a commit fit inside the page's ACTION_LOST (a test pins the sum); a run that takes longer writes nothing


class Writes:
    """The files a transaction has written, and what each held before: the
    bytes, or None for a file that was not there."""

    def __init__(self):
        self.before = {}            # Path -> bytes or None
        self.made_dirs = []         # folders the transaction made, outermost first
        self.tag = None             # the row being written, so a file knows whose it is
        self.owners = {}            # Path -> the tags that wrote it

    def watch(self, path) -> None:
        path = Path(path)
        if self.tag is not None:
            self.owners.setdefault(path, set()).add(self.tag)
        if path in self.before:
            return
        if path.is_symlink() or (path.exists() and not path.is_file()):
            raise Refused("%s is not a plain file, so nothing was written" % path.name)
        self.before[path] = path.read_bytes() if path.exists() else None

    def made(self, path) -> None:
        if self.tag is not None:
            self.owners.setdefault(Path(path), set()).add(self.tag)
        self.before.setdefault(Path(path), None)

    def dirs(self, folder) -> None:
        missing = []
        d = Path(folder)
        while not d.exists() and d.parent != d:
            missing.append(d)
            d = d.parent
        for m in reversed(missing):
            if m not in self.made_dirs:
                self.made_dirs.append(m)

    def write(self, path, text: str) -> None:
        path = Path(path)
        self.watch(path)
        self.dirs(path.parent)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def changed(self) -> list:
        out = []
        for p, was in self.before.items():
            now = p.read_bytes() if p.is_file() else None
            if now != was:
                out.append(p)
        return out

    def undo(self, paths=None) -> None:
        """Put the given files (all, by default) back as they were."""
        for p in list(self.before) if paths is None else [Path(x) for x in paths]:
            if p not in self.before:
                continue
            was = self.before[p]
            try:
                if was is None:
                    if p.exists():
                        p.unlink()
                else:
                    p.write_bytes(was)
            except OSError:
                pass

    def restore(self) -> None:
        self.undo()
        for d in reversed(self.made_dirs):
            try:
                d.rmdir()               # only if empty: it was made here
            except OSError:
                pass


def tx_watch(path) -> None:
    if TX is not None:
        TX.watch(path)


def tx_made(path) -> None:
    if TX is not None:
        TX.made(path)


def tx_dirs(folder) -> None:
    if TX is not None:
        TX.dirs(folder)


# A finding of the walls family, by its check or its words: a page naming, linking or quoting across a wall,
# repeating a meeting's wording, or one company under two hats. Any severity. The words are nurture.py's
# (claim_wall), kept here because the transaction reads findings without loading it.
WALLISH = re.compile(r"across a wall|is walled and|one company in two hats|eight or more words|"
                     r"names both \S+ and \S+|a Meetings page|from zone \S+|filed in zone \S+", re.I)


def wallish(check, message) -> bool:
    return str(check) == "walls" or bool(WALLISH.search(str(message or "")))


def check_counts(ws: Path) -> Optional[dict]:
    """What the workspace's checks count now: check.py's errors and warnings,
    and each wiki's orphans and missing links. None when a check cannot run
    or its answer cannot be read: a write is then not made, since nothing can
    say it did no harm."""
    tools = Path(ws) / "System" / "tools"
    out = {}

    def run(*args):
        script = tools / args[0]
        if not script.is_file():
            return None
        try:
            r = subprocess.run([sys.executable, str(script), "--root", str(ws)] + list(args[1:]), capture_output=True, text=True,
                               timeout=CHECK_TIMEOUT, stdin=subprocess.DEVNULL, cwd=str(ws))
            data = json.loads(r.stdout)
        except (OSError, ValueError, subprocess.SubprocessError):
            return None
        return data if isinstance(data, dict) else None
    # The whole check, wording included: a sentence copied from the far side is read only in a full run.
    found = run("check.py", "--json")
    if found is None or not isinstance(found.get("findings"), list):
        return None
    for f in found["findings"]:
        if isinstance(f, dict):
            key = "check:%s" % (f.get("severity") or "warning")
            out.setdefault(key, set()).add((str(f.get("check")), re.sub(r":\d+$", "", str(f.get("path"))), str(f.get("message"))))
    for wiki in WIKI_NAMES:
        if not (Path(ws) / "Wikis" / wiki / "wiki").is_dir():
            continue
        lint = run("wiki_lint.py", "--wiki", wiki, "--json")
        if lint is None:
            return None
        out["lint:%s:orphans" % wiki] = {("orphan", "Wikis/%s/%s.md" % (wiki, o), "") for o in lint.get("orphans") or []}
        out["lint:%s:missing" % wiki] = {("missing", "Wikis/%s/%s.md" % (wiki, p), str(m.get("target")))
                                         for m in lint.get("missing") or [] if isinstance(m, dict) for p in m.get("linked_from") or []}
    return out


def worse_counts(before: dict, after: dict) -> list:
    """What got worse between two readings. A reading holds, for each check, the
    findings it made (check, path, message), or a number where a caller only
    counts. A finding present after and not before is worse, even when another
    was fixed in the same write: one fix never pays for a new problem. Only
    names and numbers are said, never a path or a message."""
    names = {"check:error": "errors", "check:warning": "warnings"}
    out = []
    for key in sorted(set(before) | set(after)):
        was, now = before.get(key, set()), after.get(key, set())
        what = names.get(key) or key.replace("lint:", "").replace(":", " ")
        if isinstance(was, int) or isinstance(now, int):
            if (now if isinstance(now, int) else len(now)) > (was if isinstance(was, int) else len(was)):
                out.append("%s %d to %d" % (what, was if isinstance(was, int) else len(was), now if isinstance(now, int) else len(now)))
        elif now - was:
            out.append("%s: %d new" % (what, len(now - was)))
    return out


def repo_of_path(ws: Path, path: Path) -> Optional[Path]:
    """The nearest folder above `path`, inside the workspace, with a .git of its own."""
    d = path.parent
    top = Path(ws).resolve()
    while True:
        if os.path.lexists(str(d / ".git")):
            return d
        if d == top or top not in d.parents:
            return None
        d = d.parent


def stage(repo: Path, rels: list) -> tuple:
    return git(repo, "add", "-A", "--", *rels)


def unstage(repo: Path, rels: list) -> None:
    git(repo, "reset", "-q", "--", *rels, timeout=10)


def walls_on_staged(ws: Path, repo: Path, rels: list) -> str:
    """The walls check on what is staged in `repo`, as the commit hook runs it
    (garrick_lib.staged_walls_refusal), "" when it passes. A repository with no
    hook (Wikis/ has none) is checked all the same. Without that function in
    this workspace's garrick_lib, a refusal: nothing can say the change is fine."""
    lib = prefs().lib(ws)
    fn = getattr(lib, "staged_walls_refusal", None)
    if not callable(fn):
        return "this workspace's garrick_lib.py cannot run the walls check on a staged change"
    try:
        return fn(ws, repo, rels) or ""
    except Exception as e:
        return "the walls check could not run (%s)" % type(e).__name__


def refusal_kind(said: str) -> str:
    """wall, form or foreign, from the words of staged_walls_refusal."""
    if "another session has staged" in said:
        return "foreign"
    if "for a page's form" in said:
        return "form"
    return "wall"


def commit_groups(ws: Path, w: Writes, message_for, *, wall: Optional[str]) -> dict:
    """Commit what `w` changed, once per repository, each after the walls check
    on it staged. Returns {"commits": {repo: sha}, "refused": {repo: why},
    "uncommitted": [rel]}; the files of a repository whose commit is refused
    are put back. Before any commit, every repository is asked whether it can
    commit at all, and one that cannot refuses the lot: nothing is committed
    in one and not another for a reason that was known. `wall` is the rules'
    sentence, which a refusal by the wall check ends on."""
    done = {"commits": {}, "refused": {}, "uncommitted": []}
    groups = {}
    top = Path(ws).resolve()
    for p in w.changed():
        repo = repo_of_path(ws, p)
        if repo is None:
            done["uncommitted"].append(str(p.relative_to(top)) if top in p.parents else p.name)
        else:
            groups.setdefault(repo, []).append(p)
    for repo in sorted(groups):
        problem = commit_refusal(repo) if repo.parent.name == "Zones" else None
        if problem:
            raise Refused("%s, so nothing was committed and nothing was written" % problem)
    for repo, files in sorted(groups.items()):
        rels = sorted(str(f.relative_to(repo)) for f in files)
        label = str(repo.relative_to(top)) if repo != top else "."
        code, why = stage(repo, rels)
        if code == 0:
            said = walls_on_staged(ws, repo, rels)
            if said:
                code, why = 1, said
        if code == 0:
            code, why = committing(repo, rels, message_for(label, rels))
        if code == 0:
            done["commits"][label] = git(repo, "rev-parse", "--short", "HEAD")[1].strip()
            continue
        unstage(repo, rels)
        w.undo(files)
        if wall and (WALL_LINE.match(why or "") or "walls check refused" in (why or "")):
            why = wall
        done["refused"][label] = why
    return done


def new_findings(before: dict, now: dict) -> list:
    """(reading, finding) for each finding present now and not before."""
    out = []
    for key, found in now.items():
        if isinstance(found, set):
            was = before.get(key, set())
            out += [(key, f) for f in sorted(found - (was if isinstance(was, set) else set()))]
    return out


def walls_on_written(now: dict, written: set) -> list:
    """Every walls-family finding now on a file the transaction wrote, whatever
    the reading before held: a finding's identity stays equal while what it
    reports grows (more words repeated, one more cite), so none is let through."""
    return [(key, f) for key, found in now.items() if isinstance(found, set)
            for f in sorted(found) if wallish(f[0], f[2]) and f[1] in written]


def transaction(ws: Path, change, *, commit=None, after=None, triage=None):
    """Run change(w) and what it wrote either holds or is undone.

    `change(w)` writes through `w` (or the tx_* hooks) and returns the action's
    result; `w.before_counts` is the reading taken before. check_counts() runs
    before and after: a check that cannot run puts every file back and
    refuses. So does a finding that is new, and so does any walls-family
    finding on a file written, whatever the reading before held. With a
    `triage(w, new, walls)`, those are first attributed by path to the rows
    that wrote the files and the rows put back; the check then runs once more,
    and only what no row accounts for refuses the lot. With `commit`, a
    function (repository, paths) -> message, the changed files are then
    committed once per repository; `after(result, done)` then returns the
    action's final result. Without `commit` nothing is staged or committed."""
    global TX
    if TX is not None:
        raise Refused("a transaction is already open")
    before = check_counts(ws)
    if before is None:
        raise Refused("the workspace's checks (check.py and the wiki lint) cannot run, so nothing was written")
    w = Writes()
    w.before_counts = before
    TX = w
    top = Path(ws).resolve()
    try:
        try:
            result = change(w)
        except KeepRecord:
            raise
        except BaseException:
            w.restore()
            raise

        def reading():
            now = check_counts(ws)
            if now is None:
                w.restore()
                raise Refused("the workspace's checks (check.py and the wiki lint) could not run afterwards, so nothing was written")
            written = {str(p.relative_to(top)) for p in w.changed() if top in p.parents}
            return now, worse_counts(before, now), new_findings(before, now), walls_on_written(now, written)
        now, bad, new, walls = reading()
        if (bad or walls) and triage is not None:
            try:
                triage(w, new, walls)
            except BaseException:
                w.restore()
                raise
            now, bad, new, walls = reading()
        if walls:
            w.restore()
            raise Refused(wall_sentence(ws))
        if bad:
            w.restore()
            raise Refused("a check got worse (%s), so every file is back as it was and nothing was committed. "
                          "If something else changed in the workspace meanwhile, that can cause it: try again" % "; ".join(bad))
        if commit is None:
            return result
        try:
            done = commit_groups(ws, w, commit, wall=wall_refusal(ws))
        except BaseException as e:
            w.restore()
            if isinstance(e, Refused):
                raise
            raise Refused("the commit could not be made (%s), so every file is back as it was" % type(e).__name__)
        return after(result, done) if after else result
    finally:
        TX = None


# ---- the zone the Questions panel shows ---------------------------------------------------

class RowRefused(Exception):
    """A page the panel will not name."""


def zone_names(ws: Path) -> set:
    folder = Path(ws) / "Zones"
    return {z.name for z in folder.iterdir() if z.is_dir() and not z.name.startswith(".")} if folder.is_dir() else set()


class View:
    """The near side of the walls for what the Questions panel shows: the zone
    shown. `ok(zone)` is the one test, for what the panel lists, counts and
    offers and for what a save may write: an item belongs to the view when its
    own zone is the view's. Fail closed: an unknown zone, or an item whose zone
    cannot be read, is refused with the rules' sentence or placed nowhere."""

    def __init__(self, ws: Path, lib, zone):
        wall = wall_sentence(ws)
        self.lib, self.ctx, self.ws = lib, lib.load_context(ws), ws
        if not isinstance(zone, str) or zone not in zone_names(ws):
            raise Refused(wall)
        self.zone = zone

    def ok(self, zone) -> bool:
        return isinstance(zone, str) and bool(zone) and zone == self.zone


def page_zone(lib, ws: Path, path: Path) -> Optional[str]:
    """The zone of a file, by its path or a Meetings page's `zone:`; None when it has none the Zones table knows
    (a file of Knowledge or System, or a page with no zone or two: placed nowhere)."""
    try:
        got = lib.zone_of(ws, path)
    except Exception:
        return None
    return got if got and got != getattr(lib, "UNZONED", None) else None



def managed_places() -> Optional[list]:
    """Where the managed setting that switches local sessions off is looked
    for: GARRICK_MANAGED_PLACES, separated as PATH is, for a test or a Mac
    that keeps it elsewhere; otherwise handoff.py's places on this Mac."""
    given = os.environ.get("GARRICK_MANAGED_PLACES")
    return [Path(p) for p in given.split(os.pathsep) if p] if given is not None else None


def work_folder(zone: Path, parts: tuple) -> Path:
    """Where Claude opens a piece of work: Garrick's own record of it, the
    folder named after it, since that name is what Claude's sidebar shows.
    A project that is one thread opens in the project's folder."""
    project = zone / parts[0]
    if len(parts) == 2:
        return project
    return project if work_name(zone, parts) == parts[0] else project / "Threads" / parts[2]


def files_folder(ws: Path, zone: Path, parts: tuple) -> tuple:
    """(the folder a work's files are in, whether it is the project's own):
    the hub's `folder:`, from the workspace, absolute or from `~/`; or the
    project's folder."""
    hub = zone / parts[0] / (parts[0] + ".md")
    given = hub_value(hub, "folder") if hub.is_file() else ""
    found = handoff().resolve_folder(ws, given) if given else None
    return (found, False) if found is not None else (zone / parts[0], True)


def hub_value(note: Path, key: str) -> str:
    try:
        text = note.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    m = re.match(r"\A---\n(.*?)\n---", text, re.S)
    found = re.search(r"(?m)^%s:[ \t]*(.*?)[ \t]*$" % re.escape(key), m.group(1)) if m else None
    return found.group(1).strip().strip("\"'") if found else ""


def record_files(zone: Path, note: Path, parts: tuple, folder: Path) -> list:
    """Garrick's own record of a piece of work, as pathspecs from the zone:
    its note, its project's hub, the questions in each Needs you folder the
    work keeps, and the Claude settings of the folder its sessions start in.
    Nothing else of the folder, which holds the user's files."""
    project = zone / parts[0]
    hub = project / (parts[0] + ".md")
    boxes = dict.fromkeys([note.parent / NEEDS] + ([project / NEEDS] if folder == project else []))
    settings = folder.joinpath(*your_work().CLAUDE_SETTINGS)     # the read-only rule for a folder of the user's (#182)
    return ([n.relative_to(zone).as_posix() for n in dict.fromkeys([note, hub, settings])]
            + [":(glob)%s/*.md" % b.relative_to(zone).as_posix() for b in boxes])


def commit_record(zone: Path, note: Path, parts: tuple, folder: Path, name: str, *, wall: Optional[str]) -> str:
    """Garrick's own record of the work committed before Claude opens on it,
    so the desktop app's Changes panel has nothing of Garrick's to offer:
    record_files() by name, and only those that changed; anything else in the
    folder is the user's and is left as it is. "" when that went through or
    there was nothing to commit; otherwise why not, for the reply: `wall`
    alone where the wall check refused it. Nothing is put back: the files
    are the user's."""
    code, said = git(zone, "status", "--porcelain", "-z", "--no-renames", "--untracked-files=all", "--",
                     *record_files(zone, note, parts, folder))
    if code != 0:
        return ""
    changed = [":(literal)" + e[3:] for e in said.split("\0") if len(e) > 3]
    if not changed:
        return ""
    deadline = time.time() + COMMIT_TIMEOUT
    problem = commit_refusal(zone)
    code, why = (1, "%s, so nothing was committed" % problem) if problem else git(zone, "add", "-A", "--", *changed)
    if code == 0:
        code, why = git(zone, "commit", "-q", "-m", ("%s: saved before opening in Claude" % name)[:200], "--", *changed,
                        timeout=deadline - time.time())
    if code == 0:
        return ""
    unstage_after_lock(zone, *changed)
    why = reason(zone, code, why)
    return wall if wall and code is not None and WALL_LINE.match(why) else why


def continue_work(ws: Path, req: dict, now: Optional[dt.datetime] = None) -> str:
    """Continue: Claude's desktop app opened on a piece of work, already
    oriented. The record committed, a headless call asked where the work
    stands, its session handed to the desktop app; a session continued
    within FRESH_HOURS is resumed as it was, without asking again.

    A piece of work whose files are in a folder of the user's (#182) is read
    there: the call gets the folder, and the text of its Office files, with
    `--add-dir`, and Edit is denied in it, by a rule in the Claude settings
    of the folder the session starts in, committed with Garrick's record
    before anything opens, and by `--settings` on the call. The rule covers
    Claude's file-editing tools in every mode, not a shell command, approved
    or run by Auto mode. With
    `suggested`, the first
    look's suggested request is asked instead of where it stands, once."""
    H, Y = handoff(), your_work()
    zone, note, parts, _ = resume_note(ws, req)
    name = work_name(zone, parts)
    asked, brief = "Where am I on %s?" % say_name(ws, zone, parts), H.CONTINUE_BRIEF
    key = "%s/%s" % (zone.name, note.relative_to(zone).as_posix())
    suggested = req.get("suggested")
    if suggested not in (None, True, False):
        raise Refused("not a yes or no: suggested")
    look = Y.first_looks(ws).get(key) if suggested else None
    if suggested:
        if not isinstance(look, dict) or look.get("used") or not look.get("request"):
            raise Refused("there is no suggested request waiting for %s; press Continue" % name)
        asked, brief = " ".join(str(look["request"]).split())[:PROMPT_MAX].lstrip("- "), H.REQUEST_BRIEF
    if H.managed_off(managed_places()):          # not kept: the page reads the setting at every build
        raise fails("handoff-off", "%s %s" % (H.LOCAL_OFF_TITLE, H.LOCAL_OFF))
    claude = H.find_claude()
    if claude is None:
        raise fails("handoff-cli", H.NO_CLI)
    folder = work_folder(zone, parts)
    files, own = files_folder(ws, zone, parts)
    add_dirs, guard = [], None
    # Where its files live (#189): a copy kept is refreshed from the folder first, and Claude still reads the
    # folder; moved files are read, and may be edited, in Garrick, with a version kept first so an edit can be undone.
    F, hub = work_files_lib(), zone / parts[0] / (parts[0] + ".md")
    w = stored_work(ws, req) if (name == parts[0] and hub.is_file() and hub_value(hub, Y.DISCOVERED)
                                 and hub_value(hub, "folder")) else None
    moved, walked, refreshed, done = bool(w and w["mode"] == F.MOVED), files, "", ""
    if w and w["mode"] == F.COPY:
        try:
            with files_lock(w):
                refreshed = "Garrick refreshed its copy first. " + refresh_copy(ws, w, now or dt.datetime.now(), "continue")["said"]
            done = "Garrick's copy of the files was refreshed"
        except Refused as e:
            refreshed = str(e).rstrip(".") + "."
    with zone_lock(zone, done=done):
        extracts = (Y.first_looks(ws).get(key) or {}).get("extracts")
        extracts = [ws / extracts] if extracts and (ws / extracts).is_dir() else []
        if moved:
            storage_rules(w, True)              # committed below, with Garrick's own record of the work
            try:
                F.history_keep(w["files"], "Kept before Claude opened it")
            except F.Refused:
                pass
            add_dirs, walked = [w["files"]] + extracts, w["files"]
        elif not own:
            read_only_rule(folder, files)       # committed below, with Garrick's own record of the work
            if w:
                storage_rules(w, False)         # and Garrick's copy kept out of reach too, while there is one
            add_dirs = [files] + extracts
            guard = deny_arg(w, False) if w else Y.settings_arg(str(files))
        if len(add_dirs) > 1:                   # where the text of its Office files is: in the hidden brief, never the
            brief = "%s %s" % (brief, Y.EXTRACTS_SAID % add_dirs[1])     # message the user sees as theirs
        unsaved = commit_record(zone, note, parts, folder, name, wall=wall_refusal(ws))
    kept = H.session_for(ws, key)
    resume = not suggested and H.fresh(kept, now) and kept.get("folder") == str(folder)
    try:
        sid = kept["id"] if resume else H.prime(claude, folder, asked, brief=brief, name=name, add_dirs=add_dirs,
                                                 settings=guard)[0]
        try:
            H.open_desktop(claude, folder, sid)
        except (H.LocalOff, H.TimedOut):
            raise                               # a timeout may well have opened it: never a second window
        except H.HandOffError:
            if not resume:
                raise
            resume = False                      # the kept session would not open: ask afresh, once
            sid = H.prime(claude, folder, asked, brief=brief, name=name, add_dirs=add_dirs, settings=guard)[0]
            H.open_desktop(claude, folder, sid)
    except H.LocalOff as e:
        H.mark_local_off(ws, "refused")
        raise hand_off_failure(e)
    except H.HandOffError as e:
        raise hand_off_failure(e)
    H.keep_session(ws, key, sid, folder, H.walk(walked, project=own and not moved), primed=not resume, now=now)
    if suggested:
        Y.keep_first_look(ws, key, used=True)
        said = "Opened %s in Claude, with your request already asked" % name
    else:
        said = "Opened %s in Claude%s" % (name, "" if resume else ". It already knows where it stands")
    if refreshed:
        said = "%s. %s" % (said, refreshed.rstrip("."))
    if unsaved and unsaved == wall_refusal(ws):     # the rule's sentence ends the reply, and nothing is added to it
        return "%s. Garrick's record of it is not committed. %s" % (said, unsaved)
    return said + ("; Garrick's record of it is not committed: %s" % unsaved if unsaved else "")


def ask_desktop(ws: Path, req: dict) -> dict:
    """Ask something: the user's words asked in the workspace's own folder,
    so Claude reads every piece of work, then that session opened in the
    desktop app. Where the desktop app cannot open it, Claude's answer comes
    back to the page instead, in "answer"."""
    H = handoff()
    prompt = answer(req, "prompt", most=PROMPT_MAX).lstrip("- ")
    if not prompt:
        raise Refused("no prompt given")
    claude = H.find_claude()
    if claude is None:
        raise fails("handoff-cli", H.NO_CLI)
    try:
        sid, said = H.prime(claude, ws, prompt, brief=H.ASK_BRIEF, name=H.session_name(prompt))
    except H.HandOffError as e:
        raise hand_off_failure(e)
    if not H.managed_off(managed_places()):      # a managed setting is read at every build, never kept
        try:
            H.open_desktop(claude, ws, sid)
            H.clear_local_off(ws)
            return {"say": "Opened Claude on your question. Its answer is waiting there"}
        except H.LocalOff:
            H.mark_local_off(ws, "refused")
        except H.HandOffError as e:
            return {"say": "%s Claude's answer is below." % str(e).rstrip("."), "answer": said[:4000]}
    return {"say": "Claude answered here, since it can't open work on this Mac", "answer": said[:4000]}


def example(ws: Path, req: dict) -> str:
    """The example's Remove and Bring back: System/tools/example.py's
    `archive` and `restore` (#174), which move the Example zone, its shared
    drive and its rows of System/context.md into one recoverable place and
    back. What it says is the reply."""
    do = req.get("do")
    if do not in ("archive", "restore"):
        raise Refused("not something to do with the example: %r" % (do,))
    tool = ws / "System" / "tools" / "example.py"
    if not tool.is_file():
        raise Refused("System/tools/example.py is missing; update Garrick")
    try:
        r = subprocess.run([sys.executable, str(tool), "--root", str(ws), do], capture_output=True, text=True,
                           timeout=COMMIT_TIMEOUT + GIT_TIMEOUT, stdin=subprocess.DEVNULL, cwd=str(ws))
    except subprocess.TimeoutExpired:
        raise Refused("example.py was still running after %s and was stopped" % how_long(COMMIT_TIMEOUT + GIT_TIMEOUT))
    said = (r.stdout if r.returncode == 0 else (r.stderr or r.stdout)).strip().splitlines()
    if r.returncode != 0:
        raise Refused(said[-1] if said else "example.py refused")
    return said[-1].rstrip(".") if said else ("The example is archived. Nothing of yours was touched" if do == "archive"
                                              else "The example is back")
# ---- end of Needs you, Continue and the example ------------------------------------------------------


# ---- your own work (#182): a folder you already keep, read and never written ----
# Add your own work picks a folder in the Mac app; discover.py proposes the
# pieces of work in it from names and dates alone, and keeps the proposals and
# the answers in System/generated/discovery.json. A yes makes Garrick's record
# of one, a project with one thread whose hub's `folder:` names the folder,
# committed by name. Start with this one reads its files for the first time:
# extract.py takes the text out of its Office files, a headless read-only call
# answers with a first look, and Garrick writes it into the thread note and the
# hub, with the next step as a Needs you question. Stop using this puts the
# record away under the zone's archive/, recoverably; Bring it back returns it.
# Nothing here writes under the folder: the two tools refuse to. Claude's
# file-editing tools are kept out by an Edit deny rule in the Claude settings
# of the folder its sessions start in, and by `--settings` on every headless
# call; a shell command, approved or run by Auto mode, is covered by neither.
_YW = None
FIRST_LOOK_TIMEOUT = 360          # seconds for the call that reads a piece of work's files for the first time
TOOL_TIMEOUT = 300                # for discover.py, which lists a folder that may be a large cloud drive
EXTRACT_TIMEOUT = 180             # for extract.py, on one piece of work's Office files


def your_work():
    """your_work.py, beside this file: what the page and these actions share about the user's own work."""
    global _YW
    if _YW is None:
        spec = importlib.util.spec_from_file_location("garrick_your_work", str(HERE / "your_work.py"))
        _YW = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(_YW)
    return _YW


def tool_json(ws: Path, name: str, *args, timeout: float = TOOL_TIMEOUT) -> dict:
    """One of the workspace's own tools, with --json: what it answered, or Refused in its words."""
    tool = ws / "System" / "tools" / name
    if not tool.is_file():
        raise Refused("System/tools/%s is missing; update Garrick" % name)
    try:
        r = subprocess.run([sys.executable, str(tool), "--root", str(ws), "--json"] + list(args), capture_output=True,
                           text=True, timeout=timeout, stdin=subprocess.DEVNULL, cwd=str(ws))
    except subprocess.TimeoutExpired:
        raise Refused("%s was still running after %s and was stopped; nothing was changed" % (name, how_long(timeout)))
    try:
        out = json.loads(r.stdout)
    except ValueError:
        said = (r.stderr or r.stdout).strip().splitlines()
        raise Refused(said[-1] if said else "%s did not answer" % name)
    if not isinstance(out, dict):
        raise Refused("%s did not answer" % name)
    if r.returncode != 0 or out.get("error"):
        raise Refused(str(out.get("error") or "%s refused" % name).rstrip("."))
    return out


def context_of(ws: Path) -> dict:
    lib = prefs().lib(ws)
    try:
        return lib.load_context(ws) if lib is not None and callable(getattr(lib, "load_context", None)) else {}
    except Exception:
        return {}


def suggestion(ws: Path, pid) -> tuple:
    """(the looked-at folder, the proposal) for a proposal's id."""
    if not isinstance(pid, str) or not re.fullmatch(r"[0-9a-f]{8}", pid):
        raise Refused("not a suggestion: %r" % (pid,))
    for real, entry in your_work().discovery(ws)["folders"].items():
        for p in (entry.get("top") or []) + (entry.get("more") or []):
            if isinstance(p, dict) and p.get("id") == pid:
                return real, p
    raise Refused("that suggestion is not waiting any more; the page rebuilds now")


def answer_suggestion(ws: Path, req: dict) -> str:
    """Yes, Rename or Not a piece of work, on one proposal. Not is kept by
    discover.py, so it is never proposed again. A yes, or a rename, makes
    Garrick's record of the work: a project with one thread, named after it,
    in the workspace's only place for work, or the one the request names
    after the page asked; its hub's `folder:` names the folder, and only the
    new project is committed."""
    Y = your_work()
    real, p = suggestion(ws, req.get("id"))
    said_answer = req.get("answer")
    if said_answer not in ("yes", "rename", "not"):
        raise Refused("not an answer to a suggestion: %r" % (said_answer,))
    if said_answer == "not":
        tool_json(ws, "discover.py", "answer", p["id"], "not")
        return "Noted: %s is not a piece of work. It won't be suggested again" % p.get("name")
    name = field(req, "name") if said_answer == "rename" else str(p.get("name") or "").strip()
    options = Y.places(ws, context_of(ws))
    if not options:
        raise Refused(Y.NOWHERE)
    chosen = [o for o in options if req.get("zone") in (None, o["zone"]) and req.get("party") in (None, o["party"])]
    if len(options) == 1:
        chosen = options
    if len(chosen) != 1:
        raise Refused(Y.which_place(chosen or options))
    place = chosen[0]
    zone = zone_dir(ws, place["zone"])
    path = p.get("path") or real
    owner = answer(req, "owner", required=False, most=NAME_MAX)
    with zone_lock(zone):
        party = place["party"]
        if party is None:
            # The work's zone has no party yet, as before any interview: whose work it is, asked on the page,
            # becomes one, committed on its own in the workspace's repository, then the yes goes on.
            if not owner:
                raise Refused(Y.OWNER_ASK)
            party = owner_party(ws, zone, Y.owner_name(owner))
        scaffold(ws, "project", "--zone", zone.name, "--name", name, "--party", party, "--thread", name, "--check")
        made, listed = [] if (zone / name).exists() else [zone / name], list_held(zone)
        scaffold(ws, "project", "--zone", zone.name, "--name", name, "--party", party, "--thread", name)
        todo = list_written(listed)
        hub = zone / name / (name + ".md")
        hub.write_text(set_front(hub.read_text(encoding="utf-8"), {"folder": quoted(Y.folder_value(path)),
                                                                     Y.DISCOVERED: p["id"]}), encoding="utf-8")
        # Edit denied in the folder from the start, in the project's own Claude settings, where every session on
        # the work starts: committed with the project, it moves with it, put away and brought back.
        read_only_rule(zone / name, Path(path))
        commit_new(zone, [name] + [p.name for p in todo], ("New work %s, from %s" % (name, os.path.basename(real)))[:200], made, todo,
                   wall=wall_refusal(ws))
    tool_json(ws, "discover.py", "answer", p["id"], *(("rename", name) if said_answer == "rename" else ("yes",)))
    return "Garrick will keep track of %s. %s is as it was" % (name, os.path.basename(real))


def owner_party(ws: Path, zone: Path, name: str) -> str:
    """The tag of the party `name` in `zone`, made by `scaffold.py party` when
    there is none, and System/context.md committed on its own in the
    workspace's own repository, as scaffold.py says a new party is."""
    if not name or "\n" in name or len(name) > NAME_MAX or name.startswith("-"):
        raise Refused(your_work().OWNER_ASK)
    if name.strip().casefold() == "none":         # a reserved tag is no party's name
        raise Refused(your_work().OWNER_ASK)

    def found():
        for tag, p in (context_of(ws).get("parties") or {}).items():
            if str(p.get("party") or "").strip().casefold() == name.casefold():
                return tag, str(p.get("zone") or "").strip()
        return None, ""
    tag, where = found()
    if tag:
        if where.casefold() != zone.name.casefold():
            raise Refused("%s already has work kept elsewhere in your workspace. Ask Claude where this work belongs"
                          % name)
        return tag
    context = ws / "System" / "context.md"
    before = context.read_bytes() if context.is_file() else b""
    scaffold(ws, "party", "--name", name, "--zone", zone.name, "--what",
             "Whose work is kept in %s" % zone.name)
    tag, _ = found()
    if not tag:
        context.write_bytes(before)
        raise Refused("Garrick could not note whose work this is. Ask Claude to set up your workspace")
    if (ws / ".git").exists():
        commit(ws, context, before, "New party %s (%s), in %s" % (name, tag, zone.name),
               wall=wall_refusal(ws))
    return tag


def work_files_of(ws: Path, zone: Path, parts: tuple) -> tuple:
    """(the folder of a piece of work started from a folder of the user's,
    the files of it that belong to the work or None for all, the proposal's
    id or ""). Refused for a piece of work kept in Garrick itself."""
    hub = zone / parts[0] / (parts[0] + ".md")
    files, own = files_folder(ws, zone, parts)
    if own:
        raise Refused("%s keeps its files in Garrick, not in a folder of yours" % parts[0])
    pid = hub_value(hub, your_work().DISCOVERED)
    members = None
    if pid:
        for entry in your_work().discovery(ws)["folders"].values():
            a = (entry.get("answers") or {}).get(pid)
            if isinstance(a, dict) and a.get("kind") == "names":
                members = [m for m in a.get("members") or [] if isinstance(m, str)]
    return files, members, pid


def read_only_rule(session: Path, folder: Path):
    """Edit denied in a folder of the user's, in the Claude settings of the
    folder a session on the work starts in: Claude Code reads a project's
    settings from there and from nowhere above it. (the file, the bytes it
    held before or None for a new one) when it was written; None when it
    already said so. The caller commits it with the work's record."""
    try:
        before = your_work().read_only(session, str(folder))
    except ValueError as e:
        raise Refused("%s, so Claude could not be kept from changing %s. Nothing was opened" % (e, folder.name))
    if before is False:
        return None
    return session.joinpath(*your_work().CLAUDE_SETTINGS), before


def first_look_note(text: str, look: dict, today: dt.date, where: str, name: str) -> str:
    """The thread note with the first look written in: its opening sentence,
    a Resume here block that says it is a first look to check, and a dated
    entry. The template's placeholders it fills go; anything else stays."""
    Y = your_work()
    m = re.match(r"\A---\n(.*?)\n---\n", text, re.S)
    if not m:
        raise Refused("%s has no frontmatter" % name)
    if re.search(r"(?m)^%s:" % Y.FIRST_LOOK, m.group(1)):
        raise Refused("%s already has its first look; Continue goes on from it" % name)
    text = set_front(text, {"updated": today.isoformat(), Y.FIRST_LOOK: today.isoformat()})
    m = re.match(r"\A---\n(.*?)\n---\n", text, re.S)
    body = text[m.end():]
    body = re.sub(r"(?m)^<One or two sentences: what this thread is for[^\n]*>[ \t]*$", lambda _: look["what"], body, count=1)
    body = re.sub(r"(?m)^<Who asked, when, and in their words[^\n]*>[ \t]*$",
                  lambda _: "Started on %s from the files in %s, through Add your own work." % (Y.today_said(today), where),
                  body, count=1)
    body = re.sub(r"(?m)^<Dated entries[^\n]*>[ \t]*\n?", "", body)
    body = re.sub(r"(?m)^\*\*<D Month YYYY>\.\*\*[^\n]*\n?", "", body)
    span = resume_block(body)
    if not span:
        raise Refused("%s has no Resume here block to write its first look in" % name)
    stands = " ".join(x for x in ("First look, made by Garrick from the files in %s; check it before you rely on it." % where,
                                   look["last"], look["open"],
                                   "Involved: %s." % look["who"].rstrip(".") if look["who"] else "") if x)
    rows = [("Live artifact", "the files in %s, read and never changed" % where),
            ("Rebuild with", "nothing to rebuild: the files stay where they are"),
            ("Next action", look["next"]),
            ("Keep in mind", "a first look, made from the files; the question in Needs you confirms the next action"),
            ("Waiting on", look["waiting"]),
            ("Deadline", look["deadline"])]
    block = "\n**Where it stands, %s.** %s\n\n| | |\n|---|---|\n%s\n\n" % (
        Y.today_said(today), stands, "\n".join("| %s | %s |" % (k, cell(v)) for k, v in rows))
    body = body[:span[0]] + block + body[span[1]:]
    body = dated_entry(body, today, Y.FIRST_ENTRY % (where, look["last"]))
    return text[:m.end()] + body


def first_look_hub(text: str, what: str) -> str:
    """The hub with its opening sentence, where the template's placeholder still stands."""
    return re.sub(r"(?m)^<One or two sentences: what this project is[^\n]*>[ \t]*$", lambda _: what, text, count=1)


def first_look_question(name: str, look: dict, today: dt.date) -> str:
    """The Needs you question that asks the user to confirm the proposed next step, or to say it."""
    Y = your_work()
    return ("---\ntype: question\nasked: %s\nstatus: open\nown: %s\n---\n\n**%s: is this your next step?**\n\n%s\n\n%s"
            "- [%s] %s\n" % (today.isoformat(), quoted(Y.OWN), name, look["next"],
                             "From: %s\n\n" % look["source"] if look["source"] else "", Y.RIGHT, look["next"]))


def start_work(ws: Path, req: dict, today: dt.date) -> dict:
    """Start with this one: the first time a piece of work's files are read.
    Their Office files' text is taken out (extract.py), one headless,
    read-only call reads the folder and answers with a first look, and
    Garrick writes it into the thread note's Resume here block and the hub's
    opening sentence, with the next step as a Needs you question to confirm
    or change. The three are committed by name, in one commit."""
    H, Y = handoff(), your_work()
    zone, note, parts, _ = resume_note(ws, req)
    name = work_name(zone, parts)
    folder, members, pid = work_files_of(ws, zone, parts)
    text = note.read_text(encoding="utf-8")
    if re.search(r"(?m)^%s:" % Y.FIRST_LOOK, text.split("\n---\n", 1)[0]):
        raise Refused("%s already has its first look; Continue goes on from it" % name)
    claude = H.find_claude()
    if claude is None:
        raise fails("handoff-cli", H.NO_CLI)
    extracted = tool_json(ws, "extract.py", *(["--work", pid] if pid and members is not None else [str(folder)]),
                          timeout=EXTRACT_TIMEOUT)
    extracts = ws / extracted["extracts"] if extracted.get("made") or extracted.get("kept") else None
    where = folder.name
    session = work_folder(zone, parts)
    with zone_lock(zone):
        rule = read_only_rule(session, folder)  # in place before Claude reads the folder; committed with the first look
    prompt = Y.first_look_prompt(name, str(folder), str(extracts) if extracts else None, members)

    def unwritten():
        if rule is not None:
            if rule[1] is None:
                rule[0].unlink(missing_ok=True)
            else:
                rule[0].write_bytes(rule[1])
    try:
        _, said = H.prime(claude, session, prompt, timeout=FIRST_LOOK_TIMEOUT, brief=Y.FIRST_LOOK_BRIEF,
                          name=name, add_dirs=[folder] + ([extracts] if extracts else []),
                          settings=Y.settings_arg(str(folder)))
    except H.HandOffError as e:
        unwritten()
        raise hand_off_failure(type(e)(str(e).replace("so nothing was opened", "so nothing was written")), "handoff-look")
    look = Y.parse_first_look(said)
    if look is None:
        unwritten()
        raise fails("handoff-look", "Claude's first look at %s did not come back in a shape Garrick can use, so nothing was "
                    "written. Try Start again" % name)
    hub = zone / parts[0] / (parts[0] + ".md")
    box = note.parent / NEEDS
    q = box / ("%s - next-step.md" % today.strftime("%y%m%d"))
    with zone_lock(zone, given_up=unwritten):
        n_before, h_before = note.read_bytes(), hub.read_bytes()
        written = first_look_note(n_before.decode("utf-8"), look, today, where, name)
        made_box = not box.exists()
        if q.exists():
            raise Refused("%s already has a question from today about its next step" % name)
        note.write_text(written, encoding="utf-8")
        files = [(note, n_before)]
        if hub != note:
            hub.write_text(first_look_hub(h_before.decode("utf-8"), look["what"]), encoding="utf-8")
            files.append((hub, h_before))
        box.mkdir(exist_ok=True)
        q.write_text(first_look_question(name, look, today), encoding="utf-8")
        files.append((q, None))
        if rule is not None:
            files.append(rule)
        try:
            commit_all(zone, files, ("%s: first look, from the files in %s" % (name, where))[:200], wall=wall_refusal(ws))
        except Refused:
            if made_box and box.is_dir() and not any(box.iterdir()):
                box.rmdir()
            raise
    key = "%s/%s" % (zone.name, note.relative_to(zone).as_posix())
    Y.keep_first_look(ws, key, request=look["request"] or "Help me with the next step on %s: %s" % (name, look["next"]),
                      question=q.relative_to(zone).as_posix(), made=today.isoformat(), used=False,
                      extracts=extracted.get("extracts") or "")
    reply = "Garrick has a first look at %s. Check it, and say whether the next step is right" % name
    return {"say": reply, "view": Y.work_id(name, key)}


def stop_using(ws: Path, req: dict, today: dt.date) -> str:
    """Stop using this: Garrick's record of a piece of work put away, under
    the zone's archive/, with the day in its hub, and committed as a move.
    Its folder of files is not touched. Bring it back returns the record."""
    Y = your_work()
    zone, note, parts, _ = resume_note(ws, req)
    name = work_name(zone, parts)
    project = zone / parts[0]
    if name != parts[0]:
        raise Refused("%s is one of several threads; Stop using this puts away a piece of work that is one" % name)
    dest = zone / Y.ARCHIVE / parts[0]
    if dest.exists():
        raise Refused("a piece of work called %s is already put away; bring it back or rename this one first" % parts[0])
    F, hub = work_files_lib(), project / (parts[0] + ".md")
    back, kept = "", F.has_copy(project)
    if hub_value(hub, F.STORAGE) == F.MOVED:
        # Moved files go back into the folder first, as Undo the move puts them (#189); Garrick's copy of them
        # is put away with the record, recoverably.
        w = stored_work(ws, req)
        with files_lock(w):
            n, renamed = put_moved_back(ws, w)
        back = "All %s are back in %s first" % (F.said_files(n), w["given"].name) + (
            ". " + renamed_said(renamed) if renamed else "")
    with zone_lock(zone, done=FILES_BACK if back else ""):
        if uncommitted(zone, project):
            raise Refused("%s has changes not saved yet. Continue it once, or wrap it, then stop using it" % name)
        hub = project / (parts[0] + ".md")
        before = hub.read_bytes()
        hub.write_text(set_front(before.decode("utf-8"), {Y.PUT_AWAY: today.isoformat()}), encoding="utf-8")
        dest.parent.mkdir(exist_ok=True)
        os.rename(str(project), str(dest))
        commit_new(zone, [parts[0], "%s/%s" % (Y.ARCHIVE, parts[0])], ("%s: put away, its folder left as it was" % name)[:200],
                   [], {hub: before}, ((dest, project),), wall=wall_refusal(ws))
    if back:
        return "%s is put away. %s. Garrick's copy of them is put away with it" % (name, back)
    return "%s is put away. Its folder is as it was%s" % (name, ", and Garrick's copy is put away with it" if kept else "")


def bring_back(ws: Path, req: dict) -> str:
    """Bring it back: a piece of work put away returned to where it stood."""
    Y = your_work()
    zone = zone_dir(ws, req.get("zone"))
    name = field(req, "project")
    src, dest = zone / Y.ARCHIVE / name, zone / name
    hub = src / (name + ".md")
    if not hub.is_file() or not Y.front_value(hub, Y.PUT_AWAY):
        raise Refused("%s is not put away" % name)
    if dest.exists():
        raise Refused("there is already a piece of work called %s; rename it before bringing this one back" % name)
    with zone_lock(zone):
        if uncommitted(zone, src):
            raise Refused("%s has changes not saved yet in its put-away place" % name)
        before = hub.read_bytes()
        hub.write_text(set_front(before.decode("utf-8"), {}, drop=(Y.PUT_AWAY,)), encoding="utf-8")
        os.rename(str(src), str(dest))
        commit_new(zone, ["%s/%s" % (Y.ARCHIVE, name), name], ("%s: brought back" % name)[:200],
                   [], {hub: before}, ((dest, src),), wall=wall_refusal(ws))
    return "%s is back, where it stood" % name
# ---- end of your own work ----------------------------------------------------------


# ---- where a work's files live (#189): left in place, a copy kept, or moved in ----
# A piece of work from a folder of the user's has its files left in place
# (#182), and its page offers two more choices: Keep a copy, which Garrick
# refreshes one way from the folder, and Move into Garrick, which copies and
# checks every file before any is removed from the folder. Both keep the files
# in the project's own Files/ folder, with a small history of its own that the
# zone ignores (work_files.py, beside this file). The hub says which, in
# `storage:`, committed by name with the project's .gitignore and the Claude
# settings of the folder its sessions start in: Edit denied in the user's
# folder always, and in Garrick's copy too until the files are moved, when
# Claude may edit them like any file of the work. A copy or a move holds a
# lock of its own on the work, and the zone's only while its record commits;
# it says how far it has got in System/generated/work-files/, where Stop
# finds it, and Stop ends it, leaving nothing behind, until files start
# leaving the folder.
_WF = None
FILES_DO = ("copy", "refresh", "media-in", "media-out", "move", "undo", "keep-copy", "delete-copy")
WORK_FILE_DO = ("open", "finder", "version-open", "version-save")
OPEN_TOOL = "/usr/bin/open"
PATH_MAX = 1024


def work_files_lib():
    """work_files.py, beside this file: where a piece of work's files live."""
    global _WF
    if _WF is None:
        spec = importlib.util.spec_from_file_location("garrick_work_files", str(HERE / "work_files.py"))
        _WF = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(_WF)
    return _WF


def stored_work(ws: Path, req: dict) -> dict:
    """A piece of work from a folder of the user's, as the storage verbs need
    it: its zone, note, name and key, its project and hub, the user's folder
    (`folder`, None when it is not there now, and `given`, where it was),
    the files of it that belong to the work (`members`, None for all), where
    its files live now (`mode`), and Garrick's own folder for them (`files`)."""
    Y, F = your_work(), work_files_lib()
    zone, note, parts, _ = resume_note(ws, req)
    name = work_name(zone, parts)
    project = zone / parts[0]
    hub = project / (parts[0] + ".md")
    given = hub_value(hub, "folder") if hub.is_file() else ""
    if not given or not hub_value(hub, Y.DISCOVERED):
        raise Refused("%s keeps its files in Garrick, not in a folder of yours" % name)
    if name != parts[0]:
        raise Refused("%s is one of several threads; where files live is chosen for a piece of work that is one" % name)
    raw = Path(given).expanduser()
    raw = raw if raw.is_absolute() else ws / raw
    members = None
    pid = hub_value(hub, Y.DISCOVERED)
    for entry in Y.discovery(ws)["folders"].values():
        a = (entry.get("answers") or {}).get(pid)
        if isinstance(a, dict) and a.get("kind") == "names":
            members = [m for m in a.get("members") or [] if isinstance(m, str)]
    fm = {k: hub_value(hub, k) for k in (F.STORAGE, F.MEDIA_KEY, F.MOVED_ON)}
    return {"zone": zone, "note": note, "parts": parts, "name": name, "project": project, "hub": hub,
            "key": "%s/%s" % (zone.name, note.relative_to(zone).as_posix()), "given": raw,
            "folder": raw if raw.is_dir() else None, "members": members, "mode": F.mode(fm), "media": F.media_in(fm),
            "files": F.files_dir(project), "session": work_folder(zone, parts)}


def files_lock(w: dict):
    """One copy, move, undo or refresh at a time on a piece of work."""
    return held("work-files-%s.lock" % work_files_lib().key_hash(w["key"]), wait=2,
                busy="Garrick is already busy with the files of %s" % w["name"])


def storage_rules(w: dict, moved: bool, copy: Optional[bool] = None):
    """The Claude settings of the folder the work's sessions start in, for
    where its files live: Edit denied in the user's folder, always, and in
    Garrick's copy of them (Files/) while there is one and the files are not
    moved in; once they are, the rule on the copy comes off, so Claude may
    edit them. `copy` says whether there is a copy, when it is about to be
    made or deleted. Everything else in the file stays. (the file, the bytes
    it held before or None) when it changed; None when it already said so."""
    Y = your_work()
    path = w["session"].joinpath(*Y.CLAUDE_SETTINGS)
    try:
        before = path.read_bytes()
    except FileNotFoundError:
        before = None
    try:
        data = json.loads(before.decode("utf-8")) if before and before.strip() else {}
        perms = data.setdefault("permissions", {}) if isinstance(data, dict) else None
        deny = perms.setdefault("deny", []) if isinstance(perms, dict) else None
    except ValueError:
        deny = None
    if not isinstance(deny, list):
        raise Refused("this work's Claude settings are not JSON Garrick can add to, so nothing was changed")
    copy_rule = copy_rule_of(w)
    want_copy = not moved and ((w["files"] / ".git").is_dir() if copy is None else copy)
    kept = [r for r in deny if r != copy_rule or want_copy]
    kept += [r for r in Y.read_only_rules(str(w["given"])) if r not in kept]
    if want_copy and copy_rule not in kept:
        kept.append(copy_rule)
    if kept == deny:
        return None
    perms["deny"] = kept
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path, before


def copy_rule_of(w: dict) -> str:
    return "Edit(/%s/**)" % os.path.realpath(str(w["files"])).rstrip("/")


def deny_arg(w: dict, moved: bool) -> str:
    """The same rules as the JSON `--settings` takes, for a headless call."""
    rules = your_work().read_only_rules(str(w["given"]))
    if not moved and (w["files"] / ".git").is_dir():
        rules.append(copy_rule_of(w))
    return json.dumps({"permissions": {"deny": rules}}, ensure_ascii=False)


def commit_storage(ws: Path, w: dict, values: dict, drop: tuple, moved: bool, message: str,
                   copy: Optional[bool] = None, done: str = "") -> None:
    """Garrick's record of where the work's files live, committed by name in
    one commit: the hub's keys, the project's .gitignore, and the Claude
    settings of the folder its sessions start in (storage_rules()). Only what
    changed; all of it put back if the commit is refused. `done` is zone_lock()'s."""
    F = work_files_lib()
    with zone_lock(w["zone"], done=done):
        hub_before = w["hub"].read_bytes()
        hub_text = set_front(hub_before.decode("utf-8"), values, drop=drop)
        files = []
        if hub_text.encode("utf-8") != hub_before:
            w["hub"].write_text(hub_text, encoding="utf-8")
            files.append((w["hub"], hub_before))
        ignore = w["project"] / ".gitignore"
        before = ignore.read_bytes() if ignore.is_file() else None
        text = F.ignore_text(before.decode("utf-8", "replace") if before is not None else None)
        if text is not None:
            ignore.write_text(text, encoding="utf-8")
            files.append((ignore, before))
        try:
            rule = storage_rules(w, moved, copy)
        except Refused:
            for f, b in files:
                f.unlink() if b is None else f.write_bytes(b)
            raise
        if rule is not None:
            files.append(rule)
        if files:
            commit_all(w["zone"], files, ("%s: %s" % (w["name"], message))[:200], wall=wall_refusal(ws))


def let_go(w: dict, new: bool, versions: int = 0) -> None:
    """What a copy or a move made, taken back: a new copy deleted, one that
    was there before put back to its last version, as it was when it had
    `versions` of them: a version made since goes too, and no other."""
    F = work_files_lib()
    if new:
        shutil.rmtree(str(w["files"]), ignore_errors=True)
    elif 0 < versions < F.history_count(w["files"]):
        F.history_drop_last(w["files"])
    else:
        F.history_back(w["files"])


def storage(ws: Path, req: dict, today: dt.date, now: Optional[dt.datetime] = None) -> dict:
    """Where these files live, from the work's page: {"zone", "file", "do"}.

        copy         Keep a copy: made, or an old one picked up, and refreshed
        refresh      Refresh now
        media-in     recordings and video brought into the copy, and out again
        media-out
        move         Move into Garrick
        undo         Undo the move: every file back, never over one
        keep-copy    back to left in place from a copy, keeping it
        delete-copy  back to left in place, the copy deleted; or an old copy deleted
    """
    F = work_files_lib()
    do = req.get("do")
    if do not in FILES_DO:
        raise Refused("not something Garrick does with a work's files: %r" % (do,))
    w = stored_work(ws, req)
    now = now or dt.datetime.now()
    with files_lock(w):
        if do == "copy":
            return keep_a_copy(ws, w, now)
        if do == "refresh":
            return refresh_now(ws, w, now)
        if do in ("media-in", "media-out"):
            return switch_media(ws, w, do == "media-in", now)
        if do == "move":
            return move_in(ws, w, today)
        if do == "undo":
            return undo_move(ws, w)
        if do == "keep-copy":
            if w["mode"] != F.COPY:
                raise Refused("%s has no copy being refreshed" % w["name"])
            commit_storage(ws, w, {}, (F.STORAGE, F.MEDIA_KEY), False, "files left in place, Garrick's copy kept")
            return {"say": "Garrick only reads your folder again. Its copy is kept, and no longer refreshed",
                    "view": your_work().work_id(w["name"], w["key"])}
        return delete_copy(ws, w)


def view_of(w: dict) -> str:
    return your_work().work_id(w["name"], w["key"])


def keep_a_copy(ws: Path, w: dict, now: dt.datetime) -> dict:
    F = work_files_lib()
    if w["mode"] == F.MOVED:
        raise Refused("The files are in Garrick now, so there is no folder to copy them from. Undo the move first")
    if w["mode"] == F.COPY:
        raise Refused("Garrick keeps a copy of %s already; Refresh now brings it up to your folder" % w["name"])
    if w["folder"] is None:
        raise Refused("the folder %s is not there now, so there is nothing to copy" % w["given"].name)
    new = not F.has_copy(w["project"])
    versions = 0 if new else F.history_count(w["files"])
    job = F.Job(ws, w["key"], "copy")
    try:
        done = F.refresh(w["folder"], w["members"], w["files"], w["media"], job,
                         "The first copy" if new else "Refreshed when the copy was picked up again")
        commit_storage(ws, w, {F.STORAGE: F.COPY}, (F.MOVED_ON,), False, "a copy of its files kept in Garrick")
    except F.Stopped:
        let_go(w, new)
        return {"say": "Stopped. Garrick kept nothing, and your folder is as it was", "view": view_of(w), "stopped": True}
    except Refused:
        let_go(w, new, versions)
        raise
    except (F.Refused, OSError) as e:
        let_go(w, new)
        raise Refused("%s, so Garrick kept nothing. Your folder is as it was" % (
            e.strerror if isinstance(e, OSError) and e.strerror else e))
    finally:
        job.end()
    # The first copy changed nothing: it copied the files. A copy picked up again was refreshed, and says what changed.
    F.keep_state(ws, w["key"], refreshed=now.isoformat(timespec="seconds"), via="copy" if new else "pickup", first=new,
                 changed=F.copied_said(done) if new else F.changed_said(done))
    return {"say": ("Garrick keeps a copy now. Your folder is as it was" if new else
                    "Garrick's copy is refreshed and kept again. Your folder is as it was"), "view": view_of(w)}


def refresh_copy(ws: Path, w: dict, now: dt.datetime, via: str) -> dict:
    """The copy brought up to the folder, as Refresh now and Continue do it."""
    F = work_files_lib()
    if w["folder"] is None:
        raise Refused("the folder %s is not there now, so Garrick's copy was not refreshed" % w["given"].name)
    job = F.Job(ws, w["key"], "refresh")
    try:
        done = F.refresh(w["folder"], w["members"], w["files"], w["media"], job)
    except F.Stopped:
        F.history_back(w["files"])
        raise Refused("Stopped. Garrick's copy is as it was")
    except (F.Refused, OSError) as e:
        F.history_back(w["files"])
        raise Refused("Garrick's copy was not refreshed: %s" % (e.strerror if isinstance(e, OSError) and e.strerror else e))
    finally:
        job.end()
    said = F.changed_said(done)
    F.keep_state(ws, w["key"], refreshed=now.isoformat(timespec="seconds"), via=via, changed=said, first=False)
    return {"done": done, "said": said}


def refresh_now(ws: Path, w: dict, now: dt.datetime) -> dict:
    F = work_files_lib()
    if w["mode"] != F.COPY:
        raise Refused("Garrick keeps no copy of %s to refresh" % w["name"])
    said = refresh_copy(ws, w, now, "refresh")["said"]
    return {"say": "Refreshed Garrick's copy. %s Your folder is as it was" % said, "view": view_of(w)}


def switch_media(ws: Path, w: dict, on: bool, now: dt.datetime) -> dict:
    """Recordings and video brought into the copy, or left out from now on;
    the versions already kept stay. The switch is the hub's, committed first,
    then the copy follows it."""
    F = work_files_lib()
    if w["mode"] != F.COPY:
        raise Refused("Garrick keeps no copy of %s" % w["name"])
    if on == w["media"]:
        raise Refused("Recordings and video are %s already" % ("in the copy" if on else "left out"))
    commit_storage(ws, w, {F.MEDIA_KEY: F.MEDIA_IN} if on else {}, () if on else (F.MEDIA_KEY,), False,
                   "recordings and video %s its copy" % ("brought into" if on else "left out of"))
    w = dict(w, media=on)
    try:
        refresh_copy(ws, w, now, "media")
    except Refused as e:
        return {"say": "The switch is %s. %s; the next refresh tries again" % ("on" if on else "off", str(e).rstrip(".")),
                "view": view_of(w)}
    if not on:
        return {"say": "Recordings and video are left out from now on. The versions already kept stay", "view": view_of(w)}
    got = F.sizes({r: s for r, s in F.listing(w["files"]).items() if F.is_media(r)})
    return {"say": "Recordings and video are in Garrick's copy now: %s, %s" % (F.said_files(got["files"]),
                                                                          F.said_size(got["bytes"])), "view": view_of(w)}


def move_in(ws: Path, w: dict, today: dt.date) -> dict:
    """Move into Garrick: every file copied into the work's Files/ folder and
    checked against its original, a version kept, the record committed, and
    only then each file removed from the folder, if it is still as it was
    checked. The folder itself stays, empty, so Undo has somewhere to go, and
    nothing is written into it."""
    F = work_files_lib()
    if w["mode"] == F.MOVED:
        raise Refused("The files of %s are in Garrick already" % w["name"])
    if w["folder"] is None:
        raise Refused("the folder %s is not there now, so there is nothing to move" % w["given"].name)
    new = not F.has_copy(w["project"])
    versions = 0 if new else F.history_count(w["files"])
    job = F.Job(ws, w["key"], "move")
    try:
        try:
            files = F.move_in(w["folder"], w["members"], w["files"], job)
        except F.Stopped:
            let_go(w, new)
            return {"say": "Stopped. Every file is still in your folder, and Garrick kept nothing of the move",
                    "view": view_of(w), "stopped": True}
        except (F.Refused, OSError) as e:
            let_go(w, new)
            raise Refused("%s. Every file is still in your folder" % (
                e.strerror if isinstance(e, OSError) and e.strerror else str(e)).rstrip("."))
        try:
            commit_storage(ws, w, {F.STORAGE: F.MOVED, F.MOVED_ON: today.isoformat()}, (F.MEDIA_KEY,), True,
                           "its files moved into Garrick")
        except Refused:
            let_go(w, new, versions)
            raise
        stayed = F.remove_moved(w["folder"], files, job)
    finally:
        job.end()
    F.keep_state(ws, w["key"], moved=today.isoformat(), stayed=stayed, renamed=[])
    said = "Moved. All %s are in Garrick" % F.said_files(len(files)) if not stayed else \
        "Moved, but %s stayed in the folder, because %s changed or could not be removed there: %s. Garrick has %s as " \
        "%s were checked" % (F.said_files(len(stayed)), "it" if len(stayed) == 1 else "they",
                             ", ".join(os.path.basename(r) for r in stayed[:3]), "it" if len(stayed) == 1 else "them",
                             "it was" if len(stayed) == 1 else "they were")
    return {"say": said, "view": view_of(w)}


FILES_BACK = "the files are back in their folder already, so press again to finish"


def put_moved_back(ws: Path, w: dict) -> tuple:
    """Every file of a moved work back in its folder, checked there, and the
    record back to left in place: (the files put back, the ones renamed).
    A zone that is busy now is refused before any file goes back (#1089)."""
    F = work_files_lib()
    with zone_lock(w["zone"]):
        pass                                    # only a look: commit_storage() takes it again, and it does not nest
    job = F.Job(ws, w["key"], "undo")
    try:
        n = len(F.listing(w["files"]))
        try:
            renamed = F.put_back(w["files"], w["given"], job)
        except (F.Refused, OSError) as e:
            raise Refused("%s. The files are still in Garrick; Undo the move again to put the rest back" % (
                e.strerror if isinstance(e, OSError) and e.strerror else str(e)).rstrip("."))
        job.phase("saving")
        commit_storage(ws, w, {}, (F.STORAGE, F.MOVED_ON, F.MEDIA_KEY), False, "its files put back in the folder",
                       done=FILES_BACK)
    finally:
        job.end()
    F.keep_state(ws, w["key"], renamed=[b for _, b in renamed], moved="", stayed=[])
    return n, renamed


def renamed_said(renamed: list) -> str:
    """Which files Undo put back beside one of the same name, in a sentence; "" for none."""
    if not renamed:
        return ""
    n = len(renamed)
    return ("%s of the same name %s in the folder already, so Garrick's went back beside %s: %s" % (
        "A file" if n == 1 else "%d files" % n, "was" if n == 1 else "were", "it" if n == 1 else "them",
        ", ".join(os.path.basename(b) for _, b in renamed[:3]) + (" and %d more" % (n - 3) if n > 3 else "")))


def undo_said(w: dict, n: int, renamed: list) -> str:
    said = "All %s are back in %s. Garrick only reads them again, and keeps its copy, with its versions, until you " \
           "delete it" % (work_files_lib().said_files(n), w["given"].name)
    return said + (". " + renamed_said(renamed) if renamed else "")


def undo_move(ws: Path, w: dict) -> dict:
    F = work_files_lib()
    if w["mode"] != F.MOVED:
        raise Refused("The files of %s are not in Garrick, so there is nothing to undo" % w["name"])
    n, renamed = put_moved_back(ws, w)
    return {"say": undo_said(w, n, renamed), "view": view_of(w)}


def delete_copy(ws: Path, w: dict) -> dict:
    """The copy deleted, with every version: from a copy kept, back to left in
    place; from left in place, the old copy. Never once the files are moved.
    The record is committed first, the rule on the copy with it; then the
    copy goes."""
    F = work_files_lib()
    if w["mode"] == F.MOVED:
        raise Refused("The files of %s are in Garrick; Undo the move puts them back first" % w["name"])
    if not F.has_copy(w["project"]):
        raise Refused("Garrick keeps no copy of %s" % w["name"])
    versions = F.history_count(w["files"])
    commit_storage(ws, w, {}, (F.STORAGE, F.MEDIA_KEY), False, "Garrick's copy of its files deleted", copy=False)
    shutil.rmtree(str(w["files"]))
    F.keep_state(ws, w["key"], refreshed="", changed="")
    return {"say": "Garrick's copy is deleted, with its %s. Your folder is as it was" % (
        "version" if versions == 1 else "%d versions" % versions), "view": view_of(w)}


def files_stop(ws: Path, req: dict) -> str:
    """Stop, on the page while files are copied and checked: the job ends and
    leaves nothing behind. Refused once files start leaving the folder."""
    F = work_files_lib()
    w = stored_work(ws, req)
    said = F.ask_stop(ws, w["key"])
    if said == "stopping":
        return "Stopping: Garrick takes back what it copied"
    if said == "late":
        raise Refused("Files are already leaving the folder, so the move goes on to the end. Undo the move puts them back")
    raise Refused("Nothing is being copied or moved for %s now" % w["name"])


def files_progress(ws: Path, req: dict) -> dict:
    """How far a copy, a move or an undo has got, for the page to show. Only reads."""
    w = stored_work(ws, req)
    p = work_files_lib().progress(ws, w["key"])
    return {"say": "", "progress": {k: p.get(k) for k in ("kind", "phase", "done", "of", "bytes", "bytes_of")} if p else None}


def opener() -> str:
    """macOS's `open`, which opens a file in the app the Mac uses for it, and a
    folder in Finder; GARRICK_OPEN for a test."""
    tool = os.environ.get("GARRICK_OPEN") or OPEN_TOOL
    if not os.path.isfile(tool):
        raise Refused("Garrick opens files only on a Mac")
    return tool


def open_path(path: Path) -> None:
    try:
        r = subprocess.run([opener(), str(path)], capture_output=True, text=True, timeout=30, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise Refused("%s did not open: %s" % (path.name, e))
    if r.returncode != 0:
        said = (r.stderr or r.stdout).strip().splitlines()
        raise Refused("%s did not open%s" % (path.name, ": " + said[-1] if said else ""))


def in_files(w: dict, rel) -> Path:
    """A file of Garrick's copy or of the moved files, by its path from Files/, never outside it."""
    if not isinstance(rel, str) or not rel or len(rel) > PATH_MAX or "\n" in rel:
        raise Refused("no file named")
    base = w["files"].resolve()
    p = (base / rel).resolve()
    if base not in p.parents or ".git" in p.relative_to(base).parts:
        raise Refused("that file is not one of this work's")
    return p


def work_file(ws: Path, req: dict, today: dt.date) -> str:
    """A work's own file from its page: {"zone", "file", "do", "path"?,
    "version"?, "to"?}. Moved files open in their own app, and Show in Finder
    opens the work's Files/ folder, never one above it. An earlier version, of
    a copy or of moved files, opens to read, from a file of its own, or is
    saved as a separate file where the user chooses (`to`, from the app's
    Save panel), or in Downloads. A version is never put back over a file."""
    F = work_files_lib()
    do = req.get("do")
    if do not in WORK_FILE_DO:
        raise Refused("not something Garrick does with a work's file: %r" % (do,))
    w = stored_work(ws, req)
    if do == "finder":
        if w["mode"] != F.MOVED or not w["files"].is_dir():
            raise Refused("The files of %s are not in Garrick" % w["name"])
        open_path(w["files"])
        return "Showed the files of %s in Finder" % w["name"]
    if do == "open":
        if w["mode"] != F.MOVED:
            raise Refused("The files of %s are in your folder; open them there" % w["name"])
        p = in_files(w, req.get("path"))
        if not p.is_file():
            raise Refused("%s is not in Garrick now; the page rebuilds" % os.path.basename(str(req.get("path"))))
        open_path(p)
        return "Opened %s" % p.name
    rel = req.get("path")
    in_files(w, rel)                                # a path inside the copy, never outside it
    version = req.get("version")
    if not isinstance(version, str):
        raise Refused("no version named")
    if not (w["files"] / ".git").is_dir():
        raise Refused("Garrick keeps no copy of %s" % w["name"])
    data = F.history_blob(w["files"], version, rel)
    stamp = next((t for c, t in F.history_of(w["files"]).get(rel, []) if c == version), None)
    name = F.version_name(rel, dt.datetime.fromtimestamp(stamp) if stamp else dt.datetime.now(), today)
    if do == "version-open":
        box = ws.joinpath(*F.VERSIONS)
        for old in box.glob("*/") if box.is_dir() else []:
            if time.time() - old.stat().st_mtime > 86400:
                shutil.rmtree(str(old), ignore_errors=True)
        dest = box / version[:12] / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.exists():
            dest.chmod(0o644)
        dest.write_bytes(data)
        dest.chmod(0o444)                           # to read: a change belongs in the file itself
        open_path(dest)
        return "Opened %s, to read. Nothing was changed" % name
    to = req.get("to")
    if to is None:
        downloads = Path(os.path.expanduser("~")) / "Downloads"
        if not downloads.is_dir():
            raise Refused("there is no Downloads folder to save it in")
        dest = downloads / name
        n = 2
        while dest.exists():
            stem, ext = os.path.splitext(name)
            dest = downloads / ("%s %d%s" % (stem, n, ext))
            n += 1
    else:
        if not isinstance(to, str) or not os.path.isabs(to) or "\n" in to or len(to) > PATH_MAX:
            raise Refused("not a place to save it")
        dest = Path(to)
        real = os.path.realpath(str(dest.parent))
        for keep in [w["given"]] + ([] if w["mode"] == F.MOVED else [w["files"]]):
            k = os.path.realpath(str(keep))
            if real == k or real.startswith(k + os.sep):
                raise Refused("Save it somewhere outside %s: Garrick never writes there" % (
                    "your folder %s" % w["given"].name if keep == w["given"] else "Garrick's copy"))
        if not dest.parent.is_dir():
            raise Refused("the folder to save it in is not there")
    dest.write_bytes(data)
    return "Saved %s in %s. Nothing else was changed" % (dest.name, dest.parent.name)
# ---- end of where a work's files live -----------------------------------------------


# ---- a note previewed from Explore (#206) ---------------------------------------
# A node's card on the graph offers Preview: the note read here, drawn by
# guide.py's renderer, the one the Guide and the release notes are drawn with,
# and shown over the graph; and, from the preview, Open in default app, the
# note opened by `open` in whatever app the Mac uses for a .md file, whatever
# Settings › Opening a thread says. Both only read. A note is named by its path
# from the workspace's folder, and only a Markdown file inside Zones/ or Wikis/,
# once every link on the way is followed, is either read or opened. A note
# larger than NOTE_MAX is not drawn, and opens in its own app instead.
_GUIDE = None
NOTE_PLACES = ("Zones", "Wikis")
NOTE_MAX = 400 * 1000
NOTE_PROPS = 16                 # properties drawn above a note, at most
NOTE_FM = re.compile(r"\A---[ \t]*\r?\n(.*?)^(?:---|\.\.\.)[ \t]*(?:\r?\n|\Z)", re.S | re.M)
NOTE_KEY = re.compile(r"^([A-Za-z_][\w-]*)[ \t]*:[ \t]*(.*?)\s*$")
NOTE_ITEM = re.compile(r"^[ \t]+-[ \t]+(.*?)\s*$")


class Missing(Refused):
    """A note that is not there: the reply says so in `missing`, so the page
    offers no Open in default app for it."""
    reply = {"missing": True}


def guide_lib():
    """guide.py, beside this file: the one Markdown renderer."""
    global _GUIDE
    if _GUIDE is None:
        spec = importlib.util.spec_from_file_location("garrick_guide", str(HERE / "guide.py"))
        _GUIDE = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(_GUIDE)
    return _GUIDE


def gone(name: str) -> Missing:
    return Missing("%s is not there any more: it was moved, renamed or deleted after the page was built" % name)


def note_file(ws: Path, rel) -> Path:
    """A note by its path from the workspace, as the graph names it: a .md
    file inside Zones/ or Wikis/ once every link is followed, so a note that
    links to one elsewhere in them is read, and `..`, a hidden folder or a
    link that leads out of them is refused. One that is not there is Missing."""
    if not isinstance(rel, str) or not rel or len(rel) > PATH_MAX or any(c in rel for c in "\n\r\x00\\"):
        raise Refused("no note named")
    parts = rel.split("/")
    if parts[0] not in NOTE_PLACES or any(p in ("", ".", "..") or p.startswith(".") for p in parts):
        raise Refused("Garrick previews only a note in a zone or a wiki")
    name = parts[-1][:-3] if parts[-1].endswith(".md") else parts[-1]
    if not rel.endswith(".md"):
        raise Refused("%s is not a Markdown note, so Garrick does not preview it" % name)
    p = (ws / rel).resolve()
    if p.suffix != ".md" or not any(root in p.parents for root in ((ws / place).resolve() for place in NOTE_PLACES)):
        raise Refused("%s leads outside the zones and wikis, so Garrick does not preview it" % name)
    if not p.is_file():
        raise gone(name)
    return p


def note_props(block: str) -> list:
    """A note's frontmatter as (key, value) to show: a key's value, or its
    list on the lines under it or in brackets, joined by commas. A nested map
    is left out; it is not what a reader looks for above a note."""
    props: list = []
    for line in block.splitlines():
        m, item = NOTE_KEY.match(line), NOTE_ITEM.match(line)
        if m:
            v = m.group(2)
            props.append([m.group(1), [x.strip() for x in v[1:-1].split(",")] if v[:1] == "[" and v[-1:] == "]" else [v], False])
        elif item and props:
            props[-1][1].append(item.group(1))
        elif props and line.strip() and line[:1] in " \t":
            props[-1][2] = True                     # a key under a key: a nested map
    out = []
    for key, values in [(k, v) for k, v, nested in props if not nested][:NOTE_PROPS]:
        values = [v[1:-1] if len(v) > 1 and v[0] == v[-1] and v[0] in "'\"" else v for v in values]
        if any(values):
            out.append((key, ", ".join(v for v in values if v)))
    return out


def note_read(ws: Path, req: dict) -> dict:
    """Preview (#206): {"path"}, the note drawn as HTML, its frontmatter as a
    short list of properties above it, with its title. Nothing is written."""
    p = note_file(ws, req.get("path"))
    try:
        size = p.stat().st_size
        with p.open("rb") as f:
            data = f.read(NOTE_MAX + 1) if size <= NOTE_MAX else b""
    except FileNotFoundError:
        raise gone(p.stem)
    except OSError as e:
        raise Refused("%s could not be read: %s" % (p.stem, (e.strerror or str(e)).lower()))
    if size > NOTE_MAX or len(data) > NOTE_MAX:
        raise Refused("%s is too large to preview here (%s); open it in its own app"
                      % (p.stem, work_files_lib().said_size(max(size, len(data)))))
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise Refused("%s could not be read: it is not text Garrick can read (UTF-8)" % p.stem)
    G, m = guide_lib(), NOTE_FM.match(text)
    # a draft copy (#994): the original in words, and no fingerprint of its text, which only Garrick reads
    props = note_props(m.group(1)) if m else []
    if any(k == "revises_text" for k, v in props):
        props = [("draft of" if k == "revises" else k, v) for k, v in props if k != "revises_text"]
    title = next((v for k, v in props if k == "title"), "") or p.stem
    shown = "".join("<div><dt>%s</dt><dd>%s</dd></div>" % (html.escape(k), G.inline(v)) for k, v in props if k != "title")
    body = G.blocks(text[m.end():] if m else text)
    return {"say": "Read %s" % p.stem, "title": title,
            "html": ('<dl class="nv-props">%s</dl>' % shown if shown else "") + (body or '<p class="nv-none">This note is empty.</p>')}


ALIAS_MAGIC = b"book\x00\x00\x00\x00mark"      # how a Finder alias file begins, whatever it is named


def note_open(ws: Path, req: dict) -> str:
    """Open in default app (#206): {"path"}, the note opened by `open`, in the
    app the Mac uses for a .md file, never one of Garrick's launchers. Only a
    note reached with no symlink anywhere below the workspace's folder, and
    never a Finder alias named as a note, which `open` would follow, as
    Garrick.app's workspaceFile() and runsSomething() refuse them (#318)."""
    p = note_file(ws, req.get("path"))
    rel = str(req.get("path"))
    name = p.stem
    at = ws
    for part in rel.split("/"):
        at = at / part
        if at.is_symlink():
            raise Refused("%s is reached through a link, so Garrick does not open it" % name)
    try:
        with p.open("rb") as f:
            alias = f.read(len(ALIAS_MAGIC)) == ALIAS_MAGIC
    except OSError as e:
        raise Refused("%s could not be read: %s" % (name, (e.strerror or str(e)).lower()))
    if alias:
        raise Refused("%s is an alias, not a note, so Garrick does not open it" % name)
    open_path(p)
    return "Opened %s" % p.stem
# ---- end of a note previewed ----------------------------------------------------


def fix_finding(ws: Path, req: dict) -> str:
    """The Fix button on a `check` chip's finding (#179): Nurture's own
    mechanical fix for the note it names, and nothing else. `nurture.py fix
    --yes --scope <note>` gathers the findings again, so a finding fixed
    meanwhile, or one whose fix it would now hold, is refused in its words
    rather than guessed at; it commits in the zone, one commit, and puts the
    note back when the wall check refuses. GARRICK_HEADLESS=1, as the nightly
    run sets it, keeps it to the kinds registered as unattended and reads
    drift from what drift.py last saved, since the app may not read a cloud
    folder. Run under the zone's lock, as every edit of a zone from the page."""
    zone = zone_dir(ws, req.get("zone"))
    note = live_note(zone, req.get("file"))
    tool = ws / "System" / "tools" / "nurture.py"
    if not tool.is_file():
        raise Refused("System/tools/nurture.py is missing; update Garrick")
    scope = note.relative_to(ws.resolve()).as_posix()
    with zone_lock(zone):
        try:
            r = subprocess.run([sys.executable, str(tool), "--root", str(ws), "fix", "--scope", scope, "--yes", "--json"],
                               capture_output=True, text=True, timeout=COMMIT_TIMEOUT + GIT_TIMEOUT, stdin=subprocess.DEVNULL,
                               cwd=str(ws), env=dict(os.environ, GARRICK_HEADLESS="1"))
        except subprocess.TimeoutExpired:
            raise Refused("nurture.py was still running after %s and was stopped; look at git status in %s"
                          % (how_long(COMMIT_TIMEOUT + GIT_TIMEOUT), zone.name))
    try:
        out = json.loads(r.stdout)
    except ValueError:
        said = (r.stderr or r.stdout).strip().splitlines()
        raise Refused(said[-1] if said else "nurture.py did not answer")
    fixed = [i for i in out.get("fixed") or [] if isinstance(i, dict)]
    if out.get("refused"):
        raise Refused(wall_refusal(ws) or "the zone's wall check refused the commit, so the note is as it was")
    if not fixed:
        held = [str(i.get("held") or "") for i in out.get("held") or [] if isinstance(i, dict) and i.get("held")]
        raise Refused("not fixed: %s" % held[0] if held else "nothing here has a mechanical fix any more; the page rebuilds now")
    return "Fixed: %s" % "; ".join(str(i.get("said") or i.get("line") or "") for i in fixed)


def look_now(ws: Path) -> object:
    """*Look now* on the Context tab (#969): Nurture over the whole workspace, started in the background and not waited for,
    as `fix` runs it (GARRICK_HEADLESS=1, so drift is read from what drift.py last saved). It lists and records; it applies
    no fix and calls no assistant. Nothing of the request is used. One run at a time: the run holds the lock, and a second
    press says that it is looking already."""
    tool = ws / "System" / "tools" / "nurture.py"
    if fcntl is None or not tool.is_file():
        raise Refused("System/tools/nurture.py is missing; update Garrick")
    folder = ws / "System" / "generated" / "nurture"
    folder.mkdir(parents=True, exist_ok=True)
    if '"look"' not in tool.read_text(encoding="utf-8", errors="replace"):      # a kept older nurture.py has no such step: the run would only fail
        (folder / "look.state").write_text('{"state": "failed"}\n', encoding="utf-8")        # so that the pane says it, and not only the toast
        raise Refused("System/tools/nurture.py is older than this button, so Garrick cannot look: ask your assistant to merge the update")
    fd = os.open(str(folder / "look.lock"), os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0), 0o600)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return {"say": "Garrick is looking already."}
        state = folder / "look.state"
        state.write_text('{"state": "running"}\n', encoding="utf-8")
        try:
            subprocess.Popen([sys.executable, str(tool), "--root", str(ws), "look"], cwd=str(ws), stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True, pass_fds=(fd,),
                             env=dict(os.environ, GARRICK_HEADLESS="1"))
        except OSError:
            state.write_text('{"state": "failed"}\n', encoding="utf-8")
            raise Refused("Garrick could not start looking")
    finally:
        os.close(fd)            # the run holds its own copy of the open lock
    return {"say": "Garrick is looking through your workspace."}


# ---- an answer to a finding on the queue (#535) ------------------------------------------------------------------
_FQ = None
FINDING_RUN = 240       # seconds a history.py or check.py run may take, apart from its commit


def finding_queue():
    """finding_queue.py, beside this file: which answers each kind of finding takes."""
    global _FQ
    if _FQ is None:
        spec = importlib.util.spec_from_file_location("garrick_finding_queue", str(HERE / "finding_queue.py"))
        _FQ = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(_FQ)
    return _FQ


def finding_tool(ws: Path, *name: str) -> Path:
    tool = ws.joinpath("System", "tools", *name)
    if not tool.is_file():
        raise Refused("System/tools/%s is missing; update Garrick" % "/".join(name))
    return tool


def finding_run(ws: Path, args: list) -> subprocess.CompletedProcess:
    try:
        return subprocess.run([sys.executable] + [str(a) for a in args], capture_output=True, text=True, timeout=FINDING_RUN,
                              stdin=subprocess.DEVNULL, cwd=str(ws), env=dict(os.environ, GARRICK_HEADLESS="1"))
    except subprocess.TimeoutExpired:
        raise Refused("%s was still running after %s and was stopped" % (Path(str(args[0])).name, how_long(FINDING_RUN)))


def finding_path(ws: Path, req: dict) -> tuple:
    """(the path as sent, the file) for a path from the workspace's root: relative, inside it, and there."""
    rel = req.get("path")
    if not isinstance(rel, str) or not rel or rel.startswith(("/", "~")) or "\\" in rel or "\0" in rel or ".." in rel.split("/"):
        raise Refused("not a path in this workspace")
    full = (ws / rel).resolve()
    if ws.resolve() not in full.parents or not full.exists():
        raise Refused("that file or folder is not there any more; the page rebuilds now")
    return rel, full


def finding_note(ws: Path, rel: str) -> tuple:
    """(the zone, the note) for a hub or a thread note of a zone: `Zones/<Zone>/<Project>/<Project>.md` or
    `Zones/<Zone>/<Project>/Threads/<Thread>/<Thread>.md`, the only notes a "too long" finding is about."""
    parts = rel.split("/")
    if len(parts) < 3 or parts[0] != "Zones":
        raise Refused("only a note in a zone can be answered here")
    stem = parts[-1][:-3] if parts[-1].endswith(".md") else ""
    if not ((len(parts) == 4 and stem == parts[2]) or (len(parts) == 6 and parts[3] == "Threads" and stem == parts[4])):
        raise Refused("that is not a project page or a thread note")
    zone = zone_dir(ws, parts[1])
    return zone, live_note(zone, "/".join(parts[2:]))


def finding_preview(ws: Path, rel: str) -> dict:
    finding_note(ws, rel)                 # a hub or a thread note of a zone, as Move older entries asks of it
    tool = finding_tool(ws, "history.py")
    r = finding_run(ws, [tool, "--root", ws, "dry-run", rel, "--json"])
    try:
        plan = json.loads(r.stdout)[0]
    except (ValueError, IndexError, TypeError):
        said = (r.stderr or r.stdout).strip().splitlines()
        raise Refused(said[-1] if said else "history.py did not answer")
    if plan.get("skipped"):
        raise Refused("nothing can move here: %s" % plan["skipped"])
    n = int(plan.get("entries_moved") or 0)
    if not n:
        return {"say": "Nothing would move: no dated entry is old enough to leave this page.", "detail": ""}
    detail = finding_run(ws, [tool, "--root", ws, "dry-run", rel]).stdout.strip()
    about = finding_queue().about
    return {"say": "%d older entr%s would move to history, taking the page from %s words to %s words." % (
        n, "y" if n == 1 else "ies", about(int(plan.get("words_before") or 0)), about(int(plan.get("words_after") or 0))),
        "detail": detail}


def finding_move(ws: Path, rel: str) -> str:
    """Move a note's older entries to history files, committed in its zone by the page's own commit, so the wall check
    runs and a refusal puts every file back as it was."""
    zone, note = finding_note(ws, rel)
    tool = finding_tool(ws, "history.py")
    with zone_lock(zone):
        r = finding_run(ws, [tool, "--root", ws, "dry-run", rel, "--json"])
        try:
            plan = json.loads(r.stdout)[0]
        except (ValueError, IndexError, TypeError):
            raise Refused("history.py did not answer")
        if plan.get("skipped"):
            raise Refused("nothing can move here: %s" % plan["skipped"])
        if not plan.get("entries_moved"):
            raise Refused("nothing is old enough to move, so the note is as it was")
        folder = note.parent / "history"
        writes = [note] + [folder / ("%s history %s.md" % (note.stem, q)) for q in plan.get("quarters") or []]
        before = {f: (f.read_bytes() if f.is_file() else None) for f in writes}
        r = finding_run(ws, [tool, "--root", ws, "apply", rel, "--json"])
        try:
            done = json.loads(r.stdout)[0]
        except (ValueError, IndexError, TypeError):
            raise Refused("history.py did not answer; look at git status in %s" % zone.name)
        if done.get("error") or done.get("skipped") or not done.get("done"):
            raise Refused("not moved: %s" % (done.get("error") or done.get("skipped") or "history.py moved nothing"))
        try:
            commit_all(zone, [(f, before[f]) for f in writes if f.is_file()],
                       "%s: older entries of %s moved to history\n\n%s: %s" % (zone.name, note.stem, engine_module().TRAILER, os.urandom(4).hex()),
                       wall=wall_refusal(ws))      # marked as the page's own change, so the queue's Undo can take it back (#763)
        except Refused:
            if folder.is_dir() and not any(folder.iterdir()):
                folder.rmdir()
            raise
    return "Moved %d older entr%s of %s to history" % (done["entries_moved"], "y" if done["entries_moved"] == 1 else "ies", note.stem)


_ENGINE = None


def engine_module():
    """engine.py, beside this file: the one place a bounded edit is run and committed (#592)."""
    global _ENGINE
    if _ENGINE is None:
        sys.path.insert(0, str(HERE))
        spec = importlib.util.spec_from_file_location("garrick_page_engine", str(HERE / "engine.py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _ENGINE = mod
    return _ENGINE


BOUNDED_COMMIT = {("wall", "take-out"): "Take private material out of a page", ("resume-long", "shorten"): "Shorten a resume point",
                  ("meeting-long", "shorten"): "Shorten a meeting page", ("fix-failed", "fix-now"): "Make a small fix to a page"}


TODO_LONG_RAW = 200                 # check.py's TODO_LONG: a line whose text reaches this is a candidate; its own links are read, never its words
MOST_THREAD_NOTES = 7               # the thread notes one to-do engine run may also change (the engine takes eight files in all)


def todo_thread_notes(ws: Path, rel: str) -> list:
    """The thread notes of a zone that the long lines of its Todo.md name by link (`[[Thread]]`), as paths from the workspace,
    worked out before the engine runs so that it can be held to them (#626). A link that reaches no note or more than one, a
    link that is a symlink, and a count over MOST_THREAD_NOTES give none at all: then the run may change Todo.md only."""
    parts = rel.split("/")
    zone = zone_dir(ws, parts[1])
    try:
        text = (ws / rel).read_text(encoding="utf-8")
    except (OSError, ValueError):
        return []
    names = []
    for line in text.splitlines():
        if re.match(r"^- \[[ xX]\] ", line) and len(line) > TODO_LONG_RAW:
            for m in re.finditer(r"\[\[([^\]|#]+)", line):
                name = m.group(1).strip()
                if name and name not in names:
                    names.append(name)
    found = []
    for name in names:
        if "/" in name or "\\" in name or name.startswith(".") or "\0" in name:
            return []
        hits = [c for c in list(zone.glob("*/Threads/%s/%s.md" % (name, name))) + [zone / name / ("%s.md" % name)] if c.is_file()]
        if len(hits) != 1 or hits[0].is_symlink() or zone.resolve() not in hits[0].resolve().parents:
            return []
        found.append(str(hits[0].resolve().relative_to(ws.resolve())))
    return found if len(found) <= MOST_THREAD_NOTES else []


def correction_on_record(ws: Path, rel: str, old: str, new: str) -> bool:
    """Whether the Nurture record still holds the correction the request names, for that file (#626): the values ride with the
    request, but only a pair the last runs recorded is ever acted on."""
    mine = 'Correct "%s" to "%s": ' % (old, new)
    folder = ws / "System" / "generated" / "nurture"
    try:
        days = sorted(f for f in folder.glob("*.json") if f.is_file() and not f.is_symlink())[-3:]
    except OSError:
        return False
    for f in days:
        try:
            rec = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        left = rec.get("left") if isinstance(rec, dict) else None
        for items in (left.values() if isinstance(left, dict) else []):
            for i in items if isinstance(items, list) else []:
                if isinstance(i, dict) and i.get("kind") == "correction" and i.get("path") == rel and str(i.get("line") or "").startswith(mine):
                    return True
    return False


def correction_files(ws: Path, rel: str, old: str, new: str):
    """The files `correct.py` lists for a correction, when the engine can finish all of them: every copy a live `.md` page of the
    finding's own zone, no other repository, no raw record, no memory entry, no page outside the zone, and the finding's own
    file among them. None otherwise, and the correction stays with a visible assistant: nothing crosses a zone (#626)."""
    for v in (old, new):
        if not isinstance(v, str) or not v or len(v) > 200 or any(c in v for c in "\n\r\0\""):
            raise Refused("that correction is not on the record any more; the page rebuilds now")
    if old == new or not correction_on_record(ws, rel, old, new):
        raise Refused("that correction is not on the record any more; the page rebuilds now")
    r = finding_run(ws, [finding_tool(ws, "correct.py"), "--root", ws, "--old=%s" % old, "--new=%s" % new, "--json"])
    try:
        hits = json.loads(r.stdout).get("hits")
    except (ValueError, TypeError, AttributeError):
        raise Refused("correct.py did not answer")
    if not isinstance(hits, list) or not hits:
        raise Refused("nothing holds the old value any more, so there is nothing to finish; the page rebuilds now")
    zone = "/".join(rel.split("/")[:2]) + "/"
    files = []
    for h in hits:
        path = h.get("path") if isinstance(h, dict) else None
        if not (isinstance(path, str) and h.get("kind") not in ("raw", "memory", "context") and h.get("edited") and path.endswith(".md")
                and path.startswith(zone) and ".." not in path.split("/") and not (ws / path).is_symlink()):
            return None
        files.append(path)
    return files if rel in files and len(files) <= engine_module().MOST_FILES else None


def finding_bounded(ws: Path, req: dict, kind: str, answer: str, rel: str) -> object:
    """A handoff answer that is one bounded edit of the finding's own file (finding_queue.BOUNDED), run by the engine in the
    background, in that file's zone or wiki, committed through its wall check. With the engine unavailable the reply says so
    (`unavailable`) and the page opens a visible assistant instead, as before. A refusal is the reply's sentence. A split
    may also create new notes in its own folder, and nowhere else (#626). A to-do list's run may also change the thread notes its
    long lines name, and a correction's the files correct.py lists for it, in the finding's own zone (#626): both lists are
    worked out here and the engine holds the run to them."""
    fq = finding_queue()
    parts = rel.split("/")
    if len(parts) < 3 or parts[0] not in ("Zones", "Wikis") or not rel.endswith(".md"):
        raise Refused("only a page of a zone or a wiki can be changed here")
    if kind == "note-long":
        finding_note(ws, rel)                 # a hub or a thread note of a zone, the only notes a split is about
    files, request, new_in = [rel], None, ""
    if kind == "todo-long":
        if parts[0] != "Zones" or len(parts) != 3 or parts[2] != "Todo.md":
            raise Refused("that is not a zone's to-do list")
        threads = todo_thread_notes(ws, rel)
        files, request = [rel] + threads, fq.bounded_todo_request(rel, threads)
    elif kind == "correction":
        if parts[0] != "Zones":
            raise Refused("only a page of a zone can be corrected here")
        old, new = req.get("old"), req.get("new")
        files = correction_files(ws, rel, old, new)
        if files is None:
            return {"say": "This correction reaches more than the engine may change, so it goes to a visible assistant.", "unavailable": True}
        request = fq.bounded_correction_request(old, new)
    else:
        new_in = fq.bounded_new_in(kind, answer, rel)
    if request is None:
        request = fq.bounded_request(kind, answer, rel)
    said = BOUNDED_COMMIT.get((kind, answer)) or fq.BOUNDED_MESSAGE.get((kind, answer), "Change a page")      # one fixed sentence: never the path or the page's name
    run = engine_module().run_bounded
    got = run(ws, parts[1], files, request, said, new_in=new_in) if new_in else run(ws, parts[1], files, request, said)
    if got.get("unavailable"):
        return {"say": got["say"], "unavailable": True}
    if not got.get("ok"):
        raise Refused(got.get("say") or "That did not work.")
    return {"say": fq.bounded_said(kind, ws, rel), "commit": got["commit"], "files": got["files"], "repo": got["repo"],
            "undo": {"verb": "finding", "kind": kind, "path": rel, "answer": fq.UNDO, "commit": got["commit"], "repo": got["repo"]}}


COMMIT_MOST = 50                    # the most files one commit from the page may name (status.py's COMMIT_MOST)
COMMIT_AGE_DAYS = 30                # a change older than this is not committed from the page (status.py's COMMIT_AGE)


def engine_lib():
    """engine.py through engine_module(), the one loader of it (#592); None where it does not load."""
    try:
        return engine_module()
    except Exception:
        return None


def changed_now(folder: Path) -> tuple:
    """The files `git status` shows as changed in `folder`, as paths from it, and the ones in conflict. Refuses when git
    does not answer."""
    code, out = git(folder, "status", "--porcelain", "-z", "--untracked-files=all")
    if code != 0:
        raise Refused("git did not answer, so nothing was committed")
    found, conflicted, items, i = [], set(), out.split("\0"), 0
    while i < len(items):
        item = items[i]
        i += 1
        if len(item) < 4:
            continue
        xy, path = item[:2], item[3:]
        if xy[0] in "RC" or xy[1] in "RC":
            i += 1                     # the old name of a rename follows its new one
        if "U" in xy or xy in ("AA", "DD"):
            conflicted.add(path)
        found.append(path)
    return found, conflicted


def commit_files(ws: Path, req: dict, now=None) -> object:
    """*Commit them* on the Overview (#595): the listed files of one zone's repository, committed by the engine's
    bounded commit, or that commit taken back. Everything the request names is checked again here, against the
    repository as it is now: a file the row did not list, a link, a conflict, a change older than COMMIT_AGE_DAYS and
    a list longer than COMMIT_MOST each refuse it whole, and nothing is written. Without a bounded commit in the
    engine, or with the engine unavailable, nothing is written either."""
    eng = engine_lib()
    if req.get("undo") is not None:
        undo = getattr(eng, "undo_bounded", None) if eng is not None else None
        sha, repo = req.get("undo"), req.get("repo")
        if not (isinstance(sha, str) and re.fullmatch(r"[0-9a-f]{7,40}", sha) and isinstance(repo, str)
                and re.fullmatch(r"Zones/[^/\\.][^/\\]*", repo) and not repo.startswith("Zones/_")):
            raise Refused("that is not a commit this page made")
        zone_dir(ws, repo.split("/", 1)[1])
        if not callable(undo):
            raise Refused("this Garrick cannot take that commit back from the page, so nothing was changed")
        out = undo(ws, repo, sha)
        if not isinstance(out, dict) or not out.get("ok"):
            raise Refused((out or {}).get("say") or "the commit was not taken back")
        return {"say": out.get("say") or "Undone."}
    files = req.get("files")
    if not (isinstance(files, list) and files and len(files) <= COMMIT_MOST and all(isinstance(f, str) and f for f in files)
            and len(set(files)) == len(files)):
        raise Refused("name the files to commit: at least one and no more than %d" % COMMIT_MOST)
    zone = zone_dir(ws, req.get("zone"))
    run = getattr(eng, "run_bounded", None) if eng is not None else None
    if not callable(run):
        raise Refused("this Garrick cannot make that commit from the page, so nothing was committed")
    prefix = zone.relative_to(Path(ws).resolve()).as_posix() + "/"
    changed, conflicted = changed_now(zone)
    limit = time.time() - COMMIT_AGE_DAYS * 86400
    for f in files:
        pure = Path(f)
        if pure.is_absolute() or ".." in pure.parts or "\n" in f or "\0" in f or not f.startswith(prefix):
            raise Refused("%s is not a file of %s, so nothing was committed" % (f, zone.name))
        inside = f[len(prefix):]
        if inside not in changed:
            raise Refused("%s is not a changed file of %s now, so nothing was committed" % (f, zone.name))
        if inside in conflicted:
            raise Refused("%s is in conflict, so nothing was committed" % f)
        target = zone / inside
        if target.is_symlink():
            raise Refused("%s is a link, so nothing was committed" % f)
        try:
            if target.stat().st_mtime < limit:
                raise Refused("%s changed more than %d days ago and may belong in .gitignore, so nothing was committed" % (f, COMMIT_AGE_DAYS))
        except OSError:
            pass                        # a deleted file has no date; its deletion is the change
    out = run(ws, zone.name, list(files), "", "")
    if not isinstance(out, dict) or out.get("unavailable"):
        raise Refused((out or {}).get("say") or "the assistant is not available for this, so nothing was committed")
    if not out.get("ok"):
        raise Refused(out.get("say") or "nothing was committed")
    return {"say": out.get("say") or "Committed %d file%s in %s." % (len(files), "" if len(files) == 1 else "s", zone.name),
            "bounded": {"commit": str(out.get("commit") or ""), "repo": str(out.get("repo") or "Zones/" + zone.name),
                        "files": [str(x) for x in (out.get("files") or files)]}}


class Unavailable(Refused):
    """A refusal that tells the page the background assistant is not there, with the request to give a visible one."""

    def __init__(self, say: str, request: str):
        super().__init__(say)
        self.reply = {"unavailable": True, "request": request}


CHASE_RUNNER = None         # a test's stand-in for the assistant call that drafts a chase
CHASE_DRAFT = 2000          # characters of a draft kept


def chase_setting(ws: Path) -> str:
    """The connector tool a chase is queued with, `chase.tool` of System/garrick-settings.json, as the owner wrote it, or
    "": it must be shaped as a connector tool and be one that sends. Nothing else is ever held for a chase."""
    try:
        saved = prefs().lib(ws).read_settings(ws)
    except Exception:
        saved = {}
    tool = (saved.get("chase") or {}).get("tool") if isinstance(saved.get("chase"), dict) else ""
    eng = engine_lib()
    held = getattr(eng, "hold", None) if eng is not None else None
    if not isinstance(tool, str) or held is None or not held.TOOL_RE.match(tool) or held.kind_of({"tool": tool}) != "send":
        return ""
    return tool


def chase(ws: Path, req: dict) -> object:
    """*Chase* on a Follow-ups row: draft the message that asks for what a Waiting on line is waiting for, and, where
    the owner has set a send tool and the person's address is in this zone's Inbox, queue it for their yes through
    `hold`. Nothing is sent from here, whatever the autonomy: Act and Full queue it, Read shows the draft. The line, the
    person, the address, the tool and the words of the confirmation are all built here, from the zone's own files and
    the owner's settings; what the assistant wrote is the body of the message and nothing else. A line that has moved
    since the page was built is refused."""
    zone = zone_dir(ws, req.get("zone"))
    key = req.get("key")
    if req.get("file") not in (None, "Todo.md") or not isinstance(key, str) or not re.fullmatch(r"[0-9a-f]{16}", key):
        raise Refused("that is not a line of the zone's Todo.md")
    task = next((t for t in todo_lines().tasks(str(zone)) if t["key"] == key and t["file"] == "Todo.md" and t["waiting"]), None)
    if task is None:
        raise Refused("that line has changed since the page was built; it rebuilds now, try again")
    try:
        found = json.loads((zone / ".todo-followups.json").read_text(encoding="utf-8")).get(key)
    except (OSError, ValueError, AttributeError):
        found = None
    found = found if isinstance(found, dict) else {}
    person = " ".join(str(found.get("person") or "").split())[:80]
    line = " ".join(plain_line(task["text"]).split())[:300]
    reply_day = " ".join(str(found.get("date") or "").split())[:10]
    # The source's own words (a mail subject, a page title) are inbound text: they never reach the drafting prompt.
    kind = "a meeting page" if str(found.get("source") or "").startswith("Wikis/") else "a mail"
    source = ("%s, dated %s" % (kind, reply_day) if reply_day else kind) if found.get("title") else ""
    ask_for = "chase %s about: %s" % (person or "them", line)
    eng = engine_lib()
    chan = getattr(eng, "channels", None) if eng is not None else None
    saved = {}
    try:
        saved = prefs().lib(ws).read_settings(ws)
    except Exception:
        pass
    if eng is None or chan is None or saved.get("ask") is False:
        raise Unavailable("The background assistant is not available, so nothing was drafted or sent. Ask your assistant to %s." % ask_for, ask_for)
    cap = chan.capability(ws)
    if chan.assistant() != "claude" or not cap.get("ok"):
        raise Unavailable("The background assistant is not available, so nothing was drafted or sent. Ask your assistant to %s." % ask_for, ask_for)
    autonomy = chan.effective(ws, "ask", cap)["autonomy"]
    hold = eng.hold
    exchange = "chase-%s" % key
    if any(e.get("exchange") == exchange for e in hold.pending()):
        raise Refused("a chase for that line is already waiting for your yes")
    prompt = ("Write the short message the user would send to %s to ask for what this line says is owed, in plain words, "
              "polite, no more than five sentences, with no subject line and no greeting name you do not know. Say the "
              "message and nothing else; do not send anything.\n<line>%s</line>%s"
              % (person or "the person it is about", line, "\nA reply of theirs exists: %s." % source if source else ""))
    got = eng.run(ws, "ask", prompt, zone.name, {"id": exchange}, CHASE_RUNNER, cap, level="read")
    draft = str(got.get("say") or "").strip()[:CHASE_DRAFT]
    if not got.get("ok") or not draft:
        raise Refused(draft or "the assistant could not draft it, so nothing was sent")
    for e in got.get("held") or []:
        hold.cancel(e["id"])                        # a drafting call has no `hold` tool; any entry it made is taken away
    tool = chase_setting(ws) if autonomy in ("act", "full") else ""
    todo = load_todo_skill(ws)
    to = todo.sender_address(Path(ws).resolve(), zone, person) if tool and todo is not None and person else ""
    # The confirmation of a held send shows at most hold.SHOWN_TEXT characters of the body. A longer draft is never
    # held, so a yes never sends words the confirmation did not show: it is given to copy instead.
    too_long = len(draft) > getattr(hold, "SHOWN_TEXT", 0)
    if not tool or not to or too_long:
        why = ("this is the Ask channel at Read" if autonomy == "read" else
               "no send tool is set for it under chase in System/garrick-settings.json" if not tool else
               "no address for %s is in the zone's Inbox" % (person or "them") if not to else
               "the draft is longer than a confirmation can show in full")
        return {"say": "Here is a draft. Nothing was sent, and nothing is waiting for your yes: %s." % why, "draft": draft, "held": ""}
    entry = hold.add("ask", zone.name, exchange, "Send a follow-up to %s about: %s" % (person, line[:120]), to,
                     {"tool": tool, "args": {"to": [to], "subject": "Following up: %s" % line[:80], "body": draft}})
    return {"say": "A follow-up to %s is waiting for your yes. Nothing has been sent." % person, "draft": draft, "held": entry["id"]}


def plain_line(text: str) -> str:
    """A Todo line's words without its links, tags and fields, for a sentence."""
    text = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]+)\]\]", r"\1", str(text or ""))
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"(?:📅|📆|🗓|⏳|⌛|🛫|➕|✅|❌)\ufe0f? *\d{4}-\d{2}-\d{2}", "", text)
    return re.sub(r"(?:^|\s)#[\w/-]+", "", text).strip(" ·")


def load_todo_skill(ws: Path):
    """The todo skill's todo.py, the workspace's own copy first, then the one in a Garrick clone, or None."""
    for src in (Path(ws) / "System" / "skills" / "todo" / "todo.py", HERE.parent / "skills" / "todo" / "todo.py",
                HERE.parent.parent / "template" / "System" / "skills" / "todo" / "todo.py"):
        if not src.is_file():
            continue
        try:
            spec = importlib.util.spec_from_file_location("garrick_page_todo_skill", str(src))
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
        except Exception:
            continue
        if callable(getattr(mod, "sender_address", None)):
            return mod
    return None


def finding_keep(ws: Path, fq, kind: str, answer: str, rel: str, which: str) -> object:
    """Leave it as it is (#535), or take that back: one record for the finding's kind and file, in the page's own file, holding
    while the file is exactly as it is now. A wall finding and a hook of the user's own are not in KEEPABLE, so the table has
    already refused them. Under one lock, so a double press makes one record."""
    if kind not in fq.KEEPABLE:
        raise Refused("not an answer Garrick offers for this finding")
    key = fq.later_key(kind, rel, which)
    if not fq.keepable_path(rel):
        raise Refused("only a page of a zone or a wiki can be left as it is")
    with held("page-action-keep.lock", busy="another answer to a finding is still being saved"):
        if answer == fq.UNKEEP:
            gone = fq.kept_drop(ws, key)
            return {"say": "Undone. Garrick asks again when the page is built." if gone else "It was not left as it is."}
        fh = fq.file_hash(ws, rel)
        if not fh:
            raise Refused("that file is not there any more; the page rebuilds now")
        fq.kept_put(ws, key, fh)
    return {"say": "Left as it is. Garrick asks again if the page changes.",
            "undo": {"verb": "finding", "kind": kind, "path": rel, "answer": fq.UNKEEP + ("-" + which if which else "")}}


DECISION_DIR = ("Wikis", "Meetings") + WIKI_DECISION_DIR


def finding_decision_holds(ws: Path, rel: str, today: dt.date) -> object:
    """*It still holds* on a decision to review (#542): the user's own press says the decision stands, so the page takes the
    `revisit:` flag out of the decision page's frontmatter and notes the day in `reviewed:`. Nothing else changes: not its status,
    not a word below the frontmatter. Committed in the Meetings wiki through its wall check, under its lock. A page that is not
    a valid decision, or carries no flag, is refused and left as it is."""
    parts = rel.split("/")
    if tuple(parts[:4]) != DECISION_DIR or not rel.endswith(".md") or len(parts) < 5:
        raise Refused("only a decision page of the Meetings wiki can be marked as still holding")
    wiki = ws / "Wikis" / "Meetings"
    note = ws / rel
    if note.is_symlink() or not note.is_file():
        raise Refused("that decision is not there any more; the page rebuilds now")
    with zone_lock(wiki):
        text = note.read_bytes().decode("utf-8")
        m = re.match(r"\A---\n(.*?)\n---\n", text, re.S)
        fm = m.group(1) if m else ""
        if not m or not re.search(r"(?m)^type:\s*decision\s*$", fm) or not re.search(r"(?m)^status:\s*valid\s*$", fm):
            raise Refused("that page is not a valid decision, so it is left as it is")
        if not re.search(r"(?m)^revisit:\s*\S", fm):
            raise Refused("that decision carries no flag to review, so it is left as it is")
        new = set_front(text, {"reviewed": today.isoformat()}, drop=("revisit",))
        if repo_of_path(ws, note) is None:      # nothing could commit it, so nothing is written (fix round N4)
            raise Refused("not committed, so nothing changed: the page is in no repository")

        def change(w):
            write_question(note, new)       # watched, so a refusal puts the page back as it was

        def after(result, done):
            if done["refused"]:             # the repository that holds the page, through the wall check
                raise Refused(next(iter(done["refused"].values())))
            if done["uncommitted"]:
                raise Refused("not committed, so nothing changed: the page is in no repository")
            return result
        transaction(ws, change, commit=lambda label, rels: "Meetings: decision %s reviewed, it still holds" % note.stem, after=after)
    return {"say": "Marked as still holding. Its status and its words are as they were."}


def answer_finding(ws: Path, req: dict, today: dt.date) -> object:
    """One answer to a finding on the queue (#535). The kind and the answer are checked against finding_queue.py's
    table, so an unknown one is refused by name and nothing runs."""
    fq = finding_queue()
    kind, answer = req.get("kind"), req.get("answer")
    if not isinstance(kind, str) or kind not in fq.VERB_ANSWERS:
        raise Refused("not a kind of finding Garrick answers")
    which = ""
    if kind == fq.OTHER and isinstance(answer, str) and re.fullmatch(r"(?:later|keep|unkeep)-[0-9a-f]{6}", answer):
        answer, which = answer[:-7], answer[-6:]   # this one finding is put off or kept, not every finding of the file
    if not isinstance(answer, str) or answer not in fq.VERB_ANSWERS[kind]:
        raise Refused("not an answer Garrick offers for this finding")
    rel, _ = finding_path(ws, req)
    if answer == fq.UNDO:
        own = rel.split("/")
        if len(own) < 3 or req.get("repo") != "%s/%s" % (own[0], own[1]):      # the finding's own zone or wiki, and no other
            raise Refused("that change is not one of this page, so it is not undone from here")
        done = engine_module().undo_bounded(ws, req.get("repo"), req.get("commit"), rel)
        if not done.get("ok"):
            raise Refused(done.get("say") or "That could not be undone.")
        return {"say": "Undone: the page is as it was."}
    if answer in fq.BOUNDED.get(kind, ()):
        return finding_bounded(ws, req, kind, answer, rel)
    if answer in (fq.KEEP, fq.UNKEEP):
        return finding_keep(ws, fq, kind, answer, rel, which)
    if answer == "decision-holds":
        if kind != "decision-review":
            raise Refused("not an answer Garrick offers for this finding")
        return finding_decision_holds(ws, rel, today)
    if answer == "later":
        until = fq.later_put(ws, fq.later_key(kind, rel, which), today)
        return "Put off until %s" % dt.date.fromisoformat(until).strftime("%a %d %b")
    if answer == "preview":
        return finding_preview(ws, rel)
    if answer == "move-older":
        return finding_move(ws, rel)
    raise Refused("not an answer Garrick offers for this finding")


def wrap_thread(ws: Path, req) -> dict:
    """The wrap (#645): the words the assistant wrote, as one JSON object in `input`, handed to System/tools/wrap.py, which
    does the lock, the writes, the commit through the zone's hooks and the finish record. The page never invents the words:
    a session writes them. Its receipt is the reply: a saved wrap answers ok, and a wrap the hook refused, another session
    moved under, or that failed answers with the tool's own sentence."""
    tool = ws / "System" / "tools" / "wrap.py"
    if not tool.is_file():
        raise Refused("this workspace has no wrap tool yet; update Garrick first")
    data = req.get("input")
    if not isinstance(data, dict):
        raise Refused("a wrap needs the words of the wrap, as an object, in input")
    data = dict(data)
    for key in ("zone", "project", "thread"):
        if req.get(key) is not None:
            if data.get(key) not in (None, req[key]):
                raise Refused("the wrap's words name another %s than the request does" % key)
            data[key] = req[key]
    try:
        done = subprocess.run([sys.executable, "-B", str(tool), "--root", str(ws), "--json"], input=json.dumps(data),
                              capture_output=True, text=True, timeout=600, env=dict(os.environ, **record_env()))
        got = json.loads(done.stdout)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        raise Refused("the wrap did not answer; look at git status in the zone before trying again")
    if not isinstance(got, dict) or got.get("outcome") not in ("saved", "refused", "conflict", "failed") or not isinstance(got.get("say"), str):
        raise Refused("the wrap did not answer in words this page reads")
    if got["outcome"] != "saved":
        raise Refused(got["say"])
    made = {"say": got["say"] + (" " + " ".join(got.get("notes") or []) if got.get("notes") else "")}
    if isinstance(got.get("commit"), str) and got["commit"]:
        made["commit"] = got["commit"]
    return made


_USAGE = None


def usage_counts():
    """usage_counts.py, beside this file: the App's count of which cards are opened (#651)."""
    global _USAGE
    if _USAGE is None:
        spec = importlib.util.spec_from_file_location("garrick_usage_counts", str(HERE / "usage_counts.py"))
        _USAGE = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(_USAGE)
    return _USAGE


def count_card(ws: Path, req) -> dict:
    """`count-card` (#651): add one to a card's count for today, in System/garrick-usage.json. The card must be one of the
    page's own, by id; anything else is refused and nothing is written. With the setting `usage-counts` off nothing is
    written and the reply says so. It commits nothing and keeps no operations record, and the reply is only read: no toast,
    no rebuild."""
    mod = usage_counts()
    try:
        settings = prefs().read(ws)
    except Exception:
        settings = {}
    try:
        with held("usage-counts.lock", wait=5, strict=False):
            did = mod.record(ws, req.get("card"), settings=settings)
    except mod.Refused as e:
        raise Refused(str(e))
    except OSError:
        raise Refused("the count could not be kept")
    return {"say": "Counted." if did == "counted" else "Counting is off."}


def commit_setting(ws: Path, rel: str, before: Optional[bytes], message: str, *, wall: Optional[str]) -> None:
    """Commit one settings file of the workspace, by name. Refused by the wall check, the file gets back the bytes it held, `before` (None: it
    was not there), unless it was edited meanwhile, and the reply is `wall` alone, as commit()'s is (#172). Not committed for any other
    reason, the choice stays and nothing is left staged."""
    path = ws / rel
    mine = path.read_bytes()
    code, why = committing(ws, LITERAL + rel, message)
    if code == 0:
        return
    refused = bool(wall and code is not None and WALL_LINE.match(why))
    if refused and path.is_file() and path.read_bytes() == mine:
        path.unlink() if before is None else path.write_bytes(before)
    unstage_after_lock(ws, LITERAL + rel)
    if refused:
        raise Refused(wall)


def hide_jobs_note(ws: Path) -> dict:
    """`jobs-note-hide` (#1057): *Not now* beside the Scheduled jobs card's text on a missing backup or nightly job, kept as "jobs-note": "hidden"
    in System/garrick-settings.json, so it stays after an update. Every other key stays. That one file is then committed, so the workspace is not
    left with a change nobody commits; one that already held an uncommitted change is left for the person, and a commit that does not go
    through leaves the line hidden all the same, but for one the wall check refuses (commit_setting())."""
    lib = prefs().lib(ws)
    if lib is None or not settings_file_reads(ws):
        raise Refused("that could not be kept: System/garrick-settings.json does not read")
    try:
        rel = "System/garrick-settings.json"
        code, held = git(ws, "status", "--porcelain", "--", rel)        # before anything is written
        clean = code == 0 and not held.strip()
        path = ws / rel
        before = path.read_bytes() if path.is_file() else None
        lib.migrate_shared_settings(ws)
        saved = lib.read_settings(ws)
        saved["jobs-note"] = "hidden"
        lib._write_settings(Path(ws), saved)
    except OSError:
        raise Refused("that could not be kept")
    if clean:
        commit_setting(ws, rel, before, "Hide the Scheduled jobs note", wall=wall_refusal(ws))
    return {"say": "Hidden."}


FIRST_STEPS_FILE = ("System", "generated", "first-steps.json")      # view.py's STEPS_FILE
FIRST_STEPS = ("resumed", "closed", "back")      # back: Settings' "Show it again" takes `closed` away


def first_steps(ws: Path, req) -> dict:
    """`first-steps` (#959): keep that *Resume* was pressed once, or that the card was closed or brought back. It commits nothing and keeps
    no operations record, and the reply is only read: no toast. A file that cannot be read is replaced, keeping
    nothing it might have said."""
    done = req.get("done")
    if done not in FIRST_STEPS:
        raise Refused("that is not a first step this can keep")
    path = ws.joinpath(*FIRST_STEPS_FILE)
    try:
        for folder in (ws / "System", path.parent):
            if folder.is_symlink():
                raise Refused("that could not be kept")
        path.parent.mkdir(exist_ok=True)
        try:
            kept = json.loads(path.read_text(encoding="utf-8"))
            kept = {k: True for k in ("resumed", "closed") if kept.get(k) is True}
        except (OSError, ValueError, AttributeError):
            kept = {}
        if done == "back":
            kept.pop("closed", None)
        else:
            kept[done] = True
        tmp = path.with_name(path.name + ".%d.tmp" % os.getpid())
        try:
            tmp.write_text(json.dumps(kept, sort_keys=True) + "\n", encoding="utf-8")
            os.replace(str(tmp), str(path))
        except OSError:
            with contextlib.suppress(OSError):
                tmp.unlink()
            raise
    except OSError:
        raise Refused("that could not be kept")
    return {"say": "Kept."}


def act(ws: Path, req, today=None, now=None):
    """Carry out one request, or raise Refused. What to say, or a reply whose
    "say" comes with what the caller reads back."""
    if not isinstance(req, dict) or req.get("verb") not in VERBS + CMUX_VERBS:
        raise Refused("unknown action")
    refuse_undeclared(ws, req)      # before anything reads the request's own fields
    if req["verb"] in CMUX_VERBS:
        cmux_desk()                 # the cmux extra and cmux itself, before anything else
        return cmux_act(ws, req)
    if req["verb"] == "run":
        return run_job(req)
    if req["verb"] == "settings":
        return save_settings(ws, req)
    if req["verb"] == "memory-preview":
        return memory_preview(ws, req)
    if req["verb"] == "walls-unallow":
        return walls_unallow(ws, req)
    if req["verb"] == "walls-look":
        return walls_look(ws, req)
    if req["verb"] == "walls-allow":
        return walls_allow(ws, req)
    if req["verb"] == "release-check":
        return release_check(ws)
    if req["verb"] == "release-update":
        return release_update(ws, req.get("held"))
    if req["verb"] == "band-update":
        return band_update(ws, req.get("auto") is True)
    if req["verb"] == "hooks-refresh":
        return hooks_refresh(ws)
    if req["verb"] == "note-read":
        return note_read(ws, req)
    if req["verb"] == "session-url":
        return session_url(ws, req)
    if req["verb"] == "note-open":
        return note_open(ws, req)
    if req["verb"] in ("park", "wake"):
        return park(ws, req, today or dt.date.today())
    if req["verb"] == "todo-add":
        return todo_add(ws, req)
    if req["verb"] in ("todo-edit", "todo-retire"):
        return todo_change(ws, req, today or dt.date.today())
    if req["verb"] in ("todo-next", "todo-not-next"):
        return todo_next(ws, req)
    if req["verb"] == "note-add":
        return note_add(ws, req)
    if req["verb"] == "note-copy":
        return note_copy(ws, req)
    if req["verb"] == "note-edit":
        return note_edit(ws, req)
    if req["verb"] == "copy-look":
        return copy_look(ws, req)
    if req["verb"] in ("copy-replace", "copy-discard"):
        return copy_settle(ws, req, today or dt.date.today())
    if req["verb"] == "copy-undo":
        return copy_undo(ws, req)
    if req["verb"] == "answer":
        return answer_question(ws, req, today or dt.date.today())
    if req["verb"] == "later":
        return put_off(ws, req, today or dt.date.today())
    if req["verb"].startswith("question-"):
        return wiki_question_act(ws, req, today or dt.date.today())
    if req["verb"] == "continue":
        return continue_work(ws, req, now)
    if req["verb"] == "ask-desktop":
        return ask_desktop(ws, req)
    if req["verb"] == "example":
        return example(ws, req)
    if req["verb"] == "fix":
        return fix_finding(ws, req)
    if req["verb"] == "look-now":
        return look_now(ws)
    if req["verb"] == "count-card":
        return count_card(ws, req)
    if req["verb"] == "first-steps":
        return first_steps(ws, req)
    if req["verb"] == "jobs-note-hide":
        return hide_jobs_note(ws)
    if req["verb"] == "inbox-run":
        return inbox_run_start(ws)
    if req["verb"] == "intake-answer":
        return intake_answer(ws, req, today or dt.date.today())
    if req["verb"] == "finding":
        return answer_finding(ws, req, today or dt.date.today())
    if req["verb"] == "commit-files":
        return commit_files(ws, req, now)
    if req["verb"] == "chase":
        return chase(ws, req)
    if req["verb"] == "outbox-drop":
        return outbox_lib().drop(ws, req.get("zone"), req.get("id"))
    if req["verb"] == "machine-role":
        return set_machine_role(ws, req)
    if req["verb"] == "read-guard":
        return set_read_guard(ws, req)
    if req["verb"] == "connected-service":
        return set_connected_service(ws, req)
    if req["verb"] == "channel-answers":
        return set_channel_answers(ws, req)
    if req["verb"] == "remote":
        return remote_access(ws, req)
    if req["verb"] == "wrap":
        return wrap_thread(ws, req)
    if req["verb"] == "suggestion":
        return answer_suggestion(ws, req)
    if req["verb"] == "start":
        return start_work(ws, req, today or dt.date.today())
    if req["verb"] == "stop-using":
        return stop_using(ws, req, today or dt.date.today())
    if req["verb"] == "bring-back":
        return bring_back(ws, req)
    if req["verb"] == "files":
        return storage(ws, req, today or dt.date.today(), now)
    if req["verb"] == "files-stop":
        return files_stop(ws, req)
    if req["verb"] == "files-progress":
        return files_progress(ws, req)
    if req["verb"] == "work-file":
        return work_file(ws, req, today or dt.date.today())
    if req["verb"] in ("new-project", "new-project-party", "new-thread", "check-name", "rename", "move", "delete", "undo", "layout"):
        return manage(ws, req)
    return todo(ws, req)


CALLERS = ("page", "ask", "session", "outbox", "remote")
# Verbs only the app's bridge may send (`via: page`): a wall question's look, and the allowance that follows it (#548, #550).
PAGE_ONLY = ("walls-look", "walls-allow",
             "commit-files",
             "chase",
             "layout",
             "outbox-drop",
             "inbox-run", "intake-answer",
             "machine-role", "read-guard",
         "connected-service", "channel-answers",
             "count-card",
             "first-steps",
             "jobs-note-hide",
             "session-url",
             "band-update", "hooks-refresh",
             "remote", "look-now",
             "copy-look", "copy-replace", "copy-discard", "copy-undo")
# And the two that only a remote connection asks for, through the remote extra, which holds the record of who made what (#994).
REMOTE_ONLY = ("note-copy", "note-edit")


# What a remote assistant is refused (#701), on top of everything `via != "page"` is refused already (PAGE_ONLY, a party,
# a page-only answer). Its rights are never above a session's, so it loses more than a session does: the verbs the engine
# keeps away from a Telegram session (named in engine.py, above INTAKE: a rename, a move, a delete, an undo, the
# settings, a job, and what reaches the network), and every verb whose scope is the machine (a tab, an app, a job).
# The scope is read from operations.DECLARED, so a verb added there is judged when it is declared.
KEPT_FROM_TELEGRAM = ("rename", "move", "delete", "undo", "settings", "run", "release-check", "release-update")
# Of those, what a remote assistant may do since 0.85.0 (#724): the extra serves them behind a preview the owner
# confirms and a reach of its own. A rename, a move and an undo of one; never a delete, a setting or a job.
REMOTE_MAY = ("rename", "move", "undo")
REMOTE_REFUSED = "this is done at the Mac, not from a remote assistant"


def remote_refusal(req, ops=None):
    """The sentence that refuses `req` to a remote caller, or None. Fails closed: a request that is no dict, or whose verb
    is not declared, is refused too."""
    verb = req.get("verb") if isinstance(req, dict) else None
    declared = getattr(ops, "DECLARED", None) if ops is not None else None
    if not isinstance(verb, str):
        return REMOTE_REFUSED
    if verb in PAGE_ONLY or verb == "new-project-party" or (verb in KEPT_FROM_TELEGRAM and verb not in REMOTE_MAY) \
            or verb in CMUX_VERBS:
        return REMOTE_REFUSED
    if page_only_answer(req):
        return REMOTE_REFUSED
    if declared is not None and (verb not in declared or declared[verb].scope == "machine"):
        return REMOTE_REFUSED
    return None


# ---- The page's own route (#618 leftover) -------------------------------------------------
# `--via page` is a word on a command line: a session's shell can type it. So a request that says it comes from the page
# is believed only when the process that started this one is Garrick.app itself, which the app's bridge is (act() runs
# page_action.py as its child). The check reads what the kernel says about the parent, never an argument, a variable
# or a file the session can write alone. It is a function, so a test replaces it in this process, and nothing outside
# the process can switch it off.
APP_BUNDLE_ID = "local.garrick.status"      # make-app.sh's APP_ID for an installed app (a scratch build has another)
APP_EXECUTABLE = "Garrick"
PAGE_REFUSED = "this is the page's own button; it is not for the ask box or a session"


def _parent_executable():
    """The real path of the program that started this process, as the kernel names it (proc_pidpath), or None where it
    cannot be read. macOS only: elsewhere there is no app, so no page."""
    if sys.platform != "darwin":
        return None
    try:
        import ctypes
        lib = ctypes.CDLL("/usr/lib/libproc.dylib", use_errno=True)
        buf = ctypes.create_string_buffer(4096)
        n = lib.proc_pidpath(os.getppid(), buf, ctypes.sizeof(buf))
        return Path(os.fsdecode(buf.value)) if n > 0 else None
    except Exception:
        return None


def page_route(ws: Path) -> bool:
    """Whether this request really came through Garrick.app's bridge: the parent process is the app's own executable,
    in an app bundle in an Applications folder (the user's or the Mac's) whose Info.plist carries Garrick's bundle
    identifier and names this workspace. A lookup that fails says no. A person who builds and signs a look-alike app
    in their own Applications folder can still pass it; nothing outside the process can, which is the line this draws."""
    try:
        exe = _parent_executable()
        if exe is None or not exe.is_absolute() or exe.resolve() != exe:
            return False
        bundle = exe.parent.parent.parent
        if exe.name != APP_EXECUTABLE or exe.parent.name != "MacOS" or exe.parent.parent.name != "Contents" \
                or bundle.suffix != ".app":
            return False
        homes = {(Path.home() / "Applications").resolve(), Path("/Applications")}
        if bundle.parent.resolve() not in homes:
            return False
        import plistlib
        with (bundle / "Contents" / "Info.plist").open("rb") as f:
            info = plistlib.load(f)
        if info.get("CFBundleIdentifier") != APP_BUNDLE_ID:
            return False
        named = info.get("GarrickWorkspace")
        return isinstance(named, str) and Path(named).resolve() == Path(ws).resolve()
    except Exception:
        return False


def caller(declared, ws: Path) -> str:
    """Who the command line's `--via` says is asking, as far as it can be believed. A shell is a session. `page` holds
    only when page_route() agrees; `ask` and `outbox` are in-process callers, never a command line, so a declared one is
    a session too. `remote` is believed. It has fewer rights than a session (remote_refusal), but for the two verbs of REMOTE_ONLY: a
    program that runs as the owner and says `remote` can send those. It gains nothing by it, since it can write the same files itself.
    Whether a connection made the note it edits is asked before this, by the remote extra, from its own record (tools/revise.py).
    Anything else is a session."""
    if declared == "remote":
        return "remote"
    return "page" if declared == "page" and page_route(ws) else "session"


# The answers of the verb `finding` that only the page's own button sends, by their name before any `-<which>`.
PAGE_ONLY_ANSWERS = ("keep", "unkeep", "decision-holds")


def page_only_answer(req) -> bool:
    return (isinstance(req, dict) and req.get("verb") == "finding" and isinstance(req.get("answer"), str)
            and re.sub(r"-[0-9a-f]{6}$", "", req["answer"]) in PAGE_ONLY_ANSWERS)


def only_looks(req) -> bool:
    """A request that only shows what a change would do and writes nothing: the layout dialog's plan (#604). It is
    not an action to keep a record of, nor one a page is rebuilt for, and a repeat of it is never answered with the
    last answer, which would lack the plan."""
    return isinstance(req, dict) and req.get("verb") == "layout" and req.get("check") is True


# ---- A failure in plain words (#511) ----------------------------------------------------
# One table: each way a request can end other than saved, with the sentence, the button that is its one next step, what
# that button does, and the hint the Mac app's notification line adds, which has no button. The status page reads it when
# it is built (status.py), and a failed reply carries the row it matches as "plain", so the notification line and the card
# say the same. The tool's own text is never in the table: it stays in the reply's "say", and the page keeps it under
# Details. "wall" has no sentence of its own: the rules' sentence stands alone, as the reply has it. A new row goes at the
# end, before "other", which the table ends on.
FAILURES = (
    ("wall", "", "", "", ""),
    ("refused", "This was not saved: the check refused it.", "Show why", "why", "Open the page and choose Show why."),
    ("crashed", "This was not saved: the action stopped before it finished.", "Try again", "retry", "Open the page and choose Try again."),
    ("unknown", "We cannot tell whether this went through.", "Refresh", "refresh", "Open the page and choose Refresh."),
    ("lost", "This page did not hear back, so we cannot tell whether this went through.", "Refresh", "refresh",
     "Open the page and choose Refresh."),
    ("unrecorded", "Garrick could not confirm this from its record.", "Refresh", "refresh",
     "Open the page and choose Refresh."),
    ("noreply", "This was not saved: the action stopped before it finished.", "Try again", "retry", "Open the page and choose Try again."),
    ("handoff", "Claude did not open.", "Try again", "retry", "Choose Try again on the page."),
    # Hand-offs that end otherwise (#511). A request the app may already have sent on says so and offers no second try.
    ("handoff-late", "Claude may have opened, so Garrick did not try again.", "Refresh", "refresh", "Open the page and choose Refresh."),
    ("handoff-off", "The Claude desktop app does not open work on this Mac.", "Show why", "why", "Open the page and choose Show why."),
    ("handoff-cli", "Claude Code is not installed on this Mac.", "Show why", "why", "Open the page and choose Show why."),
    ("handoff-look", "Claude's first look did not come back, so nothing was written.", "Try again", "retry",
     "Choose Try again on the page."),
    # Ask's box (#511): what it says when the question did not get an answer. "ask-silent" and "ask-stopped" offer no second try,
    # since the request may already have been acted on.
    ("ask-start", "Ask did not start.", "Try again", "retry", "Ask again in the Ask window."),
    ("ask-silent", "Ask has not answered yet, and it may still finish.", "Show why", "why",
     "Open the Ask window and choose Details before you ask again."),
    ("ask-stopped", "Ask stopped before it answered.", "Show why", "why", "Open the Ask window and choose Details."),
    ("ask-failed", "Ask could not answer this.", "Try again", "retry", "Ask again in the Ask window."),
    # Settings: this computer's role and the read guard (#621, #511). Each is a refusal that says what was not changed.
    ("role-server", "The role was not changed: a laptop copy needs the name of the home server.", "Show why", "why",
     "Open Settings and choose Show why."),
    ("role-name", "The role was not changed: a computer's name is letters, numbers, dots, dashes and underscores.", "Show why", "why",
     "Open Settings and choose Show why."),
    ("role-tool", "The role was not changed: this Garrick has no tool to set it. Update Garrick, then try again.", "Show why", "why",
     "Open Settings and choose Show why."),
    ("role-remote", ROAMING_WHILE_SERVING, "Show why", "why", ""),
    ("role-write", "The role was not changed: this computer's settings folder could not be written.", "Try again", "retry",
     "Open Settings and choose Try again."),
    ("guard-value", "Keep zones apart when reading was not changed: one of its choices is not one it takes.", "Show why", "why",
     "Open Settings and choose Show why."),
    ("guard-assistant", "Keep zones apart when reading was not changed: no assistant is set up on this computer.", "Show why", "why",
     "Open Settings and choose Show why."),
    ("guard-file", "Keep zones apart when reading was not changed: Garrick could not find its hook file on this computer.", "Show why", "why",
     "Register the zone guard from the Garrick download you keep, as the hooks page says, then turn it on again."),
    ("guard-version", "Keep zones apart when reading was not changed: the hook files in the Garrick download you keep are from another version. Replace that download with this version, then choose again.", "Show why", "why",
     "Open Settings and choose Show why."),
    ("guard-read", "Keep zones apart when reading was not changed: your assistant's settings could not be read, so they were left as they are.",
     "Show why", "why", "Open Settings and choose Show why."),
    ("guard-write", "Keep zones apart when reading was not changed: your assistant's settings could not be written.", "Try again", "retry",
     "Open Settings and choose Try again."),
    ("guard-check", "Keep zones apart when reading was not changed: it did not show as registered afterwards.", "Try again", "retry",
     "Open Settings and choose Try again."),
    ("guard-service", "That service was not changed.", "Show why", "why", "Open Settings and choose Show why."),
    ("guard-save", "Your choice was not saved: the workspace's settings could not be written.", "Try again", "retry",
     "Open Settings and choose Try again."),
    # Panels that showed a failed reply's own text (#511): Settings' Check for updates and the update it
    # starts, and the panels after them. A row whose request writes offers Show why, never a second try.
    ("release-check", "Garrick could not ask GitHub for the newest release. Nothing was changed.", "Try again", "retry",
     "Open Settings and choose Try again."),
    ("release-update", "The update did not finish.", "Show why", "why", "Open Settings and choose Show why."),
    ("band-update", "The Garrick band was not updated.", "Show why", "why", "Press ? for the reason, then try again or ask your assistant."),
    ("band-download", "The Garrick band was not updated: Garrick could not download the release.", "Show why", "why",
     "Check the internet connection, then press Update the band again."),
    ("hooks-refresh", "The guard hooks were not updated.", "Show why", "why", "Try again, or ask your assistant to refresh the hooks."),
    ("count", "Garrick could not count what these changes would do. They are not saved yet.", "Try again", "retry",
     "Open Settings and choose Try again."),
    ("note-read", "This note could not be shown.", "Try again", "retry", "Open the preview and choose Try again."),
    ("note-open", "The note did not open in its app.", "Try again", "retry", "Open the preview and choose Try again."),
    ("finding", "This answer was not taken.", "Show why", "why", "Open the question and choose Show why."),
    ("walls-look", "Garrick could not look at this file.", "Try again", "retry", "Open the question and choose Try again."),
    ("walls-allow", "The words were not marked as yours.", "Show why", "why", "Open the question and choose Show why."),
    ("commit-files", "These files were not committed.", "Show why", "why", "Open the page and choose Show why."),
    ("commit-undo", "The commit was not undone.", "Show why", "why", "Open the page and choose Show why."),
    ("chase", "The follow-up was not prepared, and nothing was sent.", "Show why", "why", "Open the page and choose Show why."),
    ("undo", "The change was not undone.", "Show why", "why", "Open the question and choose Show why."),
    # The layout dialog (#511): its look only reads, so it may be asked again; its change writes, so it may not.
    ("layout-look", "Garrick could not show what would move.", "Try again", "retry", "Open the dialog and choose Try again."),
    ("layout", "Nothing was moved.", "Show why", "why", "Open the dialog and choose Show why."),
    # A wrap, or another action, has the zone (#1089). The reply's own words name the zone; these stand in for a reply that has none.
    ("busy", "Another action is still running in that zone, so nothing was changed.", "Try again", "retry", "Try again in a moment."),
    ("lock", LOCK_REFUSAL, "Try again", "retry", "Open the page and choose Try again."),
    # cmux did not let Garrick in (#901). The app keeps the sentence until it is closed, and its button opens the setup steps in the Guide.
    ("cmux-closed", "cmux does not let Garrick open tabs yet.", "Show me how", "setup", ""),
    ("cmux-password", "cmux did not accept the password Garrick has for it.", "Show me how", "setup", ""),
    ("cmux-password-file", "Other people on this Mac can read the file with cmux's password, so Garrick did not use it.", "Show me how", "setup", ""),
    ("remote", "Remote access was not changed.", "Show why", "why", "Open Settings and choose Show why."),
    ("other", "This did not finish.", "Try again", "retry", "Open the page for the details."),
)
FAILURE_CODES = tuple(row[0] for row in FAILURES)


def failure_code(out: dict, req) -> str:
    """The row of FAILURES a failed reply is. The rules' sentence for a wall first, then a hand-off that did not open,
    then the record's own outcome; anything else is "other"."""
    say = str(out.get("say") or "")
    if say.startswith("A wall holds "):
        return "wall"
    if LOCK_REFUSAL in " ".join(say.split()):
        return "lock"
    if out.get("failure") in FAILURE_CODES:
        return out["failure"]           # a refusal that names its own row, as the two Settings actions do
    if isinstance(req, dict) and req.get("verb") == "continue":
        return "handoff"
    outcome = out.get("outcome")
    return outcome if outcome in ("refused", "crashed", "unknown", "lost") else "other"


BUSY_SAYS = re.compile(r"(?i)a wrap is running in [^/;]+, (?:and nothing was changed|but [^/;]+)|another action in [^/;]+ is still running(?:, but [^/;]+)?")


def plain_failure(code: str, say: str = "") -> dict:
    """The row for `code` as the reply carries it: {"code", "say", "next", "band"}. The wall's row is the reply's own
    sentence, and so is that of a busy zone, which it names; a code the table has not got is "other"."""
    row = next((r for r in FAILURES if r[0] == code), FAILURES[-1])
    if row[0] == "wall":
        return {"code": "wall", "say": say, "next": "", "band": say}
    if row[0] == "busy":
        own = BUSY_SAYS.search(say)
        if own:
            own = own.group(0)[0].upper() + own.group(0)[1:] + (", so nothing was changed." if own.group(0).endswith("running") else ".")
            return {"code": "busy", "say": own, "next": row[2], "band": own + " " + row[4]}
    return {"code": row[0], "say": row[1], "next": row[2], "band": (row[1] + " " + row[4]).strip()}


def with_plain(out: dict, req, ops) -> dict:
    """The reply `main()` prints, with the plain words beside the tool's: a failure the record ended gets its row, and a
    reply that says it worked for an action the record keeps, but holds no outcome, says it could not confirm that. "Saved" is the
    record's word (operations.jsonl): the reply of a request the record kept says "outcome": "saved" and nothing else
    does. Left alone where there is no record to hold (no operations.py), so such a reply is what it was."""
    if not isinstance(out, dict):
        return out
    verb = req.get("verb") if isinstance(req, dict) else None
    if not out.get("ok"):
        if "again" in out or out.get("state") in ("asked", "running", "queued"):
            return out              # not a failure: the question about a repeat
        if "outcome" not in out:
            # No record of it (a verb outside operations.OPS): the app says its fallback, except for the two codes the
            # reply itself settles: the rules' wall sentence, which stands alone, and a hand-off that did not open.
            code = failure_code(out, req)
            if code in ("wall", "handoff") or out.get("failure") == code:
                return dict(out, plain=plain_failure(code, str(out.get("say") or "")))
            return out
        return dict(out, plain=plain_failure(failure_code(out, req), str(out.get("say") or "")))
    if ops is not None and verb in ops.OPS and "outcome" not in out and "state" not in out and not only_looks(req):
        return dict(out, plain=plain_failure("unrecorded"))
    return out


_NO_CALLER = object()
VIA = None              # who the request now being done came from, for the few handlers that differ by caller (#724)


def perform(ws: Path, req, ops=None, via=_NO_CALLER):
    """One request, as a click sends it and as the ask box does: through the
    durable record where operations.py keeps one for its verb, so that a
    request repeating one the record holds is joined, answered or asked
    about (operations.start()) rather than done again. Never raises.
    `via` names the caller, one of CALLERS: it goes into the record. It has no default, so that a new caller cannot
    take the page's rights by leaving it out: a call without it raises TypeError. A word that is not in CALLERS has no
    page right, as before (#701).

    No reply carries `"built"` (0.98.0): nothing asks for a page build, so
    every caller reads again as it does for a reply without the key.

    Returns (the reply, what the audit log says in place of its sentence or
    None, and the refusal or the fault in its own words, "" when there was
    none, for a caller that words a failure itself, as the ask box does)."""
    global CURRENT, VIA, CALLER
    if via is _NO_CALLER:
        raise TypeError("perform() needs via=: name the caller, one of %s" % ", ".join(CALLERS))
    out, logged, run, outcome, why = None, None, None, None, ""
    receipt = None
    VIA = via
    CALLER = via
    try:
        try:
            queued = check_request(ws, req, ops, via)
            if queued is not None:
                return queued, None, ""         # a roaming machine's Todo action waits in the outbox for the server (#612)
            run, joined = identify(ws, req, via, ops)
            if joined is not None:
                out = joined                    # under way, just saved, or asked whether it is meant again
                logged = "%s (%s)" % (joined["say"], joined["state"])
            else:
                CURRENT = run
                KEPT.clear()
                done, receipt = record_and_act(ws, req, via, ops, run)
                if receipt is not None:         # settled before: its first receipt, and nothing run (#716)
                    out = receipt_reply(receipt)
                    logged = out["say"]
                    outcome, why = ("saved", "") if out["ok"] else ("unknown" if receipt.get("result") == "unsure" else "refused", out["say"])
                    done = None
                else:
                    outcome = "saved"
                if receipt is not None:
                    pass
                elif isinstance(done, dict):
                    logged = done.pop("logged", None)
                    out = dict({"ok": True}, **done)
                else:
                    out = {"ok": True, "say": done}
                    out.update(KEPT)            # a changed line's new key, which the handler named on the side
        except Refused as e:
            out = dict({"ok": False, "say": str(e)}, **getattr(e, "reply", {}))     # a note not there says so (#206)
            outcome, why = "refused", str(e)
        except Exception as e:          # a fault still answers in JSON, and is logged
            out = {"ok": False, "say": "that did not work: %s: %s" % (type(e).__name__, e)}
            outcome, why = "crashed", "%s: %s" % (type(e).__name__, e)
        if run is not None and outcome is not None:
            out = deliver(run, req, out, outcome, why)
    finally:
        CURRENT = None
        VIA = None
        CALLER = None
        if run is not None:
            run.close(req)              # a terminal record, whatever stopped us, then the lock
    return out, logged, why


# The three parts of a request that perform() keeps apart (A1): checking it, naming it as an operation, and the reply.

def check_request(ws: Path, req, ops, via: str):
    """The request checking that comes before any record: the outbox's gate, then the callers' rights (#522, #612,
    #701, #723). Raises Refused; returns the reply a roaming machine's queued action gets, else None."""
    queued = outbox_gate(ws, req, via)
    if queued is not None:
        return queued
    if via == "remote" and remote_refusal(req, ops):
        raise Refused(REMOTE_REFUSED)
    if via == "remote" and isinstance(req, dict) and req.get("verb") == "wrap" and isinstance(req.get("input"), dict) \
            and ("memory" in req["input"] or "lock" in req["input"]):
        # A remote caller holds no lock, and a memory pointer is a file outside the workspace, on the Mac (#723).
        raise Refused("a wrap from a remote assistant takes neither memory nor lock: leave them out")
    if isinstance(req, dict) and req.get("verb") == "new-project-party" and via != "page":
        # A party decides which side of a wall material lands on: only the dialog, on the user's own
        # choice, adds one. The ask box and a session never do (#522).
        raise Refused("a party is added only from the New project dialog on the page")
    if isinstance(req, dict) and req.get("verb") in REMOTE_ONLY and via != "remote":
        raise Refused("this is for a remote assistant; at the Mac, edit the note itself")
    if isinstance(req, dict) and req.get("verb") in PAGE_ONLY and via != "page":
        # The page's own button, pressed by the user after the page showed both texts. The ask box and a session
        # never reach it, and the command line has no verb for it.
        raise Refused(PAGE_REFUSED)
    if via != "page" and page_only_answer(req):
        # Leaving a finding as it is, taking that back, and marking a decision as still holding are the user's own press:
        # the ask box and a session never send them.
        raise Refused(PAGE_REFUSED)
    return None


KEYED = ("todo-date", "todo-edit", "todo-next", "todo-not-next")      # the verbs whose reply carries a changed line's new key
JOIN_WAIT = 5.0                         # seconds a request joined to a keyed one waits for it to settle, to carry its key
KEPT = {}                               # what the handler of the request in hand names for its reply: {"new_key": ...}


def keep_reply(**fields) -> None:
    """A handler names a field of its reply on the side, since perform() replaces what a handler returns with the
    record's reply: it is kept in the record, and reaches a fresh, a joined and a replayed reply alike."""
    KEPT.update(fields)


def identify(ws: Path, req, via: str, ops):
    """The request as an operation: (the run it starts, None), or (None, the reply of one it joins, replays or is
    asked about) (operations.start()). (None, None) when nothing can be recorded here, and the request runs as it did.
    A request joined to a keyed one that is under way waits a few seconds for it, so that its reply has the new key."""
    if ops is None or not isinstance(req, dict) or req.get("verb") not in ops.OPS or only_looks(req):
        return None, None
    try:
        run, joined = start_record(ops, req, via, ws)
    except ops.BadOp as e:
        raise Refused(str(e))
    except Exception:                   # the record is best effort, as the audit log is
        return None, None
    if joined is not None and joined.get("state") == "running" and req.get("verb") in KEYED:
        joined = settled_join(ops, joined)
    return run, joined


def settled_join(ops, joined: dict) -> dict:
    """The reply of a request joined to one under way, once that one has saved: the first's own reply, with the key.
    The join's reply as it was if the first has not saved within JOIN_WAIT, or ended in anything but a save."""
    try:
        journal = ops.Journal(jobs_dir())
        deadline = time.time() + JOIN_WAIT
        while True:
            rec = journal.latest().get(joined["op"])
            if rec is not None and rec.get("state") in ("completed", "failed"):
                if rec.get("outcome") == "saved":
                    return dict({"ok": True, "say": rec.get("say") or joined["say"], "op": rec["op"], "state": "completed",
                                 "outcome": "saved"}, **ops.kept_key(rec))
                return joined
            if time.time() >= deadline:
                return joined
            time.sleep(0.1)
    except Exception:
        return joined


def deliver(run, req, out: dict, outcome: str, why: str) -> dict:
    """The reply that goes back for a request with a record: the record's own, with the sentence of a receipt, the
    refusal's named row, and a changed line's new key, from the handler or from the receipt."""
    named = out.get("failure") if isinstance(out, dict) else None
    sentence = out["say"] if receipt_said(out) else None
    key = line_key_of(out)
    try:
        reply = run.finish(outcome, req, why=why, said=out["say"] if outcome == "saved" else "", new_key=key)
    except TypeError:                   # an operations.py from before the key was kept
        reply = run.finish(outcome, req, why=why, said=out["say"] if outcome == "saved" else "")
    if sentence:
        reply["say"] = sentence         # the record's own sentence names the commit
    if named:
        reply["failure"] = named        # the row of FAILURES the refusal named, which the record's reply drops
    if key and outcome == "saved":
        reply["new_key"] = key          # in the reply whether the record could keep it or not
    return reply


def line_key_of(out) -> str:
    """The new key a reply holds, when it is one a Todo line has: 16 hex characters, and nothing else."""
    key = out.get("new_key") if isinstance(out, dict) else None
    return key if isinstance(key, str) and re.fullmatch(r"[0-9a-f]{16}", key) else ""


def receipt_reply(receipt: dict) -> dict:
    """The reply to a request whose operation the commit record settled before: the first receipt, and nothing run."""
    ok = receipt.get("result") == "done"
    reply = {"ok": ok, "say": receipt.get("say") or "", "op": receipt["op"], "receipt": True,
             "state": "completed" if ok else "failed"}
    if ok:
        reply["outcome"] = "saved"
        reply["commit"] = receipt.get("commit") or ""
        key = line_key_of(receipt)      # the key the record kept; a receipt from before it was kept has none
        if key:
            reply["new_key"] = key
    return reply


def receipt_said(out) -> bool:
    return isinstance(out, dict) and out.get("receipt") is True


def commit_repo(ws: Path, req, ops) -> Optional[tuple]:
    """(the repository, the verb) of a request that commits and has a commit record to keep, else None: the zone's
    repository for a verb of the zone, the workspace's for one of the workspace (#716). An operations.py with no
    record, or a request that names no zone that is there, has none, and runs as it did."""
    if not isinstance(req, dict) or not callable(getattr(ops, "prepare", None)):
        return None
    verb = req.get("verb")
    spec = getattr(ops, "DECLARED", {}).get(verb)
    if spec is None or not spec.commits or only_looks(req):
        return None
    try:
        if spec.scope == "zone":
            return zone_dir(ws, req.get("zone")), verb
        if verb == "finding":
            repo = finding_repo(ws, req)
            return (repo, verb) if repo is not None else None
        if spec.scope == "workspace":
            return Path(ws).resolve(), verb
    except Refused:
        return None
    return None


def finding_repo(ws: Path, req) -> Optional[Path]:
    """The repository an answer to a finding commits in: the zone or the wiki its path is in, and no other. None when
    the request does not name one, so that no record is kept rather than a false one (#716)."""
    rel = req.get("path")
    if not isinstance(rel, str) or "\\" in rel or "\0" in rel:
        return None
    parts = rel.split("/")
    if len(parts) < 3 or parts[0] not in ("Zones", "Wikis") or parts[1] in ("", ".", "..") or ".." in parts:
        return None
    repo = (Path(ws) / parts[0] / parts[1]).resolve()
    if repo.parent != (Path(ws) / parts[0]).resolve() or not repo.is_dir():
        return None
    return repo


def record_and_act(ws: Path, req, via: str, ops, run=None):
    """act(), with its commit recorded: prepared before it, settled from git after it (#716). Returns (act's
    result, None), or (None, the receipt) when the operation was settled before and nothing may run. The
    record is best effort, as the audit log is, except for what it refuses: another request under the same id,
    and a record that does not match its seal."""
    global RECORD
    plan = commit_repo(ws, req, ops)
    if plan is None:
        return act(ws, req), None
    repo, verb = plan
    op = run.op if run is not None else req.get("op")
    try:
        receipt = ops.prepare(repo, verb, req, op=op or "", via=via if via in CALLERS else "", workspace=str(ws))
    except ops.BadOp as e:
        raise Refused(str(e))
    except Exception:
        return act(ws, req), None
    if not receipt.get("recorded"):
        return act(ws, req), None
    if not receipt.get("run"):
        return None, receipt

    ran = []

    def work(trailers):
        global RECORD
        ran.append(1)
        RECORD = {"repo": repo.resolve(), "trailers": trailers}
        return act(ws, req)
    try:
        done, got = execute_with_reply(ops, repo, receipt["op"], work)
    finally:
        RECORD = None
    if not ran:                         # lost the race, or git already holds the commit: nothing ran, and nothing is said saved
        return None, got
    return done, None


def execute_with_reply(ops, repo, op: str, work):
    """ops.execute(), handing it what the handler names for the reply, where this operations.py takes it."""
    try:
        takes = "reply" in inspect.signature(ops.execute).parameters
    except (TypeError, ValueError):
        takes = False
    return ops.execute(repo, op, work, reply=lambda: dict(KEPT)) if takes else ops.execute(repo, op, work)


def sweep_receipts(ws: Path, ops) -> list:
    """Settle, from git, each operation a worker left running in the workspace's repositories, and say each once. The
    status page's own record of one it knew is corrected to match, so that a reload shows what became of it."""
    if not callable(getattr(ops, "sweep", None)):
        return []
    repos = [Path(ws)] + sorted(p for p in (Path(ws) / "Zones").glob("*") if p.is_dir() and not p.name.startswith("."))
    out = []
    for repo in repos:
        try:
            if not (repo / ".git").exists():
                continue
            out.extend(ops.sweep(repo))
        except Exception:
            continue
    try:
        journal = ops.Journal(jobs_dir())
        latest = journal.latest()
        for r in out:
            before = latest.get(r["op"])
            if before is None or before.get("outcome") == "saved" or r["result"] == "unsure":
                continue                        # one that says it saved stands; unsure is what the journal says for a dead worker
            outcome = {"done": "saved", "not-done": "crashed"}.get(r["result"], "unknown")
            with journal.lock():
                journal.append(dict(before, state=ops.state_for(outcome), phase="", done=time.time(), outcome=outcome, say=r["say"]))
    except Exception:
        pass
    return [{k: r.get(k) for k in ("op", "verb", "zone", "result", "commit", "say")} for r in out]


_OUTBOX = None


def outbox_lib():
    """outbox.py beside this file, loaded once; None when it is not there or does not load."""
    global _OUTBOX
    if _OUTBOX is None:
        try:
            spec = importlib.util.spec_from_file_location("garrick_outbox", str(HERE / "outbox.py"))
            mod = importlib.util.module_from_spec(spec)
            sys.modules.setdefault("garrick_outbox", mod)
            spec.loader.exec_module(mod)
            _OUTBOX = mod
        except Exception:
            _OUTBOX = False
    return _OUTBOX or None


def outbox_gate(ws: Path, req, via: str):
    """outbox.gate(): `via: outbox` is limited to its four verbs, and on a roaming machine a page action is queued or
    refused in place of being done (#612). None to carry on, which is every other machine."""
    box = outbox_lib()
    if box is None:
        if via == "outbox":
            raise Refused("the outbox is not installed here")
        return None
    return box.gate(ws, req, via)


def start_record(ops, req: dict, via: str, ws=None):
    """operations.start(), naming the caller where this operations.py takes
    one, and the workspace root where it takes that (#641); an older copy is
    called as it always was."""
    try:
        params = inspect.signature(ops.start).parameters
    except (TypeError, ValueError):
        params = {}
    more = {"workspace": str(ws)} if ws is not None and "workspace" in params else {}
    return ops.start(jobs_dir(), req, via=via, **more) if "via" in params else ops.start(jobs_dir(), req, **more)


# The command-line form for a session (#344): a verb and the fields it takes as
# options, no JSON. Each builds the request a button sends, so everything after
# it is the same code: the stale check, the commit and its wall check,
# the record, the page request. The line a Todo verb names is given in words
# (`--line`), and resolved here to the key the page would send.
CLI_FIELDS = {
    "park": ("zone", "project", "thread"), "wake": ("zone", "project", "thread"),
    "new-project": ("zone", "name", "party", "thread", "spoken", "thread_spoken",
                    "heading", "separate",
                    ),
    "new-thread": ("zone", "project", "name", "spoken",
                   "papers",
                   ),
    "rename": ("zone", "project", "thread", "to"), "move": ("zone", "project", "thread", "to"),
    "delete": ("zone", "project", "thread", "confirm"),
    "layout": ("zone", "project", "thread", "papers", "heading", "join", "resume_from"),
    "undo": ("zone", "commit"),
    "todo-add": ("zone", "text", "target", "date"),
    "question-answer": ("wiki", "file", "words"), "question-later": ("wiki", "file", "until"),
    "question-close": ("wiki", "file"), "question-decide": ("wiki", "file", "words"),
    "question-open-sections": ("wiki", "confirm", "pages"),
    "question-work": ("wiki", "file"), "question-done": ("wiki", "file"),
    "todo-done": ("zone", "line", "file"), "todo-undo": ("zone", "line", "file"),
    "todo-date": ("zone", "line", "file", "date"),
    "todo-edit": ("zone", "line", "file", "text"),
    "todo-retire": ("zone", "line", "file", "reason"),
    "todo-next": ("zone", "line"), "todo-not-next": ("zone", "line"),
}


def session_line(ws: Path, req: dict) -> dict:
    """A Todo verb given its line in words: the request with the `key` of the one
    line it says, and the note's `file`. Refused when no line, or more than one,
    says it, so that nothing is ticked that was not meant."""
    tl = todo_lines()
    zone = zone_dir(ws, req.get("zone"))
    said = req.pop("line", None)
    if not isinstance(said, str) or not said.strip() or len(said) > 1000:
        raise Refused("no line given: say the line, or enough of it to be the only one")
    want = " ".join(said.split()).casefold().rstrip(".")
    if want.endswith("…") and len(want) > 1:                 # a receipt's cut words: the start is what says the line
        want = want[:-1].rstrip()
    reopen = req["verb"] == "todo-undo"
    pool = tl.done_on(str(zone), dt.date.today()) if reopen else tl.tasks(str(zone))
    only = req.get("file")
    pool = [t for t in pool if only in (None, t["file"])]

    def plain(t):
        return " ".join(t["text"].split()).casefold().rstrip(".")
    def linked(t):                    # the line as a receipt lists it: Markdown and wiki links down to their words (N5, #832)
        return " ".join(said_text(t["text"], 10 ** 6).split()).casefold().rstrip(".")
    found = [t for t in pool if plain(t) == want] or [t for t in pool if want in plain(t)] \
        or [t for t in pool if linked(t) == want] or [t for t in pool if want in linked(t)]
    if not found:
        raise Refused("no %s line says that in %s" % ("ticked" if reopen else "open", zone.name))
    if len(found) > 1:
        raise Refused("%d lines say that in %s: say more of the line" % (len(found), zone.name))
    return dict(req, key=found[0]["key"], file=found[0]["file"])


def session_request(ws: Path, args) -> dict:
    """The request a verb typed in a terminal means: only the options that verb
    takes, each given or left out. A zone is always named; nothing is guessed."""
    given = {k: getattr(args, k.replace("-", "_")) for k in CLI_FIELDS[args.verb]}
    if args.verb.startswith("question-"):
        if not given.get("wiki"):
            raise Refused("no wiki given: say which, with --wiki")
    elif not given.get("zone"):
        raise Refused("no zone given: say which, with --zone")
    req = dict({"verb": args.verb}, **{k: v for k, v in given.items() if v is not None})
    if "separate" in req:                     # the word a person says for it (#632); the request has always called it `heading`
        req["heading"] = req.pop("separate")
    if args.verb in ("todo-next", "todo-not-next"):
        req["file"] = "Todo.md"
    if args.verb in ("todo-done", "todo-undo", "todo-date", "todo-edit", "todo-retire", "todo-next", "todo-not-next"):
        req = session_line(ws, req)
    return req


def command_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        description="Do what a status page button asks. With a verb, from the options below; without one, "
                    "reading one JSON request on stdin.")
    ap.add_argument("--workspace", help="the workspace (default: the one this script is in)")
    ap.add_argument("--via", choices=CALLERS, help="who is asking, for the log and the record (default: session, "
                                                  "whatever the form of the request; only the app's bridge "
                                                  "sends --via page)")
    ap.add_argument("verb", nargs="?", choices=sorted(CLI_FIELDS), help="the action; leave out to read JSON on stdin")
    for name in ("zone", "project", "thread", "name", "party", "to", "text", "target", "date", "file", "line",
                 "confirm", "commit", "spoken", "thread-spoken", "wiki", "words", "until", "pages", "reason",
                 "heading", "separate", "join", "resume-from",
                 "papers"):
        ap.add_argument("--" + name)
    ap.add_argument("--op", help="the operation's id, 8 to 32 lowercase hex characters: a retry that sends the same one "
                                 "gets the first answer back and commits nothing twice")
    return ap


def main(argv=None) -> int:
    args = command_parser().parse_args(argv)
    ws = Path(args.workspace).expanduser().resolve() if args.workspace else HERE.parent.parent
    cli = args.verb is not None
    via = caller(args.via, ws)           # a declared `page` is believed only from Garrick.app's own bridge
    req, logged = None, None
    try:
        if not (ws / "System" / "rules.md").is_file() or not (ws / "Zones").is_dir():
            raise Refused("not a Garrick workspace")
        if cli:
            req = session_request(ws, args)
            if args.op is not None:
                if not re.fullmatch(r"[0-9a-f]{8,32}", args.op):
                    raise Refused("not an operation id")
                req["op"] = args.op
        else:
            try:
                req = json.loads(sys.stdin.read())
            except ValueError:
                raise Refused("not a request")
        ops = ops_lib(ws)
        if ops is not None and isinstance(req, dict) and req.get("verb") == JOURNAL_VERB:
            settled = sweep_receipts(ws, ops) if via == "page" else []     # from git, for the page only: no other caller reads, says or marks one (#716)
            try:
                said = ops.read(jobs_dir(), workspace=str(ws))      # this workspace's own operations (#641)
            except TypeError:                                       # an older operations.py reads them all, as it always did
                said = ops.read(jobs_dir())
            if settled:
                said["settled"] = settled
            print(json.dumps(said, ensure_ascii=False))             # a read: nothing to log
            return 0
        out, logged, _ = perform(ws, req, ops, via=via)
    except Refused as e:
        out = {"ok": False, "say": str(e)}
    except Exception as e:              # a fault still answers in JSON, and is logged
        out = {"ok": False, "say": "that did not work: %s: %s" % (type(e).__name__, e)}
    out = with_plain(out, req, ops_lib(ws))
    named = via if args.via in (None, via) else "%s; --via %s did not come from the app" % (via, args.via)
    audit(req if req is not None else {}, out["ok"], logged or out["say"], via=named)
    if cli:                             # a session reads the sentence, not JSON
        undo = ("\nTo undo: python3 System/status/page_action.py undo --zone %s --commit %s" % (args.zone, out["commit"])
                if out.get("ok") and out.get("commit") else "")
        print(out["say"] + undo, file=sys.stdout if out["ok"] else sys.stderr)
    else:
        print(json.dumps(out, ensure_ascii=False))
    return 0 if out["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
