#!/usr/bin/env python3
"""Context Nurture: every finding the workspace's own checks hold, sorted by
what a fix needs, and the mechanical ones applied on one yes.

    python3 System/tools/nurture.py [list] [--scope PATH]... [--json | --ear]
    python3 System/tools/nurture.py fix [--scope PATH]... [--yes] [--json]
    python3 System/tools/nurture.py nightly [--scope PATH]... [--json]
    python3 System/tools/nurture.py look
    python3 System/tools/nurture.py answered --path PATH --asked "<question>" --answer "<answer>"
    python3 System/tools/nurture.py correct --old OLD --new NEW [--scope PATH]... [--yes] [--why "..."] [--leave PATH]...
    python3 System/tools/nurture.py import-review [--json]

It adds no checks of its own. Its sources are the existing tools, each run
as it runs for anyone: `check.py --json`, `wiki_lint.py --json` for each
wiki, and `drift.py --json`. A new kind of problem gets a check in
`check.py` first, and this sorts it. The wikis' *Lint* stays a report that
changes no page: this runs its script part, and the `nurture` skill runs its
reading part.

A scope is a path from the workspace's top: a zone (`Zones/Work`), a project
(`Zones/Work/Acme Review`), a thread (`.../Threads/Pricing`) or a wiki
(`Wikis/Meetings`). None means the whole workspace. Several may be given, as
for a party with several projects. Code never chooses which: the skill
resolves a spoken name to a path, and asks when it could be two.

**Each finding has a key**, `key` in `--json`: the first twelve hex digits
of a SHA-1 over its source, check, file and message, made before a wall's
message is blanked. Two findings on one file under one check have two keys;
the same finding has the same key at every run. The skill's review record
holds only the key, so it names no file, check or material.

**The four kinds**, by what a fix needs, not by which tool found it:

- *wall*: a file that points into a walled zone other than its own: a link,
  an embed, a path or a file copied whole. A name typed by hand is not one;
  the wall is the zone. Each is said as its file, the zone it points into and
  its fix (take the reference out, or move the file into that zone), never
  with the material that matched.
- *mechanical*: a fix with exactly one right answer: a link broken by a
  rename with exactly one candidate in its repository's history; a
  deliverable without its date prefix, dated from the commit that added it;
  a thread missing from its hub's list; a status synonym (`paused` for
  `parked`); a note path written as code that, as a wikilink, leads to
  exactly one live note in the same zone; a note inside a thread's folder
  with no `parent:`, given its thread's, when that thread note is there and
  its name leads nowhere else. No fix writes a link to a note across a wall
  from the note it is in: that one stays for a person. `fix --yes` applies
  them all, one commit per
  repository, of the files it changed and nothing else. A fix whose files
  have changes not committed, or that no repository holds, is held and left
  in the report.
- *attribution*: which zone, wiki or type a thing belongs to, and where mail
  from a domain with no party goes. Never which party a person works for:
  that was asked so a name check could see them, and there is no name check.
  Each carries one line to ask, and a proposal where the context file settles
  one. The skill asks; this changes none of them.
- *judgment*: everything else. Reported, with the page to open.

**Behind the share** is listed apart, after them all: a published file whose
ledger row ends in `share`, and whose copy here differs from the shared one,
which is what the ledger expects once a colleague saves there. Nothing is
fixed; it is low urgency, and the morning digest leaves it out. `drift.py`
names it `behind`, and the drift source hands it straight to its kind.

**A fifth kind, the correction**, is never found: a person gives it. When the
user answers a finding, or says outright, "that's wrong, it's Y", `correct`
takes the two values and makes one finding of every live copy that
`correct.py`'s `find_hits` finds, and on `--yes` applies them with its
`apply`, which commits once per repository: one implementation, shared with
the `threads` skill. With a scope, a copy in a walled zone other than the
scope's, or in a Meetings page with no zone, is left out and left alone: the run says the
rule's sentence once and nothing else of it, no file, zone or count. A copy
in a file another session has changes in is held, as for any fix. Raw records stay
as they are, as `correct.py` keeps them. It is not unattended, and has no
`apply` for the machine below, which holds a fix that spans two repositories,
as a correction usually does: so `fix` and `nightly` never apply one, and
under GARRICK_HEADLESS=1 `correct --yes` is refused.

**Fading**, graded oblivion, is never applied here either. `fade.py`
works out how many pages of each wiki would go dormant, be archived or wake,
and each wiki with any is one finding, saying what to say: "fade the
meetings" writes the proposal, and only a yes on it moves a page. With
nobody watching it adds a line of its own to the morning digest, once a
wiki's count reaches the `"memory"` setting's nightly minimum.

**The nightly run**, `nightly`, applies the kinds registered as unattended,
which in this release is the mechanical kind alone, and nothing else ever
changes with nobody watching. Of the mechanical kind, the ops in
ATTENDED_OPS wait for a yes too (the Join of a mixed project's papers: it moves files, and the run with nobody watching leaves it). It reads drift from `System/generated/
drift.json`, since macOS keeps a scheduled job out of cloud folders. Under
GARRICK_HEADLESS=1, as the jobs extra sets it, `fix --yes` behaves the same.

**The report**: every run writes `System/generated/nurture/<YYYY-MM-DD>.md`,
what was fixed, what was asked and answered, and what is left, rebuilt from
the day's record beside it, `<YYYY-MM-DD>.json`. `answered` adds a line the
skill asked and the user answered; `correct --yes` adds the copies it fixed,
each commit, and the yes. Neither file is committed.

**Context debt**: each finding left after a run weighs by its kind (WEIGHTS,
changed by `nurture-weights` in System/garrick-checks.json), and the sum is
the workspace's debt. The day's record keeps it, by kind and by scope (a zone,
a wiki or System), so its trend is read back without running anything: the
status page draws it. When it is over `nurture-threshold` (THRESHOLD), or has
kept rising for a week, a fix run's JSON carries `debt_line`, which the
nightly job adds to the morning digest. A wall is in the digest whatever the
total.

**Kinds are a registry.** A kind is a `Kind`, put in KINDS by `register()`:
its name, its heading, the rank it claims findings at (lower first, the
judgment kind last as the catch-all), `claim(ctx, item)` that says whether a
finding is its own and fills in what the kind needs, and optionally
`gather(ctx)` for findings from a tool of its own, `apply(ctx, item,
journal)` for a fix, `unattended` when the nightly run may apply it, and
`quiet` when the morning digest leaves it out. A kind ranked after the
judgment kind claims nothing, since the catch-all claims first: a source or
a `gather` names it on the finding, as the drift source does for `behind`. To
add one, write its Kind and register it in the *Kinds* section below, or in
a module of its own imported where that section ends: sorting, holding,
applying, committing, rolling back, the report and the digest all read the
registry, and none of them changes. An `apply` edits through the journal,
`journal.write(path, text)` and `journal.move(old, new)`, and declares every
path it touches in `item.touches` at claim time, so the machine can refuse
a file with someone else's changes in it and undo a fix whose commit the
wall check refused.

Exit codes: 0; 1 when a source tool did not run or a commit was refused (its
fixes are put back); 2 when no workspace or scope is found.

Standard library only, Python 3.9 or later.
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import html
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
import unicodedata
import urllib.parse
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import correct  # noqa: E402
import finding_kinds  # noqa: E402
import garrick_lib as LIB  # noqa: E402
from operations import WALL_REFUSAL  # noqa: E402
from garrick_lib import (  # noqa: E402
    own_repo_env,
    staged_walls_refusal,
    UNZONED,
    live_files,
    load_context,
    may_flow,
    parse_frontmatter_text,
    workspace_root,
    zone_of,
)

REPORTS = ("System", "generated", "nurture")
WIKIS = ("Meetings", "Knowledge")
EXIT_FAILED = 1
EXIT_USAGE = 2
KEY_LENGTH = 12              # hex digits of an item's key


# ---------------------------------------------------------------------------
# A finding, as this tool carries it
# ---------------------------------------------------------------------------

@dataclass
class Item:
    source: str                     # check, wiki-lint, drift, or a kind's own
    check: str                      # the check's name, or orphan, missing, or a drift state
    path: str                       # from the workspace's top, no line number
    message: str
    ear: str = ""
    severity: str = "warning"
    kind: str = ""                  # set when a kind claims it
    where: List[str] = field(default_factory=list)   # other paths that put it in a scope
    fix: Optional[dict] = None      # what a fix changes: its `op`, and what the op needs
    touches: List[str] = field(default_factory=list)  # every path a fix writes, moves or makes
    question: str = ""              # attribution: the one line to ask
    proposal: str = ""              # attribution: the answer the context file settles, if any
    wall: str = ""                  # wall: "acme and birch"
    held: str = ""                  # why a fix was not applied
    said: str = ""                  # what a fix did, once applied
    key: str = ""                   # opaque and stable: the review record's Id for this finding
    hint: Optional[dict] = None     # wall: {"zone", "projects", "notes"}, the counts of the template hint (#662), never a word

    def __post_init__(self) -> None:
        # Made when the finding is, before a kind blanks what a wall matched,
        # so two findings on one file and one check never share a key, and
        # the same finding has the same key at every run. Only the digest is
        # kept: the key says nothing of the file, the check or the message.
        if not self.key:
            said = "\0".join((self.source, self.check, self.path, self.message))
            self.key = hashlib.sha1(said.encode("utf-8")).hexdigest()[:KEY_LENGTH]

    def line(self) -> str:
        return KINDS[self.kind].say(self) if self.kind in KINDS else "%s: %s" % (self.path, self.message)


# ---------------------------------------------------------------------------
# The run's context
# ---------------------------------------------------------------------------

class Ctx:
    def __init__(self, root: Path, headless: bool = False, today: Optional[datetime.date] = None):
        self.root = root
        self.headless = headless
        self.today = today or datetime.date.today()
        self.context = load_context(root)
        self.failed: List[str] = []           # sources that did not run
        self._renames: Dict[Path, List[Tuple[str, str]]] = {}
        self._tracked: Dict[Path, set] = {}
        self._notes: Optional[List[str]] = None
        self._texts: Dict[Path, List[Tuple[Path, str]]] = {}
        self.light = False                    # sort_item(light=True): a kind without the costly part of a fix
        self._entities: Optional[Dict[str, List[str]]] = None
        self._entity_index: Optional[List[dict]] = None

    def rel(self, path: Path) -> str:
        try:
            return path.resolve().relative_to(self.root).as_posix()
        except ValueError:
            return path.as_posix()

    def repo_of(self, path: Path) -> Optional[Path]:
        """The repository that holds `path`: the nearest folder above it, in
        the workspace, with a `.git` of its own."""
        d = path if path.is_dir() else path.parent
        while True:
            if os.path.lexists(str(d / ".git")):
                return d
            if d == self.root or self.root not in d.parents:
                return None
            d = d.parent

    def git(self, repo: Path, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(["git", "-c", "core.quotepath=off", *args], cwd=str(repo), capture_output=True,
                              text=True, timeout=300, stdin=subprocess.DEVNULL, env=own_repo_env())

    def tracked(self, repo: Path) -> set:
        if repo not in self._tracked:
            r = self.git(repo, "ls-files", "-z")
            self._tracked[repo] = set(r.stdout.split("\0")) - {""} if r.returncode == 0 else set()
        return self._tracked[repo]

    def texts(self, repo: Path) -> List[Tuple[Path, str]]:
        """Each tracked note in a repository outside `raw/`, with its text,
        read once a run."""
        if repo not in self._texts:
            out = []
            for f in sorted(self.tracked(repo)):
                if not f.endswith(".md") or "/raw/" in "/" + f:
                    continue
                try:
                    out.append((repo / f, (repo / f).read_text(encoding="utf-8")))
                except (OSError, UnicodeDecodeError):
                    continue
            self._texts[repo] = out
        return self._texts[repo]

    def notes(self) -> List[str]:
        """Every live note a wikilink may land on, from the workspace's top:
        the root's own, System's, each zone's and the wikis', outside
        archives and build output, as Obsidian sees the workspace."""
        if self._notes is None:
            tops = [self.root / "System", self.root / "Wikis"]
            zones = self.root / "Zones"
            tops += sorted(z for z in zones.iterdir() if z.is_dir() and not z.name.startswith((".", "_"))) \
                if zones.is_dir() else []
            found = [p for p in self.root.glob("*.md") if p.is_file()]
            for top in tops:
                if top.is_dir():
                    found += [p for p in live_files(top) if p.suffix.lower() == ".md"]
            self._notes = sorted(self.rel(p) for p in found)
        return self._notes

    def renames(self, repo: Path) -> List[Tuple[str, str]]:
        """(old, new) for every rename the repository's history holds, oldest
        first, both from the repository's top."""
        if repo not in self._renames:
            r = self.git(repo, "log", "--reverse", "-M", "--diff-filter=R", "--name-status", "--format=")
            pairs = []
            for line in r.stdout.splitlines() if r.returncode == 0 else []:
                parts = line.split("\t")
                if len(parts) == 3 and parts[0].startswith("R"):
                    pairs.append((parts[1], parts[2]))
            self._renames[repo] = pairs
        return self._renames[repo]


# ---------------------------------------------------------------------------
# Kinds: the registry
# ---------------------------------------------------------------------------

@dataclass
class Kind:
    name: str
    title: str                                        # the report's heading for it
    rank: int                                         # claims in this order, lowest first
    claim: Callable[[Ctx, Item], bool]
    what: str = ""                                    # what the skill does with one, in a few words
    gather: Optional[Callable[[Ctx], List[Item]]] = None
    apply: Optional[Callable[[Ctx, Item, "Journal"], str]] = None
    unattended: bool = False                          # the nightly run may apply it
    quiet: bool = False                               # low urgency: listed last, never in the morning digest
    say: Callable[[Item], str] = lambda item: "%s: %s" % (item.path, item.message)


KINDS: Dict[str, Kind] = {}


def register(kind: Kind) -> Kind:
    """Put a kind in the registry. A later one with the same name replaces it."""
    KINDS[kind.name] = kind
    return kind


def ranked() -> List[Kind]:
    return sorted(KINDS.values(), key=lambda k: (k.rank, k.name))


class Held(Exception):
    """A fix that cannot be applied as things stand, and why, in words."""


# ---------------------------------------------------------------------------
# Gathering: the existing tools, run as they run for anyone
# ---------------------------------------------------------------------------

def run_tool(ctx: Ctx, name: str, *args: str) -> Optional[object]:
    script = HERE / name
    try:
        r = subprocess.run([sys.executable, str(script), "--root", str(ctx.root), *args], capture_output=True,
                           text=True, timeout=1800, stdin=subprocess.DEVNULL)
        return json.loads(r.stdout)
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        ctx.failed.append("%s %s: %s" % (name, " ".join(args), type(exc).__name__))
        return None


def strip_line(path: str) -> str:
    return re.sub(r":\d+$", "", path or "")


TODO_BROKEN = re.compile(r"^open actions name (.+), which lead to no live note")


def check_items(f: dict) -> List[Item]:
    """One finding of `check.py --json` as the items it makes here: one, or
    one for each broken thread link a `todo` finding names. The status
    page's Checks card sorts the findings it shows through this and
    sort_item(), so its kinds are Nurture's."""
    item = Item("check", f.get("check", ""), strip_line(f.get("path", "")), f.get("message", ""),
                f.get("ear", ""), f.get("severity", "warning"))
    m = TODO_BROKEN.match(item.message)
    if item.check == "todo" and m:
        # One finding names every broken thread link; each is its own fix.
        return [Item("check", "todo", item.path, "an open action names [[%s]], which leads to no live note"
                     % target, item.ear, item.severity, fix={"target": target})
                for target in re.findall(r"\[\[([^\]]+)\]\]", m.group(1))]
    return [item]


def from_check(ctx: Ctx) -> List[Item]:
    found = run_tool(ctx, "check.py", "--json")
    out = []
    for f in (found or {}).get("findings", []) if isinstance(found, dict) else []:
        out += check_items(f)
    return out


def from_wiki_lint(ctx: Ctx) -> List[Item]:
    out = []
    for wiki in WIKIS:
        if not (ctx.root / "Wikis" / wiki / "wiki").is_dir():
            continue
        found = run_tool(ctx, "wiki_lint.py", "--wiki", wiki, "--json")
        if not isinstance(found, dict):
            continue
        for page in found.get("orphans", []):
            out.append(Item("wiki-lint", "orphan", "Wikis/%s/%s.md" % (wiki, page),
                            "links to no other page, and no page links to it", "A %s page is cut off" % wiki))
        for miss in found.get("missing", []):
            for page in miss.get("linked_from", []):
                out.append(Item("wiki-lint", "missing", "Wikis/%s/%s.md" % (wiki, page),
                                "links [[%s]], a page that is not there" % miss["target"],
                                "A %s page links to a page that is not there" % wiki, fix={"target": miss["target"]}))
    return out


DRIFT_STATES = ("drifted", "missing", "conflict")
BEHIND = "behind"           # a share row whose copy here is behind the share: its own kind, not drift


def from_drift(ctx: Ctx) -> List[Item]:
    """What drift.py says now, in a session; with nobody watching, what it
    last saved, since a scheduled job cannot read a cloud folder."""
    if ctx.headless:
        try:
            files = json.loads(ctx.root.joinpath("System", "generated", "drift.json").read_text(encoding="utf-8"))["files"]
        except (OSError, ValueError, KeyError, TypeError):
            files = []
    else:
        files = run_tool(ctx, "drift.py", "--json") or []
    out = []
    for f in files if isinstance(files, list) else []:
        if not isinstance(f, dict) or f.get("state") not in DRIFT_STATES + (BEHIND,):
            continue
        base = "Zones/%s/%s" % (f.get("zone", ""), f.get("project", ""))
        if f.get("thread"):
            base += "/Threads/%s" % f["thread"]
        behind = f["state"] == BEHIND
        out.append(Item("drift", f["state"], base + "/Deliverables/published.md",
                        "%s: %s%s" % (f.get("file") or "published.md", f["state"], " (%s)" % f["say"] if f.get("say") else ""),
                        "A published file's copy here is behind the share" if behind
                        else "A published file has drifted from its shared copy", kind=BEHIND if behind else ""))
    return out


OLD_PARENT = re.compile(r'(?m)^parent: "\[\[([^\]|/\n]+)\]\]"$')


def from_history_parents(ctx: Ctx) -> List[Item]:
    """The history files the first history.py wrote (#627): `parent: "[[<Note>]]"`, which the current form,
    `[[<dir>/<Note>|<Note>]]`, replaced in 0.64.0. Each is a mechanical fix, so none waits until its quarter next receives an
    entry. A file is left alone when it names another note than its own, carries `status:`, is not `type: history`, or sits
    beside no such note."""
    import history
    out = []
    zones = ctx.root / "Zones"
    for zone in sorted(zones.iterdir()) if zones.is_dir() else []:
        if not zone.is_dir() or zone.is_symlink() or zone.name.startswith((".", "_")):
            continue
        for f in sorted(zone.rglob("*.md")):
            if f.parent.name != "history" or f.is_symlink() or any(p.startswith(".") or p == "archive" for p in f.relative_to(zone).parts):
                continue
            try:
                text = f.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                continue
            m = re.match(r"\A---\n(.*?)\n---\n", text, re.S)
            if not m or "\r" in text:
                continue
            fm = m.group(1).split("\n")
            if "type: history" not in fm or any(l.startswith("status:") for l in fm):
                continue
            old = OLD_PARENT.search(m.group(1))
            if not old:
                continue
            note = f.parent.parent / (old.group(1) + ".md")
            if not note.is_file() or note.is_symlink() or not f.name.startswith(old.group(1) + " history "):
                continue
            item = Item("history", "parent", ctx.rel(f), "its parent link is in the form the first history tool wrote",
                        "A history file's parent link is in an older form", kind="mechanical")
            item.fix = {"op": "history-parent", "note": ctx.rel(note), "to": history.note_link(note)}
            item.touches = [item.path]
            out.append(item)
    return out


SOURCES: List[Callable[[Ctx], List[Item]]] = [from_check, from_wiki_lint, from_drift, from_history_parents]


def gather(ctx: Ctx, scopes: List[str]) -> List[Item]:
    items: List[Item] = []
    for source in SOURCES:
        items += source(ctx)
    for kind in ranked():
        if kind.gather:
            for i in kind.gather(ctx):
                i.kind = i.kind or kind.name
                items.append(i)
    items = group_templates(ctx, items)
    for item in items:
        sort_item(ctx, item)
    return [i for i in items if in_scope(i, scopes)]


def group_templates(ctx: Ctx, items: List[Item]) -> List[Item]:
    """The template hint (#662). A note that repeats wording from four or more projects of one other walled zone, when check.py
    says that every shared run is also held by four or more files of the note's own zone, is one wall finding in place of one for
    each project: the same wording is in many notes of its own zone, so it may be the text of an old note template. The finding
    keeps the wall's kind and carries counts and the other zone's name, never a word or a project. Anything check.py cannot say
    leaves the findings as they are. The wall check itself is not changed: the findings stand until the wording is common or gone."""
    found: Dict[str, Dict[str, List[Item]]] = {}
    for i in items:
        m = PROJECT_WORDING_RE.match(i.message) if i.source == "check" and i.check == "walls" else None
        if m:
            found.setdefault(i.path, {}).setdefault(m.group(2), []).append(i)
    paths = sorted(p for p, zones in found.items() if any(len(v) >= HINT_FINDINGS for v in zones.values()))
    if not paths:
        return items
    try:
        import check
        hints = check.template_hints(ctx.root, paths)
    except Exception as exc:      # noqa: BLE001 -- the findings stay as the wall check made them
        ctx.failed.append("template hint: %s" % type(exc).__name__)
        return items
    drop: set = set()
    grouped: List[Item] = []
    for path, hs in sorted(hints.items()):
        for h in hs:
            names = set(h.get("names") or ())
            mine = [i for i in found.get(path, {}).get(h["zone"], []) if PROJECT_WORDING_RE.match(i.message).group(1) in names]
            if len(mine) != h["projects"]:
                continue                      # the findings and the hint's projects disagree: leave them one by one
            drop.update(id(i) for i in mine)
            grouped.append(Item("check", "walls", path, "repeats wording from %d projects of the %s zone" % (h["projects"], h["zone"]),
                                "A note repeats wording from %d projects of %s" % (h["projects"], h["zone"]), "error", hint={k: v for k, v in h.items() if k != "names"}))
    return [i for i in items if id(i) not in drop] + grouped


def sort_item(ctx: Ctx, item: Item, light: bool = False) -> Item:
    """The item with its kind: the first kind, by rank, to claim it.
    `light` leaves out the part of a fix that reads history, which only
    applying it needs: the status page sorts a finding it offers no Fix for
    so, and a rename then carries no new name."""
    if not item.kind:
        ctx.light = light
        try:
            for kind in ranked():
                if kind.claim(ctx, item):
                    item.kind = kind.name
                    break
        finally:
            ctx.light = False
    return item


def in_scope(item: Item, scopes: List[str]) -> bool:
    if not scopes:
        return True
    paths = [item.path] + item.where
    return any(p == s or p.startswith(s.rstrip("/") + "/") for p in paths for s in scopes)


# ---------------------------------------------------------------------------
# The wall kind
# ---------------------------------------------------------------------------

CROSS_ZONE_RE = re.compile(r"from zone (\S+?)[;,]|filed in zone (\S+?)[;,]|\bof (?:the )?zone (\S+?)[;,. ]")
# The wall is the zone, and a crossing is a reference: a link, an embed, a path or a file copied whole. The words
# check.py's findings use for one; a name is never a crossing.
WALL_WORDS = ("repeats eight or more words", "shares eight or more words", "a Meetings page", "across a wall",
              "from zone", "filed in zone", "of zone")
REFERENCE_FIX = {
    "embed": "take the embed out, or move this file into that zone",
    "copy": "rewrite it in your own words, or move this file into that zone",
    "path": "take the path out, or move this file into that zone",
    "link": "take the link out, or move this file into that zone",
    "wording": "take the repeated wording out, or move this file into that zone",     # a quote has no link to take out (#662)
}
TEMPLATE_FIX = "put a copy of that template in System/templates.local/, or take the template text out of the notes"
# One of the wall check's findings for a note that repeats wording from a file of another walled zone's project, as check.py says it;
# page_action.py reads the same sentences (WALL_OTHER_RE), so the text is not changed.
PROJECT_WORDING_RE = re.compile(r"^repeats wording from .+?, in project (.+?) of the (.+?) zone; that zone is walled and this file is in ")
HINT_FINDINGS = 4          # fewer findings on one note are never grouped, so check.py is not asked


def reference_kind(message: str) -> str:
    """How a finding says the file points across: an embed, a copy, a path, else a link."""
    low = message.lower()
    if "embed" in low or "![[" in low:
        return "embed"
    if low.startswith("repeats wording"):
        return "wording"
    if "eight or more words" in low or "copied" in low or "copy" in low:
        return "copy"
    if "path" in low:
        return "path"
    return "link"


def claim_wall(ctx: Ctx, item: Item) -> bool:
    if item.source != "check":
        return False
    if item.check == "walls" or any(w in item.message for w in WALL_WORDS):
        zone = CROSS_ZONE_RE.search(item.message)
        if zone:
            item.wall = "the %s zone" % next(g for g in zone.groups() if g)
        item.proposal = REFERENCE_FIX[reference_kind(item.message)]
        if item.hint:
            item.wall = "the %s zone" % item.hint["zone"]
            item.proposal = TEMPLATE_FIX
        item.message = ""          # never repeat the material, nor what matched it
        return True
    return False


def say_wall(item: Item) -> str:
    fix = " Fix: %s." % item.proposal if item.proposal else ""
    if item.hint:
        h = item.hint
        return ("%s: repeats wording from %d projects of the %s zone; that zone is walled. The same wording is in %d notes of this zone, "
                "so it may be text from an old note template.%s" % (item.path, h["projects"], h["zone"], h["notes"], fix))
    if item.wall.startswith("the "):
        return "%s: points into %s, a walled zone.%s" % (item.path, item.wall, fix)
    return "%s: %s%s" % (item.path, item.ear or "points across a wall", fix)


register(Kind("wall", "Walls", 10, claim_wall, what="named with its file and its wall; taken out only on a yes",
              say=say_wall))


# ---------------------------------------------------------------------------
# The mechanical kind
# ---------------------------------------------------------------------------

# Words for a status that every tool reads as one of the three, and only these.
STATUS_WORDS = {
    "parked": ("paused", "pause", "on-hold", "on hold", "onhold", "hold", "dormant", "suspended", "deferred"),
    "done": ("closed", "complete", "completed", "finished"),
    "active": ("open", "live", "ongoing", "in-progress", "in progress", "wip"),
}
SYNONYM = {w: s for s, words in STATUS_WORDS.items() for w in words}
STATUS_RE = re.compile(r"^`status` is (['\"])(.*)\1, should be ")
UNLISTED_RE = re.compile(r"^does not link the thread (.+); the hub lists every thread$")
UNDATED = "name does not start with its creation date"
PARENT_RE = re.compile(r"^`parent: \[\[(.+)\]\]` leads to no live note$")
CODE_NOTE_RE = re.compile(r"^names `(.+)` as code; write it as a wikilink")
NO_PARENT = "no `parent:`, a link to its thread note or hub"
# Ops that write into a page a person wrote by hand: offered on a yes, and
# never applied in a run with nobody watching, whatever their kind allows.
ATTENDED_OPS = ("join-papers", "obsidian-link")
DATE_INSIDE = re.compile(r"(?<!\d)(?:\d{6}|\d{4}-\d{2}-\d{2}|\d{8})(?!\d)")
NOT_LIVE = re.compile(r"^(?:archive|build|render.*|specs|\..*|_.*)$", re.I)
LINK = re.compile(r"(!?\[\[)([^\[\]|#\n]+)((?:#[^\[\]|\n]*)?(?:\|[^\[\]\n]*)?\]\])")


def note_status(path: Path) -> str:
    try:
        return str(parse_frontmatter_text(path.read_text(encoding="utf-8")).get("status") or "").strip().lower()
    except OSError:
        return ""


def claim_mechanical(ctx: Ctx, item: Item) -> bool:
    try:
        fix = mechanical_fix(ctx, item)
    except Held as why:
        item.held = str(why)
        # A history move held for a reason that clears by itself stays this kind, with its reason: the nightly run tries it again
        # each night and the wrap at each wrap, and the Checks card asks nothing (#661). The three the user settles, and a note
        # no move can read, are judgment, as before.
        if is_history_note(item) and history_hold(item.held) == "later":
            return True
        return False
    if fix is None:
        return False
    item.fix = fix
    return True


def mechanical_fix(ctx: Ctx, item: Item) -> Optional[dict]:
    """The one right fix for a finding, or None when it is not this kind's;
    Held when it would be, but the answer is not one."""
    path = ctx.root / item.path
    if item.source == "check" and item.check in ("projects", "threads") and HISTORY_RE.match(item.message):
        return history_fix(ctx, item)
    if item.source == "check" and item.check == "projects" and item.message.startswith(mixed_papers_prefix()):
        return join_papers_fix(ctx, item)
    if item.source == "check" and item.check in ("projects", "threads"):
        m = STATUS_RE.match(item.message)
        if m:
            word = m.group(2).strip().lower()
            to = SYNONYM.get(word)
            if to is None:
                return None
            if to == "done" and item.check == "threads" and not re.search(r"(?mi)^### Outcome\s*$",
                                                                         path.read_text(encoding="utf-8")):
                return None        # a finish needs its outcome written: the user's, not this tool's
            item.touches = [item.path]
            return {"op": "status", "from": m.group(2), "to": to}
        m = UNLISTED_RE.match(item.message) if item.check == "projects" else None
        if m:
            thread = m.group(1)
            note = path.parent / "Threads" / thread / (thread + ".md")
            item.touches = [item.path]
            item.where = [ctx.rel(note.parent)]
            return {"op": "list-thread", "thread": thread,
                    "section": "Finished" if note_status(note) == "done" else "Threads"}
        return None
    if item.source == "check" and item.check == "deliverables" and item.message.startswith(UNDATED):
        return date_fix(ctx, item, path)
    if (item.source == "wiki-lint" and item.check == "missing") or (item.source == "check" and item.check == "todo"
                                                                    and item.fix and item.fix.get("target")):
        return relink_fix(ctx, item, path, item.fix["target"])
    if item.source == "check" and item.check == "links":
        m = OBSIDIAN_LINE.match(item.message)
        if m:
            return obsidian_fix(ctx, item, path, int(m.group(1)))
        m = PARENT_RE.match(item.message)
        if m:
            return relink_fix(ctx, item, path, m.group(1).strip())
        m = CODE_NOTE_RE.match(item.message)
        if m:
            return codelink_fix(ctx, item, m.group(1))
        if item.message.startswith(NO_PARENT):
            return parent_fix(ctx, item)
    return None


# A note over `note-max-words` (check.py, `history.NOTE_OVER`): its older entries move to history files, as the
# threads skill's Wrap does. Steps 1 and 2 of #502 are mechanical and the nightly run may apply them; the Resume
# here block over its limit (check "resume") is a rewrite, and stays judgment.
HISTORY_RE = re.compile(r"^has [\d,]+ words, over the [\d,]+ of `note-max-words`")


def is_history_note(item: Item) -> bool:
    """Whether the finding is a note over `note-max-words`: the one a history move answers."""
    return item.source == "check" and item.check in ("projects", "threads") and bool(HISTORY_RE.match(item.message))


def history_hold(why: str) -> str:
    """What a held history move is, from history.py's own words for it: "foreign", "heading", "rule" (the user settles
    these), "shape" (nothing can move) or "later" (clears by itself, tried again tonight)."""
    import history
    return history.hold_kind(why)[0]


def history_fix(ctx: Ctx, item: Item) -> Optional[dict]:
    import history
    note = ctx.root / item.path
    plan, files, why = history.compute(ctx.root, note, ctx.today)
    if why:
        raise Held(why)
    if not plan.moves:
        return None
    item.touches = [item.path] + [ctx.rel(f) for f in sorted(files)]
    item.where = [ctx.rel(note.parent)]
    return {"op": "history", "moved": len(plan.moves), "before": plan.before, "after": plan.after}


def mixed_papers_prefix() -> str:
    import check
    return check.MIXED_PAPERS


def join_target(ctx: Ctx, item: Item) -> Tuple[Path, Path]:
    """(zone folder, project folder) of the hub a mixed-papers finding names: exactly `Zones/<Zone>/<Project>/<Project>.md`."""
    parts = Path(item.path).parts
    if len(parts) != 4 or parts[0] != "Zones" or parts[3] != parts[2] + ".md":
        raise Held("it is not the hub of a project in one zone")
    return ctx.root / "Zones" / parts[1], ctx.root / "Zones" / parts[1] / parts[2]


def join_plan(ctx: Ctx, item: Item):
    """The Join's own plan (scaffold.py layout --join), read again: the files it would move, in the zone's own paths.
    Held when the plan lists a file for the owner to place, since a name already taken is theirs to settle, or when it would
    move nothing."""
    import scaffold
    zone_dir, project_dir = join_target(ctx, item)
    try:
        moves, left, _ = scaffold.plan_layout(zone_dir, project_dir, join=True)
    except (scaffold.Refusal, OSError) as why:
        raise Held(str(why))
    if left:
        raise Held("%d file%s of a thread would share a name with one the project has, so placing %s is yours"
                   % (len(left), "" if len(left) == 1 else "s", "it" if len(left) == 1 else "them"))
    if not moves:
        raise Held("there is nothing for it to move")
    prefix = project_dir.relative_to(zone_dir).as_posix() + "/"
    if any(not (a.startswith(prefix) and b.startswith(prefix)) for a, b in moves):
        raise Held("a move would leave the project")
    return zone_dir, project_dir, moves


def join_papers_fix(ctx: Ctx, item: Item) -> dict:
    """#632: a one-job project with a thread keeping `Sources/` or `Deliverables/` of its own. The fix is the Join, which
    moves those files into the project's, inside the one zone, in one commit that scaffold.py's Undo takes back."""
    zone_dir, project_dir, moves = join_plan(ctx, item)
    zone = ctx.rel(zone_dir)
    item.touches = [item.path] + [zone + "/" + x for move in moves for x in move]
    item.where = [ctx.rel(project_dir)]
    return {"op": "join-papers", "moved": len(moves)}


def date_fix(ctx: Ctx, item: Item, path: Path) -> dict:
    name = path.name
    if DATE_INSIDE.search(name):
        raise Held("a date already sits in the name; which date it is, and where it goes, is yours to say")
    repo = ctx.repo_of(path)
    if repo is None:
        raise Held("no repository holds it, so a rename could not be undone")
    if ctx.light:
        item.touches = [item.path]
        return {"op": "date", "to": "", "refs": []}
    rel = path.relative_to(repo).as_posix()
    args = ["log", "--format=%ad", "--date=format:%y%m%d"] + (["--follow"] if path.is_file() else []) + ["--", rel]
    dates = ctx.git(repo, *args).stdout.split()
    if not dates:
        raise Held("it has never been committed, so the day it was made is not on record")
    new = path.with_name("%s - %s" % (dates[-1], name))
    if new.exists():
        raise Held("%s is there already" % new.name)
    refs = referring(ctx, repo, name)
    if any(p.name == "published.md" for p in refs):
        raise Held("it is in a published.md, and the copy on the share keeps its name")
    item.touches = [item.path, ctx.rel(new)] + [ctx.rel(p) for p in refs]
    return {"op": "date", "to": new.name, "refs": [ctx.rel(p) for p in refs]}


def referring(ctx: Ctx, repo: Path, name: str) -> List[Path]:
    """The notes in a repository that link a file by its name, or name it in
    backticks."""
    return [p for p, text in ctx.texts(repo) if name in text and rename_refs(text, name, "\0") != text]


def rename_refs(text: str, old: str, new: str) -> str:
    """`text` with each link to a file named `old`, and each name of it in
    backticks, pointed at `new`; the rest of the path stays as written."""
    stem_old = old[:-3] if old.endswith(".md") else None
    stem_new = new[:-3] if new.endswith(".md") else new

    def link(m):
        target = m.group(2)
        head, _, last = target.rpartition("/")
        if last.strip() == old:
            last = new
        elif stem_old is not None and last.strip() == stem_old:
            last = stem_new
        else:
            return m.group(0)
        return m.group(1) + (head + "/" if head else "") + last + m.group(3)

    text = LINK.sub(link, text)
    return re.sub(r"`([^`\n]*?)%s`" % re.escape(old), lambda m: "`%s%s`" % (m.group(1), new)
                  if not m.group(1) or m.group(1).endswith("/") else m.group(0), text)


def relink_fix(ctx: Ctx, item: Item, path: Path, target: str) -> Optional[dict]:
    """A link broken by a rename: the note it led to moved, and the
    repository's history names exactly one live note it moved to."""
    repo = ctx.repo_of(path)
    if repo is None:
        return None
    t = target.strip().rstrip("\\").strip()
    t = t[:-3] if t.endswith(".md") else t
    for head in ("Wikis/", "Zones/"):
        if t.startswith(head):
            t = t[len(head):]
            break
    found = set()
    for old, new in ctx.renames(repo):
        o = old[:-3] if old.endswith(".md") else old
        if not old.endswith(".md"):
            continue
        hit = o == t or o.endswith("/" + t) or ("/" not in t and o.rsplit("/", 1)[-1].lower() == t.lower())
        if hit:
            found.add(follow(ctx, repo, old))
    found.discard(None)
    if len(found) != 1:
        return None
    final = found.pop()
    if any(NOT_LIVE.match(part) for part in final.split("/")[:-1]):
        return None                # it moved into an archive: where the link should go now is a question
    f = final[:-3]
    if "/" not in t:
        stem = f.rsplit("/", 1)[-1]
        if sum(1 for x in ctx.tracked(repo) if x.endswith(".md") and x.rsplit("/", 1)[-1][:-3].lower() == stem.lower()) > 1:
            return None            # the bare name would land on more than one note
        to = stem
    else:
        depth = len(t.split("/"))
        to = "/".join(f.split("/")[-depth:]) if f.count("/") + 1 >= depth else f
    if to == t:
        return None
    if across_wall(ctx, item.path, ctx.rel(repo / final)):
        return None                # it moved across a wall from this note: a person decides, never this tool
    item.touches = [item.path]
    return {"op": "relink", "target": target, "to": to}


def across_wall(ctx: Ctx, source: str, target: str) -> bool:
    """Does the note at `target` belong to a walled zone other than the note at `source`'s, both from the workspace's
    top? A fix never writes a link that the wall check would refuse: material goes into its own zone, an open zone's
    anywhere, and Knowledge's and System's everywhere. A Meetings page with no zone the table knows is across."""
    if len(source.split("/")) < 4 or not source.startswith("Zones/"):
        return False                       # the walls stand where material is used: a link between wiki pages is not asked about
    ours, theirs = zone_of(ctx.root, ctx.root / source), zone_of(ctx.root, ctx.root / target)
    return not may_flow(ctx.context, theirs, ours)


def landing(ctx: Ctx, target: str) -> List[str]:
    """The live notes a wikilink to `target` lands on, matched as Obsidian
    matches it: every note whose path ends with the link's, with or without
    `.md`, in any case."""
    want = [x.lower() for x in target.split("/")]
    want[-1] = want[-1][:-3] if want[-1].endswith(".md") else want[-1]
    out = []
    for note in ctx.notes():
        have = note.lower()[:-3].split("/")
        if len(have) >= len(want) and have[-len(want):] == want:
            out.append(note)
    return out


def codelink_fix(ctx: Ctx, item: Item, ref: str) -> Optional[dict]:
    """A note path written as code, which the graph does not see: it becomes
    `[[ref]]` when that link would land on exactly one live note, in the
    note's own zone, not across a wall from it. None, several, a relative
    path, one into another zone or one across a wall is a question, so
    judgment."""
    parts = ref.split("/")
    if ref.startswith("/") or any(p in ("", ".", "..") for p in parts) or re.search(r"[\[\]|#^]", ref):
        return None                # no wikilink reads it as written
    hits = landing(ctx, ref)
    if len(hits) != 1 or hits[0].split("/")[:2] != item.path.split("/")[:2]:
        return None
    if across_wall(ctx, item.path, hits[0]):
        return None                # a note of a project walled from this one: never linked by a machine
    item.touches = [item.path]
    return {"op": "codelink", "ref": ref, "note": hits[0]}


def parent_fix(ctx: Ctx, item: Item) -> Optional[dict]:
    """A note inside `Threads/<Thread>/` with no `parent:` belongs to that
    thread: it gets `parent: "[[<Thread>]]"` when the thread note is live and
    no other live note shares its name. A note at the project's own level
    could belong to the hub or to any thread, so it is judgment; so is the
    thread note itself, whose parent is the hub. A file under a Deliverables/
    or Sources/ folder is never given one, a ledger's published.md among
    them (#169): its wording is final, or as received."""
    parts = item.path.split("/")
    if len(parts) < 6 or parts[0] != "Zones" or parts[3] != "Threads":
        return None
    thread, inner = parts[4], parts[5:]
    if inner == [thread + ".md"] or {"Deliverables", "Sources"} & set(inner[:-1]):
        return None
    if any(NOT_LIVE.match(p) for p in parts[1:5]):
        return None
    note = "/".join(parts[:5] + [thread + ".md"])
    if note not in ctx.notes() or len([n for n in ctx.notes() if n.rsplit("/", 1)[-1][:-3].lower() == thread.lower()]) != 1:
        return None                # no thread note, or [[<Thread>]] would land on another note too
    item.touches = [item.path]
    return {"op": "parent", "thread": thread}


# An `obsidian://` link in a live note opens Obsidian whatever app the user chose (#747). check.py warns about each
# line that writes one; a link that leads to exactly one file of the workspace becomes a relative Markdown link to it,
# read against the files of the two wikis on disk (wiki_hits, #944), and for anything else as the wall check resolves a
# link (check.link_references). A link that leads nowhere, to more than one file,
# or across a wall from the note is left as it is and reported: never guessed. A wiki's raw/, an archive/ folder and a
# project's Sources/ and Deliverables/ are never written (check.held_note).
OBSIDIAN_LINE = re.compile(r"^line (\d+) writes an (`?)obsidian://\2 link")      # the form before 0.104.0 and the one in a code span (#937)
OBSIDIAN_MD = re.compile(r'\[([^\[\]\n]*)\]\(\s*<?((?<=<)obsidian://[^()<>\n]*(?=>)|obsidian://[^()\s<>]*)>?(\s+"[^"\n]*")?\s*\)')
OBSIDIAN_REF = re.compile(r'^(\s{0,3}\[[^\[\]\n]+\]:\s*)<?(obsidian://[^\s<>]*)>?(\s+"[^"\n]*")?(\s*)$')
OBSIDIAN_BARE = re.compile(r"<?(obsidian://[^\s)\]>\"'`]+)>?")
INSIDE_MARKUP = re.compile(r"""(\]\(\s*<?|=\s*["']?|^\s{0,3}\[[^\[\]\n]*\]:\s*<?)$""")      # after `](`, `="`, `=` or `[ref]: `
OPEN_TAG = re.compile(r"<[A-Za-z/][^<>]*$")                     # a tag that is not closed yet on its line
SENTENCE_END = re.compile(r"[,.;:!?]+$")
CODE_SPAN = re.compile(r"(`[^`\n]*`)")


def check_module():
    """check.py, loaded once, for the one resolver the workspace has."""
    import check
    return check


def link_world(ctx: Ctx):
    """The workspace as check.py reads it, built once a run, and the module."""
    world = getattr(ctx, "_link_world", None)
    if world is None:
        check = check_module()
        ws = check.discover(ctx.root)
        ws.meeting_links = check.meeting_index(ws)
        world = ctx._link_world = (check, ws)
    return world


def crosses_zone(ctx: Ctx, source: str, target: str) -> bool:
    """Would a link written in the note at `source`, to the file at `target`, both from the workspace's top, reach into
    another zone, walled or open? A rewrite writes no path into a zone's project in a Knowledge page, in a page of
    another zone, in a Meetings page that names no zone (unfinished: its links stay), or in a note of another zone.
    A target with no zone (Knowledge, System) is free; a source with no zone and no home (a Knowledge page, a file
    outside Zones/ and Wikis/) writes no path into a zone at all."""
    ours, theirs = zone_of(ctx.root, ctx.root / source), zone_of(ctx.root, ctx.root / target)
    if UNZONED in (ours, theirs):
        return True
    if across_wall(ctx, source, target):
        return True
    return theirs is not None and ours != theirs


def folded(name: str) -> str:
    return unicodedata.normalize("NFC", name).casefold()


def wiki_files(ctx: Ctx) -> List[Tuple[List[str], Path]]:
    """Every Markdown file under Wikis/ as it is on disk now, read once a run: (its path from the workspace's top, in
    one case, without `.md` and without the grade's folder, dormant/ or archive/; the file). A folder that is a link is
    not entered."""
    got = getattr(ctx, "_wiki_files", None)
    if got is None:
        got = []
        for f in fade.walk(ctx.root / "Wikis"):
            parts = [folded(x) for x in f.relative_to(ctx.root).parts]
            parts[-1] = parts[-1][:-3]
            got.append((ungraded(parts), f))
        ctx._wiki_files = got
    return got


def ungraded(parts: List[str]) -> List[str]:
    return parts[:2] + parts[3:] if len(parts) > 3 and parts[2] in fade.GRADE_FOLDERS else parts


def address_keys(uri: str) -> set:
    """The names in an address's query, as Obsidian reads them: decoded, in any case. A note can hold the address as HTML writes it
    (`&amp;`), and what follows a `#` may hold a name too: both are read, so none is missed."""
    parts = [x for text in (uri, html.unescape(uri)) for x in re.split(r"[?#&]", text)[1:]]
    return {urllib.parse.unquote(x.partition("=")[0]).strip().lower() for x in parts}


def address_crosses(ctx: Ctx, path: Path, uri: str) -> bool:
    """Whether the wall check itself reports this address in the note at `path`: such a link is never rewritten, whatever file it seems to
    lead to. Only the address is read, not the page, and never its wording."""
    check, ws = link_world(ctx)
    quick, ws.quick = ws.quick, True
    try:
        return bool(check.zone_findings_for_file(ws, path, "[a](%s)" % uri))
    finally:
        ws.quick = quick


def wiki_hits(ctx: Ctx, uri: str) -> Optional[List[Path]]:
    """The files of the two wikis an `obsidian://open?vault=...&file=...` address leads to, read against the disk (#944):
    the vault is `Wikis`, one wiki, or the workspace with a path under `Wikis/`; the path, encoded or not and with `.md` or
    without, is that of a page in whatever grade it stands in now, else the end of one. None when the address is about
    something else, which the wall check's resolver reads as before: one with a `path` too, since Obsidian opens that."""
    if "path" in address_keys(uri):
        return None
    said = dict(reversed([x.partition("=")[::2] for x in urllib.parse.urlsplit(uri).query.split("&")]))
    vault, file = (urllib.parse.unquote(said.get(k, "")) for k in ("vault", "file"))
    parts = [folded(x) for x in file.split("#", 1)[0].replace("\\", "/").strip().split("/") if x]
    if not vault or not parts:
        return None
    if parts[-1].endswith(".md"):
        parts[-1] = parts[-1][:-3]
    names = {folded(w): ["wikis", folded(w)] for w in WIKIS}
    names["wikis"] = ["wikis"]
    top = names.get(folded(vault), [])
    if not top and (folded(vault) != folded(ctx.root.name) or parts[0] != "wikis"):
        return None
    if any(x in (".", "..") for x in parts):
        return []
    want = ungraded(top + parts)
    exact = [f for have, f in wiki_files(ctx) if have == want]
    return exact or [f for have, f in wiki_files(ctx) if have[:len(top)] == top and have[-len(parts):] == parts]


SHARED_PAGES = ("entities", "domains", "people")        # the Meetings wiki's pages that are no conversation, so name no zone


def shared_page(ctx: Ctx, source: str, target: str) -> bool:
    """Is the file at `target` an entity, domain or person page of the Meetings wiki that a note of `source`'s zone may
    lead to? Such a page is no meeting and carries no `zone:`. One that names a zone, whatever it says, or whose party
    is of another walled zone, is not: it is asked about like any other."""
    parts = target.split("/")
    parts = parts[:2] + parts[3:] if parts[2:3] and parts[2] in fade.GRADE_FOLDERS else parts
    if parts[:3] != ["Wikis", "Meetings", "wiki"] or len(parts) < 5 or parts[3] not in SHARED_PAGES or not source.startswith("Zones/"):
        return False
    fm = parse_frontmatter_text((ctx.root / target).read_text(encoding="utf-8"))
    if "zone" in fm or str(fm.get("type") or "").strip().lower() in ("meeting", "email"):
        return False
    ours = zone_of(ctx.root, ctx.root / source)
    given = [x for k in ("party", "parties") for x in (fm.get(k) if isinstance(fm.get(k), list) else [fm.get(k)]) if x]
    zones = [ctx.context["parties"].get(str(t).strip().strip("`"), {}).get("zone") for t in given]
    return all(may_flow(ctx.context, z, ours) for z in zones if z)


def obsidian_dest(ctx: Ctx, path: Path, uri: str) -> Optional[str]:
    """The relative Markdown destination of the one file `uri`, written in the note at `path`, leads to; None when it
    leads to no file, to more than one, to a file outside the workspace or across a wall from the note."""
    check, ws = link_world(ctx)
    try:
        uri = uri.replace(" ", "%20")
        if not check.URI_RE.fullmatch(uri):
            return None            # an address that holds a bracket or a quote is no address the check reads whole
        if {"path", "file"} <= address_keys(uri):
            return None            # it names two files, and Obsidian opens the one of `path`: it stays, and the check reports it
        if address_crosses(ctx, path, uri):
            return None
        hits = wiki_hits(ctx, uri)
        if hits is None:
            refs = [r for r in check.link_references(ws, path, uri, ws.meeting_links) if r[0].startswith("obsidian://")]
            hits = list(dict.fromkeys(h for _, found in refs for h in found)) if len(refs) == 1 else []
        if len(hits) != 1:
            return None
        hit = hits[0]
        if not hit.is_file() or hit.suffix.lower() != ".md" or hit.is_symlink() or ctx.root.resolve() not in hit.resolve().parents:
            return None            # only a plain note: a link to a file that runs, or a picture, is left
        if hit.resolve() != ctx.root.resolve() / hit.relative_to(ctx.root):
            return None            # a folder on the way is a link
        ours, theirs = path.relative_to(ctx.root).as_posix(), hit.relative_to(ctx.root).as_posix()
        if crosses_zone(ctx, ours, theirs) and not shared_page(ctx, ours, theirs):
            return None
        query = urllib.parse.parse_qs(urllib.parse.urlsplit(uri).query)
        value = (query.get("file") or query.get("path") or [""])[0]
        heading = value.split("#", 1)[1] if "#" in value else ""
    except (OSError, ValueError):
        return None
    rel = os.path.relpath(str(hit), str(path.parent)).replace(os.sep, "/")
    return urllib.parse.quote(rel) + ("#" + urllib.parse.quote(heading) if heading else "")


def rewrite_obsidian(line: str, to: Callable[[str], Optional[str]]) -> Tuple[str, int]:
    """`line` with each obsidian:// link `to` can lead to a file written as a Markdown link to it, code spans left
    alone; and how many it rewrote. A link keeps its title, a reference definition gets the destination alone, and a
    bare or angle-bracketed address becomes `[name](destination)`, with the sentence's punctuation after it kept. An
    address that stands inside other markup (an HTML attribute, a destination that is no plain link) stays, and so
    does one whose file name holds a control character or a line break, which no label can hold."""
    count = 0
    ref = OBSIDIAN_REF.match(line)
    if ref:
        dest = to(ref.group(2))
        return (ref.group(1) + dest + (ref.group(3) or "") + ref.group(4), 1) if dest is not None else (line, 0)

    def md(m):
        nonlocal count
        dest = to(m.group(2))
        if dest is None:
            return m.group(0)
        count += 1
        return "[%s](%s%s)" % (m.group(1), dest, m.group(3) or "")

    def bare(m):
        nonlocal count
        before = m.string[:m.start()]
        if INSIDE_MARKUP.search(before) or OPEN_TAG.search(before):
            return m.group(0)
        address, trail = m.group(1), ""
        if not (m.group(0).startswith("<") and m.group(0).endswith(">")):
            end = SENTENCE_END.search(address)
            trail = end.group(0) if end else ""
            address = address[:len(address) - len(trail)]
        dest = to(address) if address else None
        if dest is None and trail:
            dest, trail = to(m.group(1)), ""
        if dest is None:
            return m.group(0)
        name = Path(urllib.parse.unquote(dest.split("#", 1)[0])).stem
        if any(unicodedata.category(c) in ("Cc", "Zl", "Zp") or c in "<>&" for c in name):
            return m.group(0)
        count += 1
        return "[%s](%s)%s" % (name.replace("[", "(").replace("]", ")"), dest, trail)

    parts = CODE_SPAN.split(line)
    for n in range(0, len(parts), 2):
        parts[n] = OBSIDIAN_BARE.sub(bare, OBSIDIAN_MD.sub(md, parts[n]))
    return "".join(parts), count


def frontmatter_end(text: str) -> int:
    """Where the frontmatter ends in `text`, as an offset past its closing line, read as garrick_lib reads it: lines end at
    \\n, \\r\\n or a lone \\r, a byte order mark is no part of the first one, and only `---` or `...` alone closes it. 0 when
    there is none."""
    if LIB._frontmatter_body(text) is None:
        return 0
    start = 1 if text.startswith("\ufeff") else 0
    count = 0
    for m in re.finditer(r"[^\r\n]*(?:\r\n|\r|\n)", text[start:]):
        count += 1
        if count > 1 and m.group(0).rstrip("\r\n") in ("---", "..."):
            return start + m.end()
    return len(text)               # the closing line is the last, with no line end after it


def obsidian_line(text: str, number: int) -> Optional[str]:
    """Line `number` (from 1) of `text`, or None when it is inside a code block or not there."""
    fence = False
    lines = text.split("\n")
    for n, line in enumerate(lines[:number], 1):
        if line.lstrip().startswith(("```", "~~~")):
            fence = not fence
            if n == number:
                return None
    if fence or number > len(lines):
        return None
    end = frontmatter_end(text)
    if end and sum(len(x) + 1 for x in lines[:number - 1]) < end:
        return None                # a value in the frontmatter: the block is data, and a link in it would not read
    line = lines[number - 1]
    if re.match(r"^( {4,}|\t)", line) and not re.match(r"^\s*([-*+]|\d+[.)])\s", line):
        return None                # a code block made by indenting is text, as a fenced one is
    return line


def obsidian_fix(ctx: Ctx, item: Item, path: Path, number: int) -> Optional[dict]:
    """The fix for the links on one line of a note: when at least one leads to exactly one file. None otherwise, so the
    finding stays a question for a person, named by its file and line."""
    if ctx.headless:
        return None        # a rewrite waits for a yes: with nobody watching (the nightly run, the page's Fix) it is only reported
    check, ws = link_world(ctx)
    if check.held_note(ws, path):
        return None
    try:
        line = obsidian_line(read_nofollow(ctx.root, path), number)      # a note that is a link, or in a folder that is one, is left
    except (OSError, Held):
        return None
    if line is None:
        return None
    _, count = rewrite_obsidian(line, lambda uri: obsidian_dest(ctx, path, uri))
    if not count:
        return None
    item.touches = [item.path]
    return {"op": "obsidian-link", "line": number, "links": count}


def still_written(ctx: Ctx, item: Item) -> bool:
    """Does the line a fix rewrote still hold an obsidian:// link outside code, one that leads to no one file?"""
    try:
        line = obsidian_line((ctx.root / item.path).read_text(encoding="utf-8"), item.fix["line"])
    except (OSError, UnicodeDecodeError, KeyError, TypeError):
        return False
    return line is not None and "obsidian://" in CODE_SPAN.sub("", line)


def apply_obsidian_link(ctx: Ctx, item: Item, journal: "Journal") -> str:
    path = ctx.root / item.path
    check, ws = link_world(ctx)
    if check.held_note(ws, path):
        raise Held("a record, an archive or a received file is never rewritten")
    text = read_nofollow(ctx.root, path)
    number = item.fix["line"]
    line = obsidian_line(text, number)
    if line is None:
        raise Held("the link is not there any more")
    new, count = rewrite_obsidian(line, lambda uri: obsidian_dest(ctx, path, uri))
    if not count:
        raise Held("the link does not lead to one file any more")
    lines = text.split("\n")
    lines[number - 1] = new
    journal.write_note(ctx.root, path, text, "\n".join(lines))
    return "line %d: %d link%s now lead%s to the file" % (number, count, "" if count == 1 else "s", "s" if count == 1 else "")


def follow(ctx: Ctx, repo: Path, path: str) -> Optional[str]:
    """Where a renamed file ended up, through every later rename; None when
    nothing is there now."""
    seen = set()
    while path not in seen:
        seen.add(path)
        nxt = [new for old, new in ctx.renames(repo) if old == path]
        if not nxt:
            break
        path = nxt[-1]
    return path if (repo / path).is_file() else None


# Each op: (what it does, in words for the report and the commit, how it is done).
def apply_status(ctx: Ctx, item: Item, journal: "Journal") -> str:
    path = ctx.root / item.path
    text = path.read_text(encoding="utf-8")
    m = re.match(r"(---[^\n]*\n)(.*?)(\n(?:---|\.\.\.))", text, re.S)
    if not m:
        raise Held("its frontmatter does not read")
    head, n = re.subn(r"(?m)^status:[ \t]*.*$", "status: %s" % item.fix["to"], m.group(2), count=1)
    if not n:
        raise Held("it has no status line")
    journal.write(path, text[:m.start(2)] + head + text[m.end(2):])
    return "status %s is now %s" % (item.fix["from"], item.fix["to"])


def apply_list_thread(ctx: Ctx, item: Item, journal: "Journal") -> str:
    hub = ctx.root / item.path
    thread, section = item.fix["thread"], item.fix["section"]
    entry = "- [[%s/Threads/%s/%s|%s]]" % (hub.stem, thread, thread, thread)
    lines = hub.read_text(encoding="utf-8").split("\n")
    start = next((i for i, l in enumerate(lines) if l.strip().lower() == "## " + section.lower()), None)
    if start is None:
        while lines and not lines[-1].strip():
            lines.pop()
        lines += ["", "## " + section, "", entry, ""]
    else:
        end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("#")), len(lines))
        items = [i for i in range(start + 1, end) if lines[i].lstrip().startswith("- ")]
        if items:
            lines.insert(items[-1] + 1, entry)
        else:
            lines[start + 1:start + 1] = ["", entry]
    journal.write(hub, "\n".join(lines))
    return "the hub lists the thread %s under %s" % (thread, section)


def apply_date(ctx: Ctx, item: Item, journal: "Journal") -> str:
    path = ctx.root / item.path
    new = path.with_name(item.fix["to"])
    journal.move(path, new)
    for ref in item.fix["refs"]:
        p = ctx.root / ref
        text = p.read_text(encoding="utf-8")
        journal.write(p, rename_refs(text, path.name, new.name))
    return "%s is now %s" % (path.name, new.name)


def apply_relink(ctx: Ctx, item: Item, journal: "Journal") -> str:
    path = ctx.root / item.path
    target, to = item.fix["target"], item.fix["to"]

    def one(m):
        written = m.group(2)
        bare = written.strip().rstrip("\\").strip()
        if re.sub(r"\.md$", "", bare) != re.sub(r"\.md$", "", target.strip()):
            return m.group(0)
        return m.group(1) + written.replace(bare, to + (".md" if bare.endswith(".md") else ""), 1) + m.group(3)

    text = path.read_text(encoding="utf-8")
    changed = LINK.sub(one, text)
    if changed == text:
        raise Held("the link is not there any more")
    journal.write(path, changed)
    return "[[%s]] now leads to [[%s]]" % (target, to)


def apply_codelink(ctx: Ctx, item: Item, journal: "Journal") -> str:
    path = ctx.root / item.path
    ref = item.fix["ref"]
    text = path.read_text(encoding="utf-8")
    body = len(text) - len(body_text(text))
    ticked = re.compile(r"(?<!`)`%s`(?!`)" % re.escape(ref))
    lines, fence = text[body:].split("\n"), False
    for n, line in enumerate(lines):
        if line.lstrip().startswith(("```", "~~~")):
            fence = not fence
        elif not fence:
            lines[n] = ticked.sub(lambda m: "[[%s]]" % ref, line)
    changed = text[:body] + "\n".join(lines)
    if changed == text:
        raise Held("the path is not written as code there any more")
    journal.write(path, changed)
    return "`%s` is now [[%s]]" % (ref, ref)


def body_text(text: str) -> str:
    """`text` without its frontmatter, as check.py reads a note's body."""
    m = re.match(r"---[^\n]*\n.*?\n(?:---|\.\.\.)[^\n]*(?:\n|$)", text, re.S) if text.startswith("---") else None
    return text[m.end():] if m else text


def apply_parent(ctx: Ctx, item: Item, journal: "Journal") -> str:
    path = ctx.root / item.path
    line = 'parent: "[[%s]]"' % item.fix["thread"]
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---"):
        journal.write(path, "---\n%s\n---\n%s" % (line, text))
    else:
        m = re.match(r"(---[^\n]*\n)(.*?)(\n(?:---|\.\.\.))", text, re.S)
        if not m:
            raise Held("its frontmatter does not read")
        if re.search(r"(?m)^parent:", m.group(2)):
            raise Held("it has a parent line already")
        journal.write(path, text[:m.end(2)] + "\n" + line + text[m.end(2):])
    return "parent is now [[%s]]" % item.fix["thread"]


def apply_history(ctx: Ctx, item: Item, journal: "Journal") -> str:
    import history
    note = ctx.root / item.path
    plan, files, why = history.compute(ctx.root, note, ctx.today)
    if why:
        raise Held(why)
    if not plan.moves:
        raise Held("there is nothing to move any more")
    for path, text in sorted(files.items()):
        journal.write(path, text)
    journal.write(note, plan.new_text)
    return "%d older entries moved to history files, %d words down to %d" % (len(plan.moves), plan.before, plan.after)


def apply_history_parent(ctx: Ctx, item: Item, journal: "Journal") -> str:
    """The one `parent:` line of a history file in the form the first history.py wrote, in the current one (#627). The file is
    read again: one that no longer fits (another note's parent, a `status:`) is held, never rewritten."""
    path = ctx.root / item.path
    note = ctx.root / item.fix["note"]
    text = path.read_text(encoding="utf-8")
    m = re.match(r"\A---\n(.*?)\n---\n", text, re.S)
    old = OLD_PARENT.search(m.group(1)) if m else None
    if (not m or not old or old.group(1) != note.stem or "type: history" not in m.group(1).split("\n")
            or any(l.startswith("status:") for l in m.group(1).split("\n")) or not note.is_file()):
        raise Held("it is not a history file of that note in the older form any more")
    fm = m.group(1).replace(old.group(0), 'parent: "%s"' % item.fix["to"], 1)
    journal.write(path, "---\n" + fm + "\n---\n" + text[m.end():])
    return "its parent link is now in the current form"


def apply_join_papers(ctx: Ctx, item: Item, journal: "Journal") -> str:
    """The Join of scaffold.py, run in the one zone, which makes its own commit through the zone's hook (and puts everything
    back if the hook refuses). The plan is read again first: a name taken since is held, never overwritten. The journal holds
    nothing of it, so `apply` records the commit as the fix's own."""
    import argparse
    import scaffold
    zone_dir, project_dir, moves = join_plan(ctx, item)
    args = argparse.Namespace(zone=zone_dir.name, project=project_dir.name, thread=None, heading=False, join=True,
                              resume_from=None, check=False, json=False, papers=None)
    try:
        scaffold.cmd_layout(ctx.root, args, ctx.today)
    except (scaffold.Refusal, scaffold.GitError) as why:
        raise Held(" ".join(str(why).split()))
    item.fix = dict(item.fix, self_commit=ctx.git(zone_dir, "rev-parse", "--short", "HEAD").stdout.strip())
    return "%d file%s moved from the threads into the project's Sources/ and Deliverables/" % (len(moves), "" if len(moves) == 1 else "s")


OPS: Dict[str, Callable[[Ctx, Item, "Journal"], str]] = {
    "status": apply_status, "list-thread": apply_list_thread, "date": apply_date, "relink": apply_relink,
    "codelink": apply_codelink, "parent": apply_parent, "history": apply_history, "history-parent": apply_history_parent,
    "join-papers": apply_join_papers, "obsidian-link": apply_obsidian_link}
OP_WORDS = {"status": ("status word", "status words"), "list-thread": ("hub list", "hub lists"),
            "date": ("date prefix", "date prefixes"), "relink": ("link", "links"),
            "codelink": ("path made a link", "paths made links"), "parent": ("parent link", "parent links"),
            "history": ("note trimmed", "notes trimmed"), "history-parent": ("history parent link", "history parent links"),
            "join-papers": ("project joined", "projects joined"), "obsidian-link": ("line with links to the file", "lines with links to the file")}


def apply_mechanical(ctx: Ctx, item: Item, journal: "Journal") -> str:
    return OPS[item.fix["op"]](ctx, item, journal)


def say_mechanical(item: Item) -> str:
    f = item.fix or {}
    what = {"status": lambda: "status %s becomes %s" % (f.get("from"), f.get("to")),
            "list-thread": lambda: "add the thread %s under ## %s" % (f.get("thread"), f.get("section")),
            "date": lambda: "rename it %s" % f["to"] if f.get("to") else "put its creation date in front of its name",
            "relink": lambda: "[[%s]] becomes [[%s]]" % (f.get("target"), f.get("to")),
            "codelink": lambda: "`%s` becomes [[%s]]" % (f.get("ref"), f.get("ref")),
            "parent": lambda: 'add parent: "[[%s]]"' % f.get("thread"),
            "history": lambda: "move %s older entries to history files: %s words down to %s"
                               % (f.get("moved"), f.get("before"), f.get("after")),
            "history-parent": lambda: "write its parent link in the current form",
            "join-papers": lambda: "move the thread papers into the project's",
            "obsidian-link": lambda: "line %s: write %s link%s to the file, not to Obsidian"
                                     % (f.get("line"), f.get("links"), "" if f.get("links") == 1 else "s")}.get(f.get("op"))
    line = "%s: %s" % (item.path, item.said or (what() if what else item.message))
    return line + (" (held: %s)" % item.held if item.held and not item.said else "")


register(Kind("mechanical", "Mechanical", 20, claim_mechanical, what="listed, then applied on one yes",
              apply=apply_mechanical, unattended=True, say=say_mechanical))


# ---------------------------------------------------------------------------
# The attribution kind
# ---------------------------------------------------------------------------

def claim_attribution(ctx: Ctx, item: Item) -> bool:
    if item.source != "check":
        return False
    msg, c = item.message, item.check
    name = Path(item.path).stem
    q = None
    if c == "meetings" or (c == "questions" and item.path.startswith("Wikis/Meetings/")):
        if msg.startswith("unfinished: no "):
            q = "Which %s does %s belong to?" % ("zone and parties" if "zone or parties" in msg else msg[15:].split(";")[0], name)
            item.proposal = meeting_zone(ctx, item)
        elif "is not a zone" in msg:
            q = "Which zone is %s?" % name
        elif msg.startswith("`type` is"):
            q = "Is %s a meeting or an email?" % name
        elif "split-with" in msg:
            q = "Are %s and the pages that share its record one conversation filed twice, or a split?" % name
    elif c == "people":
        if msg.startswith("`type` is"):
            q = "Is %s a person page?" % name
    elif c == "context" and "domain" in msg and "no party" in msg:
        q = "Which zone does mail from %s belong to?" % (re.findall(r"`([^`]+)`", msg) or [name])[0]
    elif c in ("projects", "threads") and STATUS_RE.match(msg):
        what = Path(item.path).parent.name if c == "projects" else name
        q = "%s has the status %s; is it active, parked or done?" % (what, STATUS_RE.match(msg).group(2))
    elif c == "projects":
        if "frontmatter `zone` is" in msg:
            q = "The hub of %s names another zone than the one it sits in; which is it?" % Path(item.path).parent.name
        elif "is not listed under `## Finished`" in msg:
            thread = re.search(r"finished thread (.+) is not listed", msg).group(1)
            q = "%s is done; move it under Finished in its hub?" % thread
            item.proposal = "move it under ## Finished"
    elif c == "threads":
        if "status is done but there is no `### Outcome`" in msg:
            q = "%s is marked done with no outcome; what did it deliver, or is it still active?" % name
        elif msg.startswith("`project` is"):
            q = "%s points at another project than the one it sits in; which is it?" % name
    elif c == "todo" and item.fix and item.fix.get("target"):
        q = "Which thread do the actions naming [[%s]] belong to now?" % item.fix["target"]
        item.fix = None
    elif c == "knowledge":
        if msg.startswith("carries "):
            q = "%s carries a zone; is it published reading, or a conversation for Meetings?" % name
        elif "schema" in msg or msg.startswith("`type: "):
            q = "What kind of page is %s?" % name
    elif c == "sources" and "no finished page in Meetings" in msg:
        q = "%s came by mail that is not filed yet; file the mail as a conversation first?" % Path(item.path).name
    if q is None:
        return False
    item.question = q
    return True


def meeting_zone(ctx: Ctx, item: Item) -> str:
    """The zone every party on a page's `parties:` index belongs to, when they all agree."""
    try:
        fm = parse_frontmatter_text((ctx.root / item.path).read_text(encoding="utf-8"))
    except OSError:
        return ""
    if fm.get("zone"):
        return ""
    tags = fm.get("parties") or []
    tags = [str(t).strip().strip("`") for t in (tags if isinstance(tags, list) else [tags])]
    zones = {ctx.context["parties"].get(t, {}).get("zone") for t in tags}
    return "zone %s, from its parties" % zones.pop() if tags and len(zones) == 1 and None not in zones and "" not in zones else ""


def say_attribution(item: Item) -> str:
    return "%s: %s%s" % (item.path, item.question, " Proposed: %s." % item.proposal if item.proposal else "")


register(Kind("attribution", "Attribution and category", 30, claim_attribution,
              what="proposed and asked, one line each", say=say_attribution))


# ---------------------------------------------------------------------------
# The correction kind: correct.py's, called from here
# ---------------------------------------------------------------------------
#
# No check finds a wrong value: a person says the right one. So a correction
# is never gathered and never claimed. It enters on the `correct` verb, with
# the two values the user gave, and becomes one finding: every live copy
# `correct.find_hits` finds. On the yes, `correct.apply` writes them and
# commits once per repository. Nurture adds only what it adds to every kind:
# a scope's walls, the files another session has changes in, and the report.
# A copy across a wall from the scope, or whose parties cannot be told, is
# left out without a trace: the run says the rule's sentence, WALL_REFUSAL,
# once, and nothing of its file, its party or how many there were.
# The kind has no `apply` for the registry's machine, which holds a fix whose
# files span two repositories or none; a correction usually does, since the
# copies of one value sit in a zone, a wiki and a memory kept outside both. So
# `fix --yes` and `nightly` never apply one.

LINK_HEAD = re.compile(r"\[\[([^\]|#/\n]+)")


def zone_at(ctx: Ctx, rel: str) -> Optional[str]:
    """The zone a path belongs to: its folder under `Zones/`, or a Meetings page's `zone:`; None for what no zone owns
    (System, Knowledge, the root)."""
    return zone_of(ctx.root, ctx.root / rel)


def hit_zones(ctx: Ctx, hit) -> Optional[set]:
    """The zones one of correct's hits is written for, None entries left out; None when it cannot be told, as for a
    raw record no page rests on."""
    rel = ctx.rel(hit.path)
    if hit.kind in ("memory", "context"):
        return set()                      # the user's own, across the workspace
    if hit.kind == "raw":
        return {zone_at(ctx, ctx.rel(p)) for p in hit.pages} - {None} if hit.pages else None
    return {zone_at(ctx, rel)} - {None}


def inside(rel: str, scopes: List[str]) -> bool:
    return any(rel == s or rel.startswith(s.rstrip("/") + "/") for s in scopes)


def sort_hits(ctx: Ctx, hits: list, scopes: List[str]) -> Tuple[list, List[Item], bool]:
    """correct's hits, sorted for this run: those to apply; a held finding for
    each one in a file another session has changes in; and whether any was
    left out, in a walled zone other than the scope's or in a Meetings page
    with no zone. What was left out is not kept, so nothing can say it."""
    ours = {zone_at(ctx, s) for s in scopes} - {None}
    go, held, withheld = [], [], False
    state: Dict[Path, Optional[set]] = {}
    for hit in hits:
        rel = ctx.rel(hit.path)
        if scopes and not inside(rel, scopes):
            theirs = hit_zones(ctx, hit)
            # A copy in a zone that is not the scope's is left alone unless that zone is open: the zone is the wall.
            if theirs is None or any(not may_flow(ctx.context, z, next(iter(ours), None)) and z not in ours for z in theirs):
                withheld = True
                continue
        files = [hit.path] if hit.kind != "raw" else list(hit.pages)
        why = ""
        for f in files:
            repo = hit.repo if f == hit.path else correct.repo_of(f)
            if repo is None:
                continue                  # a memory outside any repository: changed, reported not committed
            if repo not in state:
                state[repo] = dirty(ctx, repo)
            try:
                r = f.resolve().relative_to(repo).as_posix()
            except ValueError:
                continue
            if state[repo] is None:
                why = "its repository is mid-merge or could not be read"
            elif r in state[repo] or r not in ctx.tracked(repo):
                why = "%s has changes not committed, or is not committed at all" % f.name
            elif busy(ctx, f.parent):
                why = "a session is mid-turn there"
            if why:
                break
        if why:
            held.append(Item("correct", "correction", rel, "holds the value being corrected", kind="correction",
                             held=why))
            continue
        go.append(hit)
    return go, held, withheld


def correction_item(ctx: Ctx, old: str, new: str, go: list, path: str = "") -> Item:
    live = [h for h in go if h.kind != "raw"]
    pages = sorted({ctx.rel(p) for h in go if h.kind == "raw" for p in h.pages})
    item = Item("correct", "correction", path or (ctx.rel(live[0].path) if live else ""),
                "%s to %s" % (old, new), kind="correction")
    item.where = [ctx.rel(h.path) for h in go]
    item.touches = [ctx.rel(h.path) for h in live] + pages
    item.fix = {"op": "correct", "old": old, "new": new, "files": [ctx.rel(h.path) for h in live],
                "raw": [ctx.rel(h.path) for h in go if h.kind == "raw"], "superseded": pages}
    return item


def say_correction(item: Item) -> str:
    f = item.fix or {}
    if f.get("op") != "correct":
        return "%s: %s%s" % (item.path, item.message, " (held: %s)" % item.held if item.held else "")
    files = f.get("files", [])
    line = 'Correct "%s" to "%s": %s' % (f["old"], f["new"], plural(len(files), "file") if files else "no live file")
    if files:
        line += " (%s)" % ", ".join(files)
    if f.get("raw"):
        them = "them" if len(f["raw"]) > 1 else "it"
        line += "; %s kept as %s, %s" % (plural(len(f["raw"]), "raw record"), "they are" if them == "them" else "it is",
                                         "the pages resting on %s marked corrected or superseded" % them if f.get("superseded")
                                         else "no page rests on %s" % them)
    if item.said:
        line += "; %s" % item.said
    return line


register(Kind("correction", "Corrections", 25, lambda ctx, item: False,
              what="every live copy of a wrong value, as one finding, corrected on one yes", say=say_correction))


def run_correction(ctx: Ctx, scopes: List[str], old: str, new: str, yes: bool, why: str = "",
                   leave: Optional[List[str]] = None, path: str = "", commit: bool = True, watch=None,
                   only=None, rebuild: bool = True) -> dict:
    """A correction the user gave, as one finding: listed, and on `yes`
    applied by correct.py, which commits once per repository. Recorded in the
    day's report: what it fixed, the yes, and what a wall or another
    session's changes held back.

    `commit=False` is for a caller that commits the files itself, with other
    changes (the Questions panel's save): `watch(path)` is called with every
    file about to be written, before it is, so the caller can put it back,
    the Meetings index correct.py rebuilds included; nothing is recorded
    here, and `record_correction` records it once the caller has committed.
    `only(hit)` keeps the copies a caller may change (the panel: Meetings wiki
    pages on the near side of its view); the others are left alone and not
    said. `rebuild=False` leaves the Meetings index to the caller."""
    if not new or not new.strip():
        raise ValueError("Say what it should be: --new cannot be empty.")
    if old == new:
        raise ValueError("The old value and the new one are the same; nothing to correct.")
    hits = correct.find_hits(ctx.root, old, new)
    left_out = {(ctx.root / Path(p).expanduser()).resolve() for p in leave or []}
    hits = [h for h in hits if h.path.resolve() not in left_out]
    go, held, withheld = sort_hits(ctx, hits, scopes)
    if only is not None:
        go = [h for h in go if only(h)]
    item = correction_item(ctx, old, new, go, path)
    out = {"old": old, "new": new, "item": item, "hits": correct.listing(go, ctx.root), "held": held, "done": None,
           "wall": WALL_REFUSAL if withheld else "", "go": go}
    if not commit:
        if yes and go:
            if watch:
                for h in go:
                    for f in ([h.path] if h.kind != "raw" else list(h.pages)):
                        watch(f)
            out["done"] = correct.apply(ctx.root, old, new, go, why=why, today=ctx.today.isoformat(), commit=False,
                                        rebuild=rebuild)
        return out
    rec = read_record(ctx)
    rec["runs"].append({"at": datetime.datetime.now().strftime("%H:%M"), "scope": scope_key(scopes),
                        "headless": ctx.headless})
    key = scope_key(scopes)
    leftover = list(held)
    if yes and go:
        done = correct.apply(ctx.root, old, new, go, why=why, today=ctx.today.isoformat(),
                             verify=lambda repo, paths: walls_refusal(ctx, repo, paths))
        out["done"] = done
        leftover += record_correction(ctx, rec, item, old, new, why, done)
    elif go:
        leftover.insert(0, item)
    mine = 'Correct "%s" to "%s"' % (old, new)
    now = [stored(i) for i in leftover]
    rec["left"][key] = [i for i in rec["left"].get(key, []) if not i.get("line", "").startswith(mine) and i not in now] + now
    settle(ctx, rec, lambda s: s.get("line", "").startswith(mine) or s in now, now)
    out["report"] = write_report(ctx, rec)
    return out


def record_correction(ctx: Ctx, rec: dict, item: Item, old: str, new: str, why: str, done) -> List[Item]:
    """What a correction that was applied adds to the day's record: the line of
    each commit, the files changed and not committed, and the yes. `done` is
    correct.py's Applied, or anything with its commits, changed, uncommitted,
    refused and superseded. Returns the findings a refused commit leaves."""
    item.said = "%s in %s" % (plural(len(done.commits), "commit"), ", ".join(r for r, _ in done.commits)) \
        if done.commits else "nothing committed"
    for repo, sha in done.commits:
        here = [c for c in done.changed if repo == "." or c.startswith(repo + "/")]
        if repo == ".":
            here = [c for c in here if not any(c.startswith(r + "/") for r, _ in done.commits if r != ".")]
        rec["fixed"].append({"line": '"%s" is now "%s" in %s' % (old, new, ", ".join(here)), "path": item.path,
                             "commit": sha, "repo": repo_label(ctx, ctx.root / repo)})
    for p, reason in done.uncommitted:
        rec["fixed"].append({"line": '"%s" is now "%s" in %s, %s' % (old, new, p, reason), "path": p,
                             "commit": "not committed", "repo": "none"})
    left = []
    for repo, reason in done.refused:
        left.append(Item("correct", "correction", repo, "the commit was refused: %s; its files were put back "
                         "as they were" % reason, kind="correction"))
    rec["answered"].append({"path": item.path, "asked": "Correct \"%s\" to \"%s\" in %s?"
                            % (old, new, plural(len(item.fix["files"]), "file")),
                            "answer": "yes" + (", %s" % why.strip() if why.strip() else "")})
    return left


# ---------------------------------------------------------------------------
# The judgment kind: everything no other kind claims
# ---------------------------------------------------------------------------

def say_judgment(item: Item) -> str:
    return "%s: %s%s" % (item.path, item.message, " (held: %s)" % item.held if item.held else "")


register(Kind("judgment", "Judgment", 1000, lambda ctx, item: True, what="reported, with the page to open",
              say=say_judgment))


# ---------------------------------------------------------------------------
# Behind the share: low urgency, after everything else
# ---------------------------------------------------------------------------
#
# A `share` row says colleagues edit the file on the share, so the copy here
# is a snapshot, and it falls behind on every save there. That is what the
# ledger predicts, not drift. Ranked after judgment, it claims nothing: the
# drift source names it on the finding.

register(Kind(BEHIND, "Behind the share", 1100, lambda ctx, item: False,
              what="the shared copy is the one that counts, so nothing to fix", quiet=True, say=say_judgment))


# ---------------------------------------------------------------------------
# Fading: what graded oblivion would move, worked out and never applied here
# ---------------------------------------------------------------------------
#
# What would fade is no check's finding: fade.py works it out from each
# wiki's pages, by age, kind and use. It is gathered as one finding a wiki,
# with its counts, and has no `apply`: a fade moves pages, and only a
# person's yes on a written proposal moves one ("fade the meetings"), so
# neither `fix --yes` nor the nightly run ever does. It is quiet, kept out of
# what the morning line says waits, which gives it a line of its own,
# fade_line(), once a wiki's count reaches the setting's minimum.

import fade  # noqa: E402


def gather_fade(ctx: Ctx) -> List[Item]:
    try:
        found = fade.counts(ctx.root, today=ctx.today)
    except Exception as exc:       # a fade that cannot be worked out must not stop the rest of the run
        ctx.failed.append("fade.py: %s" % type(exc).__name__)
        return []
    out = []
    for wiki, n in found.items():
        said = fade.would_say(wiki, n)
        if said:
            # `fix` carries the counts the digest line needs; there is nothing here to apply.
            out.append(Item("fade", "fade", "Wikis/%s/wiki" % wiki, said, "Pages in %s could fade" % wiki,
                            kind="fade", fix=dict(n, wiki=wiki)))
    return out


def fade_line(ctx: Ctx, items: List[Item]) -> str:
    """The morning's line about fading: each wiki whose count of pages that
    would move reaches the setting's minimum, with what to say. Empty when
    the nightly line is switched off or nothing reaches it."""
    nightly = fade.settings(ctx.root)["nightly"]
    if not nightly["on"]:
        return ""
    said = [i.message for i in items if i.kind == "fade" and i.fix
            and i.fix.get("to_dormant", 0) + i.fix.get("to_archive", 0) + i.fix.get("to_wake", 0) >= max(1, nightly["min"])]
    return " ".join(said)


register(Kind("fade", "Fading", 1200, lambda ctx, item: False, gather=gather_fade, quiet=True,
              what="proposed by \"fade the meetings\" or \"fade the library\"; nothing moves without a yes",
              say=lambda item: "%s: %s" % (item.path, item.message)))

# A kind in a module of its own is imported here, after the four, so it can
# call register() and take its rank among them.


# ---------------------------------------------------------------------------
# The parked pointer kind (#664)
# ---------------------------------------------------------------------------
#
# The memory index is loaded whole by every session. The pointer of a thread that is parked or done, and still in it,
# has one right place: `parked/` in the same memory folder, which is what parking does. The fix is that move, through
# garrick_lib's own, so nothing is deleted (only finishing a thread deletes its pointer, and it does that itself). The
# memory folder is outside the workspace and outside every repository: the fix is not committed, and `apply()` runs
# a fix marked `outside` on its own, with no journal. A long line is a judgment finding of check.py's, not this kind's.

def gather_parked_pointers(ctx: Ctx) -> List[Item]:
    from garrick_lib import memory_folders, memory_index_report, memory_pointers
    out = []
    from garrick_lib import memory_folder_ok
    for folder in memory_folders(ctx.root):
        report = memory_index_report(ctx.root, folder) if folder.is_dir() and memory_folder_ok(ctx.root, folder) else {}
        by_name = {p["file"]: p for p in memory_pointers(ctx.root, folder)} if report else {}
        for file, status in (report or {}).get("leaving", []):
            if file in by_name:
                item = Item("memory", "parked-pointer", ctx.rel(folder / file),
                            "the pointer of a thread that is %s is still in the memory index" % status,
                            "A pointer of a parked thread is in the memory index", kind="parked-pointer")
                item.fix = {"op": "memory-pointer", "folder": str(folder), "file": file, "outside": True}
                out.append(item)
    return out


def apply_parked_pointer(ctx: Ctx, item: Item, journal: "Journal") -> str:
    from garrick_lib import memory_move_out, memory_pointers
    folder = Path(item.fix["folder"])
    found = [p for p in memory_pointers(ctx.root, folder) if p["file"] == item.fix["file"]]
    if len(found) != 1:
        raise Held("the pointer is not in the index as one line any more")
    why = memory_move_out(folder, found[0])
    if why == "unsafe":
        raise Held("the memory index or parked/ is a link, so nothing was moved")
    if why:
        raise Held("a file of that name is already in parked/")
    return "its pointer is in parked/ and its line is out of the memory index"


register(Kind("parked-pointer", "Parked pointers", 22, lambda ctx, item: False, gather=gather_parked_pointers,
              apply=apply_parked_pointer, unattended=False,
              what="moved to parked/ on one yes, as parking does; nothing is deleted",
              say=lambda item: "%s: %s" % (Path(item.path).name, item.message)))


# ---------------------------------------------------------------------------
# Applying: the journal, the safety checks, one commit per repository
# ---------------------------------------------------------------------------

class Journal:
    """Every change a run makes, so a fix whose commit was refused can be put
    back exactly as it was."""

    def __init__(self):
        self.steps: List[Tuple[str, Path, object]] = []
        self.stuck: List[Path] = []          # notes a rollback could not put back: they keep what the run wrote

    def write(self, path: Path, text: str) -> None:
        self.steps.append(("write", path, path.read_bytes() if path.exists() else None))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def write_note(self, root: Path, path: Path, expect: str, text: str) -> None:
        """Write `text` over the note at `path`, which still holds `expect`, opened without following a link at any
        part of its path below `root`. The note's bytes are kept for a rollback the same way."""
        before = write_nofollow(root, path, expect, text)
        self.steps.append(("note", path, (root, before)))

    def move(self, old: Path, new: Path) -> None:
        if new.exists():
            raise Held("%s is there already" % new.name)
        os.rename(str(old), str(new))
        self.steps.append(("move", new, old))

    def mark(self) -> int:
        return len(self.steps)

    def rollback(self, to: int = 0) -> None:
        while len(self.steps) > to:
            what, path, before = self.steps.pop()
            if what == "note":
                try:
                    write_nofollow(before[0], path, None, before[1].decode("utf-8"))
                except (Held, UnicodeDecodeError):
                    self.stuck.append(path)              # swapped for a link since: put nothing back through it, and say so
            elif what == "write":
                if before is None:
                    path.unlink()
                    if path.parent.name == "history":
                        try:
                            path.parent.rmdir()          # the folder a history file made, if nothing else is in it
                        except OSError:
                            pass
                else:
                    path.write_bytes(before)
            else:
                os.rename(str(path), str(before))


def open_nofollow(root: Path, path: Path, flags: int) -> int:
    """A file descriptor for the file at `path`, below `root`, opened without following a link at any part of the path
    between `root` and the file: each folder is opened from the one before it, and the file itself with O_NOFOLLOW, so
    a link swapped in after a check is not followed either. Held when there is a link, or the system cannot do this."""
    folder, name = folder_nofollow(root, path)
    try:
        return os.open(name, flags | os.O_NOFOLLOW, dir_fd=folder)
    except OSError:
        raise Held("a note that is a link, or is in a folder that is one, is never rewritten")
    finally:
        os.close(folder)


def folder_nofollow(root: Path, path: Path) -> Tuple[int, str]:
    """A descriptor for the folder that holds `path`, below `root`, opened as `open_nofollow` opens it, and the file's name."""
    if not (hasattr(os, "O_NOFOLLOW") and hasattr(os, "O_DIRECTORY") and os.open in os.supports_dir_fd):
        raise Held("this system cannot open a note without following a link")
    try:
        parts = path.relative_to(root).parts
    except ValueError:
        raise Held("the note is not inside the workspace")
    if not parts or any(p in ("", ".", "..") for p in parts):
        raise Held("the note is not inside the workspace")
    fd = os.open(str(root), os.O_RDONLY | os.O_DIRECTORY)
    try:
        for part in parts[:-1]:
            nxt = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = nxt
    except OSError:
        os.close(fd)
        raise Held("a note that is a link, or is in a folder that is one, is never rewritten")
    return fd, parts[-1]


def read_nofollow(root: Path, path: Path) -> str:
    """The text of the plain file at `path`, read as `open_nofollow` opens it."""
    fd = open_nofollow(root, path, os.O_RDONLY)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            raise Held("the note is not a plain file")
        if info.st_nlink != 1:
            raise Held("the note is a hard link: another name holds the same file")
        with os.fdopen(fd, "rb", closefd=False) as f:
            return f.read().decode("utf-8")
    except UnicodeDecodeError:
        raise Held("the note is not text")
    finally:
        os.close(fd)


def write_nofollow(root: Path, path: Path, expect: Optional[str], text: str) -> bytes:
    """Replace the plain file at `path` with `text`, opened as `open_nofollow` opens it, and give back the bytes it
    held. With `expect`, the file must still hold exactly that text, else Held: the note changed since it was read.
    The new text is written beside the page and takes its place only when it is whole, so a full disk leaves the page
    as it was (an OSError), never cut short."""
    fd = open_nofollow(root, path, os.O_RDWR)          # it must be writable: a page set read-only is left alone
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            raise Held("the note is not a plain file")
        if info.st_nlink != 1:
            raise Held("the note is a hard link: another name holds the same file")
        with os.fdopen(fd, "rb", closefd=False) as f:
            before = f.read()
        if expect is not None and before != expect.encode("utf-8"):
            raise Held("the note changed while it was being rewritten")
        _take_place(root, path, info, text.encode("utf-8"))
        return before
    finally:
        os.close(fd)


def _take_place(root: Path, path: Path, info: os.stat_result, data: bytes) -> None:
    """Write `data` to a new file beside the page, with the page's permissions, and rename it over the page if the page
    is still the file that was read. Nothing of the page changes before the rename."""
    folder, name = folder_nofollow(root, path)
    temp = ".%s.%d.garrick-new" % (name[:100], os.getpid())
    try:
        fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=folder)
        try:
            with os.fdopen(fd, "wb", closefd=False) as f:
                f.write(data)
                f.flush()
                os.fsync(fd)
            os.fchmod(fd, stat.S_IMODE(info.st_mode))
        finally:
            os.close(fd)
        now = os.stat(name, dir_fd=folder, follow_symlinks=False)
        if (now.st_dev, now.st_ino, now.st_size, now.st_mtime_ns, now.st_nlink) != (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, 1):
            raise Held("the note changed while it was being rewritten")
        os.rename(temp, name, src_dir_fd=folder, dst_dir_fd=folder)
    finally:
        try:
            os.unlink(temp, dir_fd=folder)          # gone already after the rename
        except OSError:
            pass
        os.close(folder)


def busy(ctx: Ctx, folder: Path) -> bool:
    """Whether a cmux tab is mid-turn in the folder, as scaffold.py asks."""
    try:
        from scaffold import mid_turn
        return mid_turn(ctx.root, folder)
    except Exception:
        return False


def dirty(ctx: Ctx, repo: Path) -> Optional[set]:
    """The paths, from the repository's top, that git reports as changed or
    untracked; None when the repository is mid-merge or cannot be read."""
    gitdir = repo / ".git"
    if any((gitdir / m).exists() for m in ("MERGE_HEAD", "rebase-merge", "rebase-apply", "CHERRY_PICK_HEAD")):
        return None
    r = ctx.git(repo, "status", "--porcelain", "-z", "--untracked-files=all")
    if r.returncode != 0:
        return None
    out, parts = set(), r.stdout.split("\0")
    i = 0
    while i < len(parts):
        entry = parts[i]
        if len(entry) > 3:
            out.add(entry[3:])
            if entry[0] in "RC":
                i += 1
                out.add(parts[i])
        i += 1
    return out


def hold_unsafe(ctx: Ctx, items: List[Item]) -> Dict[Path, List[Item]]:
    """Each fix that may go ahead, by its repository. A fix is held when no
    repository holds its files, or they span two, or any of them has changes
    not committed or is not tracked, since a commit of it would carry someone
    else's work; or a session is mid-turn in its folder."""
    by_repo: Dict[Path, List[Item]] = {}
    state: Dict[Path, Optional[set]] = {}
    for item in items:
        paths = [ctx.root / p for p in (item.touches or [item.path])]
        repos = {ctx.repo_of(p) for p in paths}
        if None in repos or len(repos) != 1:
            item.held = "no one repository holds its files, so it could not be undone" if None in repos \
                else "its files are in two repositories"
            continue
        repo = repos.pop()
        if repo not in state:
            state[repo] = dirty(ctx, repo)
        if state[repo] is None:
            item.held = "its repository is mid-merge or could not be read"
            continue
        tracked = ctx.tracked(repo)
        bad = []
        for p in paths:
            r = p.relative_to(repo).as_posix()
            if p.is_dir():
                inside = [t for t in tracked if t.startswith(r + "/")]
                if not inside or any(d == r or d.startswith(r + "/") for d in state[repo]):
                    bad.append(p.name)
            elif p.exists() and (r not in tracked or r in state[repo]):
                bad.append(p.name)
        if bad:
            item.held = "%s has changes not committed, or is not committed at all" % ", ".join(bad)
            continue
        if busy(ctx, (ctx.root / item.path).parent):
            item.held = "a session is mid-turn there"
            continue
        by_repo.setdefault(repo, []).append(item)
    return by_repo


def apply(ctx: Ctx, items: List[Item], verify: Optional[Callable[[Path, List[str]], str]] = None, only: str = "") -> dict:
    """Apply every fix of an applying kind among `items`, one commit per
    repository, of the files the fixes changed and nothing else. In a run
    with nobody watching, only the kinds registered as unattended, and of
    those no op in ATTENDED_OPS. Before each commit the walls check runs
    on the change as staged (walls_refusal, or `verify(repo, paths)` in its place), since
    a repository may have no hook, `Wikis/` above all: a refusal is put back
    as a refused commit is. What is committed is these paths as the check
    read them, staged: a file changed again on disk since is refused, and
    what another session has staged stays staged (#330). With `only`, just the fixes of that op."""
    verify = verify or (lambda repo, paths: walls_refusal(ctx, repo, paths))
    wanted = [i for i in items if i.kind in KINDS and KINDS[i.kind].apply and i.fix
              and (not ctx.headless or (KINDS[i.kind].unattended and i.fix.get("op") not in ATTENDED_OPS))
              and (not only or i.fix.get("op") == only)]
    seen, unique = set(), []
    for i in wanted:
        key = (i.kind, i.path, json.dumps(i.fix, sort_keys=True))
        if key not in seen:
            seen.add(key)
            unique.append(i)
    done = {"fixed": [], "held": [], "commits": [], "refused": []}
    for item in [i for i in unique if (i.fix or {}).get("outside")]:     # a fix outside every repository: made, not committed
        unique.remove(item)
        try:
            item.said = KINDS[item.kind].apply(ctx, item, Journal())
            done["fixed"].append(item)
        except (Held, OSError, KeyError) as why:
            item.held = str(why) if isinstance(why, Held) else "%s: %s" % (type(why).__name__, why)
            done["held"].append(item)
    by_repo = hold_unsafe(ctx, unique)
    done["held"] += [i for i in unique if i.held]
    journal = Journal()
    for repo, group in sorted(by_repo.items()):
        start = journal.mark()
        applied = []
        for item in sorted(group, key=lambda i: (i.fix or {}).get("op") != "join-papers"):   # the Join first: it commits for itself
            mark = journal.mark()
            try:
                item.said = KINDS[item.kind].apply(ctx, item, journal)
                applied.append(item)
            except (Held, OSError, KeyError) as why:
                journal.rollback(mark)
                item.held = str(why) if isinstance(why, Held) else "%s: %s" % (type(why).__name__, why)
                done["held"].append(item)
        for item in [i for i in applied if i.fix.get("self_commit")]:
            applied.remove(item)
            sha = item.fix["self_commit"]
            done["commits"].append({"repo": ctx.rel(repo) or ".", "commit": sha, "paths": sorted(item.touches),
                                    "message": ctx.git(repo, "log", "-1", "--format=%s", sha).stdout.strip()})
            item.fix = dict(item.fix, commit=sha)
            done["fixed"].append(item)
        if not applied:
            continue
        paths = sorted({(ctx.root / t).relative_to(repo).as_posix() for i in applied for t in (i.touches or [i.path])})
        paths = [p for p in paths if (repo / p).exists() or known(ctx, repo, p)]   # a path moved away: git has it
        message = commit_message(ctx, repo, applied)
        add = ctx.git(repo, "add", "-A", "--", *paths)
        c = add
        if add.returncode == 0:
            said = verify(repo, paths)
            if not said and ctx.git(repo, "diff", "--quiet", "--", *paths).returncode:
                said = "a file changed again after the walls check read it, so nothing was committed"
            # These paths as staged, which is what the check read, and nothing another session has staged.
            c = subprocess.CompletedProcess([], 1, "", said) if said else \
                ctx.git(repo, "commit", "-q", "-m", message, "--", *paths)
        if c.returncode != 0:
            ctx.git(repo, "reset", "-q", "--", *paths)
            stuck_before = len(journal.stuck)
            journal.rollback(start)
            stuck = sorted({ctx.rel(p) or p.name for p in journal.stuck[stuck_before:]})
            why = (c.stderr or c.stdout).strip().splitlines()
            reason = "the commit was refused: %s" % (why[-1] if why else "git said no more")
            if stuck:
                reason += "; %s could not be put back" % ", ".join(stuck)
            for item in applied:
                item.held, item.said = reason, ""
            done["held"] += applied
            done["refused"].append(dict({"repo": ctx.rel(repo) or ".", "why": reason}, **({"stuck": stuck} if stuck else {})))
            continue
        sha = ctx.git(repo, "rev-parse", "--short", "HEAD").stdout.strip()
        done["commits"].append({"repo": ctx.rel(repo) or ".", "commit": sha, "paths": paths, "message": message})
        for item in applied:
            item.fix = dict(item.fix, commit=sha)
            done["fixed"].append(item)
    return done


def known(ctx: Ctx, repo: Path, rel: str) -> bool:
    """Whether git tracks the path, or a file under it."""
    return any(t == rel or t.startswith(rel + "/") for t in ctx.tracked(repo))


def repo_label(ctx: Ctx, repo: Path) -> str:
    r = ctx.rel(repo)
    return r.split("/", 1)[1] if r.startswith("Zones/") else (r or "Workspace")


def counted(items: List[Item]) -> str:
    counts: Dict[str, int] = {}
    for i in items:
        op = (i.fix or {}).get("op", i.kind)
        counts[op] = counts.get(op, 0) + 1
    return ", ".join("%d %s" % (n, OP_WORDS.get(op, (op, op))[0 if n == 1 else 1]) for op, n in sorted(counts.items()))


def commit_message(ctx: Ctx, repo: Path, applied: List[Item]) -> str:
    head = "%s: context nurtured; %s" % (repo_label(ctx, repo), counted(applied))
    return head + "\n\n" + "\n".join("- %s" % i.line() for i in applied)


# ---------------------------------------------------------------------------
# The report
# ---------------------------------------------------------------------------

def record_path(ctx: Ctx) -> Path:
    return ctx.root.joinpath(*REPORTS) / ("%s.json" % ctx.today.isoformat())


def read_record(ctx: Ctx) -> dict:
    try:
        rec = json.loads(record_path(ctx).read_text(encoding="utf-8"))
        if isinstance(rec, dict):
            return rec
    except (OSError, ValueError):
        pass
    return {"date": ctx.today.isoformat(), "runs": [], "fixed": [], "answered": [], "left": {}}


def scope_key(scopes: List[str]) -> str:
    return ", ".join(scopes) if scopes else "the workspace"


def write_report(ctx: Ctx, rec: dict) -> Path:
    folder = ctx.root.joinpath(*REPORTS)
    folder.mkdir(parents=True, exist_ok=True)
    target = record_path(ctx)
    fd, tmp = tempfile.mkstemp(dir=str(target.parent), prefix=target.name + ".")      # its own: two runs at once share none
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(json.dumps(rec, indent=1, ensure_ascii=False) + "\n")
        os.replace(tmp, str(target))
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise
    md = folder / ("%s.md" % ctx.today.isoformat())
    md.write_text(render(rec), encoding="utf-8")
    return md


def render(rec: dict) -> str:
    out = ["# Context nurture, %s" % rec["date"], ""]
    runs = rec.get("runs", [])
    if runs:
        out += ["Runs: %s." % "; ".join("%s, %s%s" % (r["at"], r["scope"], ", nobody watching" if r.get("headless") else "")
                                         for r in runs), ""]
    debt = rec.get("debt")
    if isinstance(debt, dict) and "total" in debt:
        parts = ", ".join("%s %s" % (k, v) for k, v in sorted((debt.get("kinds") or {}).items(),
                                                                                key=lambda kv: -kv[1]))
        out += ["Context debt: %s%s%s." % (debt["total"], " (%s)" % parts if parts else "",
                                           "" if debt.get("whole") else ", in what the runs so far have seen"), ""]
    out += ["## Fixed", ""]
    out += ["- %s (%s, %s)" % (f["line"], f["repo"], f["commit"]) for f in rec.get("fixed", [])] or ["Nothing."]
    out += ["", "## Asked and answered", ""]
    out += ["- %s: %s Answer: %s." % (a["path"], a["asked"], a["answer"]) for a in rec.get("answered", [])] or ["Nothing."]
    out += ["", "## Left", ""]
    left = rec.get("left", {})
    if not any(left.values()):
        out.append("Nothing.")
    for scope, items in left.items():
        out += ["### %s" % (scope[:1].upper() + scope[1:]), ""]
        if not items:
            out += ["Nothing.", ""]
            continue
        for kind in ranked():
            mine = [i for i in items if i["kind"] == kind.name]
            if mine:
                out += ["%s, %d: %s." % (kind.title, len(mine), kind.what), ""]
                out += ["- %s" % i["line"] for i in mine] + [""]
        other = [i for i in items if i["kind"] not in KINDS]
        out += ["- %s" % i["line"] for i in other] + ([""] if other else [])
    if rec.get("failed"):
        out += ["", "## Not run", ""] + ["- %s" % f for f in rec["failed"]]
    return "\n".join(out).rstrip() + "\n"


def stored(item: Item) -> dict:
    d = {"kind": item.kind, "path": item.path, "line": item.line()}
    if item.kind != "wall":
        d["check"] = item.check
    return d


def carry_holds(ctx: Ctx, rec: dict, left: List[dict]) -> None:
    """A run that applies nothing (a list, a fix without --yes, a Checks card build) did not try a history move, so it must not
    end the held state an earlier run of the day wrote: the held line of the same path is carried over (#661)."""
    before = rec["standing"] if isinstance(rec.get("standing"), list) else []      # today's own lines only: an earlier day is no night held today
    held = {f.get("path"): f.get("line") for f in before if isinstance(f, dict) and held_history_line(f)}
    for f in left:
        old = held.get(f.get("path"))
        if old and f.get("kind") == "mechanical" and f.get("check") in ("projects", "threads") and "(held:" not in str(f.get("line")):
            f["line"] = old


def record_run(ctx: Ctx, scopes: List[str], items: List[Item], done: Optional[dict] = None) -> Path:
    rec = read_record(ctx)
    rec["runs"].append({"at": datetime.datetime.now().strftime("%H:%M"), "scope": scope_key(scopes),
                        "headless": ctx.headless})
    fixed = done["fixed"] if done else []
    for item in fixed:
        rec["fixed"].append({"line": item.line(), "path": item.path, "commit": item.fix.get("commit", ""),
                             "repo": repo_label(ctx, ctx.repo_of(ctx.root / item.path) or ctx.root)})
    fixed_ids = {id(i) for i in fixed}
    left = [stored(i) for i in items if id(i) not in fixed_ids]
    if done is None:
        carry_holds(ctx, rec, left)
    rec["left"][scope_key(scopes)] = left
    rec["failed"] = sorted(set(ctx.failed))        # the last run's: a source that runs again is not left named
    settle(ctx, rec, lambda s: in_scope(Item("", "", s["path"], ""), scopes), left,
           ran=covered(ctx.root, scopes), everything=not scopes)
    return write_report(ctx, rec)


# ---------------------------------------------------------------------------
# Context debt
# ---------------------------------------------------------------------------
#
# Every finding left after a run weighs by its kind, and the sum is the
# workspace's context debt: a wall most, then what decides where material
# may be used, then the rest. A mechanical finding counts only while it is
# not fixed, which a fix run settles before the sum is made; a copy behind
# the share, and a page that would fade, weigh nothing. The weights were set
# on a working workspace's runs; `nurture-weights` and `nurture-threshold` in
# System/garrick-checks.json change them, a kind at a time.
#
# The day's record keeps the findings that stand across the whole workspace,
# `standing`, and the debt worked out from them, by kind and by scope (a
# zone, a wiki, or System), so the trend is read back without running
# anything. A run of the whole workspace replaces them; a scoped run replaces
# only what lies in its scope, on top of what stood before it, carried from
# an earlier record when it is the day's first. The debt says `whole` once a
# run of the whole workspace stands behind it; until then it is the part a
# scope saw, and nothing reads it as the workspace's.

WEIGHTS = {"wall": 10, "attribution": 5, "correction": 5, "judgment": 1, "mechanical": 1, BEHIND: 0, "fade": 0}
UNKNOWN_WEIGHT = 1                  # a kind with no weight of its own, whoever registered it
THRESHOLD = 40
RISING_DAYS = 7                     # a week of records, none lower than the day before
CARRY_DAYS = 7                      # how far back a scoped run looks for what stood before it
CHECK_SETTINGS = ("System", "garrick-checks.json")


def debt_settings(root: Path) -> Tuple[Dict[str, float], float]:
    """(the weight of each kind, the threshold): the defaults, with what
    System/garrick-checks.json sets in their place. A weight or a threshold
    that is not a number of zero or more is left as shipped."""
    weights, threshold = dict(WEIGHTS), THRESHOLD
    try:
        data = json.loads(root.joinpath(*CHECK_SETTINGS).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    number = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool) and v >= 0
    given = data.get("nurture-weights") if isinstance(data, dict) else None
    for kind, weight in (given.items() if isinstance(given, dict) else ()):
        if number(weight):
            weights[str(kind)] = weight
    if isinstance(data, dict) and number(data.get("nurture-threshold")):
        threshold = data["nurture-threshold"]
    return weights, threshold


def debt_scope(path: str) -> str:
    """The part of the workspace a finding counts in: its zone, its wiki, or
    System for everything else, a note beside the zones or the wikis among
    it."""
    parts = path.split("/")
    if parts[0] in ("Zones", "Wikis") and len(parts) > 1 and parts[1] and (len(parts) > 2 or not parts[1].endswith(".md")):
        return "/".join(parts[:2])
    return "System"


def whole_number(n: float):
    return int(n) if float(n).is_integer() else round(n, 2)


def weigh(findings: List[dict], weights: Dict[str, float]) -> dict:
    """{"total", "kinds": {kind: points}, "scopes": {scope: {kind: points}}},
    leaving out whatever weighs nothing."""
    kinds: Dict[str, float] = {}
    scopes: Dict[str, Dict[str, float]] = {}
    for f in findings:
        w = weights.get(f.get("kind", ""), UNKNOWN_WEIGHT)
        if not w:
            continue
        kinds[f["kind"]] = kinds.get(f["kind"], 0) + w
        here = scopes.setdefault(debt_scope(f.get("path", "")), {})
        here[f["kind"]] = here.get(f["kind"], 0) + w
    return {"total": whole_number(sum(kinds.values())),
            "kinds": {k: whole_number(v) for k, v in sorted(kinds.items())},
            "scopes": {s: {k: whole_number(v) for k, v in sorted(ks.items())} for s, ks in sorted(scopes.items())}}


def places(root: Path) -> List[str]:
    """Every zone and every wiki as it is on disk now: what a run has to look at to have looked at the whole workspace."""
    out = []
    for top in ("Zones", "Wikis"):
        try:
            names = sorted(os.listdir(str(Path(root) / top)))
        except OSError:
            continue
        out += ["%s/%s" % (top, n) for n in names if not n.startswith((".", "_")) and (Path(root) / top / n).is_dir()]
    return out


def covered(root: Path, scopes: List[str]) -> List[str]:
    """The places a run of these scopes looked at. No scope is all of them. A scope covers a place when it is that
    place or holds it, compared as folders on disk, so one written another way still counts; a scope inside a place,
    a project say, does not cover it."""
    every = places(root)
    if not scopes:
        return every
    given = [Path(root) / s for s in scopes]

    def held(place: str) -> bool:
        at = Path(root) / place
        for above in [at] + list(at.parents):
            for g in given:
                try:
                    if os.path.samefile(str(above), str(g)):
                        return True
                except OSError:
                    continue
            if above == Path(root):
                break
        return False

    return [p for p in every if held(p)]


def born_after(root: Path, place: str, day: datetime.date) -> bool:
    """Whether the place's folder was made after `day` (where the system keeps that), so no run of that day saw it."""
    try:
        born = getattr(os.stat(str(Path(root) / place)), "st_birthtime", None)
    except OSError:
        return False
    return born is not None and datetime.date.fromtimestamp(born) > day


def looked_at(root: Path, rec: dict, day: datetime.date) -> Dict[str, str]:
    """{place: the last day a run looked at it} as `rec` holds it. A record of an older Garrick holds none: it is read
    from the scopes its runs name."""
    kept = rec.get("looked")
    if isinstance(kept, dict):
        return {str(k): str(v) for k, v in kept.items()}
    out: Dict[str, str] = {}
    for run in rec.get("runs") or []:
        said = str(run.get("scope") or "") if isinstance(run, dict) else ""
        if not said:
            continue
        scopes = [] if said == "the workspace" else said.split(", ")
        for p in covered(root, scopes):
            if not born_after(root, p, day):
                out[p] = day.isoformat()
    return out


def earlier_standing(ctx: Ctx) -> Tuple[List[dict], bool, Dict[str, str]]:
    """What stood in the most recent record before today's, within CARRY_DAYS, whether it stood for the whole
    workspace, and when each place was last looked at."""
    for back in range(1, CARRY_DAYS + 1):
        day = ctx.today - datetime.timedelta(days=back)
        try:
            rec = json.loads(ctx.root.joinpath(*REPORTS).joinpath("%s.json" % day.isoformat()).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(rec, dict) and isinstance(rec.get("standing"), list):
            return list(rec["standing"]), bool((rec.get("debt") or {}).get("whole")), looked_at(ctx.root, rec, day)
    return [], False, {}


def settle(ctx: Ctx, rec: dict, replaced: Callable[[dict], bool], now: List[dict], ran: Optional[List[str]] = None,
           everything: bool = False) -> dict:
    """The record's standing findings with those `replaced` says this run has seen taken out and `now` put in their
    place, and the debt worked out again from them. `ran` names the places this run looked at (None: no run), and
    `everything` is a run with no scope. The debt says `whole` when every place on disk has been looked at within
    CARRY_DAYS."""
    if isinstance(rec.get("standing"), list):
        before, was_whole = rec["standing"], bool((rec.get("debt") or {}).get("whole"))
        seen = looked_at(ctx.root, rec, ctx.today)
    else:
        before, was_whole, seen = earlier_standing(ctx)
    seen = {p: d for p, d in seen.items() if d >= (ctx.today - datetime.timedelta(days=CARRY_DAYS)).isoformat()}
    if ran is not None:
        seen.update({p: ctx.today.isoformat() for p in ran})
    if seen:
        rec["looked"] = dict(sorted(seen.items()))
    every = places(ctx.root)
    if ran is None:
        whole = was_whole and (not seen or all(p in seen for p in every))
    else:
        whole = everything or (bool(every) and all(p in seen for p in every))
    rec["standing"] = [s for s in before if not replaced(s)] + list(now)
    weights, threshold = debt_settings(ctx.root)
    rec["debt"] = dict(weigh(rec["standing"], weights), whole=whole, threshold=whole_number(threshold))
    return rec["debt"]


def coverage(root: Path, today: datetime.date, days: int = 30) -> dict:
    """What the latest record of the last `days` days looked at, for the Context tab: `state` ("none" with no record,
    "whole" or "partial"), `missing` (how each place not looked at is said), that record's `day` and `debt`, and
    `failed` (some source of the run did not run). Read from the records alone: nothing runs."""
    out = {"state": "none", "missing": [], "day": None, "debt": {}, "failed": False}
    folder = Path(root).joinpath(*REPORTS)
    for back in range(days):
        day = today - datetime.timedelta(days=back)
        try:
            rec = json.loads(folder.joinpath("%s.json" % day.isoformat()).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        debt = rec.get("debt") if isinstance(rec, dict) else None
        if not isinstance(debt, dict) or not isinstance(debt.get("total"), (int, float)):
            continue
        seen = looked_at(root, rec, day)
        missing = [p for p in places(root) if p not in seen]
        if not seen and debt.get("whole"):
            missing = []
        out.update(state="partial" if missing else "whole", missing=[scope_said(p)[0] for p in missing], day=day,
                   debt=debt, failed=bool(rec.get("failed")))
        return out
    return out


LOOK_STATE = ("System", "generated", "nurture", "look.state")       # *Look now*'s run: running, done or failed
LOOK_LOCK = ("System", "generated", "nurture", "look.lock")         # held by that run for as long as it lives


def write_look(root: Path, state: str) -> None:
    target = Path(root).joinpath(*LOOK_STATE)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(target.parent), prefix=target.name + ".")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(json.dumps({"state": state, "at": datetime.datetime.now().isoformat(timespec="seconds")}) + "\n")
    os.replace(tmp, str(target))


def look_running(root: Path) -> bool:
    """Whether a run holds the lock now. Takes it shared and lets it go: nothing is written."""
    try:
        import fcntl
        fd = os.open(str(Path(root).joinpath(*LOOK_LOCK)), os.O_RDONLY)
    except (ImportError, OSError):
        return False
    try:
        fcntl.flock(fd, fcntl.LOCK_SH | fcntl.LOCK_NB)
    except OSError:
        return True
    finally:
        os.close(fd)
    return False


def look_state(root: Path) -> str:
    """"running", "failed" or "": what *Look now*'s last run is doing. A run that ended without saying done, or one
    whose sources did not all run, failed."""
    try:
        state = json.loads(Path(root).joinpath(*LOOK_STATE).read_text(encoding="utf-8")).get("state")
    except (OSError, ValueError, AttributeError):
        return ""
    if look_running(root):
        return "running" if state == "running" else ""
    return "failed" if state in ("running", "failed") else ""


def debt_history(root: Path, today: datetime.date, days: int = 30) -> List[Tuple[datetime.date, dict]]:
    """(day, debt) for each of the last `days` days, today's included, whose
    record holds a debt for the whole workspace, oldest first. Read from the
    records alone: nothing runs."""
    out = []
    folder = Path(root).joinpath(*REPORTS)
    for back in range(days - 1, -1, -1):
        day = today - datetime.timedelta(days=back)
        try:
            rec = json.loads(folder.joinpath("%s.json" % day.isoformat()).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        debt = rec.get("debt") if isinstance(rec, dict) else None
        if isinstance(debt, dict) and debt.get("whole") and isinstance(debt.get("total"), (int, float)):
            out.append((day, debt))
    return out


def day_outcome(root: Path, day: datetime.date) -> Optional[dict]:
    """What the day's record says the runs did and left: `fixed` and
    `answered`, how many; `left`, how many standing findings weigh
    anything; and `scopes`, {scope: {kind: how many}} of those. None with no
    record that day. Read from the record alone: nothing runs."""
    try:
        rec = json.loads(Path(root).joinpath(*REPORTS).joinpath("%s.json" % day.isoformat()).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(rec, dict):
        return None
    weights, _ = debt_settings(Path(root))
    scopes: Dict[str, Dict[str, int]] = {}
    left = 0
    for f in rec.get("standing") or []:
        kind = str(f.get("kind", "")) if isinstance(f, dict) else ""
        if kind and weights.get(kind, UNKNOWN_WEIGHT):
            here = scopes.setdefault(debt_scope(str(f.get("path", ""))), {})
            here[kind] = here.get(kind, 0) + 1
            left += 1
    return {"fixed": len(rec.get("fixed") or []), "answered": len(rec.get("answered") or []), "left": left,
            "scopes": scopes}


def rising(history: List[Tuple[datetime.date, dict]], today: datetime.date) -> bool:
    """Whether the debt has kept rising for a week: a record on each of the
    last RISING_DAYS days, none lower than the day before, and the last
    higher than the first."""
    days = {d: debt["total"] for d, debt in history}
    week = [days.get(today - datetime.timedelta(days=back)) for back in range(RISING_DAYS - 1, -1, -1)]
    if any(v is None for v in week):
        return False
    return all(b >= a for a, b in zip(week, week[1:])) and week[-1] > week[0]


KIND_WORDS = {"wall": "walls", "attribution": "attribution", "correction": "corrections", "judgment": "judgment",
              "mechanical": "mechanical fixes"}


def scope_said(scope: str) -> Tuple[str, str]:
    """(how a scope is said in a sentence, the request that nurtures it)."""
    if scope == "Wikis/Meetings":
        return "the Meetings wiki", "nurture the meetings"
    if scope == "Wikis/Knowledge":
        return "the Knowledge wiki", "nurture the library"
    if scope.startswith(("Zones/", "Wikis/")):
        name = scope.split("/", 1)[1]
        return name, "nurture %s" % name
    return "System", "nurture the context"


def heaviest(debt: dict) -> Tuple[str, str]:
    """(the scope carrying most of the debt, the kind carrying most of it
    there); ("", "") when nothing weighs anything."""
    scopes = debt.get("scopes") or {}
    if not scopes:
        return "", ""
    scope = max(sorted(scopes), key=lambda s: sum(scopes[s].values()))
    kinds = scopes[scope]
    return scope, max(sorted(kinds), key=lambda k: kinds[k])


def debt_line(root: Path, today: datetime.date, debt: Optional[dict]) -> str:
    """One line for the morning, when the debt is over its threshold or has
    kept rising for a week, naming the scope carrying most and the request
    that nurtures it; "" otherwise, or when the debt is not the whole
    workspace's. Counts and names of places only, never a finding's text.
    A wall is said in the morning line whatever the total: this line is
    besides it, never instead of it."""
    if not debt or not debt.get("whole"):
        return ""
    total, threshold = debt["total"], debt.get("threshold", THRESHOLD)
    history = debt_history(root, today, RISING_DAYS + 1)
    if not (total > threshold or rising(history, today)):
        return ""
    line = "Context debt %s" % total
    then = [v["total"] for d, v in history if d < today]
    if then:
        before = then[0]
        line += (", up from %s last week" % before if total > before else
                 ", down from %s last week" % before if total < before else ", as last week")
    scope, kind = heaviest(debt)
    if not scope:
        return line + "."
    where, ask = scope_said(scope)
    return '%s, mostly %s in %s. Say "%s".' % (line, KIND_WORDS.get(kind, kind), where, ask)


# ---------------------------------------------------------------------------
# Saying it
# ---------------------------------------------------------------------------

def by_kind(items: List[Item]) -> List[Tuple[Kind, List[Item]]]:
    return [(k, [i for i in items if i.kind == k.name]) for k in ranked() if any(i.kind == k.name for i in items)]


def say_text(items: List[Item], scopes: List[str]) -> str:
    if not items:
        return "Nothing to nurture in %s." % scope_key(scopes)
    out = ["%s to nurture in %s." % (plural(len(items), "finding"), scope_key(scopes))]
    for kind, mine in by_kind(items):
        out += ["", "%s, %d: %s" % (kind.title, len(mine), kind.what)]
        out += ["  %s" % i.line() for i in mine]
    return "\n".join(out)


SPOKEN = {"wall": ("one wall", "%d walls"), "mechanical": ("one fix ready", "%d fixes ready"),
          "correction": ("one correction", "%d corrections"),
          "attribution": ("one question", "%d questions"), "judgment": ("one thing to read", "%d things to read"),
          BEHIND: ("one copy behind the share", "%d copies behind the share"),
          "fade": ("one wiki with pages to fade", "%d wikis with pages to fade")}


def say_ear(items: List[Item], scopes: List[str]) -> str:
    where = "the workspace" if not scopes else "that"
    if not items:
        return "Nothing to nurture in %s." % where
    parts = []
    for kind, mine in by_kind(items):
        one, many = SPOKEN.get(kind.name, ("one %s" % kind.title.lower(), "%d " + kind.title.lower()))
        parts.append(one if len(mine) == 1 else many % len(mine))
    said = ", ".join(parts[:-1]) + (" and " if len(parts) > 1 else "") + parts[-1]
    out = "In %s: %s." % (where, said)
    if any(i.kind == "mechanical" for i in items):
        out += " The fixes go in on one yes."
    return out


def plural(n: int, word: str) -> str:
    return "%d %s%s" % (n, word, "" if n == 1 else "es" if word.endswith(("x", "s")) else "s")


def waiting(done: dict, items: List[Item], ctx: Optional[Ctx] = None) -> Dict[str, int]:
    """{kind: how many} of what a run left for a person, but the quiet kinds:
    a pass lists them, the morning line does not. With the workspace (`ctx`) and `tidy` on `auto`, only what is a question counts
    (finding_kinds.py, #970): what Garrick could not tidy is a closed list in Context, and nobody is waited on for it."""
    if ctx is not None and LIB.read_settings(ctx.root).get("tidy", "auto") == "auto":
        items = [i for i in items if finding_kinds.asked({"kind": i.kind, "check": i.check, "path": i.path, "message": i.message})]
    fixed_ids = {id(i) for i in done["fixed"]}
    waits: Dict[str, int] = {}
    for i in items:
        if id(i) not in fixed_ids and not (i.kind in KINDS and KINDS[i.kind].quiet) and not waits_for_tonight(i):
            waits[i.kind] = waits.get(i.kind, 0) + 1
    return waits


def waits_for_tonight(item: Item) -> bool:
    """A history move held for a reason that clears by itself: nobody is waited on, the next run tries it again (#661)."""
    return item.kind == "mechanical" and bool(item.held) and not item.said and is_history_note(item) \
        and history_hold(item.held) == "later"


HELD_NIGHTS = 7             # a note held this many nights in a row is named once in the morning line


def held_nights(root: Path, today: datetime.date, path: str) -> int:
    """How many days in a row, today first, the day records of System/generated/nurture/ hold `path` as a history move held
    for a reason that clears by itself. A day with no record ends the run. Read from the records alone."""
    n = 0
    while n < 400:
        day = today - datetime.timedelta(days=n)
        try:
            rec = json.loads(Path(root).joinpath(*REPORTS).joinpath("%s.json" % day.isoformat()).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            break
        stand = rec.get("standing") if isinstance(rec, dict) else None
        if not any(isinstance(f, dict) and f.get("path") == path and held_history_line(f) for f in stand or []):
            break
        n += 1
    return n


def held_history_line(finding: dict) -> bool:
    """Whether a standing finding of a record is a history move held for a reason that clears by itself."""
    line = str(finding.get("line") or "")
    m = HELD_LINE_RE.search(line)
    return (finding.get("kind") == "mechanical" and finding.get("check") in ("projects", "threads") and bool(m)
            and "history files" in line and history_hold(m.group(1)) == "later")


HELD_LINE_RE = re.compile(r"\(held: (.+)\)\s*$")


def hold_line(ctx: Ctx, scopes: Optional[List[str]] = None) -> str:
    """One morning line for the notes whose older entries could not move for a week: seven nights in a row, then fourteen, and
    so on, so a note is named once for each run of seven and not every morning after (#661). Names only. "" when none."""
    rec = {}
    try:
        rec = json.loads(ctx.root.joinpath(*REPORTS).joinpath("%s.json" % ctx.today.isoformat()).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ""
    zones: Dict[str, List[str]] = {}
    for f in rec.get("standing") or [] if isinstance(rec, dict) else []:
        if isinstance(f, dict) and held_history_line(f) and in_scope(Item("", "", str(f.get("path") or ""), ""), scopes or []):
            n = held_nights(ctx.root, ctx.today, str(f["path"]))
            if n >= HELD_NIGHTS and n % HELD_NIGHTS == 0:
                name = Path(str(f["path"])).stem
                here = zones.setdefault(debt_scope(str(f["path"])), [])
                if name not in here:
                    here.append(name)
    lines = []
    for scope in sorted(zones):                    # one line for each zone: a name never stands in a line with another zone's
        names = sorted(zones[scope])
        said = ("The note %s has waited at least a week for its older entries to move." % names[0] if len(names) == 1 else
                "These notes have waited at least a week for their older entries to move: %s." % ", ".join(names))
        lines.append(said if len(zones) == 1 else "In %s: %s" % (scope_said(scope)[0], said))
    return "\n".join(lines)


def digest(ctx: Ctx, done: dict, items: List[Item]) -> str:
    """For the morning: one line, what was fixed first, then what waits; and
    a line of its own when pages would fade."""
    said = digest_head(ctx, done, items)
    faded = fade_line(ctx, items)
    return said + ("\n" + faded if faded else "")


def digest_head(ctx: Ctx, done: dict, items: List[Item]) -> str:
    fixed = done["fixed"]
    when = " overnight" if ctx.headless else ""
    waits = waiting(done, items, ctx)
    if fixed:
        repos = {}
        for i in fixed:
            label = repo_label(ctx, ctx.repo_of(ctx.root / i.path) or ctx.root)
            repos[label] = repos.get(label, 0) + 1
        head = "Fixed %d%s (%s): %s." % (len(fixed), when, ", ".join("%s %d" % kv for kv in sorted(repos.items())),
                                       counted(fixed))
    else:
        head = "Nothing needed fixing%s." % when
    if done["refused"]:
        kept = [f for r in done["refused"] for f in r.get("stuck", [])]
        head += " A commit was refused in %s; those fixes were put back." % ", ".join(r["repo"] for r in done["refused"]) \
            if not kept else " A commit was refused in %s; %s could not be put back and keeps what was written." \
            % (", ".join(r["repo"] for r in done["refused"]), ", ".join(kept))
    if not waits:
        return head
    parts = [SPOKEN.get(k, ("one %s" % k, "%d " + k))[0 if n == 1 else 1].replace("%d", str(n)).replace(" ready", " held")
             for k, n in sorted(waits.items(), key=lambda kv: KINDS[kv[0]].rank if kv[0] in KINDS else 999)]
    return head + " Waiting for you: %s. Say \"nurture the context\"." % ", ".join(parts)


# ---------------------------------------------------------------------------
# The command line
# ---------------------------------------------------------------------------

def on_disk(root: Path, rel: Path) -> str:
    """`rel` with each part named as the folder names it, so a scope written in another case still matches the paths
    of its findings."""
    at, parts = Path(root), []
    for part in rel.parts:
        try:
            names = os.listdir(str(at))
            if part not in names:
                part = next((n for n in names if os.path.samefile(str(at / n), str(at / part))), part)
        except OSError:
            pass
        parts.append(part)
        at = at / part
    return "/".join(parts) or "."


def resolve_scopes(root: Path, given: List[str]) -> List[str]:
    out = []
    for s in given or []:
        p = Path(s).expanduser()
        p = p if p.is_absolute() else root / p
        if not p.exists():
            raise FileNotFoundError("there is no %s in the workspace" % s)
        rel = on_disk(root, p.resolve().relative_to(root))
        if rel == ".":
            return []                       # the workspace itself: everything
        out.append(rel)
    return out


def item_json(item: Item) -> dict:
    d = asdict(item)
    if item.kind == "wall":
        d["message"] = ""
    d["line"] = item.line()
    return d


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Sort the workspace's findings by what a fix needs; apply the mechanical ones on a yes.")
    ap.add_argument("action", nargs="?", default="list",
                    choices=("list", "fix", "nightly", "look", "answered", "correct", "import-review", "links"))
    ap.add_argument("--root", help="the workspace (default: the one this script sits in)")
    ap.add_argument("--scope", action="append", default=[], help="a zone, project, thread or wiki, from the workspace's top")
    ap.add_argument("--yes", action="store_true", help="fix, correct: apply them; without it, only say what would change")
    fmt = ap.add_mutually_exclusive_group()
    fmt.add_argument("--json", action="store_true")
    fmt.add_argument("--ear", action="store_true", help="at most three short sentences, for reading aloud")
    ap.add_argument("--path", help="answered, correct: the file the question or the finding was about")
    ap.add_argument("--asked", help="answered: the question, as asked")
    ap.add_argument("--answer", help="answered: the user's answer")
    ap.add_argument("--old", help="correct: the wrong value, as written")
    ap.add_argument("--new", help="correct: what the user says it is")
    ap.add_argument("--why", default="", help="correct: why, in a few words, for the commit")
    ap.add_argument("--leave", action="append", default=[], metavar="PATH", help="correct: a file to leave as it is")
    ap.add_argument("--today", help=argparse.SUPPRESS)
    a = ap.parse_args(argv)
    try:
        root = Path(a.root).expanduser().resolve() if a.root else workspace_root(HERE)
        if not (root / "System" / "rules.md").is_file():
            root = workspace_root(root)
        scopes = resolve_scopes(root, a.scope)
    except FileNotFoundError as exc:
        print("nurture: %s" % exc, file=sys.stderr)
        return EXIT_USAGE
    headless = a.action == "nightly" or os.environ.get("GARRICK_HEADLESS") == "1"
    ctx = Ctx(root, headless=headless, today=datetime.date.fromisoformat(a.today) if a.today else None)

    if a.action == "answered":
        if not (a.path and a.asked and a.answer):
            print("nurture: answered needs --path, --asked and --answer", file=sys.stderr)
            return EXIT_USAGE
        print(record_answer(ctx, a.path, a.asked, a.answer).relative_to(root).as_posix())
        return 0

    if a.action == "correct":
        return main_correct(ctx, scopes, a)

    if a.action == "import-review":
        got = import_review(ctx)
        print(json.dumps(got, indent=1) if a.json else got["say"])
        return 0 if got["ok"] else EXIT_FAILED

    if a.action == "links":
        return main_links(ctx, scopes, a)

    if a.action == "look":
        # *Look now* (the Context tab): the whole workspace, listed and recorded; no fix is applied and no commit made.
        state = "failed"
        try:
            record_run(ctx, [], gather(ctx, []))
            state = "failed" if ctx.failed else "done"
        finally:
            write_look(root, state)
        return EXIT_FAILED if ctx.failed else 0

    items = gather(ctx, scopes)
    if a.action == "nightly":
        import_review(ctx, items)       # a record an older release left is read once and removed (#433)
    done = None
    if a.action == "nightly" or (a.action == "fix" and a.yes):
        done = apply(ctx, items)
    report = record_run(ctx, scopes, items, done)
    code = EXIT_FAILED if ctx.failed or (done and done["refused"]) else 0
    debt = read_record(ctx).get("debt")
    owed = debt_line(root, ctx.today, debt) if done is not None else ""

    if a.json:
        out = {"scope": scope_key(scopes), "headless": ctx.headless, "report": report.relative_to(root).as_posix(),
               "kinds": {k.name: sum(1 for i in items if i.kind == k.name) for k in ranked()},
               "items": [item_json(i) for i in items], "failed": ctx.failed, "debt": debt}
        if done is not None:
            out.update({"fixed": [item_json(i) for i in done["fixed"]], "held": [item_json(i) for i in done["held"]],
                        "commits": done["commits"], "refused": done["refused"], "digest": digest(ctx, done, items),
                        "waiting": sum(waiting(done, items, ctx).values()), "fade": fade_line(ctx, items),
                        "debt_line": owed, "hold_line": hold_line(ctx, scopes)})
        print(json.dumps(out, indent=1, ensure_ascii=False))
    elif a.ear:
        print(say_ear(items, scopes) if done is None else " ".join(x for x in (digest(ctx, done, items), owed) if x))
    elif done is not None:
        lines = ["Fixed %s:" % plural(len(done["fixed"]), "thing")] + ["  %s" % i.line() for i in done["fixed"]]
        lines += ["Committed %s in %s: %s" % (c["commit"], c["repo"], ", ".join(c["paths"])) for c in done["commits"]]
        if done["held"]:
            lines += ["Held:"] + ["  %s: %s" % (i.path, i.held) for i in done["held"]]
        lines += ["Report: %s" % report.relative_to(root).as_posix()]
        print("\n".join(lines))
    else:
        text = say_text(items, scopes)
        if a.action == "fix":
            fixes = [i for i in items if i.kind in KINDS and KINDS[i.kind].apply and i.fix]
            text = "%s would change, on --yes:\n%s" % (plural(len(fixes), "fix"), "\n".join("  %s" % i.line() for i in fixes)) \
                if fixes else "No fix to apply."
        print(text + "\nReport: %s" % report.relative_to(root).as_posix())
    for f in ctx.failed:
        print("nurture: did not run: %s" % f, file=sys.stderr)
    return code


REVIEW_RECORD = "System/nurture-review.md"
LATER_FILE = ("System", "generated", "nurture", "later.json")
DEFERRED_RE = re.compile(r"^deferred to (\d{4}-\d{2}-\d{2})$")


def import_review(ctx: Ctx, items: Optional[List[Item]] = None) -> dict:
    """Read the guided review's record, `System/nurture-review.md`, once and
    remove it (#433). Each row deferred to a day still to come becomes a Later
    row, bound to the page its finding stands on now, which is what the Context
    tab's *Later* writes; every other row is dropped, since a finding that is
    settled is gone from the checks and the rest is found again. The record
    goes in one commit of its own, in the repository that holds it, so git has
    it. A finding that no longer stands, and a wall (never put off), is dropped.
    Returns {"ok", "read", "later", "commit", "say"}."""
    record = ctx.root / REVIEW_RECORD
    out = {"ok": True, "read": False, "later": 0, "commit": "", "say": "No review record to read."}
    if not record.is_file() or record.is_symlink():
        return out
    try:
        text = record.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return dict(out, ok=False, say="The review record cannot be read, so it stays.")
    due = {}
    for line in text.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")] if line.strip().startswith("|") else []
        if len(cells) == 5 and re.fullmatch(r"[0-9a-f]{%d}" % KEY_LENGTH, cells[0]):
            m = DEFERRED_RE.match(cells[2])
            if m and m.group(1) > ctx.today.isoformat():
                due[cells[0]] = m.group(1)
    put = {}
    if due:
        found = {i.key: i for i in (items if items is not None else gather(ctx, []))
                 if i.kind in ("attribution", "judgment") and i.key in due}
        put = {k: {"until": due[k], "path": i.path} for k, i in found.items()}
        if put:
            target = ctx.root.joinpath(*LATER_FILE)
            try:
                data = json.loads(target.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                data = {}
            data = data if isinstance(data, dict) else {}
            for k, v in put.items():
                data.setdefault(k, v)
            target.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp = tempfile.mkstemp(dir=str(target.parent), prefix=target.name + ".")
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(json.dumps(data, indent=1, sort_keys=True) + "\n")
            os.replace(tmp, str(target))
    repo = ctx.repo_of(record)
    commit = ""
    rel = record.relative_to(repo).as_posix() if repo is not None else ""
    if repo is not None and rel in ctx.tracked(repo):
        rm = ctx.git(repo, "rm", "-q", "--", rel)
        c = rm if rm.returncode else ctx.git(repo, "commit", "-q", "-m",
                                             "Nurture: the review record is read and removed; its deferred rows are Later rows",
                                             "--", rel)
        if c.returncode:
            ctx.git(repo, "reset", "-q", "HEAD", "--", rel)
            ctx.git(repo, "checkout", "--", rel)
            return dict(out, ok=False, read=True, later=len(put),
                        say="The review record could not be committed away (%s), so it stays." % (
                            ((c.stderr or c.stdout).strip().splitlines() or ["git said no more"])[-1]))
        commit = ctx.git(repo, "rev-parse", "--short", "HEAD").stdout.strip()
    else:
        record.unlink()
    return {"ok": True, "read": True, "later": len(put), "commit": commit,
            "say": "Read the review record: %s now Later; removed%s." % (
                plural(len(put), "row") if put else "no row", " in commit " + commit if commit else "")}


def record_answer(ctx: Ctx, path: str, asked: str, answer: str, settled: bool = True) -> Path:
    """A question the user answered, in the day's report: the line, and the
    finding off the list of what is left. `answered` says it, and so does the
    Questions panel's save (page_action.py), so both record the same way."""
    rec = read_record(ctx)
    rec["answered"].append({"path": path, "asked": asked, "answer": answer})
    if settled:             # a "no" settles nothing: the finding is still there, and the review sees the line
        here = lambda i: i.get("path") == path and i.get("kind") == "attribution"
        for items in rec["left"].values():
            items[:] = [i for i in items if not here(i)]
        settle(ctx, rec, here, [])
    return write_report(ctx, rec)


def walls_refusal(ctx: Ctx, repo: Path, paths: Optional[List[str]] = None) -> str:
    """The walls check on what a repository has staged, as its commit hook
    would run it: "" when it passes, else the refusing check and the paths
    it refused (garrick_lib's staged_walls_refusal). `paths`, from the top
    of `repo`, are what this command changed."""
    return staged_walls_refusal(ctx.root, repo, paths)


class Refusal(Exception):
    """Why a command did not run, in words, and the exit code the command line gives it."""

    def __init__(self, text: str, code: int = EXIT_FAILED):
        super().__init__(text)
        self.code = code


def main_links(ctx: Ctx, scopes: List[str], a) -> int:
    """`links`: the lines of live notes that write an obsidian:// link, and with --yes the rewrite of the ones that lead
    to a file, nothing else. Reads no other check. It is the same fix `fix` makes; the update offers it once (#747)."""
    check, ws = link_world(ctx)
    items = []
    for f in check.check_obsidian_links(ws):
        for item in check_items({"check": f.check, "path": f.path, "message": f.message, "ear": f.ear, "severity": f.severity}):
            sort_item(ctx, item)
            if in_scope(item, scopes):
                items.append(item)
    wanted = [i for i in items if (i.fix or {}).get("op") == "obsidian-link"]
    done = None
    if a.yes:
        if ctx.headless:
            print("nurture: rewriting links waits for a yes; it never runs with nobody watching", file=sys.stderr)
            return EXIT_USAGE
        done = apply(ctx, wanted, only="obsidian-link")
    where = lambda i: "%s:%s" % (i.path, (OBSIDIAN_LINE.match(i.message) or [None, ""])[1])
    fixed = {where(i) for i in (done or {"fixed": []})["fixed"]}
    out = {"found": len(items), "rewritable": len(wanted), "fixed": len(fixed),
           "left": [where(i) for i in items if where(i) not in fixed or still_written(ctx, i)],
           "held": [{"path": i.path, "why": i.held} for i in (done or {"held": []})["held"]],
           "commits": (done or {"commits": []})["commits"], "refused": (done or {"refused": []})["refused"]}
    out["stuck"] = [f for r in out["refused"] for f in r.get("stuck", [])]       # written, and not put back after a refusal
    if a.json:
        print(json.dumps(out, indent=1, ensure_ascii=False))
    elif done is None:
        print("%s write%s a link that opens Obsidian; %d can become a link to the file." % (
            plural(len(items), "line"), "" if len(items) == 1 else "s", len(wanted)))
    else:
        print("Rewrote %s." % plural(len(fixed), "line"))
        for c in out["commits"]:
            print("Committed %s in %s: %s" % (c["commit"], c["repo"], ", ".join(c["paths"])))
        if out["left"]:
            print("Left as they are, for you:\n" + "\n".join("  " + x for x in out["left"]))
        if out["held"]:
            print("Held:\n" + "\n".join("  %s: %s" % (h["path"], h["why"]) for h in out["held"]))
        if out["stuck"]:
            print("Could not be put back, and keeps what was written:\n" + "\n".join("  " + x for x in out["stuck"]))
    return EXIT_FAILED if done and done["refused"] else 0


def main_correct(ctx: Ctx, scopes: List[str], a) -> int:
    if not (a.old and a.new):
        print("nurture: correct needs --old and --new, the value as written and the one the user gave", file=sys.stderr)
        return EXIT_USAGE
    if a.yes and ctx.headless:
        print("nurture: a correction waits for a person to say the right value; it never runs with nobody watching",
              file=sys.stderr)
        return EXIT_USAGE
    try:
        out = run_correction(ctx, scopes, a.old, a.new, a.yes, a.why, a.leave, a.path or "")
    except ValueError as exc:
        print("nurture: %s" % exc, file=sys.stderr)
        return EXIT_USAGE
    item, done, root = out["item"], out["done"], ctx.root
    report = out["report"].relative_to(root).as_posix()
    code = EXIT_FAILED if done is not None and done.refused else 0
    if a.json:
        j = {"scope": scope_key(scopes), "old": a.old, "new": a.new, "report": report, "item": item_json(item),
             "hits": out["hits"], "held": [item_json(i) for i in out["held"]]}
        if out["wall"]:
            j["refusal"] = out["wall"]
        if done is not None:
            j.update({"changed": done.changed, "corrected": done.corrected, "superseded": done.superseded, "commits": done.commits,
                      "uncommitted": done.uncommitted, "refused": done.refused, "rebuilt": done.rebuilt})
        print(json.dumps(j, indent=1, ensure_ascii=False))
        return code
    files = item.fix["files"]
    back = len(out["held"])
    if a.ear:
        if done is not None:
            said = "Corrected in %s, %s." % (plural(len(done.changed), "place"), plural(len(done.commits), "commit"))                 if done.changed else "Nothing changed."
        elif files:
            said = "%s the old value. Correct them all?" % ("One place has" if len(files) == 1
                                                             else "%d places have" % len(files))
        else:
            said = "" if out["wall"] else "Nothing live holds the old value."
        if back:
            said += " %s held back, named in the report." % ("One more is" if back == 1 else "%d more are" % back)
        if out["wall"]:
            said += " " + out["wall"]
        print(said.strip())
        return code
    lines = []
    if done is None:
        for h in out["hits"]:
            lines.append("%s\t%s" % (h["kind"], h["path"]))
            lines += ["\t%d: %s" % (l["line"], l["text"][:160]) for l in h["lines"]]
        if files or item.fix["raw"]:
            lines.append(item.line())
        elif not out["wall"]:              # held back by a wall: the rule's sentence alone says it
            lines.append('Nothing live holds "%s".' % a.old)
        if files:
            lines.append("On a yes, run again with --yes: one commit per repository.")
    else:
        lines.append(item.line())
        lines += ["Committed %s in %s" % (sha, repo) for repo, sha in done.commits]
        lines += ["Not committed: %s (%s)" % u for u in done.uncommitted]
        lines += ["Refused in %s: %s" % r for r in done.refused]
        lines += ["Marked corrected: %s" % p for p in done.corrected]
        lines += ["Marked superseded: %s" % p for p in done.superseded]
    if out["held"]:
        lines += ["Held:"] + ["  %s: %s" % (i.path, i.held) for i in out["held"]]
    if out["wall"]:
        lines.append(out["wall"])
    lines.append("Report: %s" % report)
    print("\n".join(lines))
    return code


if __name__ == "__main__":
    sys.exit(main())
